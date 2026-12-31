import 'dart:async';
import 'dart:convert';

import 'package:flutter/material.dart';
import 'package:flutter_localizations/flutter_localizations.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:go_router/go_router.dart';
import 'package:shared_preferences/shared_preferences.dart';

import 'package:trading_app/features/workspaces/data/workspaces_repository.dart';
import 'package:trading_app/features/expert_studio/data/studio_repository.dart';
import 'package:trading_app/features/assistant/data/headline_check_repository.dart';
import 'package:trading_app/features/calendar/data/calendar_repository.dart';
import 'package:trading_app/features/calendar/view_models/calendar_view_models.dart';
import 'package:trading_app/features/pre_release/data/pre_release_repository.dart';
import 'package:trading_app/features/triad/data/triad_repository.dart';
import 'package:trading_app/features/triad/view_models/triad_view_models.dart';
import 'package:trading_app/features/volatility/data/volatility_repository.dart';
import 'package:trading_app/features/coach/data/coach_repository.dart';
import 'package:trading_app/app/router/app_router.dart';
import 'package:trading_app/app/router/app_routes.dart';
import 'package:trading_app/app/router/navigator_key.dart';
import 'package:trading_app/core/storage/preferences_provider.dart';
import 'package:trading_app/core/theme/app_theme.dart';
import 'package:trading_app/core/format/western_digits.dart';
import 'package:trading_app/core/data/clock.dart';
import 'package:trading_app/core/data/network_status.dart';
import 'package:trading_app/core/database/app_database_holder.dart';
import 'package:trading_app/core/database/database_providers.dart';
import 'package:trading_app/core/database/user_cache_guard.dart';
import 'package:trading_app/core/network/connectivity_source.dart';
import 'package:trading_app/core/theme/theme_mode_provider.dart';
import 'package:trading_app/features/alerts/data/alerts_repository.dart';
import 'package:trading_app/features/trader_report/data/trader_reports_database.dart';
import 'package:trading_app/features/auth/auth_state.dart';
import 'package:trading_app/features/auth/data/auth_api.dart';
import 'package:trading_app/features/auth/data/session_store.dart';
import 'package:trading_app/features/community/data/posts_repository.dart';
import 'package:trading_app/features/follows/data/follows_repository.dart';
import 'package:trading_app/core/network/api_config.dart';
import 'package:trading_app/core/network/api_providers.dart';
import 'package:trading_app/features/markets/data/instrument_resolver.dart';
import 'package:trading_app/features/markets/data/market_data_repository.dart';
import 'package:trading_app/features/markets/models/instrument_catalog.dart';
import 'package:trading_app/features/markets/data/market_providers.dart';
import 'package:trading_app/features/markets/data/market_status.dart';
import 'package:trading_app/features/news/data/news_repository.dart';
import 'package:trading_app/features/news/models/news_models.dart';
import 'package:trading_app/features/notifications/data/notification_preferences_repository.dart';
import 'package:trading_app/features/notifications/data/notifications_repository.dart';
import 'package:trading_app/features/notifications/data/push_device_repository.dart';
import 'package:trading_app/features/notifications/data/push_platform.dart';
import 'package:trading_app/features/notifications/data/notification_test_repository.dart';
import 'package:trading_app/features/notifications/data/telegram_link_repository.dart';
import 'package:trading_app/l10n/app_localizations.dart';
import 'package:trading_app/models/user_model.dart';
import 'package:trading_app/providers/locale_provider.dart';

