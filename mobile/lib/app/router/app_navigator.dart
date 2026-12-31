import 'package:flutter/scheduler.dart';
import 'package:flutter/widgets.dart';
import 'package:go_router/go_router.dart';

import '../../features/help/views/legal_screen.dart';
import '../shell/shell_tab.dart';
import 'app_routes.dart';

export 'app_routes.dart';
export 'navigator_key.dart';
export '../shell/shell_tab.dart';

// ═══════════════════════════════════════════════════════════
// App Navigator - دوال تنقّل نظيفة ومحدَّدة النوع (فوق go_router)
// ═══════════════════════════════════════════════════════════
//
// امتداد (Extension) على [BuildContext] بيوفر دالة تنقّل واحدة لكل شاشة،
// فالشاشات ما بتعرف شو المسار ولا شلون بينبنى - بس "بدي روح عالـ Market".
// - Type-safe: `context.pushOtpVerification(phone: ...)` ما بيسمح تنسى
//   تمرر `phone` أو تمرره بنوع غلط.
// - كل المسارات مركزية (app_routes.dart + جدولها بـ app_router.dart).
// - push = فوق الشاشة الحالية (جوّا فرع التبويب أو على الجذر حسب جدول
//   الـ routes)، go = يبدّل الشجرة كلها (دخول، تبويب).
extension AppNavigator on BuildContext {
  GoRouter get _router => GoRouter.of(this);

  /// التبويب يلي المستخدم فيه هلق (من المسار الأساسي، بدون الـ push فوقه)
  ShellTab get _currentTab => AppRoutes.tabOf(_router.routerDelegate.currentConfiguration.uri.path) ?? ShellTab.home;

  /// هالـ context على الشاشة يلي فوق؟ (مش تحت شاشة أو sheet تانية، بأي
  /// navigator: فرع التبويب أو الجذر). أساس حماية الضغطة المزدوجة.
  bool get isTopmostRoute {
    BuildContext? current = this;
    while (current != null) {
      final route = ModalRoute.of(current);
      if (route == null) return true;
      if (!route.isCurrent) return false;
      // الـ route يلي فيها هالـ navigator (فرع جوّا الـ shell → صفحة الـ shell بالجذر)
      current = route.navigator?.context;
    }
    return true;
  }

  /// حماية الضغطة المزدوجة: ضغطة تانية قبل ما الشاشة الجديدة تطلع (أو وهي
  /// مش فوق) بتنتجاهل. go_router بيبني الصفحة بالإطار الجاي، فمنقفل لحد آخره.
  bool _claimPush() {
    if (_pushPending || !isTopmostRoute) return false;
    _pushPending = true;
    SchedulerBinding.instance
      ..addPostFrameCallback((_) => _pushPending = false)
      ..ensureVisualUpdate();
    return true;
  }

  // ── Shell tabs ────────────────────────────────────────────

  /// يختار [tab] (نفس زر الرجوع بالنظام من جذر تبويب): جوّا الـ shell التبويب
  /// بيرجع بحالته وشاشاته؛ من شاشة فوق الـ shell (الجذر) بيسكّرها ويفتح جذر التبويب.
  void goToTab(ShellTab tab) {
    final shell = StatefulNavigationShell.maybeOf(this);
    if (shell != null) {
      shell.goBranch(tab.index);
    } else {
      _router.go(AppRoutes.tab(tab));
    }
  }

  // ── Auth ──────────────────────────────────────────────────

  /// Log in - [replace] من شاشة Create account (حتى الرجوع يوصل لـ Welcome)
  Future<void> pushLogin({bool replace = false}) =>
      replace ? _router.pushReplacement<void>(AppRoutes.login) : _router.push<void>(AppRoutes.login);

  /// Create account - [replace] من شاشة Log in
  Future<void> pushRegistration({bool replace = false}) =>
      replace ? _router.pushReplacement<void>(AppRoutes.registration) : _router.push<void>(AppRoutes.registration);

