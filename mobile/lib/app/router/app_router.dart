import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../core/debug_tools.dart';
import '../../core/theme/theme_context.dart';
import '../../dev/design_system_screen.dart';
import '../../features/expert_studio/views/expert_studio_screen.dart';
import '../../features/expert_studio/views/studio_earnings_screen.dart';
import '../../features/expert_studio/views/studio_plans_screen.dart';
import '../../features/expert_studio/views/studio_profile_screen.dart';
import '../../features/apex/views/apex_hub_screen.dart';
import '../../features/calendar/views/calendar_event_screen.dart';
import '../../features/calendar/views/calendar_screen.dart';
import '../../features/volatility/views/volatility_screen.dart';
import '../../features/assistant/views/assistant_screen.dart';
import '../../features/assistant/views/chart_analysis_screen.dart';
import '../../features/signal_detector/views/signal_check_result_screen.dart';
import '../../features/signal_detector/views/signal_detector_screen.dart';
import '../../features/auth/auth_state.dart';
import '../../features/auth/view_models/auth_view_models.dart' show OtpPurpose;
import '../../features/auth/views/login_code_screen.dart';
import '../../features/auth/views/login_screen.dart';
import '../../features/auth/views/otp_screen.dart';
import '../../features/auth/views/register_screen.dart';
import '../../features/auth/views/splash_screen.dart';
import '../../features/auth/views/welcome_screen.dart';
import '../../features/community/views/community_screen.dart';
import '../../features/community/view_models/expert_chat_view_model.dart';
import '../../features/community/views/expert_chat_screen.dart';
import '../../features/community/views/expert_dashboard_screen.dart';
import '../../features/community/views/expert_subscribers_screen.dart';
import '../../features/community/views/expert_detail_screen.dart';
import '../../features/follows/models/follow_models.dart';
import '../../features/follows/views/follow_list_screen.dart';
import '../../features/follows/views/public_profile_screen.dart';
import '../../features/help/views/help_about_screen.dart';
import '../../features/help/views/legal_screen.dart';
import '../../features/home/views/home_screen.dart';
import '../../features/ai_trades/views/ai_trades_screen.dart';
import '../../features/coach/views/coach_screen.dart';
import '../../features/coach/views/coach_session_screen.dart';
import '../../features/paper/views/paper_screen.dart';
import '../../features/triad/views/triad_screen.dart';
import '../../features/triad/views/triad_setup_screen.dart';
import '../../features/strategy_lab/views/backtest_compare_screen.dart';
import '../../features/strategy_lab/views/backtest_result_screen.dart';
import '../../features/strategy_lab/views/community_strategies_screen.dart';
import '../../features/strategy_lab/views/custom_strategy_editor_screen.dart';
import '../../features/strategy_lab/views/strategy_lab_screen.dart';
import '../../features/strategy_signals/views/active_strategies_screen.dart';
import '../../features/recommendations/views/recommendations_screen.dart';
import '../../features/strategy_signals/views/strategy_signals_screen.dart';
import '../../features/news/views/article_reader_screen.dart';
import '../../features/news/views/news_detail_screen.dart';
import '../../features/notifications/widgets/notifications_live_scope.dart';
import '../../features/notifications/views/notification_preferences_screen.dart';
import '../../features/notifications/views/notifications_screen.dart';
import '../../features/notifications/widgets/push_registration_scope.dart';
import '../../features/profile/views/edit_profile_screen.dart';
import '../../features/profile/views/profile_screen.dart';
import '../../features/profile/views/security_screen.dart';
import '../../features/api_keys/views/api_key_usage_screen.dart';
import '../../features/api_keys/views/api_keys_screen.dart';
import '../../features/risk/views/risk_limits_screen.dart';
import '../../features/settings/views/settings_screen.dart';
import '../../features/signals/views/ai_setup_detail_screen.dart';
import '../../features/signals/views/signals_screen.dart';
import '../../features/trader_report/views/my_trades_screen.dart';
import '../../features/trader_report/views/trader_analysis_screen.dart';
import '../../features/trader_report/views/trader_report_screen.dart';
import '../../core/database/user_cache_guard.dart';
import '../../models/user_model.dart';
import '../shell/app_shell.dart';
import '../shell/shell_tab.dart';
import 'app_routes.dart';
import 'navigator_key.dart';