import 'fake_workspaces.dart';
import 'fake_studio.dart';
import 'fake_headline_check.dart';
import 'fake_ai_setups.dart';
import 'fake_alerts.dart';
import 'fake_follows.dart';
import 'fake_calendar.dart';
import 'fake_pre_release.dart';
import 'fake_triad.dart';
import 'fake_volatility.dart';
import 'fake_paper.dart';
import 'package:trading_app/features/paper/data/paper_repository.dart';
import 'fake_api.dart';
import 'fake_instrument_resolver.dart';
import 'fake_market.dart';
import 'fake_auth_api.dart';
import 'fake_risk_profile.dart';
import 'package:trading_app/features/risk/data/risk_profile_repository.dart';
import 'package:trading_app/features/risk/data/risk_schema_repository.dart';
import 'fake_news_repository.dart';
import 'fake_posts_repository.dart';
import 'fake_experts.dart';
import 'package:trading_app/features/community/data/expert_subscriptions_repository.dart';
import 'package:trading_app/features/community/data/experts_repository.dart';
import 'package:trading_app/features/community/data/expert_chat_repository.dart';
import 'package:trading_app/features/community/data/expert_signals_repository.dart';
import 'package:trading_app/features/community/data/expert_studio_repository.dart';
import 'package:trading_app/features/community/data/expert_subscribers_repository.dart';
import 'fake_chat.dart';
import 'fake_expert_studio.dart';
import 'fake_expert_subscribers.dart';
import 'fake_notifications.dart';
import 'fake_push.dart';
import 'package:trading_app/core/web/web_view_health.dart';
import 'fake_assistant.dart';
import 'fake_coach.dart';
import 'fake_recommendations.dart';
import 'package:trading_app/features/assistant/data/assistant_repository.dart';
import 'package:trading_app/features/assistant/data/chart_analysis_repository.dart';
import 'package:trading_app/features/assistant/data/chart_image_picker.dart';

/// أربعاء 21 تشرين الأول 2026، 14:05 UTC - وقت ثابت لكل الاختبارات (أسعار حتمية)
final kTestNow = DateTime.utc(2026, 10, 21, 14, 5);

/// G1: مصدر السوق الوهمي (test/helpers/fake_market.dart، الذهب بس) على
/// [kTestNow]. اختبار بدو مصدر تاني بيعمل override لهالـ provider.
final fakeMarketSourceProvider = Provider<FakeMarketSource>((ref) => FakeMarketSource(clock: () => kTestNow));

/// السوق الوهمي على وقت ثابت وبدون تأخير وبلا طبقة الكاش
List<Override> fakeMarketOverrides({DateTime Function()? clock}) => [
      if (clock != null) fakeMarketSourceProvider.overrideWithValue(FakeMarketSource(clock: clock)),
      marketDataRepositoryProvider.overrideWith((ref) => FakeMarketDataRepository(source: ref.watch(fakeMarketSourceProvider))),
    ];

/// H5a: كاش السوق الحقيقي (Drift **بالذاكرة**) فوق السوق الوهمي بدون تأخير،
/// وساعة كاش وهمية ([clock]: وقت الكتابة + حدّ كتابة النبضات). [db] مشترك =
/// "نسكّر ونفتح" التطبيق بنفس الكاش. [source] = مصدر بديل (فاشل مثلًا).
/// [enabled] false = المفتاح مطفي (التطبيق متل قبل H5a).
List<Override> cachedMarketOverrides({
  AppDatabaseHolder? db,
  DateTime Function()? clock,
  DateTime Function()? marketClock,
  MarketDataRepository? source,
  bool enabled = true,
}) {
  final fake = FakeMarketSource(clock: marketClock ?? () => kTestNow);
  final holder = db ?? AppDatabaseHolder.memory();
  return [
    fakeMarketSourceProvider.overrideWithValue(fake),
    appDatabaseProvider.overrideWithValue(holder),
    marketCacheEnabledProvider.overrideWithValue(enabled),
    marketCacheClockProvider.overrideWithValue(clock ?? () => kTestNow),
    marketSourceRepositoryProvider.overrideWithValue(source ?? FakeMarketDataRepository(source: fake)),
    // يرجّع المنطق الحقيقي (testScope بيعمل override للوهمي مباشرة)
    marketDataRepositoryProvider.overrideWith(createMarketDataRepository),
  ];
}

/// R6a-news: أول صفحة أخبار (كانت `articles()` قبل الصفحات)
extension NewsFirstPage on NewsRepository {
  Future<List<NewsArticle>> firstPage({required String languageCode}) async =>
      (await page(languageCode: languageCode, offset: 0)).items;
}

