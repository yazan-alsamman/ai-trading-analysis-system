// الدخول بكود واتساب (بدون كلمة سر، لرقم متحقَّق منه): `POST /auth/otp/request` +
// `POST /auth/otp/login` على الـ wire، نص كل رمز خطأ (EN + AR)، وشاشات خطوة الرقم
// وخطوة الكود (OtpVerificationScreen نفسها بـ OtpPurpose.login): التحقق من الرقم،
// 429 بعدّاد Retry-After، 503 رسالة هادية، عدّاد إعادة الإرسال، رمز غلط، والنجاح
// → الرئيسية بدون رجوع لشاشات الدخول.

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';

import 'package:trading_app/app/router/app_routes.dart';
import 'package:trading_app/app/shell/app_shell.dart';
import 'package:trading_app/core/network/api_exception.dart';
import 'package:trading_app/core/network/api_providers.dart';
import 'package:trading_app/features/auth/auth_error_text.dart';
import 'package:trading_app/features/auth/data/auth_api.dart';
import 'package:trading_app/features/auth/views/login_code_screen.dart';
import 'package:trading_app/features/auth/views/login_screen.dart';
import 'package:trading_app/features/auth/views/otp_screen.dart';
import 'package:trading_app/l10n/app_localizations.dart';
import 'package:trading_app/providers/app_providers.dart';

import '../../helpers/fake_api.dart';
import '../../helpers/fake_auth_api.dart';
import '../../helpers/test_app.dart';

final _en = AppLocalizations(const Locale('en'));
final _ar = AppLocalizations(const Locale('ar'));

const _phone = '+963944123456';

Map<String, Object?> _userJson() => {
      'id': 'u-1',
      'email': 'lina@example.com',
      'full_name': 'Lina',
      'role': 'trader',
      'is_active': true,
      'phone_e164': _phone,
      'phone_verified_at': '2026-12-03T10:00:00Z',
      'created_at': '2026-12-01T10:00:00Z',
      'updated_at': '2026-12-01T10:00:00Z',
    };

FakeReply _coded(int status, String code, {int? retryAfter}) => FakeReply(
      status,
      {
        'detail': {'code': code, 'message': 'Server text'},
      },
      retryAfter == null ? const {} : {'Retry-After': '$retryAfter'},
    );

Future<ApiException> _failure(Future<Object?> call) =>
    call.then<ApiException>((_) => throw StateError('expected a failure'), onError: (Object e) => e as ApiException);

FakeAuthApi _api() => FakeAuthApi()
  ..addAccount('lina@example.com', 'research42', name: 'Lina')
  ..verifyPhoneOf('lina@example.com', _phone);