/// معرض الـ design system (debug بس): `--dart-define=DESIGN_GALLERY=true`
const _openDesignGallery = bool.fromEnvironment('DESIGN_GALLERY');

// ═══════════════════════════════════════════════════════════
// App Router - go_router
// ═══════════════════════════════════════════════════════════
//
// - الـ GoRouter بينبنى مرة وحدة (ما بينعاد بناؤه): الـ redirect بيقرأ الجلسة
//   بـ ref.read، و[_RouterRefresh] بيخبّره يعيد التقييم لما الجلسة تخلص أو لما
//   الـ splash يخلص قراءة الجلسة المحفوظة.
// - الـ shell = StatefulShellRoute.indexedStack: 5 فروع، كل فرع إلو navigator
//   (حالته وسكروله محفوظين، بينبنى أول ما ينفتح). الشاشات الفرعية جوّا فرعها
//   (الشريط السفلي ظاهر والـ Hero بنفس الـ navigator)، إلا يلي لازم تغطي الشاشة
//   كلها: الدخول ومحادثة الخبير.
final appRouterProvider = Provider<GoRouter>((ref) {
  final refresh = _RouterRefresh();
  ref.listen<AuthState>(authStateProvider, (previous, next) {
    // نهاية الجلسة بس (مش الدخول): حساب جديد لازم يكمّل لـ /otp، والدخول
    // بيروح عالرئيسية من شاشته (pushHomeAndClearStack)
    if ((previous?.isSignedIn ?? false) && !next.isSignedIn) refresh.notify();
  });
  ref.listen<bool>(sessionRestoredProvider, (_, __) => refresh.notify());
  // R10b: معرض الـ design system بنسخ الـ debug بس (بالـ release المسار مش موجود)
  final debugTools = ref.read(debugToolsEnabledProvider);

  final router = GoRouter(
    navigatorKey: appNavigatorKey,
    initialLocation: debugTools && _openDesignGallery ? AppRoutes.designSystem : AppRoutes.splash,
    refreshListenable: refresh,
    redirect: (context, state) =>
        authRedirect(
          path: state.uri.path,
          signedIn: ref.read(authStateProvider).isSignedIn,
          sessionRestored: ref.read(sessionRestoredProvider),
        ) ??
        // G2: مسارات شاشة الأداة القديمة → الـ Home (شاشة الذهب)
        AppRoutes.legacyMarketRedirect(state.uri.path) ??
        // Y2: شاشة Plans انحذفت → Profile
        AppRoutes.legacyPlansRedirect(state.uri.path),
    errorBuilder: (context, state) => UnknownRouteScreen(routeName: state.uri.toString()),
    routes: _routes(debugTools: debugTools),
  );
  ref.onDispose(() {
    router.dispose();
    refresh.dispose();
  });
  return router;
});

/// الـ auth guard (دالة صافية حتى تنختبر لحالها):
/// - الـ splash بيضل لحد ما تنقرأ الجلسة المحفوظة، بعدها: جلسة → /home، بدونها
///   → /welcome (المسجّل ما بيشوف Welcome أبدًا عند الإقلاع).
/// - قبل قراءة الجلسة أي مسار تاني بيرجع للـ splash (إلا معرض الـ design system).
/// - بدون جلسة: أي مسار محمي → /welcome. مع جلسة: Welcome / Log in / Create
///   account → /home.
String? authRedirect({required String path, required bool signedIn, required bool sessionRestored}) {
  if (path == AppRoutes.splash) {
    if (!sessionRestored) return null;
    return signedIn ? AppRoutes.home : AppRoutes.welcome;
  }
  if (path == AppRoutes.designSystem) return null;
  if (!sessionRestored) return AppRoutes.splash;
  if (!signedIn && !AppRoutes.publicRoutes.contains(path)) return AppRoutes.welcome;
  if (signedIn && AppRoutes.signedOutOnly.contains(path)) return AppRoutes.home;
  return null;
}

/// الـ refreshListenable: بيخبّر الـ router يعيد الـ redirect بدون ما ينعاد بناؤه
class _RouterRefresh extends ChangeNotifier {
  void notify() => notifyListeners();
}