/// H5b: طبقة الكاش الحقيقية للأخبار والإشعارات فوق مصادر وهمية (أو [news] /
/// [notifications] بديلة، فاشلة مثلًا). بتنضاف مع [cachedMarketOverrides] (نفس
/// القاعدة بالذاكرة ونفس الساعة والمفتاح).
List<Override> cachedFeatureOverrides({
  NewsRepository? news,
  NotificationsRepository? notifications,
}) =>
    [
      newsSourceRepositoryProvider.overrideWithValue(news ?? FakeNewsRepository(clock: () => kTestNow)),
      newsRepositoryProvider.overrideWith(createNewsRepository),
      // H5c: متل الحقيقي، الصندوق الوهمي (المقروء / المحذوف بالذاكرة) نسخة لكل حساب
      notifications != null
          ? notificationsSourceRepositoryProvider.overrideWithValue(notifications)
          : notificationsSourceRepositoryProvider.overrideWith((ref) {
              ref.watch(cacheOwnerProvider);
              return FakeNotificationsRepository(clock: () => kTestNow);
            }),
      notificationsRepositoryProvider.overrideWith(createNotificationsRepository),
    ];

/// يجهّز التخزين الوهمي (ومعه اللغة [locale]) ويرجع ProviderScope جاهز فيه [child]
///
/// افتراضيًا: مستخدم داخل (الـ auth guard ما بيحوّل)، الجلسة المحفوظة انقرأت
/// (الـ router بيفتح المسار مباشرة بدون splash، إلا [TestApp] على الـ splash
/// نفسه)، سوق وهمي (الذهب) على [kTestNow]، وساعة ثابتة. G1: الذهب محلول
/// ([kTestGoldId])، الـ API على خادم AI setups فاضي بالذاكرة، بلا socket. أي override بـ [overrides]
/// بيغلب الافتراضي. [secure] = قيم التخزين الآمن (الـ token مثلًا، راجع
/// [SavedSession]). [signedIn] null = الجلسة الحقيقية (الـ AuthController
/// الوهمي، بتبلّش بدون جلسة وبتتغيّر لما المستخدم يدخل أو يطلع). [role] = دور
/// المستخدم الداخل.
Future<ProviderScope> testScope(
  Widget child, {
  Map<String, Object> prefs = const {},
  Map<String, String> secure = const {},
  String locale = 'en',
  List<Override> overrides = const [],
  bool? signedIn = true,
  bool? sessionRestored,
  FakeAuthApi? authApi,
  UserRole role = UserRole.trader,
}) async {
  final restored = sessionRestored ?? !(child is TestApp && child.initialRoute == AppRoutes.splash);
  SharedPreferences.setMockInitialValues(prefs);
  // LocaleNotifier بيقرأ اللغة المحفوظة من secure storage
  FlutterSecureStorage.setMockInitialValues({'app_locale': locale, ...secure});
  final shared = await SharedPreferences.getInstance();
  return ProviderScope(
    overrides: [
      sharedPreferencesProvider.overrideWithValue(shared),
      // R3: الدخول دايمًا حقيقي بالتطبيق؛ بالاختبارات خادم حسابات بالذاكرة
      authApiProvider.overrideWithValue(authApi ?? FakeAuthApi()),
      if (signedIn != null)
        authStateProvider.overrideWithValue(
          // R6c: [role] = حساب خبير / محلل / أدمن (لوحة الخبير)
          signedIn ? SignedIn(UserModel(id: 'test-user', email: 'trader@example.com', role: role)) : const SignedOut(),
        ),
      if (restored) sessionRestoredProvider.overrideWith(_RestoredSession.new),
      clockProvider.overrideWith((ref) => Stream.value(kTestNow)),
      // R7a3: ساعة حالة السوق على نفس الوقت الثابت (أربعاء = السوق مفتوح)
      marketNowProvider.overrideWithValue(() => kTestNow),
      // ساعة التنبيهات (الإنشاء والانتهاء) على نفس الوقت الثابت
      alertsClockProvider.overrideWithValue(() => kTestNow),
      // اتصال وهمي (online) بدل connectivity_plus (ما في plugin بالاختبارات)
      connectivityOverride(),
      // H5a: ولا اختبار بيفتح ملف SQLite حقيقي (path_provider مش موجود)
      appDatabaseProvider.overrideWith((ref) {
        final holder = AppDatabaseHolder.memory();
        ref.onDispose(holder.close);
        return holder;
      }),
      // MOBILE-TRADER-REPORT: قاعدة تقارير المتداول بالذاكرة كمان (ولا ملف حقيقي)
      traderReportsMemoryOverride(),
      ...fakeMarketOverrides(),
      // G1: كل شي حقيقي بالتطبيق؛ بالاختبارات الذهب محلول، والطلبات على خادم
      // بالذاكرة (AI setups فاضية، غير هيك 404) - ولا مرة الشبكة. بلا socket
      // افتراضيًا (اختبار الـ realtime بيرجّع `createRealtimeClient`).
      instrumentResolverProvider.overrideWithValue(FakeInstrumentResolver(real: const {kGoldSymbol: kTestGoldId})),
      apiConfigProvider.overrideWithValue(const ApiConfig(baseUrl: kTestApiBaseUrl)),
      apiHttpAdapterProvider.overrideWith((ref) => FakeAiSetupsServer().adapter),
      realtimeClientProvider.overrideWithValue(null),
      // AUD1a: نسخة الـ WebView مش معروفة بالاختبارات (ولا مرة WebView حقيقي) → ما في تلميح
      webViewUserAgentProvider.overrideWith((ref) async => null),
      // G1: التنبيهات على الخادم بالتطبيق؛ بالاختبارات بالذاكرة
      alertsRepositoryProvider.overrideWith((ref) {
        ref.watch(cacheOwnerProvider);
        return FakeAlertsRepository(clock: ref.watch(alertsClockProvider));
      }),
      // R6d: صندوق وأخبار ومنشورات وهمية (test/helpers) على نفس الوقت الثابت (الأوقات النسبية حتمية)
      notificationsRepositoryProvider.overrideWith((ref) => FakeNotificationsRepository(clock: () => kTestNow)),
      newsRepositoryProvider.overrideWith((ref) => FakeNewsRepository(clock: () => kTestNow)),
      postsRepositoryProvider.overrideWith(
        (ref) => FakePostsRepository(clock: () => kTestNow, author: () => ref.read(postAuthorProvider)),
      ),
      // R6d: تفضيلات الإشعارات والقنوات وربط Telegram على خادم بالذاكرة (لغته
      // = لغة الاختبار، فما في PUT لغة بالبداية)، ساعة ثابتة؛ إذن الإشعارات
      // مسموح (متل هاتف وافق قبل) وتسجيل الجهاز بالذاكرة
      telegramClockProvider.overrideWithValue(() => kTestNow),
      _fakeNotificationServerProvider.overrideWith((ref) => FakeNotificationServer(language: locale)),
      notificationPreferencesRepositoryProvider.overrideWith((ref) => ref.watch(_fakeNotificationServerProvider)),
      telegramLinkRepositoryProvider.overrideWith(
        (ref) => FakeTelegramLinkRepository(ref.watch(_fakeNotificationServerProvider), clock: ref.watch(telegramClockProvider)),
      ),
      // R6e: "Send test" + مشتركين الخبير بالذاكرة (ولا مرة الشبكة)
      notificationTestRepositoryProvider.overrideWith(
        (ref) => FakeNotificationTestRepository(ref.watch(_fakeNotificationServerProvider)),
      ),
      expertSubscribersRepositoryProvider.overrideWith((ref) => FakeExpertSubscribersRepository()),
      // R10a: FCM وهمي (الهاتف بيسمح بالإشعارات) + تسجيل الجهاز بالذاكرة
      pushPlatformProvider.overrideWith((ref) => FakePushPlatform()),
      pushDeviceRepositoryProvider.overrideWith((ref) => FakePushDeviceRepository()),
      // R8: خبراء واشتراكات وهمية (test/helpers)، بلا اشتراكات افتراضيًا
      expertsRepositoryProvider.overrideWith((ref) => FakeExpertsRepository()),
      expertSubscriptionsRepositoryProvider.overrideWith((ref) => FakeExpertSubscriptionsRepository()),
      // R6c: محادثات، إشارات الخبير وخططه بالذاكرة (ولا مرة الشبكة)
      expertChatRepositoryProvider.overrideWith((ref) => FakeChatServer()),
      expertSignalsRepositoryProvider.overrideWith((ref) => FakeExpertSignalsRepository()),
      expertStudioRepositoryProvider.overrideWith((ref) => FakeExpertStudioRepository()),
      // R7b: الشات وتحليل الصور حقيقيين دايمًا؛ بالاختبارات خوادم بالذاكرة
      // (بلا حصة معروفة = بلا سطر حصة) وpicker وهمي
      assistantRepositoryProvider.overrideWith((ref) => FakeAssistantRepository()),
      chartAnalysisRepositoryProvider.overrideWith((ref) => FakeChartAnalysisRepository()),
      chartImagePickerProvider.overrideWith((ref) => FakeChartImagePicker()),
      // فحص العناوين (`/news/sentiment/classify`) بالذاكرة
      headlineCheckRepositoryProvider.overrideWith((ref) => FakeHeadlineCheck()),
      // C1: المدرّب حقيقي دايمًا؛ الافتراضي مطفي (كرت Signals مخفي، ولا شبكة)
      coachRepositoryProvider.overrideWith((ref) => FakeCoachServer.off()),
      // R9: حدود المخاطرة على خادم بالذاكرة (الافتراضي = "مش محدد"، ولا مرة الشبكة)
      // (اختبار بدو خادم معيّن: `riskServerOverride(server)` بـ overrides)
      riskProfileRepositoryProvider.overrideWith((ref) => ref.watch(testRiskServerProvider)),
      riskSchemaRepositoryProvider.overrideWith((ref) => ref.watch(testRiskSchemaServerProvider)),
      // MOBILE-CALENDAR: تقويم فاضي بالذاكرة على نفس الوقت الثابت (كرت الـ Home، ولا مرة الشبكة)
      calendarRepositoryProvider.overrideWith((ref) => FakeCalendarRepository()),
      calendarClockProvider.overrideWithValue(() => kTestNow),
      // MOBILE-VOLATILITY: "ما وصل لسّا" بالذاكرة على نفس الوقت الثابت (ولا مرة الشبكة)
      volatilitySourceRepositoryProvider.overrideWith((ref) => FakeVolatilityRepository()),
      volatilityClockProvider.overrideWithValue(() => kTestNow),
      // MOBILE-PAPER: حساب التدريب مطفي عالخادم افتراضيًا (المداخل مخفية، ولا مرة الشبكة)
      paperRepositoryProvider.overrideWith((ref) => FakePaperServer.off()),
      paperClockProvider.overrideWithValue(() => kTestNow),
      // MOBILE-PRE-RELEASE: مطفية عالخادم (الوضع الافتراضي)
      preReleaseRepositoryProvider.overrideWith((ref) => FakePreReleaseRepository()),
      preReleaseClockProvider.overrideWithValue(() => kTestNow),
      // MOBILE-08: «مقترحات لك» فاضية بالذاكرة (قسم Signals = كرت الشرح، ولا مرة الشبكة)
      ...recommendationsOverrides(FakeRecommendationsServer()),
      // MOBILE-TRIAD: القراءات للأدمن بس (403) → قسم Signals مخفي، ولا مرة الشبكة
      triadRepositoryProvider.overrideWith((ref) => FakeTriadRepository.forbidden()),
      triadClockProvider.overrideWithValue(() => kTestNow),
      // Prompt 11: متابعة وملفات عامة بالذاكرة (ولا مرة الشبكة)
      followsRepositoryProvider.overrideWith((ref) => FakeFollowsRepository()),
      // MOBILE-WORKSPACES: مطفية (503) = الرسم بالإعدادات المحلية متل قبل
      workspacesRepositoryProvider.overrideWith((ref) => FakeWorkspacesServer.off()),
      // MOBILE-EXPERT-STUDIO: استوديو بالذاكرة (ما في ملف لسّا)
      studioRepositoryProvider.overrideWith((ref) => FakeStudioServer()),
      ...overrides,
    ],
    child: child,
  );
}

