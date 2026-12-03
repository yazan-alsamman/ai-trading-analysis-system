import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:trading_app/controllers/auth_controller.dart';
import 'package:trading_app/features/auth/data/session_store.dart';
import 'package:trading_app/services/secure_storage_service.dart';
import 'package:trading_app/core/network/api_exception.dart';
import 'package:trading_app/features/assistant/data/assistant_repository.dart';
import 'package:trading_app/features/assistant/models/assistant_models.dart';
import 'package:trading_app/features/auth/data/auth_api.dart';
import 'package:trading_app/features/risk/models/risk_limits.dart';
import 'package:trading_app/models/user_model.dart';

import '../../helpers/fake_api.dart';

/// الربط الحقيقي: الدخول (`/auth/login` + `/users/me`) والمساعد (`/ai/chat`).
void main() {
  const context = AssistantContext(limits: RiskLimits.defaults);

  group('AuthApi', () {
    test('login: tokens from /auth/login, user from /users/me with the new access token', () async {
      final adapter = FakeApiAdapter((o) {
        if (o.uri.path.endsWith('/auth/login')) return FakeReply(200, tokenPairJson('a1', 'r1'));
        return const FakeReply(200, {
          'id': 'u-1',
          'email': 'sara@example.com',
          'full_name': 'Sara',
          'role': 'analyst',
          'created_at': '2026-11-01T10:00:00Z',
        });
      });
      final result = await AuthApi(fakeApiClient(adapter)).login(email: ' sara@example.com ', password: 'pw');
      expect(result.tokens.accessToken, 'a1');
      expect(result.tokens.refreshToken, 'r1');
      expect(result.user.id, 'u-1');
      expect(result.user.displayName, 'Sara');
      expect(result.user.role, UserRole.trader); // analyst → no extra rights in the app
      expect(adapter.to('/auth/login').single.data, {'email': 'sara@example.com', 'password': 'pw'});
      expect(adapter.to('/users/me').single.headers['Authorization'], 'Bearer a1');
    });

    test('AuthController with the real API: signed in as the server user, tokens saved, restored after a restart', () async {
      SharedPreferences.setMockInitialValues({});
      FlutterSecureStorage.setMockInitialValues({});
      final refresh = fakeJwt(expires: DateTime.now().add(const Duration(days: 7)));
      final adapter = FakeApiAdapter((o) {
        if (o.uri.path.endsWith('/auth/login')) return FakeReply(200, tokenPairJson('a1', refresh));
        return const FakeReply(200, {'id': 'u-9', 'email': 'lina@example.com', 'full_name': null, 'role': 'expert'});
      });
      final secure = SecureStorageService();
      final store = SessionStore(secureStorage: secure, preferences: await SharedPreferences.getInstance());
      final auth = AuthController(sessionStore: store, authApi: () => AuthApi(fakeApiClient(adapter)));
      await auth.login(email: 'lina@example.com', password: 'research42');
      expect(auth.isAuthenticated, isTrue);
      expect(auth.currentUser!.id, 'u-9');
      expect(auth.currentUser!.role, UserRole.expert);
      expect(await secure.readRefreshToken(), refresh);
      final restarted = AuthController(sessionStore: store, authApi: () => AuthApi(fakeApiClient(adapter)));
      expect(await restarted.restoreSession(), isTrue);
      expect(restarted.currentUser!.id, 'u-9');

      final failing = AuthController(
        sessionStore: store,
        authApi: () => AuthApi(fakeApiClient(FakeApiAdapter((_) => const FakeReply(401, {'detail': 'Incorrect email or password'})))),
      );
      await failing.login(email: 'lina@example.com', password: 'nope');
      expect(failing.isAuthenticated, isFalse);
      expect(failing.lastError, isA<ApiException>().having((e) => e.kind, 'kind', ApiErrorKind.unauthorized));
    });

    test('wrong password → unauthorized', () async {
      final adapter = FakeApiAdapter((_) => const FakeReply(401, {'detail': 'Incorrect email or password'}));
      await expectLater(
        AuthApi(fakeApiClient(adapter)).login(email: 'x@example.com', password: 'bad'),
        throwsA(isA<ApiException>().having((e) => e.kind, 'kind', ApiErrorKind.unauthorized)),
      );
    });
  });

  group('ApiAssistantRepository', () {
    test('sends the question and language; the answer is the model reply plus its disclaimer', () async {
      final adapter = FakeApiAdapter((_) => const FakeReply(200, {
            'reply': 'Gold is driven by the dollar and yields today.',
            'language': 'en',
            'model': 'gemini',
            'usage': {'input_tokens': 1, 'output_tokens': 1, 'latency_ms': 5},
            'quota': {'limit': 30, 'used': 1, 'remaining': 29, 'resets_at': '2026-12-02T00:00:00Z'},
            'disclaimer': 'Educational only, not financial advice.',
          }));
      final answer = await ApiAssistantRepository(fakeApiClient(adapter)).ask('What moves gold?', context: context, languageCode: 'en');
      expect(answer.simulated, isFalse);
      expect(answer.text, contains('dollar and yields'));
      expect(answer.text, contains('not financial advice'));
      expect(adapter.to('/ai/chat').single.data, {
        'messages': [
          {'role': 'user', 'content': 'What moves gold?'},
        ],
        'language': 'en',
      });
    });

    test('503 → rule-based answer that says the model is unavailable', () async {
      final adapter = FakeApiAdapter((_) => const FakeReply(503, {'detail': {'code': 'not_configured', 'message': 'x'}}));
      final answer = await ApiAssistantRepository(fakeApiClient(adapter)).ask('اشرح التحليل', context: context, languageCode: 'ar');
      expect(answer.simulated, isTrue);
      expect(answer.text, startsWith('نموذج الذكاء الاصطناعي غير متاح الآن'));
    });

    test('429 quota_exceeded → rule-based answer; a 422 from the model is an error', () async {
      final quota = FakeApiAdapter((_) => const FakeReply(429, {'detail': {'code': 'quota_exceeded', 'message': 'x'}}));
      final answer = await ApiAssistantRepository(fakeApiClient(quota)).ask('hi', context: context, languageCode: 'en');
      expect(answer.text, startsWith('You have used today’s AI questions'));

      final blocked = FakeApiAdapter((_) => const FakeReply(422, {'detail': {'code': 'blocked', 'message': 'x'}}));
      await expectLater(
        ApiAssistantRepository(fakeApiClient(blocked)).ask('hi', context: context, languageCode: 'en'),
        throwsA(isA<ApiException>()),
      );
    });
  });
}
