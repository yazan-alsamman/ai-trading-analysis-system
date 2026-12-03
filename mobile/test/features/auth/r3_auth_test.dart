// R3: الحسابات على الخادم الحقيقي (دايمًا، بدون flag): Create account → دخول،
// استعادة الجلسة، rotation، تسجيل خروج بيمسح كل شي للحساب، نصوص الأخطاء (EN + AR)،
// رقم واتساب (تحقق، تخطي، إضافة / إزالة من Password & security)، وتغيير كلمة
// المرور مع دخول من جديد. الخادم: FakeAuthApi (واجهة) أو FakeApiAdapter (dio).

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:shared_preferences/shared_preferences.dart';

import 'package:trading_app/app/router/app_routes.dart';
import 'package:trading_app/app/shell/app_shell.dart';
import 'package:trading_app/controllers/auth_controller.dart';
import 'package:trading_app/core/database/user_cache_guard.dart';
import 'package:trading_app/core/network/api_exception.dart';
import 'package:trading_app/core/network/token_store.dart';
import 'package:trading_app/features/auth/auth_error_text.dart';
import 'package:trading_app/features/auth/auth_state.dart';
import 'package:trading_app/features/auth/data/auth_api.dart';
import 'package:trading_app/features/auth/data/session_store.dart';
import 'package:trading_app/features/auth/views/login_screen.dart';
import 'package:trading_app/features/auth/views/otp_screen.dart';
import 'package:trading_app/features/auth/widgets/auth_scaffold.dart';
import 'package:trading_app/features/profile/views/security_screen.dart';
import 'package:trading_app/features/signals/data/signal_profile_repository.dart';
import 'package:trading_app/l10n/app_localizations.dart';
import 'package:trading_app/models/user_model.dart';
import 'package:trading_app/providers/app_providers.dart';
import 'package:trading_app/services/secure_storage_service.dart';
import 'package:trading_app/utils/validators.dart';

import '../../helpers/fake_api.dart';
import '../../helpers/fake_auth_api.dart';
import '../../helpers/test_app.dart';

final _en = AppLocalizations(const Locale('en'));
final _ar = AppLocalizations(const Locale('ar'));

/// جسم `UserRead`
Map<String, Object?> _userJson(String id, String email, {String? name, String? phone}) => {
      'id': id,
      'email': email,
      'full_name': name,
      'role': 'trader',
      'is_active': true,
      'phone_e164': phone,
      'phone_verified_at': phone == null ? null : '2026-12-03T10:00:00Z',
      'created_at': '2026-12-01T10:00:00Z',
      'updated_at': '2026-12-01T10:00:00Z',
    };

Future<SessionStore> _store({Map<String, Object> prefs = const {}, Map<String, String> secure = const {}}) async {
  SharedPreferences.setMockInitialValues(prefs);
  FlutterSecureStorage.setMockInitialValues({...secure});
  return SessionStore(secureStorage: SecureStorageService(), preferences: await SharedPreferences.getInstance());
}

