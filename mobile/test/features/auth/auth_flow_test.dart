// اختبارات الدخول (Stage C، R3): Welcome، Create account (الحقول + المربّع
// الإلزامي + شروط كلمة المرور + رقم واتساب اختياري)، Log in، والتحقق من رقم
// واتساب - بالثيمين وبالعربي وبخط كبير، وقاعدة كلمة المرور نفس الـ backend.
// الخادم = FakeAuthApi (بالذاكرة، testScope).

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';

import 'package:trading_app/app/router/app_routes.dart';
import 'package:trading_app/app/shell/app_shell.dart';
import 'package:trading_app/core/data/network_status.dart';
import 'package:trading_app/core/theme/theme_context.dart';
import 'package:trading_app/core/theme/theme_mode_provider.dart';
import 'package:trading_app/core/widgets/app_illustration.dart';
import 'package:trading_app/core/widgets/brand_mark.dart';
import 'package:trading_app/features/auth/views/login_screen.dart';
import 'package:trading_app/features/auth/views/otp_screen.dart';
import 'package:trading_app/features/auth/views/register_screen.dart';
import 'package:trading_app/features/auth/views/welcome_screen.dart';
import 'package:trading_app/features/auth/widgets/auth_scaffold.dart';
import 'package:trading_app/features/auth/widgets/password_checks.dart';
import 'package:trading_app/features/auth/view_models/auth_view_models.dart';
import 'package:trading_app/l10n/app_localizations.dart';
import 'package:trading_app/providers/app_providers.dart';
import 'package:trading_app/utils/validators.dart';

import '../../helpers/fake_auth_api.dart';
import '../../helpers/test_app.dart';

const _phone = '+963944123456';

/// خادم بحساب داخل (طلب رمز واتساب بدّه جلسة)
FakeAuthApi _signedInApi() => FakeAuthApi()
  ..addAccount('trader@example.com', 'research42')
  ..signedInEmail = 'trader@example.com';

/// شاشة التحقق لحالها؛ الرمز بينطلب أول ما تنفتح (بنستنّى الخادم الوهمي)
Future<void> pumpOtp(WidgetTester tester, {String locale = 'en', String theme = 'light', FakeAuthApi? api}) async {
  await tester.pumpWidget(await testScope(
    const TestApp(home: OtpVerificationScreen(phone: _phone)),
    locale: locale,
    prefs: {themeModeStorageKey: theme},
    signedIn: false,
    authApi: api ?? _signedInApi(),
  ));
  await tester.pump();
  await tester.pump(const Duration(milliseconds: 400));
}

Future<void> pumpAuth(
  WidgetTester tester, {
  String route = AppRoutes.welcome,
  String locale = 'en',
  String theme = 'light',
  bool? signedIn = false,
}) async {
  usePhoneSize(tester);
  await tester.pumpWidget(await testScope(
    TestApp(initialRoute: route),
    locale: locale,
    prefs: {themeModeStorageKey: theme},
    signedIn: signedIn,
  ));
  await tester.pumpAndSettle();
}

Finder field(String label) => find.ancestor(of: find.text(label), matching: find.byType(Column)).first;

Future<void> type(WidgetTester tester, String label, String value) async {
  await tester.enterText(find.descendant(of: field(label), matching: find.byType(TextField)), value);
  await tester.pump();
}

/// الخطأ المعروض تحت حقل كلمة المرور (نفس النص اللي بيقرأه القارئ الصوتي)
String? passwordError(WidgetTester tester, {String label = 'Password'}) => tester
    .state<FormFieldState<String>>(find.descendant(of: field(label), matching: find.byType(TextFormField)))
    .errorText;

/// كلمات مرور ما بتطابق قاعدة الـ backend، مع الرسالة المتوقعة
List<(String, String, String)> _weakPasswords(AppLocalizations l10n) => [
      ('too short', 'abc1234', l10n.passwordMinChars),
      ('no digit', 'abcdefgh', l10n.passwordNeedsNumber),
      ('no letter', '12345678', l10n.passwordNeedsLetter),
      ('too long', '${'a1' * 64}x', l10n.passwordMaxChars),
    ];