  /// "الدخول بكود واتساب" من Log in (خطوة الرقم)
  Future<void> pushLoginWithCode() async {
    if (!_claimPush()) return;
    await _router.push<void>(AppRoutes.loginWithCode);
  }

  /// خطوة الكود بعد ما انبعت ([resendIn] ثواني لإعادة الإرسال)
  Future<void> pushOtpLogin({required String phone, int? resendIn}) =>
      _router.push<void>(AppRoutes.otpLogin(phone, resendIn: resendIn));

  /// من Create account للتحقق من البريد
  Future<void> pushOtpVerification({required String phone, bool fromSettings = false}) =>
      _router.push<void>(AppRoutes.otp(phone, fromSettings: fromSettings));

  /// دخول ناجح (Login أو OTP) - بيبدّل الشجرة كلها بالهوم، حتى زر الرجوع ما
  /// يرجّع المستخدم لشاشات الدخول بعد ما دخل
  Future<void> pushHomeAndClearStack() async => _router.go(AppRoutes.home);

  // ── Markets ───────────────────────────────────────────────

  /// G2: الـ Home = شاشة الذهب (شاشة الأداة انحذفت). كل مدخل كان يفتحها
  /// (سعر رأس Signals، إشعار تنبيه سعر، صف تنبيه، وسم أداة بخبر / منشور) بيروح
  /// لتبويب Home على جذره. من أي تبويب أو من شاشة فوق الـ shell.
  void goToGold() => _router.go(AppRoutes.home);

  // ── Signals ───────────────────────────────────────────────

  /// R7a: تفاصيل AI setup (قسم Signals، شاشة الأداة، إشعار `ai_setup`) - جوّا
  /// التبويب الحالي، نفس حماية الضغطة المزدوجة.
  Future<void> pushAiSetup(String setupId) async {
    if (!_claimPush()) return;
    await _router.push<void>(AppRoutes.aiSetup(setupId, tab: _currentTab));
  }

  /// R7b: نتيجة تحليل صورة الشارت (من كرتها بالمحادثة) - نفس حماية الضغطة المزدوجة
  Future<void> pushChartAnalysis(String analysisId) async {
    if (!_claimPush()) return;
    await _router.push<void>(AppRoutes.chartAnalysis(analysisId));
  }

  /// فحص توصية (كرت الأداة بتبويب Assistant) - نفس حماية الضغطة المزدوجة
  Future<void> pushSignalCheck() async {
    if (!_claimPush()) return;
    await _router.push<void>(AppRoutes.signalCheck);
  }

  /// نتيجة فحص من الجلسة (بعد الفحص، أو من "آخر الفحوص")
  Future<void> pushSignalCheckResult(String checkId) async {
    if (!_claimPush()) return;
    await _router.push<void>(AppRoutes.signalCheckResult(checkId));
  }

  /// R7c: مختبر الاستراتيجيات من تبويب Signals
  Future<void> pushStrategyLab() async {
    if (!_claimPush()) return;
    await _router.push<void>(AppRoutes.strategyLab);
  }

  /// R7c: نتيجة اختبار سابق (من المختبر)
  Future<void> pushBacktestResult(String backtestId) async {
    if (!_claimPush()) return;
    await _router.push<void>(AppRoutes.backtestResult(backtestId));
  }

  /// MOBILE-14: «مقارنة الاختبارات» (2–6 مكتملة، بترتيب الاختيار)
  Future<void> pushBacktestCompare(List<String> ids) async {
    if (!_claimPush()) return;
    await _router.push<void>(AppRoutes.backtestCompareOf(ids));
  }

  /// R7d: إنشاء استراتيجية ([strategyId] null) أو تعديل قواعدها - نفس حماية الضغطة المزدوجة
  Future<void> pushCustomStrategyEditor({String? strategyId}) async {
    if (!_claimPush()) return;
    await _router.push<Object?>(strategyId == null ? AppRoutes.customStrategyNew : AppRoutes.customStrategyEdit(strategyId));
  }

