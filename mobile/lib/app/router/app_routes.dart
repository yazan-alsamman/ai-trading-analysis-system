import '../../features/help/views/legal_screen.dart' show LegalDocument;
import '../shell/shell_tab.dart';

// ═══════════════════════════════════════════════════════════
// App Routes - مسارات التطبيق (go_router)
// ═══════════════════════════════════════════════════════════
//
// كل المسارات هون: ثابتة ومقروءة، وكل شاشة إلها مسار (جاهزة لفتحها من
// إشعار لاحقًا بـ `context.go(path)`). البارامترات قيم بسيطة بس (رمز، معرّف،
// بريد) - ما في objects بتنمرق بالتنقّل.
//
// الشاشات ما بتبني المسارات بإيدها: بتستخدم الـ helpers بـ app_navigator.dart
// (`context.pushAiSetup(...)` مثلًا). جدول الـ routes نفسه بـ app_router.dart.
abstract final class AppRoutes {
  // ── بدون جلسة (الـ navigator الجذر) ─────────────────────────
  static const String splash = '/splash';

  /// أول شاشة بدون جلسة (وين بيرجع الـ guard وتسجيل الخروج)
  static const String welcome = '/welcome';
  static const String registration = '/register';
  static const String login = '/login';

  /// الدخول بكود واتساب: خطوة الرقم (بعدها [otp] بـ `purpose=login`)
  static const String loginWithCode = '/login/code';

  /// التحقق من البريد - `?email=`
  static const String otpVerification = '/otp';

  /// معرض الـ design system - للتطوير بس (debug):
  /// `flutter run --dart-define=DESIGN_GALLERY=true`
  static const String designSystem = '/dev/design-system';

  /// الشاشات المفتوحة بدون جلسة - أي مسار تاني محمي بالـ auth guard
  static const Set<String> publicRoutes = {
    splash,
    welcome,
    registration,
    login,
    loginWithCode,
    otpVerification,
    designSystem,
  };

  /// شاشات ما إلها معنى مع جلسة: المسجّل دخوله بيتحوّل منها للرئيسية
  static const Set<String> signedOutOnly = {welcome, login, loginWithCode, registration};

  // ── التبويبات (كل واحد فرع بالـ shell) ─────────────────────
  static const String home = '/home';
  static const String signals = '/signals';
  static const String assistant = '/assistant';
  static const String community = '/community';
  static const String profile = '/profile';

  /// جذر تبويب
  static String tab(ShellTab tab) => switch (tab) {
        ShellTab.home => home,
        ShellTab.signals => signals,
        ShellTab.assistant => assistant,
        ShellTab.community => community,
        ShellTab.profile => profile,
      };

  /// التبويب يلي بيبلّش فيه [path] (أول جزء)، أو null إذا برّا الـ shell
  static ShellTab? tabOf(String path) {
    final segments = Uri.parse(path).pathSegments;
    if (segments.isEmpty) return null;
    for (final tab in ShellTab.values) {
      if (AppRoutes.tab(tab) == '/${segments.first}') return tab;
    }
    return null;
  }

  // ── مسارات الشاشات (location builders) ─────────────────────

  /// R3: التحقق من رقم واتساب ([fromSettings] = من Password & security، الإنهاء = رجوع)
  static String otp(String phone, {bool fromSettings = false}) =>
      '$otpVerification?phone=${Uri.encodeQueryComponent(phone)}${fromSettings ? '&from=settings' : ''}';

  /// كود الدخول بواتساب: `purpose=login`، و`resend` = ثواني إعادة الإرسال إذا الكود انبعت
  static String otpLogin(String phone, {int? resendIn}) =>
      '$otpVerification?phone=${Uri.encodeQueryComponent(phone)}&purpose=login${resendIn == null ? '' : '&resend=$resendIn'}';

  /// G2: شاشة الأداة انحذفت (الـ Home هو شاشة الذهب). أي مسار قديم ليها
  /// (`/<tab>/market/<symbol>`، `/market/...`: رابط، إشعار قديم) → `/home`، ولا
  /// مرة "Route not found". null = مش مسار قديم.
  static String? legacyMarketRedirect(String path) {
    final segments = Uri.parse(path).pathSegments;
    if (segments.isEmpty) return null;
    if (segments.first == 'market') return home;
    if (segments.length >= 2 && segments[1] == 'market' && tabOf(path) != null) return home;
    return null;
  }

  /// Y2: شاشة "Plans" (خطط التطبيق) انحذفت: ما في خطط للتطبيق، بس خطط الخبراء
  /// (جوّا Community / Experts، ما بتنلمس). `/profile/plans…` و`/plans…` → Profile،
  /// ولا مرة "Route not found". null = مش مسار قديم.
  static String? legacyPlansRedirect(String path) {
    final segments = Uri.parse(path).pathSegments;
    if (segments.isEmpty) return null;
    if (segments.first == 'plans') return profile;
    if (segments.length >= 2 && segments.first == 'profile' && segments[1] == 'plans') return profile;
    return null;
  }