/// R6d: خادم التفضيلات الوهمي الافتراضي (testScope)؛ اختبار بدو يشوفه بيمرّر
/// [notificationServerOverrides] بـ overrides
final _fakeNotificationServerProvider = Provider<FakeNotificationServer>((ref) => FakeNotificationServer());

/// ساعة وهمية بتتقدّم بس لما الاختبار يقدّمها (العدّ التنازلي والصلاحية)
final class FakeClock {
  FakeClock([DateTime? start]) : now = start ?? kTestNow;

  DateTime now;

  DateTime call() => now;

  void advance(Duration by) => now = now.add(by);
}

/// مصدر اتصال وهمي: [emit] بيبدّل الحالة متل ما الجهاز بيبعت تغيير،
/// و[emitMobileData] نوع الاتصال (H5b: اقتراح الـ Low data mode)
final class FakeConnectivitySource implements ConnectivitySource, ConnectionTypeSource {
  FakeConnectivitySource([this.status = NetworkStatus.online, this.mobileData = false]);

  NetworkStatus status;
  bool mobileData;
  final _changes = StreamController<NetworkStatus>.broadcast();
  final _mobileChanges = StreamController<bool>.broadcast();

  void emit(NetworkStatus next) {
    status = next;
    _changes.add(next);
  }