void main() {
  group('AuthApi on the wire (openapi contract)', () {
    test('register (201, no tokens) → login → /users/me; both tokens and the phone fields come back', () async {
      final adapter = FakeApiAdapter((o) {
        final path = o.uri.path;
        if (path.endsWith('/auth/register')) return FakeReply(201, _userJson('u-1', 'new@example.com', name: 'Nour'));
        if (path.endsWith('/auth/login')) return FakeReply(200, tokenPairJson('a1', 'r1'));
        return FakeReply(200, _userJson('u-1', 'new@example.com', name: 'Nour', phone: '+963944123456'));
      });
      final result = await AuthApi(fakeApiClient(adapter)).register(fullName: 'Nour', email: 'new@example.com', password: 'research42');
      expect(adapter.requests.map((r) => r.uri.path.split('/v1').last), ['/auth/register', '/auth/login', '/users/me']);
      expect(result.tokens.refreshToken, 'r1');
      expect(result.user.phoneE164, '+963944123456');
      expect(result.user.hasVerifiedPhone, isTrue);
    });

    test('phone: request code, verify, remove (bodies and responses)', () async {
      final adapter = FakeApiAdapter((o) {
        final path = o.uri.path;
        if (path.endsWith('/users/me/phone') && o.method == 'POST') return const FakeReply(202, {'expires_in': 300, 'resend_in': 60});
        if (path.endsWith('/users/me/phone/verify')) return FakeReply(200, _userJson('u-1', 'a@b.co', phone: '+963944123456'));
        return const FakeReply(204);
      });
      final api = AuthApi(fakeApiClient(adapter));
      final sent = await api.requestPhoneCode('+963944123456');
      expect(sent.resendIn, const Duration(seconds: 60));
      expect(adapter.requests.last.data, {'phone': '+963944123456'});
      final user = await api.verifyPhone(phoneE164: '+963944123456', code: '12345');
      expect(adapter.requests.last.data, {'phone': '+963944123456', 'code': '12345'});
      expect(user.phoneE164, '+963944123456');
      await api.removePhone();
      expect(adapter.requests.last.method, 'DELETE');
    });

    test('coded phone errors keep their code and Retry-After', () async {
      final adapter = FakeApiAdapter((_) => const FakeReply(429, {
            'detail': {'code': 'otp_resend_wait', 'message': 'Wait'},
            'retry_after': 42,
          }, {'Retry-After': '42'}));
      final error = await AuthApi(fakeApiClient(adapter))
          .requestPhoneCode('+963944123456')
          .then<ApiException?>((_) => null, onError: (Object e) => e as ApiException);
      expect(error!.code, 'otp_resend_wait');
      expect(error.retryAfter, const Duration(seconds: 42));
    });
  });

  group('AuthController (always real)', () {
    test('register → login: signed in and the session (both tokens + user) is saved at once', () async {
      final store = await _store();
      final api = FakeAuthApi(latency: Duration.zero);
      final auth = AuthController(sessionStore: store, authApi: () => api);
      await auth.register(fullName: 'Sara Haddad', email: 'sara@example.com', password: 'research42');
      expect(auth.isAuthenticated, isTrue);
      expect(api.calls, ['register', 'login']);
      final secure = SecureStorageService();
      expect(await secure.readAccessToken(), api.lastTokens!.accessToken);
      expect(await secure.readRefreshToken(), api.lastTokens!.refreshToken);
      expect((await store.read())!.displayName, 'Sara Haddad');
    });

    test('register with a used email → 409 kept as the error; not signed in', () async {
      final api = FakeAuthApi(latency: Duration.zero)..addAccount('sara@example.com', 'research42');
      final auth = AuthController(sessionStore: await _store(), authApi: () => api);
      await auth.register(fullName: 'Sara', email: 'sara@example.com', password: 'research42');
      expect(auth.currentUser, isNull);
      expect(authErrorText(_en, auth.lastError, AuthAction.register), _en.authErrEmailTaken);
    });

    test('restoreSession: valid tokens → signed in at once, then /users/me updates the user', () async {
      final api = FakeAuthApi(latency: Duration.zero)..addAccount('lina@example.com', 'research42', name: 'Lina New');
      final saved = SavedSession(user: const UserModel(id: 'uid_lina@example.com', email: 'lina@example.com', displayName: 'Lina Old'));
      final store = await _store(prefs: saved.prefs, secure: saved.secure);
      api.signedInEmail = 'lina@example.com';
      final auth = AuthController(sessionStore: store, authApi: () => api);
      expect(await auth.restoreSession(), isTrue);
      expect(auth.currentUser!.displayName, 'Lina Old', reason: 'the saved copy, no network wait');
      await Future<void>.delayed(Duration.zero);
      await Future<void>.delayed(Duration.zero);
      expect(api.calls, contains('me'));
      expect(auth.currentUser!.displayName, 'Lina New');
      expect((await store.read())!.displayName, 'Lina New', reason: 'the saved session follows the server');
    });

    test('restoreSession offline: the saved user stays (no sign-out without a network)', () async {
      final saved = SavedSession();
      final auth = AuthController(
        sessionStore: await _store(prefs: saved.prefs, secure: saved.secure),
        authApi: () => FakeAuthApi(latency: Duration.zero), // me() = network error
      );
      expect(await auth.restoreSession(), isTrue);
      await Future<void>.delayed(Duration.zero);
      expect(auth.currentUser!.email, 'saved@example.com');
    });

    test('restoreSession: expired refresh token / tokens without a user / nothing saved → signed out, cleared', () async {
      final user = SavedSession().prefs;
      for (final (prefs, secure) in [
        (user, {'auth_token': 'a', 'auth_refresh_token': fakeJwt(expires: DateTime.now().subtract(const Duration(seconds: 1)))}),
        (<String, Object>{}, {'auth_token': 'a', 'auth_refresh_token': fakeJwt(expires: DateTime.now().add(const Duration(days: 1)))}),
        (<String, Object>{}, <String, String>{}),
      ]) {
        final auth = AuthController(sessionStore: await _store(prefs: prefs, secure: secure), authApi: FakeAuthApi.new);
        expect(await auth.restoreSession(), isFalse);
        expect(await SecureStorageService().readRefreshToken(), isNull);
      }
    });

    test('restoreSession through dio: an expired access token is refreshed once and the NEW pair is stored', () async {
      final saved = SavedSession(user: const UserModel(id: 'u-1', email: 'a@b.co'));
      final refresh1 = saved.secure['auth_refresh_token']!;
      final refresh2 = fakeJwt(expires: DateTime.now().add(const Duration(days: 14)), sub: 'second');
      final store = await _store(prefs: saved.prefs, secure: saved.secure);
      final adapter = FakeApiAdapter((o) {
        if (o.uri.path.endsWith('/auth/refresh')) {
          return (o.data as Map)['refresh_token'] == refresh1
              ? FakeReply(200, tokenPairJson('access-2', refresh2))
              : const FakeReply(401, {'detail': 'reused'});
        }
        return o.headers['Authorization'] == 'Bearer access-2'
            ? FakeReply(200, _userJson('u-1', 'a@b.co', name: 'Fresh'))
            : const FakeReply(401, {'detail': 'expired'});
      });
      final secure = SecureStorageService();
      final client = fakeApiClient(adapter, tokens: TokenStore(secure));
      final auth = AuthController(sessionStore: store, authApi: () => AuthApi(client));
      expect(await auth.restoreSession(), isTrue);
      await auth.refreshProfile();
      expect(auth.currentUser!.displayName, 'Fresh');
      expect(adapter.to('/auth/refresh'), hasLength(1));
      expect(await secure.readAccessToken(), 'access-2');
      expect(await secure.readRefreshToken(), refresh2);
    });

    test('logout: server logout + tokens, saved user, account data and cache owner all cleared', () async {
      final api = FakeAuthApi(latency: Duration.zero);
      final c = ProviderContainer(overrides: (await testScope(const SizedBox(), signedIn: null, authApi: api)).overrides);
      addTearDown(c.dispose);
      c.listen(userCacheGuardProvider, (_, __) {});
      final auth = c.read(authControllerProvider);
      await auth.login(email: 'lina@example.com', password: 'research42');
      expect(c.read(cacheOwnerProvider), 'uid_lina@example.com');
      final prefs = await SharedPreferences.getInstance();
      await prefs.setString(LocalSignalProfileRepository.storageKey, '{"saved":"strategy"}');

      await auth.logout();
      expect(api.calls, contains('logout'));
      expect(c.read(authStateProvider), isA<SignedOut>());
      expect(c.read(cacheOwnerProvider), '');
      expect(await SecureStorageService().readAccessToken(), isNull);
      expect(await SecureStorageService().readRefreshToken(), isNull);
      expect(prefs.getString(SessionStore.userKey), isNull);
      expect(prefs.getString(LocalSignalProfileRepository.storageKey), isNull, reason: 'per-account data cleared');
    });

    test('logout offline still signs out locally', () async {
      final api = FakeAuthApi(latency: Duration.zero);
      final auth = AuthController(sessionStore: await _store(), authApi: () => api);
      await auth.login(email: 'lina@example.com', password: 'research42');
      api.failNext['logout'] = const ApiException(ApiErrorKind.network);
      await auth.logout();
      expect(auth.currentUser, isNull);
      expect(await SecureStorageService().readRefreshToken(), isNull);
    });

    test('change password → re-login with the new password, new tokens stored', () async {
      final api = FakeAuthApi(latency: Duration.zero);
      final auth = AuthController(sessionStore: await _store(), authApi: () => api);
      await auth.login(email: 'lina@example.com', password: 'OldPass1!');
      final before = await SecureStorageService().readRefreshToken();
      expect(await auth.changePassword(currentPassword: 'OldPass1!', newPassword: 'NewPass1!'), isTrue);
      expect(api.calls.sublist(api.calls.length - 2), ['changePassword', 'login']);
      expect(auth.currentUser, isNotNull);
      final after = await SecureStorageService().readRefreshToken();
      expect(after, isNot(before));
      expect(after, api.lastTokens!.refreshToken);
    });

    test('change password: wrong current (400) → error text; re-login failure → signed out but changed', () async {
      final api = FakeAuthApi(latency: Duration.zero);
      final auth = AuthController(sessionStore: await _store(), authApi: () => api);
      await auth.login(email: 'lina@example.com', password: 'OldPass1!');
      expect(await auth.changePassword(currentPassword: 'nope', newPassword: 'NewPass1!'), isFalse);
      expect(authErrorText(_ar, auth.passwordFailure, AuthAction.password), _ar.authErrCurrentPassword);

      api.failNext['login'] = const ApiException(ApiErrorKind.rateLimited, statusCode: 429);
      expect(await auth.changePassword(currentPassword: 'OldPass1!', newPassword: 'NewPass1!'), isTrue);
      expect(auth.currentUser, isNull, reason: 'the server ended every session; log in again');
    });

    test('profile: PATCH /users/me name; the avatar stays on the device', () async {
      final api = FakeAuthApi(latency: Duration.zero);
      final auth = AuthController(sessionStore: await _store(), authApi: () => api);
      await auth.login(email: 'lina@example.com', password: 'research42');
      expect(await auth.updateProfile(displayName: 'Lina Haddad'), isTrue);
      expect(auth.currentUser!.displayName, 'Lina Haddad');
      expect(api.calls.last, 'updateName');
    });
  });

  group('error text (EN + AR)', () {
    test('login: 401, 429 with Retry-After (seconds / minutes), lockout without a time, 403, offline, 503', () {
      String login(ApiException e, AppLocalizations l10n) => authErrorText(l10n, e, AuthAction.login);
      expect(login(const ApiException(ApiErrorKind.unauthorized, statusCode: 401), _en), _en.authErrWrongCredentials);
      expect(login(const ApiException(ApiErrorKind.unauthorized, statusCode: 401), _ar), _ar.authErrWrongCredentials);
      const perEmail = ApiException(ApiErrorKind.rateLimited, statusCode: 429, message: 'Rate limit exceeded', retryAfter: Duration(seconds: 45));
      expect(login(perEmail, _en), 'Too many sign-in attempts. Try again in 45 s.');
      expect(login(perEmail, _ar), _ar.authErrTooManyAttempts(_ar.authWaitSeconds('45')));
      const lockout = ApiException(ApiErrorKind.rateLimited, statusCode: 429, retryAfter: Duration(minutes: 14, seconds: 5));
      expect(login(lockout, _en), 'Too many sign-in attempts. Try again in 15 min.');
      expect(login(const ApiException(ApiErrorKind.rateLimited, statusCode: 429), _en), _en.authErrTooManyAttemptsLater);
      expect(login(const ApiException(ApiErrorKind.forbidden, statusCode: 403), _ar), _ar.authErrInactive);
      expect(login(const ApiException(ApiErrorKind.network), _ar), _ar.authOffline);
      expect(login(const ApiException(ApiErrorKind.server, statusCode: 503), _en), _en.apiErrServiceUnavailable);
    });

    test('422 list → by field; coded → its text (never the English server message for Arabic)', () {
      ApiException v(String field) => ApiException.fromResponse(422, body: {
            'detail': [
              {'loc': ['body', field], 'msg': 'English server text', 'type': 'x'},
            ],
          });
      expect(authErrorText(_en, v('password'), AuthAction.register), _en.authErrWeakPassword);
      expect(authErrorText(_ar, v('new_password'), AuthAction.password), _ar.authErrWeakPassword);
      expect(authErrorText(_ar, v('email'), AuthAction.register), _ar.enterValidEmail);
      expect(authErrorText(_ar, v('phone'), AuthAction.phone), _ar.phoneInvalid);
      expect(authErrorText(_ar, v('other'), AuthAction.register), _ar.authErrCheckDetails);
      final coded = ApiException.fromResponse(409, body: const {
        'detail': {'code': 'phone_taken', 'message': 'This number is already verified on another account'},
      });
      expect(authErrorText(_ar, coded, AuthAction.phone), _ar.apiErrPhoneTaken);
      expect(authErrorText(_ar, coded, AuthAction.phone), isNot(contains('account')));
      expect(authErrorText(_en, ApiException.fromResponse(409, body: const {'detail': 'Email already registered'}), AuthAction.register),
          _en.authErrEmailTaken);
    });
  });

  group('phone validation (E.164)', () {
    test('normalises spaces, dashes, brackets and a leading 00; needs the country code', () {
      expect(Validators.normalizePhone('+963 944 123 456'), '+963944123456');
      expect(Validators.normalizePhone('00963-944-123-456'), '+963944123456');
      expect(Validators.normalizePhone(' +1 (415) 555-0100 '), '+14155550100');
      expect(Validators.normalizePhone('0944 123 456'), isNull, reason: 'a local number: no guessing the country');
      expect(Validators.normalizePhone('+0123456789'), isNull);
      expect(Validators.normalizePhone('+12345'), isNull, reason: 'too short');
      expect(Validators.normalizePhone('+1234567890123456'), isNull, reason: 'too long');
      expect(Validators.normalizePhone('+96394412345a'), isNull);
    });

    test('the field is optional: empty is fine, a bad number shows the EN / AR message', () {
      expect(Validators.optionalPhone('', _en), isNull);
      expect(Validators.optionalPhone(null, _en), isNull);
      expect(Validators.optionalPhone('0944', _en), _en.phoneInvalid);
      expect(Validators.optionalPhone('0944', _ar), _ar.phoneInvalid);
      expect(Validators.optionalPhone('+963944123456', _ar), isNull);
    });
  });

  group('screens', () {
    Future<void> logInWith(WidgetTester tester, FakeAuthApi api, {String password = 'research42', String locale = 'en'}) async {
      usePhoneSize(tester);
      await tester.pumpWidget(await testScope(
        const TestApp(initialRoute: AppRoutes.login),
        signedIn: null,
        authApi: api,
        locale: locale,
      ));
      await tester.pumpAndSettle();
      final fields = find.byType(TextFormField);
      await tester.enterText(fields.at(0), 'lina@example.com');
      await tester.enterText(fields.at(1), password);
      await tester.tap(find.byType(FilledButton));
      await tester.pump(const Duration(seconds: 1));
      await tester.pumpAndSettle();
    }

    testWidgets('Log in: a wrong password shows the server reason, the form stays', (tester) async {
      final api = FakeAuthApi()..addAccount('lina@example.com', 'research42');
      await logInWith(tester, api, password: 'wrongpass1');
      expect(find.byType(LoginScreen), findsOneWidget);
      expect(find.text(_en.authErrWrongCredentials), findsOneWidget);
    });

    testWidgets('Log in in Arabic: the 429 lockout says when to try again', (tester) async {
      final api = FakeAuthApi()
        ..failNext['login'] = const ApiException(
          ApiErrorKind.rateLimited,
          statusCode: 429,
          message: 'Rate limit exceeded',
          retryAfter: Duration(seconds: 50),
        );
      await logInWith(tester, api, locale: 'ar');
      expect(find.text(_ar.authErrTooManyAttempts(_ar.authWaitSeconds('50'))), findsOneWidget);
      expect(find.byType(AuthErrorBanner), findsOneWidget);
    });

    testWidgets('Verify WhatsApp: a wrong code clears the boxes and says so; Skip for now → Home', (tester) async {
      final api = FakeAuthApi()
        ..addAccount('lina@example.com', 'research42')
        ..signedInEmail = 'lina@example.com';
      usePhoneSize(tester);
      await tester.pumpWidget(await testScope(
        const TestApp(initialRoute: '/otp?phone=%2B963944123456'),
        authApi: api,
      ));
      await tester.pump();
      await tester.pump(const Duration(milliseconds: 400));
      await tester.enterText(find.byType(TextField), '99999');
      await tester.pump(const Duration(milliseconds: 400));
      await tester.pump();
      expect(find.text(_en.apiErrInvalidCode), findsOneWidget);
      expect(tester.widget<TextField>(find.byType(TextField)).controller!.text, isEmpty);

      await scrollTo(tester, find.text(_en.otpSkip));
      await tester.tap(find.text(_en.otpSkip));
      await settleMocks(tester);
      expect(find.byType(AppShell), findsOneWidget);
    });

    testWidgets('Verify WhatsApp: a number on another account (409) — message, still never blocked', (tester) async {
      final api = FakeAuthApi()
        ..addAccount('lina@example.com', 'research42')
        ..signedInEmail = 'lina@example.com'
        ..takenPhones.add('+963944123456');
      usePhoneSize(tester);
      await tester.pumpWidget(await testScope(
        const TestApp(home: OtpVerificationScreen(phone: '+963944123456')),
        authApi: api,
        locale: 'ar',
      ));
      await tester.pump();
      await tester.pump(const Duration(milliseconds: 400));
      await tester.pump();
      expect(find.text('${_ar.otpNotSent} ${_ar.apiErrPhoneTaken}'), findsOneWidget);
      expect(find.text(_ar.otpSkip), findsOneWidget);
      await tester.pumpWidget(const SizedBox());
    });

    testWidgets('Password & security: add a WhatsApp number → verify → back with "Verified"; remove it', (tester) async {
      final api = FakeAuthApi();
      usePhoneSize(tester);
      await tester.pumpWidget(await testScope(const TestApp(home: SecurityScreen()), authApi: api));
      final container = ProviderScope.containerOf(tester.element(find.byType(SecurityScreen)));
      final login = container.read(authControllerProvider).login(email: 'lina@example.com', password: 'research42');
      await tester.pump(const Duration(seconds: 1));
      await login;
      await tester.pumpAndSettle();

      await scrollTo(tester, find.text(_en.whatsappAdd));
      expect(find.text(_en.whatsappNotAdded), findsOneWidget);
      await tester.tap(find.text(_en.whatsappAdd));
      await tester.pumpAndSettle();
      await tester.enterText(find.byType(TextFormField).last, '+963 944 123 456');
      await scrollTo(tester, find.text(_en.whatsappSendCode));
      await tester.tap(find.text(_en.whatsappSendCode));
      await tester.pump();
      await tester.pump(const Duration(milliseconds: 400));
      await tester.pumpAndSettle();
      expect(find.byType(OtpVerificationScreen), findsOneWidget);

      await tester.enterText(find.byType(TextField), '12345');
      await tester.pump(const Duration(milliseconds: 400));
      await tester.pumpAndSettle();
      await tester.tap(find.text(_en.otpContinue));
      await tester.pumpAndSettle();
      expect(find.byType(SecurityScreen), findsOneWidget, reason: 'back to settings, not Home');
      await scrollTo(tester, find.text(_en.whatsappVerified));
      expect(find.text('+963944123456'), findsOneWidget);

      await tester.tap(find.text(_en.whatsappRemove));
      await tester.pumpAndSettle();
      await tester.tap(find.widgetWithText(TextButton, _en.whatsappRemove).last);
      await tester.pump(const Duration(milliseconds: 400));
      await tester.pumpAndSettle();
      expect(find.text(_en.whatsappRemoved), findsOneWidget);
      expect(container.read(authControllerProvider).currentUser!.phoneE164, isNull);
      expect(api.calls, contains('removePhone'));
    });
  });
}