void main() {
  group('AuthApi: sign in with a WhatsApp code (wire)', () {
    test('requestLoginCode: POST /auth/otp/request {phone}, 202 parsed, no Authorization', () async {
      final adapter = FakeApiAdapter((_) => const FakeReply(202, {'expires_in': 300, 'resend_in': 45}));
      final sent = await AuthApi(fakeApiClient(adapter)).requestLoginCode(_phone);
      final request = adapter.requests.single;
      expect(request.uri.path, endsWith('/auth/otp/request'));
      expect(request.method, 'POST');
      expect(request.data, {'phone': _phone});
      expect(request.headers['Authorization'], isNull);
      expect(sent.expiresIn, const Duration(seconds: 300));
      expect(sent.resendIn, const Duration(seconds: 45));
    });

    test('requestLoginCode: missing fields fall back to the server rules (300 s / 60 s)', () async {
      final adapter = FakeApiAdapter((_) => const FakeReply(202, {}));
      final sent = await AuthApi(fakeApiClient(adapter)).requestLoginCode(_phone);
      expect(sent.expiresIn, const Duration(seconds: 300));
      expect(sent.resendIn, const Duration(seconds: 60));
    });

    test('loginWithCode: POST /auth/otp/login → token pair, then /users/me with that access token', () async {
      final adapter = FakeApiAdapter((o) {
        if (o.uri.path.endsWith('/auth/otp/login')) return FakeReply(200, tokenPairJson('a-otp', 'r-otp'));
        return FakeReply(200, _userJson());
      });
      final result = await AuthApi(fakeApiClient(adapter)).loginWithCode(phoneE164: _phone, code: '12345');
      expect(adapter.requests.map((r) => r.uri.path.split('/v1').last), ['/auth/otp/login', '/users/me']);
      expect(adapter.requests.first.data, {'phone': _phone, 'code': '12345'});
      expect(adapter.requests.last.headers['Authorization'], 'Bearer a-otp');
      expect(result.tokens.accessToken, 'a-otp');
      expect(result.tokens.refreshToken, 'r-otp');
      expect(result.user.email, 'lina@example.com');
      expect(result.user.hasVerifiedPhone, isTrue);
    });

    test('loginWithCode: a 200 without tokens is a server error', () async {
      final adapter = FakeApiAdapter((_) => const FakeReply(200, {'detail': 'nope'}));
      final error = await _failure(AuthApi(fakeApiClient(adapter)).loginWithCode(phoneE164: _phone, code: '12345'));
      expect(error.kind, ApiErrorKind.server);
    });

    final cases = <(String, int, int?, String Function(AppLocalizations))>[
      ('invalid_code', 400, null, (l) => l.apiErrInvalidCode),
      ('invalid_phone', 422, null, (l) => l.apiErrInvalidPhone),
      ('otp_resend_wait', 429, 42, (l) => l.apiErrOtpResendWait),
      ('otp_too_many', 429, 1800, (l) => l.apiErrOtpTooMany),
      ('otp_busy', 429, 30, (l) => l.apiErrBusy),
      ('otp_not_configured', 503, null, (l) => l.otpLoginUnavailable),
      ('otp_unavailable', 503, null, (l) => l.otpLoginUnavailable),
    ];
    for (final (code, status, retryAfter, text) in cases) {
      test('$status $code: code${retryAfter == null ? '' : ' + Retry-After'} kept, EN / AR text', () async {
        final adapter = FakeApiAdapter((_) => _coded(status, code, retryAfter: retryAfter));
        final api = AuthApi(fakeApiClient(adapter));
        final error = await _failure(
          code == 'invalid_code' ? api.loginWithCode(phoneE164: _phone, code: '00000') : api.requestLoginCode(_phone),
        );
        expect(error.code, code);
        expect(error.statusCode, status);
        if (retryAfter != null) expect(error.retryAfter, Duration(seconds: retryAfter));
        expect(authErrorText(_en, error, AuthAction.loginCode), text(_en));
        expect(authErrorText(_ar, error, AuthAction.loginCode), text(_ar));
      });
    }

    test('uncoded errors: 401 = bad code, 403 = disabled, 429 IP limit = "try again in", 422 list = phone, offline', () {
      String en(ApiException e) => authErrorText(_en, e, AuthAction.loginCode);
      expect(en(const ApiException(ApiErrorKind.unauthorized, statusCode: 401, message: 'Invalid code')), _en.apiErrInvalidCode);
      expect(en(const ApiException(ApiErrorKind.forbidden, statusCode: 403)), _en.authErrInactive);
      expect(
        en(const ApiException(ApiErrorKind.rateLimited, statusCode: 429, retryAfter: Duration(seconds: 50))),
        _en.authErrTooManyAttempts(_en.authWaitSeconds('50')),
      );
      expect(
        en(const ApiException(ApiErrorKind.validation, statusCode: 422, fieldErrors: {'phone': 'bad'})),
        _en.phoneInvalid,
      );
      expect(en(const ApiException(ApiErrorKind.server, statusCode: 503)), _en.otpLoginUnavailable);
      expect(en(const ApiException(ApiErrorKind.network)), _en.authOffline);
      expect(en(const ApiException(ApiErrorKind.notFound, statusCode: 404)), _en.loginFailed);
    });
  });

  group('screens', () {
    Future<void> openLogin(WidgetTester tester, FakeAuthApi api, {String locale = 'en'}) async {
      usePhoneSize(tester);
      await tester.pumpWidget(await testScope(
        const TestApp(initialRoute: AppRoutes.login),
        signedIn: null,
        authApi: api,
        locale: locale,
      ));
      await tester.pumpAndSettle();
    }

    Future<void> openPhoneStep(WidgetTester tester, FakeAuthApi api, {String locale = 'en'}) async {
      await openLogin(tester, api, locale: locale);
      final l10n = locale == 'ar' ? _ar : _en;
      await scrollTo(tester, find.text(l10n.loginWithCode));
      await tester.tap(find.text(l10n.loginWithCode));
      await tester.pumpAndSettle();
      expect(find.byType(LoginCodeScreen), findsOneWidget);
    }

    Future<void> sendCode(WidgetTester tester, String phone, {AppLocalizations? l10n}) async {
      final t = l10n ?? _en;
      await tester.enterText(find.byType(TextFormField), phone);
      await scrollTo(tester, find.text(t.loginCodeSend));
      await tester.tap(find.text(t.loginCodeSend));
      await tester.pump(const Duration(milliseconds: 400));
      await tester.pumpAndSettle();
    }

    testWidgets('Log in → "Sign in with a WhatsApp code" → phone step; "Use email and password" goes back',
        (tester) async {
      await openPhoneStep(tester, _api());
      expect(find.text(_en.loginCodeTitle), findsOneWidget);
      await scrollTo(tester, find.text(_en.loginCodeUsePassword));
      await tester.tap(find.text(_en.loginCodeUsePassword));
      await tester.pumpAndSettle();
      expect(find.byType(LoginScreen), findsOneWidget);
      await tester.pumpWidget(const SizedBox());
    });

    testWidgets('phone step: empty or local number → inline message, nothing sent', (tester) async {
      final api = _api();
      await openPhoneStep(tester, api);
      await tester.tap(find.text(_en.loginCodeSend));
      await tester.pumpAndSettle();
      expect(find.text(_en.phoneInvalid), findsOneWidget);
      await sendCode(tester, '0944 123 456');
      expect(find.text(_en.phoneInvalid), findsOneWidget);
      expect(api.loginCodeRequests, isEmpty);
      await tester.pumpWidget(const SizedBox());
    });

    testWidgets('phone step → code step (normalised number); resend timer from resend_in; resend sends again',
        (tester) async {
      final api = _api();
      await openPhoneStep(tester, api);
      await sendCode(tester, '00963 944-123-456');
      expect(api.loginCodeRequests, [_phone]);
      expect(find.byType(OtpVerificationScreen), findsOneWidget);
      expect(find.text(_en.otpLoginCodeTitle), findsOneWidget);
      expect(find.text(_en.otpLoginNote), findsOneWidget);
      expect(find.text(_en.otpSkip), findsNothing, reason: 'signing in has no skip');
      expect(api.calls.where((c) => c == 'requestLoginCode'), hasLength(1), reason: 'the code screen does not send again');
      expect(find.text(_en.otpResendIn('1:00')), findsOneWidget);

      await tester.pump(const Duration(seconds: 59));
      expect(find.text(_en.otpResendIn('0:01')), findsOneWidget);
      await tester.pump(const Duration(seconds: 1));
      await scrollTo(tester, find.text(_en.otpResend));
      await tester.tap(find.text(_en.otpResend));
      await tester.pump(const Duration(milliseconds: 400));
      await tester.pump();
      expect(api.loginCodeRequests, [_phone, _phone]);
      expect(find.text(_en.otpResent), findsOneWidget);
      expect(find.text(_en.otpResendIn('1:00')), findsOneWidget);
      await tester.pumpWidget(const SizedBox());
    });

    testWidgets('code step: a wrong code clears the boxes and says so; still on the code step', (tester) async {
      final api = _api();
      await openPhoneStep(tester, api);
      await sendCode(tester, _phone);
      await tester.enterText(find.byType(TextField), '99999');
      await tester.pump(const Duration(milliseconds: 400));
      await tester.pump();
      expect(find.text(_en.apiErrInvalidCode), findsOneWidget);
      expect(tester.widget<TextField>(find.byType(TextField)).controller!.text, isEmpty);
      expect(find.byType(OtpVerificationScreen), findsOneWidget);
      expect(find.byType(AppShell), findsNothing);
      await tester.pumpWidget(const SizedBox());
    });

    testWidgets('code step: the 5th digit signs in → Home, tokens saved, no way back to the sign-in screens',
        (tester) async {
      final api = _api();
      await openPhoneStep(tester, api);
      await sendCode(tester, _phone);
      await tester.enterText(find.byType(TextField), '12345');
      await tester.pump(const Duration(milliseconds: 400));
      await settleMocks(tester);

      expect(find.byType(AppShell), findsOneWidget);
      expect(api.calls, contains('loginWithCode'));
      final container = ProviderScope.containerOf(tester.element(find.byType(AppShell)));
      final auth = container.read(authControllerProvider);
      expect(auth.isAuthenticated, isTrue);
      expect(auth.currentUser?.email, 'lina@example.com');
      expect(await container.read(tokenStoreProvider).refreshToken(), api.lastTokens!.refreshToken);
      expect(testRouter(tester).canPop(), isFalse, reason: 'the back stack is cleared like a password login');
      expect(find.byType(OtpVerificationScreen, skipOffstage: false), findsNothing);
      expect(find.byType(LoginCodeScreen, skipOffstage: false), findsNothing);
    });

    testWidgets('phone step: 429 otp_too_many → message + "Send code in" countdown from Retry-After', (tester) async {
      final api = _api()
        ..failNext['requestLoginCode'] = const ApiException(
          ApiErrorKind.rateLimited,
          statusCode: 429,
          code: 'otp_too_many',
          retryAfter: Duration(seconds: 90),
        );
      await openPhoneStep(tester, api);
      await sendCode(tester, _phone);
      expect(find.byType(LoginCodeScreen), findsOneWidget);
      expect(find.text(_en.apiErrOtpTooMany), findsOneWidget);
      // العدّاد بلّش من 1:30 (يمكن مرّت ثانية وقت الحركة)
      final countdown = find.textContaining(_en.loginCodeSendIn('1:').replaceAll(RegExp(r'1:$'), ''));
      expect(countdown, findsOneWidget);
      expect(tester.widget<Text>(countdown).data, anyOf(_en.loginCodeSendIn('1:30'), _en.loginCodeSendIn('1:29')));
      await tester.tap(countdown);
      await tester.pump();
      expect(api.loginCodeRequests, isEmpty, reason: 'the button waits for Retry-After');

      await tester.pump(const Duration(seconds: 90));
      expect(find.text(_en.loginCodeSend), findsOneWidget);
      await sendCode(tester, _phone);
      expect(find.byType(OtpVerificationScreen), findsOneWidget);
      await tester.pumpWidget(const SizedBox());
    });

    testWidgets('phone step: 429 otp_resend_wait → a code is already on its way: code step with Retry-After',
        (tester) async {
      final api = _api()
        ..failNext['requestLoginCode'] = const ApiException(
          ApiErrorKind.rateLimited,
          statusCode: 429,
          code: 'otp_resend_wait',
          retryAfter: Duration(seconds: 42),
        );
      await openPhoneStep(tester, api);
      await sendCode(tester, _phone);
      expect(find.byType(OtpVerificationScreen), findsOneWidget);
      expect(find.text(_en.otpResendIn('0:42')), findsOneWidget);
      await tester.pumpWidget(const SizedBox());
    });

    testWidgets('phone step in Arabic: 503 (off on the server) → calm message, the form stays', (tester) async {
      final api = _api()
        ..failNext['requestLoginCode'] = const ApiException(
          ApiErrorKind.server,
          statusCode: 503,
          code: 'otp_not_configured',
        );
      await openPhoneStep(tester, api, locale: 'ar');
      await sendCode(tester, _phone, l10n: _ar);
      expect(find.byType(LoginCodeScreen), findsOneWidget);
      expect(find.text(_ar.otpLoginUnavailable), findsOneWidget);
      expect(find.text(_ar.loginCodeSend), findsOneWidget);
      await tester.pumpWidget(const SizedBox());
    });

    testWidgets('phone step: 422 invalid_phone → message; editing the number hides it', (tester) async {
      final api = _api()
        ..failNext['requestLoginCode'] = const ApiException(
          ApiErrorKind.validation,
          statusCode: 422,
          code: 'invalid_phone',
        );
      await openPhoneStep(tester, api);
      await sendCode(tester, _phone);
      expect(find.text(_en.apiErrInvalidPhone), findsOneWidget);
      await tester.enterText(find.byType(TextFormField), '+963944123457');
      await tester.pump();
      expect(find.text(_en.apiErrInvalidPhone), findsNothing);
      await tester.pumpWidget(const SizedBox());
    });

    testWidgets('code step in Arabic at text scale 2.0: no overflow; "Change number" goes back', (tester) async {
      useLargeText(tester);
      await openPhoneStep(tester, _api(), locale: 'ar');
      await sendCode(tester, _phone, l10n: _ar);
      expect(find.text(_ar.otpLoginCodeTitle), findsOneWidget);
      expect(tester.takeException(), isNull);
      await scrollTo(tester, find.text(_ar.otpLoginChangeNumber));
      await tester.tap(find.text(_ar.otpLoginChangeNumber));
      await tester.pumpAndSettle();
      expect(find.byType(LoginCodeScreen), findsOneWidget);
      await tester.pumpWidget(const SizedBox());
    });
  });
}