  void emitMobileData(bool next) {
    mobileData = next;
    _mobileChanges.add(next);
  }

  @override
  Future<NetworkStatus> current() async => status;

  @override
  Stream<NetworkStatus> changes() => _changes.stream;

  @override
  Future<bool> isMobileData() async => mobileData;

  @override
  Stream<bool> mobileDataChanges() => _mobileChanges.stream;
}

/// override الاتصال الوهمي (لـ ProviderContainer مباشر كمان)
Override connectivityOverride([FakeConnectivitySource? source]) =>
    connectivitySourceProvider.overrideWithValue(source ?? FakeConnectivitySource());

/// R10b (بدل "Simulate offline" المحذوف): الجهاز offline من أول فريم (قبل أول
/// قراءة كمان). رجوع الاتصال: `networkStatusProvider.notifier).set(online)` أو
/// [FakeConnectivitySource.emit].
List<Override> offlineFromStart([FakeConnectivitySource? device]) => [
      connectivityOverride(device ?? FakeConnectivitySource(NetworkStatus.offline)),
      networkStatusProvider.overrideWith(() => NetworkStatusViewModel(initial: NetworkStatus.offline)),
    ];

/// جلسة محفوظة على الجهاز (متل ما بتضل بعد ما المستخدم سكّر التطبيق وهو داخل):
/// [prefs] (بيانات المستخدم) و[secure] (الـ tokens: access + refresh صالح 14 يوم)،
/// لـ testScope
final class SavedSession {
  SavedSession({this.user = const UserModel(id: 'uid_saved', email: 'saved@example.com', displayName: 'Sara Saved')});