List<RouteBase> _routes({required bool debugTools}) => [
      // ── بدون جلسة: الـ navigator الجذر، بدون شريط سفلي ─────────
      GoRoute(path: AppRoutes.splash, builder: (context, state) => const SplashScreen()),
      GoRoute(path: AppRoutes.welcome, pageBuilder: (context, state) => _authPage(state, const WelcomeScreen())),
      GoRoute(
        path: AppRoutes.registration,
        pageBuilder: (context, state) => _authPage(state, const RegistrationScreen()),
      ),
      GoRoute(path: AppRoutes.login, pageBuilder: (context, state) => _authPage(state, const LoginScreen())),
      GoRoute(
        path: AppRoutes.loginWithCode,
        pageBuilder: (context, state) => _authPage(state, const LoginCodeScreen()),
      ),
      GoRoute(
        path: AppRoutes.otpVerification,
        pageBuilder: (context, state) {
          final phone = state.uri.queryParameters['phone'];
          if (phone == null || phone.isEmpty) return _unknownPage(state);
          final query = state.uri.queryParameters;
          final login = query['purpose'] == 'login';
          return _authPage(
            state,
            OtpVerificationScreen(
              phone: phone,
              fromSettings: query['from'] == 'settings',
              purpose: login ? OtpPurpose.login : OtpPurpose.verifyPhone,
              sentResendIn: login ? int.tryParse(query['resend'] ?? '') : null,
            ),
          );
        },
      ),
      if (debugTools) GoRoute(path: AppRoutes.designSystem, builder: (context, state) => const DesignSystemScreen()),
      // R6c: محادثة بمعرّفها (لوحة الخبير، إشعار) - شاشة كاملة فوق الـ shell
      GoRoute(
        path: '/conversations/:id',
        builder: (context, state) => ExpertChatScreen(target: ChatTarget.conversation(state.pathParameters['id']!)),
      ),

      // ── الـ shell: 5 فروع (نفس ترتيب ShellTab) ────────────────
      StatefulShellRoute.indexedStack(
        builder: (context, state, navigationShell) =>
            NotificationsLiveScope(
              child: PushRegistrationScope(child: AppShell(navigationShell: navigationShell)),
            ),
        branches: [
          StatefulShellBranch(
            routes: [
              GoRoute(
                path: AppRoutes.home,
                builder: (context, state) => const HomeScreen(),
                routes: [
                  _aiSetupRoute(),
                  GoRoute(path: 'notifications', builder: (context, state) => const NotificationsScreen()),
                  // MOBILE-VOLATILITY: حركة الذهب المتوقعة اليوم
                  GoRoute(path: 'volatility', builder: (context, state) => const VolatilityScreen()),
                  // MOBILE-CALENDAR: التقويم → تفاصيل حدث
                  GoRoute(
                    path: 'calendar',
                    builder: (context, state) => const CalendarScreen(),
                    routes: [
                      GoRoute(
                        path: ':eventKey',
                        builder: (context, state) => CalendarEventScreen(eventKey: state.pathParameters['eventKey']!),
                      ),
                    ],
                  ),
                ],
              ),
            ],
          ),
          StatefulShellBranch(
            routes: [
              GoRoute(
                path: AppRoutes.signals,
                builder: (context, state) => const SignalsScreen(),
                routes: [
                  GoRoute(
                    path: 'apex',
                    builder: (context, state) => const ApexHubScreen(),
                  ),
                  GoRoute(
                    path: 'coach',
                    builder: (context, state) => const CoachScreen(),
                    routes: [
                      GoRoute(
                        path: ':sessionId',
                        builder: (context, state) => CoachSessionScreen(sessionId: state.pathParameters['sessionId']!),
                      ),
                    ],
                  ),
                  _aiTradesRoute(),
                  // MOBILE-PAPER: حساب التدريب (+ صفقة / أمر من إشعار)
                  GoRoute(
                    path: 'paper',
                    builder: (context, state) => PaperScreen(
                      focusPositionId: state.uri.queryParameters['position'],
                      focusOrderId: state.uri.queryParameters['order'],
                    ),
                  ),
                  // MOBILE-TRIAD: صفقات TRIAD (المفتوحة / المغلقة) → صفقة وحدة
                  GoRoute(
                    path: 'triad',
                    builder: (context, state) => const TriadScreen(),
                    routes: [
                      GoRoute(
                        path: ':setupId',
                        builder: (context, state) => TriadSetupScreen(setupId: state.pathParameters['setupId']!),
                      ),
                    ],
                  ),
                  // MOBILE-TRADER-REPORT: "صفقاتي" → التحليل / تقرير محفوظ ('analyse' قبل ':reportId')
                  GoRoute(
                    path: 'my-trades',
                    builder: (context, state) => const MyTradesScreen(),
                    routes: [
                      GoRoute(path: 'analyse', builder: (context, state) => const TraderAnalysisScreen()),
                      GoRoute(
                        path: ':reportId',
                        builder: (context, state) => TraderReportScreen(
                          reportId: state.pathParameters['reportId']!,
                          fresh: state.uri.queryParameters['fresh'] == '1',
                        ),
                      ),
                    ],
                  ),
                  GoRoute(
                    path: 'strategy-lab',
                    builder: (context, state) => const StrategyLabScreen(),
                    routes: [
                      GoRoute(
                        path: 'compare',
                        builder: (context, state) => BacktestCompareScreen(
                          ids: (state.uri.queryParameters['ids'] ?? '').split(',').where((id) => id.isNotEmpty).toList(),
                        ),
                      ),
                      GoRoute(
                        path: 'backtests/:backtestId',
                        builder: (context, state) => BacktestResultScreen(backtestId: state.pathParameters['backtestId']!),
                      ),
                      GoRoute(
                        path: 'custom/new',
                        builder: (context, state) => const CustomStrategyEditorScreen(),
                      ),
                      GoRoute(
                        path: 'custom/:strategyId/edit',
                        builder: (context, state) => CustomStrategyEditorScreen(strategyId: state.pathParameters['strategyId']!),
                      ),
                      // Prompt 15: معرض المجتمع
                      GoRoute(
                        path: 'community',
                        builder: (context, state) => const CommunityStrategiesScreen(),
                      ),
                      // MOBILE-07: التفعيلات وإشاراتها
                      GoRoute(
                        path: 'active',
                        builder: (context, state) => const ActiveStrategiesScreen(),
                      ),
                      GoRoute(
                        path: 'signals',
                        builder: (context, state) => StrategySignalsScreen(
                          highlightSignalId: state.uri.queryParameters['signal'],
                          fromRecommendations: state.uri.queryParameters['from'] == 'reco',
                        ),
                      ),
                    ],
                  ),
                  // MOBILE-08: «مقترحات لك» كاملة + «استراتيجيات تناسب السوق الآن»
                  GoRoute(path: 'for-you', builder: (context, state) => const RecommendationsScreen()),
                  _aiSetupRoute(),
                ],
              ),
            ],
          ),
          StatefulShellBranch(
            routes: [
              GoRoute(
                path: AppRoutes.assistant,
                builder: (context, state) => const AssistantScreen(),
                routes: [
                  _aiSetupRoute(),
                  // R7b: نتيجة تحليل صورة الشارت
                  GoRoute(
                    path: 'chart-analysis/:id',
                    builder: (context, state) => ChartAnalysisScreen(analysisId: state.pathParameters['id']!),
                  ),
                  // فحص مصداقية توصية + نتيجة فحص من الجلسة
                  GoRoute(
                    path: 'signal-check',
                    builder: (context, state) => const SignalDetectorScreen(),
                    routes: [
                      GoRoute(
                        path: ':id',
                        builder: (context, state) => SignalCheckResultScreen(checkId: state.pathParameters['id']!),
                      ),
                    ],
                  ),
                ],
              ),
            ],
          ),
          StatefulShellBranch(
            routes: [
              GoRoute(
                path: AppRoutes.community,
                builder: (context, state) => const CommunityScreen(),
                routes: [
                  GoRoute(
                    path: 'news/:id',
                    builder: (context, state) => NewsDetailScreen(articleId: state.pathParameters['id']!),
                    routes: [
                      // N1: قارئ المقال = شاشة كاملة بدون شريط سفلي (الجذر)
                      GoRoute(
                        path: 'read',
                        parentNavigatorKey: appNavigatorKey,
                        builder: (context, state) => ArticleReaderScreen(articleId: state.pathParameters['id']!),
                      ),
                    ],
                  ),
                  _aiSetupRoute(),
                  // R8: ملف خبير حقيقي
                  GoRoute(
                    path: 'experts/:id',
                    builder: (context, state) => ExpertDetailScreen(expertId: state.pathParameters['id']!),
                    routes: [
                      // R6c: محادثة = شاشة كاملة بدون شريط سفلي (الجذر)
                      GoRoute(
                        path: 'chat',
                        parentNavigatorKey: appNavigatorKey,
                        builder: (context, state) =>
                            ExpertChatScreen(target: ChatTarget.expert(state.pathParameters['id']!)),
                      ),
                    ],
                  ),
                  // R6c: الخبير بيفتح ملفه من Experts → لوحته
                  _expertDashboardRoute(),
                  _expertStudioRoute(),
                  // Prompt 11: ملف عام
                  _userProfileRoute(),
                ],
              ),
            ],
          ),
          StatefulShellBranch(
            routes: [
              GoRoute(
                path: AppRoutes.profile,
                builder: (context, state) => const ProfileScreen(),
                routes: [
                  GoRoute(path: 'edit', builder: (context, state) => const EditProfileScreen()),
                  GoRoute(
                    path: 'security',
                    builder: (context, state) => const SecurityScreen(),
                    routes: [
                      // Prompt 22: مفاتيح API + استخدام مفتاح
                      GoRoute(
                        path: 'api-keys',
                        builder: (context, state) => const ApiKeysScreen(),
                        routes: [
                          GoRoute(
                            path: ':keyId/usage',
                            builder: (context, state) => ApiKeyUsageScreen(keyId: state.pathParameters['keyId']!),
                          ),
                        ],
                      ),
                    ],
                  ),
                  // Prompt 11: ملف عام + "أتابعهم" / "يتابعونني"
                  _userProfileRoute(),
                  GoRoute(
                    path: 'follows/:kind',
                    builder: (context, state) {
                      final kind = FollowListKind.fromPath(state.pathParameters['kind']);
                      if (kind == null) return UnknownRouteScreen(routeName: state.uri.toString());
                      return FollowListScreen(kind: kind);
                    },
                  ),
                  _expertDashboardRoute(),
                  _expertStudioRoute(),
                  // R9: مجموعة "Trading" بـ Profile (USER DECISION 2026-12-13)
                  GoRoute(path: 'risk-limits', builder: (context, state) => const RiskLimitsScreen()),
                  _aiTradesRoute(),
                  GoRoute(
                    path: 'notifications',
                    builder: (context, state) => const NotificationPreferencesScreen(),
                  ),
                  GoRoute(path: 'settings', builder: (context, state) => const SettingsScreen()),
                  GoRoute(
                    path: 'help',
                    builder: (context, state) => const HelpAboutScreen(),
                    routes: [
                      GoRoute(
                        path: 'legal/:document',
                        builder: (context, state) {
                          final document = LegalDocument.values.asNameMap()[state.pathParameters['document']];
                          if (document == null) return UnknownRouteScreen(routeName: state.uri.toString());
                          return LegalScreen(document: document);
                        },
                      ),
                    ],
                  ),
                ],
              ),
            ],
          ),
        ],
      ),
    ];