  /// R7a: تفاصيل AI setup حقيقي - جوّا التبويب الحالي (`/signals/ai-setup/:id`،
  /// `/<tab>/ai-setup/:id`). المعرّف فيه `:` → مرمّز.
  static String aiSetup(String setupId, {ShellTab tab = ShellTab.signals}) => switch (tab) {
        ShellTab.signals || ShellTab.profile => '$signals/ai-setup/${_segment(setupId)}',
        _ => '${AppRoutes.tab(tab)}/ai-setup/${_segment(setupId)}',
      };

  /// R7b: نتيجة تحليل صورة الشارت (تبويب Assistant بس)
  static String chartAnalysis(String analysisId) => '$assistant/chart-analysis/${_segment(analysisId)}';

  /// فحص مصداقية توصية (تبويب Assistant) ونتيجة فحص من الجلسة
  static const String signalCheck = '$assistant/signal-check';
  static String signalCheckResult(String checkId) => '$signalCheck/${_segment(checkId)}';

  /// GOLD APEX v5.06 — الإشارات الحية، الرادار، ملف المتداول وباني الاستراتيجيات
  static const String apex = '$signals/apex';

  /// المدرّب التدريبي (سيناريوهات تاريخية) وجلسة وحدة منه
  static const String coach = '$signals/coach';
  static String coachSession(String sessionId) => '$coach/${_segment(sessionId)}';

  /// MOBILE-TRIAD: صفقات TRIAD (حساب تجريبي) وصفقة وحدة منها
  static const String triad = '$signals/triad';
  static String triadSetup(String setupId) => '$triad/${_segment(setupId)}';

  /// MOBILE-TRADER-REPORT: "صفقاتي" (التقارير المحفوظة)، التحليل، وتقرير محفوظ
  /// (`?fresh=1` = انحفظ هلق بعد التحليل)
  static const String myTrades = '$signals/my-trades';
  static const String traderAnalysis = '$myTrades/analyse';
  static String traderReport(String reportId, {bool fresh = false}) =>
      '$myTrades/${_segment(reportId)}${fresh ? '?fresh=1' : ''}';

  /// MOBILE-AI-TRADES: "صفقات الذكاء الاصطناعي التي أخذتها" - من Signals (رابط تحت
  /// الفرصة الحالية) أو من Profile، جوّا التبويب نفسه. تفاصيل setup منها = تحتها
  /// (`.../ai-trades/ai-setup/:id`) حتى الرجوع يرجع للقائمة.
  static String aiTrades({ShellTab tab = ShellTab.signals}) =>
      tab == ShellTab.profile ? '$profile/ai-trades' : '$signals/ai-trades';
  static String aiTradeSetup(String setupId, {ShellTab tab = ShellTab.signals}) =>
      '${aiTrades(tab: tab)}/ai-setup/${_segment(setupId)}';
  /// MOBILE-PAPER: حساب التدريب (`?position=` / `?order=` = إشعار `paper_trade`:
  /// الشاشة بتفتح الصفقة / الأمر)
  static const String paper = '$signals/paper';
  static String paperFocus({String? positionId, String? orderId}) => Uri(
        path: paper,
        queryParameters: {
          if (positionId != null) 'position': positionId,
          if (orderId != null) 'order': orderId,
        },
      ).toString();

  /// R7c: مختبر الاستراتيجيات (استراتيجيات الخادم الجاهزة) ونتيجة اختبار منه
  static const String strategyLab = '$signals/strategy-lab';
  static String backtestResult(String backtestId) => '$strategyLab/backtests/${_segment(backtestId)}';

  /// MOBILE-14: مقارنة 2–6 اختبارات (`?ids=a,b,c` بترتيب الاختيار)
  static const String backtestCompare = '$strategyLab/compare';
  static String backtestCompareOf(List<String> ids) =>
      Uri(path: backtestCompare, queryParameters: {'ids': ids.join(',')}).toString();

  /// R7d: إنشاء استراتيجية / تعديل قواعد استراتيجية للمستخدم
  static const String customStrategyNew = '$strategyLab/custom/new';
  static String customStrategyEdit(String strategyId) => '$strategyLab/custom/${_segment(strategyId)}/edit';

  /// Prompt 15: «استراتيجيات المجتمع» (المعرض العام)
  static const String communityStrategies = '$strategyLab/community';

  /// MOBILE-07: «استراتيجياتي المفعّلة» و«إشارات استراتيجياتي» (`?signal=` = الإشارة
  /// من الإشعار، بتتميّز بالقائمة)
  static const String activeStrategies = '$strategyLab/active';
  /// MOBILE-08: [fromRecommendations] = من كرت «مقترحات لك» (`&from=reco`: نص التمييز)
  static String strategySignals({String? signalId, bool fromRecommendations = false}) =>
      '$strategyLab/signals${signalId == null ? '' : '?signal=${Uri.encodeQueryComponent(signalId)}${fromRecommendations ? '&from=reco' : ''}'}';

  /// MOBILE-08: «مقترحات لك» كاملة (من قسمها بتبويب Signals)
  static const String recommendations = '$signals/for-you';

  static const String notifications = '$home/notifications';