  final UserModel user;

  Map<String, Object> get prefs => {
        SessionStore.userKey: jsonEncode({'id': user.id, 'email': user.email, 'displayName': user.displayName, 'role': 'trader'}),
      };

  Map<String, String> get secure => {
        'auth_token': 'access-saved-${user.id}',
        'auth_refresh_token': fakeJwt(expires: DateTime.now().add(const Duration(days: 14)), sub: user.id),
      };

  /// الجلسة المحفوظة هلق بالتخزين الوهمي (حتى "نسكّر ونفتح" التطبيق بنفس القيم)
  static Future<({String? user, String? token, String? refresh})> current() async => (
        user: (await SharedPreferences.getInstance()).getString(SessionStore.userKey),
        token: await const FlutterSecureStorage().read(key: 'auth_token'),
        refresh: await const FlutterSecureStorage().read(key: 'auth_refresh_token'),
      );
}

/// الجلسة المحفوظة انقرأت من أول إطار (بدل انتظار الـ splash)
class _RestoredSession extends SessionRestoreNotifier {
  @override
  bool build() => true;
}

/// MOBILE-TRADER-REPORT: قاعدة تقارير المتداول بالذاكرة (الملف الحقيقي بدو
/// path_provider، مش موجود بالاختبارات) - لكل container بيشغّل userCacheGuardProvider
Override traderReportsMemoryOverride() => traderReportsDatabaseProvider.overrideWith((ref) {
      final db = TraderReportsDatabase.memory();
      ref.onDispose(db.close);
      return db;
    });