void main() {
  final l10n = AppLocalizations(const Locale('en'));

  group('Validators follow the backend password rule', () {
    test('8 to 128 characters with a letter and a digit', () {
      expect(Validators.password('', l10n), l10n.passwordRequired);
      expect(Validators.password('abc123', l10n), l10n.passwordMinChars);
      expect(Validators.password('${'a1' * 64}x', l10n), l10n.passwordMaxChars);
      expect(Validators.password('12345678', l10n), l10n.passwordNeedsLetter);
      expect(Validators.password('abcdefgh', l10n), l10n.passwordNeedsNumber);
      // ما في شرط حرف كبير أو رمز (الـ backend ما بيطلبهن)
      expect(Validators.password('abcdefg1', l10n), isNull);
    });

    test('full name: 2 to 60 characters', () {
      expect(Validators.fullName(' a ', l10n), l10n.fullNameRequired);
      expect(Validators.fullName('a' * 61, l10n), l10n.fullNameTooLong);
      expect(Validators.fullName('Sara Haddad', l10n), isNull);
    });

    test('OTP accepts exactly 5 digits', () {
      expect(OtpViewModel.isComplete('12345'), isTrue);
      expect(OtpViewModel.isComplete('1234'), isFalse);
      expect(OtpViewModel.isComplete('12a45'), isFalse);
    });
  });

  group('Welcome', () {
    for (final theme in ['light', 'dark']) {
      testWidgets('brand, one sentence and two actions ($theme)', (tester) async {
        await pumpAuth(tester, theme: theme);
        expect(find.byType(WelcomeScreen), findsOneWidget);
        expect(find.textContaining('A clearer way', findRichText: true), findsOneWidget);
        expect(find.text('Create account'), findsOneWidget);
        expect(find.text('Log in'), findsOneWidget);
        // الشعار لحالو (بدون رسم / حلقة / قوس حواليه)، وسطر التنبيه القصير تحت
        expect(find.byType(BrandGlyph), findsOneWidget);
        expect(find.byType(AppIllustration), findsNothing);
        expect(find.text('Analysis and decision support only. Not financial advice, not a broker.'), findsOneWidget);
        expect(tester.takeException(), isNull);
      });
    }

    testWidgets('the language button switches to Arabic (RTL) before signing in', (tester) async {
      await pumpAuth(tester);
      await tester.tap(find.text('العربية'));
      await tester.pumpAndSettle();
      expect(find.text('إنشاء حساب'), findsOneWidget);
      expect(Directionality.of(tester.element(find.byType(WelcomeScreen))), TextDirection.rtl);
    });

    for (final locale in ['en', 'ar']) {
      testWidgets('largest font ($locale): scrolls, no overflow', (tester) async {
        useLargeText(tester);
        await pumpAuth(tester, locale: locale);
        await tester.drag(find.byType(SingleChildScrollView).first, const Offset(0, -2000));
        await tester.pumpAndSettle();
        expect(tester.takeException(), isNull);
      });
    }

    testWidgets('Create account and Log in open their screens; back returns to Welcome', (tester) async {
      await pumpAuth(tester);
      await tester.tap(find.text('Create account'));
      await tester.pumpAndSettle();
      expect(find.byType(RegistrationScreen), findsOneWidget);
      // من Create account لـ Log in بيستبدل الشاشة: الرجوع بيوصل لـ Welcome
      await scrollTo(tester, find.widgetWithText(TextButton, 'Log in'));
      await tester.tap(find.widgetWithText(TextButton, 'Log in'));
      await tester.pumpAndSettle();
      expect(find.byType(LoginScreen), findsOneWidget);
      await tester.tap(find.byType(BackButton));
      await tester.pumpAndSettle();
      expect(find.byType(WelcomeScreen), findsOneWidget);
    });
  });

  group('Create account', () {
    testWidgets('empty submit shows every error, including the advice checkbox', (tester) async {
      await pumpAuth(tester, route: AppRoutes.registration);
      await scrollTo(tester, find.widgetWithText(FilledButton, 'Create account'));
      await tester.tap(find.widgetWithText(FilledButton, 'Create account'));
      await tester.pumpAndSettle();
      expect(find.text('Enter your full name.'), findsOneWidget);
      expect(find.text('Email is required'), findsOneWidget);
      expect(find.text('Password is required'), findsOneWidget);
      expect(find.text('Please confirm you understand the app does not give financial advice.'), findsOneWidget);
      expect(find.byType(OtpVerificationScreen), findsNothing);
    });

    testWidgets('password checks tick as you type', (tester) async {
      final semantics = tester.ensureSemantics();
      await pumpAuth(tester, route: AppRoutes.registration);
      expect(find.bySemanticsLabel('8+ characters, not met'), findsOneWidget);
      await type(tester, 'Password', 'abcdefg1');
      expect(find.bySemanticsLabel('8+ characters, met'), findsOneWidget);
      expect(find.bySemanticsLabel('A letter, met'), findsOneWidget);
      expect(find.bySemanticsLabel('A number, met'), findsOneWidget);
      semantics.dispose();
    });

    testWidgets('valid form + WhatsApp number → signed in → Verify WhatsApp → Home', (tester) async {
      // الجلسة الحقيقية: الحساب الجديد داخل من لحظة الدخول، بعدين التحقق من الرقم
      await pumpAuth(tester, route: AppRoutes.registration, signedIn: null);
      await type(tester, 'Full name', 'Sara Haddad');
      await type(tester, 'Email', 'sara@example.com');
      await type(tester, 'WhatsApp number (optional)', '+963 944 123 456');
      await type(tester, 'Password', 'research42');
      await type(tester, 'Confirm password', 'research42');
      await scrollTo(tester, find.text('I understand this is not financial advice.'));
      await tester.tap(find.text('I understand this is not financial advice.'));
      await tester.pump();
      await scrollTo(tester, find.widgetWithText(FilledButton, 'Create account'));
      await tester.tap(find.widgetWithText(FilledButton, 'Create account'));
      await tester.pump(const Duration(seconds: 3));
      await tester.pumpAndSettle();

      expect(find.byType(OtpVerificationScreen), findsOneWidget);
      expect(find.textContaining(_phone, findRichText: true), findsOneWidget);
      final container = ProviderScope.containerOf(tester.element(find.byType(OtpVerificationScreen)));
      expect(container.read(authControllerProvider).currentUser?.email, 'sara@example.com',
          reason: 'signed in at sign-up, before the phone step');

      // ناقص → رسالة؛ 5 أرقام → تحقق تلقائي
      await tester.tap(find.widgetWithText(FilledButton, 'Verify'));
      await tester.pumpAndSettle();
      expect(find.text('Enter all 5 digits.'), findsOneWidget);
      await tester.enterText(find.byType(TextField), '12345');
      await tester.pump(const Duration(milliseconds: 400));
      await tester.pumpAndSettle();
      expect(find.text('You’re all set.'), findsOneWidget);
      expect(container.read(authControllerProvider).currentUser?.phoneE164, _phone);

      await tester.tap(find.text('Continue'));
      await tester.pumpAndSettle();
      expect(find.byType(AppShell), findsOneWidget);
    });

    testWidgets('Arabic + dark + largest font: no overflow after errors', (tester) async {
      useLargeText(tester);
      await pumpAuth(tester, route: AppRoutes.registration, locale: 'ar', theme: 'dark');
      await scrollTo(tester, find.widgetWithText(FilledButton, 'إنشاء حساب'));
      await tester.tap(find.widgetWithText(FilledButton, 'إنشاء حساب'));
      await tester.pumpAndSettle();
      await tester.drag(find.byType(SingleChildScrollView).first, const Offset(0, -3000));
      await tester.pumpAndSettle();
      expect(find.text('يُرجى إدخال اسمك الكامل.'), findsOneWidget);
      expect(tester.takeException(), isNull);
    });
  });

  group('Log in', () {
    testWidgets('empty submit shows inline errors', (tester) async {
      await pumpAuth(tester, route: AppRoutes.login);
      await tester.tap(find.widgetWithText(FilledButton, 'Log in'));
      await tester.pumpAndSettle();
      expect(find.text('Email is required'), findsOneWidget);
      expect(find.text('Password is required'), findsOneWidget);
    });

    // كان: "أي كلمة مرور بتمشي عالدخول". هلق نفس قاعدة Create account:
    // كلمة صالحة بتدخل، والضعيفة ما بتبعت شي (الاختبارات تحت)
    testWidgets('a valid password (8+, a letter, a digit) signs in', (tester) async {
      await pumpAuth(tester, route: AppRoutes.login, signedIn: null);
      await type(tester, 'Email', 'trader@example.com');
      await type(tester, 'Password', 'research42');
      await tester.tap(find.widgetWithText(FilledButton, 'Log in'));
      await tester.pump(const Duration(seconds: 3));
      await tester.pumpAndSettle();
      expect(find.byType(AppShell), findsOneWidget);
    });

    for (final (name, password, message) in _weakPasswords(l10n)) {
      testWidgets('$name: inline error, nothing is sent, no snackbar', (tester) async {
        await pumpAuth(tester, route: AppRoutes.login, signedIn: null);
        final auth = ProviderScope.containerOf(tester.element(find.byType(LoginScreen))).read(authControllerProvider);
        var authCalls = 0;
        void count() => authCalls++;
        auth.addListener(count);

        await type(tester, 'Email', 'trader@example.com');
        await type(tester, 'Password', password);
        await tester.tap(find.widgetWithText(FilledButton, 'Log in'));
        await tester.pump(const Duration(seconds: 3));
        await tester.pumpAndSettle();

        expect(passwordError(tester), message);
        expect(find.text(message), findsOneWidget);
        expect(authCalls, 0, reason: 'the sign-in was never called');
        expect(auth.currentUser, isNull);
        expect(find.byType(SnackBar), findsNothing);
        expect(find.byType(AuthErrorBanner), findsNothing);
        expect(find.byType(LoginScreen), findsOneWidget);
        auth.removeListener(count);
      });
    }

    testWidgets('only one message, never the requirements checklist', (tester) async {
      await pumpAuth(tester, route: AppRoutes.login);
      await type(tester, 'Email', 'trader@example.com');
      await type(tester, 'Password', 'abc');
      await tester.tap(find.widgetWithText(FilledButton, 'Log in'));
      await tester.pumpAndSettle();
      expect(find.byType(PasswordChecks), findsNothing);
      expect(find.text(l10n.passwordMinChars), findsOneWidget);
      expect(find.text(l10n.passwordNeedsNumber), findsNothing);
    });

    testWidgets('same timing as Create account: quiet before submit, live after it', (tester) async {
      await pumpAuth(tester, route: AppRoutes.login);
      await type(tester, 'Email', 'trader@example.com');
      await type(tester, 'Password', 'abc');
      await tester.pumpAndSettle();
      expect(passwordError(tester), isNull, reason: 'no error before the first submit');

      await tester.tap(find.widgetWithText(FilledButton, 'Log in'));
      await tester.pumpAndSettle();
      expect(passwordError(tester), l10n.passwordMinChars);

      await type(tester, 'Password', 'abcdefgh');
      expect(passwordError(tester), l10n.passwordNeedsNumber, reason: 'live after the first submit');
      await type(tester, 'Password', 'abcdefg1');
      expect(passwordError(tester), isNull);
      expect(find.text(l10n.passwordNeedsNumber), findsNothing);
    });

    testWidgets('the error is read with the field by a screen reader', (tester) async {
      final semantics = tester.ensureSemantics();
      await pumpAuth(tester, route: AppRoutes.login);
      await type(tester, 'Email', 'trader@example.com');
      await type(tester, 'Password', '12345678');
      await tester.tap(find.widgetWithText(FilledButton, 'Log in'));
      await tester.pumpAndSettle();
      expect(find.bySemanticsLabel(RegExp(RegExp.escape(l10n.passwordNeedsLetter))), findsWidgets);
      // الحقل لسّا مسمّى، والـ show/hide لسّا موجود وبحجم 48
      expect(find.bySemanticsLabel('Password'), findsWidgets);
      final toggle = find.descendant(of: field('Password'), matching: find.byType(IconButton));
      expect(toggle, findsOneWidget);
      expect(tester.getSize(toggle).height, greaterThanOrEqualTo(48));
      semantics.dispose();
    });

    testWidgets('Arabic + dark + largest font: Arabic message, no overflow', (tester) async {
      useLargeText(tester);
      final ar = AppLocalizations(const Locale('ar'));
      await pumpAuth(tester, route: AppRoutes.login, locale: 'ar', theme: 'dark');
      await type(tester, ar.email, 'trader@example.com');
      await type(tester, ar.password, 'abcdefgh');
      await scrollTo(tester, find.widgetWithText(FilledButton, ar.logIn));
      await tester.tap(find.widgetWithText(FilledButton, ar.logIn));
      await tester.pumpAndSettle();
      expect(find.text(ar.passwordNeedsNumber), findsOneWidget);
      expect(tester.takeException(), isNull);
    });

    group('Log in and Create account share one password rule', () {
    // لو وحدة من الشاشتين غيّرت الـ validator، هالاختبار بيفشل
    for (final locale in ['en', 'ar']) {
      final loc = AppLocalizations(Locale(locale));
      for (final (name, password, message) in [..._weakPasswords(loc), ('valid', 'research42', null)]) {
        testWidgets('$name ($locale): same message on both screens', (tester) async {
          Future<String?> errorOn(String route, String submit) async {
            await tester.pumpWidget(const SizedBox());
            await pumpAuth(tester, route: route, locale: locale);
            await type(tester, loc.password, password);
            await scrollTo(tester, find.widgetWithText(FilledButton, submit));
            await tester.tap(find.widgetWithText(FilledButton, submit));
            await tester.pumpAndSettle();
            return passwordError(tester, label: loc.password);
          }

          final onLogin = await errorOn(AppRoutes.login, loc.logIn);
          final onRegister = await errorOn(AppRoutes.registration, loc.createAccountAction);
          expect(onLogin, onRegister);
          expect(onLogin, Validators.password(password, loc));
          expect(onLogin, message);
          await tester.pumpWidget(const SizedBox());
        });
      }
    }
    });

    testWidgets('offline: nothing is sent, the banner and an inline message explain why', (tester) async {
      await pumpAuth(tester, route: AppRoutes.login);
      final container = ProviderScope.containerOf(tester.element(find.byType(LoginScreen)));
      container.read(networkStatusProvider.notifier).set(NetworkStatus.offline);
      await tester.pumpAndSettle();
      await type(tester, 'Email', 'trader@example.com');
      await type(tester, 'Password', 'research42');
      await tester.tap(find.widgetWithText(FilledButton, 'Log in'));
      await tester.pumpAndSettle();
      expect(find.text('You are offline. Connect to the internet and try again.'), findsOneWidget);
      expect(find.textContaining('You’re offline', findRichText: true), findsOneWidget);
      expect(find.byType(LoginScreen), findsOneWidget);
    });

    for (final locale in ['en', 'ar']) {
      testWidgets('largest font ($locale): no overflow', (tester) async {
        useLargeText(tester);
        await pumpAuth(tester, route: AppRoutes.login, locale: locale, theme: 'dark');
        await tester.drag(find.byType(SingleChildScrollView).first, const Offset(0, -2000));
        await tester.pumpAndSettle();
        expect(tester.takeException(), isNull);
      });
    }
  });

  group('Verify WhatsApp', () {
    testWidgets('resend unlocks after the countdown and restarts it', (tester) async {
      usePhoneSize(tester);
      final api = _signedInApi();
      await pumpOtp(tester, api: api);
      expect(api.calls.where((c) => c == 'requestPhoneCode'), hasLength(1), reason: 'the code is requested on open');
      expect(find.text('Resend code in 1:00'), findsOneWidget);
      await tester.pump(const Duration(seconds: 61));
      expect(find.text('Resend code'), findsOneWidget);
      await tester.tap(find.text('Resend code'));
      await tester.pump(const Duration(milliseconds: 400));
      await tester.pump();
      expect(find.text('A new code is on its way on WhatsApp.'), findsOneWidget);
      expect(find.text('Resend code in 1:00'), findsOneWidget);
      expect(api.calls.where((c) => c == 'requestPhoneCode'), hasLength(2));
      await tester.pumpWidget(const SizedBox());
    });

    testWidgets('Arabic: the code boxes stay left to right, no overflow at largest font', (tester) async {
      useLargeText(tester);
      usePhoneSize(tester);
      await pumpOtp(tester, locale: 'ar');
      await tester.enterText(find.byType(TextField), '12');
      await tester.pump();
      final one = tester.getRect(find.text('1'));
      final two = tester.getRect(find.text('2'));
      expect(one.left, lessThan(two.left));
      expect(tester.takeException(), isNull);
      await tester.pumpWidget(const SizedBox());
    });
  });

  group('Revisions: solid titles, short disclaimer, polished fields', () {
    // العنوان Text واحد بلون fg الصافي (مش جملتين بلونين)
    void expectSolidTitle(WidgetTester tester, String title) {
      final text = tester.widget<Text>(find.text(title));
      expect(text.textSpan, isNull, reason: 'one span, one colour');
      expect(text.style?.color, tester.element(find.text(title)).colors.fg);
    }

    for (final theme in ['light', 'dark']) {
      testWidgets('every auth title is one solid colour ($theme)', (tester) async {
        await pumpAuth(tester, theme: theme);
        expectSolidTitle(tester, 'A clearer way to read the markets.');
        // شجرة جديدة لكل شاشة (غير هيك الـ Navigator القديم بيضل)
        await tester.pumpWidget(const SizedBox());
        await pumpAuth(tester, route: AppRoutes.login, theme: theme);
        expectSolidTitle(tester, 'Welcome back');
        await tester.pumpWidget(const SizedBox());
        await pumpAuth(tester, route: AppRoutes.registration, theme: theme);
        expectSolidTitle(tester, 'Create your account');
        await tester.pumpWidget(const SizedBox());
        await pumpOtp(tester, theme: theme);
        expectSolidTitle(tester, 'Verify your WhatsApp number');
        await tester.pumpWidget(const SizedBox());
      });
    }

    testWidgets('Arabic dark: solid title, RTL, largest font fits', (tester) async {
      useLargeText(tester);
      await pumpAuth(tester, locale: 'ar', theme: 'dark', route: AppRoutes.login);
      expectSolidTitle(tester, 'أهلًا بعودتك');
      expect(find.text('للتحليل ودعم القرار فقط. ليس نصيحة مالية، وليس وسيطًا.'), findsOneWidget);
      expect(Directionality.of(tester.element(find.byType(LoginScreen))), TextDirection.rtl);
      expect(tester.takeException(), isNull);
    });

    testWidgets('Log in: one short disclaimer line; Create account keeps the checkbox instead', (tester) async {
      const line = 'Analysis and decision support only. Not financial advice, not a broker.';
      await pumpAuth(tester, route: AppRoutes.login);
      expect(find.text(line), findsOneWidget);
      await tester.pumpWidget(const SizedBox());
      await pumpAuth(tester, route: AppRoutes.registration);
      expect(find.text(line), findsNothing);
      expect(find.byType(Checkbox), findsOneWidget);
    });

    testWidgets('fields: gold label on focus, field icons, no clear button, show password', (tester) async {
      await pumpAuth(tester, route: AppRoutes.login);
      final email = find.descendant(of: field('Email'), matching: find.byType(TextField));
      await tester.tap(email);
      await tester.pumpAndSettle();
      final context = tester.element(find.text('Email'));
      expect(DefaultTextStyle.of(context).style.color, context.colors.accent);
      expect(find.byIcon(Icons.mail_outline_rounded), findsOneWidget);

      await type(tester, 'Email', 'sara@example.com');
      expect(find.byIcon(Icons.cancel_outlined), findsNothing);
      expect(find.descendant(of: field('Email'), matching: find.byType(IconButton)), findsNothing);

      expect(find.byTooltip('Show password'), findsOneWidget);
      await tester.tap(find.byTooltip('Show password'));
      await tester.pump();
      expect(find.byTooltip('Hide password'), findsOneWidget);
    });

    // الهالة: تدرّج دائري لشفاف تمامًا، بدون حدود ولا ظل (مش حلقة ولا خط)
    void expectSoftGlow(WidgetTester tester, String reason) {
      final glow = find.byType(BrandGlow);
      expect(glow, findsOneWidget, reason: reason);
      final box = tester.widget<DecoratedBox>(find.descendant(of: glow, matching: find.byType(DecoratedBox)).first);
      final decoration = box.decoration as BoxDecoration;
      expect(decoration.border, isNull, reason: reason);
      expect(decoration.boxShadow, isNull, reason: reason);
      final gradient = decoration.gradient! as RadialGradient;
      expect(gradient.colors.last.a, 0, reason: reason);
      expect(gradient.colors.first.a, lessThanOrEqualTo(0.25), reason: reason);
    }

    testWidgets('the logo has a soft glow only on every auth screen: no ring, arc or outline', (tester) async {
      for (final route in [AppRoutes.splash, AppRoutes.welcome, AppRoutes.login, AppRoutes.registration]) {
        await tester.pumpWidget(const SizedBox());
        usePhoneSize(tester);
        await tester.pumpWidget(await testScope(TestApp(initialRoute: route), signedIn: false));
        await tester.pump(const Duration(milliseconds: 500));
        final glyph = find.byType(BrandGlyph);
        expect(glyph, findsOneWidget, reason: route);
        expect(find.byType(AppIllustration), findsNothing, reason: route);
        final glow = find.ancestor(
          of: glyph,
          matching: find.byWidgetPredicate(
            (w) => w is DecoratedBox && w.decoration is BoxDecoration && (w.decoration as BoxDecoration).boxShadow != null,
          ),
        );
        expect(glow, findsNothing, reason: route);
        expectSoftGlow(tester, route);
      }
      // Verify email: نفس الهالة ورا بلاطة الأيقونة
      await tester.pumpWidget(const SizedBox());
      await pumpOtp(tester);
      expectSoftGlow(tester, 'otp');
      expect(find.byType(BrandGlyph), findsNothing);
      await tester.pumpWidget(const SizedBox());
      await tester.pump(const Duration(seconds: 2));
    });

    testWidgets('the brand glyph is shared between Welcome and Log in (Hero)', (tester) async {
      await pumpAuth(tester);
      Finder hero() => find.byWidgetPredicate((w) => w is Hero && w.tag == kAuthBrandHeroTag);
      expect(hero(), findsOneWidget);
      await scrollTo(tester, find.widgetWithText(OutlinedButton, 'Log in'));
      await tester.tap(find.widgetWithText(OutlinedButton, 'Log in'));
      await tester.pumpAndSettle();
      expect(find.byType(LoginScreen), findsOneWidget);
      expect(hero(), findsOneWidget);
    });

    testWidgets('reduced motion: Welcome is static from the first frame', (tester) async {
      tester.platformDispatcher.accessibilityFeaturesTestValue = const FakeAccessibilityFeatures(disableAnimations: true);
      addTearDown(tester.platformDispatcher.clearAccessibilityFeaturesTestValue);
      usePhoneSize(tester);
      await tester.pumpWidget(await testScope(const TestApp(initialRoute: AppRoutes.welcome), signedIn: false));
      await tester.pump();
      expect(find.byType(TweenAnimationBuilder<double>), findsNothing);
      expect(tester.widgetList<BrandGlyph>(find.byType(BrandGlyph)).every((g) => g.progress == 1), isTrue);
    });

    testWidgets('Verify WhatsApp: a clear success step with the verified number', (tester) async {
      usePhoneSize(tester);
      await pumpOtp(tester);
      await tester.enterText(find.byType(TextField), '12345');
      await tester.pump(const Duration(milliseconds: 400));
      await tester.pumpAndSettle();
      expect(find.byType(SuccessIllustration), findsOneWidget);
      expect(find.text('WhatsApp number verified'), findsOneWidget);
      expect(find.text(_phone), findsOneWidget);
      expect(find.widgetWithText(FilledButton, 'Continue'), findsOneWidget);
      await tester.pumpWidget(const SizedBox());
    });
  });
}
