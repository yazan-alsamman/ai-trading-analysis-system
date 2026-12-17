// اختبارات الـ router (go_router، G2): الـ auth guard، الإقلاع (splash)، نهاية
// الجلسة، الـ shell (حالة كل تبويب)، حماية الضغطة المزدوجة، المسار المش معروف،
// تفاصيل إشارة من مسار، الـ Hero والشريط السفلي، وsheet الـ Strategy →
// Backtest → رجوع. كلها على جدول المسارات الحقيقي (appRouterProvider).


import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';

import 'package:trading_app/app/app.dart';
import 'package:trading_app/app/router/app_router.dart';
import 'package:trading_app/app/router/app_routes.dart';
import 'package:trading_app/app/shell/app_shell.dart';
import 'package:trading_app/app/shell/shell_tab.dart';
import 'package:trading_app/features/auth/auth_state.dart';
import 'package:trading_app/features/auth/views/login_screen.dart';
import 'package:trading_app/features/auth/views/register_screen.dart';
import 'package:trading_app/features/auth/views/splash_screen.dart';
import 'package:trading_app/features/auth/views/welcome_screen.dart';
import 'package:trading_app/features/community/views/expert_chat_screen.dart';
import 'package:trading_app/features/community/views/expert_dashboard_screen.dart';
import 'package:trading_app/features/help/views/legal_screen.dart';
import 'package:trading_app/features/home/views/home_screen.dart';
import 'package:trading_app/features/profile/views/profile_screen.dart';
import 'package:trading_app/features/signals/views/ai_setup_detail_screen.dart';
import 'package:trading_app/features/signals/views/signals_screen.dart';
import 'package:trading_app/features/signals/widgets/ai_setup_widgets.dart';
import 'package:trading_app/models/user_model.dart';

import '../helpers/fake_ai_setups.dart';
import '../helpers/test_app.dart';

const _user = SignedIn(UserModel(id: 'u', email: 'trader@example.com'));

/// التطبيق على الـ router الحقيقي، على [route]
Future<void> _pump(
  WidgetTester tester, {
  String route = AppRoutes.home,
  bool? signedIn = true,
  List<Override> overrides = const [],
  double height = 812,
}) async {
  usePhoneSize(tester, height: height);
  await tester.pumpWidget(await testScope(TestApp(initialRoute: route), signedIn: signedIn, overrides: overrides));
  await settleMocks(tester);
}

/// مسار الشاشة يلي فوق (مع يلي انفتح بـ push)
String _location(WidgetTester tester) => testRouter(tester).state.uri.toString();

/// قائمة الـ Home العمودية
Finder _homeList() => find
    .descendant(
      of: find.byType(HomeScreen),
      matching: find.byWidgetPredicate((w) => w is Scrollable && w.axisDirection == AxisDirection.down),
    )
    .first;

/// الشريط السفلي ظاهر (مش مخفي تحت شاشة كاملة)
Finder _visibleBar() => find.byType(NavigationBar).hitTestable();

Future<void> _openTab(WidgetTester tester, ShellTab tab) async {
  await tester.tap(
    find.descendant(of: find.byType(NavigationBar), matching: find.byType(NavigationDestination)).at(tab.index),
  );
  await tester.pumpAndSettle();
}