/// مسار الشاشة يلي بيمرّرها الاختبار بـ [TestApp.home] (بالـ navigator الجذر)
const kTestHomePath = '/test-home';

/// نفس إعداد MaterialApp الحقيقي (ثيم + لغة + go_router) بس بشاشة بداية
/// نحددها نحن:
/// - [home]: الشاشة على مسار لحالها ([kTestHomePath]) مع جدول المسارات
///   الحقيقي بدون الـ shell (فروعه مسارات عادية عالجذر)، فكل `context.pushX()`
///   منها بيفتح الشاشة الحقيقية فوقها والرجوع بيرجّع لها. (push لمسار جوّا
///   الـ shell من برّاه بيبني الـ shell كله فوق، وهالشي ما بيصير بالتطبيق.)
///   الـ shell نفسه (الشريط، الفروع، الرجوع) مختبر بالـ router الحقيقي.
/// - [initialRoute] (أو بدونهم = /home): الـ router الحقيقي
///   ([appRouterProvider]: نفس الـ guard ونهاية الجلسة) على هالمسار.
/// الجلسة المحفوظة "انقرأت" من الأول (testScope)، فما في splash - إلا إذا
/// [initialRoute] هو الـ splash نفسه.
class TestApp extends ConsumerStatefulWidget {
  const TestApp({super.key, this.home, this.initialRoute});

  final Widget? home;
  final String? initialRoute;

  @override
  ConsumerState<TestApp> createState() => _TestAppState();
}

class _TestAppState extends ConsumerState<TestApp> {
  late final GoRouter _router;

  /// router الاختبار تبع [TestApp.home] (منسكّره نحن؛ الحقيقي بيسكّره الـ provider)
  GoRouter? _ownRouter;
  final _refresh = ValueNotifier<int>(0);

  @override
  void initState() {
    super.initState();
    final route = widget.home == null ? (widget.initialRoute ?? AppRoutes.home) : kTestHomePath;
    final app = ref.read(appRouterProvider);
    final home = widget.home;
    if (home == null) {
      _router = app..go(route);
      return;
    }
    final startedSignedIn = ref.read(authStateProvider).isSignedIn;
    // نهاية الجلسة → إعادة الـ redirect (نفس الحقيقي)
    ref.listenManual<AuthState>(authStateProvider, (previous, next) {
      if ((previous?.isSignedIn ?? false) && !next.isSignedIn) _refresh.value++;
    });
    _router = _ownRouter = GoRouter(
      navigatorKey: appNavigatorKey,
      initialLocation: kTestHomePath,
      refreshListenable: _refresh,
      redirect: (context, state) {
        final signedIn = ref.read(authStateProvider).isSignedIn;
        // [TestApp.home] بدون جلسة (Verify email مثلًا) بيضل مفتوح؛ إذا الجلسة
        // انتهت بيرجع لـ Welcome متل أي شاشة محمية
        if (state.uri.path == kTestHomePath) return signedIn || !startedSignedIn ? null : AppRoutes.welcome;
        return authRedirect(path: state.uri.path, signedIn: signedIn, sessionRestored: true);
      },
      errorBuilder: (context, state) => UnknownRouteScreen(routeName: state.uri.toString()),
      routes: [
        GoRoute(path: kTestHomePath, builder: (context, state) => home),
        ..._withoutShell(app.configuration.routes),
      ],
    );
  }