  /// MOBILE-CALENDAR: التقويم الاقتصادي (من كرت الـ Home) وتفاصيل حدث منه
  static const String calendar = '$home/calendar';
  static String calendarEvent(String eventKey) => '$calendar/${_segment(eventKey)}';

  /// MOBILE-VOLATILITY: حركة الذهب المتوقعة اليوم (من كرت الـ Home)
  static const String volatility = '$home/volatility';

  static String newsDetail(String articleId) => '$community/news/${_segment(articleId)}';

  /// N1: قارئ المقال الأصلي (شاشة كاملة على الجذر، فوق صفحة الخبر)
  static String newsReader(String articleId) => '${newsDetail(articleId)}/read';
  /// Prompt 11: ملف عام لأي شخص (من كاتب منشور / تعليق، ملف خبير، قائمة متابعة).
  /// بتبويب حسابي لما ينفتح من هناك، وإلا بتبويب المجتمع.
  static String userProfile(String userId, {ShellTab tab = ShellTab.community}) =>
      '${AppRoutes.tab(tab == ShellTab.profile ? ShellTab.profile : ShellTab.community)}/users/${_segment(userId)}';

  /// Prompt 11: "أتابعهم" (`following`) / "يتابعونني" (`followers`) من تبويب حسابي
  static String followList(String kind) => '$profile/follows/${_segment(kind)}';

  /// R8: ملف خبير (الخطط، الاشتراك)
  static String expertDetail(String expertId) => '$community/experts/${_segment(expertId)}';

  /// R6c: محادثتك مع خبير (المشترك: فتح / إنشاء من ملفه)
  static String expertChat(String expertId) => '${expertDetail(expertId)}/chat';

  /// R6c: محادثة معروفة بمعرّفها (لوحة الخبير، إشعار `chat_message`) - شاشة
  /// كاملة على الجذر
  static String conversation(String conversationId) => '/conversations/${_segment(conversationId)}';

  /// R6c: لوحة الخبير (للخبير بس) - من Profile، أو من Community لما يفتح ملفه
  static String expertDashboard({ShellTab tab = ShellTab.profile}) =>
      '${AppRoutes.tab(tab == ShellTab.community ? ShellTab.community : ShellTab.profile)}/expert-dashboard';

  /// كل محادثات اللوحة ("View all")
  static String expertDashboardMessages({ShellTab tab = ShellTab.profile}) => '${expertDashboard(tab: tab)}/messages';

  /// R6e: مشتركينك (من مربع "Subscribers")
  static String expertDashboardSubscribers({ShellTab tab = ShellTab.profile}) =>
      '${expertDashboard(tab: tab)}/subscribers';

  /// "See your page as traders see it": ملفك متل ما بيشوفه المتداول
  static String expertDashboardPreview({ShellTab tab = ShellTab.profile}) => '${expertDashboard(tab: tab)}/preview';

  /// MOBILE-EXPERT-STUDIO: استوديو الخبير جوّا التطبيق (للخبير بس) - من Profile،
  /// أو من لوحة الخبير بتبويب Community
  static String expertStudio({ShellTab tab = ShellTab.profile}) =>
      '${AppRoutes.tab(tab == ShellTab.community ? ShellTab.community : ShellTab.profile)}/expert-studio';
  static String studioProfile({ShellTab tab = ShellTab.profile}) => '${expertStudio(tab: tab)}/profile';
  static String studioPlans({ShellTab tab = ShellTab.profile}) => '${expertStudio(tab: tab)}/plans';

  /// [planId] null = خطة جديدة
  static String studioPlanEditor({String? planId, ShellTab tab = ShellTab.profile}) =>
      '${studioPlans(tab: tab)}/${planId == null ? 'new' : _segment(planId)}';
  static String studioEarnings({ShellTab tab = ShellTab.profile}) => '${expertStudio(tab: tab)}/earnings';

  static const String editProfile = '$profile/edit';
  static const String security = '$profile/security';
  /// Prompt 22: مفاتيح API (من «كلمة المرور والأمان») + استخدام مفتاح
  static const String apiKeys = '$security/api-keys';
  static String apiKeyUsage(String keyId) => '$apiKeys/${_segment(keyId)}/usage';
  static const String appSettings = '$profile/settings';
  /// R9: مجموعة "Trading" بـ Profile (حدود المخاطرة + تفضيلات الإشعارات)
  static const String notificationPreferences = '$profile/notifications';
  static const String riskLimits = '$profile/risk-limits';

  /// R9: حدود المخاطرة فوق تفاصيل الـ AI setup (الحفظ بيرجع لنفس الـ setup)
  static String aiSetupRiskLimits(String setupId, {ShellTab tab = ShellTab.signals}) =>
      '${aiSetup(setupId, tab: tab)}/risk-limits';
  static const String helpAbout = '$profile/help';
  static String legal(LegalDocument document) => '$helpAbout/legal/${document.name}';

  /// الرموز والمعرّفات فيها '/' (XAU/USD) - بتنشفّر كجزء واحد، وgo_router بيفكّها
  static String _segment(String value) => Uri.encodeComponent(value);
}