void main() {
  group('guard (authRedirect)', () {
    test('signed out: every protected path → /welcome; public paths stay', () {
      for (final path in [
        AppRoutes.home,
        AppRoutes.signals,
        '/assistant/market/XAU%2FUSD', // G2: an old Market link
        AppRoutes.aiSetup('s1'),
        AppRoutes.coach,
        AppRoutes.expertChat('expert-1'),
        AppRoutes.legal(LegalDocument.riskDisclosure),
      ]) {
        expect(authRedirect(path: Uri.parse(path).path, signedIn: false, sessionRestored: true), AppRoutes.welcome,
            reason: path);
      }
      for (final path in [AppRoutes.welcome, AppRoutes.login, AppRoutes.registration, AppRoutes.otpVerification]) {
        expect(authRedirect(path: path, signedIn: false, sessionRestored: true), isNull, reason: path);
      }
    });

    test('signed in: Welcome / Log in / Create account → /home; Verify email and the app stay', () {
      for (final path in AppRoutes.signedOutOnly) {
        expect(authRedirect(path: path, signedIn: true, sessionRestored: true), AppRoutes.home, reason: path);
      }
      for (final path in [AppRoutes.otpVerification, AppRoutes.home, AppRoutes.coach, AppRoutes.security]) {
        expect(authRedirect(path: path, signedIn: true, sessionRestored: true), isNull, reason: path);
      }
    });

    test('before the session is read: the splash stays, any other path goes back to it', () {
      expect(authRedirect(path: AppRoutes.splash, signedIn: true, sessionRestored: false), isNull);
      expect(authRedirect(path: AppRoutes.splash, signedIn: false, sessionRestored: false), isNull);
      expect(authRedirect(path: AppRoutes.home, signedIn: true, sessionRestored: false), AppRoutes.splash);
      expect(authRedirect(path: AppRoutes.welcome, signedIn: false, sessionRestored: false), AppRoutes.splash);
      // بعدها: جلسة → الرئيسية، بدونها → Welcome
      expect(authRedirect(path: AppRoutes.splash, signedIn: true, sessionRestored: true), AppRoutes.home);
      expect(authRedirect(path: AppRoutes.splash, signedIn: false, sessionRestored: true), AppRoutes.welcome);
      // معرض الـ design system بيفتح دايمًا
      expect(authRedirect(path: AppRoutes.designSystem, signedIn: false, sessionRestored: false), isNull);
    });

    testWidgets('signed out: a protected path opens Welcome, with no bar', (tester) async {
      await _pump(tester, route: AppRoutes.signals, signedIn: false);
      expect(find.byType(WelcomeScreen), findsOneWidget);
      expect(find.byType(SignalsScreen), findsNothing);
      expect(find.byType(NavigationBar), findsNothing);
      expect(_location(tester), AppRoutes.welcome);
    });

    for (final (route, screen) in [(AppRoutes.login, LoginScreen), (AppRoutes.registration, RegistrationScreen)]) {
      testWidgets('signed in: opening $route lands on Home', (tester) async {
        await _pump(tester, route: route);
        expect(find.byType(screen), findsNothing);
        expect(find.byType(HomeScreen), findsOneWidget);
        expect(_location(tester), AppRoutes.home);

        // ونفس الشي لو انفتح بـ push من جوّا التطبيق
        testRouter(tester).push<void>(route);
        await tester.pumpAndSettle();
        expect(find.byType(screen), findsNothing);
        expect(find.byType(HomeScreen), findsOneWidget);
      });
    }
  });

  group('cold start (real TradingApp)', () {
    // الجلسة الحقيقية: "داخل" = جلسة محفوظة على الجهاز (G3)
    Future<void> coldStart(WidgetTester tester, {required bool signedIn}) async {
      usePhoneSize(tester);
      final saved = SavedSession();
      await tester.pumpWidget(await testScope(
        const TradingApp(),
        signedIn: null,
        sessionRestored: false,
        prefs: signedIn ? saved.prefs : const {},
        secure: signedIn ? saved.secure : const {},
      ));
      await tester.pump();
      expect(find.byType(SplashScreen), findsOneWidget);
      // كل الـ splash: ولا إطار فيه Welcome (للمسجّل) ولا الـ shell (لغير المسجّل)
      for (var elapsed = 0; elapsed < SplashScreen.displayDuration.inMilliseconds; elapsed += 100) {
        await tester.pump(const Duration(milliseconds: 100));
        if (signedIn) {
          expect(find.byType(WelcomeScreen, skipOffstage: false), findsNothing, reason: '$elapsed ms');
        } else {
          expect(find.byType(AppShell, skipOffstage: false), findsNothing, reason: '$elapsed ms');
        }
      }
      await tester.pump(const Duration(milliseconds: 200));
      await tester.pumpAndSettle();
    }

    testWidgets('saved session: splash → /home, Welcome never shown', (tester) async {
      await coldStart(tester, signedIn: true);
      expect(find.byType(SplashScreen), findsNothing);
      expect(find.byType(WelcomeScreen, skipOffstage: false), findsNothing);
      expect(find.byType(HomeScreen), findsOneWidget);
      expect(_visibleBar(), findsOneWidget);
      expect(_location(tester), AppRoutes.home);
      // الرجوع ما بيرجّع للـ splash
      expect(Navigator.of(tester.element(find.byType(AppShell))).canPop(), isFalse);
    });

    testWidgets('no saved session: splash → /welcome', (tester) async {
      await coldStart(tester, signedIn: false);
      expect(find.byType(SplashScreen), findsNothing);
      expect(find.byType(WelcomeScreen), findsOneWidget);
      expect(_location(tester), AppRoutes.welcome);
      expect(Navigator.of(tester.element(find.byType(WelcomeScreen))).canPop(), isFalse);
    });
  });

  testWidgets('session end deep inside a tab (sub-screen + full-screen route) clears to /welcome', (tester) async {
    final session = StateProvider<AuthState>((ref) => _user);
    await _pump(
      tester,
      signedIn: null,
      overrides: [authStateProvider.overrideWith((ref) => ref.watch(session))],
      height: 1200,
    );
    await _openTab(tester, ShellTab.signals);
    // a sub-screen inside the tab (AI setup detail) + a full-screen route (expert chat)
    testRouter(tester).push<void>(AppRoutes.aiSetup('s1'));
    await tester.pumpAndSettle();
    testRouter(tester).push<void>(AppRoutes.expertChat('expert-1'));
    await tester.pumpAndSettle();
    expect(find.byType(ExpertChatScreen), findsOneWidget);

    ProviderScope.containerOf(tester.element(find.byType(ExpertChatScreen))).read(session.notifier).state =
        const SignedOut();
    await tester.pumpAndSettle();
    expect(find.byType(WelcomeScreen), findsOneWidget);
    expect(find.byType(AppShell, skipOffstage: false), findsNothing);
    expect(find.byType(ExpertChatScreen, skipOffstage: false), findsNothing);
    expect(Navigator.of(tester.element(find.byType(WelcomeScreen))).canPop(), isFalse);
    expect(_location(tester), AppRoutes.welcome);
  });

  group('shell', () {
    testWidgets('each tab keeps its screens and scroll when switching tabs', (tester) async {
      // G1: one gold row; a short phone with large text keeps Home scrollable
      useLargeText(tester);
      await _pump(tester, height: 560);
      // Home: سكرول لتحت
      await tester.drag(_homeList(), const Offset(0, -300));
      await tester.pumpAndSettle();
      final homeOffset = tester.state<ScrollableState>(_homeList()).position.pixels;
      expect(homeOffset, greaterThan(0));

      // Signals: شاشة تفاصيل مفتوحة جوّا التبويب (G2: شاشة الذهب انحذفت)
      final detailInSignals = AppRoutes.aiSetup('s1');
      await _openTab(tester, ShellTab.signals);
      testRouter(tester).push<void>(detailInSignals);
      await tester.pumpAndSettle();
      expect(find.byType(AiSetupDetailScreen), findsOneWidget);
      expect(_location(tester), detailInSignals);

      await _openTab(tester, ShellTab.profile);
      expect(find.byType(ProfileScreen), findsOneWidget);
      expect(find.byType(AiSetupDetailScreen), findsNothing);

      // رجوع لـ Signals: الشاشة لسّا فوق التبويب
      await _openTab(tester, ShellTab.signals);
      expect(find.byType(AiSetupDetailScreen), findsOneWidget);
      expect(_location(tester), detailInSignals);

      // رجوع لـ Home: نفس السكرول
      await _openTab(tester, ShellTab.home);
      expect(find.byType(HomeScreen), findsOneWidget);
      expect(tester.state<ScrollableState>(_homeList()).position.pixels, homeOffset);

      // Back من شاشة التفاصيل بيرجّع لتبويب Signals، مش لتبويب تاني
      await _openTab(tester, ShellTab.signals);
      await tester.binding.handlePopRoute();
      await tester.pumpAndSettle();
      expect(find.byType(AiSetupDetailScreen), findsNothing);
      expect(find.byType(SignalsScreen), findsOneWidget);
      expect(_location(tester), AppRoutes.signals);
    });

    // G2: Home is a top-level tab (the gold screen): no back arrow, nothing to pop
    testWidgets('Home is a tab root: no back arrow, Back does not leave it for another screen', (tester) async {
      await _pump(tester);
      expect(find.byType(BackButton), findsNothing);
      expect(find.byTooltip('Back'), findsNothing);
      expect(Navigator.of(tester.element(find.byType(HomeScreen))).canPop(), isFalse);
      expect(_location(tester), AppRoutes.home);
    });
  });

  // G2: the Market screen and its routes are gone; every old path lands on Home
  group('old Market paths → Home', () {
    test('legacyMarketRedirect: old market paths only', () {
      for (final path in [
        '/home/market/XAU%2FUSD',
        '/signals/market/XAU%2FUSD',
        '/assistant/market/EUR%2FUSD',
        '/community/market/XAU%2FUSD',
        '/profile/market/XAU%2FUSD',
        '/market/XAU%2FUSD',
        '/market',
      ]) {
        expect(AppRoutes.legacyMarketRedirect(path), AppRoutes.home, reason: path);
      }
      for (final path in [
        AppRoutes.home,
        AppRoutes.signals,
        AppRoutes.aiSetup('s1'),
        '/signals/s1',
        '/does-not-exist',
        '/profile/help/legal/nope',
        '/markets',
      ]) {
        expect(AppRoutes.legacyMarketRedirect(path), isNull, reason: path);
      }
    });

    for (final path in ['/home/market/XAU%2FUSD', '/signals/market/XAU%2FUSD', '/market/XAU%2FUSD']) {
      testWidgets('deep link $path opens the Home tab (never Route not found)', (tester) async {
        await _pump(tester, route: path);
        expect(find.byType(UnknownRouteScreen), findsNothing);
        expect(find.textContaining('Route not found'), findsNothing);
        expect(find.byType(HomeScreen), findsOneWidget);
        expect(_location(tester), AppRoutes.home);
        expect(tester.widget<NavigationBar>(find.byType(NavigationBar)).selectedIndex, ShellTab.home.index);
      });
    }

    testWidgets('going to an old Market path from another tab lands on the Home tab', (tester) async {
      await _pump(tester, route: AppRoutes.community);
      testRouter(tester).go('/community/market/XAU%2FUSD');
      await tester.pumpAndSettle();
      expect(find.byType(UnknownRouteScreen), findsNothing);
      expect(find.byType(HomeScreen), findsOneWidget);
      expect(_location(tester), AppRoutes.home);
    });
  });

  // Y2: no app-level plans exist (backend owner 2026-12-13): the Plans screen is
  // gone; its old paths land on Profile; expert plan paths are untouched
  group('old Plans paths → Profile', () {
    test('legacyPlansRedirect: app Plans paths only, never expert plans', () {
      for (final path in ['/profile/plans', '/profile/plans/compare', '/plans', '/plans/elite']) {
        expect(AppRoutes.legacyPlansRedirect(path), AppRoutes.profile, reason: path);
      }
      for (final path in [
        AppRoutes.profile,
        AppRoutes.security,
        AppRoutes.expertDetail('e1'),
        AppRoutes.expertDashboard(),
        AppRoutes.expertDashboardSubscribers(),
        '/community/experts/e1/plans',
        '/profiles/plans',
      ]) {
        expect(AppRoutes.legacyPlansRedirect(path), isNull, reason: path);
      }
    });

    for (final path in ['/profile/plans', '/plans']) {
      testWidgets('deep link $path opens Profile (never Route not found)', (tester) async {
        await _pump(tester, route: path);
        expect(find.byType(UnknownRouteScreen), findsNothing);
        expect(find.textContaining('Route not found'), findsNothing);
        expect(find.byType(ProfileScreen), findsOneWidget);
        expect(_location(tester), AppRoutes.profile);
      });
    }
  });

  group('unknown route', () {
    for (final path in ['/does-not-exist', '/profile/help/legal/nope', '/otp', '/signals/s1']) {
      testWidgets('$path shows the unknown-route screen', (tester) async {
        await _pump(tester, route: path);
        expect(find.byType(UnknownRouteScreen), findsOneWidget);
        expect(find.textContaining('Route not found'), findsOneWidget);
      });
    }
  });

  group('Hero tags and the bottom bar', () {
    // R7a2: the Signals tab lists real AI setups only; a past setup card opens its
    // detail inside the tab with the bar visible (was the simulated row → detail)
    testWidgets('Signals past setup card → AI setup detail: inside the tab, bar stays visible', (tester) async {
      await _pump(
        tester,
        route: AppRoutes.signals,
        height: 2000,
        overrides: aiSetupsOverrides(FakeAiSetupsServer(predictions: [predictionJson(setupId: 'p1', realizedR: 0.5)])),
      );
      await tester.tap(find.byType(AiPastSetupCard));
      await tester.pumpAndSettle();
      expect(find.byType(AiSetupDetailScreen), findsOneWidget);
      expect(_visibleBar(), findsOneWidget);
      expect(_location(tester), AppRoutes.aiSetup('p1'));
      expect(tester.widget<NavigationBar>(find.byType(NavigationBar)).selectedIndex, ShellTab.signals.index);
    });

    for (final (route, screen) in [
      (AppRoutes.welcome, WelcomeScreen),
      (AppRoutes.login, LoginScreen),
      (AppRoutes.registration, RegistrationScreen),
    ]) {
      testWidgets('full screen, no bar: $route', (tester) async {
        await _pump(tester, route: route, signedIn: false);
        expect(find.byType(screen), findsOneWidget);
        expect(find.byType(NavigationBar), findsNothing);
      });
    }

    testWidgets('R6c: the expert chat route opens the real chat screen (no redirect); back closes it', (tester) async {
      await _pump(tester, route: AppRoutes.community);
      testRouter(tester).push<void>(AppRoutes.expertChat('expert-1'));
      await settleMocks(tester);
      expect(find.byType(ExpertChatScreen), findsOneWidget);
      expect(_location(tester), AppRoutes.expertChat('expert-1'));

      await tester.binding.handlePopRoute();
      await tester.pumpAndSettle();
      expect(find.byType(ExpertChatScreen), findsNothing);
      expect(tester.takeException(), isNull);
    });

    testWidgets('R6c: the expert dashboard route is for Expert accounts only (others land on the tab root)',
        (tester) async {
      await _pump(tester, route: AppRoutes.profile);
      testRouter(tester).push<void>(AppRoutes.expertDashboard());
      await settleMocks(tester);
      expect(find.byType(ExpertDashboardScreen), findsNothing);
      expect(_location(tester), AppRoutes.profile);
    });
  });
}