/// R6c: لوحة الخبير (Profile + Community). لغير الخبير المسار بيرجع لجذر التبويب.
/// "View all" = كل المحادثات؛ "preview" = ملفك متل ما بيشوفه المتداول.
GoRoute _expertDashboardRoute() => GoRoute(
      path: 'expert-dashboard',
      redirect: (context, state) {
        final auth = ProviderScope.containerOf(context, listen: false).read(authStateProvider);
        final expert = auth is SignedIn && auth.user.role == UserRole.expert;
        if (expert) return null;
        return AppRoutes.tab(AppRoutes.tabOf(state.uri.path) ?? ShellTab.profile);
      },
      builder: (context, state) => const ExpertDashboardScreen(),
      routes: [
        GoRoute(path: 'messages', builder: (context, state) => const ExpertConversationsScreen()),
        // R6e: مشتركينك (`GET /me/subscribers`)
        GoRoute(path: 'subscribers', builder: (context, state) => const ExpertSubscribersScreen()),
        GoRoute(
          path: 'preview',
          builder: (context, state) => Consumer(
            builder: (context, ref, _) => ExpertDetailScreen(expertId: ref.watch(cacheOwnerProvider)),
          ),
        ),
      ],
    );

/// MOBILE-EXPERT-STUDIO: استوديو الخبير (الملف، الخطط، الأرباح). لغير الخبير
/// المسار بيرجع لجذر التبويب (نفس حارس لوحة الخبير).
GoRoute _expertStudioRoute() => GoRoute(
      path: 'expert-studio',
      redirect: (context, state) {
        final auth = ProviderScope.containerOf(context, listen: false).read(authStateProvider);
        final expert = auth is SignedIn && auth.user.role == UserRole.expert;
        if (expert) return null;
        return AppRoutes.tab(AppRoutes.tabOf(state.uri.path) ?? ShellTab.profile);
      },
      builder: (context, state) => const ExpertStudioScreen(),
      routes: [
        GoRoute(path: 'profile', builder: (context, state) => const StudioProfileScreen()),
        GoRoute(
          path: 'plans',
          builder: (context, state) => const StudioPlansScreen(),
          routes: [
            GoRoute(path: 'new', builder: (context, state) => const StudioPlanEditorScreen()),
            GoRoute(
              path: ':id',
              builder: (context, state) => StudioPlanEditorScreen(planId: state.pathParameters['id']),
            ),
          ],
        ),
        GoRoute(path: 'earnings', builder: (context, state) => const StudioEarningsScreen()),
      ],
    );