  /// Prompt 15: «استراتيجيات المجتمع» (من «استراتيجياتي» بالمختبر)
  Future<void> pushCommunityStrategies() async {
    if (!_claimPush()) return;
    await _router.push<void>(AppRoutes.communityStrategies);
  }

  /// MOBILE-07: «استراتيجياتي المفعّلة» (من المختبر)
  Future<void> pushActiveStrategies() async {
    if (!_claimPush()) return;
    await _router.push<void>(AppRoutes.activeStrategies);
  }

  /// MOBILE-07: «إشارات استراتيجياتي» (من المختبر / من «استراتيجياتي المفعّلة»).
  /// MOBILE-08: [signalId] = الإشارة من كرت «مقترحات لك» (بتتميّز متل الإشعار).
  Future<void> pushStrategySignals({String? signalId}) async {
    if (!_claimPush()) return;
    await _router.push<void>(AppRoutes.strategySignals(signalId: signalId, fromRecommendations: signalId != null));
  }

  /// MOBILE-08: «مقترحات لك» كاملة (من قسمها بتبويب Signals)
  Future<void> pushRecommendations() async {
    if (!_claimPush()) return;
    await _router.push<void>(AppRoutes.recommendations);
  }

  /// MOBILE-07: إشعار `signal` (`screen = signal`): تبويب Signals → المختبر →
  /// الإشارات، مع تمييز [signalId]. من أي تبويب أو من شاشة فوق الـ shell.
  void goToStrategySignal(String signalId) => _router.go(AppRoutes.strategySignals(signalId: signalId));

  /// GOLD APEX v5.06 — مركز الإشارات الحية والرادار وملف المتداول
  Future<void> pushApex() async {
    if (!_claimPush()) return;
    await _router.push<void>(AppRoutes.apex);
  }

  /// المدرّب التدريبي من تبويب Signals
  Future<void> pushCoach() async {
    if (!_claimPush()) return;
    await _router.push<void>(AppRoutes.coach);
  }

  /// جلسة مدرّب (بعد "ابدأ"، أو من قائمة جلساتك)
  Future<void> pushCoachSession(String sessionId) async {
    if (!_claimPush()) return;
    await _router.push<void>(AppRoutes.coachSession(sessionId));
  }

  /// MOBILE-PAPER: حساب التدريب (Signals، Profile)، أو صفقة / أمر منه (إشعار `paper_trade`)
  Future<void> pushPaper({String? positionId, String? orderId}) async {
    if (!_claimPush()) return;
    await _router.push<void>(
      positionId == null && orderId == null ? AppRoutes.paper : AppRoutes.paperFocus(positionId: positionId, orderId: orderId),
    );
  }

  /// MOBILE-TRIAD: صفقات TRIAD من قسمها بتبويب Signals
  Future<void> pushTriad() async {
    if (!_claimPush()) return;
    await _router.push<void>(AppRoutes.triad);
  }

  /// MOBILE-TRIAD: تفاصيل صفقة TRIAD
  Future<void> pushTriadSetup(String setupId) async {
    if (!_claimPush()) return;
    await _router.push<void>(AppRoutes.triadSetup(setupId));
  }

  /// MOBILE-TRADER-REPORT: "صفقاتي" من كرت "تحليل صفقاتي" بتبويب Signals
  Future<void> pushMyTrades() async {
    if (!_claimPush()) return;
    await _router.push<void>(AppRoutes.myTrades);
  }

  /// MOBILE-AI-TRADES: "صفقات الذكاء الاصطناعي التي أخذتها" (Signals أو Profile)
  Future<void> pushAiTrades() async {
    if (!_claimPush()) return;
    await _router.push<void>(AppRoutes.aiTrades(tab: _currentTab));
  }

  /// تفاصيل setup من "صفقات الذكاء الاصطناعي التي أخذتها" (تحت القائمة بنفس التبويب)
  Future<void> pushAiTradeSetup(String setupId) async {
    if (!_claimPush()) return;
    await _router.push<void>(AppRoutes.aiTradeSetup(setupId, tab: _currentTab));
  }