  @override
  void dispose() {
    _ownRouter?.dispose();
    _refresh.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final locale = ref.watch(localeProvider);
    final arabic = locale.languageCode == 'ar';
    return MaterialApp.router(
      routerConfig: _router,
      locale: locale,
      supportedLocales: AppLocalizations.supportedLocales,
      localizationsDelegates: const [
        AppLocalizations.delegate,
        WesternDigitsMaterialLocalizationsDelegate(),
        GlobalWidgetsLocalizations.delegate,
        GlobalCupertinoLocalizations.delegate,
      ],
      theme: AppTheme.light(arabic: arabic),
      darkTheme: AppTheme.dark(arabic: arabic),
      themeMode: ref.watch(themeModeProvider),
      themeAnimationDuration: Duration.zero,
    );
  }
}

/// جدول المسارات بدون الـ shell: فروعه مسارات عادية عالـ navigator الجذر
List<RouteBase> _withoutShell(List<RouteBase> routes) => [
      for (final route in routes)
        if (route is StatefulShellRoute) ...[for (final branch in route.branches) ...branch.routes] else route,
    ];

/// الـ GoRouter المركّب بالشجرة (حتى الاختبار يفتح مسار مباشرة: `testRouter(tester).push(...)`)
GoRouter testRouter(WidgetTester tester) => GoRouter.of(appNavigatorKey.currentContext!);

/// شاشة هاتف عادية (375×812) - [height] أطول لما بدنا كل المحتوى ينبني
void usePhoneSize(WidgetTester tester, {double height = 812}) {
  tester.view.physicalSize = Size(375, height);
  tester.view.devicePixelRatio = 1;
  addTearDown(tester.view.reset);
}

/// يسكرول لحد ما [finder] ينبني ويصير كامل ضمن الشاشة (قبل الضغط عليه)
Future<void> scrollTo(WidgetTester tester, Finder finder) async {
  await tester.scrollUntilVisible(
    finder,
    200,
    scrollable: find.byType(Scrollable).first,
  );
  await tester.pumpAndSettle();
  await tester.ensureVisible(finder);
  await tester.pumpAndSettle();
}

/// أكبر حجم خط بإعدادات الجهاز (للتأكد إنو ما في overflow)
void useLargeText(WidgetTester tester, {double scale = 2}) {
  tester.platformDispatcher.textScaleFactorTestValue = scale;
  addTearDown(tester.platformDispatcher.clearTextScaleFactorTestValue);
}

/// يخلّص الحركات + المؤقتات التجريبية بالشاشات القديمة (تحميل الأخبار
/// التجريبي 400ms بالـ Home مثلًا)
Future<void> settleMocks(WidgetTester tester) async {
  await tester.pumpAndSettle();
  await tester.pump(const Duration(seconds: 1));
  await tester.pumpAndSettle();
}

/// سهم الرجوع والعنوان بنفس الصف: نفس المركز العمودي تقريبًا، والسهم
/// بأول الصف (يسار بالإنجليزي، يمين بالعربي)
void expectArrowBesideTitle(
  WidgetTester tester, {
  required Finder arrow,
  required Finder title,
  required bool rtl,
}) {
  final a = tester.getRect(arrow);
  final t = tester.getRect(title);
  expect((a.center.dy - t.center.dy).abs(), lessThan(8),
      reason: 'arrow and title must share one row');
  if (rtl) {
    expect(a.left, greaterThanOrEqualTo(t.right - 1), reason: 'RTL: arrow on the right');
  } else {
    expect(a.right, lessThanOrEqualTo(t.left + 1), reason: 'LTR: arrow on the left');
  }
  expect(a.width, greaterThanOrEqualTo(48));
  expect(a.height, greaterThanOrEqualTo(48));
}