/// Prompt 11: ملف عام (`users/:id`) بفرعي Community / Profile
GoRoute _userProfileRoute() => GoRoute(
      path: 'users/:id',
      builder: (context, state) => PublicProfileScreen(userId: state.pathParameters['id']!),
    );

/// MOBILE-AI-TRADES: "صفقات الذكاء الاصطناعي التي أخذتها" (`ai-trades`) بفرعي Signals /
/// Profile، وتفاصيل setup منها تحتها
GoRoute _aiTradesRoute() => GoRoute(
      path: 'ai-trades',
      builder: (context, state) => const AiTradesScreen(),
      routes: [_aiSetupRoute()],
    );

/// R7a: تفاصيل AI setup (`ai-setup/:id`) بفروع Home / Signals / Assistant / Community
GoRoute _aiSetupRoute() => GoRoute(
      path: 'ai-setup/:id',
      builder: (context, state) => AiSetupDetailScreen(setupId: state.pathParameters['id']!),
      routes: [
        // R9: "Edit my limits" / "Set" من قسم الحجم؛ الحفظ بيرجع لنفس الـ setup
        GoRoute(
          path: 'risk-limits',
          builder: (context, state) => const RiskLimitsScreen(fromSetup: true),
        ),
      ],
    );

/// انتقال شاشات الدخول (Welcome / Log in / Create account / Verify email):
/// fade + طلوع خفيف 3% بدل الانزلاق الجانبي، حتى الخلفية تضل "وحدة" والشعار
/// (Hero) يطير بينها. مع "تقليل الحركة" الشاشة بتطلع فورًا.
CustomTransitionPage<void> _authPage(GoRouterState state, Widget child) => CustomTransitionPage<void>(
      key: state.pageKey,
      child: child,
      transitionDuration: AppMotion.page,
      reverseTransitionDuration: AppMotion.medium,
      transitionsBuilder: (context, animation, _, page) {
        if (context.reduceMotion) return page;
        final curved = CurvedAnimation(parent: animation, curve: AppMotion.out, reverseCurve: AppMotion.exit);
        return FadeTransition(
          opacity: curved,
          child: SlideTransition(
            position: Tween(begin: const Offset(0, 0.03), end: Offset.zero).animate(curved),
            child: page,
          ),
        );
      },
    );

Page<void> _unknownPage(GoRouterState state) =>
    MaterialPage<void>(key: state.pageKey, child: UnknownRouteScreen(routeName: state.uri.toString()));

/// شاشة بديلة بسيطة لمسار مش معروف (أو بارامتر ناقص/غلط) - بدل ما التطبيق
/// يطيح بصمت. هي الـ errorBuilder تبع الـ router.
class UnknownRouteScreen extends StatelessWidget {
  const UnknownRouteScreen({super.key, this.routeName});

  final String? routeName;

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      body: Center(
        child: Text('Route not found: ${routeName ?? '(unknown)'}'),
      ),
    );
  }
}