  /// شاشة التحليل (الملف بـ `pendingReportUploadProvider`). true = "اختر ملفًا آخر".
  Future<bool?> pushTraderAnalysis() async {
    if (!_claimPush()) return null;
    return _router.push<bool>(AppRoutes.traderAnalysis);
  }

  /// تقرير محفوظ من القائمة
  Future<void> pushTraderReport(String reportId) async {
    if (!_claimPush()) return;
    await _router.push<void>(AppRoutes.traderReport(reportId));
  }

  /// بعد التحليل: التقرير محل شاشة التحليل (الرجوع بيوصل لـ "صفقاتي")
  void replaceTraderReport(String reportId, {bool fresh = false}) =>
      _router.pushReplacement(AppRoutes.traderReport(reportId, fresh: fresh));

  /// "جرّب مرة تانية": الجلسة الجديدة محل المنتهية
  void replaceCoachSession(String sessionId) => _router.pushReplacement(AppRoutes.coachSession(sessionId));

  // ── Community ─────────────────────────────────────────────

  /// R8: ملف خبير (من بطاقته أو من منشور مقفول) - نفس حماية الضغطة المزدوجة
  Future<void> pushExpertDetail(String expertId) async {
    if (!_claimPush()) return;
    await _router.push<void>(AppRoutes.expertDetail(expertId));
  }

  /// Prompt 11: ملف عام (كاتب منشور، ملف خبير، صف بقائمة متابعة) بنفس التبويب
  Future<void> pushUserProfile(String userId) async {
    if (!_claimPush()) return;
    await _router.push<void>(AppRoutes.userProfile(userId, tab: _currentTab));
  }

  /// Prompt 11: من sheet (التعليقات): بيسكّر الـ sheet أول، بعدين بيفتح الملف
  void openUserProfileFromSheet(String userId) {
    final router = _router;
    final tab = _currentTab;
    Navigator.of(this).pop();
    router.push<void>(AppRoutes.userProfile(userId, tab: tab));
  }

  /// Prompt 11: "أتابعهم" / "يتابعونني" (`following` / `followers`)
  Future<void> pushFollowList(String kind) async {
    if (!_claimPush()) return;
    await _router.push<void>(AppRoutes.followList(kind));
  }

  /// R6c: محادثتك مع خبير (زر "Chat" بملفه / ببطاقة الاشتراك)
  Future<void> pushExpertChat(String expertId) async {
    if (!_claimPush()) return;
    await _router.push<void>(AppRoutes.expertChat(expertId));
  }

  /// R6c: محادثة بمعرّفها (لوحة الخبير، إشعار `chat_message`)
  Future<void> pushConversation(String conversationId) async {
    if (!_claimPush()) return;
    await _router.push<void>(AppRoutes.conversation(conversationId));
  }

  /// R6c: لوحة الخبير، بنفس التبويب (Profile أو Community)
  Future<void> pushExpertDashboard() async {
    if (!_claimPush()) return;
    await _router.push<void>(AppRoutes.expertDashboard(tab: _currentTab));
  }

  Future<void> pushExpertDashboardMessages() async {
    if (!_claimPush()) return;
    await _router.push<void>(AppRoutes.expertDashboardMessages(tab: _currentTab));
  }

  /// R6e: قائمة مشتركين الخبير
  Future<void> pushExpertDashboardSubscribers() async {
    if (!_claimPush()) return;
    await _router.push<void>(AppRoutes.expertDashboardSubscribers(tab: _currentTab));
  }

  Future<void> pushOwnExpertPreview() async {
    if (!_claimPush()) return;
    await _router.push<void>(AppRoutes.expertDashboardPreview(tab: _currentTab));
  }

  /// MOBILE-EXPERT-STUDIO: الاستوديو وشاشاته، بنفس التبويب
  Future<void> pushExpertStudio() async {
    if (!_claimPush()) return;
    await _router.push<void>(AppRoutes.expertStudio(tab: _currentTab));
  }

  Future<void> pushStudioProfile() async {
    if (!_claimPush()) return;
    await _router.push<void>(AppRoutes.studioProfile(tab: _currentTab));
  }

  Future<void> pushStudioPlans() async {
    if (!_claimPush()) return;
    await _router.push<void>(AppRoutes.studioPlans(tab: _currentTab));
  }

  /// [planId] null = خطة جديدة
  Future<void> pushStudioPlanEditor([String? planId]) async {
    if (!_claimPush()) return;
    await _router.push<void>(AppRoutes.studioPlanEditor(planId: planId, tab: _currentTab));
  }

  Future<void> pushStudioEarnings() async {
    if (!_claimPush()) return;
    await _router.push<void>(AppRoutes.studioEarnings(tab: _currentTab));
  }

  // ── News ──────────────────────────────────────────────────

  Future<void> pushNewsDetail(String articleId) => _router.push<void>(AppRoutes.newsDetail(articleId));

  /// N1: قارئ المقال الأصلي (شاشة كاملة بدون شريط سفلي) - نفس حماية الضغطة
  /// المزدوجة تبع [pushAiSetup]
  Future<void> pushNewsReader(String articleId) async {
    if (!_claimPush()) return;
    await _router.push<void>(AppRoutes.newsReader(articleId));
  }

  // ── Notifications / Profile ──────────────────────────────

  Future<void> pushNotifications() => _router.push<void>(AppRoutes.notifications);

  /// MOBILE-CALENDAR: التقويم الاقتصادي (كرت الـ Home)
  Future<void> pushCalendar() async {
    if (!_claimPush()) return;
    await _router.push<void>(AppRoutes.calendar);
  }

  /// MOBILE-VOLATILITY: حركة الذهب المتوقعة اليوم + السجل (كرت الـ Home)
  Future<void> pushVolatility() async {
    if (!_claimPush()) return;
    await _router.push<void>(AppRoutes.volatility);
  }

  /// تفاصيل حدث (من القائمة)
  Future<void> pushCalendarEvent(String eventKey) async {
    if (!_claimPush()) return;
    await _router.push<void>(AppRoutes.calendarEvent(eventKey));
  }

  /// R10a: ضغطة إشعار هاتف بلا شاشة إلها → صندوق الإشعارات (تبويب Home، فوق جذره)
  void goToNotifications() => _router.go(AppRoutes.notifications);

  Future<void> pushEditProfile() => _router.push<void>(AppRoutes.editProfile);

  Future<void> pushSecurity() => _router.push<void>(AppRoutes.security);

  /// Prompt 22: «مفاتيح API» (من «كلمة المرور والأمان») + استخدام مفتاح
  Future<void> pushApiKeys() async {
    if (!_claimPush()) return;
    await _router.push<void>(AppRoutes.apiKeys);
  }

  Future<void> pushApiKeyUsage(String keyId) async {
    if (!_claimPush()) return;
    await _router.push<void>(AppRoutes.apiKeyUsage(keyId));
  }

  Future<void> pushNotificationPreferences() => _router.push<void>(AppRoutes.notificationPreferences);

  /// R9: حدود المخاطرة (Profile → Trading)
  Future<void> pushRiskLimits() async {
    if (!_claimPush()) return;
    await _router.push<void>(AppRoutes.riskLimits);
  }

  /// R9: حدود المخاطرة من قسم الحجم بتفاصيل الـ setup (نفس التبويب، الرجوع = الـ setup)
  Future<void> pushSetupRiskLimits(String setupId) async {
    if (!_claimPush()) return;
    await _router.push<void>(AppRoutes.aiSetupRiskLimits(setupId, tab: _currentTab));
  }

  Future<void> pushSettings() => _router.push<void>(AppRoutes.appSettings);

  Future<void> pushHelpAbout() => _router.push<void>(AppRoutes.helpAbout);

  Future<void> pushLegal(LegalDocument document) => _router.push<void>(AppRoutes.legal(document));
}

/// push جاري لسّا ما انبنى (راجع `_claimPush`)
bool _pushPending = false;
