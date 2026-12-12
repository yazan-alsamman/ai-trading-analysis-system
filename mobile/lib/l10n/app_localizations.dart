import 'package:flutter/material.dart';
import 'package:flutter/foundation.dart';

// ═══════════════════════════════════════════════════════════
// AppLocalizations - نظام الترجمة (عربي / إنجليزي)
// ═══════════════════════════════════════════════════════════
//
// ⚠️ ملاحظة مهمة: هاد الملف مكتوب يدويًا (مش مولّد تلقائيًا عبر
// `flutter gen-l10n` من ملفات .arb) عشان يشتغل فورًا بدون أي خطوة
// build إضافية (`flutter gen-l10n` أو `flutter pub get` لباقة
// جديدة). لو حبيت لاحقًا تتحول لنظام ARB الرسمي من Flutter، بس
// انقل المفاتيح تحت لملفين app_en.arb / app_ar.arb وفعّل `generate:
// true` بـ pubspec.yaml - الاستخدام بباقي الشاشات (`l10n.someKey`)
// رح يضل نفسه بالضبط.
//
// الاستخدام من أي شاشة:
//   final l10n = AppLocalizations.of(context)!;
//   Text(l10n.welcomeBack)
//
// إضافة مفتاح جديد: ضيفه بالـ Map تبع 'en' وبالـ Map تبع 'ar' تحت
// (بنفس الاسم بالمكانين)، وضيف getter إله بأسفل الملف.

class AppLocalizations {
  AppLocalizations(this.locale);

  final Locale locale;

  static AppLocalizations? of(BuildContext context) {
    return Localizations.of<AppLocalizations>(context, AppLocalizations);
  }

  static const LocalizationsDelegate<AppLocalizations> delegate =
      _AppLocalizationsDelegate();

  static const List<Locale> supportedLocales = [
    Locale('en'),
    Locale('ar'),
  ];

  /// هل اللغة الحالية عربي؟ (مفيد لأي منطق شرطي بره الـ Directionality
  /// التلقائي يلي بيضبطه Flutter لوحده حسب الـ locale)
  bool get isArabic => locale.languageCode == 'ar';

  // ── الترجمات ─────────────────────────────────────────────

  static const Map<String, Map<String, String>> _values = {
    'en': {
      // Common
      'cancel': 'Cancel',
      'trader': 'Trader',

      // Login
      'email': 'Email',
      'password': 'Password',

      // Registration
      'confirmPassword': 'Confirm Password',

      // OTP
      'verify': 'Verify',

      // Validators
      'emailRequired': 'Email is required',
      'enterValidEmail': 'Enter a valid email address',
      'passwordRequired': 'Password is required',
      'passwordMinChars': 'Minimum 8 characters',
      'passwordNeedsNumber': 'Add at least one number',
      'passwordRequirementsHint':
          '8 to 128 characters, with at least one letter and one number',
      'pleaseConfirmPassword': 'Please confirm your password',
      'passwordsDoNotMatch': 'Passwords do not match',
      'thisFieldRequired': 'This field is required',
      'fieldRequired': '{field} is required',

      // Market widgets
      'mediumImpact': 'MEDIUM IMPACT',

      // Profile
      'notificationPreferences': 'Notification preferences',
      'chooseAlerts': 'Choose which alerts you receive',
      'logOut': 'Log out',
      'confirmLogOut': 'Are you sure you want to log out?',
      'guestEmail': 'guest@example.com',
      'language': 'Language',
      'chooseAppLanguage': 'Choose your app language',
      'english': 'English',
      'arabic': 'العربية',

      // Security screen
      'passwordUpdatedSuccessfully': 'Password updated successfully',
      'couldNotUpdatePassword': 'Could not update password',
      'changePassword': 'Change Password',
      'currentPassword': 'Current Password',
      'newPassword': 'New Password',
      'confirmNewPassword': 'Confirm New Password',
      'updatePassword': 'Update Password',

      // Edit profile screen
      'profileUpdatedSuccessfully': 'Profile updated successfully',
      'couldNotSaveChanges': 'Could not save changes',
      'takeAPhoto': 'Take a photo',
      'chooseFromGallery': 'Choose from gallery',
      'removeCurrentPhoto': 'Remove current photo',
      'displayName': 'Display Name',
      'enterYourName': 'Enter your name',
      'enterYourEmail': 'Enter your email',
      'saveChanges': 'Save Changes',
      'name': 'Name',

      // About screen
      'version': 'Version',
      'legal': 'Legal',
      'riskDisclosure': 'Risk disclosure',

      // Help & support screen
      'frequentlyAskedQuestions': 'Frequently asked questions',

      // AI Chart Analyzer screen

      // AI Chat screen


      // AI Assistant screen


      'price': 'Price',
      'confirm': 'Confirm',

      'justNow': 'Just now',

      'commentAuthorYou': 'You',
      'minutesAgo': '{minutes}m ago',
      'hoursAgo': '{hours}h ago',
      'daysAgo': '{days}d ago',

      // AI News Analyzer screen
      'sentimentNeutral': 'Neutral',

      // Discussion screen

      // News detail screen
      'commentsCount': 'Comments ({count})',

      // Help & support screen (contact tiles)

      // Notifications
      'notifications': 'Notifications',

      // Notification content (mock)

      // Notification preferences
      'pushNotifications': 'Push Notifications',
      'other': 'Other',

      // Membership (redesign 2026-10)
      'memPricingTba': 'Pricing to be announced',
      'memNoPayment': 'No commercial terms have been set. No payment is taken.',
      'memCtaHint': 'Not available yet',
      'memEssentialName': 'Essential',
      'memEssentialTagline': 'Gold research, done properly.',
      'memEssentialAudience': 'Traders focused on gold who want structured analysis and disciplined position sizing.',
      'memEssentialH1': 'Gold workspace with the model’s levels',
      'memEssentialH2': 'Evidence, invalidation and missing data',
      'memEssentialH3': 'Capital & risk tools',
      'memEssentialH4': 'Model analytics for full transparency',
      'memEssentialCta': 'Choose Essential',
      'memProfessionalName': 'Professional',
      'memProfessionalTagline': 'Personalised research across gold and FX.',
      'memProfessionalAudience': 'Active traders who follow several instruments and want setups filtered by their own rules.',
      'memProfessionalH1': 'Gold and the seven FX majors',
      'memProfessionalH2': 'Personalised signals with every check shown',
      'memProfessionalH3': 'Multi-timeframe alignment',
      'memProfessionalH4': 'Alert delivery by email & Telegram',
      'memProfessionalCta': 'Choose Professional',
      'memEliteName': 'Elite',
      'memEliteTagline': 'The complete research desk.',
      'memEliteAudience': 'Traders who want every module, including the assistant to question the evidence.',
      'memEliteH1': 'Everything in Professional',
      'memEliteH2': 'AI assistant in every module',
      'memEliteH3': 'Research history (planned)',
      'memEliteH4': 'Every future research view',
      'memEliteCta': 'Choose Elite',
      'memFWorkspace': 'Market workspace',
      'memFInstruments': 'Instruments',
      'memFTimeframes': 'Chart timeframes',
      'memFAiAnalysis': 'AI analysis',
      'memFExplanations': 'Research explanations',
      'memFTfAlignment': 'Multi-timeframe alignment',
      'memFSignalFilters': 'Personalised signal filters',
      'memFWatchlist': 'Watchlist',
      'memFRiskTools': 'Capital & risk tools',
      'memFAnalytics': 'Model analytics',
      'memFAlerts': 'Price alerts',
      'memFAlertDelivery': 'Email & Telegram delivery',
      'memFAssistant': 'AI assistant',
      'memFResearchHistory': 'Research history',
      'memFSavedWorkspaces': 'Saved workspaces',
      'memScopeGold': 'Gold (XAU/USD)',
      'memScopeAllInstruments': 'Gold + 7 FX majors',
      'memScopeTimeframes': '15m · 1h · 4h',
      'memScopeOneWorkspace': 'One workspace',
      'memScopeMultipleWorkspaces': 'Multiple workspaces',
      'memIncluded': 'Included',
      'memNotIncluded': 'Not included',
      'memGroupResearch': 'Research',
      'memGroupPersonalisation': 'Personalisation',
      'memGroupRiskReview': 'Risk & review',
      'memGroupAssistantWorkflow': 'Assistant & workflow',
      'memStatusLegend': 'What each status means',
      'memStatusAvailable': 'Works now',
      'memStatusAvailableDesc': 'Fully functional in the app with your own inputs.',
      'memStatusDemo': 'Demo data',
      'memStatusDemoDesc': 'The interface works; it runs on simulated market data and model output.',
      'memStatusBackend': 'Needs backend',
      'memStatusBackendDesc': 'The interface exists; delivery or storage needs a backend service that is not connected.',
      'memStatusPlanned': 'Planned',
      'memStatusPlannedDesc': 'Not built yet. Shown so the package is complete.',
      'memCompareEyebrow': 'Compare plans',
      'memComparePlan': 'Plan to compare',
      'memFaqEyebrow': 'Membership FAQ',
      'memFaqCostQ': 'What does each plan cost?',
      'memFaqCostA': 'Pricing has not been set by the project owner, so every plan shows “Pricing to be announced”. No price in this app is an offer.',
      'memFaqSubscribeQ': 'Can I subscribe today?',
      'memFaqSubscribeA': 'Not yet: no billing service is connected. You can compare the plans and see what each one includes. Nothing is charged.',
      'memFaqDemoQ': 'What does “Demo data” mean in the comparison?',
      'memFaqDemoA': 'The feature works in the interface but runs on simulated market data and model output until the backend is connected.',
      'memFaqLimitQ': 'Will my plan limit what I can see?',
      'memFaqLimitA': 'Not today. Real access control will happen on the server once membership is connected; until then no module is restricted.',
      'memFaqRiskQ': 'Why are risk tools and analytics in every plan?',
      'memFaqRiskA': 'Because sizing risk correctly and seeing how the model has performed should never be a premium feature.',
      'memSheetTitle': 'Your selection',
      'memSheetSelectedPlan': 'Selected plan',
      'memActivationTitle': 'Paid activation is not available yet.',
      'memActivationBody': 'No billing service is connected, so nothing is charged and no subscription is created.',
      'memClose': 'Close',
      'memCurrentPlan': 'Current plan',

      // Markets (redesign 2026-10)
      'selected': 'Selected',
      'instrumentEURUSD': 'Euro / US Dollar',
      'instrumentGBPUSD': 'British Pound / US Dollar',
      'instrumentUSDJPY': 'US Dollar / Japanese Yen',
      'instrumentUSDCHF': 'US Dollar / Swiss Franc',
      'instrumentAUDUSD': 'Australian Dollar / US Dollar',
      'instrumentUSDCAD': 'US Dollar / Canadian Dollar',
      'instrumentNZDUSD': 'New Zealand Dollar / US Dollar',
      'instrumentXAUUSD': 'Gold / US Dollar',

      // Shell + Profile (redesign 2026-10)
      'backToHome': 'Back to Home',
      'navHome': 'Home',
      'navSignals': 'Signals',
      'navAssistant': 'Assistant',
      'navCommunity': 'Community',
      'navProfile': 'Profile',
      'preferences': 'Preferences',
      'roleTrader': 'Trader',
      'roleAnalyst': 'Analyst',
      'roleExpert': 'Expert',
      'roleAdmin': 'Admin',
      'toolExperts': 'Experts',
      'toolPlans': 'Plans',
      'toolPlansSubtitle': 'Compare membership plans',
      'appearanceSubtitle': 'Light, dark, or follow your device',
      'editProfileHint': 'Edit profile',
      'loggingOut': 'Logging out…',
      'offlineBannerTitle': 'You’re offline',
      'offlineBannerBody': 'Showing the last received data.',
      'signalsEmptyTitle': 'No signals match your strategy',
      'signalsEmptyBody': 'Try a lower minimum probability, or add instruments and timeframes in Strategy.',
      'developer': 'Developer',
      'simulateOffline': 'Simulate offline',
      'simulateOfflineSubtitle': 'Debug builds only',

      // FX sessions (redesign 2026-10)
      'sessionSydney': 'Sydney',
      'sessionTokyo': 'Tokyo',
      'sessionLondon': 'London',
      'sessionNewYork': 'New York',
      'sessionSummaryClosed': 'Market closed (weekend)',
      'sessionSummaryBetween': 'Between sessions',
      'sessionSummaryOne': '{name} session',
      'sessionSummaryOverlap': '{names} overlap',
      'directionLong': 'Long',
      'directionShort': 'Short',
      'directionNeutral': 'Neutral',
      // Home + Market (redesign 2026-10, stage A)
      'ohlcOpen': 'Open',
      'ohlcHigh': 'High',
      'ohlcLow': 'Low',
      'ohlcClose': 'Close',
      'watchlist': 'Watchlist',
      'noSetup': 'No setup',
      'modelReadLabel': 'Model read: {direction}, {probability}, {timeframe}',
      'noSetupLabel': 'Model read: no setup right now',
      'watchlistEmpty': 'No instruments yet',
      'watchlistEmptyBody': 'Pull down to refresh.',
      'watchlistError': 'Prices could not be loaded.',
      'openChartHint': 'Opens the chart',
      'notificationsUnread': 'Notifications, {count} unread',
      'feedConnecting': 'Connecting',
      'feedReconnecting': 'Reconnecting',
      'feedLive': 'Live',
      'feedDelayed': 'Delayed',
      'feedStale': 'Stale',
      'feedMarketClosed': 'Market closed',
      'feedOffline': 'Offline',
      'feedError': 'Feed error',
      // R7a3: market status of a real instrument
      'marketOpensAt': 'Opens {day} {time}',
      'marketOpensSpoken': 'opens {day} {time}',
      'weekday1': 'Monday',
      'weekday2': 'Tuesday',
      'weekday3': 'Wednesday',
      'weekday4': 'Thursday',
      'weekday5': 'Friday',
      'weekday6': 'Saturday',
      'weekday7': 'Sunday',
      // H5a: offline cache
      'lastUpdated': 'Last updated {time}',
      'oldData': 'Old data',
      'marketOfflineNoCache': 'Prices haven’t been saved on this phone yet. They load by themselves when you’re back online.',
      'chartOfflineNoCache': 'This chart hasn’t been saved for offline use yet. It loads by itself when you’re back online.',
      'marketRefreshOffline': 'You’re offline, so prices can’t refresh. They update by themselves when you’re back online.',
      'clearMarketCache': 'Clear saved market data',
      'clearMarketCacheSubtitle': 'Prices, charts, signals, news and notifications kept for offline use',
      'marketCacheCleared': 'Saved market data cleared.',
      'marketCacheClearFailed': 'Couldn’t clear saved market data. Try again.',
      // H5b: offline cache part 2 + low data mode
      'newsOfflineNoCache': 'News hasn’t been saved on this phone yet. It loads by itself when you’re back online.',
      'newsRefreshOffline': 'You’re offline, so news can’t refresh. It updates by itself when you’re back online.',
      'notificationsOfflineNoCache': 'Notifications haven’t been saved on this phone yet. They load by themselves when you’re back online.',
      'notificationsRefreshOffline': 'You’re offline, so notifications can’t refresh. They update by themselves when you’re back online.',
      'signalsRefreshOffline': 'You’re offline, so signals can’t refresh. They update by themselves when you’re back online.',
      'commentsOffline': 'Comments need a connection. They load by themselves when you’re back online.',
      'commentsOfflineAction': 'You’re offline, so your comment wasn’t sent. It’s still here: send it when you’re back online.',
      'alertsOfflineAction': 'You’re offline. Alerts are saved on the server, so this needs a connection. Nothing was changed.',
      'lowDataMode': 'Low data mode',
      'lowDataModeSubtitle': 'Uses less data: prices update every 5 seconds, charts load fewer candles without animation, images load smaller, and tabs you aren’t viewing don’t refresh by themselves.',
      'lowDataPillLabel': 'Low data mode is on. Prices update every 5 seconds and charts show fewer candles.',
      'lowDataSuggestTitle': 'Use less data?',
      'lowDataSuggestMobile': 'You’re on mobile data. Low data mode updates prices less often and loads smaller charts and images.',
      'lowDataSuggestSlow': 'Your connection looks slow. Low data mode updates prices less often and loads smaller charts and images.',
      'lowDataTurnOn': 'Turn on',
      'lowDataNotNow': 'Not now',
      'lowDataTurnedOn': 'Low data mode is on. You can turn it off in Settings.',
      'feedStatusLabel': 'Price feed: {status}',
      'feedSourceReal': 'Source: live market data',
      'change24h': '24h',
      'chartCandles': 'Candles',
      'chartLine': 'Line',
      'chartArea': 'Area',
      'chartType': 'Chart type',
      'timeframe': 'Timeframe',
      'indicators': 'Indicators',
      'indicatorsCount': 'Indicators, {count} on',
      'indSma': 'SMA 20',
      'indSmaHint': 'Simple moving average',
      'indEma': 'EMA 50',
      'indEmaHint': 'Exponential moving average',
      'indBollinger': 'Bollinger (20, 2)',
      'indBollingerHint': 'Volatility bands around the price',
      'indRsi': 'RSI 14',
      'indRsiHint': 'Momentum, in a panel under the chart',
      'indMacd': 'MACD (12, 26, 9)',
      'indMacdHint': 'Trend momentum, in a panel under the chart',
      'indicatorsNote': 'Calculated from the prices shown on the chart.',
      'done': 'Done',
      'chartEmpty': 'No price history for this timeframe yet.',
      'chartError': 'The chart could not be loaded.',
      'chartLabel': '{symbol} {timeframe} chart. Last price {price}, {change} over the visible candles. High {high}, low {low}.',
      'zoneEntry': 'Entry',
      'zoneTarget': 'Target',
      'zoneStop': 'Stop',
      'modelRead': 'Model read',
      'probabilityCaption': 'chance the target is reached before the stop',
      'riskRewardLabel': 'Reward : risk',
      'timeframesAgree': '{count} of {total} timeframes agree',
      'validUntil': 'Valid until {time}',
      'noSetupTitle': 'No setup right now',
      'noSetupBody': 'The model sees no clear opportunity on 15m, 1h or 4h. That is a valid answer.',
      'signalDisclaimer': 'A probability, not a promise. An entry zone may not be filled, and a stop does not cap losses.',
      'showReadOnChart': 'Show the {timeframe} read on the chart',
      'readNoSetup': '{timeframe}: no setup',
      'setAlert': 'Set alert',
      'priceAlert': 'Price alert',
      'alertTargetLabel': 'Target price',
      'alertNow': 'Now {price}',
      'alertRisesTo': 'Alert me when it rises to {price}',
      'alertFallsTo': 'Alert me when it falls to {price}',
      'alertNote': 'Note (optional)',
      'alertCreate': 'Create alert',
      'alertCreated': 'Alert set: {symbol} at {price}',
      'alertDelivery': 'Delivered as a notification.',
      'alertErrorEmpty': 'Enter a price',
      'alertErrorInvalid': 'Enter a valid number',
      'alertErrorPositive': 'The price must be above zero',
      'alertErrorCurrent': 'That is the current price',
      'alertCreateFailed': 'The alert could not be saved. Try again.',
      'yourAlerts': 'Your alerts',
      'alertActive': 'Active',
      'alertPaused': 'Paused',
      'alertTriggered': 'Triggered',
      'alertPause': 'Pause',
      'alertResume': 'Resume',
      'alertDelete': 'Delete',
      'alertDeleted': 'Alert deleted',
      'alertActionFailed': 'That did not work. Try again.',
      'undo': 'Undo',
      'alertRowRises': 'Rises to {price}',
      'alertRowFalls': 'Falls to {price}',
      'alertRowMoves': 'Moves ±{pct}%',
      'alertRowMovesWithin': 'Moves ±{pct}% within {minutes} min',
      'alertLimitReached': 'You’ve reached the limit of active alerts. Pause or delete one, then try again.',
      'alertRejected': 'The server didn’t accept this alert. Check the level and the expiry, then try again.',
      'alertGone': 'This alert no longer exists. Pull to refresh the list.',
      'alertRowLabel': '{rule}, {state}. Swipe to delete.',
      // H4a: alert states + workspace undo/redo
      'alertExpired': 'Expired',
      'alertTriggeredAt': 'Triggered at {price}',
      'alertUntil': 'Until {time}',
      'alertWaitsForCross': 'Waits for a new cross',
      'alertSetAgain': 'Set again',
      'alertsActiveHeading': 'Active alerts',
      'alertsHistoryHeading': 'Alert history',
      'alertsNoActive': 'No active alerts.',
      'alertExpiryLabel': 'Expires',
      'alertExpiryNone': 'No expiry',
      'alertExpiryDay': '1 day',
      'alertExpiryWeek': '1 week',
      'alertExpiryMonth': '1 month',
      'alertExpiryHint': 'An expired alert stops and never fires.',
      'alertsOffline': 'You’re offline. Alerts are checked again when prices update.',
      'workspaceUndo': 'Undo',
      'workspaceRedo': 'Redo',
      'workspaceUndoLabel': 'Undo last workspace change',
      'workspaceRedoLabel': 'Redo last workspace change',
      'workspaceUndone': 'Change undone',
      'workspaceRedone': 'Change redone',
      // Design system (redesign 2026-10)
      'appName': 'AI Trading Assistance',
      'appTagline': 'Gold & FX research',
      'appearance': 'Appearance',
      'themeLight': 'Light',
      'themeDark': 'Dark',
      'themeSystem': 'System',
      'sourceLive': 'Live',
      'sourceHistorical': 'Historical',
      'sourceModel': 'Model output',
      'sourceUser': 'Your input',
      'sourceDemo': 'Simulated',
      'sourceUnavailable': 'Not connected',
      'directionUp': 'Up',
      'directionDown': 'Down',
      'directionFlat': 'Unchanged',
      'tryAgain': 'Try again',
      'somethingWentWrong': 'Something went wrong',
      'loading': 'Loading',
      'showPassword': 'Show password',
      'hidePassword': 'Hide password',
      // Profile + Settings (redesign 2026-10, stage B)
      'profilePlan': 'Plan',
      'passwordAndSecurity': 'Password & security',
      'passwordAndSecuritySubtitle': 'Change your password',
      'settings': 'Settings',
      'settingsSubtitle': 'Appearance, language, notifications, risk limits',
      'helpAndAbout': 'Help & about',
      'helpAndAboutSubtitle': 'Questions, legal and app version',
      'save': 'Save',
      'changePhoto': 'Change photo',
      'discardChangesTitle': 'Discard changes?',
      'discardChangesBody': 'Your edits to your profile will be lost.',
      'discard': 'Discard',
      'keepEditing': 'Keep editing',
      'changePasswordIntro': 'Enter your current password, then choose a new one.',
      'riskGroup': 'Capital & risk',
      'riskLimits': 'Capital & risk limits',
      'riskLimitsIntro': 'You enter these yourself. They size trades and check signals against your limits. The app never sees your broker account.',
      'riskLimitsSummary': '{capital} · {perTrade} per trade · {daily} a day',
      'riskLimitsSummaryNoCapital': 'Capital not set · {perTrade} per trade · {daily} a day',
      'riskCapitalLabel': 'Account capital',
      'riskCapitalHelper': 'Leave it empty if you prefer. Trade sizing will ask for it.',
      'riskPerTradeLabel': 'Maximum risk per trade',
      'riskDailyLabel': 'Daily loss limit',
      'riskErrCapital': 'Enter an amount above zero',
      'riskErrRange': 'Enter a value from {min} to {max}',
      'riskErrDailyBelow': 'The daily limit must be at least the risk per trade',
      'riskLimitsSaved': 'Risk limits saved',
      'notifChannels': 'Channels',
      'channelPush': 'Push',
      'channelPushHint': 'On this phone',
      'channelEmail': 'Email',
      'channelEmailHint': 'To your account email',
      'channelTelegram': 'Telegram',
      'kindPriceAlert': 'Price alerts',
      'kindOpportunity': 'Opportunities',
      'kindSystem': 'System',
      'aboutShort': 'A research assistant for gold and FX: charts, a model’s probabilities and your own risk limits in one place.',
      'neverTradesTitle': 'It never trades.',
      'neverTradesBody': 'It does not connect to a broker and never places, changes or closes an order. Every decision stays with you.',
      'faqModelReadQ': 'What is a model read?',
      'faqModelReadA': 'The model’s estimate, for one instrument and timeframe, of the chance that the target is reached before the stop. It is a probability, not a promise, and it can be wrong.',
      'faqSimulatedQ': 'Why does some data say “Simulated”?',
      'faqSimulatedA': 'Until the app is connected to the live service, prices and model outputs are generated on your phone. They show how the app works, not what the market is doing.',
      'faqAccuracyQ': 'How accurate is the model?',
      'faqAccuracyA': 'Signals shows the share of past signals that reached the target before the stop, and how many signals that share is based on. Past accuracy is not a promise of future results.',
      'faqStrategyQ': 'What does “Strategy” change?',
      'faqStrategyA': 'Which signals you see. Your analysis method decides how signals are found; your instruments, timeframes, directions and minimums filter the list.',
      'thirdPartyNotices': 'Third-party notices',
      'thirdPartyNoticesSubtitle': 'Open-source licences, fonts included',
      'versionLine': 'Version {version} ({build})',
      'legalDataTitle': 'Data on this phone',
      'legalUpdated': 'Last updated 25 October 2026',
      'legalRiskIntro': 'Please read this before using any analysis in the app. It explains what the app does, what it does not do, and the limits of everything it shows.',
      'legalRisk1Title': '1. What the app is',
      'legalRisk1Body': 'AI Trading Assistance is a research and decision-support tool for gold (XAU/USD) and major FX pairs. It shows charts, a model’s assessment and position-sizing calculations based on figures you enter. It is not financial advice, it is not a broker, and it never places, changes or closes trades. Any trading decision, and its consequences, are yours.',
      'legalRisk2Title': '2. Trading risk',
      'legalRisk2Body': 'Trading gold and FX carries a high level of risk and may not suit everyone. Leveraged products can lose value quickly. Do not trade money you cannot afford to lose. A stop-loss is an instruction, not a promise: prices can gap past it. An entry zone is an area of interest, and an order there may not be filled.',
      'legalRisk3Title': '3. Model outputs are estimates',
      'legalRisk3Body': 'The probability is the model’s estimate that the target is reached before the stop. It can be wrong, and it is not a prediction that something will happen. The reasons shown explain the output; they do not prove the market will follow.',
      'legalRisk4Title': '4. Simulated data',
      'legalRisk4Body': 'Until the app is connected to the live service, market data, model outputs and accuracy figures are simulated on your phone and labelled “Simulated”. They are examples of the workflow, not market information. Past or simulated results are not a promise of future results.',
      'legalRisk5Title': '5. Risk calculations depend on your inputs',
      'legalRisk5Body': 'Position size, money at risk and limit checks are calculated from the capital, risk percentage, entry and stop you enter, and assume the stop fills at its price. The app never guesses broker details: it shows size in units of the base asset, not lots, and does not calculate margin.',
      'legalRisk6Title': '6. About this document',
      'legalRisk6Body': 'This disclosure is informational. It was written for a graduation project and has not been reviewed as a legal document; it is not a substitute for advice from a licensed professional.',
      'legalDataIntro': 'This page lists what the app keeps on your phone and why. It describes the app as built today.',
      'legalData1Title': 'No analytics or trackers',
      'legalData1Body': 'The app includes no analytics, advertising or tracking code. Its fonts are bundled with the app, not loaded from third parties.',
      'legalData2Title': 'What is stored, and why',
      'legalData2Body': 'Your appearance setting, capital and risk limits, strategy filter and notification preferences are kept in the app’s storage. Your signed-in session and your language are kept in the phone’s secure storage. Price alerts, news and notifications are kept in memory only.',
      'legalData3Title': 'How to remove it',
      'legalData3Body': 'Logging out removes your session. Uninstalling the app, or clearing its storage in your phone’s settings, removes everything listed here.',
      'communityNews': 'News',
      'expertsIntro': 'Experienced traders you can subscribe to for their premium posts. Their views are their own, not financial advice.',
      'expertsEmpty': 'No experts listed yet',
      'expertMarkets': 'Markets: {markets}',
      'expertSubscribe': 'Subscribe',
      'accuracyLine': 'Model accuracy {rate} · {count} past signals · last {days} days',
      'accuracyNoResults': 'No finished signals in the last {days} days yet',
      'accuracyCaption': 'Share of past signals that reached the target before the stop.',
      'accuracyError': 'Accuracy could not be loaded.',
      'strategyIntro': 'Choose how signals are found and which ones you see.',
      'strategyInstruments': 'Instruments',
      'strategyTimeframes': 'Timeframes',
      'strategyDirections': 'Directions',
      'strategyMinProbability': 'Minimum probability',
      'strategyMinRiskReward': 'Minimum reward : risk',
      'strategyAny': 'Any',
      'strategyRiskFit': 'Only signals that fit my risk limits',
      'strategyRiskFitHint': 'Uses your capital and limits from Settings.',
      'strategyRiskFitNoCapital': 'Set your capital in Settings → Capital & risk to check this.',
      'strategyPickOne': 'Pick at least one instrument, timeframe and direction.',
      'strategyReset': 'Reset to defaults',
      'strategySaved': 'Strategy saved',
      'strategySavedState': 'Saved',
      'sizeTrade': 'Size this trade',
      'sizeFromRead': 'From the {timeframe} model plan',
      'sizePosition': 'Position size',
      'sizeUnits': '{units} {currency}',
      'sizeOunces': '{units} oz',
      'sizeMoneyAtRisk': 'Money at risk',
      'sizeStopDistance': 'Stop distance',
      'sizePips': '{pips} pips',
      'sizeReward': 'If the target is reached',
      'sizeRiskLabel': 'Risk for this trade',
      'sizeTargetLabel': 'Target (optional)',
      'sizeCapitalHint': 'Set it once in Settings → Capital & risk to fill this in.',
      'sizeIncomplete': 'Enter capital, risk, entry and stop to see the size.',
      'sizeErrStopEqual': 'The stop must differ from the entry.',
      'sizeErrTarget': 'The target must be on the other side of the entry from the stop.',
      'sizeErrRisk': 'Risk cannot be more than 100% of capital.',
      'sizeNote': 'A calculation only. Size is in units of the base asset because lots depend on your broker. The app never places trades.',
      'limitWithin': 'Within your limit',
      'limitNear': 'Close to your limit',
      'limitBreach': 'Above your limit',
      'limitDetail': '{risk} of capital against your {limit} per-trade limit.',
      // Auth, Assistant, Notifications, News (redesign 2026-10, stage C)
      'welcomeBody': 'Charts, a model’s probabilities and your own risk limits for gold and FX, with every decision left to you.',
      'createAccountAction': 'Create account',
      'logIn': 'Log in',
      'haveAccount': 'Already have an account?',
      'noAccount': 'New here?',
      'registerTitle': 'Create your account',
      'fullName': 'Full name',
      'fullNameRequired': 'Enter your full name.',
      'fullNameTooLong': 'Keep the name under 60 characters.',
      'confirmPasswordLabel': 'Confirm password',
      'passwordCheckLength': '8+ characters',
      'passwordCheckLetter': 'A letter',
      'passwordCheckNumber': 'A number',
      'passwordMaxChars': 'Use at most 128 characters',
      'passwordNeedsLetter': 'Add at least one letter',
      'checkMet': 'met',
      'checkNotMet': 'not met',
      'registerAdviceAck': 'I understand this is not financial advice.',
      'registerAdviceRequired': 'Please confirm you understand the app does not give financial advice.',
      'registerFailed': 'We couldn’t create your account. Try again.',
      'loginTitle': 'Welcome back',
      'loginFailed': 'We couldn’t log you in. Try again.',
      'otpTitle': 'Verify your WhatsApp number',
      'otpBody': 'Enter the 5-digit code we sent on WhatsApp to',
      'otpLabel': 'Verification code',
      'otpIncomplete': 'Enter all 5 digits.',
      'otpVerify': 'Verify',
      'otpResendIn': 'Resend code in {time}',
      'otpResend': 'Resend code',
      'otpResent': 'A new code is on its way on WhatsApp.',
      'otpDoneTitle': 'You’re all set.',
      'otpDoneBody': 'Your WhatsApp number is verified.',
      'otpContinue': 'Continue',
      'notifInbox': 'Inbox',
      'notifInboxCount': 'Inbox · {count}',
      'notifAlerts': 'Alerts',
      'notifAlertsCount': 'Alerts · {count}',
      'filterAll': 'All',
      'notifMarkAllRead': 'Mark all as read',
      'notifMarkRead': 'Mark as read',
      'notifMarkUnread': 'Mark as unread',
      'notifDelete': 'Delete',
      'notifDeleted': 'Notification deleted',
      'notifShowMore': 'Show more',
      'notifUnread': 'Unread',
      'notifActionFailed': 'That didn’t work. Try again.',
      'notifLoadError': 'Notifications could not be loaded.',
      'notifEmptyTitle': 'You’re all caught up',
      'notifEmptyBody': 'Price alerts, model opportunities and account notices will appear here.',
      'notifFilterEmpty': 'Nothing under {kind}',
      'alertsEmptyTitle': 'No price alerts',
      'alertsEmptyBody': 'Open an instrument from Home and tap Set alert to hear when price reaches a level.',
      'alertsHint': 'Swipe a row to delete it. Tap it to open the instrument.',
      'moodTitle': 'Market mood · 24h',
      'moodPositive': 'Leaning positive',
      'moodNegative': 'Leaning negative',
      'moodMixed': 'Mixed',
      'moodNone': 'Not enough news yet',
      'moodCounts': '{positive} positive, {neutral} neutral, {negative} negative',
      'sentimentPositive': 'Positive',
      'sentimentNegative': 'Negative',
      'sentimentLabel': 'News tone: {label}',
      'sentimentNote': 'The tone tag is a model’s reading of the text, not a price forecast.',
      'newsEmpty': 'No news right now',
      'newsEmptyBody': 'Pull down to check again.',
      'newsLoadError': 'News could not be loaded.',
      'newsNotFound': 'This story is no longer available.',
      'comments': 'Comments',
      'commentsTitle': 'Comments · {count}',
      'commentsEmpty': 'No comments yet',
      'commentsEmptyBody': 'Be the first to share what you make of this.',
      'commentHint': 'Add a comment',
      'commentSend': 'Post comment',
      'commentDelete': 'Delete comment',
      'commentDeleted': 'Comment deleted',
      'commentActionFailed': 'That didn’t work. Try again.',
      'newsOpenOriginal': 'Open original',
      'newsOpenOriginalHint': 'Opens the full article inside the app',
      'newsOpenOriginalFailed': 'Couldn’t open the article. Try again.',
      'newsNoSummary': 'This story has no summary.',
      'readerBack': 'Back to the story',
      'readerOpenInBrowser': 'Open in browser',
      'readerOpenInBrowserHint': 'Opens this page in your browser app',
      'readerLoadingPage': 'Loading the article',
      'readerErrorTitle': 'This page didn’t load',
      'readerErrorBody': 'The site may be slow or unavailable. Try again, or open it in your browser.',
      'newsShowMore': 'Show more news',
      'sentimentNotAnalysed': 'Not analysed yet',
      'commentsShowMore': 'Show more comments',
      'commentReply': 'Reply',
      'commentReplyTo': 'Reply to {name}',
      'commentReplyingTo': 'Replying to {name}',
      'commentEdit': 'Edit',
      'commentEditing': 'Editing your comment',
      'commentSave': 'Save changes',
      'commentCancelReply': 'Cancel reply',
      'commentCancelEdit': 'Cancel editing',
      'commentEdited': 'edited',
      'commentHiddenNote': 'Hidden by moderators. Only you can see it.',
      'commentUpdated': 'Comment updated',
      'commentForbidden': 'You can’t do that with this comment.',
      'commentGone': 'This comment or story no longer exists.',
      'commentRejected': 'Comments must be 1 to 2,000 characters.',
      'asstContext': 'Context',
      'asstContextLabel': 'Context: {value}',
      'asstContextHint': 'Changes the instrument',
      'asstContextTitle': 'What the assistant looks at',
      'asstContextBody': 'Pick an instrument. The assistant reads its live price and 24-hour change, plus the latest news and upcoming USD events.',
      'asstContextNone': 'No instrument',
      'asstContextNoneHint': 'General questions',
      'asstEmptyTitle': 'Ask about {symbol}',
      'asstEmptyTitleGeneral': 'Ask about gold and FX',
      'asstEmptyBody': 'Answers use the platform’s live price, news and economic calendar. For learning only: the assistant never tells you to buy or sell.',
      'asstSessionNote': 'This conversation is kept only while the app is open.',
      'asstSuggestMoving': 'What is moving {symbol} today?',
      'asstSuggestMovingGeneral': 'What is moving gold today?',
      'asstSuggestEvents': 'Which big USD events are coming up?',
      'asstSuggestNews': 'Sum up the latest news and its mood',
      'asstHint': 'Ask about prices, news or events',
      'asstSend': 'Send',
      'asstStop': 'Stop',
      'asstAttach': 'Analyze a chart image',
      'asstAttachTitle': 'Analyze a chart image',
      'asstAttachBody': 'PNG, JPEG or WebP, up to 5 MB. The same image again within 24 hours does not use another analysis.',
      'asstImageUnreadable': 'The image could not be opened.',
      'asstChartImage': 'Chart image you sent',
      'asstNewChat': 'New conversation',
      'asstWillClear': 'Conversation will be cleared',
      'asstReplying': 'Assistant is replying',
      'asstFailed': 'The assistant could not answer.',
      'asstOffline': 'You are offline. The assistant needs a connection.',
      'asstAiName': 'AI assistant',
      'asstMessageSpoken': '{sender}, {time}: {text}',
      'asstSending': 'Sending…',
      'asstNotSent': 'Not sent',
      'chatQuotaLeft': '{remaining} of {limit} questions left today',
      'chatQuotaNone': 'No questions left today. {reset}',
      'chartQuotaLeft': '{remaining} of {limit} analyses left today',
      'chartQuotaNone': 'No analyses left today. {reset}',
      'quotaResetsToday': 'Resets at {time}.',
      'quotaResetsTomorrow': 'Resets tomorrow at {time}.',
      'chartLimitChat': 'You can still ask questions in the chat.',
      'chatErrQuota': 'You’ve used all your questions for today.',
      'chatErrInvalid': 'This conversation couldn’t be sent. Start a new conversation and try again.',
      'chatErrUnavailable': 'The assistant isn’t available right now. Try again later.',
      'chatErrBusy': 'The assistant is busy. Try again in a moment.',
      'chatErrBusyIn': 'The assistant is busy. Try again in {seconds} s.',
      'chatErrUnknownInstrument': 'The assistant can’t use this instrument. Choose another one in Context.',
      'chatErrTimeout': 'The assistant took too long. Try again.',
      'chatErrOffline': 'You’re offline. Not sent.',
      'chatErrStopped': 'Stopped before the answer.',
      'chartActionTitle': 'Analyze a chart image',
      'chartActionBody': 'Send a screenshot of a price chart. The AI reads the trend, key levels and patterns.',
      'chartPreviewLabel': 'Chart image to analyze',
      'chartFileSize': '{type} · {size} MB',
      'chartFileSizeUnknownType': '{size} MB',
      'chartRemove': 'Remove',
      'chartAnalyzing': 'Analyzing the chart image…',
      'chartFailed': 'The chart could not be analyzed.',
      'chartOffline': 'You are offline. Nothing was sent.',
      'chartOrAsk': 'Or ask a question',
      'chartErrQuota': 'You’ve used all your chart analyses for today.',
      'chartErrTooLarge': 'This image is over 5 MB. Choose a smaller one or crop it.',
      'chartErrWrongType': 'Use a PNG, JPEG or WebP image.',
      'chartErrTooSmall': 'The image is too small. Use at least 200 × 200 pixels.',
      'chartErrTooManyPixels': 'The image has too many pixels. Use a normal screenshot.',
      'chartErrInvalid': 'This file couldn’t be read as an image.',
      'chartErrNotChart': 'This doesn’t look like a price chart. It still used one analysis.',
      'chartErrCouldNot': 'The picture couldn’t be analysed and it used one analysis. Try another image.',
      'chartErrBusy': 'The analysis service is busy. Try again in a moment.',
      'chartErrBusyIn': 'The analysis service is busy. Try again in {seconds} s.',
      'chartErrUnavailable': 'Chart analysis isn’t available right now. Try again later.',
      'chartErrTimeout': 'The analysis took too long. Try again.',
      'chartStored': 'Same image within 24 hours: saved result, not counted',
      'chartResultTitle': 'Chart analysis',
      'chartViewAnalysis': 'View analysis',
      'chartAnalysedAt': 'Analysed {time}',
      'chartActionWait': 'Wait',
      'chartIdeaTitle': 'The AI’s idea',
      'chartTrend': 'Trend',
      'chartTrendRising': 'Uptrend',
      'chartTrendFalling': 'Downtrend',
      'chartTrendSideways': 'Sideways',
      'chartTrendStrength': 'strength {value}',
      'chartEntryZone': 'Entry zone {low} – {high}',
      'chartConfidence': 'The model’s own estimate: {value}',
      'chartSummaryTitle': 'Summary',
      'chartKeyLevels': 'Key levels',
      'chartSupport': 'Support',
      'chartResistance': 'Resistance',
      'chartLevelsEngine': 'From live {symbol} {timeframe} prices on the platform.',
      'chartLevelsEngineLatest': 'The picture’s last candle wasn’t readable, so the newest bar was used.',
      'chartLevelsReader': 'Read from the picture’s pixels.',
      'chartLevelsReaderCandles': 'Read from {count} candles in the picture.',
      'chartLevelsModel': 'Read from the picture by the AI. Exact prices may differ.',
      'chartReaderSkipped': 'Chart reader not used: {reason}.',
      'chartReaderUnavailable': 'not available',
      'chartReaderError': 'an error',
      'chartReaderNoPlot': 'no chart area found',
      'chartReaderNoAxis': 'no price axis found',
      'chartReaderNoLevels': 'no levels found',
      'chartPatternsTitle': 'Patterns',
      'chartNotAdvice': 'This analysis is educational, not investment advice.',
      'chartPatternRange': 'Range',
      'chartPatternDoubleTop': 'Double top',
      'chartPatternDoubleBottom': 'Double bottom',
      'chartPatternAscendingTriangle': 'Ascending triangle',
      'chartPatternDescendingTriangle': 'Descending triangle',
      'chartPatternHeadShoulders': 'Head and shoulders',
      'chartPatternInverseHeadShoulders': 'Inverse head and shoulders',
      'chartPatternFlag': 'Flag',
      'chartIndicatorsTitle': 'Indicators seen',
      'chartReasoningTitle': 'Why',
      'chartWarningsTitle': 'Warnings',
      'chartTriadTitle': 'TRIAD reading',
      'chartTriadSignal': 'Signal',
      'chartTriadNoTrade': 'No trade',
      'chartTriadDemo': 'Demo / forward test',
      'chartResultNotFound': 'This analysis isn’t available.',
      'chartResultNotChart': 'This picture wasn’t a price chart.',
      'chartResultError': 'The analysis could not be loaded.',
      'chartBackToAssistant': 'Back to the assistant',
      'authOffline': 'You are offline. Connect to the internet and try again.',
      'welcomeTitle': 'A clearer way to read the markets.',
      'loginSubtitle': 'Log in to continue your research.',
      'registerSubtitle': 'It takes a minute. You’ll confirm your email next.',
      'authDisclaimer': 'Analysis and decision support only. Not financial advice, not a broker.',
      'notAdviceNotice': 'Signals are for educational purposes and are not investment advice.',
      'otpVerifiedRow': 'WhatsApp number verified',
      'communityPosts': 'Posts',
      'postsIntro': 'Ideas shared by the community. Not financial advice.',
      'postsEmptyTitle': 'No posts yet',
      'postsEmptyBody': 'Share what you’re watching on gold or FX.',
      'postsLoadError': 'Posts could not be loaded.',
      'newPost': 'New post',
      'newPostTitle': 'New post',
      'newPostAs': 'Posting as {name}',
      'newPostLabel': 'Your post',
      'newPostHint': 'What are you watching on gold or FX?',
      'newPostInstrument': 'Instrument (optional)',
      'newPostNote': 'Posts are public to everyone in Community. Share analysis, not instructions to trade.',
      'newPostNotAdvice': 'Shared opinions are not financial advice.',
      'postAction': 'Post',
      'postShared': 'Post shared',
      'postFailed': 'Your post wasn’t shared. Check your connection and try again.',
      'postOffline': 'You’re offline. Your post was not sent.',
      'postOptions': 'Post options',
      'postDelete': 'Delete post',
      'postDeleted': 'Post deleted',
      'postActionFailed': 'That didn’t work. Try again.',
      'postLikes': 'Like, {count}',
      'postOpenInstrument': 'Open {symbol}',
      'postReport': 'Report post',
      'postReported': 'Reported',
      'reportTitle': 'Report this post',
      'reportBody': 'Tell us what’s wrong. A moderator will review it, and the author is not told who reported.',
      'reportSpam': 'Spam or advertising',
      'reportMisleading': 'Misleading, or promises profits',
      'reportAbusive': 'Abusive or hateful',
      'reportOther': 'Something else',
      'reportSend': 'Send report',
      'reportSent': 'Thanks. A moderator will review this post.',
      // R6b: الأدوار + المنشورات الحقيقية
      'postAuthorWithRole': '{name}, {role}',
      'postLockedNote': 'For subscribers',
      'postCommentsLocked': 'Comments are for subscribers',
      'postReadMore': 'Read more',
      'postShowLess': 'Show less',
      'newPostSubscribersOnly': 'Subscribers only',
      'newPostSubscribersOnlyHint': 'Only your subscribers can read the full post. Others see a short preview.',
      'postForbidden': 'You can’t post from this account right now. Your text is kept.',
      'postDailyLimit': 'You’ve reached today’s post limit. Try again in {wait}.',
      'postDailyLimitLater': 'You’ve reached today’s post limit. Try again later.',
      'waitHours': '{n} h',
      'postRejected': 'This post can’t be shared as written. Check the text and links, then try again.',
      'postGone': 'This post no longer exists.',
      'postNotAllowed': 'You can’t do that with this post.',
      'postsLoadMoreError': 'More posts could not be loaded.',
      'expertMarketForex': 'Forex',
      'expertMarketGold': 'Gold',
      'expertMarketCommodities': 'Commodities',
      'expertMarketCrypto': 'Crypto',
      'expertMarketStocks': 'Stocks',
      'expertMarketIndices': 'Indices',
      'langNameArabic': 'Arabic',
      'langNameEnglish': 'English',
      'langNameFrench': 'French',
      'langNameGerman': 'German',
      'langNameSpanish': 'Spanish',
      'langNameTurkish': 'Turkish',
      'expertLanguages': 'Languages: {languages}',
      'expertResponseTime': 'Replies: {hint}',
      'expertOpenProfile': '{name}, expert. Open profile',
      'expertSubscribeToPlan': 'Subscribe to {name}, plan {plan}',
      'subscribeDemoPayments': 'No real money: demo payments. You enter a test card on the next page, never in the app.',
      'subscribeContinue': 'Continue to payment',
      'checkoutAlreadySubscribed': 'You’re already subscribed to {name}.',
      'checkoutPlanUnavailable': 'This plan is no longer available. Nothing was charged.',
      'checkoutOwnPlan': 'You can’t subscribe to your own plan.',
      'checkoutSignedOut': 'Your session has ended. Log in again to subscribe.',
      'checkoutRateLimited': 'Too many attempts. Try again in a moment.',
      'checkoutRateLimitedIn': 'Too many attempts. Try again in {wait}.',
      'checkoutFailed': 'Payment failed. Nothing was charged.',
      'checkoutPending': 'Your payment is being confirmed. Pull down to refresh in a moment.',
      'checkoutExpired': 'The payment page expired. Nothing was changed.',
      'checkoutNothingChanged': 'Payment closed. Nothing was changed.',
      'checkoutOffline': 'The payment page opens when you’re back online. Nothing was charged.',
      'checkoutLoading': 'Loading the payment page',
      'checkoutClose': 'Close payment page',
      'checkoutTitle': 'Payment',
      'checkoutErrorTitle': 'The payment page didn’t load',
      'checkoutErrorBody': 'Nothing was charged. Check your connection and try again.',
      'subscriptionChangedOnServer': 'This subscription has already changed. Its status is up to date now.',
      'subscriptionEndsOn': 'Ends {date}',
      'subscriptionTrialUntil': 'Trial ends {date}',
      'subscriptionRenewsOn': 'Renews {date}',
      'subscriptionPaymentProblem': 'Payment problem: the last renewal failed.',
      'subscriptionPaymentProblemUntil': 'Payment problem: the last renewal failed. Access continues until {date}.',
      'subscriptionPlan': 'Plan: {plan}',
      'subscriptionCancelTitle': 'Cancel your subscription to {name}?',
      'subscriptionCancelBody': 'You keep access until {date}. You can resume before then.',
      'subscriptionKeep': 'Keep subscription',
      'subscriptionCancel': 'Cancel subscription',
      'subscriptionCanceledSnack': 'Subscription canceled. It ends on {date}.',
      'subscriptionResume': 'Resume subscription',
      'subscriptionResumedSnack': 'Subscription resumed.',
      'expertsLoadError': 'Experts could not be loaded.',
      'expertsOfflineBody': 'Experts load when you’re back online.',
      'expertsLoadMoreError': 'More experts could not be loaded.',
      'expertLoadError': 'This profile could not be loaded.',
      'expertNotFound': 'This expert is no longer listed',
      'expertPlansTitle': 'Plans',
      'expertNoPlans': 'No plans are open right now.',
      // R8b: بطاقات الخطط، الملف، الـ sheet
      'planPerMonth': '/ month',
      'planPerYear': '/ year',
      'planPriceSpokenMonth': '{price} per month',
      'planPriceSpokenYear': '{price} per year',
      'dayCount1': '1 day',
      'dayCount2': '2 days',
      'dayCountFew': '{count} days',
      'dayCountMany': '{count} days',
      'planTrialPill': '{days} free',
      'planTrialShort': '{count}-day free trial',
      'planStartTrial': 'Start {count}-day free trial',
      'planTrialThen': 'Free for {days}, then {price}',
      'planSubscribeFor': 'Subscribe · {price}',
      'planFrom': 'From {price}',
      'planYourPlan': 'Your plan',
      'planWhatYouGet': 'What you get',
      'planIncludes': 'includes {perks}',
      'perkPremiumPosts': 'Subscriber posts',
      'perkChat': 'Private chat',
      'perkSignalsFeed': 'Expert signals',
      'planCancelAnyTime': 'Cancel any time',
      'expertOwnProfileNote': 'This is how traders see your profile.',
      'expertBioMore': 'More',
      'expertBioLess': 'Less',
      'expertSubscribers1': '1 subscriber',
      'expertSubscribers2': '2 subscribers',
      'expertSubscribersFew': '{count} subscribers',
      'expertSubscribersMany': '{count} subscribers',
      'subscriptionStatusTitle': 'Subscribed · {plan}',
      'postSubscribeHint': 'See {name}’s plans',
      'postsOfflineTitle': 'You’re offline',
      'postsOfflineBody': 'Posts will load when you’re back online.',
      'postsOfflineAction': 'You’re offline. Try again when you’re connected.',
      // Signals list + detail (stage D1)
      'signalsListTitle': 'Opportunities',
      'signalsError': 'Signals could not be loaded.',
      'signalsOfflineBody': 'Signals will load when you’re back online.',
      'signalsOfflineAction': 'You’re offline. Try again when connected.',
      'signalRowLabel': '{symbol}, {name}. {direction}, {probability} chance, {timeframe}, {age}',
      'signalRowHint': 'Opens the signal',
      'signalGenerated': 'Generated {age}',
      'signalPlanTitle': 'The plan',
      'signalPipsAway': '{pips} pips from entry',
      'signalWhyTitle': 'Why the model sees this',
      'reasonAgreement': '{count} of {total} timeframes point the same way.',
      'reasonChance': 'About {count} in 10 similar setups reached the target before the stop. This one can still fail.',
      'reasonRewardRisk': 'The target is {ratio}× as far away as the stop.',
      'reasonVolatilityHigh': 'This instrument is moving fast, so price can pass the levels quickly.',
      'reasonVolatilityLow': 'Price is moving calmly, so the plan may take longer to play out.',
      // Strategy (A3): method reasons, influence, request analysis
      'reasonMaCrossUp': 'The 10-period average is above the 30-period average on the {timeframe} chart, so the trend points up.',
      'reasonMaCrossDown': 'The 10-period average is below the 30-period average on the {timeframe} chart, so the trend points down.',
      'reasonRsiOversold': 'RSI (14) is {value} on the {timeframe} chart: price fell far and fast, so a turn up has a higher probability.',
      'reasonRsiOverbought': 'RSI (14) is {value} on the {timeframe} chart: price rose far and fast, so a turn down has a higher probability.',
      'reasonNoSetupMa': 'The 10- and 30-period averages on the {timeframe} chart show no confirmed cross yet.',
      'reasonNoSetupRsi': 'RSI (14) is {value} on the {timeframe} chart: no confirmed turn yet.',
      'reasonInfluenceHigh': 'High',
      'reasonInfluenceMedium': 'Medium',
      'reasonInfluenceLow': 'Low',
      'reasonInfluenceLabel': 'Influence: {level}',
      'strategyTitle': 'Strategy',
      'strategyUsed': 'Strategy used: {method}',
      'requestedByYou': 'Requested by you',
      'analysisNoClearSetup': 'No clear setup right now',
      // Strategy UI (A3b): method section, card line, Request analysis
      'strategyMethodTitle': 'Analysis method',
      'strategyMethodsError': 'The analysis methods couldn’t load.',
      'strategyCardSummary': '{method} · {instruments}',
      'strategyCardDefault': 'Default: {method} · {instruments}',
      'strategyAboveProbability': 'above {value}',
      'requestAnalysisTitle': 'Request analysis',
      'requestAnalysisIntro': 'Analyze one instrument now. Results show a high-probability setup or say there is none.',
      'requestInstrument': 'Instrument',
      'requestPickInstrument': 'Pick an instrument to analyze.',
      'requestTimeframe': 'Timeframe',
      'requestMethodSaved': '{method} · from your saved strategy',
      'requestMethodOverride': '{method} · this request only',
      'requestChangeMethod': 'Change for this request',
      'requestUseSaved': 'Use my saved method',
      'requestOverrideNote': 'This applies to this request only. Your saved strategy doesn’t change.',
      'requestAnalyze': 'Analyze',
      'requestStepPending': 'Sending your request…',
      'requestStepAnalyzing': 'Analyzing {symbol} · {timeframe} with {method}…',
      'requestFailed': 'The analysis didn’t finish. Nothing was saved.',
      'requestInvalid': 'This request can’t be analyzed. Check the instrument and timeframe.',
      'requestOffline': 'You’re offline, so nothing was sent. Connect, then try again.',
      'requestNoSetupBody': 'Try another timeframe or method, or check again later.',
      'reasonsShowMore': 'More reasons ({count})',
      'reasonsShowLess': 'Fewer reasons',
      'signalExpiredTitle': 'This signal has expired',
      'signalExpiredBody': 'It was valid until {time}. Its levels are out of date; open the market for the current read.',
      'signalNotFoundTitle': 'Signal not available',
      'signalNotFoundBody': 'It may have expired or been replaced by a newer read.',
      'signalDetailError': 'The signal could not be loaded.',
      'openMarket': 'Open market',
      'backToSignals': 'Back to Signals',
      'signalExpiredBadge': 'Expired',
      'signalSummaryLabel': '{direction}, {probability} chance the target is reached before the stop, {timeframe}',

      // Insights
      'insightsTitle': 'Insights',
      'insightsPeriodsLabel': 'Period',
      'insightsPeriod7': '7 days',
      'insightsPeriod30': '30 days',
      'insightsPeriod90': '90 days',
      'insightsHitRate': 'Hit rate · last {period}',
      'insightsHeadlineCount': '{hits} of {count} finished signals reached the target before the stop',
      'insightsHeadlineMisses': '{count} hit the stop first',
      'insightsHeadlineLabel': 'Hit rate over the last {period}: {rate}. {hits} of {count} finished signals reached the target before the stop.',
      'insightsOverTime': 'Over time',
      'insightsChartCaption': 'Each point covers the signals that finished in that stretch. Tap a point to see how many.',
      'insightsChartLabel': 'Hit rate over time, last {period}: lowest {low}, highest {high}.',
      'insightsChartPoint': '{rate} · {count} signals',
      'insightsChartNoPoints': 'Not enough finished signals to draw a trend.',
      'insightsByInstrument': 'By instrument',
      'insightsByTimeframe': 'By timeframe',
      'insightsSignalsCount': '{count} signals',
      'insightsSmallSample': 'Small sample',
      'insightsRowLabel': '{name}: {rate}, {hits} of {count} signals reached the target.',
      'insightsRowEmptyLabel': '{name}: no finished signals.',
      'insightsNoteTitle': 'How to read this',
      'insightsIntro': 'The accuracy of the AI model’s signals. It is the same whichever analysis method you choose.',
      'insightsNoteBody': 'This is the AI model’s own record, independent of the analysis method in your strategy. Only signals that reached the target or the stop are counted; open and expired signals are left out. Figures from fewer than {min} signals are marked “Small sample”. Past results are not a promise of future results.',
      'insightsSimulatedNote': 'These figures are simulated on your phone until the app is connected to the live service.',
      'insightsEmptyTitle': 'No finished signals in this period',
      'insightsEmptyBody': 'A signal counts here once it reaches the target or the stop.',
      'insightsShowLonger': 'Show 90 days',
      'insightsError': 'The track record could not be loaded.',
      'insightsOfflineBody': 'The track record will load when you’re back online.',
      'accuracyOpenHint': 'Opens Insights',

      // Backtest
      'strategyTestPast': 'Test on past data',
      'strategyTestUsesSaved': 'Uses your saved strategy. Save first to test your changes.',
      'strategyRemove': 'Remove strategy',
      'strategyRemoved': 'Strategy removed. Showing every instrument.',
      'strategyAllInstruments': 'all instruments',
      'backtestUsingSaved': 'Using your saved strategy',
      'backtestUsingDefault': 'Using the default strategy',
      'backtestTitle': 'Backtest',
      'backtestDisclaimerSimulated': 'Simulated · past results are not a promise of future results',
      'backtestDisclaimer': 'Past results are not a promise of future results',
      'backtestIntro': 'See how past signals that match your strategy turned out.',
      'backtestPeriod1y': '1 year',
      'backtestPeriod2y': '2 years',
      'backtestPeriod3y': '3 years',
      'backtestPeriod5y': '5 years',
      'backtestStrategyLine': 'Filters: {timeframes} · {directions} · probability {probability} · reward : risk {rr}',
      'backtestRun': 'Run test',
      'backtestPickInstrument': 'Pick at least one instrument.',
      'backtestIdle': 'Choose instruments and a period, then run the test.',
      'backtestRunning': 'Testing on past data…',
      'backtestResults': 'Results · last {period}',
      'backtestSignals': 'Signals',
      'backtestSignalsCaption': 'matched your strategy and reached the target or the stop',
      'backtestHitRate': 'Hit rate',
      'backtestHitRateCaption': '{hits} of {count} signals reached the target first',
      'backtestAvgRiskReward': 'Average reward : risk',
      'backtestAvgRiskRewardCaption': 'planned, across {count} signals',
      'backtestMaxDrawdown': 'Max drawdown',
      'backtestMaxDrawdownCaption': 'largest drop from a high, across {count} signals',
      'backtestFigureLabel': '{name}: {value}, {caption}.',
      'backtestR': '{value} R',
      'backtestEquityTitle': 'Result over time',
      'backtestEquityCaption': 'In R, from {count} signals. 1 R is the amount at risk on one signal (entry to stop): a target adds its reward : risk, a stop takes away 1 R. Costs are not included.',
      'backtestEquityLabel': 'Result over time in R from {count} signals: ends at {end}, lowest {low}, highest {high}.',
      'backtestEquityPoint': '{r} · {count} signals',
      'backtestEmptyTitle': 'No past signals matched your strategy',
      'backtestEmptyBody': 'Try more instruments, a longer period, or wider filters in Strategy.',
      'backtestTryYear': 'Try 1 year',
      'backtestError': 'The test could not be run.',
      'backtestOfflineBody': 'The test will run when you’re back online.',
      'backtestNote': 'Each past signal counts once it reached its target or its stop; open and expired signals are left out. Figures from fewer than {min} signals are marked “Small sample”. This describes the past, not what will happen next.',
      // Workspaces (D4)
      'workspaces': 'Workspaces',
      'workspaceAll': 'All instruments',
      'workspacesIntro': 'Pick what the Home watchlist shows.',
      'workspacesHint': 'Make your own lists, for example one for gold and one for the majors.',
      'workspaceChipLabel': 'Workspace: {name}, {count}',
      'workspaceChipHint': 'Opens workspaces',
      'workspaceNew': 'New workspace',
      'workspaceEditTitle': 'Edit workspace',
      'workspaceEditNamed': 'Edit {name}',
      'workspaceName': 'Name',
      'workspaceNameHint': 'For example: Gold and majors',
      'workspaceInstruments': 'Instruments',
      'workspaceNameRequired': 'Enter a name.',
      'workspaceNameTooLong': 'Use {max} characters or fewer.',
      'workspaceNameTaken': 'You already have a workspace with this name.',
      'workspacePickInstrument': 'Pick at least one instrument.',
      'workspaceLimit': 'You can have up to {max} workspaces. Delete one to add another.',
      'workspaceSavedState': 'Saved',
      'workspaceSaved': 'Workspace saved',
      'workspaceUpdated': 'Changes saved',
      'workspaceDeleted': '“{name}” deleted',
      'workspaceDeletedActive': '“{name}” deleted. Showing all instruments.',
      'workspaceDelete': 'Delete workspace',
      'workspaceSwitched': 'Home shows {name}',
      'workspaceBack': 'Back to workspaces',
      'workspaceSaveError': 'Could not save. Try again.',
      'workspaceEmptyTitle': 'No instruments to show',
      'workspaceEmptyBody': 'None of this workspace’s instruments are available right now.',
      'workspaceShowAll': 'Show all instruments',
      'workspaceCount1': '1 instrument',
      'workspaceCount2': '2 instruments',
      'workspaceCountFew': '{count} instruments',
      'workspaceCountMany': '{count} instruments',
      // Experts subscriptions + chat (T2)
      'expertSubscribed': 'Subscribed',
      'expertSubscribedLabel': 'Subscribed to {name}',
      'expertSubscribeTo': 'Subscribe to {name}',
      'expertSubscribedSnack': 'Subscribed to {name}.',
      'expertOffline': 'You’re offline. Nothing changed.',
      'expertActionFailed': 'That didn’t work, so nothing changed. Try again.',
      'subscribeNote': 'This is advice from a person sharing their own opinion. It is not financial advice, and this app is not a broker.',
      'subscribeOffline': 'You’re offline. Nothing was sent. Try again when you’re connected.',
      'subscribeFailed': 'The subscription didn’t go through and nothing was charged. Try again.',
      'chatDisclaimer': 'Experts share opinions, not financial advice. Not a broker.',
      'chatEmptyTitle': 'Start the conversation',
      'chatEmptyBody': 'Ask {name} how they read a pair or manage risk.',
      'chatHint': 'Message {name}',
      'chatSend': 'Send',
      'chatSending': 'Sending',
      'chatSent': 'Sent',
      'chatNotSent': 'Not sent',
      'chatOffline': 'You’re offline. Messages can’t be sent, and your draft stays here.',
      'chatMessageMine': 'You, {time}: {body}. {status}',
      'chatMessageTheirs': '{name}, {time}: {body}',
      'chatLatest': 'Jump to latest message',
      'chatLockedTitle': 'Chat with {name} isn’t open',
      'chatLoadError': 'The conversation could not be loaded.',
      'chatOfflineBody': 'The conversation will load when you’re back online.',
      'chatNotFound': 'This expert is no longer listed',
      'chatCount': '{count} of {max} characters',
      // Expert chat, real (R6c)
      'chatRead': 'Read',
      'chatEdited': 'Edited',
      'chatDeleted': 'Message deleted',
      'chatTyping': 'typing…',
      'chatTypingLabel': '{name} is typing',
      'chatReadOnly': 'Your subscription has ended. You can read this conversation, but you can’t send messages.',
      'chatReadOnlyGeneric': 'This conversation is read-only.',
      'chatIncludedIn': 'Chat is included in {plans}.',
      'chatNotOffered': 'Chat isn’t part of {name}’s plans.',
      'chatNoAccess': 'You no longer have access to this conversation.',
      'chatOpen': 'Chat',
      'chatOpenHint': 'Opens your chat with {name}',
      'chatViewPast': 'View past chat',
      'chatOlderError': 'Older messages couldn’t be loaded.',
      'chatLoadingOlder': 'Loading older messages',
      'chatEdit': 'Edit',
      'chatDelete': 'Delete',
      'chatEditTitle': 'Edit message',
      'chatDeleteTitle': 'Delete this message?',
      'chatDeleteBody': 'It will be removed for both of you. This can’t be undone.',
      'chatEditExpired': 'This message can no longer be edited.',
      'chatActionFailed': 'That didn’t work. Try again.',
      'chatActionOffline': 'You’re offline. Try again when you’re back online.',
      'chatMessageOptions': 'Message options',
      'chatSubscriberFallback': 'Subscriber',
      // Expert signals tab (R6c)
      'expertTabProfile': 'Profile',
      'expertTabSignals': 'Signals',
      'expertSignalsTitle': 'The expert’s own signals',
      'expertSignalsSubtitle': 'Made by {name}, not by the AI model.',
      'expertSignalsLocked': 'Signals are for subscribers of {plans}.',
      'expertSignalsNoPlan': 'None of {name}’s plans include signals.',
      'expertSignalsSeePlans': 'See plans',
      'expertSignalsEmptyTitle': 'No signals yet',
      'expertSignalsEmptyBody': '{name} hasn’t shared any signals yet.',
      'expertSignalsError': 'Signals couldn’t be loaded.',
      'expertSignalsOffline': 'Signals load when you’re back online.',
      'expertSignalsMoreError': 'More signals couldn’t be loaded.',
      'signalStrength': 'Strength',
      'signalStrengthLabel': 'Strength: {level}',
      'strengthWeak': 'Weak',
      'strengthModerate': 'Moderate',
      'strengthStrong': 'Strong',
      'expertSignalPrice': 'Price {price}',
      'expertSignalEntry': 'Entry',
      'expertSignalStop': 'Stop',
      'expertSignalTarget': 'Target {n}',
      'expertSignalClose': 'close {pct}%',
      'expertSignalRisk': 'Risk',
      'expertSignalRiskPct': '{pct}% of the account',
      // Expert dashboard (R6c)
      'expertDashboard': 'Expert dashboard',
      'expertDashboardSubtitle': 'Messages, subscribers and plans',
      'expertDashboardNew1': '1 new message',
      'expertDashboardNewMany': '{count} new messages',
      'dashSubscribers': 'Subscribers',
      'dashNewMessages': 'New messages',
      'dashPlans': 'Plans',
      'dashPlansCount1': '1 plan',
      'dashPlansCountMany': '{count} plans',
      'dashMessages': 'Messages',
      'dashViewAll': 'View all',
      'dashNoMessages': 'No messages yet',
      'dashNoMessagesBody': 'When a subscriber writes to you, the conversation shows here.',
      'dashMessagesError': 'Messages couldn’t be loaded.',
      'dashUnread': '{count} unread',
      'dashYou': 'You: {text}',
      'dashYourPlans': 'Your plans',
      'dashPlanActive': 'Active',
      'dashPlanPaused': 'Paused',
      'dashPlanTrial': '{count} days free',
      'dashNoPlans': 'You have no plans yet.',
      'dashPlansError': 'Your plans couldn’t be loaded.',
      'dashEditOnWeb': 'Edit your profile and plans on the web',
      'dashEditOnWebHint': 'Opens Expert Studio in your browser app',
      'dashLinkFailed': 'The page couldn’t be opened. Try again.',
      'dashSeeAsTraders': 'See your page as traders see it',
      'dashProfileError': 'Your expert profile couldn’t be loaded.',
      'dashNoProfile': 'You don’t have an expert profile yet. Set it up on the web.',
      'dashOfflineSection': 'You’re offline. This loads when you’re back online.',
      // Model forecast on the Market chart (H1)
      'forecastToggle': 'Forecast',
      'forecastToggleLoading': 'Forecast, loading',
      'forecastLabel': 'Model forecast · {probability} · {direction}',
      'forecastLikelihoodHigh': 'high',
      'forecastLikelihoodModerate': 'moderate',
      'forecastLikelihoodLow': 'low',
      'forecastDetail': 'Expected level {price} by {time}, over the next {count} candles. The model gives a {likelihood} probability ({probability}).',
      'forecastChartLabel': 'Model forecast: {direction}, {likelihood} probability ({probability}). Expected level {price} by {time}.',
      'forecastReadout': 'Model forecast',
      'forecastExpected': 'Expected',
      'forecastRange': 'Range',
      'forecastOutdated': 'Outdated',
      'forecastOutdatedBody': 'This forecast has passed its validity, so it is no longer drawn.',
      'forecastRefresh': 'Refresh forecast',
      'forecastNone': 'No forecast right now',
      'forecastNoneBody': 'Your strategy sees no clear setup right now. That is a valid answer.',
      'forecastTimeframeBody': 'Not available for this timeframe. Forecasts cover {timeframes}.',
      'forecastListSeparator': ', ',
      'forecastFollows': 'Follows your strategy’s {basis} signal, with a lower probability on {timeframe}.',
      'forecastError': 'The forecast could not be loaded.',
      'forecastOffline': 'You’re offline, so the forecast is hidden. It comes back when you’re online.',
      // Telegram link + notification permission (H4b)
      'telegramNotConnected': 'Not linked',
      'telegramConnectFirst': 'Link Telegram first to turn this on.',
      'telegramConnected': 'Linked',
      'telegramConnectedAs': 'Linked as {handle}',
      'telegramConnect': 'Link Telegram',
      'telegramDisconnect': 'Unlink',
      'telegramDisconnectLabel': 'Unlink Telegram',
      'telegramDisconnectedSnack': 'Telegram unlinked',
      'telegramConnectedSnack': 'Telegram linked',
      'telegramOffline': 'You’re offline, so nothing was sent. Try again when you’re online.',
      'telegramStatusError': 'Couldn’t check your Telegram connection.',
      'telegramStatusLoading': 'Checking your Telegram connection',
      'telegramSheetIntro': 'Open the bot in Telegram and tap Start. This links Telegram to this account so notifications can reach you there.',
      'telegramStepBot': '1. In Telegram, open the bot',
      'telegramStepCode': '2. Tap Start, or send it this message',
      'telegramStepCheck': '3. Come back and check the connection',
      'telegramBotLabel': 'Telegram bot {name}',
      'telegramCodeLabel': 'One-time code {code}',
      'telegramValidFor': 'Valid for {time}',
      'telegramValidMinutes': 'Valid for about {minutes} min',
      'telegramValidUnderMinute': 'Valid for less than a minute',
      'telegramOneMinuteLeft': 'One minute left to use the code',
      'telegramCopy': 'Copy',
      'telegramCopied': 'Copied',
      'telegramCopyCode': 'Copy code',
      'telegramCopyBot': 'Copy bot name',
      'telegramCodeCopied': 'Code copied',
      'telegramBotCopied': 'Bot name copied',
      'telegramCheck': 'Check connection',
      'telegramCodeExpired': 'Code expired',
      'telegramCodeExpiredBody': 'This code can’t be used any more. Try again to get a new one.',
      'telegramNewCode': 'Get a new code',
      'telegramNotYet': 'Not connected yet. Send the code to the bot, then check again.',
      'telegramFailed': 'Something went wrong. Please try again.',
      'telegramGettingCode': 'Getting your code',
      'telegramSheetNote': 'You can unlink any time in Notification preferences.',
      'telegramOpen': 'Open Telegram',
      'telegramOpenFailed': 'Telegram didn’t open. Copy the link and open it on a device with Telegram, or send the message below to the bot.',
      'telegramDisconnectTitle': 'Unlink Telegram?',
      'telegramDisconnectBody': 'Notifications will stop going to Telegram. To link again, you’ll need a new code.',
      'emailNotAvailable': 'Email is not available',
      'notifPrefsLoadError': 'Your notification settings could not be loaded.',
      'notifPrefsInboxNote': 'Every notification also appears in your inbox in the app.',
      'pushNotAllowed': 'Not allowed on this phone',
      'pushSettingsHint': 'To use Push, allow notifications for this app in your phone’s Settings.',
      'pushWhyTitle': 'Why we ask',
      'pushWhyBody': 'Your phone will ask you to allow notifications. With them on, this phone can show:',
      'pushWhyAlerts': 'Your price alerts when a level is reached',
      'pushWhyOpportunities': 'New opportunities from your strategy',
      'pushWhyControl': 'You choose the kinds here and can turn Push off any time.',
      'pushWhyNote': 'Notifications can arrive late or not at all, so check the app for the latest.',
      'pushWhyContinue': 'Continue',
      'pushWhyNotNow': 'Not now',
      'pushTurnedOn': 'Push notifications on',
      'aiSetupsTitle': 'AI setups · {symbol} · {timeframe}',
      'aiGoldName': 'gold',
      'aiFollowGold': 'Notify me of new gold setups',
      'aiFollowSymbol': 'Notify me of new {symbol} setups',
      'aiFollowHint': 'Follow to get new setups when the AI finds one.',
      'aiFollowOffline': 'Following needs a connection.',
      'aiFollowFailed': 'That could not be changed. Try again.',
      'aiFollowError': 'Your follow setting could not be loaded.',
      'aiSetupsEmpty': 'The AI checks {name} every 15 minutes while the market is open. Setups are rare; you’ll be notified when one appears.',
      'aiSetupsLoadError': 'AI setups could not be loaded.',
      'aiSetupsEmptyClosed': 'The market is closed. The AI checks {name} again when it opens, {day} {time}.',
      'aiSetupsEmptyClosedUnknown': 'The market is closed. The AI checks {name} again when it opens.',
      'aiSetupsCurrentTitle': 'Current setup',
      'aiStateDeveloping': 'Developing',
      'aiStateArmed': 'Armed',
      'aiStateActive': 'Active',
      'aiStateClosed': 'Closed',
      'aiStateExpired': 'Expired',
      'aiStateInvalidated': 'Invalidated',
      'aiLate': 'Late notice: the price may have moved since.',
      'aiPastTitle': 'Past setups',
      'aiSummarySetups': '{count} setups',
      'aiSummarySetupOne': '1 setup',
      'aiSummaryTarget': '{count} hit the target',
      'aiSummaryStop': '{count} hit the stop',
      'aiSummaryExpired': '{count} expired',
      'aiPastNote': 'Past results only, not a promise of future results.',
      'aiSmallSample': 'Small sample',
      'aiPastEmpty': 'No past setups yet.',
      'aiPastError': 'Past setups could not be loaded.',
      'aiPastMore': 'Show more',
      'aiPastMoreError': 'More setups could not be loaded.',
      'aiOutcomeTarget': 'Target hit',
      'aiOutcomeStop': 'Stop hit',
      'aiOutcomeExpired': 'Expired',
      'aiOutcomeOpen': 'Open',
      'aiRPlus': 'plus {value} R',
      'aiRMinus': 'minus {value} R',
      'aiSetupBadge': 'AI setup',
      'aiSetupHomeBadge': 'AI setup · {direction}',
      'aiSetupOpenHint': 'Opens the setup details',
      'aiConfidenceTitle': 'Confidence',
      'aiConfidenceHigh': 'High probability',
      'aiConfidenceModerate': 'Moderate probability',
      'aiConfidenceLow': 'Low probability',
      'aiConfidenceNote': 'A probability, not a promise: the price can still reach the stop first.',
      'aiGrade': 'Grade {grade}',
      'aiGradeNote': 'A is the best grade.',
      'aiReasonsTitle': 'Reasons',
      'aiExplanationTitle': 'Explanation',
      'aiExplanationLoading': 'Loading the explanation…',
      'aiSizeLots': 'Lots',
      'aiSizeRisk': 'Risk at the stop',
      'aiSizeMargin': 'Margin needed',
      'aiSizeNotFeasible': 'This size is not possible with your account.',
      'aiSizeNeedsProfile': 'Set your capital in Settings to size this trade.',
      'aiSizeUnavailable': 'A size is not available for this setup.',
      'aiSizeLoading': 'Sizing for your account…',
      'aiSizeError': 'The size could not be loaded.',
      'aiSetupPublished': 'Published {time}',
      'aiSetupResolved': 'Ended {time}',
      'aiOutcomeTitle': 'Outcome',
      'aiResultR': 'Result',
      'aiSetupNotFound': 'This setup was not found.',
      'aiSetupError': 'This setup could not be loaded.',
      'aiSetupEndedNote': 'This setup has ended. Its details are kept for reference only.',
      'aiSetupMadeBy': 'Found by the platform’s AI. Analysis only: the app never places trades.',
      'aiHeaderSubtitle': 'AI setups · {timeframe}',
      'aiCurrentEmptyNotFollowing': 'No current setup. New setups reach only people who follow {name}.',
      'aiValidFor': 'Valid for {time}',
      'aiValidUnderMinute': 'Valid for less than a minute',
      'aiDurDays': '{count} d',
      'aiDurHours': '{count} h',
      'aiDurMinutes': '{count} min',
      'aiViewSetup': 'View setup',
      'aiPerformanceTitle': 'AI performance',
      'aiStatSetups': 'Setups',
      'aiStatTarget': 'Hit target',
      'aiStatStop': 'Hit stop',
      'aiStatAvgR': 'Average R',
      'aiStatAvgRSpoken': 'Average R, {value}',
      'aiPastSetupSpoken': 'Past setup',
      'aiSetupOpened': 'Opened {time}',
      'aiSetupClosed': 'Closed {time}',
      'aiUnavailableTitle': 'AI setups are not available',
      'aiUnavailableBody': 'Gold setups found by the platform’s AI appear here when the service is connected.',
      'aiInsightsTitle': 'AI insights',
      'aiInsightsOpen': 'Open AI insights',
      'aiInsightsIntro': 'What the platform’s AI engine published. Analysis only: the platform never places trades.',
      'typicalRangeTitle': 'Today’s typical range',
      'typicalRangeWindow': 'New York trading day, 02:00–16:45',
      'typicalRangeMove': 'Typical move size',
      'typicalRangeMoveHint': 'Size of the day’s range, not its direction',
      'typicalRangePct': 'Typical range % (p20–p80)',
      'typicalRangeUsd': 'Typical range USD (p20–p80)',
      'typicalRangeMedian': 'median {value}',
      'typicalRangeNote': 'The typical range is where the day’s high-to-low range fell on about 60% of past days. It is not a target and not an expected high or low. The activity label is a description only: no direction, no trade.',
      'typicalRangePending': 'Not published yet for {day}',
      'typicalRangeBeforeWindow': 'The New York trading day starts at 02:00 New York time.',
      'typicalRangeWeekend': 'No trading day today (weekend).',
      'typicalRangeNotReceived': 'The AI engine has not published today’s typical range yet.',
      'typicalRangeNoInstrument': 'This instrument is not on the server yet.',
      'ruleSetupsTitle': 'Rule-based setups',
      'ruleSetupsNote': 'Setups proposed by the AI engine’s rules. Version 1 has no trained model and its rules are not validated after costs, so no probability, score or win rate is shown.',
      'ruleSetupsEmpty': 'No setups published yet.',
      'setupBuy': 'Buy',
      'setupSell': 'Sell',
      'outcomeOpen': 'Open',
      'outcomeTp': 'Target reached',
      'outcomeSl': 'Stop reached',
      'outcomeExpired': 'Expired',
      'triadTitle': 'TRIAD signals',
      'triadOpen': 'Open now',
      'triadClosed': 'Recently closed',
      'triadEmpty': 'No TRIAD signals yet.',
      'triadSignalled': 'Signalled',
      'triadOpened': 'Trade open',
      'triadSkipped': 'Skipped',
      'triadExpired': 'Expired, no trade',
      'triadClosedState': 'Closed',
      'triadRef': 'Ref. price {price}',
      'triadEntry': 'Entry {price}',
      'triadStopDist': 'Stop distance {value}',
      'triadExit': 'Exit: {reason}',
      'triadR': '{value} R',
      'exitSl': 'stop',
      'exitTp': 'target',
      'exitTime': 'time',
      'exitManual': 'manual',
      'aiSectionError': 'Could not load this section.',
      // R2: أخطاء الـ API (api_error_text.dart)
      'apiErrOffline': 'You’re offline. Check your connection and try again.',
      'apiErrTimeout': 'That took too long. Try again.',
      'apiErrRateLimited': 'Too many requests. Wait a moment and try again.',
      'apiErrRateLimitedIn': 'Too many requests. Try again in {seconds} s.',
      'apiErrGeneric': 'Something went wrong. Try again.',
      'apiErrInvalidCode': 'That code is wrong or has expired.',
      'apiErrPhoneTaken': 'This number is already verified on another account.',
      'apiErrInvalidPhone': 'WhatsApp can’t reach this number. Check it and try again.',
      'apiErrOtpResendWait': 'Wait a moment before asking for a new code.',
      'apiErrOtpTooMany': 'Too many codes for this number. Try again later.',
      'apiErrBusy': 'The service is busy. Try again in a moment.',
      'apiErrServiceUnavailable': 'This service isn’t available right now. Try again later.',
      'apiErrImageTooLarge': 'The image is too large. The limit is 5 MB.',
      'apiErrUnsupportedImage': 'Use a PNG, JPEG or WebP image.',
      'apiErrImageTooSmall': 'The image is too small to read.',
      'apiErrInvalidImage': 'This file couldn’t be read as an image.',
      'apiErrNotAChart': 'This doesn’t look like a price chart.',
      'apiErrBlocked': 'This request can’t be answered. Try rephrasing it.',
      'apiErrCouldNotAnalyse': 'The picture couldn’t be analysed. Try another one.',
      'apiErrQuotaExceeded': 'You’ve used today’s limit. It resets tomorrow.',
      'apiErrRephrase': 'No answer this time. Try rephrasing the question.',
      // R3: auth on the real backend
      'authErrWrongCredentials': 'The email or password is incorrect.',
      'authErrEmailTaken': 'An account with this email already exists. Log in instead.',
      'authErrInactive': 'This account is disabled.',
      'authErrTooManyAttempts': 'Too many sign-in attempts. Try again in {wait}.',
      'authErrTooManyAttemptsLater': 'Too many sign-in attempts. Wait a few minutes, then try again.',
      'authWaitSeconds': '{n} s',
      'authWaitMinutes': '{n} min',
      'authErrCheckDetails': 'Please check the details and try again.',
      'authErrCurrentPassword': 'The current password is incorrect.',
      'authErrWeakPassword': 'Choose a stronger password: 8 to 128 characters with a letter and a digit.',
      'phoneLabel': 'WhatsApp number (optional)',
      'phoneHelper': 'With the country code, e.g. +963 944 123 456',
      'phoneInvalid': 'Enter the number with the country code, e.g. +963944123456.',
      'otpSkip': 'Skip for now',
      'otpSending': 'Sending the code on WhatsApp…',
      'otpNotSent': 'The code wasn’t sent.',
      'otpSkipNote': 'You can verify it later in Password & security.',
      'whatsappTitle': 'WhatsApp number',
      'whatsappIntro': 'Optional. A verified number lets the app send you codes on WhatsApp.',
      'whatsappNotAdded': 'Not added',
      'whatsappVerified': 'Verified',
      'whatsappAdd': 'Add number',
      'whatsappChange': 'Change number',
      'whatsappRemove': 'Remove number',
      'whatsappRemoveTitle': 'Remove this WhatsApp number?',
      'whatsappRemoveBody': 'You can add a number again at any time.',
      'whatsappRemoved': 'WhatsApp number removed.',
      'whatsappSendCode': 'Send code',
      'whatsappCouldNotRemove': 'The number couldn’t be removed. Try again.',
      'passwordChangedLogInAgain': 'Password updated. Log in again with your new password.',
      'emailCannotChange': 'The email can’t be changed in the app.',
      // Coach simulator
      'coachTitle': 'Trading coach',
      'coachOpen': 'Open the trading coach',
      'coachLinkHint': 'Trade real historical crises on a demo account, get a score',
      'coachIntro': 'Replay hard moments in gold, candle by candle, on a 10,000 USD demo account. You see only the past; the score judges your risk and discipline more than the profit.',
      'coachOffTitle': 'The coach isn’t available yet',
      'coachOffBody': 'It opens once the historical data is on the server.',
      'coachYourSessions': 'Your sessions',
      'coachBeginner': 'Beginner',
      'coachIntermediate': 'Intermediate',
      'coachAdvanced': 'Advanced',
      'coachStart': 'Start',
      'coachAccountLine': 'Account {balance} · leverage 1:{leverage}',
      'coachStepTitle': 'Replay step',
      'coachStepHint': 'Each “Next” reveals one candle of this size. Smaller is slower but closer to live trading.',
      'coachStatusActive': 'In progress',
      'coachStatusAbandoned': 'Abandoned',
      'coachNoScore': 'No score',
      'coachMore': 'More',
      'coachFinish': 'Finish and score',
      'coachFinishBody': 'Open positions close at the last price, then you get your score and report.',
      'coachAbandon': 'Abandon',
      'coachAbandonBody': 'The session ends without a score.',
      'coachAbandonedTitle': 'Session abandoned',
      'coachAbandonedBody': 'It ended without a score. Start the scenario again from the coach.',
      'coachNoBars': 'No candles yet',
      'coachProgress': 'Scenario progress',
      'coachNextEvent': 'Next: {title}',
      'coachForecast': 'forecast {value}',
      'coachPrevious': 'previous {value}',
      'coachJump': 'Jump',
      'coachBuy': 'Buy',
      'coachSell': 'Sell',
      'coachNext': 'Next {step}',
      'coachEquity': 'Equity',
      'coachOpenPnl': 'Open P/L',
      'coachReturn': 'Return',
      'coachFreeMargin': 'Free margin',
      'coachOpenPositions': 'Open positions',
      'coachNoPositions': 'No open positions. Waiting is a decision too.',
      'coachStopValue': 'SL {value}',
      'coachTargetValue': 'TP {value}',
      'coachRiskValue': 'risk {value}',
      'coachEditLevels': 'Edit SL/TP',
      'coachClose': 'Close',
      'coachPendingOrders': 'Pending orders',
      'coachClosedTrades': 'Closed trades ({count})',
      'coachExitStop': 'Stop loss',
      'coachExitTarget': 'Take profit',
      'coachExitStopOut': 'Stop out',
      'coachExitEnd': 'Scenario end',
      'coachExitManual': 'Closed by you',
      'coachMarket': 'Market',
      'coachLimit': 'Limit',
      'coachStopOrder': 'Stop',
      'coachLastPrice': 'Last price {price}',
      'coachLots': 'Lots',
      'coachPrice': 'Price',
      'coachStopLoss': 'Stop loss',
      'coachTakeProfit': 'Take profit',
      'coachPlannedRisk': 'Loss at the stop {amount} ({pct}% of equity)',
      'coachNoStopWarning': 'No stop loss: the risk is unlimited and the score is capped.',
      'coachWhy': 'Why this trade?',
      'coachTagTrend': 'Trend',
      'coachTagLevel': 'Level',
      'coachTagNews': 'News',
      'coachTagPattern': 'Pattern',
      'coachTagGut': 'Gut feeling',
      'coachNote': 'Note (optional)',
      'coachPlaceBuy': 'Place buy',
      'coachPlaceSell': 'Place sell',
      'coachWidenWarning': 'Moving the stop further away to avoid a loss costs discipline points.',
      'coachSave': 'Save',
      'coachErrMargin': 'Not enough free margin for this size.',
      'coachErrLots': 'Check the size (lots).',
      'coachErrPrice': 'Check the order price: a buy limit goes below the price, a buy stop above it.',
      'coachErrStop': 'The stop loss is on the wrong side of the price.',
      'coachErrTarget': 'The take profit is on the wrong side of the price.',
      'coachErrNotAvailable': 'This scenario’s data isn’t on the server yet.',
      'coachErrTooMany': 'Finish or abandon one of your open sessions first.',
      'coachErrFinished': 'This session has ended.',
      'coachScore': 'Your score',
      'coachScoreSpoken': 'Score {value} out of 100',
      'coachOutOf100': 'out of 100',
      'coachCapped': 'Capped at {cap}: a trade without a stop or risking more than 2% limits the score.',
      'coachAxes': 'Breakdown',
      'coachAxisRisk': 'Risk management',
      'coachAxisExecution': 'Execution',
      'coachAxisDiscipline': 'Discipline',
      'coachAxisOutcome': 'Outcome',
      'coachReport': 'Coach’s report',
      'coachReportByModel': 'Written by the AI model from your score.',
      'coachReportByTemplate': 'Written from your score (template).',
      'coachStrengths': 'What went well',
      'coachMistakes': 'What to fix',
      'coachDrills': 'Practice next',
      'coachRules': 'Every rule',
      'coachHindsight': 'A training replay of the past, not advice: nobody knew then what came next.',
      'coachTryAgain': 'Try this scenario again',
      'coachEmptyTitle': 'No scenarios right now',
      'coachEmptyBody': 'New scenarios appear here when they’re ready.',
      'coachPracticeLabel': 'Virtual account · Practice',
      'coachProfitSpoken': 'profit {value}',
      'coachLossSpoken': 'loss {value}',
      'coachFlatSpoken': 'no profit or loss',
      'coachNext10Spoken': 'Next 10 candles',
      'coachPositionSpoken': 'Position {id}, {side}, {lots} lots at {price}, {pnl}',
      'coachOrderSpoken': 'Pending order {id}, {side}, {type}, {lots} lots at {price}',
      'coachTradeSpoken': 'Trade {id}, {side}, {lots} lots, {entry} to {exit}, {reason}, {pnl}',
      'coachFinishedAt': 'Finished {time}',
      'coachSkillPositionSizeNews': 'Position size before news',
      'coachSkillStopLoss': 'Stop loss',
      'coachSkillPatience': 'Patience',
      'coachSkillVolSizing': 'Sizing by volatility',
      'coachSkillMargin': 'Margin',
      'coachSkillDrawdown': 'Handling drawdown',
      'coachSkillChaseTrend': 'Chasing the trend',
      'coachSkillTrailStop': 'Moving the stop',
      'coachSkillTakeProfit': 'Taking profit',
      'coachSkillGaps': 'Price gaps',
      'coachSkillNewsStops': 'Stops around news',
      'coachSkillNoRevenge': 'No revenge trading',
      'coachSkillTradeNews': 'Trading around news',
      'coachSkillRewardRisk': 'Reward-to-risk ratio',
      'coachSkillDiscipline': 'Discipline',
      'coachSkillReversal': 'Trend change',
      'coachSkillCutLosers': 'Cutting losers',
      'coachSkillLetWinners': 'Letting winners run',
      'coachRuleStopCoverage': 'Stop on every trade',
      'coachRuleRiskPerTrade': 'Risk per trade',
      'coachRuleDrawdown': 'Max drawdown',
      'coachRulePlannedRr': 'Planned reward-to-risk',
      'coachRuleExitEfficiency': 'Exit efficiency',
      'coachRulePayoff': 'Win size vs loss size',
      'coachRuleEntryTiming': 'Entry timing',
      'coachRuleStopWidened': 'No widened stops',
      'coachRuleRevenge': 'Revenge trading',
      'coachRuleOvertrading': 'Overtrading',
      'coachRuleNews': 'Risk before news',
      'coachRuleReturn': 'Outcome',
      'subsWontRenew': 'Won’t renew',
      // R6e
      'postVisibilityRejected': '“Subscribers only” is for expert accounts. Turn it off to post for everyone. Your text is kept.',
      'subsRenews': 'Renews {date}',
      'subsEnds': 'Ends {date}',
      'subsTrialEnds': 'Trial ends {date}',
      'subsOverdueSince': 'Payment overdue since {date}',
      'subsEnded': 'Ended {date}',
      'subsSince': 'Subscribed since {date}',
      'subsStatusActive': 'Active',
      'subsStatusTrialing': 'Trialing',
      'subsStatusPastDue': 'Past due',
      'subsStatusCanceled': 'Canceled',
      'subsStatusExpired': 'Expired',
      'subsFilterAll': 'All',
      'subsEmptyActive': 'No active subscribers',
      'subsEmptyTrialing': 'No one is on a free trial',
      'subsEmptyPastDue': 'No overdue payments',
      'subsEmptyCanceled': 'No canceled subscriptions',
      'subsEmptyExpired': 'No expired subscriptions',
      'subsEmptyAll': 'No subscribers yet',
      'subsEmptyAllBody': 'When traders subscribe to your plans, they appear here.',
      'subsEmptyFilterBody': 'Try another filter.',
      'subsOfflineTitle': 'You’re offline',
      'subsLoadError': 'Couldn’t load your subscribers.',
      'subsLoading': 'Loading subscribers',
      'subsForbiddenTitle': 'Subscribers are for expert accounts',
      'subsForbiddenBody': 'This account isn’t set up as an expert now, so there’s no list to show.',
      'subsMoreFailed': 'Couldn’t load more subscribers.',
      'subsPlanSpoken': 'Plan {plan}',
      'subsOpenHint': 'Opens the list',
      'telegramWaiting': 'Waiting for Telegram… code valid for {time}',
      'telegramWaitingSpoken': 'Waiting for Telegram',
      'telegramLinkLabel': 'Link to the bot',
      'telegramCopyLink': 'Copy link',
      'telegramLinkCopied': 'Link copied',
      'notifSendTest': 'Send test',
      'notifSendTestTelegram': 'Send a test message to Telegram',
      'notifSendTestEmail': 'Send a test email',
      'notifTestSentTelegram': 'Test sent. Check Telegram.',
      'notifTestSentEmail': 'Test sent. Check your email.',
      'notifTestLinkFirst': 'Link Telegram first.',
      'notifTestUnavailable': 'This channel can’t send right now. Try again later.',
      'notifTestFailed': 'Couldn’t send the test. Try again in a moment.',
      'notifTestWait': 'Available again in 30 seconds',
    },
    'ar': {
      // Common
      'cancel': 'إلغاء',
      'trader': 'متداول',

      // Login
      'email': 'البريد الإلكتروني',
      'password': 'كلمة المرور',

      // Registration
      'confirmPassword': 'تأكيد كلمة المرور',

      // OTP
      'verify': 'تحقق',

      // Validators
      'emailRequired': 'البريد الإلكتروني مطلوب',
      'enterValidEmail': 'أدخل بريدًا إلكترونيًا صحيحًا',
      'passwordRequired': 'كلمة المرور مطلوبة',
      'passwordMinChars': '8 أحرف على الأقل',
      'passwordNeedsNumber': 'أضف رقمًا واحدًا على الأقل',
      'passwordRequirementsHint':
          'من 8 إلى 128 حرفًا، مع حرف واحد ورقم واحد على الأقل',
      'pleaseConfirmPassword': 'الرجاء تأكيد كلمة المرور',
      'passwordsDoNotMatch': 'كلمتا المرور غير متطابقتين',
      'thisFieldRequired': 'هذا الحقل مطلوب',
      'fieldRequired': '{field} مطلوب',

      // Market widgets
      'mediumImpact': 'تأثير متوسط',

      // Profile
      'notificationPreferences': 'تفضيلات الإشعارات',
      'chooseAlerts': 'اختر التنبيهات التي تريد استلامها',
      'logOut': 'تسجيل الخروج',
      'confirmLogOut': 'هل أنت متأكد أنك تريد تسجيل الخروج؟',
      'guestEmail': 'guest@example.com',
      'language': 'اللغة',
      'chooseAppLanguage': 'اختر لغة التطبيق',
      'english': 'English',
      'arabic': 'العربية',

      // Security screen
      'passwordUpdatedSuccessfully': 'تم تحديث كلمة المرور بنجاح',
      'couldNotUpdatePassword': 'تعذّر تحديث كلمة المرور',
      'changePassword': 'تغيير كلمة المرور',
      'currentPassword': 'كلمة المرور الحالية',
      'newPassword': 'كلمة المرور الجديدة',
      'confirmNewPassword': 'تأكيد كلمة المرور الجديدة',
      'updatePassword': 'تحديث كلمة المرور',

      // Edit profile screen
      'profileUpdatedSuccessfully': 'تم تحديث الملف الشخصي بنجاح',
      'couldNotSaveChanges': 'تعذّر حفظ التغييرات',
      'takeAPhoto': 'التقاط صورة',
      'chooseFromGallery': 'اختيار من المعرض',
      'removeCurrentPhoto': 'إزالة الصورة الحالية',
      'displayName': 'الاسم المعروض',
      'enterYourName': 'أدخل اسمك',
      'enterYourEmail': 'أدخل بريدك الإلكتروني',
      'saveChanges': 'حفظ التغييرات',
      'name': 'الاسم',

      // About screen
      'version': 'الإصدار',
      'legal': 'قانوني',
      'riskDisclosure': 'الإفصاح عن المخاطر',

      // Help & support screen
      'frequentlyAskedQuestions': 'الأسئلة الشائعة',

      // AI Chart Analyzer screen

      // AI Chat screen


      // AI Assistant screen


      'price': 'السعر',
      'confirm': 'تأكيد',

      'justNow': 'الآن',

      'commentAuthorYou': 'أنت',
      'minutesAgo': 'قبل {minutes} د',
      'hoursAgo': 'قبل {hours} س',
      'daysAgo': 'قبل {days} ي',

      // AI News Analyzer screen
      'sentimentNeutral': 'محايد',

      // Discussion screen

      // News detail screen
      'commentsCount': 'التعليقات ({count})',

      // Help & support screen (contact tiles)

      // Notifications
      'notifications': 'الإشعارات',

      // Notification content (mock)

      // Notification preferences
      'pushNotifications': 'الإشعارات الفورية',
      'other': 'أخرى',

      // Membership (redesign 2026-10)
      'memPricingTba': 'سيُعلَن عن الأسعار لاحقًا',
      'memNoPayment': 'لم تُحدَّد أي شروط تجارية. لا يُؤخذ أي مبلغ.',
      'memCtaHint': 'غير متاح بعد',
      'memEssentialName': 'Essential',
      'memEssentialTagline': 'أبحاث الذهب، كما يجب.',
      'memEssentialAudience': 'للمتداولين المركّزين على الذهب الذين يريدون تحليلًا منظمًا وتحديدًا منضبطًا لحجم الصفقة.',
      'memEssentialH1': 'مساحة عمل للذهب مع مستويات النموذج',
      'memEssentialH2': 'الأدلة وشروط الإبطال والبيانات الناقصة',
      'memEssentialH3': 'أدوات رأس المال والمخاطر',
      'memEssentialH4': 'تحليلات النموذج لشفافية كاملة',
      'memEssentialCta': 'اختر Essential',
      'memProfessionalName': 'Professional',
      'memProfessionalTagline': 'أبحاث مخصّصة للذهب والعملات.',
      'memProfessionalAudience': 'للمتداولين النشطين الذين يتابعون عدة أدوات ويريدون فرصًا مفلترة حسب قواعدهم.',
      'memProfessionalH1': 'الذهب وأزواج العملات الرئيسية السبعة',
      'memProfessionalH2': 'إشارات مخصّصة مع عرض كل فحص',
      'memProfessionalH3': 'توافق الأطر الزمنية',
      'memProfessionalH4': 'إرسال التنبيهات عبر البريد وتلغرام',
      'memProfessionalCta': 'اختر Professional',
      'memEliteName': 'Elite',
      'memEliteTagline': 'مكتب الأبحاث الكامل.',
      'memEliteAudience': 'للمتداولين الذين يريدون كل الوحدات، بما فيها المساعد لمناقشة الأدلة.',
      'memEliteH1': 'كل ما في Professional',
      'memEliteH2': 'مساعد الذكاء الاصطناعي في كل وحدة',
      'memEliteH3': 'سجل الأبحاث (مخطط له)',
      'memEliteH4': 'كل واجهات البحث المستقبلية',
      'memEliteCta': 'اختر Elite',
      'memFWorkspace': 'مساحة عمل السوق',
      'memFInstruments': 'الأدوات',
      'memFTimeframes': 'الأطر الزمنية للرسم',
      'memFAiAnalysis': 'تحليل الذكاء الاصطناعي',
      'memFExplanations': 'شروحات البحث',
      'memFTfAlignment': 'توافق الأطر الزمنية',
      'memFSignalFilters': 'فلاتر إشارات مخصّصة',
      'memFWatchlist': 'قائمة المتابعة',
      'memFRiskTools': 'أدوات رأس المال والمخاطر',
      'memFAnalytics': 'تحليلات النموذج',
      'memFAlerts': 'تنبيهات السعر',
      'memFAlertDelivery': 'الإرسال عبر البريد وتلغرام',
      'memFAssistant': 'مساعد الذكاء الاصطناعي',
      'memFResearchHistory': 'سجل الأبحاث',
      'memFSavedWorkspaces': 'مساحات العمل المحفوظة',
      'memScopeGold': 'الذهب (XAU/USD)',
      'memScopeAllInstruments': 'الذهب + 7 أزواج رئيسية',
      'memScopeTimeframes': '15m · 1h · 4h',
      'memScopeOneWorkspace': 'مساحة عمل واحدة',
      'memScopeMultipleWorkspaces': 'مساحات عمل متعددة',
      'memIncluded': 'مشمولة',
      'memNotIncluded': 'غير مشمولة',
      'memGroupResearch': 'البحث',
      'memGroupPersonalisation': 'التخصيص',
      'memGroupRiskReview': 'المخاطر والمراجعة',
      'memGroupAssistantWorkflow': 'المساعد وسير العمل',
      'memStatusLegend': 'معنى كل حالة',
      'memStatusAvailable': 'يعمل الآن',
      'memStatusAvailableDesc': 'يعمل بالكامل في التطبيق بمدخلاتك.',
      'memStatusDemo': 'بيانات تجريبية',
      'memStatusDemoDesc': 'الواجهة تعمل؛ وتعتمد على بيانات سوق ومخرجات نموذج محاكاة.',
      'memStatusBackend': 'يحتاج الخادم',
      'memStatusBackendDesc': 'الواجهة موجودة؛ الإرسال أو التخزين يحتاج خدمة خادم غير متصلة.',
      'memStatusPlanned': 'مخطط له',
      'memStatusPlannedDesc': 'لم تُبنَ بعد. تظهر لتكتمل الخطة.',
      'memCompareEyebrow': 'قارن الخطط',
      'memComparePlan': 'الخطة للمقارنة',
      'memFaqEyebrow': 'أسئلة العضوية',
      'memFaqCostQ': 'كم تكلّف كل خطة؟',
      'memFaqCostA': 'لم يحدد مالك المشروع الأسعار بعد، لذلك تظهر كل خطة بعبارة «سيُعلَن عن الأسعار لاحقًا». لا يُعد أي سعر في هذا التطبيق عرضًا.',
      'memFaqSubscribeQ': 'هل يمكنني الاشتراك اليوم؟',
      'memFaqSubscribeA': 'ليس بعد: لا توجد خدمة دفع متصلة. يمكنك مقارنة الخطط ومعرفة ما تتضمنه كل منها. لا يُحتسب أي مبلغ.',
      'memFaqDemoQ': 'ماذا تعني «بيانات تجريبية» في المقارنة؟',
      'memFaqDemoA': 'الميزة تعمل في الواجهة لكنها تعتمد على بيانات سوق ومخرجات نموذج محاكاة حتى يُربط الخادم.',
      'memFaqLimitQ': 'هل ستحدّ خطتي مما أراه؟',
      'memFaqLimitA': 'ليس اليوم. التحكم الفعلي بالوصول سيتم على الخادم عند ربط العضوية؛ وحتى ذلك الحين لا توجد أي وحدة مقيّدة.',
      'memFaqRiskQ': 'لماذا أدوات المخاطر والتحليلات في كل خطة؟',
      'memFaqRiskA': 'لأن تقدير المخاطر بشكل صحيح ومعرفة أداء النموذج يجب ألا تكون ميزة مدفوعة أبدًا.',
      'memSheetTitle': 'اختيارك',
      'memSheetSelectedPlan': 'الخطة المختارة',
      'memActivationTitle': 'التفعيل المدفوع غير متاح بعد.',
      'memActivationBody': 'لا توجد خدمة دفع متصلة، لذلك لا يُحتسب أي مبلغ ولا يُنشأ أي اشتراك.',
      'memClose': 'إغلاق',
      'memCurrentPlan': 'الخطة الحالية',

      // Markets (redesign 2026-10)
      'selected': 'محدد',
      'instrumentEURUSD': 'اليورو / الدولار الأمريكي',
      'instrumentGBPUSD': 'الجنيه الإسترليني / الدولار الأمريكي',
      'instrumentUSDJPY': 'الدولار الأمريكي / الين الياباني',
      'instrumentUSDCHF': 'الدولار الأمريكي / الفرنك السويسري',
      'instrumentAUDUSD': 'الدولار الأسترالي / الدولار الأمريكي',
      'instrumentUSDCAD': 'الدولار الأمريكي / الدولار الكندي',
      'instrumentNZDUSD': 'الدولار النيوزيلندي / الدولار الأمريكي',
      'instrumentXAUUSD': 'الذهب / الدولار الأمريكي',

      // Shell + Profile (redesign 2026-10)
      'backToHome': 'رجوع إلى الرئيسية',
      'navHome': 'الرئيسية',
      'navSignals': 'الإشارات',
      'navAssistant': 'المساعد',
      'navCommunity': 'المجتمع',
      'navProfile': 'حسابي',
      'preferences': 'التفضيلات',
      'roleTrader': 'متداول',
      'roleAnalyst': 'محلل',
      'roleExpert': 'خبير',
      'roleAdmin': 'مسؤول',
      'toolExperts': 'الخبراء',
      'toolPlans': 'الخطط',
      'toolPlansSubtitle': 'قارن خطط الاشتراك',
      'appearanceSubtitle': 'فاتح أو داكن أو حسب جهازك',
      'editProfileHint': 'تعديل الملف الشخصي',
      'loggingOut': 'جارٍ تسجيل الخروج…',
      'offlineBannerTitle': 'أنت غير متصل',
      'offlineBannerBody': 'نعرض آخر بيانات وصلت.',
      'signalsEmptyTitle': 'لا توجد إشارات تطابق استراتيجيتك',
      'signalsEmptyBody': 'جرّب احتمالًا أدنى، أو أضف أدوات وأطرًا زمنية من الاستراتيجية.',
      'developer': 'المطوّر',
      'simulateOffline': 'محاكاة عدم الاتصال',
      'simulateOfflineSubtitle': 'في نسخ التطوير فقط',

      // FX sessions (redesign 2026-10)
      'sessionSydney': 'سيدني',
      'sessionTokyo': 'طوكيو',
      'sessionLondon': 'لندن',
      'sessionNewYork': 'نيويورك',
      'sessionSummaryClosed': 'السوق مغلق (عطلة نهاية الأسبوع)',
      'sessionSummaryBetween': 'بين الجلسات',
      'sessionSummaryOne': 'جلسة {name}',
      'sessionSummaryOverlap': 'تداخل {names}',
      'directionLong': 'صعود',
      'directionShort': 'هبوط',
      'directionNeutral': 'محايد',
      // Home + Market (redesign 2026-10, stage A)
      'ohlcOpen': 'افتتاح',
      'ohlcHigh': 'أعلى',
      'ohlcLow': 'أدنى',
      'ohlcClose': 'إغلاق',
      'watchlist': 'قائمة المتابعة',
      'noSetup': 'لا توجد فرصة',
      'modelReadLabel': 'قراءة النموذج: {direction}، {probability}، {timeframe}',
      'noSetupLabel': 'قراءة النموذج: لا توجد فرصة الآن',
      'watchlistEmpty': 'لا توجد أدوات بعد',
      'watchlistEmptyBody': 'اسحب للأسفل للتحديث.',
      'watchlistError': 'تعذّر تحميل الأسعار.',
      'openChartHint': 'يفتح الرسم البياني',
      'notificationsUnread': 'الإشعارات، {count} غير مقروءة',
      'feedConnecting': 'جارٍ الاتصال',
      'feedReconnecting': 'جارٍ إعادة الاتصال',
      'feedLive': 'مباشر',
      'feedDelayed': 'متأخر',
      'feedStale': 'قديم',
      'feedMarketClosed': 'السوق مغلق',
      'feedOffline': 'غير متصل',
      'feedError': 'خطأ في التدفق',
      // R7a3: حالة السوق لأداة حقيقية
      'marketOpensAt': 'يفتح {day} {time}',
      'marketOpensSpoken': 'يفتح {day} {time}',
      'weekday1': 'الاثنين',
      'weekday2': 'الثلاثاء',
      'weekday3': 'الأربعاء',
      'weekday4': 'الخميس',
      'weekday5': 'الجمعة',
      'weekday6': 'السبت',
      'weekday7': 'الأحد',
      // H5a: offline cache
      'lastUpdated': 'آخر تحديث {time}',
      'oldData': 'بيانات قديمة',
      'marketOfflineNoCache': 'لم تُحفظ الأسعار على هذا الهاتف بعد. ستظهر تلقائيًا عندما تعود متصلًا.',
      'chartOfflineNoCache': 'لم يُحفظ هذا الرسم للاستخدام دون اتصال بعد. سيظهر تلقائيًا عندما تعود متصلًا.',
      'marketRefreshOffline': 'أنت غير متصل، لذا لا يمكن تحديث الأسعار. ستتحدّث تلقائيًا عندما تعود متصلًا.',
      'clearMarketCache': 'مسح بيانات السوق المحفوظة',
      'clearMarketCacheSubtitle': 'الأسعار والرسوم والإشارات والأخبار والإشعارات المحفوظة للاستخدام دون اتصال',
      'marketCacheCleared': 'مُسحت بيانات السوق المحفوظة.',
      'marketCacheClearFailed': 'تعذّر مسح بيانات السوق المحفوظة. حاول مجددًا.',
      // H5b
      'newsOfflineNoCache': 'لم تُحفظ الأخبار على هذا الهاتف بعد. ستظهر تلقائيًا عندما تعود متصلًا.',
      'newsRefreshOffline': 'أنت غير متصل، لذا لا يمكن تحديث الأخبار. ستتحدّث تلقائيًا عندما تعود متصلًا.',
      'notificationsOfflineNoCache': 'لم تُحفظ الإشعارات على هذا الهاتف بعد. ستظهر تلقائيًا عندما تعود متصلًا.',
      'notificationsRefreshOffline': 'أنت غير متصل، لذا لا يمكن تحديث الإشعارات. ستتحدّث تلقائيًا عندما تعود متصلًا.',
      'signalsRefreshOffline': 'أنت غير متصل، لذا لا يمكن تحديث الإشارات. ستتحدّث تلقائيًا عندما تعود متصلًا.',
      'commentsOffline': 'التعليقات تحتاج إلى اتصال. ستظهر تلقائيًا عندما تعود متصلًا.',
      'commentsOfflineAction': 'أنت غير متصل، لذا لم يُرسل تعليقك. ما زال هنا: أرسله عندما تعود متصلًا.',
      'alertsOfflineAction': 'أنت غير متصل. التنبيهات محفوظة على الخادم، لذا يحتاج هذا إلى اتصال. لم يتغيّر شيء.',
      'lowDataMode': 'وضع البيانات المنخفضة',
      'lowDataModeSubtitle': 'يستهلك بيانات أقل: تتحدّث الأسعار كل 5 ثوانٍ، وتحمّل الرسوم شموعًا أقل بلا حركة، وتُحمَّل الصور بحجم أصغر، ولا تتحدّث التبويبات التي لا تعرضها تلقائيًا.',
      'lowDataPillLabel': 'وضع البيانات المنخفضة مفعّل. تتحدّث الأسعار كل 5 ثوانٍ وتعرض الرسوم شموعًا أقل.',
      'lowDataSuggestTitle': 'استهلاك بيانات أقل؟',
      'lowDataSuggestMobile': 'أنت على بيانات الجوال. وضع البيانات المنخفضة يحدّث الأسعار بوتيرة أقل ويحمّل رسومًا وصورًا أصغر.',
      'lowDataSuggestSlow': 'يبدو اتصالك بطيئًا. وضع البيانات المنخفضة يحدّث الأسعار بوتيرة أقل ويحمّل رسومًا وصورًا أصغر.',
      'lowDataTurnOn': 'تفعيل',
      'lowDataNotNow': 'ليس الآن',
      'lowDataTurnedOn': 'وضع البيانات المنخفضة مفعّل. يمكنك إيقافه من الإعدادات.',
      'feedStatusLabel': 'تدفق الأسعار: {status}',
      'feedSourceReal': 'المصدر: بيانات سوق مباشرة',
      'change24h': '24 س',
      'chartCandles': 'شموع',
      'chartLine': 'خط',
      'chartArea': 'مساحة',
      'chartType': 'نوع الرسم',
      'timeframe': 'الإطار الزمني',
      'indicators': 'المؤشرات',
      'indicatorsCount': 'المؤشرات، {count} مفعّلة',
      'indSma': 'SMA 20',
      'indSmaHint': 'المتوسط المتحرك البسيط',
      'indEma': 'EMA 50',
      'indEmaHint': 'المتوسط المتحرك الأسي',
      'indBollinger': 'بولينجر (20، 2)',
      'indBollingerHint': 'نطاقات التذبذب حول السعر',
      'indRsi': 'RSI 14',
      'indRsiHint': 'الزخم، في لوحة أسفل الرسم',
      'indMacd': 'MACD (12، 26، 9)',
      'indMacdHint': 'زخم الاتجاه، في لوحة أسفل الرسم',
      'indicatorsNote': 'تُحسب من الأسعار المعروضة على الرسم.',
      'done': 'تم',
      'chartEmpty': 'لا يوجد سجل أسعار لهذا الإطار الزمني بعد.',
      'chartError': 'تعذّر تحميل الرسم البياني.',
      'chartLabel': 'رسم {symbol} على {timeframe}. آخر سعر {price}، {change} خلال الشموع الظاهرة. الأعلى {high}، الأدنى {low}.',
      'zoneEntry': 'الدخول',
      'zoneTarget': 'الهدف',
      'zoneStop': 'الوقف',
      'modelRead': 'قراءة النموذج',
      'probabilityCaption': 'فرصة بلوغ الهدف قبل الوقف',
      'riskRewardLabel': 'العائد : المخاطرة',
      'timeframesAgree': '{count} من {total} أطر زمنية متفقة',
      'validUntil': 'صالحة حتى {time}',
      'noSetupTitle': 'لا توجد فرصة الآن',
      'noSetupBody': 'لا يرى النموذج فرصة واضحة على 15m أو 1h أو 4h، وهذه إجابة صحيحة.',
      'signalDisclaimer': 'احتمال وليس وعدًا. منطقة الدخول قد لا تُنفَّذ، والوقف لا يحدّ الخسارة بالضرورة.',
      'showReadOnChart': 'اعرض قراءة {timeframe} على الرسم',
      'readNoSetup': '{timeframe}: لا توجد فرصة',
      'setAlert': 'ضبط تنبيه',
      'priceAlert': 'تنبيه سعر',
      'alertTargetLabel': 'السعر المستهدف',
      'alertNow': 'الآن {price}',
      'alertRisesTo': 'نبّهني عندما يرتفع إلى {price}',
      'alertFallsTo': 'نبّهني عندما ينخفض إلى {price}',
      'alertNote': 'ملاحظة (اختيارية)',
      'alertCreate': 'إنشاء التنبيه',
      'alertCreated': 'تم ضبط التنبيه: {symbol} عند {price}',
      'alertDelivery': 'يصلك كإشعار.',
      'alertErrorEmpty': 'أدخل سعرًا',
      'alertErrorInvalid': 'أدخل رقمًا صحيحًا',
      'alertErrorPositive': 'يجب أن يكون السعر أكبر من صفر',
      'alertErrorCurrent': 'هذا هو السعر الحالي',
      'alertCreateFailed': 'تعذّر حفظ التنبيه. حاول مجددًا.',
      'yourAlerts': 'تنبيهاتك',
      'alertActive': 'نشط',
      'alertPaused': 'متوقف',
      'alertTriggered': 'تم التنبيه',
      'alertPause': 'إيقاف مؤقت',
      'alertResume': 'استئناف',
      'alertDelete': 'حذف',
      'alertDeleted': 'تم حذف التنبيه',
      'alertActionFailed': 'لم تنجح العملية. حاول مجددًا.',
      'undo': 'تراجع',
      'alertRowRises': 'يرتفع إلى {price}',
      'alertRowFalls': 'ينخفض إلى {price}',
      'alertRowMoves': 'يتحرك ±{pct}%',
      'alertRowMovesWithin': 'يتحرك ±{pct}% خلال {minutes} دقيقة',
      'alertLimitReached': 'وصلت إلى الحد الأقصى للتنبيهات النشطة. أوقف تنبيهًا أو احذفه ثم حاول مجددًا.',
      'alertRejected': 'لم يقبل الخادم هذا التنبيه. تحقّق من المستوى ومدة الصلاحية ثم حاول مجددًا.',
      'alertGone': 'لم يعد هذا التنبيه موجودًا. اسحب لتحديث القائمة.',
      'alertRowLabel': '{rule}، {state}. اسحب للحذف.',
      // H4a: alert states + workspace undo/redo
      'alertExpired': 'منتهي',
      'alertTriggeredAt': 'تم التنبيه عند {price}',
      'alertUntil': 'حتى {time}',
      'alertWaitsForCross': 'ينتظر عبورًا جديدًا',
      'alertSetAgain': 'اضبطه مجددًا',
      'alertsActiveHeading': 'التنبيهات النشطة',
      'alertsHistoryHeading': 'سجل التنبيهات',
      'alertsNoActive': 'لا توجد تنبيهات نشطة.',
      'alertExpiryLabel': 'ينتهي بعد',
      'alertExpiryNone': 'بلا انتهاء',
      'alertExpiryDay': 'يوم واحد',
      'alertExpiryWeek': 'أسبوع واحد',
      'alertExpiryMonth': 'شهر واحد',
      'alertExpiryHint': 'التنبيه المنتهي يتوقف ولا يُطلق أبدًا.',
      'alertsOffline': 'أنت غير متصل. تُفحص التنبيهات من جديد عندما تتحدّث الأسعار.',
      'workspaceUndo': 'تراجع',
      'workspaceRedo': 'إعادة',
      'workspaceUndoLabel': 'تراجع عن آخر تغيير في مساحات العمل',
      'workspaceRedoLabel': 'أعد آخر تغيير في مساحات العمل',
      'workspaceUndone': 'تم التراجع عن التغيير',
      'workspaceRedone': 'تمت إعادة التغيير',
      // Design system (redesign 2026-10)
      'appName': 'AI Trading Assistance',
      'appTagline': 'أبحاث الذهب والعملات',
      'appearance': 'المظهر',
      'themeLight': 'فاتح',
      'themeDark': 'داكن',
      'themeSystem': 'حسب النظام',
      'sourceLive': 'مباشر',
      'sourceHistorical': 'تاريخي',
      'sourceModel': 'مخرجات النموذج',
      'sourceUser': 'إدخالك',
      'sourceDemo': 'محاكاة',
      'sourceUnavailable': 'غير متصل',
      'directionUp': 'صعود',
      'directionDown': 'هبوط',
      'directionFlat': 'دون تغيير',
      'tryAgain': 'حاول مجددًا',
      'somethingWentWrong': 'حدث خطأ ما',
      'loading': 'جارٍ التحميل',
      'showPassword': 'إظهار كلمة المرور',
      'hidePassword': 'إخفاء كلمة المرور',
      // Profile + Settings (redesign 2026-10, stage B)
      'profilePlan': 'الخطة',
      'passwordAndSecurity': 'كلمة المرور والأمان',
      'passwordAndSecuritySubtitle': 'غيّر كلمة المرور',
      'settings': 'الإعدادات',
      'settingsSubtitle': 'المظهر، اللغة، الإشعارات، حدود المخاطرة',
      'helpAndAbout': 'المساعدة وحول التطبيق',
      'helpAndAboutSubtitle': 'أسئلة، معلومات قانونية، نسخة التطبيق',
      'save': 'حفظ',
      'changePhoto': 'تغيير الصورة',
      'discardChangesTitle': 'تجاهل التغييرات؟',
      'discardChangesBody': 'ستضيع التعديلات التي أجريتها على ملفك.',
      'discard': 'تجاهل',
      'keepEditing': 'متابعة التعديل',
      'changePasswordIntro': 'أدخل كلمة المرور الحالية، ثم اختر كلمة جديدة.',
      'riskGroup': 'رأس المال والمخاطرة',
      'riskLimits': 'رأس المال وحدود المخاطرة',
      'riskLimitsIntro': 'تُدخل هذه القيم بنفسك. تُستخدم لحساب حجم الصفقة ومطابقة الإشارات مع حدودك. التطبيق لا يرى حسابك لدى الوسيط.',
      'riskLimitsSummary': '{capital} · {perTrade} للصفقة · {daily} يوميًا',
      'riskLimitsSummaryNoCapital': 'رأس المال غير محدد · {perTrade} للصفقة · {daily} يوميًا',
      'riskCapitalLabel': 'رأس مال الحساب',
      'riskCapitalHelper': 'يمكنك تركه فارغًا، وسيطلبه حساب حجم الصفقة عند الحاجة.',
      'riskPerTradeLabel': 'أقصى مخاطرة للصفقة الواحدة',
      'riskDailyLabel': 'حد الخسارة اليومي',
      'riskErrCapital': 'أدخل مبلغًا أكبر من صفر',
      'riskErrRange': 'أدخل قيمة من {min} إلى {max}',
      'riskErrDailyBelow': 'يجب ألا يقل الحد اليومي عن مخاطرة الصفقة الواحدة',
      'riskLimitsSaved': 'تم حفظ حدود المخاطرة',
      'notifChannels': 'القنوات',
      'channelPush': 'إشعارات الهاتف',
      'channelPushHint': 'على هذا الهاتف',
      'channelEmail': 'البريد الإلكتروني',
      'channelEmailHint': 'إلى بريد حسابك',
      'channelTelegram': 'تيليغرام',
      'kindPriceAlert': 'تنبيهات الأسعار',
      'kindOpportunity': 'الفرص',
      'kindSystem': 'النظام',
      'aboutShort': 'مساعد بحثي للذهب والعملات: الرسوم البيانية واحتمالات النموذج وحدود مخاطرتك في مكان واحد.',
      'neverTradesTitle': 'لا ينفّذ أي صفقة.',
      'neverTradesBody': 'لا يتصل بأي وسيط، ولا يفتح أمرًا أو يعدّله أو يغلقه أبدًا. القرار دائمًا لك.',
      'faqModelReadQ': 'ما هي قراءة النموذج؟',
      'faqModelReadA': 'تقدير النموذج، لأداة وإطار زمني محددين، لاحتمال بلوغ الهدف قبل الوقف. إنه احتمال وليس وعدًا، وقد يكون خاطئًا.',
      'faqSimulatedQ': 'لماذا تظهر بعض البيانات بعبارة «محاكاة»؟',
      'faqSimulatedA': 'إلى أن يُربط التطبيق بالخدمة الحية، تُولَّد الأسعار ومخرجات النموذج على هاتفك. هي توضّح طريقة عمل التطبيق، لا ما يحدث في السوق.',
      'faqAccuracyQ': 'ما مدى دقة النموذج؟',
      'faqAccuracyA': 'يعرض تبويب الإشارات نسبة الإشارات السابقة التي بلغت الهدف قبل الوقف، وعدد الإشارات التي بُنيت عليها النسبة. الدقة السابقة ليست وعدًا بنتائج مستقبلية.',
      'faqStrategyQ': 'ماذا تغيّر «الاستراتيجية»؟',
      'faqStrategyA': 'ما تراه من إشارات. طريقة التحليل تحدّد كيف تُكتشف الإشارات، والأدوات والأطر الزمنية والاتجاهات والحدود الدنيا التي تختارها تصفّي القائمة.',
      'thirdPartyNotices': 'تراخيص الطرف الثالث',
      'thirdPartyNoticesSubtitle': 'تراخيص المصادر المفتوحة، ومنها الخطوط',
      'versionLine': 'الإصدار {version} ({build})',
      'legalDataTitle': 'البيانات على هذا الهاتف',
      'legalUpdated': 'آخر تحديث: 25 تشرين الأول 2026',
      'legalRiskIntro': 'يُرجى قراءة هذا قبل استخدام أي تحليل في التطبيق. يوضّح ما يفعله التطبيق وما لا يفعله، وحدود كل ما يعرضه.',
      'legalRisk1Title': '1. ما هو التطبيق',
      'legalRisk1Body': 'AI Trading Assistance أداة بحث ودعم قرار للذهب (XAU/USD) وأزواج العملات الرئيسية. يعرض الرسوم البيانية وتقييم النموذج وحسابات حجم الصفقة بناءً على أرقام تُدخلها. ليس نصيحة مالية، وليس وسيطًا، ولا يفتح الصفقات أو يعدّلها أو يغلقها أبدًا. أي قرار تداول وعواقبه تعود إليك.',
      'legalRisk2Title': '2. مخاطر التداول',
      'legalRisk2Body': 'ينطوي تداول الذهب والعملات على مخاطر عالية وقد لا يناسب الجميع. المنتجات ذات الرافعة قد تفقد قيمتها بسرعة. لا تتداول بمال لا تستطيع تحمّل خسارته. أمر وقف الخسارة تعليمة وليس وعدًا، فقد يقفز السعر متجاوزًا إياه. ومنطقة الدخول منطقة اهتمام، وقد لا يُنفَّذ أمر عندها.',
      'legalRisk3Title': '3. مخرجات النموذج تقديرات',
      'legalRisk3Body': 'الاحتمال هو تقدير النموذج لبلوغ الهدف قبل الوقف. قد يكون خاطئًا، وليس تنبؤًا بأن شيئًا ما سيحدث. الأسباب المعروضة تشرح المخرجات، ولا تثبت أن السوق سيتبعها.',
      'legalRisk4Title': '4. البيانات المحاكاة',
      'legalRisk4Body': 'إلى أن يُربط التطبيق بالخدمة الحية، تُحاكى بيانات السوق ومخرجات النموذج وأرقام الدقة على هاتفك وتُعلَّم بعبارة «محاكاة». هي أمثلة على طريقة العمل، وليست معلومات عن السوق. النتائج السابقة أو المحاكاة ليست وعدًا بنتائج مستقبلية.',
      'legalRisk5Title': '5. حسابات المخاطرة تعتمد على مدخلاتك',
      'legalRisk5Body': 'يُحسب حجم الصفقة والمبلغ المعرّض للخسارة ومطابقة الحدود من رأس المال ونسبة المخاطرة والدخول والوقف التي تُدخلها، مع افتراض تنفيذ الوقف عند سعره. لا يخمّن التطبيق تفاصيل الوسيط: يعرض الحجم بوحدات الأصل الأساسي لا باللوتات، ولا يحسب الهامش.',
      'legalRisk6Title': '6. عن هذه الوثيقة',
      'legalRisk6Body': 'هذا الإفصاح للمعلومات فقط. كُتب ضمن مشروع تخرّج ولم يُراجَع كوثيقة قانونية، ولا يغني عن استشارة مختص مرخّص.',
      'legalDataIntro': 'تعرض هذه الصفحة ما يحتفظ به التطبيق على هاتفك ولماذا، كما هو التطبيق اليوم.',
      'legalData1Title': 'لا تحليلات ولا تتبّع',
      'legalData1Body': 'لا يحتوي التطبيق على أي شيفرة تحليلات أو إعلانات أو تتبّع. خطوطه مضمّنة فيه ولا تُحمَّل من أطراف ثالثة.',
      'legalData2Title': 'ما يُخزَّن ولماذا',
      'legalData2Body': 'يُحفظ إعداد المظهر ورأس مالك وحدود مخاطرتك وفلتر استراتيجيتك وتفضيلات الإشعارات في مساحة تخزين التطبيق. وتُحفظ جلسة الدخول واللغة في التخزين الآمن للهاتف. أما تنبيهات الأسعار والأخبار والإشعارات فتبقى في الذاكرة فقط.',
      'legalData3Title': 'كيف تحذفها',
      'legalData3Body': 'تسجيل الخروج يحذف جلستك. وحذف التطبيق، أو مسح بياناته من إعدادات الهاتف، يحذف كل ما ورد هنا.',
      'communityNews': 'الأخبار',
      'expertsIntro': 'متداولون ذوو خبرة يمكنك الاشتراك معهم لقراءة منشوراتهم المميزة. آراؤهم خاصة بهم، وليست نصيحة مالية.',
      'expertsEmpty': 'لا يوجد خبراء بعد',
      'expertMarkets': 'الأسواق: {markets}',
      'expertSubscribe': 'اشترك',
      'accuracyLine': 'دقة النموذج {rate} · {count} إشارة سابقة · آخر {days} يومًا',
      'accuracyNoResults': 'لا إشارات مكتملة في آخر {days} يومًا بعد',
      'accuracyCaption': 'نسبة الإشارات السابقة التي بلغت الهدف قبل الوقف.',
      'accuracyError': 'تعذّر تحميل الدقة.',
      'strategyIntro': 'اختر كيف تُكتشف الإشارات وأيّها تراه.',
      'strategyInstruments': 'الأدوات',
      'strategyTimeframes': 'الأطر الزمنية',
      'strategyDirections': 'الاتجاهات',
      'strategyMinProbability': 'أدنى احتمال',
      'strategyMinRiskReward': 'أدنى عائد : مخاطرة',
      'strategyAny': 'أي',
      'strategyRiskFit': 'فقط الإشارات التي تناسب حدود مخاطرتي',
      'strategyRiskFitHint': 'يستخدم رأس مالك وحدودك من الإعدادات.',
      'strategyRiskFitNoCapital': 'حدّد رأس مالك من الإعدادات ← رأس المال والمخاطرة لتفعيل هذا الفحص.',
      'strategyPickOne': 'اختر أداة وإطارًا زمنيًا واتجاهًا واحدًا على الأقل.',
      'strategyReset': 'استعادة الافتراضي',
      'strategySaved': 'تم حفظ الاستراتيجية',
      'strategySavedState': 'تم الحفظ',
      'sizeTrade': 'احسب حجم الصفقة',
      'sizeFromRead': 'من خطة النموذج على {timeframe}',
      'sizePosition': 'حجم الصفقة',
      'sizeUnits': '{units} {currency}',
      'sizeOunces': '{units} oz',
      'sizeMoneyAtRisk': 'المبلغ المعرّض للخسارة',
      'sizeStopDistance': 'مسافة الوقف',
      'sizePips': '{pips} نقطة',
      'sizeReward': 'إذا بلغ الهدف',
      'sizeRiskLabel': 'مخاطرة هذه الصفقة',
      'sizeTargetLabel': 'الهدف (اختياري)',
      'sizeCapitalHint': 'حدّده مرة واحدة من الإعدادات ← رأس المال والمخاطرة ليُملأ هنا.',
      'sizeIncomplete': 'أدخل رأس المال والمخاطرة والدخول والوقف لترى الحجم.',
      'sizeErrStopEqual': 'يجب أن يختلف الوقف عن سعر الدخول.',
      'sizeErrTarget': 'يجب أن يكون الهدف في الجهة المقابلة للوقف من سعر الدخول.',
      'sizeErrRisk': 'لا يمكن أن تتجاوز المخاطرة 100% من رأس المال.',
      'sizeNote': 'حساب فقط. الحجم بوحدات الأصل الأساسي لأن اللوتات تعتمد على الوسيط. التطبيق لا ينفّذ أي صفقة.',
      'limitWithin': 'ضمن حدّك',
      'limitNear': 'قريب من حدّك',
      'limitBreach': 'فوق حدّك',
      'limitDetail': '{risk} من رأس المال مقابل حدّك {limit} للصفقة.',
      // Auth, Assistant, Notifications, News (redesign 2026-10, stage C)
      'welcomeBody': 'رسوم بيانية واحتمالات نموذج وحدود مخاطرك الخاصة للذهب والعملات، وكل قرار يبقى لك.',
      'createAccountAction': 'إنشاء حساب',
      'logIn': 'تسجيل الدخول',
      'haveAccount': 'لديك حساب؟',
      'noAccount': 'جديد هنا؟',
      'registerTitle': 'أنشئ حسابك',
      'fullName': 'الاسم الكامل',
      'fullNameRequired': 'أدخل اسمك الكامل.',
      'fullNameTooLong': 'اجعل الاسم أقل من 60 حرفًا.',
      'confirmPasswordLabel': 'تأكيد كلمة المرور',
      'passwordCheckLength': '8 أحرف أو أكثر',
      'passwordCheckLetter': 'حرف',
      'passwordCheckNumber': 'رقم',
      'passwordMaxChars': 'استخدم 128 حرفًا كحد أقصى',
      'passwordNeedsLetter': 'أضف حرفًا واحدًا على الأقل',
      'checkMet': 'متحقق',
      'checkNotMet': 'غير متحقق',
      'registerAdviceAck': 'أفهم أن هذا ليس نصيحة مالية.',
      'registerAdviceRequired': 'يُرجى تأكيد أنك تفهم أن التطبيق لا يقدّم نصيحة مالية.',
      'registerFailed': 'تعذّر إنشاء حسابك. حاول مجددًا.',
      'loginTitle': 'أهلًا بعودتك',
      'loginFailed': 'تعذّر تسجيل دخولك. حاول مجددًا.',
      'otpTitle': 'تحقّق من رقم واتساب',
      'otpBody': 'أدخل الرمز المكوّن من 5 أرقام الذي أرسلناه عبر واتساب إلى',
      'otpLabel': 'رمز التحقق',
      'otpIncomplete': 'أدخل الأرقام الخمسة كلها.',
      'otpVerify': 'تحقّق',
      'otpResendIn': 'إعادة إرسال الرمز بعد {time}',
      'otpResend': 'إعادة إرسال الرمز',
      'otpResent': 'رمز جديد في الطريق إليك عبر واتساب.',
      'otpDoneTitle': 'كل شيء جاهز.',
      'otpDoneBody': 'تم التحقق من رقم واتساب الخاص بك.',
      'otpContinue': 'متابعة',
      'notifInbox': 'الوارد',
      'notifInboxCount': 'الوارد · {count}',
      'notifAlerts': 'التنبيهات',
      'notifAlertsCount': 'التنبيهات · {count}',
      'filterAll': 'الكل',
      'notifMarkAllRead': 'تعليم الكل كمقروء',
      'notifMarkRead': 'تعليم كمقروء',
      'notifMarkUnread': 'تعليم كغير مقروء',
      'notifDelete': 'حذف',
      'notifDeleted': 'تم حذف الإشعار',
      'notifShowMore': 'عرض المزيد',
      'notifUnread': 'غير مقروء',
      'notifActionFailed': 'لم ينجح ذلك. حاول مجددًا.',
      'notifLoadError': 'تعذّر تحميل الإشعارات.',
      'notifEmptyTitle': 'لا جديد لديك',
      'notifEmptyBody': 'ستظهر هنا تنبيهات الأسعار وفرص النموذج وإشعارات الحساب.',
      'notifFilterEmpty': 'لا شيء ضمن «{kind}»',
      'alertsEmptyTitle': 'لا توجد تنبيهات أسعار',
      'alertsEmptyBody': 'افتح أداة من الرئيسية واضغط «ضبط تنبيه» ليصلك إشعار عندما يبلغ السعر مستوى تحدده.',
      'alertsHint': 'اسحب الصف لحذفه، واضغط عليه لفتح الأداة.',
      'moodTitle': 'مزاج السوق · 24 ساعة',
      'moodPositive': 'يميل للإيجابية',
      'moodNegative': 'يميل للسلبية',
      'moodMixed': 'متباين',
      'moodNone': 'لا توجد أخبار كافية بعد',
      'moodCounts': '{positive} إيجابي، {neutral} محايد، {negative} سلبي',
      'sentimentPositive': 'إيجابي',
      'sentimentNegative': 'سلبي',
      'sentimentLabel': 'نبرة الخبر: {label}',
      'sentimentNote': 'وسم النبرة قراءة نموذج للنص، وليس توقعًا للسعر.',
      'newsEmpty': 'لا توجد أخبار حاليًا',
      'newsEmptyBody': 'اسحب للأسفل للتحقق مجددًا.',
      'newsLoadError': 'تعذّر تحميل الأخبار.',
      'newsNotFound': 'هذا الخبر لم يعد متاحًا.',
      'comments': 'التعليقات',
      'commentsTitle': 'التعليقات · {count}',
      'commentsEmpty': 'لا توجد تعليقات بعد',
      'commentsEmptyBody': 'كن أول من يشارك رأيه في هذا الخبر.',
      'commentHint': 'أضف تعليقًا',
      'commentSend': 'نشر التعليق',
      'commentDelete': 'حذف التعليق',
      'commentDeleted': 'تم حذف التعليق',
      'commentActionFailed': 'لم ينجح ذلك. حاول مجددًا.',
      'newsOpenOriginal': 'فتح المقال الأصلي',
      'newsOpenOriginalHint': 'يفتح المقال كاملًا داخل التطبيق',
      'newsOpenOriginalFailed': 'تعذّر فتح المقال. حاول مرة أخرى.',
      'newsNoSummary': 'لا يوجد ملخص لهذا الخبر.',
      'readerBack': 'العودة إلى الخبر',
      'readerOpenInBrowser': 'فتح في المتصفح',
      'readerOpenInBrowserHint': 'يفتح هذه الصفحة في تطبيق المتصفح',
      'readerLoadingPage': 'جارٍ تحميل المقال',
      'readerErrorTitle': 'تعذّر تحميل الصفحة',
      'readerErrorBody': 'قد يكون الموقع بطيئًا أو غير متاح. حاول مجددًا أو افتحه في المتصفح.',
      'newsShowMore': 'عرض المزيد من الأخبار',
      'sentimentNotAnalysed': 'لم يُحلَّل بعد',
      'commentsShowMore': 'عرض المزيد من التعليقات',
      'commentReply': 'رد',
      'commentReplyTo': 'الرد على {name}',
      'commentReplyingTo': 'رد على {name}',
      'commentEdit': 'تعديل',
      'commentEditing': 'تعديل تعليقك',
      'commentSave': 'حفظ التعديل',
      'commentCancelReply': 'إلغاء الرد',
      'commentCancelEdit': 'إلغاء التعديل',
      'commentEdited': 'معدّل',
      'commentHiddenNote': 'أخفاه المشرفون. أنت فقط تراه.',
      'commentUpdated': 'تم تعديل التعليق',
      'commentForbidden': 'لا يمكنك تنفيذ ذلك على هذا التعليق.',
      'commentGone': 'لم يعد هذا التعليق أو الخبر موجودًا.',
      'commentRejected': 'يجب أن يكون التعليق من 1 إلى 2000 حرف.',
      'asstContext': 'السياق',
      'asstContextLabel': 'السياق: {value}',
      'asstContextHint': 'يغيّر الأداة',
      'asstContextTitle': 'ما يطّلع عليه المساعد',
      'asstContextBody': 'اختر أداة. يقرأ المساعد سعرها الحي وتغيّرها خلال 24 ساعة، إضافةً إلى آخر الأخبار وأحداث الدولار القادمة.',
      'asstContextNone': 'بلا أداة',
      'asstContextNoneHint': 'أسئلة عامة',
      'asstEmptyTitle': 'اسأل عن {symbol}',
      'asstEmptyTitleGeneral': 'اسأل عن الذهب والعملات',
      'asstEmptyBody': 'تعتمد الإجابات على السعر الحي والأخبار والمفكرة الاقتصادية في المنصة. للتعلّم فقط: لا يطلب منك المساعد أبدًا أن تشتري أو تبيع.',
      'asstSessionNote': 'تُحفظ هذه المحادثة ما دام التطبيق مفتوحًا فقط.',
      'asstSuggestMoving': 'ما الذي يحرّك {symbol} اليوم؟',
      'asstSuggestMovingGeneral': 'ما الذي يحرّك الذهب اليوم؟',
      'asstSuggestEvents': 'ما أحداث الدولار المهمة القادمة؟',
      'asstSuggestNews': 'لخّص آخر الأخبار ومزاجها',
      'asstHint': 'اسأل عن الأسعار أو الأخبار أو الأحداث',
      'asstSend': 'إرسال',
      'asstStop': 'إيقاف',
      'asstAttach': 'حلّل صورة رسم بياني',
      'asstAttachTitle': 'تحليل صورة رسم بياني',
      'asstAttachBody': 'PNG أو JPEG أو WebP حتى 5 ميغابايت. الصورة نفسها خلال 24 ساعة لا تستهلك تحليلًا إضافيًا.',
      'asstImageUnreadable': 'تعذّر فتح الصورة.',
      'asstChartImage': 'صورة الرسم البياني التي أرسلتها',
      'asstNewChat': 'محادثة جديدة',
      'asstWillClear': 'سيتم مسح المحادثة',
      'asstReplying': 'المساعد يكتب الرد',
      'asstFailed': 'تعذّر على المساعد الإجابة.',
      'asstOffline': 'أنت غير متصل. يحتاج المساعد إلى اتصال.',
      'asstAiName': 'المساعد الذكي',
      'asstMessageSpoken': '{sender}، {time}: {text}',
      'asstSending': 'جارٍ الإرسال…',
      'asstNotSent': 'لم يُرسَل',
      'chatQuotaLeft': 'الأسئلة المتبقية اليوم: {remaining} من {limit}',
      'chatQuotaNone': 'لم يبقَ لك أسئلة اليوم. {reset}',
      'chartQuotaLeft': 'التحليلات المتبقية اليوم: {remaining} من {limit}',
      'chartQuotaNone': 'لم يبقَ لك تحليلات اليوم. {reset}',
      'quotaResetsToday': 'يتجدّد الساعة {time}.',
      'quotaResetsTomorrow': 'يتجدّد غدًا الساعة {time}.',
      'chartLimitChat': 'ما زال بإمكانك طرح الأسئلة في المحادثة.',
      'chatErrQuota': 'استخدمت كل أسئلتك لهذا اليوم.',
      'chatErrInvalid': 'تعذّر إرسال هذه المحادثة. ابدأ محادثة جديدة وحاول مرة أخرى.',
      'chatErrUnavailable': 'المساعد غير متاح الآن. حاول لاحقًا.',
      'chatErrBusy': 'المساعد مشغول الآن. حاول بعد قليل.',
      'chatErrBusyIn': 'المساعد مشغول الآن. حاول بعد {seconds} ث.',
      'chatErrUnknownInstrument': 'لا يستطيع المساعد استخدام هذه الأداة. اختر أداة أخرى من «السياق».',
      'chatErrTimeout': 'استغرق المساعد وقتًا طويلًا. حاول مرة أخرى.',
      'chatErrOffline': 'أنت غير متصل. لم يُرسَل.',
      'chatErrStopped': 'أُوقف قبل الإجابة.',
      'chartActionTitle': 'حلّل صورة رسم بياني',
      'chartActionBody': 'أرسل لقطة شاشة لرسم أسعار. يقرأ الذكاء الاصطناعي الاتجاه والمستويات الرئيسية والأشكال الفنية.',
      'chartPreviewLabel': 'صورة الرسم البياني للتحليل',
      'chartFileSize': '{type} · {size} ميغابايت',
      'chartFileSizeUnknownType': '{size} ميغابايت',
      'chartRemove': 'إزالة',
      'chartAnalyzing': 'جارٍ تحليل صورة الرسم البياني…',
      'chartFailed': 'تعذّر تحليل الرسم البياني.',
      'chartOffline': 'أنت غير متصل. لم يُرسَل أي شيء.',
      'chartOrAsk': 'أو اطرح سؤالًا',
      'chartErrQuota': 'استخدمت كل تحليلات الرسوم لهذا اليوم.',
      'chartErrTooLarge': 'هذه الصورة أكبر من 5 ميغابايت. اختر صورة أصغر أو اقتصّها.',
      'chartErrWrongType': 'استخدم صورة PNG أو JPEG أو WebP.',
      'chartErrTooSmall': 'الصورة صغيرة جدًا. استخدم 200 × 200 بكسل على الأقل.',
      'chartErrTooManyPixels': 'عدد بكسلات الصورة كبير جدًا. استخدم لقطة شاشة عادية.',
      'chartErrInvalid': 'تعذّرت قراءة هذا الملف كصورة.',
      'chartErrNotChart': 'لا تبدو هذه الصورة رسمًا بيانيًا للأسعار، وقد احتُسب لها تحليل.',
      'chartErrCouldNot': 'تعذّر تحليل الصورة واحتُسب لها تحليل. جرّب صورة أخرى.',
      'chartErrBusy': 'خدمة التحليل مشغولة الآن. حاول بعد قليل.',
      'chartErrBusyIn': 'خدمة التحليل مشغولة الآن. حاول بعد {seconds} ث.',
      'chartErrUnavailable': 'تحليل الرسوم غير متاح الآن. حاول لاحقًا.',
      'chartErrTimeout': 'استغرق التحليل وقتًا طويلًا. حاول مرة أخرى.',
      'chartStored': 'الصورة نفسها خلال 24 ساعة: نتيجة محفوظة لم تُحتسب',
      'chartResultTitle': 'تحليل الرسم',
      'chartViewAnalysis': 'عرض التحليل',
      'chartAnalysedAt': 'حُلّل {time}',
      'chartActionWait': 'انتظار',
      'chartIdeaTitle': 'فكرة الذكاء الاصطناعي',
      'chartTrend': 'الاتجاه',
      'chartTrendRising': 'صاعد',
      'chartTrendFalling': 'هابط',
      'chartTrendSideways': 'عرضي',
      'chartTrendStrength': 'القوة {value}',
      'chartEntryZone': 'منطقة الدخول {low} – {high}',
      'chartConfidence': 'تقدير النموذج نفسه: {value}',
      'chartSummaryTitle': 'الملخّص',
      'chartKeyLevels': 'المستويات الرئيسية',
      'chartSupport': 'الدعم',
      'chartResistance': 'المقاومة',
      'chartLevelsEngine': 'من أسعار {symbol} {timeframe} الحية في المنصة.',
      'chartLevelsEngineLatest': 'تعذّرت قراءة آخر شمعة في الصورة، فاستُخدم أحدث شريط.',
      'chartLevelsReader': 'مقروءة من بكسلات الصورة.',
      'chartLevelsReaderCandles': 'مقروءة من {count} شمعة في الصورة.',
      'chartLevelsModel': 'قرأها الذكاء الاصطناعي من الصورة. قد تختلف الأسعار الدقيقة.',
      'chartReaderSkipped': 'لم يُستخدم قارئ الرسم: {reason}.',
      'chartReaderUnavailable': 'غير متاح',
      'chartReaderError': 'حدث خطأ',
      'chartReaderNoPlot': 'لم يُعثر على منطقة الرسم',
      'chartReaderNoAxis': 'لم يُعثر على محور الأسعار',
      'chartReaderNoLevels': 'لم يُعثر على مستويات',
      'chartPatternsTitle': 'الأشكال الفنية',
      'chartNotAdvice': 'هذا التحليل تعليمي وليس نصيحة استثمارية.',
      'chartPatternRange': 'نطاق عرضي',
      'chartPatternDoubleTop': 'قمة مزدوجة',
      'chartPatternDoubleBottom': 'قاع مزدوج',
      'chartPatternAscendingTriangle': 'مثلث صاعد',
      'chartPatternDescendingTriangle': 'مثلث هابط',
      'chartPatternHeadShoulders': 'رأس وكتفين',
      'chartPatternInverseHeadShoulders': 'رأس وكتفين مقلوب',
      'chartPatternFlag': 'علم',
      'chartIndicatorsTitle': 'المؤشرات الظاهرة',
      'chartReasoningTitle': 'لماذا',
      'chartWarningsTitle': 'تنبيهات',
      'chartTriadTitle': 'قراءة TRIAD',
      'chartTriadSignal': 'إشارة',
      'chartTriadNoTrade': 'لا صفقة',
      'chartTriadDemo': 'تجريبي / اختبار مستقبلي',
      'chartResultNotFound': 'هذا التحليل غير متاح.',
      'chartResultNotChart': 'لم تكن هذه الصورة رسمًا للأسعار.',
      'chartResultError': 'تعذّر تحميل التحليل.',
      'chartBackToAssistant': 'العودة إلى المساعد',
      'authOffline': 'أنت غير متصل. اتصل بالإنترنت وحاول مجددًا.',
      'welcomeTitle': 'طريقة أوضح لقراءة الأسواق.',
      'loginSubtitle': 'سجّل الدخول لمتابعة أبحاثك.',
      'registerSubtitle': 'يستغرق الأمر دقيقة، ثم تؤكّد بريدك.',
      'authDisclaimer': 'للتحليل ودعم القرار فقط. ليس نصيحة مالية، وليس وسيطًا.',
      'notAdviceNotice': 'الإشارات لأغراض تعليمية وليست نصيحة استثمارية.',
      'otpVerifiedRow': 'تم التحقق من رقم واتساب',
      'communityPosts': 'المنشورات',
      'postsIntro': 'أفكار يشاركها أعضاء المجتمع. ليست نصيحة مالية.',
      'postsEmptyTitle': 'لا منشورات بعد',
      'postsEmptyBody': 'شارك ما تراقبه في الذهب أو العملات.',
      'postsLoadError': 'تعذّر تحميل المنشورات.',
      'newPost': 'منشور جديد',
      'newPostTitle': 'منشور جديد',
      'newPostAs': 'تنشر باسم {name}',
      'newPostLabel': 'منشورك',
      'newPostHint': 'ماذا تراقب في الذهب أو العملات؟',
      'newPostInstrument': 'الأداة (اختياري)',
      'newPostNote': 'المنشورات علنية لكل من في المجتمع. شارك تحليلًا، لا تعليمات تداول.',
      'newPostNotAdvice': 'الآراء المشاركة ليست نصيحة مالية.',
      'postAction': 'انشر',
      'postShared': 'تم نشر المنشور',
      'postFailed': 'لم يُنشر منشورك. تحقّق من اتصالك وحاول مجددًا.',
      'postOffline': 'أنت غير متصل. لم يُرسَل منشورك.',
      'postOptions': 'خيارات المنشور',
      'postDelete': 'احذف المنشور',
      'postDeleted': 'تم حذف المنشور',
      'postActionFailed': 'لم ينجح ذلك. حاول مجددًا.',
      'postLikes': 'إعجاب، {count}',
      'postOpenInstrument': 'افتح {symbol}',
      'postReport': 'الإبلاغ عن المنشور',
      'postReported': 'تم الإبلاغ',
      'reportTitle': 'الإبلاغ عن هذا المنشور',
      'reportBody': 'أخبرنا ما المشكلة. سيراجعه مشرف، ولن يعرف الكاتب من أبلغ.',
      'reportSpam': 'رسائل مزعجة أو إعلان',
      'reportMisleading': 'مضلّل أو يعد بأرباح',
      'reportAbusive': 'مسيء أو يحضّ على الكراهية',
      'reportOther': 'سبب آخر',
      'reportSend': 'أرسل البلاغ',
      'reportSent': 'شكرًا. سيراجع مشرف هذا المنشور.',
      // R6b: الأدوار + المنشورات الحقيقية
      'postAuthorWithRole': '{name}، {role}',
      'postLockedNote': 'للمشتركين',
      'postCommentsLocked': 'التعليقات للمشتركين',
      'postReadMore': 'اقرأ المزيد',
      'postShowLess': 'عرض أقل',
      'newPostSubscribersOnly': 'للمشتركين فقط',
      'newPostSubscribersOnlyHint': 'يقرأ المنشور كاملًا مشتركوك فقط، ويرى غيرهم مقتطفًا قصيرًا.',
      'postForbidden': 'لا يمكنك النشر من هذا الحساب الآن. نصّك محفوظ.',
      'postDailyLimit': 'بلغت حدّ المنشورات اليوم. حاول مجددًا بعد {wait}.',
      'postDailyLimitLater': 'بلغت حدّ المنشورات اليوم. حاول مجددًا لاحقًا.',
      'waitHours': '{n} س',
      'postRejected': 'لا يمكن نشر هذا المنشور كما هو. راجع النص والروابط ثم حاول مجددًا.',
      'postGone': 'لم يعد هذا المنشور موجودًا.',
      'postNotAllowed': 'لا يمكنك تنفيذ ذلك على هذا المنشور.',
      'postsLoadMoreError': 'تعذّر تحميل المزيد من المنشورات.',
      'expertMarketForex': 'فوركس',
      'expertMarketGold': 'ذهب',
      'expertMarketCommodities': 'سلع',
      'expertMarketCrypto': 'عملات رقمية',
      'expertMarketStocks': 'أسهم',
      'expertMarketIndices': 'مؤشرات',
      'langNameArabic': 'العربية',
      'langNameEnglish': 'الإنجليزية',
      'langNameFrench': 'الفرنسية',
      'langNameGerman': 'الألمانية',
      'langNameSpanish': 'الإسبانية',
      'langNameTurkish': 'التركية',
      'expertLanguages': 'اللغات: {languages}',
      'expertResponseTime': 'الرد: {hint}',
      'expertOpenProfile': '{name}، خبير. افتح الملف',
      'expertSubscribeToPlan': 'اشترك مع {name}، خطة {plan}',
      'subscribeDemoPayments': 'لا أموال حقيقية: مدفوعات تجريبية. تُدخل بطاقة تجريبية في الصفحة التالية، وليس في التطبيق.',
      'subscribeContinue': 'متابعة إلى الدفع',
      'checkoutAlreadySubscribed': 'أنت مشترك أصلًا مع {name}.',
      'checkoutPlanUnavailable': 'هذه الخطة لم تعد متاحة. لم يُسحب أي مبلغ.',
      'checkoutOwnPlan': 'لا يمكنك الاشتراك في خطتك أنت.',
      'checkoutSignedOut': 'انتهت جلستك. سجّل الدخول من جديد للاشتراك.',
      'checkoutRateLimited': 'محاولات كثيرة. حاول بعد قليل.',
      'checkoutRateLimitedIn': 'محاولات كثيرة. حاول بعد {wait}.',
      'checkoutFailed': 'فشل الدفع. لم يُسحب أي مبلغ.',
      'checkoutPending': 'جارٍ تأكيد الدفع. اسحب للتحديث بعد قليل.',
      'checkoutExpired': 'انتهت صلاحية صفحة الدفع. لم يتغيّر شيء.',
      'checkoutNothingChanged': 'أُغلقت صفحة الدفع. لم يتغيّر شيء.',
      'checkoutOffline': 'ستُفتح صفحة الدفع عند عودة الاتصال. لم يُسحب أي مبلغ.',
      'checkoutLoading': 'جارٍ تحميل صفحة الدفع',
      'checkoutClose': 'إغلاق صفحة الدفع',
      'checkoutTitle': 'الدفع',
      'checkoutErrorTitle': 'لم تُحمَّل صفحة الدفع',
      'checkoutErrorBody': 'لم يُسحب أي مبلغ. تحقّق من اتصالك وحاول مجددًا.',
      'subscriptionChangedOnServer': 'تغيّر هذا الاشتراك مسبقًا. حالته محدّثة الآن.',
      'subscriptionEndsOn': 'ينتهي في {date}',
      'subscriptionTrialUntil': 'تنتهي التجربة في {date}',
      'subscriptionRenewsOn': 'يتجدّد في {date}',
      'subscriptionPaymentProblem': 'مشكلة في الدفع: فشل آخر تجديد.',
      'subscriptionPaymentProblemUntil': 'مشكلة في الدفع: فشل آخر تجديد. يستمر الوصول حتى {date}.',
      'subscriptionPlan': 'الخطة: {plan}',
      'subscriptionCancelTitle': 'إلغاء اشتراكك مع {name}؟',
      'subscriptionCancelBody': 'يبقى وصولك حتى {date}. يمكنك الاستئناف قبل ذلك.',
      'subscriptionKeep': 'إبقاء الاشتراك',
      'subscriptionCancel': 'إلغاء الاشتراك',
      'subscriptionCanceledSnack': 'أُلغي الاشتراك. ينتهي في {date}.',
      'subscriptionResume': 'استئناف الاشتراك',
      'subscriptionResumedSnack': 'استُؤنف الاشتراك.',
      'expertsLoadError': 'تعذّر تحميل الخبراء.',
      'expertsOfflineBody': 'يُحمَّل الخبراء عند عودة الاتصال.',
      'expertsLoadMoreError': 'تعذّر تحميل المزيد من الخبراء.',
      'expertLoadError': 'تعذّر تحميل هذا الملف.',
      'expertNotFound': 'هذا الخبير لم يعد مدرجًا',
      'expertPlansTitle': 'الخطط',
      'expertNoPlans': 'لا توجد خطط متاحة الآن.',
      // R8b: بطاقات الخطط، الملف، الـ sheet
      'planPerMonth': '/ شهر',
      'planPerYear': '/ سنة',
      'planPriceSpokenMonth': '{price} شهريًا',
      'planPriceSpokenYear': '{price} سنويًا',
      'dayCount1': 'يوم واحد',
      'dayCount2': 'يومان',
      'dayCountFew': '{count} أيام',
      'dayCountMany': '{count} يومًا',
      'planTrialPill': '{days} مجانًا',
      'planTrialShort': 'تجربة مجانية: {days}',
      'planStartTrial': 'ابدأ التجربة المجانية ({days})',
      'planTrialThen': '{days} مجانًا، ثم {price}',
      'planSubscribeFor': 'اشترك · {price}',
      'planFrom': 'ابتداءً من {price}',
      'planYourPlan': 'خطتك',
      'planWhatYouGet': 'ما تحصل عليه',
      'planIncludes': 'تشمل {perks}',
      'perkPremiumPosts': 'منشورات المشتركين',
      'perkChat': 'محادثة خاصة',
      'perkSignalsFeed': 'إشارات الخبير',
      'planCancelAnyTime': 'يمكنك الإلغاء في أي وقت',
      'expertOwnProfileNote': 'هكذا يرى المتداولون ملفك.',
      'expertBioMore': 'المزيد',
      'expertBioLess': 'أقل',
      'expertSubscribers1': 'مشترك واحد',
      'expertSubscribers2': 'مشتركان',
      'expertSubscribersFew': '{count} مشتركين',
      'expertSubscribersMany': '{count} مشتركًا',
      'subscriptionStatusTitle': 'مشترك · {plan}',
      'postSubscribeHint': 'عرض خطط {name}',
      'postsOfflineTitle': 'أنت غير متصل',
      'postsOfflineBody': 'ستظهر المنشورات عند عودة الاتصال.',
      'postsOfflineAction': 'أنت غير متصل. حاول مجددًا عند الاتصال.',
      // Signals list + detail (stage D1)
      'signalsListTitle': 'الفرص',
      'signalsError': 'تعذّر تحميل الإشارات.',
      'signalsOfflineBody': 'ستظهر الإشارات عند عودة الاتصال.',
      'signalsOfflineAction': 'أنت غير متصل. حاول مجددًا عند الاتصال.',
      'signalRowLabel': '{symbol}، {name}. {direction}، احتمال {probability}، {timeframe}، {age}',
      'signalRowHint': 'يفتح الإشارة',
      'signalGenerated': 'صدرت {age}',
      'signalPlanTitle': 'الخطة',
      'signalPipsAway': '{pips} نقطة عن الدخول',
      'signalWhyTitle': 'لماذا يرى النموذج ذلك',
      'reasonAgreement': '{count} من {total} أطر زمنية تشير إلى الاتجاه نفسه.',
      'reasonChance': 'نحو {count} من كل 10 إعدادات مشابهة بلغت الهدف قبل الوقف، وقد تفشل هذه المرة.',
      'reasonRewardRisk': 'الهدف أبعد من الوقف بـ {ratio} مرة.',
      'reasonVolatilityHigh': 'هذه الأداة تتحرك بسرعة، وقد يتجاوز السعر المستويات بسرعة.',
      'reasonVolatilityLow': 'السعر يتحرك بهدوء، وقد تحتاج الخطة وقتًا أطول.',
      // الاستراتيجية (A3): أسباب الطرق، درجة التأثير، طلب التحليل
      'reasonMaCrossUp': 'متوسط 10 فترات فوق متوسط 30 فترة على إطار {timeframe}، فالاتجاه نحو الصعود.',
      'reasonMaCrossDown': 'متوسط 10 فترات تحت متوسط 30 فترة على إطار {timeframe}، فالاتجاه نحو الهبوط.',
      'reasonRsiOversold': 'مؤشر RSI (14) عند {value} على إطار {timeframe}: هبط السعر كثيرًا وبسرعة، فاحتمال الارتداد للصعود أعلى.',
      'reasonRsiOverbought': 'مؤشر RSI (14) عند {value} على إطار {timeframe}: ارتفع السعر كثيرًا وبسرعة، فاحتمال الارتداد للهبوط أعلى.',
      'reasonNoSetupMa': 'لا يُظهر متوسطا 10 و30 فترة على إطار {timeframe} تقاطعًا مؤكدًا بعد.',
      'reasonNoSetupRsi': 'مؤشر RSI (14) عند {value} على إطار {timeframe}: لا انعكاس مؤكد بعد.',
      'reasonInfluenceHigh': 'مرتفع',
      'reasonInfluenceMedium': 'متوسط',
      'reasonInfluenceLow': 'منخفض',
      'reasonInfluenceLabel': 'التأثير: {level}',
      'strategyTitle': 'الاستراتيجية',
      'strategyUsed': 'الاستراتيجية المستخدمة: {method}',
      'requestedByYou': 'طلبتَها أنت',
      'analysisNoClearSetup': 'لا يوجد إعداد واضح الآن',
      // واجهة الاستراتيجية (A3b): قسم الطريقة، سطر البطاقة، طلب التحليل
      'strategyMethodTitle': 'طريقة التحليل',
      'strategyMethodsError': 'تعذّر تحميل طرق التحليل.',
      'strategyCardSummary': '{method} · {instruments}',
      'strategyCardDefault': 'الافتراضي: {method} · {instruments}',
      'strategyAboveProbability': 'فوق {value}',
      'requestAnalysisTitle': 'طلب تحليل',
      'requestAnalysisIntro': 'حلّل أداة واحدة الآن. تُظهر النتيجة إعدادًا عالي الاحتمال أو تخبرك أنه لا يوجد.',
      'requestInstrument': 'الأداة',
      'requestPickInstrument': 'اختر أداة لتحليلها.',
      'requestTimeframe': 'الإطار الزمني',
      'requestMethodSaved': '{method} · من استراتيجيتك المحفوظة',
      'requestMethodOverride': '{method} · لهذا الطلب فقط',
      'requestChangeMethod': 'غيّرها لهذا الطلب',
      'requestUseSaved': 'استخدم طريقتي المحفوظة',
      'requestOverrideNote': 'ينطبق هذا على هذا الطلب فقط. لا تتغير استراتيجيتك المحفوظة.',
      'requestAnalyze': 'حلّل',
      'requestStepPending': 'جارٍ إرسال طلبك…',
      'requestStepAnalyzing': 'جارٍ تحليل {symbol} · {timeframe} بطريقة {method}…',
      'requestFailed': 'لم يكتمل التحليل. لم يُحفظ شيء.',
      'requestInvalid': 'لا يمكن تحليل هذا الطلب. تحقّق من الأداة والإطار الزمني.',
      'requestOffline': 'أنت غير متصل، لذلك لم يُرسل شيء. اتصل ثم حاول مجددًا.',
      'requestNoSetupBody': 'جرّب إطارًا زمنيًا أو طريقة أخرى، أو تحقّق لاحقًا.',
      'reasonsShowMore': 'أسباب أخرى ({count})',
      'reasonsShowLess': 'أسباب أقل',
      'signalExpiredTitle': 'انتهت صلاحية هذه الإشارة',
      'signalExpiredBody': 'كانت صالحة حتى {time}. مستوياتها قديمة؛ افتح السوق لقراءة النموذج الحالية.',
      'signalNotFoundTitle': 'الإشارة غير متاحة',
      'signalNotFoundBody': 'ربما انتهت صلاحيتها أو حلّت محلها قراءة أحدث.',
      'signalDetailError': 'تعذّر تحميل الإشارة.',
      'openMarket': 'افتح السوق',
      'backToSignals': 'العودة إلى الإشارات',
      'signalExpiredBadge': 'منتهية',
      'signalSummaryLabel': '{direction}، احتمال {probability} أن يُبلغ الهدف قبل الوقف، {timeframe}',

      // Insights
      'insightsTitle': 'أداء النموذج',
      'insightsPeriodsLabel': 'الفترة',
      'insightsPeriod7': '7 أيام',
      'insightsPeriod30': '30 يومًا',
      'insightsPeriod90': '90 يومًا',
      'insightsHitRate': 'نسبة الإصابة · آخر {period}',
      'insightsHeadlineCount': '{hits} من {count} إشارة مكتملة بلغت الهدف قبل الوقف',
      'insightsHeadlineMisses': '{count} بلغت الوقف أولًا',
      'insightsHeadlineLabel': 'نسبة الإصابة في آخر {period}: {rate}. {hits} من {count} إشارة مكتملة بلغت الهدف قبل الوقف.',
      'insightsOverTime': 'عبر الزمن',
      'insightsChartCaption': 'كل نقطة تمثّل الإشارات التي اكتملت في تلك المدة. اضغط على نقطة لترى عددها.',
      'insightsChartLabel': 'نسبة الإصابة عبر الزمن، آخر {period}: الأدنى {low}، الأعلى {high}.',
      'insightsChartPoint': '{rate} · {count} إشارة',
      'insightsChartNoPoints': 'لا توجد إشارات مكتملة كافية لرسم اتجاه.',
      'insightsByInstrument': 'حسب الأداة',
      'insightsByTimeframe': 'حسب الإطار الزمني',
      'insightsSignalsCount': '{count} إشارة',
      'insightsSmallSample': 'عيّنة صغيرة',
      'insightsRowLabel': '{name}: {rate}، {hits} من {count} إشارة بلغت الهدف.',
      'insightsRowEmptyLabel': '{name}: لا إشارات مكتملة.',
      'insightsNoteTitle': 'كيف تقرأ هذه الأرقام',
      'insightsIntro': 'دقة إشارات نموذج الذكاء الاصطناعي. لا تتغير مهما كانت طريقة التحليل التي تختارها.',
      'insightsNoteBody': 'هذا سجل نموذج الذكاء الاصطناعي نفسه، ولا يتأثر بطريقة التحليل في استراتيجيتك. تُحسب فقط الإشارات التي بلغت الهدف أو الوقف؛ الإشارات المفتوحة والمنتهية لا تُحسب. الأرقام المبنية على أقل من {min} إشارات معلَّمة بـ «عيّنة صغيرة». النتائج السابقة ليست وعدًا بنتائج مستقبلية.',
      'insightsSimulatedNote': 'هذه الأرقام محاكاة على هاتفك إلى أن يُربط التطبيق بالخدمة الفعلية.',
      'insightsEmptyTitle': 'لا إشارات مكتملة في هذه الفترة',
      'insightsEmptyBody': 'تُحسب الإشارة هنا عندما تبلغ الهدف أو الوقف.',
      'insightsShowLonger': 'اعرض 90 يومًا',
      'insightsError': 'تعذّر تحميل سجل النموذج.',
      'insightsOfflineBody': 'سيظهر سجل النموذج عند عودة الاتصال.',
      'accuracyOpenHint': 'يفتح أداء النموذج',

      // Backtest
      'strategyTestPast': 'اختبر على بيانات سابقة',
      'strategyTestUsesSaved': 'يستخدم استراتيجيتك المحفوظة. احفظ أولًا لاختبار تعديلاتك.',
      'strategyRemove': 'إزالة الاستراتيجية',
      'strategyRemoved': 'أُزيلت الاستراتيجية. تظهر كل الأدوات.',
      'strategyAllInstruments': 'كل الأدوات',
      'backtestUsingSaved': 'يستخدم استراتيجيتك المحفوظة',
      'backtestUsingDefault': 'يستخدم الاستراتيجية الافتراضية',
      'backtestTitle': 'اختبار تاريخي',
      'backtestDisclaimerSimulated': 'محاكاة · النتائج السابقة ليست وعدًا بنتائج مستقبلية',
      'backtestDisclaimer': 'النتائج السابقة ليست وعدًا بنتائج مستقبلية',
      'backtestIntro': 'شاهد ما آلت إليه الإشارات السابقة المطابقة لاستراتيجيتك.',
      'backtestPeriod1y': 'سنة واحدة',
      'backtestPeriod2y': 'سنتين',
      'backtestPeriod3y': '3 سنوات',
      'backtestPeriod5y': '5 سنوات',
      'backtestStrategyLine': 'الفلاتر: {timeframes} · {directions} · الاحتمال {probability} · العائد : المخاطرة {rr}',
      'backtestRun': 'شغّل الاختبار',
      'backtestPickInstrument': 'اختر أداة واحدة على الأقل.',
      'backtestIdle': 'اختر الأدوات والفترة، ثم شغّل الاختبار.',
      'backtestRunning': 'جارٍ الاختبار على بيانات سابقة…',
      'backtestResults': 'النتائج · آخر {period}',
      'backtestSignals': 'الإشارات',
      'backtestSignalsCaption': 'طابقت استراتيجيتك وبلغت الهدف أو الوقف',
      'backtestHitRate': 'نسبة الإصابة',
      'backtestHitRateCaption': '{hits} من {count} إشارة بلغت الهدف أولًا',
      'backtestAvgRiskReward': 'متوسط العائد : المخاطرة',
      'backtestAvgRiskRewardCaption': 'المخطط له، عبر {count} إشارة',
      'backtestMaxDrawdown': 'أقصى تراجع',
      'backtestMaxDrawdownCaption': 'أكبر هبوط عن أعلى مستوى، عبر {count} إشارة',
      'backtestFigureLabel': '{name}: {value}، {caption}.',
      'backtestR': '{value} R',
      'backtestEquityTitle': 'النتيجة عبر الزمن',
      'backtestEquityCaption': 'بوحدة R، من {count} إشارة. ‏1 R هي قيمة المخاطرة في إشارة واحدة (من الدخول إلى الوقف): الهدف يضيف العائد : المخاطرة، والوقف يطرح 1 R. التكاليف غير محسوبة.',
      'backtestEquityLabel': 'النتيجة عبر الزمن بوحدة R من {count} إشارة: تنتهي عند {end}، الأدنى {low}، الأعلى {high}.',
      'backtestEquityPoint': '{r} · {count} إشارة',
      'backtestEmptyTitle': 'لم تطابق أي إشارة سابقة استراتيجيتك',
      'backtestEmptyBody': 'جرّب أدوات أكثر أو فترة أطول أو فلاتر أوسع في الاستراتيجية.',
      'backtestTryYear': 'جرّب سنة واحدة',
      'backtestError': 'تعذّر تشغيل الاختبار.',
      'backtestOfflineBody': 'سيعمل الاختبار عند عودة الاتصال.',
      'backtestNote': 'تُحسب كل إشارة سابقة عندما تبلغ هدفها أو وقفها؛ الإشارات المفتوحة والمنتهية لا تُحسب. الأرقام المبنية على أقل من {min} إشارات معلَّمة بـ «عيّنة صغيرة». هذا وصف لما مضى، لا لما سيحدث.',
      // Workspaces (D4)
      'workspaces': 'مساحات العمل',
      'workspaceAll': 'كل الأدوات',
      'workspacesIntro': 'اختر ما تعرضه قائمة المتابعة في الرئيسية.',
      'workspacesHint': 'أنشئ قوائمك الخاصة، مثلًا واحدة للذهب وأخرى للعملات الرئيسية.',
      'workspaceChipLabel': 'مساحة العمل: {name}، {count}',
      'workspaceChipHint': 'يفتح مساحات العمل',
      'workspaceNew': 'مساحة عمل جديدة',
      'workspaceEditTitle': 'تعديل مساحة العمل',
      'workspaceEditNamed': 'تعديل {name}',
      'workspaceName': 'الاسم',
      'workspaceNameHint': 'مثلًا: الذهب والعملات الرئيسية',
      'workspaceInstruments': 'الأدوات',
      'workspaceNameRequired': 'أدخل اسمًا.',
      'workspaceNameTooLong': 'استخدم {max} حرفًا أو أقل.',
      'workspaceNameTaken': 'لديك مساحة عمل بهذا الاسم.',
      'workspacePickInstrument': 'اختر أداة واحدة على الأقل.',
      'workspaceLimit': 'يمكنك إنشاء {max} مساحات عمل كحدّ أقصى. احذف واحدة لإضافة أخرى.',
      'workspaceSavedState': 'تم الحفظ',
      'workspaceSaved': 'تم حفظ مساحة العمل',
      'workspaceUpdated': 'تم حفظ التغييرات',
      'workspaceDeleted': 'حُذفت «{name}»',
      'workspaceDeletedActive': 'حُذفت «{name}». تظهر كل الأدوات.',
      'workspaceDelete': 'حذف مساحة العمل',
      'workspaceSwitched': 'الرئيسية تعرض {name}',
      'workspaceBack': 'العودة إلى مساحات العمل',
      'workspaceSaveError': 'تعذّر الحفظ. حاول مرة أخرى.',
      'workspaceEmptyTitle': 'لا توجد أدوات للعرض',
      'workspaceEmptyBody': 'لا تتوفر أي من أدوات مساحة العمل هذه الآن.',
      'workspaceShowAll': 'عرض كل الأدوات',
      'workspaceCount1': 'أداة واحدة',
      'workspaceCount2': 'أداتان',
      'workspaceCountFew': '{count} أدوات',
      'workspaceCountMany': '{count} أداة',
      // اشتراكات الخبراء + المحادثة (T2)
      'expertSubscribed': 'مشترك',
      'expertSubscribedLabel': 'أنت مشترك مع {name}',
      'expertSubscribeTo': 'الاشتراك مع {name}',
      'expertSubscribedSnack': 'اشتركت مع {name}.',
      'expertOffline': 'أنت غير متصل. لم يتغيّر شيء.',
      'expertActionFailed': 'لم ينجح ذلك ولم يتغيّر شيء. حاول مجددًا.',
      'subscribeNote': 'هذه نصيحة من شخص يشارك رأيه الخاص. ليست نصيحة مالية، وهذا التطبيق ليس وسيطًا.',
      'subscribeOffline': 'أنت غير متصل. لم يُرسل شيء. حاول مجددًا عند الاتصال.',
      'subscribeFailed': 'لم يكتمل الاشتراك ولم يُحتسب أي مبلغ. حاول مجددًا.',
      'chatDisclaimer': 'الخبراء يشاركون آراءهم، وليست نصيحة مالية. لسنا وسيطًا.',
      'chatEmptyTitle': 'ابدأ المحادثة',
      'chatEmptyBody': 'اسأل {name} عن قراءة زوج ما أو عن إدارة المخاطر.',
      'chatHint': 'رسالة إلى {name}',
      'chatSend': 'إرسال',
      'chatSending': 'جارٍ الإرسال',
      'chatSent': 'أُرسلت',
      'chatNotSent': 'لم تُرسل',
      'chatOffline': 'أنت غير متصل. لا يمكن إرسال الرسائل، ومسودتك تبقى هنا.',
      'chatMessageMine': 'أنت، {time}: {body}. {status}',
      'chatMessageTheirs': '{name}، {time}: {body}',
      'chatLatest': 'الانتقال إلى أحدث رسالة',
      'chatLockedTitle': 'المحادثة مع {name} غير متاحة',
      'chatLoadError': 'تعذّر تحميل المحادثة.',
      'chatOfflineBody': 'ستظهر المحادثة عند عودة الاتصال.',
      'chatNotFound': 'هذا الخبير لم يعد مدرجًا',
      'chatCount': '{count} من {max} حرفًا',
      // Expert chat, real (R6c)
      'chatRead': 'مقروءة',
      'chatEdited': 'معدّلة',
      'chatDeleted': 'حُذفت الرسالة',
      'chatTyping': 'يكتب…',
      'chatTypingLabel': '{name} يكتب الآن',
      'chatReadOnly': 'انتهى اشتراكك. يمكنك قراءة هذه المحادثة، لكن لا يمكنك إرسال رسائل.',
      'chatReadOnlyGeneric': 'هذه المحادثة للقراءة فقط.',
      'chatIncludedIn': 'المحادثة متاحة ضمن {plans}.',
      'chatNotOffered': 'المحادثة ليست ضمن خطط {name}.',
      'chatNoAccess': 'لم يعد بإمكانك الوصول إلى هذه المحادثة.',
      'chatOpen': 'محادثة',
      'chatOpenHint': 'يفتح محادثتك مع {name}',
      'chatViewPast': 'عرض المحادثة السابقة',
      'chatOlderError': 'تعذّر تحميل الرسائل الأقدم.',
      'chatLoadingOlder': 'جارٍ تحميل الرسائل الأقدم',
      'chatEdit': 'تعديل',
      'chatDelete': 'حذف',
      'chatEditTitle': 'تعديل الرسالة',
      'chatDeleteTitle': 'حذف هذه الرسالة؟',
      'chatDeleteBody': 'ستُحذف لديكما معًا. لا يمكن التراجع عن ذلك.',
      'chatEditExpired': 'لم يعد بالإمكان تعديل هذه الرسالة.',
      'chatActionFailed': 'لم ينجح ذلك. حاول مجددًا.',
      'chatActionOffline': 'أنت غير متصل. حاول مجددًا عند عودة الاتصال.',
      'chatMessageOptions': 'خيارات الرسالة',
      'chatSubscriberFallback': 'مشترك',
      // Expert signals tab (R6c)
      'expertTabProfile': 'الملف',
      'expertTabSignals': 'الإشارات',
      'expertSignalsTitle': 'إشارات الخبير الخاصة',
      'expertSignalsSubtitle': 'من إعداد {name}، وليست من نموذج الذكاء الاصطناعي.',
      'expertSignalsLocked': 'الإشارات لمشتركي {plans}.',
      'expertSignalsNoPlan': 'لا تتضمّن أي خطة من خطط {name} الإشارات.',
      'expertSignalsSeePlans': 'عرض الخطط',
      'expertSignalsEmptyTitle': 'لا توجد إشارات بعد',
      'expertSignalsEmptyBody': 'لم يشارك {name} أي إشارات بعد.',
      'expertSignalsError': 'تعذّر تحميل الإشارات.',
      'expertSignalsOffline': 'تظهر الإشارات عند عودة الاتصال.',
      'expertSignalsMoreError': 'تعذّر تحميل المزيد من الإشارات.',
      'signalStrength': 'القوة',
      'signalStrengthLabel': 'القوة: {level}',
      'strengthWeak': 'ضعيفة',
      'strengthModerate': 'متوسطة',
      'strengthStrong': 'قوية',
      'expertSignalPrice': 'السعر {price}',
      'expertSignalEntry': 'الدخول',
      'expertSignalStop': 'وقف الخسارة',
      'expertSignalTarget': 'الهدف {n}',
      'expertSignalClose': 'إغلاق {pct}%',
      'expertSignalRisk': 'المخاطرة',
      'expertSignalRiskPct': '{pct}% من الحساب',
      // Expert dashboard (R6c)
      'expertDashboard': 'لوحة الخبير',
      'expertDashboardSubtitle': 'الرسائل والمشتركون والخطط',
      'expertDashboardNew1': 'رسالة جديدة واحدة',
      'expertDashboardNewMany': 'رسائل جديدة: {count}',
      'dashSubscribers': 'المشتركون',
      'dashNewMessages': 'رسائل جديدة',
      'dashPlans': 'الخطط',
      'dashPlansCount1': 'خطة واحدة',
      'dashPlansCountMany': 'الخطط: {count}',
      'dashMessages': 'الرسائل',
      'dashViewAll': 'عرض الكل',
      'dashNoMessages': 'لا توجد رسائل بعد',
      'dashNoMessagesBody': 'عندما يراسلك مشترك، تظهر المحادثة هنا.',
      'dashMessagesError': 'تعذّر تحميل الرسائل.',
      'dashUnread': 'غير مقروءة: {count}',
      'dashYou': 'أنت: {text}',
      'dashYourPlans': 'خططك',
      'dashPlanActive': 'مفعّلة',
      'dashPlanPaused': 'متوقفة',
      'dashPlanTrial': '{count} أيام مجانًا',
      'dashNoPlans': 'ليس لديك خطط بعد.',
      'dashPlansError': 'تعذّر تحميل خططك.',
      'dashEditOnWeb': 'عدّل ملفك وخططك على الويب',
      'dashEditOnWebHint': 'يفتح استوديو الخبير في متصفحك',
      'dashLinkFailed': 'تعذّر فتح الصفحة. حاول مجددًا.',
      'dashSeeAsTraders': 'شاهد صفحتك كما يراها المتداولون',
      'dashProfileError': 'تعذّر تحميل ملفك كخبير.',
      'dashNoProfile': 'ليس لديك ملف خبير بعد. أنشئه على الويب.',
      'dashOfflineSection': 'أنت غير متصل. يظهر هذا عند عودة الاتصال.',
      // توقّع النموذج على رسم الأداة (H1)
      'forecastToggle': 'التوقّع',
      'forecastToggleLoading': 'التوقّع، قيد التحميل',
      'forecastLabel': 'توقّع النموذج · {probability} · {direction}',
      'forecastLikelihoodHigh': 'مرتفع',
      'forecastLikelihoodModerate': 'متوسط',
      'forecastLikelihoodLow': 'منخفض',
      'forecastDetail': 'المستوى المتوقّع {price} بحلول {time}، خلال الشموع القادمة ({count}). الاحتمال {likelihood} ({probability}) حسب النموذج.',
      'forecastChartLabel': 'توقّع النموذج: {direction}، احتمال {likelihood} ({probability}). المستوى المتوقّع {price} بحلول {time}.',
      'forecastReadout': 'توقّع النموذج',
      'forecastExpected': 'المتوقّع',
      'forecastRange': 'النطاق',
      'forecastOutdated': 'قديم',
      'forecastOutdatedBody': 'انتهت صلاحية هذا التوقّع، لذلك لم يعد مرسومًا.',
      'forecastRefresh': 'تحديث التوقّع',
      'forecastNone': 'لا يوجد توقّع الآن',
      'forecastNoneBody': 'لا ترى استراتيجيتك فرصة واضحة الآن. وهذه إجابة صحيحة.',
      'forecastTimeframeBody': 'غير متاح لهذا الإطار. التوقّعات متاحة على {timeframes}.',
      'forecastListSeparator': '، ',
      'forecastFollows': 'يتبع إشارة استراتيجيتك على {basis}، باحتمال أقل على {timeframe}.',
      'forecastError': 'تعذّر تحميل التوقّع.',
      'forecastOffline': 'أنت غير متصل، لذلك التوقّع مخفي. سيعود عند عودة الاتصال.',
      // ربط تيليغرام وإذن الإشعارات (H4b)
      'telegramNotConnected': 'غير مربوط',
      'telegramConnectFirst': 'اربط تيليغرام أولًا لتشغيل هذه القناة.',
      'telegramConnected': 'مربوط',
      'telegramConnectedAs': 'مربوط بالحساب {handle}',
      'telegramConnect': 'ربط تيليغرام',
      'telegramDisconnect': 'فك الربط',
      'telegramDisconnectLabel': 'فك ربط تيليغرام',
      'telegramDisconnectedSnack': 'تم فك ربط تيليغرام',
      'telegramConnectedSnack': 'تم ربط تيليغرام',
      'telegramOffline': 'أنت غير متصل، لذلك لم يُرسل شيء. حاول مجددًا عند عودة الاتصال.',
      'telegramStatusError': 'تعذّر التحقق من ربط تيليغرام.',
      'telegramStatusLoading': 'جارٍ التحقق من ربط تيليغرام',
      'telegramSheetIntro': 'افتح البوت في تيليغرام واضغط «ابدأ» (Start). هذا يربط تيليغرام بهذا الحساب لتصلك الإشعارات هناك.',
      'telegramStepBot': '1. افتح البوت في تيليغرام',
      'telegramStepCode': '2. اضغط «ابدأ» (Start)، أو أرسل له هذه الرسالة',
      'telegramStepCheck': '3. عُد إلى هنا وتحقّق من الربط',
      'telegramBotLabel': 'بوت تيليغرام {name}',
      'telegramCodeLabel': 'الرمز لمرة واحدة {code}',
      'telegramValidFor': 'صالح لمدة {time}',
      'telegramValidMinutes': 'صالح لنحو {minutes} دقيقة',
      'telegramValidUnderMinute': 'صالح لأقل من دقيقة',
      'telegramOneMinuteLeft': 'بقيت دقيقة واحدة لاستخدام الرمز',
      'telegramCopy': 'نسخ',
      'telegramCopied': 'تم النسخ',
      'telegramCopyCode': 'نسخ الرمز',
      'telegramCopyBot': 'نسخ اسم البوت',
      'telegramCodeCopied': 'تم نسخ الرمز',
      'telegramBotCopied': 'تم نسخ اسم البوت',
      'telegramCheck': 'التحقق من الربط',
      'telegramCodeExpired': 'انتهت صلاحية الرمز',
      'telegramCodeExpiredBody': 'لم يعد بالإمكان استخدام هذا الرمز. حاول مجددًا للحصول على رمز جديد.',
      'telegramNewCode': 'الحصول على رمز جديد',
      'telegramNotYet': 'لم يتم الربط بعد. أرسل الرمز إلى البوت، ثم تحقّق مجددًا.',
      'telegramFailed': 'حدث خطأ ما. حاول مجددًا.',
      'telegramGettingCode': 'جارٍ تجهيز الرمز',
      'telegramSheetNote': 'يمكنك فك الربط في أي وقت من تفضيلات الإشعارات.',
      'telegramOpen': 'افتح تيليغرام',
      'telegramOpenFailed': 'لم يُفتح تيليغرام. انسخ الرابط وافتحه على جهاز فيه تيليغرام، أو أرسل الرسالة أدناه إلى البوت.',
      'telegramDisconnectTitle': 'فصل تيليغرام؟',
      'telegramDisconnectBody': 'ستتوقف الإشعارات عن الوصول إلى تيليغرام. لإعادة الربط ستحتاج إلى رمز جديد.',
      'emailNotAvailable': 'البريد الإلكتروني غير متاح',
      'notifPrefsLoadError': 'تعذّر تحميل إعدادات الإشعارات.',
      'notifPrefsInboxNote': 'كل إشعار يظهر أيضًا في صندوق الإشعارات داخل التطبيق.',
      'pushNotAllowed': 'غير مسموح على هذا الهاتف',
      'pushSettingsHint': 'لاستخدام الإشعارات الفورية، اسمح بإشعارات هذا التطبيق من إعدادات هاتفك.',
      'pushWhyTitle': 'لماذا نطلب الإذن',
      'pushWhyBody': 'سيطلب هاتفك السماح بالإشعارات. عند السماح بها يمكن لهذا الهاتف أن يعرض:',
      'pushWhyAlerts': 'تنبيهات السعر عند الوصول إلى المستوى',
      'pushWhyOpportunities': 'الفرص الجديدة من استراتيجيتك',
      'pushWhyControl': 'تختار الأنواع من هنا ويمكنك إيقاف الإشعارات الفورية في أي وقت.',
      'pushWhyNote': 'قد تتأخر الإشعارات أو لا تصل، لذلك راجع التطبيق لمعرفة الأحدث.',
      'pushWhyContinue': 'متابعة',
      'pushWhyNotNow': 'ليس الآن',
      'pushTurnedOn': 'الإشعارات الفورية مفعّلة',
      'aiSetupsTitle': 'فرص الذكاء الاصطناعي · {symbol} · {timeframe}',
      'aiGoldName': 'الذهب',
      'aiFollowGold': 'أعلمني بفرص الذهب الجديدة',
      'aiFollowSymbol': 'أعلمني بفرص {symbol} الجديدة',
      'aiFollowHint': 'تابع لتصلك الفرص الجديدة عندما يجد الذكاء الاصطناعي واحدة.',
      'aiFollowOffline': 'المتابعة تحتاج إلى اتصال.',
      'aiFollowFailed': 'تعذّر تغيير ذلك. حاول مجددًا.',
      'aiFollowError': 'تعذّر تحميل إعداد المتابعة.',
      'aiSetupsEmpty': 'يفحص الذكاء الاصطناعي {name} كل 15 دقيقة أثناء فتح السوق. الفرص نادرة، وسيصلك إشعار عند ظهور واحدة.',
      'aiSetupsLoadError': 'تعذّر تحميل فرص الذكاء الاصطناعي.',
      'aiSetupsEmptyClosed': 'السوق مغلق. سيعود الذكاء الاصطناعي لفحص {name} عند افتتاحه، {day} {time}.',
      'aiSetupsEmptyClosedUnknown': 'السوق مغلق. سيعود الذكاء الاصطناعي لفحص {name} عند افتتاحه.',
      'aiSetupsCurrentTitle': 'الفرصة الحالية',
      'aiStateDeveloping': 'قيد التكوين',
      'aiStateArmed': 'جاهزة',
      'aiStateActive': 'نشطة',
      'aiStateClosed': 'مغلقة',
      'aiStateExpired': 'منتهية',
      'aiStateInvalidated': 'ملغاة',
      'aiLate': 'إشعار متأخر: ربما تحرّك السعر منذ ذلك الحين.',
      'aiPastTitle': 'الفرص السابقة',
      'aiSummarySetups': 'الفرص: {count}',
      'aiSummarySetupOne': 'الفرص: 1',
      'aiSummaryTarget': 'بلغت الهدف: {count}',
      'aiSummaryStop': 'بلغت الوقف: {count}',
      'aiSummaryExpired': 'انتهت: {count}',
      'aiPastNote': 'نتائج سابقة فقط، وليست وعدًا بنتائج مستقبلية.',
      'aiSmallSample': 'عيّنة صغيرة',
      'aiPastEmpty': 'لا توجد فرص سابقة بعد.',
      'aiPastError': 'تعذّر تحميل الفرص السابقة.',
      'aiPastMore': 'عرض المزيد',
      'aiPastMoreError': 'تعذّر تحميل المزيد من الفرص.',
      'aiOutcomeTarget': 'بلغت الهدف',
      'aiOutcomeStop': 'بلغت الوقف',
      'aiOutcomeExpired': 'انتهت',
      'aiOutcomeOpen': 'مفتوحة',
      'aiRPlus': 'زائد {value} R',
      'aiRMinus': 'ناقص {value} R',
      'aiSetupBadge': 'فرصة ذكاء اصطناعي',
      'aiSetupHomeBadge': 'فرصة ذكاء اصطناعي · {direction}',
      'aiSetupOpenHint': 'يفتح تفاصيل الفرصة',
      'aiConfidenceTitle': 'الثقة',
      'aiConfidenceHigh': 'احتمال مرتفع',
      'aiConfidenceModerate': 'احتمال متوسط',
      'aiConfidenceLow': 'احتمال منخفض',
      'aiConfidenceNote': 'احتمال وليس وعدًا: قد يبلغ السعر الوقف أولًا.',
      'aiGrade': 'الدرجة {grade}',
      'aiGradeNote': 'A هي أفضل درجة.',
      'aiReasonsTitle': 'الأسباب',
      'aiExplanationTitle': 'الشرح',
      'aiExplanationLoading': 'جارٍ تحميل الشرح…',
      'aiSizeLots': 'اللوتات',
      'aiSizeRisk': 'المخاطرة عند الوقف',
      'aiSizeMargin': 'الهامش المطلوب',
      'aiSizeNotFeasible': 'هذا الحجم غير ممكن مع حسابك.',
      'aiSizeNeedsProfile': 'حدّد رأس مالك في الإعدادات لحساب حجم هذه الصفقة.',
      'aiSizeUnavailable': 'الحجم غير متاح لهذه الفرصة.',
      'aiSizeLoading': 'جارٍ الحساب لحسابك…',
      'aiSizeError': 'تعذّر تحميل الحجم.',
      'aiSetupPublished': 'نُشرت {time}',
      'aiSetupResolved': 'انتهت {time}',
      'aiOutcomeTitle': 'النتيجة',
      'aiResultR': 'المحصّلة',
      'aiSetupNotFound': 'لم يتم العثور على هذه الفرصة.',
      'aiSetupError': 'تعذّر تحميل هذه الفرصة.',
      'aiSetupEndedNote': 'انتهت هذه الفرصة. تفاصيلها محفوظة للاطلاع فقط.',
      'aiSetupMadeBy': 'وجدها الذكاء الاصطناعي في المنصّة. تحليل فقط: التطبيق لا يفتح صفقات.',
      'aiHeaderSubtitle': 'فرص الذكاء الاصطناعي · {timeframe}',
      'aiCurrentEmptyNotFollowing': 'لا توجد فرصة حالية. تصل الفرص الجديدة فقط لمن يتابع {name}.',
      'aiValidFor': 'صالحة لمدة {time}',
      'aiValidUnderMinute': 'صالحة لأقل من دقيقة',
      'aiDurDays': '{count} ي',
      'aiDurHours': '{count} س',
      'aiDurMinutes': '{count} د',
      'aiViewSetup': 'عرض الفرصة',
      'aiPerformanceTitle': 'أداء الذكاء الاصطناعي',
      'aiStatSetups': 'الفرص',
      'aiStatTarget': 'بلغت الهدف',
      'aiStatStop': 'بلغت الوقف',
      'aiStatAvgR': 'متوسط R',
      'aiStatAvgRSpoken': 'متوسط R، {value}',
      'aiPastSetupSpoken': 'فرصة سابقة',
      'aiSetupOpened': 'فُتحت {time}',
      'aiSetupClosed': 'أُغلقت {time}',
      'aiUnavailableTitle': 'فرص الذكاء الاصطناعي غير متاحة',
      'aiUnavailableBody': 'تظهر هنا فرص الذهب التي يجدها الذكاء الاصطناعي في المنصّة عند اتصال الخدمة.',
      'aiInsightsTitle': 'تحليلات الذكاء الاصطناعي',
      'aiInsightsOpen': 'فتح تحليلات الذكاء الاصطناعي',
      'aiInsightsIntro': 'يلي نشره محرّك الذكاء الاصطناعي بالمنصّة. تحليل بس: المنصّة ما بتفتح صفقات.',
      'typicalRangeTitle': 'النطاق المعتاد لليوم',
      'typicalRangeWindow': 'يوم تداول نيويورك، 02:00–16:45',
      'typicalRangeMove': 'حجم الحركة المعتاد',
      'typicalRangeMoveHint': 'حجم نطاق اليوم، مش اتجاهه',
      'typicalRangePct': 'النطاق المعتاد % (p20–p80)',
      'typicalRangeUsd': 'النطاق المعتاد بالدولار (p20–p80)',
      'typicalRangeMedian': 'الوسيط {value}',
      'typicalRangeNote': 'النطاق المعتاد هو المكان يلي وقع فيه مدى اليوم (من الأعلى للأدنى) بحوالي 60% من الأيام الماضية. مش هدف، ومش أعلى أو أدنى متوقع. وصف النشاط وصف بس: بدون اتجاه وبدون صفقة.',
      'typicalRangePending': 'لسّا ما انتشر ليوم {day}',
      'typicalRangeBeforeWindow': 'يوم تداول نيويورك بيبلّش الساعة 02:00 بتوقيت نيويورك.',
      'typicalRangeWeekend': 'ما في يوم تداول اليوم (عطلة).',
      'typicalRangeNotReceived': 'محرّك الذكاء الاصطناعي لسّا ما نشر نطاق اليوم.',
      'typicalRangeNoInstrument': 'هالأداة لسّا مش موجودة عالخادم.',
      'ruleSetupsTitle': 'Setups مبنية على قواعد',
      'ruleSetupsNote': 'Setups بيقترحها محرّك الذكاء الاصطناعي من قواعده. النسخة الأولى ما فيها نموذج مدرّب وقواعدها مش متحقّق منها بعد التكاليف، فما منعرض احتمال ولا تقييم ولا نسبة نجاح.',
      'ruleSetupsEmpty': 'لسّا ما في setups منشورة.',
      'setupBuy': 'شراء',
      'setupSell': 'بيع',
      'outcomeOpen': 'مفتوح',
      'outcomeTp': 'وصل للهدف',
      'outcomeSl': 'وصل للوقف',
      'outcomeExpired': 'انتهى',
      'triadTitle': 'إشارات TRIAD',
      'triadOpen': 'مفتوحة هلّق',
      'triadClosed': 'مسكّرة مؤخرًا',
      'triadEmpty': 'لسّا ما في إشارات TRIAD.',
      'triadSignalled': 'إشارة',
      'triadOpened': 'صفقة مفتوحة',
      'triadSkipped': 'متجاوزة',
      'triadExpired': 'انتهت بدون صفقة',
      'triadClosedState': 'مسكّرة',
      'triadRef': 'السعر المرجعي {price}',
      'triadEntry': 'الدخول {price}',
      'triadStopDist': 'مسافة الوقف {value}',
      'triadExit': 'الخروج: {reason}',
      'triadR': '{value} R',
      'exitSl': 'الوقف',
      'exitTp': 'الهدف',
      'exitTime': 'الوقت',
      'exitManual': 'يدوي',
      'aiSectionError': 'ما قدرنا نحمّل هالقسم.',
      // R2: أخطاء الـ API (api_error_text.dart)
      'apiErrOffline': 'أنت غير متصل. تحقّق من الاتصال وحاول مرة أخرى.',
      'apiErrTimeout': 'استغرق الطلب وقتًا طويلًا. حاول مرة أخرى.',
      'apiErrRateLimited': 'طلبات كثيرة. انتظر قليلًا ثم حاول مرة أخرى.',
      'apiErrRateLimitedIn': 'طلبات كثيرة. حاول مرة أخرى بعد {seconds} ث.',
      'apiErrGeneric': 'حدث خطأ. حاول مرة أخرى.',
      'apiErrInvalidCode': 'الرمز غير صحيح أو انتهت صلاحيته.',
      'apiErrPhoneTaken': 'هذا الرقم موثّق مسبقًا في حساب آخر.',
      'apiErrInvalidPhone': 'لا يمكن الوصول إلى هذا الرقم عبر واتساب. تحقّق منه وحاول مرة أخرى.',
      'apiErrOtpResendWait': 'انتظر قليلًا قبل طلب رمز جديد.',
      'apiErrOtpTooMany': 'طلبت رموزًا كثيرة لهذا الرقم. حاول لاحقًا.',
      'apiErrBusy': 'الخدمة مشغولة الآن. حاول بعد قليل.',
      'apiErrServiceUnavailable': 'هذه الخدمة غير متاحة الآن. حاول لاحقًا.',
      'apiErrImageTooLarge': 'الصورة كبيرة جدًا. الحد الأقصى 5 ميغابايت.',
      'apiErrUnsupportedImage': 'استخدم صورة PNG أو JPEG أو WebP.',
      'apiErrImageTooSmall': 'الصورة صغيرة جدًا ولا يمكن قراءتها.',
      'apiErrInvalidImage': 'تعذّرت قراءة هذا الملف كصورة.',
      'apiErrNotAChart': 'لا تبدو هذه الصورة رسمًا بيانيًا للأسعار.',
      'apiErrBlocked': 'لا يمكن الرد على هذا الطلب. جرّب صياغته بشكل آخر.',
      'apiErrCouldNotAnalyse': 'تعذّر تحليل الصورة. جرّب صورة أخرى.',
      'apiErrQuotaExceeded': 'استخدمت الحد المتاح لليوم. يتجدد غدًا.',
      'apiErrRephrase': 'لم نحصل على جواب هذه المرة. جرّب صياغة السؤال بشكل آخر.',
      // R3: الدخول على الخادم الحقيقي
      'authErrWrongCredentials': 'البريد الإلكتروني أو كلمة المرور غير صحيحة.',
      'authErrEmailTaken': 'يوجد حساب بهذا البريد الإلكتروني. سجّل الدخول بدلًا من ذلك.',
      'authErrInactive': 'هذا الحساب معطّل.',
      'authErrTooManyAttempts': 'محاولات دخول كثيرة. حاول مرة أخرى بعد {wait}.',
      'authErrTooManyAttemptsLater': 'محاولات دخول كثيرة. انتظر بضع دقائق ثم حاول مرة أخرى.',
      'authWaitSeconds': '{n} ث',
      'authWaitMinutes': '{n} د',
      'authErrCheckDetails': 'تحقّق من البيانات وحاول مرة أخرى.',
      'authErrCurrentPassword': 'كلمة المرور الحالية غير صحيحة.',
      'authErrWeakPassword': 'اختر كلمة مرور أقوى: من 8 إلى 128 حرفًا، فيها حرف ورقم.',
      'phoneLabel': 'رقم واتساب (اختياري)',
      'phoneHelper': 'مع رمز الدولة، مثل ‎+963 944 123 456‎',
      'phoneInvalid': 'أدخل الرقم مع رمز الدولة، مثل ‎+963944123456‎.',
      'otpSkip': 'تخطَّ الآن',
      'otpSending': 'جارٍ إرسال الرمز عبر واتساب…',
      'otpNotSent': 'لم يُرسَل الرمز.',
      'otpSkipNote': 'يمكنك التحقق منه لاحقًا من كلمة المرور والأمان.',
      'whatsappTitle': 'رقم واتساب',
      'whatsappIntro': 'اختياري. الرقم الموثّق يتيح للتطبيق إرسال الرموز إليك عبر واتساب.',
      'whatsappNotAdded': 'غير مضاف',
      'whatsappVerified': 'موثّق',
      'whatsappAdd': 'إضافة رقم',
      'whatsappChange': 'تغيير الرقم',
      'whatsappRemove': 'إزالة الرقم',
      'whatsappRemoveTitle': 'إزالة رقم واتساب هذا؟',
      'whatsappRemoveBody': 'يمكنك إضافة رقم مرة أخرى في أي وقت.',
      'whatsappRemoved': 'تمت إزالة رقم واتساب.',
      'whatsappSendCode': 'إرسال الرمز',
      'whatsappCouldNotRemove': 'تعذّرت إزالة الرقم. حاول مرة أخرى.',
      'passwordChangedLogInAgain': 'تم تحديث كلمة المرور. سجّل الدخول مجددًا بكلمة المرور الجديدة.',
      'emailCannotChange': 'لا يمكن تغيير البريد الإلكتروني من التطبيق.',
      // Coach simulator
      'coachTitle': 'المدرّب التدريبي',
      'coachOpen': 'افتح المدرّب التدريبي',
      'coachLinkHint': 'تداول على أزمات تاريخية حقيقية بحساب تجريبي وخود درجة',
      'coachIntro': 'عيد مواقف صعبة على الذهب شمعة بشمعة، بحساب تجريبي فيه 10,000 دولار. بتشوف الماضي بس، والدرجة بتقيّم إدارة المخاطرة والانضباط أكتر من الربح.',
      'coachOffTitle': 'المدرّب مش متاح هلق',
      'coachOffBody': 'رح يفتح أول ما تصير البيانات التاريخية عالسيرفر.',
      'coachYourSessions': 'جلساتك',
      'coachBeginner': 'مبتدئ',
      'coachIntermediate': 'متوسط',
      'coachAdvanced': 'متقدّم',
      'coachStart': 'ابدأ',
      'coachAccountLine': 'الحساب {balance} · رافعة 1:{leverage}',
      'coachStepTitle': 'خطوة الإعادة',
      'coachStepHint': 'كل "التالي" بيكشف شمعة وحدة من هالحجم. الأصغر أبطأ بس أقرب للتداول الحقيقي.',
      'coachStatusActive': 'شغّالة',
      'coachStatusAbandoned': 'متروكة',
      'coachNoScore': 'بلا درجة',
      'coachMore': 'المزيد',
      'coachFinish': 'أنهِ وقيّم',
      'coachFinishBody': 'الصفقات المفتوحة بتتسكّر على آخر سعر، وبعدين بتاخد درجتك وتقريرك.',
      'coachAbandon': 'اترك الجلسة',
      'coachAbandonBody': 'الجلسة بتنتهي بلا درجة.',
      'coachAbandonedTitle': 'الجلسة متروكة',
      'coachAbandonedBody': 'انتهت بلا درجة. ابدأ السيناريو من جديد من المدرّب.',
      'coachNoBars': 'ما في شموع لسّا',
      'coachProgress': 'التقدّم بالسيناريو',
      'coachNextEvent': 'الخبر الجاي: {title}',
      'coachForecast': 'التوقّع {value}',
      'coachPrevious': 'السابق {value}',
      'coachJump': 'روح لعنده',
      'coachBuy': 'شراء',
      'coachSell': 'بيع',
      'coachNext': 'التالي {step}',
      'coachEquity': 'الرصيد الحالي',
      'coachOpenPnl': 'الربح المفتوح',
      'coachReturn': 'العائد',
      'coachFreeMargin': 'الهامش الحر',
      'coachOpenPositions': 'الصفقات المفتوحة',
      'coachNoPositions': 'ما في صفقات مفتوحة. الانتظار كمان قرار.',
      'coachStopValue': 'الوقف {value}',
      'coachTargetValue': 'الهدف {value}',
      'coachRiskValue': 'المخاطرة {value}',
      'coachEditLevels': 'عدّل الوقف والهدف',
      'coachClose': 'سكّر',
      'coachPendingOrders': 'الأوامر المعلّقة',
      'coachClosedTrades': 'الصفقات المسكّرة ({count})',
      'coachExitStop': 'ضرب الوقف',
      'coachExitTarget': 'وصل الهدف',
      'coachExitStopOut': 'إغلاق قسري',
      'coachExitEnd': 'نهاية السيناريو',
      'coachExitManual': 'سكّرتها إنت',
      'coachMarket': 'سوق',
      'coachLimit': 'حد',
      'coachStopOrder': 'إيقاف',
      'coachLastPrice': 'آخر سعر {price}',
      'coachLots': 'الحجم (لوت)',
      'coachPrice': 'السعر',
      'coachStopLoss': 'وقف الخسارة',
      'coachTakeProfit': 'الهدف',
      'coachPlannedRisk': 'الخسارة عند الوقف {amount} ({pct}% من الحساب)',
      'coachNoStopWarning': 'بلا وقف خسارة: المخاطرة مفتوحة والدرجة بتنحد.',
      'coachWhy': 'ليش هالصفقة؟',
      'coachTagTrend': 'اتجاه',
      'coachTagLevel': 'مستوى',
      'coachTagNews': 'خبر',
      'coachTagPattern': 'نموذج',
      'coachTagGut': 'إحساس',
      'coachNote': 'ملاحظة (اختياري)',
      'coachPlaceBuy': 'نفّذ الشراء',
      'coachPlaceSell': 'نفّذ البيع',
      'coachWidenWarning': 'تبعيد الوقف لتهرب من الخسارة بينقّص من نقاط الانضباط.',
      'coachSave': 'احفظ',
      'coachErrMargin': 'الهامش الحر ما بيكفي لهالحجم.',
      'coachErrLots': 'تأكّد من الحجم (اللوت).',
      'coachErrPrice': 'تأكّد من سعر الأمر: شراء حد تحت السعر، وشراء إيقاف فوقه.',
      'coachErrStop': 'وقف الخسارة بالجهة الغلط من السعر.',
      'coachErrTarget': 'الهدف بالجهة الغلط من السعر.',
      'coachErrNotAvailable': 'بيانات هالسيناريو مش عالسيرفر لسّا.',
      'coachErrTooMany': 'أنهِ أو اترك وحدة من جلساتك المفتوحة أول.',
      'coachErrFinished': 'هالجلسة انتهت.',
      'coachScore': 'درجتك',
      'coachScoreSpoken': 'الدرجة {value} من 100',
      'coachOutOf100': 'من 100',
      'coachCapped': 'انحدّت عند {cap}: صفقة بلا وقف أو بمخاطرة فوق 2% بتحدّ الدرجة.',
      'coachAxes': 'التفصيل',
      'coachAxisRisk': 'إدارة المخاطرة',
      'coachAxisExecution': 'التنفيذ',
      'coachAxisDiscipline': 'الانضباط',
      'coachAxisOutcome': 'النتيجة',
      'coachReport': 'تقرير المدرّب',
      'coachReportByModel': 'كتبه نموذج الذكاء الاصطناعي من درجتك.',
      'coachReportByTemplate': 'مكتوب من درجتك (قالب).',
      'coachStrengths': 'شو مشي منيح',
      'coachMistakes': 'شو لازم تصلّح',
      'coachDrills': 'تمارين للمرة الجاية',
      'coachRules': 'كل القواعد',
      'coachHindsight': 'إعادة تدريبية للماضي، مش نصيحة: وقتها ما حدا كان بيعرف شو رح يصير.',
      'coachTryAgain': 'جرّب السيناريو مرة تانية',
      'coachEmptyTitle': 'ما في سيناريوهات هلق',
      'coachEmptyBody': 'السيناريوهات الجديدة بتطلع هون لما تجهز.',
      'coachPracticeLabel': 'حساب افتراضي · تدريب',
      'coachProfitSpoken': 'ربح {value}',
      'coachLossSpoken': 'خسارة {value}',
      'coachFlatSpoken': 'بلا ربح ولا خسارة',
      'coachNext10Spoken': 'التالي 10 شموع',
      'coachPositionSpoken': 'صفقة {id}، {side}، {lots} لوت على {price}، {pnl}',
      'coachOrderSpoken': 'أمر معلّق {id}، {side}، {type}، {lots} لوت على {price}',
      'coachTradeSpoken': 'صفقة {id}، {side}، {lots} لوت، من {entry} إلى {exit}، {reason}، {pnl}',
      'coachFinishedAt': 'انتهت {time}',
      'coachSkillPositionSizeNews': 'حجم الصفقة قبل الخبر',
      'coachSkillStopLoss': 'وقف الخسارة',
      'coachSkillPatience': 'الصبر',
      'coachSkillVolSizing': 'التحجيم بالتقلب',
      'coachSkillMargin': 'الهامش',
      'coachSkillDrawdown': 'تحمّل التراجع',
      'coachSkillChaseTrend': 'ملاحقة الترند',
      'coachSkillTrailStop': 'تحريك الوقف',
      'coachSkillTakeProfit': 'جني الأرباح',
      'coachSkillGaps': 'الفجوات السعرية',
      'coachSkillNewsStops': 'الوقف على الأخبار',
      'coachSkillNoRevenge': 'عدم الانتقام',
      'coachSkillTradeNews': 'التداول حول الأخبار',
      'coachSkillRewardRisk': 'نسبة العائد للمخاطرة',
      'coachSkillDiscipline': 'الانضباط',
      'coachSkillReversal': 'تغيّر الاتجاه',
      'coachSkillCutLosers': 'قطع الخاسر',
      'coachSkillLetWinners': 'ترك الرابح',
      'coachRuleStopCoverage': 'وقف الخسارة',
      'coachRuleRiskPerTrade': 'المخاطرة بالصفقة',
      'coachRuleDrawdown': 'أقصى تراجع',
      'coachRulePlannedRr': 'نسبة العائد للمخاطرة المخططة',
      'coachRuleExitEfficiency': 'كفاءة الخروج',
      'coachRulePayoff': 'حجم الربح مقابل الخسارة',
      'coachRuleEntryTiming': 'توقيت الدخول',
      'coachRuleStopWidened': 'عدم تبعيد الوقف',
      'coachRuleRevenge': 'التداول الانتقامي',
      'coachRuleOvertrading': 'الإفراط بالتداول',
      'coachRuleNews': 'المخاطرة قبل الأخبار',
      'coachRuleReturn': 'النتيجة',
      'subsWontRenew': 'لن يتجدّد',
      // R6e
      'postVisibilityRejected': 'خيار «للمشتركين فقط» لحسابات الخبراء. أطفئه لتنشر للجميع. نصّك محفوظ.',
      'subsRenews': 'يتجدّد في {date}',
      'subsEnds': 'ينتهي في {date}',
      'subsTrialEnds': 'تنتهي التجربة في {date}',
      'subsOverdueSince': 'الدفعة متأخرة منذ {date}',
      'subsEnded': 'انتهى في {date}',
      'subsSince': 'مشترك منذ {date}',
      'subsStatusActive': 'فعّال',
      'subsStatusTrialing': 'تجربة مجانية',
      'subsStatusPastDue': 'دفعة متأخرة',
      'subsStatusCanceled': 'ملغى',
      'subsStatusExpired': 'منتهي',
      'subsFilterAll': 'الكل',
      'subsEmptyActive': 'لا يوجد مشتركون فعّالون',
      'subsEmptyTrialing': 'لا أحد في تجربة مجانية',
      'subsEmptyPastDue': 'لا توجد دفعات متأخرة',
      'subsEmptyCanceled': 'لا توجد اشتراكات ملغاة',
      'subsEmptyExpired': 'لا توجد اشتراكات منتهية',
      'subsEmptyAll': 'لا يوجد مشتركون بعد',
      'subsEmptyAllBody': 'عندما يشترك المتداولون في خططك يظهرون هنا.',
      'subsEmptyFilterBody': 'جرّب فلترًا آخر.',
      'subsOfflineTitle': 'أنت غير متصل',
      'subsLoadError': 'تعذّر تحميل مشتركيك.',
      'subsLoading': 'جارٍ تحميل المشتركين',
      'subsForbiddenTitle': 'قائمة المشتركين لحسابات الخبراء',
      'subsForbiddenBody': 'هذا الحساب ليس حساب خبير الآن، لذلك لا توجد قائمة لعرضها.',
      'subsMoreFailed': 'تعذّر تحميل المزيد من المشتركين.',
      'subsPlanSpoken': 'الخطة {plan}',
      'subsOpenHint': 'يفتح القائمة',
      'telegramWaiting': 'بانتظار تيليغرام… الرمز صالح لمدة {time}',
      'telegramWaitingSpoken': 'بانتظار تيليغرام',
      'telegramLinkLabel': 'رابط البوت',
      'telegramCopyLink': 'نسخ الرابط',
      'telegramLinkCopied': 'تم نسخ الرابط',
      'notifSendTest': 'إرسال تجربة',
      'notifSendTestTelegram': 'إرسال رسالة تجريبية إلى تيليغرام',
      'notifSendTestEmail': 'إرسال بريد تجريبي',
      'notifTestSentTelegram': 'أُرسلت التجربة. تحقّق من تيليغرام.',
      'notifTestSentEmail': 'أُرسلت التجربة. تحقّق من بريدك.',
      'notifTestLinkFirst': 'اربط تيليغرام أولًا.',
      'notifTestUnavailable': 'لا يمكن الإرسال عبر هذه القناة الآن. حاول لاحقًا.',
      'notifTestFailed': 'تعذّر إرسال التجربة. حاول بعد قليل.',
      'notifTestWait': 'متاح مجددًا بعد 30 ثانية',
    },
  };

  String _v(String key) {
    return _values[locale.languageCode]?[key] ?? _values['en']![key] ?? key;
  }

  /// استبدال placeholders بالشكل {name} داخل نص مترجم (مثلاً
  /// fieldRequired: '{field} is required')
  String _f(String key, Map<String, String> args) {
    var result = _v(key);
    args.forEach((k, v) {
      result = result.replaceAll('{$k}', v);
    });
    return result;
  }

  // ── Getters ──────────────────────────────────────────────

  String get cancel => _v('cancel');
  String get trader => _v('trader');

  String get email => _v('email');
  String get password => _v('password');

  String get confirmPassword => _v('confirmPassword');

  String get verify => _v('verify');

  String get emailRequired => _v('emailRequired');
  String get enterValidEmail => _v('enterValidEmail');
  String get passwordRequired => _v('passwordRequired');
  String get passwordMinChars => _v('passwordMinChars');
  String get passwordNeedsNumber => _v('passwordNeedsNumber');
  String get passwordRequirementsHint => _v('passwordRequirementsHint');
  String get pleaseConfirmPassword => _v('pleaseConfirmPassword');
  String get passwordsDoNotMatch => _v('passwordsDoNotMatch');
  String get thisFieldRequired => _v('thisFieldRequired');
  String fieldRequired(String field) => _f('fieldRequired', {'field': field});



  String get mediumImpact => _v('mediumImpact');


  String get notificationPreferences => _v('notificationPreferences');
  String get chooseAlerts => _v('chooseAlerts');
  String get logOut => _v('logOut');
  String get confirmLogOut => _v('confirmLogOut');
  String get guestEmail => _v('guestEmail');
  String get language => _v('language');
  String get chooseAppLanguage => _v('chooseAppLanguage');
  String get english => _v('english');
  String get arabic => _v('arabic');

  String get passwordUpdatedSuccessfully => _v('passwordUpdatedSuccessfully');
  String get couldNotUpdatePassword => _v('couldNotUpdatePassword');
  String get changePassword => _v('changePassword');
  String get currentPassword => _v('currentPassword');
  String get newPassword => _v('newPassword');
  String get confirmNewPassword => _v('confirmNewPassword');
  String get updatePassword => _v('updatePassword');

  String get profileUpdatedSuccessfully => _v('profileUpdatedSuccessfully');
  String get couldNotSaveChanges => _v('couldNotSaveChanges');
  String get takeAPhoto => _v('takeAPhoto');
  String get chooseFromGallery => _v('chooseFromGallery');
  String get removeCurrentPhoto => _v('removeCurrentPhoto');
  String get displayName => _v('displayName');
  String get enterYourName => _v('enterYourName');
  String get enterYourEmail => _v('enterYourEmail');
  String get saveChanges => _v('saveChanges');
  String get name => _v('name');

  String get version => _v('version');
  String get legal => _v('legal');
  String get riskDisclosure => _v('riskDisclosure');

  String get frequentlyAskedQuestions => _v('frequentlyAskedQuestions');






  String get price => _v('price');
  String get confirm => _v('confirm');

  String get justNow => _v('justNow');

  String get commentAuthorYou => _v('commentAuthorYou');
  String minutesAgo(int minutes) => _f('minutesAgo', {'minutes': '$minutes'});
  String hoursAgo(int hours) => _f('hoursAgo', {'hours': '$hours'});
  String daysAgo(int days) => _f('daysAgo', {'days': '$days'});

  String get sentimentNeutral => _v('sentimentNeutral');


  String commentsCount(int count) => _f('commentsCount', {'count': '$count'});


  String get notifications => _v('notifications');


  String get pushNotifications => _v('pushNotifications');
  String get other => _v('other');

  // Membership (redesign 2026-10)
  String get memPricingTba => _v('memPricingTba');
  String get memNoPayment => _v('memNoPayment');
  String get memCtaHint => _v('memCtaHint');
  String get memEssentialName => _v('memEssentialName');
  String get memEssentialTagline => _v('memEssentialTagline');
  String get memEssentialAudience => _v('memEssentialAudience');
  String get memEssentialH1 => _v('memEssentialH1');
  String get memEssentialH2 => _v('memEssentialH2');
  String get memEssentialH3 => _v('memEssentialH3');
  String get memEssentialH4 => _v('memEssentialH4');
  String get memEssentialCta => _v('memEssentialCta');
  String get memProfessionalName => _v('memProfessionalName');
  String get memProfessionalTagline => _v('memProfessionalTagline');
  String get memProfessionalAudience => _v('memProfessionalAudience');
  String get memProfessionalH1 => _v('memProfessionalH1');
  String get memProfessionalH2 => _v('memProfessionalH2');
  String get memProfessionalH3 => _v('memProfessionalH3');
  String get memProfessionalH4 => _v('memProfessionalH4');
  String get memProfessionalCta => _v('memProfessionalCta');
  String get memEliteName => _v('memEliteName');
  String get memEliteTagline => _v('memEliteTagline');
  String get memEliteAudience => _v('memEliteAudience');
  String get memEliteH1 => _v('memEliteH1');
  String get memEliteH2 => _v('memEliteH2');
  String get memEliteH3 => _v('memEliteH3');
  String get memEliteH4 => _v('memEliteH4');
  String get memEliteCta => _v('memEliteCta');
  String get memFWorkspace => _v('memFWorkspace');
  String get memFInstruments => _v('memFInstruments');
  String get memFTimeframes => _v('memFTimeframes');
  String get memFAiAnalysis => _v('memFAiAnalysis');
  String get memFExplanations => _v('memFExplanations');
  String get memFTfAlignment => _v('memFTfAlignment');
  String get memFSignalFilters => _v('memFSignalFilters');
  String get memFWatchlist => _v('memFWatchlist');
  String get memFRiskTools => _v('memFRiskTools');
  String get memFAnalytics => _v('memFAnalytics');
  String get memFAlerts => _v('memFAlerts');
  String get memFAlertDelivery => _v('memFAlertDelivery');
  String get memFAssistant => _v('memFAssistant');
  String get memFResearchHistory => _v('memFResearchHistory');
  String get memFSavedWorkspaces => _v('memFSavedWorkspaces');
  String get memScopeGold => _v('memScopeGold');
  String get memScopeAllInstruments => _v('memScopeAllInstruments');
  String get memScopeTimeframes => _v('memScopeTimeframes');
  String get memScopeOneWorkspace => _v('memScopeOneWorkspace');
  String get memScopeMultipleWorkspaces => _v('memScopeMultipleWorkspaces');
  String get memIncluded => _v('memIncluded');
  String get memNotIncluded => _v('memNotIncluded');
  String get memGroupResearch => _v('memGroupResearch');
  String get memGroupPersonalisation => _v('memGroupPersonalisation');
  String get memGroupRiskReview => _v('memGroupRiskReview');
  String get memGroupAssistantWorkflow => _v('memGroupAssistantWorkflow');
  String get memStatusLegend => _v('memStatusLegend');
  String get memStatusAvailable => _v('memStatusAvailable');
  String get memStatusAvailableDesc => _v('memStatusAvailableDesc');
  String get memStatusDemo => _v('memStatusDemo');
  String get memStatusDemoDesc => _v('memStatusDemoDesc');
  String get memStatusBackend => _v('memStatusBackend');
  String get memStatusBackendDesc => _v('memStatusBackendDesc');
  String get memStatusPlanned => _v('memStatusPlanned');
  String get memStatusPlannedDesc => _v('memStatusPlannedDesc');
  String get memCompareEyebrow => _v('memCompareEyebrow');
  String get memComparePlan => _v('memComparePlan');
  String get memFaqEyebrow => _v('memFaqEyebrow');
  String get memFaqCostQ => _v('memFaqCostQ');
  String get memFaqCostA => _v('memFaqCostA');
  String get memFaqSubscribeQ => _v('memFaqSubscribeQ');
  String get memFaqSubscribeA => _v('memFaqSubscribeA');
  String get memFaqDemoQ => _v('memFaqDemoQ');
  String get memFaqDemoA => _v('memFaqDemoA');
  String get memFaqLimitQ => _v('memFaqLimitQ');
  String get memFaqLimitA => _v('memFaqLimitA');
  String get memFaqRiskQ => _v('memFaqRiskQ');
  String get memFaqRiskA => _v('memFaqRiskA');
  String get memSheetTitle => _v('memSheetTitle');
  String get memSheetSelectedPlan => _v('memSheetSelectedPlan');
  String get memActivationTitle => _v('memActivationTitle');
  String get memActivationBody => _v('memActivationBody');
  String get memClose => _v('memClose');
  String get memCurrentPlan => _v('memCurrentPlan');

  // Markets (redesign 2026-10)
  String get selected => _v('selected');

  /// الاسم الكامل للأداة ("Euro / US Dollar") - الرمز نفسه لو ما إلها ترجمة
  String instrumentName(String symbol) {
    final key = 'instrument${symbol.replaceAll('/', '')}';
    return _values[locale.languageCode]?[key] ?? _values['en']?[key] ?? symbol;
  }

  // Shell + Profile (redesign 2026-10)
  String get backToHome => _v('backToHome');
  String get navHome => _v('navHome');
  String get navSignals => _v('navSignals');
  String get navAssistant => _v('navAssistant');
  String get navCommunity => _v('navCommunity');
  String get navProfile => _v('navProfile');
  String get preferences => _v('preferences');
  String get roleTrader => _v('roleTrader');
  String get roleAnalyst => _v('roleAnalyst');
  String get roleExpert => _v('roleExpert');
  String get roleAdmin => _v('roleAdmin');
  String get toolExperts => _v('toolExperts');
  String get toolPlans => _v('toolPlans');
  String get toolPlansSubtitle => _v('toolPlansSubtitle');
  String get appearanceSubtitle => _v('appearanceSubtitle');
  String get editProfileHint => _v('editProfileHint');
  String get loggingOut => _v('loggingOut');
  String get offlineBannerTitle => _v('offlineBannerTitle');
  String get offlineBannerBody => _v('offlineBannerBody');
  String get signalsEmptyTitle => _v('signalsEmptyTitle');
  String get signalsEmptyBody => _v('signalsEmptyBody');
  String get developer => _v('developer');
  String get simulateOffline => _v('simulateOffline');
  String get simulateOfflineSubtitle => _v('simulateOfflineSubtitle');

  // FX sessions (redesign 2026-10)
  String get sessionSydney => _v('sessionSydney');
  String get sessionTokyo => _v('sessionTokyo');
  String get sessionLondon => _v('sessionLondon');
  String get sessionNewYork => _v('sessionNewYork');
  String get sessionSummaryClosed => _v('sessionSummaryClosed');
  String get sessionSummaryBetween => _v('sessionSummaryBetween');
  String sessionSummaryOne(String name) => _f('sessionSummaryOne', {'name': name});
  String sessionSummaryOverlap(String names) => _f('sessionSummaryOverlap', {'names': names});
  String get directionLong => _v('directionLong');
  String get directionShort => _v('directionShort');
  String get directionNeutral => _v('directionNeutral');

  // Home + Market (redesign 2026-10, stage A)
  String get ohlcOpen => _v('ohlcOpen');
  String get ohlcHigh => _v('ohlcHigh');
  String get ohlcLow => _v('ohlcLow');
  String get ohlcClose => _v('ohlcClose');
  String get watchlist => _v('watchlist');
  String get noSetup => _v('noSetup');
  String modelReadLabel(String direction, String probability, String timeframe) => _f('modelReadLabel', {'direction': direction, 'probability': probability, 'timeframe': timeframe});
  String get noSetupLabel => _v('noSetupLabel');
  String get watchlistEmpty => _v('watchlistEmpty');
  String get watchlistEmptyBody => _v('watchlistEmptyBody');
  String get watchlistError => _v('watchlistError');
  String get openChartHint => _v('openChartHint');
  String notificationsUnread(String count) => _f('notificationsUnread', {'count': count});
  String get feedConnecting => _v('feedConnecting');
  String get feedReconnecting => _v('feedReconnecting');
  String get feedLive => _v('feedLive');
  String get feedDelayed => _v('feedDelayed');
  String get feedStale => _v('feedStale');
  String get feedMarketClosed => _v('feedMarketClosed');
  String get feedOffline => _v('feedOffline');
  String get feedError => _v('feedError');
  String lastUpdated(String time) => _f('lastUpdated', {'time': time});
  String get oldData => _v('oldData');
  String get marketOfflineNoCache => _v('marketOfflineNoCache');
  String get chartOfflineNoCache => _v('chartOfflineNoCache');
  String get marketRefreshOffline => _v('marketRefreshOffline');
  String get clearMarketCache => _v('clearMarketCache');
  String get clearMarketCacheSubtitle => _v('clearMarketCacheSubtitle');
  String get marketCacheCleared => _v('marketCacheCleared');
  String get marketCacheClearFailed => _v('marketCacheClearFailed');
  String get newsOfflineNoCache => _v('newsOfflineNoCache');
  String get newsRefreshOffline => _v('newsRefreshOffline');
  String get notificationsOfflineNoCache => _v('notificationsOfflineNoCache');
  String get notificationsRefreshOffline => _v('notificationsRefreshOffline');
  String get signalsRefreshOffline => _v('signalsRefreshOffline');
  String get commentsOffline => _v('commentsOffline');
  String get commentsOfflineAction => _v('commentsOfflineAction');
  String get alertsOfflineAction => _v('alertsOfflineAction');
  String get lowDataMode => _v('lowDataMode');
  String get lowDataModeSubtitle => _v('lowDataModeSubtitle');
  String get lowDataPillLabel => _v('lowDataPillLabel');
  String get lowDataSuggestTitle => _v('lowDataSuggestTitle');
  String get lowDataSuggestMobile => _v('lowDataSuggestMobile');
  String get lowDataSuggestSlow => _v('lowDataSuggestSlow');
  String get lowDataTurnOn => _v('lowDataTurnOn');
  String get lowDataNotNow => _v('lowDataNotNow');
  String get lowDataTurnedOn => _v('lowDataTurnedOn');
  String feedStatusLabel(String status) => _f('feedStatusLabel', {'status': status});
  String get feedSourceReal => _v('feedSourceReal');
  String marketOpensAt(String day, String time) => _f('marketOpensAt', {'day': day, 'time': time});
  String marketOpensSpoken(String day, String time) => _f('marketOpensSpoken', {'day': day, 'time': time});

  /// [weekday] = `DateTime.monday` (1) … `DateTime.sunday` (7)
  String weekdayName(int weekday) => _v('weekday$weekday');
  String get change24h => _v('change24h');
  String get chartCandles => _v('chartCandles');
  String get chartLine => _v('chartLine');
  String get chartArea => _v('chartArea');
  String get chartType => _v('chartType');
  String get timeframe => _v('timeframe');
  String get indicators => _v('indicators');
  String indicatorsCount(String count) => _f('indicatorsCount', {'count': count});
  String get indSma => _v('indSma');
  String get indSmaHint => _v('indSmaHint');
  String get indEma => _v('indEma');
  String get indEmaHint => _v('indEmaHint');
  String get indBollinger => _v('indBollinger');
  String get indBollingerHint => _v('indBollingerHint');
  String get indRsi => _v('indRsi');
  String get indRsiHint => _v('indRsiHint');
  String get indMacd => _v('indMacd');
  String get indMacdHint => _v('indMacdHint');
  String get indicatorsNote => _v('indicatorsNote');
  String get done => _v('done');
  String get chartEmpty => _v('chartEmpty');
  String get chartError => _v('chartError');
  String chartLabel(String symbol, String timeframe, String price, String change, String high, String low) =>
      _f('chartLabel', {'symbol': symbol, 'timeframe': timeframe, 'price': price, 'change': change, 'high': high, 'low': low});
  String get zoneEntry => _v('zoneEntry');
  String get zoneTarget => _v('zoneTarget');
  String get zoneStop => _v('zoneStop');
  String get modelRead => _v('modelRead');
  String get probabilityCaption => _v('probabilityCaption');
  String get riskRewardLabel => _v('riskRewardLabel');
  String timeframesAgree(String count, String total) => _f('timeframesAgree', {'count': count, 'total': total});
  String validUntil(String time) => _f('validUntil', {'time': time});
  String get noSetupTitle => _v('noSetupTitle');
  String get noSetupBody => _v('noSetupBody');
  String get signalDisclaimer => _v('signalDisclaimer');
  String showReadOnChart(String timeframe) => _f('showReadOnChart', {'timeframe': timeframe});
  String readNoSetup(String timeframe) => _f('readNoSetup', {'timeframe': timeframe});
  String get setAlert => _v('setAlert');
  String get priceAlert => _v('priceAlert');
  String get alertTargetLabel => _v('alertTargetLabel');
  String alertNow(String price) => _f('alertNow', {'price': price});
  String alertRisesTo(String price) => _f('alertRisesTo', {'price': price});
  String alertFallsTo(String price) => _f('alertFallsTo', {'price': price});
  String get alertNote => _v('alertNote');
  String get alertCreate => _v('alertCreate');
  String alertCreated(String symbol, String price) => _f('alertCreated', {'symbol': symbol, 'price': price});
  String get alertDelivery => _v('alertDelivery');
  String get alertErrorEmpty => _v('alertErrorEmpty');
  String get alertErrorInvalid => _v('alertErrorInvalid');
  String get alertErrorPositive => _v('alertErrorPositive');
  String get alertErrorCurrent => _v('alertErrorCurrent');
  String get alertCreateFailed => _v('alertCreateFailed');
  String get yourAlerts => _v('yourAlerts');
  String get alertActive => _v('alertActive');
  String get alertPaused => _v('alertPaused');
  String get alertTriggered => _v('alertTriggered');
  String get alertPause => _v('alertPause');
  String get alertResume => _v('alertResume');
  String get alertDelete => _v('alertDelete');
  String get alertDeleted => _v('alertDeleted');
  String get alertActionFailed => _v('alertActionFailed');
  String get undo => _v('undo');
  String alertRowRises(String price) => _f('alertRowRises', {'price': price});
  String alertRowFalls(String price) => _f('alertRowFalls', {'price': price});
  String alertRowMoves(String pct) => _f('alertRowMoves', {'pct': pct});
  String alertRowMovesWithin(String pct, String minutes) =>
      _f('alertRowMovesWithin', {'pct': pct, 'minutes': minutes});
  String get alertLimitReached => _v('alertLimitReached');
  String get alertRejected => _v('alertRejected');
  String get alertGone => _v('alertGone');
  String alertRowLabel(String rule, String state) => _f('alertRowLabel', {'rule': rule, 'state': state});
  // H4a
  String get alertExpired => _v('alertExpired');
  String alertTriggeredAt(String price) => _f('alertTriggeredAt', {'price': price});
  String alertUntil(String time) => _f('alertUntil', {'time': time});
  String get alertWaitsForCross => _v('alertWaitsForCross');
  String get alertSetAgain => _v('alertSetAgain');
  String get alertsActiveHeading => _v('alertsActiveHeading');
  String get alertsHistoryHeading => _v('alertsHistoryHeading');
  String get alertsNoActive => _v('alertsNoActive');
  String get alertExpiryLabel => _v('alertExpiryLabel');
  String get alertExpiryNone => _v('alertExpiryNone');
  String get alertExpiryDay => _v('alertExpiryDay');
  String get alertExpiryWeek => _v('alertExpiryWeek');
  String get alertExpiryMonth => _v('alertExpiryMonth');
  String get alertExpiryHint => _v('alertExpiryHint');
  String get alertsOffline => _v('alertsOffline');
  String get workspaceUndo => _v('workspaceUndo');
  String get workspaceRedo => _v('workspaceRedo');
  String get workspaceUndoLabel => _v('workspaceUndoLabel');
  String get workspaceRedoLabel => _v('workspaceRedoLabel');
  String get workspaceUndone => _v('workspaceUndone');
  String get workspaceRedone => _v('workspaceRedone');

  // Design system (redesign 2026-10)
  String get appName => _v('appName');
  String get appTagline => _v('appTagline');
  String get appearance => _v('appearance');
  String get themeLight => _v('themeLight');
  String get themeDark => _v('themeDark');
  String get themeSystem => _v('themeSystem');
  String get sourceLive => _v('sourceLive');
  String get sourceHistorical => _v('sourceHistorical');
  String get sourceModel => _v('sourceModel');
  String get sourceUser => _v('sourceUser');
  String get sourceDemo => _v('sourceDemo');
  String get sourceUnavailable => _v('sourceUnavailable');
  String get directionUp => _v('directionUp');
  String get directionDown => _v('directionDown');
  String get directionFlat => _v('directionFlat');
  String get tryAgain => _v('tryAgain');
  String get somethingWentWrong => _v('somethingWentWrong');
  String get loading => _v('loading');
  String get showPassword => _v('showPassword');
  String get hidePassword => _v('hidePassword');

  // Profile + Settings (redesign 2026-10, stage B)
  String get profilePlan => _v('profilePlan');
  String get passwordAndSecurity => _v('passwordAndSecurity');
  String get passwordAndSecuritySubtitle => _v('passwordAndSecuritySubtitle');
  String get settings => _v('settings');
  String get settingsSubtitle => _v('settingsSubtitle');
  String get helpAndAbout => _v('helpAndAbout');
  String get helpAndAboutSubtitle => _v('helpAndAboutSubtitle');
  String get save => _v('save');
  String get changePhoto => _v('changePhoto');
  String get discardChangesTitle => _v('discardChangesTitle');
  String get discardChangesBody => _v('discardChangesBody');
  String get discard => _v('discard');
  String get keepEditing => _v('keepEditing');
  String get changePasswordIntro => _v('changePasswordIntro');
  String get riskGroup => _v('riskGroup');
  String get riskLimits => _v('riskLimits');
  String get riskLimitsIntro => _v('riskLimitsIntro');
  String riskLimitsSummary(String capital, String perTrade, String daily) => _f('riskLimitsSummary', {'capital': capital, 'perTrade': perTrade, 'daily': daily});
  String riskLimitsSummaryNoCapital(String perTrade, String daily) => _f('riskLimitsSummaryNoCapital', {'perTrade': perTrade, 'daily': daily});
  String get riskCapitalLabel => _v('riskCapitalLabel');
  String get riskCapitalHelper => _v('riskCapitalHelper');
  String get riskPerTradeLabel => _v('riskPerTradeLabel');
  String get riskDailyLabel => _v('riskDailyLabel');
  String get riskErrCapital => _v('riskErrCapital');
  String riskErrRange(String min, String max) => _f('riskErrRange', {'min': min, 'max': max});
  String get riskErrDailyBelow => _v('riskErrDailyBelow');
  String get riskLimitsSaved => _v('riskLimitsSaved');
  String get notifChannels => _v('notifChannels');
  String get channelPush => _v('channelPush');
  String get channelPushHint => _v('channelPushHint');
  String get channelEmail => _v('channelEmail');
  String get channelEmailHint => _v('channelEmailHint');
  String get channelTelegram => _v('channelTelegram');
  String get kindPriceAlert => _v('kindPriceAlert');
  String get kindOpportunity => _v('kindOpportunity');
  String get kindSystem => _v('kindSystem');
  String get aboutShort => _v('aboutShort');
  String get neverTradesTitle => _v('neverTradesTitle');
  String get neverTradesBody => _v('neverTradesBody');
  String get faqModelReadQ => _v('faqModelReadQ');
  String get faqModelReadA => _v('faqModelReadA');
  String get faqSimulatedQ => _v('faqSimulatedQ');
  String get faqSimulatedA => _v('faqSimulatedA');
  String get faqAccuracyQ => _v('faqAccuracyQ');
  String get faqAccuracyA => _v('faqAccuracyA');
  String get faqStrategyQ => _v('faqStrategyQ');
  String get faqStrategyA => _v('faqStrategyA');
  String get thirdPartyNotices => _v('thirdPartyNotices');
  String get thirdPartyNoticesSubtitle => _v('thirdPartyNoticesSubtitle');
  String versionLine(String version, String build) => _f('versionLine', {'version': version, 'build': build});
  String get legalDataTitle => _v('legalDataTitle');
  String get legalUpdated => _v('legalUpdated');
  String get legalRiskIntro => _v('legalRiskIntro');
  String get legalRisk1Title => _v('legalRisk1Title');
  String get legalRisk1Body => _v('legalRisk1Body');
  String get legalRisk2Title => _v('legalRisk2Title');
  String get legalRisk2Body => _v('legalRisk2Body');
  String get legalRisk3Title => _v('legalRisk3Title');
  String get legalRisk3Body => _v('legalRisk3Body');
  String get legalRisk4Title => _v('legalRisk4Title');
  String get legalRisk4Body => _v('legalRisk4Body');
  String get legalRisk5Title => _v('legalRisk5Title');
  String get legalRisk5Body => _v('legalRisk5Body');
  String get legalRisk6Title => _v('legalRisk6Title');
  String get legalRisk6Body => _v('legalRisk6Body');
  String get legalDataIntro => _v('legalDataIntro');
  String get legalData1Title => _v('legalData1Title');
  String get legalData1Body => _v('legalData1Body');
  String get legalData2Title => _v('legalData2Title');
  String get legalData2Body => _v('legalData2Body');
  String get legalData3Title => _v('legalData3Title');
  String get legalData3Body => _v('legalData3Body');
  String get communityNews => _v('communityNews');
  String get expertsIntro => _v('expertsIntro');
  String get expertsEmpty => _v('expertsEmpty');
  String expertMarkets(String markets) => _f('expertMarkets', {'markets': markets});
  String get expertSubscribe => _v('expertSubscribe');
  String accuracyLine(String rate, String count, String days) => _f('accuracyLine', {'rate': rate, 'count': count, 'days': days});
  String accuracyNoResults(String days) => _f('accuracyNoResults', {'days': days});
  String get accuracyCaption => _v('accuracyCaption');
  String get accuracyError => _v('accuracyError');
  String get strategyIntro => _v('strategyIntro');
  String get strategyInstruments => _v('strategyInstruments');
  String get strategyTimeframes => _v('strategyTimeframes');
  String get strategyDirections => _v('strategyDirections');
  String get strategyMinProbability => _v('strategyMinProbability');
  String get strategyMinRiskReward => _v('strategyMinRiskReward');
  String get strategyAny => _v('strategyAny');
  String get strategyRiskFit => _v('strategyRiskFit');
  String get strategyRiskFitHint => _v('strategyRiskFitHint');
  String get strategyRiskFitNoCapital => _v('strategyRiskFitNoCapital');
  String get strategyPickOne => _v('strategyPickOne');
  String get strategyReset => _v('strategyReset');
  String get strategySaved => _v('strategySaved');
  String get strategySavedState => _v('strategySavedState');
  String get sizeTrade => _v('sizeTrade');
  String sizeFromRead(String timeframe) => _f('sizeFromRead', {'timeframe': timeframe});
  String get sizePosition => _v('sizePosition');
  String sizeUnits(String units, String currency) => _f('sizeUnits', {'units': units, 'currency': currency});
  String sizeOunces(String units) => _f('sizeOunces', {'units': units});
  String get sizeMoneyAtRisk => _v('sizeMoneyAtRisk');
  String get sizeStopDistance => _v('sizeStopDistance');
  String sizePips(String pips) => _f('sizePips', {'pips': pips});
  String get sizeReward => _v('sizeReward');
  String get sizeRiskLabel => _v('sizeRiskLabel');
  String get sizeTargetLabel => _v('sizeTargetLabel');
  String get sizeCapitalHint => _v('sizeCapitalHint');
  String get sizeIncomplete => _v('sizeIncomplete');
  String get sizeErrStopEqual => _v('sizeErrStopEqual');
  String get sizeErrTarget => _v('sizeErrTarget');
  String get sizeErrRisk => _v('sizeErrRisk');
  String get sizeNote => _v('sizeNote');
  String get limitWithin => _v('limitWithin');
  String get limitNear => _v('limitNear');
  String get limitBreach => _v('limitBreach');
  String limitDetail(String risk, String limit) => _f('limitDetail', {'risk': risk, 'limit': limit});

  // Auth, Assistant, Notifications, News (redesign 2026-10, stage C)
  String get welcomeBody => _v('welcomeBody');
  String get createAccountAction => _v('createAccountAction');
  String get logIn => _v('logIn');
  String get haveAccount => _v('haveAccount');
  String get noAccount => _v('noAccount');
  String get registerTitle => _v('registerTitle');
  String get fullName => _v('fullName');
  String get fullNameRequired => _v('fullNameRequired');
  String get fullNameTooLong => _v('fullNameTooLong');
  String get confirmPasswordLabel => _v('confirmPasswordLabel');
  String get passwordCheckLength => _v('passwordCheckLength');
  String get passwordCheckLetter => _v('passwordCheckLetter');
  String get passwordCheckNumber => _v('passwordCheckNumber');
  String get passwordMaxChars => _v('passwordMaxChars');
  String get passwordNeedsLetter => _v('passwordNeedsLetter');
  String get checkMet => _v('checkMet');
  String get checkNotMet => _v('checkNotMet');
  String get registerAdviceAck => _v('registerAdviceAck');
  String get registerAdviceRequired => _v('registerAdviceRequired');
  String get registerFailed => _v('registerFailed');
  String get loginTitle => _v('loginTitle');
  String get loginFailed => _v('loginFailed');
  String get otpTitle => _v('otpTitle');
  String get otpBody => _v('otpBody');
  String get otpLabel => _v('otpLabel');
  String get otpIncomplete => _v('otpIncomplete');
  String get otpVerify => _v('otpVerify');
  String otpResendIn(String time) => _f('otpResendIn', {'time': time});
  String get otpResend => _v('otpResend');
  String get otpResent => _v('otpResent');
  String get otpDoneTitle => _v('otpDoneTitle');
  String get otpDoneBody => _v('otpDoneBody');
  String get otpContinue => _v('otpContinue');
  String get notifInbox => _v('notifInbox');
  String notifInboxCount(String count) => _f('notifInboxCount', {'count': count});
  String get notifAlerts => _v('notifAlerts');
  String notifAlertsCount(String count) => _f('notifAlertsCount', {'count': count});
  String get filterAll => _v('filterAll');
  String get notifMarkAllRead => _v('notifMarkAllRead');
  String get notifMarkRead => _v('notifMarkRead');
  String get notifMarkUnread => _v('notifMarkUnread');
  String get notifDelete => _v('notifDelete');
  String get notifDeleted => _v('notifDeleted');
  String get notifShowMore => _v('notifShowMore');
  String get notifUnread => _v('notifUnread');
  String get notifActionFailed => _v('notifActionFailed');
  String get notifLoadError => _v('notifLoadError');
  String get notifEmptyTitle => _v('notifEmptyTitle');
  String get notifEmptyBody => _v('notifEmptyBody');
  String notifFilterEmpty(String kind) => _f('notifFilterEmpty', {'kind': kind});
  String get alertsEmptyTitle => _v('alertsEmptyTitle');
  String get alertsEmptyBody => _v('alertsEmptyBody');
  String get alertsHint => _v('alertsHint');
  String get moodTitle => _v('moodTitle');
  String get moodPositive => _v('moodPositive');
  String get moodNegative => _v('moodNegative');
  String get moodMixed => _v('moodMixed');
  String get moodNone => _v('moodNone');
  String moodCounts(String positive, String neutral, String negative) => _f('moodCounts', {'positive': positive, 'neutral': neutral, 'negative': negative});
  String get sentimentPositive => _v('sentimentPositive');
  String get sentimentNegative => _v('sentimentNegative');
  String sentimentLabel(String label) => _f('sentimentLabel', {'label': label});
  String get sentimentNote => _v('sentimentNote');
  String get newsEmpty => _v('newsEmpty');
  String get newsEmptyBody => _v('newsEmptyBody');
  String get newsLoadError => _v('newsLoadError');
  String get newsNotFound => _v('newsNotFound');
  String get comments => _v('comments');
  String commentsTitle(String count) => _f('commentsTitle', {'count': count});
  String get commentsEmpty => _v('commentsEmpty');
  String get commentsEmptyBody => _v('commentsEmptyBody');
  String get commentHint => _v('commentHint');
  String get commentSend => _v('commentSend');
  String get commentDelete => _v('commentDelete');
  String get commentDeleted => _v('commentDeleted');
  String get commentActionFailed => _v('commentActionFailed');
  String get newsOpenOriginal => _v('newsOpenOriginal');
  String get newsOpenOriginalHint => _v('newsOpenOriginalHint');
  String get newsOpenOriginalFailed => _v('newsOpenOriginalFailed');
  String get newsNoSummary => _v('newsNoSummary');
  String get readerBack => _v('readerBack');
  String get readerOpenInBrowser => _v('readerOpenInBrowser');
  String get readerOpenInBrowserHint => _v('readerOpenInBrowserHint');
  String get readerLoadingPage => _v('readerLoadingPage');
  String get readerErrorTitle => _v('readerErrorTitle');
  String get readerErrorBody => _v('readerErrorBody');
  String get newsShowMore => _v('newsShowMore');
  String get sentimentNotAnalysed => _v('sentimentNotAnalysed');
  String get commentsShowMore => _v('commentsShowMore');
  String get commentReply => _v('commentReply');
  String commentReplyTo(String name) => _f('commentReplyTo', {'name': name});
  String commentReplyingTo(String name) => _f('commentReplyingTo', {'name': name});
  String get commentEdit => _v('commentEdit');
  String get commentEditing => _v('commentEditing');
  String get commentSave => _v('commentSave');
  String get commentCancelReply => _v('commentCancelReply');
  String get commentCancelEdit => _v('commentCancelEdit');
  String get commentEdited => _v('commentEdited');
  String get commentHiddenNote => _v('commentHiddenNote');
  String get commentUpdated => _v('commentUpdated');
  String get commentForbidden => _v('commentForbidden');
  String get commentGone => _v('commentGone');
  String get commentRejected => _v('commentRejected');
  String get asstContext => _v('asstContext');
  String asstContextLabel(String value) => _f('asstContextLabel', {'value': value});
  String get asstContextHint => _v('asstContextHint');
  String get asstContextTitle => _v('asstContextTitle');
  String get asstContextBody => _v('asstContextBody');
  String get asstContextNone => _v('asstContextNone');
  String get asstContextNoneHint => _v('asstContextNoneHint');
  String asstEmptyTitle(String symbol) => _f('asstEmptyTitle', {'symbol': symbol});
  String get asstEmptyTitleGeneral => _v('asstEmptyTitleGeneral');
  String get asstEmptyBody => _v('asstEmptyBody');
  String get asstSessionNote => _v('asstSessionNote');
  String asstSuggestMoving(String symbol) => _f('asstSuggestMoving', {'symbol': symbol});
  String get asstSuggestMovingGeneral => _v('asstSuggestMovingGeneral');
  String get asstSuggestEvents => _v('asstSuggestEvents');
  String get asstSuggestNews => _v('asstSuggestNews');
  String get asstHint => _v('asstHint');
  String get asstSend => _v('asstSend');
  String get asstStop => _v('asstStop');
  String get asstAttach => _v('asstAttach');
  String get asstAttachTitle => _v('asstAttachTitle');
  String get asstAttachBody => _v('asstAttachBody');
  String get asstImageUnreadable => _v('asstImageUnreadable');
  String get asstChartImage => _v('asstChartImage');
  String get asstNewChat => _v('asstNewChat');
  String get asstWillClear => _v('asstWillClear');
  String get asstReplying => _v('asstReplying');
  String get asstFailed => _v('asstFailed');
  String get asstOffline => _v('asstOffline');
  String get asstAiName => _v('asstAiName');
  String asstMessageSpoken(String sender, String time, String text) => _f('asstMessageSpoken', {'sender': sender, 'time': time, 'text': text});
  String get asstSending => _v('asstSending');
  String get asstNotSent => _v('asstNotSent');
  String chatQuotaLeft(String remaining, String limit) => _f('chatQuotaLeft', {'remaining': remaining, 'limit': limit});
  String chatQuotaNone(String reset) => _f('chatQuotaNone', {'reset': reset});
  String chartQuotaLeft(String remaining, String limit) => _f('chartQuotaLeft', {'remaining': remaining, 'limit': limit});
  String chartQuotaNone(String reset) => _f('chartQuotaNone', {'reset': reset});
  String quotaResetsToday(String time) => _f('quotaResetsToday', {'time': time});
  String quotaResetsTomorrow(String time) => _f('quotaResetsTomorrow', {'time': time});
  String get chartLimitChat => _v('chartLimitChat');
  String get chatErrQuota => _v('chatErrQuota');
  String get chatErrInvalid => _v('chatErrInvalid');
  String get chatErrUnavailable => _v('chatErrUnavailable');
  String get chatErrBusy => _v('chatErrBusy');
  String chatErrBusyIn(String seconds) => _f('chatErrBusyIn', {'seconds': seconds});
  String get chatErrUnknownInstrument => _v('chatErrUnknownInstrument');
  String get chatErrTimeout => _v('chatErrTimeout');
  String get chatErrOffline => _v('chatErrOffline');
  String get chatErrStopped => _v('chatErrStopped');
  String get chartActionTitle => _v('chartActionTitle');
  String get chartActionBody => _v('chartActionBody');
  String get chartPreviewLabel => _v('chartPreviewLabel');
  String chartFileSize(String type, String size) => _f('chartFileSize', {'type': type, 'size': size});
  String chartFileSizeUnknownType(String size) => _f('chartFileSizeUnknownType', {'size': size});
  String get chartRemove => _v('chartRemove');
  String get chartAnalyzing => _v('chartAnalyzing');
  String get chartFailed => _v('chartFailed');
  String get chartOffline => _v('chartOffline');
  String get chartOrAsk => _v('chartOrAsk');
  String get chartErrQuota => _v('chartErrQuota');
  String get chartErrTooLarge => _v('chartErrTooLarge');
  String get chartErrWrongType => _v('chartErrWrongType');
  String get chartErrTooSmall => _v('chartErrTooSmall');
  String get chartErrTooManyPixels => _v('chartErrTooManyPixels');
  String get chartErrInvalid => _v('chartErrInvalid');
  String get chartErrNotChart => _v('chartErrNotChart');
  String get chartErrCouldNot => _v('chartErrCouldNot');
  String get chartErrBusy => _v('chartErrBusy');
  String chartErrBusyIn(String seconds) => _f('chartErrBusyIn', {'seconds': seconds});
  String get chartErrUnavailable => _v('chartErrUnavailable');
  String get chartErrTimeout => _v('chartErrTimeout');
  String get chartStored => _v('chartStored');
  String get chartResultTitle => _v('chartResultTitle');
  String get chartViewAnalysis => _v('chartViewAnalysis');
  String chartAnalysedAt(String time) => _f('chartAnalysedAt', {'time': time});
  String get chartActionWait => _v('chartActionWait');
  String get chartIdeaTitle => _v('chartIdeaTitle');
  String get chartTrend => _v('chartTrend');
  String get chartTrendRising => _v('chartTrendRising');
  String get chartTrendFalling => _v('chartTrendFalling');
  String get chartTrendSideways => _v('chartTrendSideways');
  String chartTrendStrength(String value) => _f('chartTrendStrength', {'value': value});
  String chartEntryZone(String low, String high) => _f('chartEntryZone', {'low': low, 'high': high});
  String chartConfidence(String value) => _f('chartConfidence', {'value': value});
  String get chartSummaryTitle => _v('chartSummaryTitle');
  String get chartKeyLevels => _v('chartKeyLevels');
  String get chartSupport => _v('chartSupport');
  String get chartResistance => _v('chartResistance');
  String chartLevelsEngine(String symbol, String timeframe) => _f('chartLevelsEngine', {'symbol': symbol, 'timeframe': timeframe});
  String get chartLevelsEngineLatest => _v('chartLevelsEngineLatest');
  String get chartLevelsReader => _v('chartLevelsReader');
  String chartLevelsReaderCandles(String count) => _f('chartLevelsReaderCandles', {'count': count});
  String get chartLevelsModel => _v('chartLevelsModel');
  String chartReaderSkipped(String reason) => _f('chartReaderSkipped', {'reason': reason});
  String get chartReaderUnavailable => _v('chartReaderUnavailable');
  String get chartReaderError => _v('chartReaderError');
  String get chartReaderNoPlot => _v('chartReaderNoPlot');
  String get chartReaderNoAxis => _v('chartReaderNoAxis');
  String get chartReaderNoLevels => _v('chartReaderNoLevels');
  String get chartPatternsTitle => _v('chartPatternsTitle');
  String get chartNotAdvice => _v('chartNotAdvice');
  String get chartPatternRange => _v('chartPatternRange');
  String get chartPatternDoubleTop => _v('chartPatternDoubleTop');
  String get chartPatternDoubleBottom => _v('chartPatternDoubleBottom');
  String get chartPatternAscendingTriangle => _v('chartPatternAscendingTriangle');
  String get chartPatternDescendingTriangle => _v('chartPatternDescendingTriangle');
  String get chartPatternHeadShoulders => _v('chartPatternHeadShoulders');
  String get chartPatternInverseHeadShoulders => _v('chartPatternInverseHeadShoulders');
  String get chartPatternFlag => _v('chartPatternFlag');
  String get chartIndicatorsTitle => _v('chartIndicatorsTitle');
  String get chartReasoningTitle => _v('chartReasoningTitle');
  String get chartWarningsTitle => _v('chartWarningsTitle');
  String get chartTriadTitle => _v('chartTriadTitle');
  String get chartTriadSignal => _v('chartTriadSignal');
  String get chartTriadNoTrade => _v('chartTriadNoTrade');
  String get chartTriadDemo => _v('chartTriadDemo');
  String get chartResultNotFound => _v('chartResultNotFound');
  String get chartResultNotChart => _v('chartResultNotChart');
  String get chartResultError => _v('chartResultError');
  String get chartBackToAssistant => _v('chartBackToAssistant');
  String get authOffline => _v('authOffline');
  String get welcomeTitle => _v('welcomeTitle');
  String get loginSubtitle => _v('loginSubtitle');
  String get registerSubtitle => _v('registerSubtitle');
  String get authDisclaimer => _v('authDisclaimer');
  String get notAdviceNotice => _v('notAdviceNotice');
  String get otpVerifiedRow => _v('otpVerifiedRow');
  String get communityPosts => _v('communityPosts');
  String get postsIntro => _v('postsIntro');
  String get postsEmptyTitle => _v('postsEmptyTitle');
  String get postsEmptyBody => _v('postsEmptyBody');
  String get postsLoadError => _v('postsLoadError');
  String get newPost => _v('newPost');
  String get newPostTitle => _v('newPostTitle');
  String newPostAs(String name) => _f('newPostAs', {'name': name});
  String get newPostLabel => _v('newPostLabel');
  String get newPostHint => _v('newPostHint');
  String get newPostInstrument => _v('newPostInstrument');
  String get newPostNote => _v('newPostNote');
  String get newPostNotAdvice => _v('newPostNotAdvice');
  String get postAction => _v('postAction');
  String get postShared => _v('postShared');
  String get postFailed => _v('postFailed');
  String get postOffline => _v('postOffline');
  String get postOptions => _v('postOptions');
  String get postDelete => _v('postDelete');
  String get postDeleted => _v('postDeleted');
  String get postActionFailed => _v('postActionFailed');
  String postLikes(String count) => _f('postLikes', {'count': count});
  String postOpenInstrument(String symbol) => _f('postOpenInstrument', {'symbol': symbol});
  String get postReport => _v('postReport');
  String get postReported => _v('postReported');
  String get reportTitle => _v('reportTitle');
  String get reportBody => _v('reportBody');
  String get reportSpam => _v('reportSpam');
  String get reportMisleading => _v('reportMisleading');
  String get reportAbusive => _v('reportAbusive');
  String get reportOther => _v('reportOther');
  String get reportSend => _v('reportSend');
  String get reportSent => _v('reportSent');
  String postAuthorWithRole(String name, String role) => _f('postAuthorWithRole', {'name': name, 'role': role});
  String get postLockedNote => _v('postLockedNote');
  String get postCommentsLocked => _v('postCommentsLocked');
  String get postReadMore => _v('postReadMore');
  String get postShowLess => _v('postShowLess');
  String get newPostSubscribersOnly => _v('newPostSubscribersOnly');
  String get newPostSubscribersOnlyHint => _v('newPostSubscribersOnlyHint');
  String get postForbidden => _v('postForbidden');
  String postDailyLimit(String wait) => _f('postDailyLimit', {'wait': wait});
  String get postDailyLimitLater => _v('postDailyLimitLater');
  String waitHours(String n) => _f('waitHours', {'n': n});
  String get postRejected => _v('postRejected');
  String get postGone => _v('postGone');
  String get postNotAllowed => _v('postNotAllowed');
  String get postsLoadMoreError => _v('postsLoadMoreError');
  String get expertMarketForex => _v('expertMarketForex');
  String get expertMarketGold => _v('expertMarketGold');
  String get expertMarketCommodities => _v('expertMarketCommodities');
  String get expertMarketCrypto => _v('expertMarketCrypto');
  String get expertMarketStocks => _v('expertMarketStocks');
  String get expertMarketIndices => _v('expertMarketIndices');
  String get langNameArabic => _v('langNameArabic');
  String get langNameEnglish => _v('langNameEnglish');
  String get langNameFrench => _v('langNameFrench');
  String get langNameGerman => _v('langNameGerman');
  String get langNameSpanish => _v('langNameSpanish');
  String get langNameTurkish => _v('langNameTurkish');
  String expertLanguages(String languages) => _f('expertLanguages', {'languages': languages});
  String expertResponseTime(String hint) => _f('expertResponseTime', {'hint': hint});
  String expertOpenProfile(String name) => _f('expertOpenProfile', {'name': name});
  String expertSubscribeToPlan(String name, String plan) => _f('expertSubscribeToPlan', {'name': name, 'plan': plan});
  String get subscribeDemoPayments => _v('subscribeDemoPayments');
  String get subscribeContinue => _v('subscribeContinue');
  String checkoutAlreadySubscribed(String name) => _f('checkoutAlreadySubscribed', {'name': name});
  String get checkoutPlanUnavailable => _v('checkoutPlanUnavailable');
  String get checkoutOwnPlan => _v('checkoutOwnPlan');
  String get checkoutSignedOut => _v('checkoutSignedOut');
  String get checkoutRateLimited => _v('checkoutRateLimited');
  String checkoutRateLimitedIn(String wait) => _f('checkoutRateLimitedIn', {'wait': wait});
  String get checkoutFailed => _v('checkoutFailed');
  String get checkoutPending => _v('checkoutPending');
  String get checkoutExpired => _v('checkoutExpired');
  String get checkoutNothingChanged => _v('checkoutNothingChanged');
  String get checkoutOffline => _v('checkoutOffline');
  String get checkoutLoading => _v('checkoutLoading');
  String get checkoutClose => _v('checkoutClose');
  String get checkoutTitle => _v('checkoutTitle');
  String get checkoutErrorTitle => _v('checkoutErrorTitle');
  String get checkoutErrorBody => _v('checkoutErrorBody');
  String get subscriptionChangedOnServer => _v('subscriptionChangedOnServer');
  String subscriptionEndsOn(String date) => _f('subscriptionEndsOn', {'date': date});
  String subscriptionTrialUntil(String date) => _f('subscriptionTrialUntil', {'date': date});
  String subscriptionRenewsOn(String date) => _f('subscriptionRenewsOn', {'date': date});
  String get subscriptionPaymentProblem => _v('subscriptionPaymentProblem');
  String subscriptionPaymentProblemUntil(String date) => _f('subscriptionPaymentProblemUntil', {'date': date});
  String subscriptionPlan(String plan) => _f('subscriptionPlan', {'plan': plan});
  String subscriptionCancelTitle(String name) => _f('subscriptionCancelTitle', {'name': name});
  String subscriptionCancelBody(String date) => _f('subscriptionCancelBody', {'date': date});
  String get subscriptionKeep => _v('subscriptionKeep');
  String get subscriptionCancel => _v('subscriptionCancel');
  String subscriptionCanceledSnack(String date) => _f('subscriptionCanceledSnack', {'date': date});
  String get subscriptionResume => _v('subscriptionResume');
  String get subscriptionResumedSnack => _v('subscriptionResumedSnack');
  String get expertsLoadError => _v('expertsLoadError');
  String get expertsOfflineBody => _v('expertsOfflineBody');
  String get expertsLoadMoreError => _v('expertsLoadMoreError');
  String get expertLoadError => _v('expertLoadError');
  String get expertNotFound => _v('expertNotFound');
  String get expertPlansTitle => _v('expertPlansTitle');
  String get expertNoPlans => _v('expertNoPlans');

  // R8b: بطاقات الخطط، الملف، الـ sheet
  String get planPerMonth => _v('planPerMonth');
  String get planPerYear => _v('planPerYear');
  String planPriceSpokenMonth(String price) => _f('planPriceSpokenMonth', {'price': price});
  String planPriceSpokenYear(String price) => _f('planPriceSpokenYear', {'price': price});

  /// "N days" - بالعربي: يوم واحد / يومان / 3–10 أيام / 11+ يومًا (أرقام غربية)
  String dayCount(int count) => switch (count) {
        1 => _v('dayCount1'),
        2 => _v('dayCount2'),
        >= 3 && <= 10 => _f('dayCountFew', {'count': '$count'}),
        _ => _f('dayCountMany', {'count': '$count'}),
      };

  /// "7 days free" (شارة الخطة)
  String planTrialPill(int days) => _f('planTrialPill', {'days': dayCount(days)});

  /// "7-day free trial" (سطر بطاقة القائمة)
  String planTrialShort(int days) => _f('planTrialShort', {'count': '$days', 'days': dayCount(days)});

  /// "Start 7-day free trial" (زر خطة فيها تجربة)
  String planStartTrial(int days) => _f('planStartTrial', {'count': '$days', 'days': dayCount(days)});

  /// "Free for 7 days, then 9.99 USD / month"
  String planTrialThen(int days, String price) => _f('planTrialThen', {'days': dayCount(days), 'price': price});
  String planSubscribeFor(String price) => _f('planSubscribeFor', {'price': price});
  String planFrom(String price) => _f('planFrom', {'price': price});
  String get planYourPlan => _v('planYourPlan');
  String get planWhatYouGet => _v('planWhatYouGet');
  String planIncludes(String perks) => _f('planIncludes', {'perks': perks});
  String get perkPremiumPosts => _v('perkPremiumPosts');
  String get perkChat => _v('perkChat');
  String get perkSignalsFeed => _v('perkSignalsFeed');
  String get planCancelAnyTime => _v('planCancelAnyTime');
  String get expertOwnProfileNote => _v('expertOwnProfileNote');
  String get expertBioMore => _v('expertBioMore');
  String get expertBioLess => _v('expertBioLess');

  /// "N subscribers" - بالعربي: مشترك واحد / مشتركان / 3–10 مشتركين / 11+ مشتركًا
  String expertSubscribers(int count) => switch (count) {
        1 => _v('expertSubscribers1'),
        2 => _v('expertSubscribers2'),
        >= 3 && <= 10 => _f('expertSubscribersFew', {'count': '$count'}),
        _ => _f('expertSubscribersMany', {'count': '$count'}),
      };
  String subscriptionStatusTitle(String plan) => _f('subscriptionStatusTitle', {'plan': plan});
  String postSubscribeHint(String name) => _f('postSubscribeHint', {'name': name});
  String get postsOfflineTitle => _v('postsOfflineTitle');
  String get postsOfflineBody => _v('postsOfflineBody');
  String get postsOfflineAction => _v('postsOfflineAction');
  // Signals list + detail (stage D1)
  String get signalsListTitle => _v('signalsListTitle');
  String get signalsError => _v('signalsError');
  String get signalsOfflineBody => _v('signalsOfflineBody');
  String get signalsOfflineAction => _v('signalsOfflineAction');
  String signalRowLabel(String symbol, String name, String direction, String probability, String timeframe, String age) =>
      _f('signalRowLabel', {
        'symbol': symbol,
        'name': name,
        'direction': direction,
        'probability': probability,
        'timeframe': timeframe,
        'age': age,
      });
  String get signalRowHint => _v('signalRowHint');
  String signalGenerated(String age) => _f('signalGenerated', {'age': age});
  String get signalPlanTitle => _v('signalPlanTitle');
  String signalPipsAway(String pips) => _f('signalPipsAway', {'pips': pips});
  String get signalWhyTitle => _v('signalWhyTitle');
  String reasonAgreement(String count, String total) => _f('reasonAgreement', {'count': count, 'total': total});
  String reasonChance(String count) => _f('reasonChance', {'count': count});
  String reasonRewardRisk(String ratio) => _f('reasonRewardRisk', {'ratio': ratio});
  String get reasonVolatilityHigh => _v('reasonVolatilityHigh');
  String get reasonVolatilityLow => _v('reasonVolatilityLow');
  String reasonMaCrossUp(String timeframe) => _f('reasonMaCrossUp', {'timeframe': timeframe});
  String reasonMaCrossDown(String timeframe) => _f('reasonMaCrossDown', {'timeframe': timeframe});
  String reasonRsiOversold(String value, String timeframe) =>
      _f('reasonRsiOversold', {'value': value, 'timeframe': timeframe});
  String reasonRsiOverbought(String value, String timeframe) =>
      _f('reasonRsiOverbought', {'value': value, 'timeframe': timeframe});
  String reasonNoSetupMa(String timeframe) => _f('reasonNoSetupMa', {'timeframe': timeframe});
  String reasonNoSetupRsi(String value, String timeframe) =>
      _f('reasonNoSetupRsi', {'value': value, 'timeframe': timeframe});
  String get reasonInfluenceHigh => _v('reasonInfluenceHigh');
  String get reasonInfluenceMedium => _v('reasonInfluenceMedium');
  String get reasonInfluenceLow => _v('reasonInfluenceLow');
  String reasonInfluenceLabel(String level) => _f('reasonInfluenceLabel', {'level': level});
  String get strategyTitle => _v('strategyTitle');
  String strategyUsed(String method) => _f('strategyUsed', {'method': method});
  String get requestedByYou => _v('requestedByYou');
  String get analysisNoClearSetup => _v('analysisNoClearSetup');
  String get strategyMethodTitle => _v('strategyMethodTitle');
  String get strategyMethodsError => _v('strategyMethodsError');
  String strategyCardSummary(String method, String instruments) =>
      _f('strategyCardSummary', {'method': method, 'instruments': instruments});
  String strategyCardDefault(String method, String instruments) =>
      _f('strategyCardDefault', {'method': method, 'instruments': instruments});
  String strategyAboveProbability(String value) => _f('strategyAboveProbability', {'value': value});
  String get requestAnalysisTitle => _v('requestAnalysisTitle');
  String get requestAnalysisIntro => _v('requestAnalysisIntro');
  String get requestInstrument => _v('requestInstrument');
  String get requestPickInstrument => _v('requestPickInstrument');
  String get requestTimeframe => _v('requestTimeframe');
  String requestMethodSaved(String method) => _f('requestMethodSaved', {'method': method});
  String requestMethodOverride(String method) => _f('requestMethodOverride', {'method': method});
  String get requestChangeMethod => _v('requestChangeMethod');
  String get requestUseSaved => _v('requestUseSaved');
  String get requestOverrideNote => _v('requestOverrideNote');
  String get requestAnalyze => _v('requestAnalyze');
  String get requestStepPending => _v('requestStepPending');
  String requestStepAnalyzing(String symbol, String timeframe, String method) =>
      _f('requestStepAnalyzing', {'symbol': symbol, 'timeframe': timeframe, 'method': method});
  String get requestFailed => _v('requestFailed');
  String get requestInvalid => _v('requestInvalid');
  String get requestOffline => _v('requestOffline');
  String get requestNoSetupBody => _v('requestNoSetupBody');
  String reasonsShowMore(String count) => _f('reasonsShowMore', {'count': count});
  String get reasonsShowLess => _v('reasonsShowLess');
  String get signalExpiredTitle => _v('signalExpiredTitle');
  String signalExpiredBody(String time) => _f('signalExpiredBody', {'time': time});
  String get signalNotFoundTitle => _v('signalNotFoundTitle');
  String get signalNotFoundBody => _v('signalNotFoundBody');
  String get signalDetailError => _v('signalDetailError');
  String get openMarket => _v('openMarket');
  String get backToSignals => _v('backToSignals');
  String get signalExpiredBadge => _v('signalExpiredBadge');
  String signalSummaryLabel(String direction, String probability, String timeframe) =>
      _f('signalSummaryLabel', {'direction': direction, 'probability': probability, 'timeframe': timeframe});

  // Insights
  String get insightsTitle => _v('insightsTitle');

  // ── AI insights ──
  String get aiInsightsTitle => _v('aiInsightsTitle');
  String get aiInsightsOpen => _v('aiInsightsOpen');
  String get aiInsightsIntro => _v('aiInsightsIntro');
  String get typicalRangeTitle => _v('typicalRangeTitle');
  String get typicalRangeWindow => _v('typicalRangeWindow');
  String get typicalRangeMove => _v('typicalRangeMove');
  String get typicalRangeMoveHint => _v('typicalRangeMoveHint');
  String get typicalRangePct => _v('typicalRangePct');
  String get typicalRangeUsd => _v('typicalRangeUsd');
  String typicalRangeMedian(String value) => _f('typicalRangeMedian', {'value': value});
  String get typicalRangeNote => _v('typicalRangeNote');
  String typicalRangePending(String day) => _f('typicalRangePending', {'day': day});
  String get typicalRangeBeforeWindow => _v('typicalRangeBeforeWindow');
  String get typicalRangeWeekend => _v('typicalRangeWeekend');
  String get typicalRangeNotReceived => _v('typicalRangeNotReceived');
  String get typicalRangeNoInstrument => _v('typicalRangeNoInstrument');
  String get ruleSetupsTitle => _v('ruleSetupsTitle');
  String get ruleSetupsNote => _v('ruleSetupsNote');
  String get ruleSetupsEmpty => _v('ruleSetupsEmpty');
  String get setupBuy => _v('setupBuy');
  String get setupSell => _v('setupSell');
  String get outcomeOpen => _v('outcomeOpen');
  String get outcomeTp => _v('outcomeTp');
  String get outcomeSl => _v('outcomeSl');
  String get outcomeExpired => _v('outcomeExpired');
  String get triadTitle => _v('triadTitle');
  String get triadOpen => _v('triadOpen');
  String get triadClosed => _v('triadClosed');
  String get triadEmpty => _v('triadEmpty');
  String get triadSignalled => _v('triadSignalled');
  String get triadOpened => _v('triadOpened');
  String get triadSkipped => _v('triadSkipped');
  String get triadExpired => _v('triadExpired');
  String get triadClosedState => _v('triadClosedState');
  String triadRef(String price) => _f('triadRef', {'price': price});
  String triadEntry(String price) => _f('triadEntry', {'price': price});
  String triadStopDist(String value) => _f('triadStopDist', {'value': value});
  String triadExit(String reason) => _f('triadExit', {'reason': reason});
  String triadR(String value) => _f('triadR', {'value': value});
  String get exitSl => _v('exitSl');
  String get exitTp => _v('exitTp');
  String get exitTime => _v('exitTime');
  String get exitManual => _v('exitManual');
  String get aiSectionError => _v('aiSectionError');

  // R3: auth
  String get authErrWrongCredentials => _v('authErrWrongCredentials');
  String get authErrEmailTaken => _v('authErrEmailTaken');
  String get authErrInactive => _v('authErrInactive');
  String authErrTooManyAttempts(String wait) => _f('authErrTooManyAttempts', {'wait': wait});
  String get authErrTooManyAttemptsLater => _v('authErrTooManyAttemptsLater');
  String authWaitSeconds(String n) => _f('authWaitSeconds', {'n': n});
  String authWaitMinutes(String n) => _f('authWaitMinutes', {'n': n});
  String get authErrCheckDetails => _v('authErrCheckDetails');
  String get authErrCurrentPassword => _v('authErrCurrentPassword');
  String get authErrWeakPassword => _v('authErrWeakPassword');
  String get phoneLabel => _v('phoneLabel');
  String get phoneHelper => _v('phoneHelper');
  String get phoneInvalid => _v('phoneInvalid');
  String get otpSkip => _v('otpSkip');
  String get otpSending => _v('otpSending');
  String get otpNotSent => _v('otpNotSent');
  String get otpSkipNote => _v('otpSkipNote');
  String get whatsappTitle => _v('whatsappTitle');
  String get whatsappIntro => _v('whatsappIntro');
  String get whatsappNotAdded => _v('whatsappNotAdded');
  String get whatsappVerified => _v('whatsappVerified');
  String get whatsappAdd => _v('whatsappAdd');
  String get whatsappChange => _v('whatsappChange');
  String get whatsappRemove => _v('whatsappRemove');
  String get whatsappRemoveTitle => _v('whatsappRemoveTitle');
  String get whatsappRemoveBody => _v('whatsappRemoveBody');
  String get whatsappRemoved => _v('whatsappRemoved');
  String get whatsappSendCode => _v('whatsappSendCode');
  String get whatsappCouldNotRemove => _v('whatsappCouldNotRemove');
  String get passwordChangedLogInAgain => _v('passwordChangedLogInAgain');
  String get emailCannotChange => _v('emailCannotChange');

  // R2: أخطاء الـ API
  String get apiErrOffline => _v('apiErrOffline');
  String get apiErrTimeout => _v('apiErrTimeout');
  String get apiErrRateLimited => _v('apiErrRateLimited');
  String apiErrRateLimitedIn(int seconds) => _f('apiErrRateLimitedIn', {'seconds': '$seconds'});
  String get apiErrGeneric => _v('apiErrGeneric');
  String get apiErrInvalidCode => _v('apiErrInvalidCode');
  String get apiErrPhoneTaken => _v('apiErrPhoneTaken');
  String get apiErrInvalidPhone => _v('apiErrInvalidPhone');
  String get apiErrOtpResendWait => _v('apiErrOtpResendWait');
  String get apiErrOtpTooMany => _v('apiErrOtpTooMany');
  String get apiErrBusy => _v('apiErrBusy');
  String get apiErrServiceUnavailable => _v('apiErrServiceUnavailable');
  String get apiErrImageTooLarge => _v('apiErrImageTooLarge');
  String get apiErrUnsupportedImage => _v('apiErrUnsupportedImage');
  String get apiErrImageTooSmall => _v('apiErrImageTooSmall');
  String get apiErrInvalidImage => _v('apiErrInvalidImage');
  String get apiErrNotAChart => _v('apiErrNotAChart');
  String get apiErrBlocked => _v('apiErrBlocked');
  String get apiErrCouldNotAnalyse => _v('apiErrCouldNotAnalyse');
  String get apiErrQuotaExceeded => _v('apiErrQuotaExceeded');
  String get apiErrRephrase => _v('apiErrRephrase');
  String get insightsPeriodsLabel => _v('insightsPeriodsLabel');
  String get insightsPeriod7 => _v('insightsPeriod7');
  String get insightsPeriod30 => _v('insightsPeriod30');
  String get insightsPeriod90 => _v('insightsPeriod90');
  String insightsHitRate(String period) => _f('insightsHitRate', {'period': period});
  String insightsHeadlineCount(String hits, String count) => _f('insightsHeadlineCount', {'hits': hits, 'count': count});
  String insightsHeadlineMisses(String count) => _f('insightsHeadlineMisses', {'count': count});
  String insightsHeadlineLabel(String period, String rate, String hits, String count) => _f('insightsHeadlineLabel', {'period': period, 'rate': rate, 'hits': hits, 'count': count});
  String get insightsOverTime => _v('insightsOverTime');
  String get insightsChartCaption => _v('insightsChartCaption');
  String insightsChartLabel(String period, String low, String high) => _f('insightsChartLabel', {'period': period, 'low': low, 'high': high});
  String insightsChartPoint(String rate, String count) => _f('insightsChartPoint', {'rate': rate, 'count': count});
  String get insightsChartNoPoints => _v('insightsChartNoPoints');
  String get insightsByInstrument => _v('insightsByInstrument');
  String get insightsByTimeframe => _v('insightsByTimeframe');
  String insightsSignalsCount(String count) => _f('insightsSignalsCount', {'count': count});
  String get insightsSmallSample => _v('insightsSmallSample');
  String insightsRowLabel(String name, String rate, String hits, String count) => _f('insightsRowLabel', {'name': name, 'rate': rate, 'hits': hits, 'count': count});
  String insightsRowEmptyLabel(String name) => _f('insightsRowEmptyLabel', {'name': name});
  String get insightsNoteTitle => _v('insightsNoteTitle');
  String get insightsIntro => _v('insightsIntro');
  String insightsNoteBody(String min) => _f('insightsNoteBody', {'min': min});
  String get insightsSimulatedNote => _v('insightsSimulatedNote');
  String get insightsEmptyTitle => _v('insightsEmptyTitle');
  String get insightsEmptyBody => _v('insightsEmptyBody');
  String get insightsShowLonger => _v('insightsShowLonger');
  String get insightsError => _v('insightsError');
  String get insightsOfflineBody => _v('insightsOfflineBody');
  String get accuracyOpenHint => _v('accuracyOpenHint');
  String get strategyTestPast => _v('strategyTestPast');
  String get strategyTestUsesSaved => _v('strategyTestUsesSaved');
  String get strategyRemove => _v('strategyRemove');
  String get strategyRemoved => _v('strategyRemoved');
  String get strategyAllInstruments => _v('strategyAllInstruments');
  String get backtestUsingSaved => _v('backtestUsingSaved');
  String get backtestUsingDefault => _v('backtestUsingDefault');
  String get backtestTitle => _v('backtestTitle');
  String get backtestDisclaimerSimulated => _v('backtestDisclaimerSimulated');
  String get backtestDisclaimer => _v('backtestDisclaimer');
  String get backtestIntro => _v('backtestIntro');
  String get backtestPeriod1y => _v('backtestPeriod1y');
  String get backtestPeriod2y => _v('backtestPeriod2y');
  String get backtestPeriod3y => _v('backtestPeriod3y');
  String get backtestPeriod5y => _v('backtestPeriod5y');
  String backtestStrategyLine(String timeframes, String directions, String probability, String rr) => _f('backtestStrategyLine', {'timeframes': timeframes, 'directions': directions, 'probability': probability, 'rr': rr});
  String get backtestRun => _v('backtestRun');
  String get backtestPickInstrument => _v('backtestPickInstrument');
  String get backtestIdle => _v('backtestIdle');
  String get backtestRunning => _v('backtestRunning');
  String backtestResults(String period) => _f('backtestResults', {'period': period});
  String get backtestSignals => _v('backtestSignals');
  String get backtestSignalsCaption => _v('backtestSignalsCaption');
  String get backtestHitRate => _v('backtestHitRate');
  String backtestHitRateCaption(String hits, String count) => _f('backtestHitRateCaption', {'hits': hits, 'count': count});
  String get backtestAvgRiskReward => _v('backtestAvgRiskReward');
  String backtestAvgRiskRewardCaption(String count) => _f('backtestAvgRiskRewardCaption', {'count': count});
  String get backtestMaxDrawdown => _v('backtestMaxDrawdown');
  String backtestMaxDrawdownCaption(String count) => _f('backtestMaxDrawdownCaption', {'count': count});
  String backtestFigureLabel(String name, String value, String caption) => _f('backtestFigureLabel', {'name': name, 'value': value, 'caption': caption});
  String backtestR(String value) => _f('backtestR', {'value': value});
  String get backtestEquityTitle => _v('backtestEquityTitle');
  String backtestEquityCaption(String count) => _f('backtestEquityCaption', {'count': count});
  String backtestEquityLabel(String count, String end, String low, String high) => _f('backtestEquityLabel', {'count': count, 'end': end, 'low': low, 'high': high});
  String backtestEquityPoint(String r, String count) => _f('backtestEquityPoint', {'r': r, 'count': count});
  String get backtestEmptyTitle => _v('backtestEmptyTitle');
  String get backtestEmptyBody => _v('backtestEmptyBody');
  String get backtestTryYear => _v('backtestTryYear');
  String get backtestError => _v('backtestError');
  String get backtestOfflineBody => _v('backtestOfflineBody');
  String backtestNote(String min) => _f('backtestNote', {'min': min});

  // Workspaces (D4)
  String get workspaces => _v('workspaces');
  String get workspaceAll => _v('workspaceAll');
  String get workspacesIntro => _v('workspacesIntro');
  String get workspacesHint => _v('workspacesHint');
  String workspaceChipLabel(String name, String count) => _f('workspaceChipLabel', {'name': name, 'count': count});
  String get workspaceChipHint => _v('workspaceChipHint');
  String get workspaceNew => _v('workspaceNew');
  String get workspaceEditTitle => _v('workspaceEditTitle');
  String workspaceEditNamed(String name) => _f('workspaceEditNamed', {'name': name});
  String get workspaceName => _v('workspaceName');
  String get workspaceNameHint => _v('workspaceNameHint');
  String get workspaceInstruments => _v('workspaceInstruments');
  String get workspaceNameRequired => _v('workspaceNameRequired');
  String workspaceNameTooLong(String max) => _f('workspaceNameTooLong', {'max': max});
  String get workspaceNameTaken => _v('workspaceNameTaken');
  String get workspacePickInstrument => _v('workspacePickInstrument');
  String workspaceLimit(String max) => _f('workspaceLimit', {'max': max});
  String get workspaceSavedState => _v('workspaceSavedState');
  String get workspaceSaved => _v('workspaceSaved');
  String get workspaceUpdated => _v('workspaceUpdated');
  String workspaceDeleted(String name) => _f('workspaceDeleted', {'name': name});
  String workspaceDeletedActive(String name) => _f('workspaceDeletedActive', {'name': name});
  String get workspaceDelete => _v('workspaceDelete');
  String workspaceSwitched(String name) => _f('workspaceSwitched', {'name': name});
  String get workspaceBack => _v('workspaceBack');
  String get workspaceSaveError => _v('workspaceSaveError');
  String get workspaceEmptyTitle => _v('workspaceEmptyTitle');
  String get workspaceEmptyBody => _v('workspaceEmptyBody');
  String get workspaceShowAll => _v('workspaceShowAll');

  /// "N instruments" - بالعربي: واحدة / اثنتان / 3–10 جمع / 11+ مفرد
  String workspaceInstrumentCount(int count) => switch (count) {
        1 => _v('workspaceCount1'),
        2 => _v('workspaceCount2'),
        >= 3 && <= 10 => _f('workspaceCountFew', {'count': '$count'}),
        _ => _f('workspaceCountMany', {'count': '$count'}),
      };

  // Experts subscriptions + chat (T2)
  String get expertSubscribed => _v('expertSubscribed');
  String expertSubscribedLabel(String name) => _f('expertSubscribedLabel', {'name': name});
  String expertSubscribeTo(String name) => _f('expertSubscribeTo', {'name': name});
  String expertSubscribedSnack(String name) => _f('expertSubscribedSnack', {'name': name});
  String get expertOffline => _v('expertOffline');
  String get expertActionFailed => _v('expertActionFailed');
  String get subscribeNote => _v('subscribeNote');
  String get subscribeOffline => _v('subscribeOffline');
  String get subscribeFailed => _v('subscribeFailed');
  String get chatDisclaimer => _v('chatDisclaimer');
  String get chatEmptyTitle => _v('chatEmptyTitle');
  String chatEmptyBody(String name) => _f('chatEmptyBody', {'name': name});
  String chatHint(String name) => _f('chatHint', {'name': name});
  String get chatSend => _v('chatSend');
  String get chatSending => _v('chatSending');
  String get chatSent => _v('chatSent');
  String get chatNotSent => _v('chatNotSent');
  String get chatOffline => _v('chatOffline');
  String chatMessageMine(String time, String body, String status) => _f('chatMessageMine', {'time': time, 'body': body, 'status': status});
  String chatMessageTheirs(String name, String time, String body) => _f('chatMessageTheirs', {'name': name, 'time': time, 'body': body});
  String get chatLatest => _v('chatLatest');
  String chatLockedTitle(String name) => _f('chatLockedTitle', {'name': name});
  String get chatLoadError => _v('chatLoadError');
  String get chatOfflineBody => _v('chatOfflineBody');
  String get chatNotFound => _v('chatNotFound');
  String chatCount(String count, String max) => _f('chatCount', {'count': count, 'max': max});

  // Expert chat, real (R6c)
  String get chatRead => _v('chatRead');
  String get chatEdited => _v('chatEdited');
  String get chatDeleted => _v('chatDeleted');
  String get chatTyping => _v('chatTyping');
  String chatTypingLabel(String name) => _f('chatTypingLabel', {'name': name});
  String get chatReadOnly => _v('chatReadOnly');
  String get chatReadOnlyGeneric => _v('chatReadOnlyGeneric');
  String chatIncludedIn(String plans) => _f('chatIncludedIn', {'plans': plans});
  String chatNotOffered(String name) => _f('chatNotOffered', {'name': name});
  String get chatNoAccess => _v('chatNoAccess');
  String get chatOpen => _v('chatOpen');
  String chatOpenHint(String name) => _f('chatOpenHint', {'name': name});
  String get chatViewPast => _v('chatViewPast');
  String get chatOlderError => _v('chatOlderError');
  String get chatLoadingOlder => _v('chatLoadingOlder');
  String get chatEdit => _v('chatEdit');
  String get chatDelete => _v('chatDelete');
  String get chatEditTitle => _v('chatEditTitle');
  String get chatDeleteTitle => _v('chatDeleteTitle');
  String get chatDeleteBody => _v('chatDeleteBody');
  String get chatEditExpired => _v('chatEditExpired');
  String get chatActionFailed => _v('chatActionFailed');
  String get chatActionOffline => _v('chatActionOffline');
  String get chatMessageOptions => _v('chatMessageOptions');
  String get chatSubscriberFallback => _v('chatSubscriberFallback');

  // Expert signals tab (R6c)
  String get expertTabProfile => _v('expertTabProfile');
  String get expertTabSignals => _v('expertTabSignals');
  String get expertSignalsTitle => _v('expertSignalsTitle');
  String expertSignalsSubtitle(String name) => _f('expertSignalsSubtitle', {'name': name});
  String expertSignalsLocked(String plans) => _f('expertSignalsLocked', {'plans': plans});
  String expertSignalsNoPlan(String name) => _f('expertSignalsNoPlan', {'name': name});
  String get expertSignalsSeePlans => _v('expertSignalsSeePlans');
  String get expertSignalsEmptyTitle => _v('expertSignalsEmptyTitle');
  String expertSignalsEmptyBody(String name) => _f('expertSignalsEmptyBody', {'name': name});
  String get expertSignalsError => _v('expertSignalsError');
  String get expertSignalsOffline => _v('expertSignalsOffline');
  String get expertSignalsMoreError => _v('expertSignalsMoreError');
  String get signalStrength => _v('signalStrength');
  String signalStrengthLabel(String level) => _f('signalStrengthLabel', {'level': level});
  String get strengthWeak => _v('strengthWeak');
  String get strengthModerate => _v('strengthModerate');
  String get strengthStrong => _v('strengthStrong');
  String expertSignalPrice(String price) => _f('expertSignalPrice', {'price': price});
  String get expertSignalEntry => _v('expertSignalEntry');
  String get expertSignalStop => _v('expertSignalStop');
  String expertSignalTarget(int n) => _f('expertSignalTarget', {'n': '$n'});
  String expertSignalClose(String pct) => _f('expertSignalClose', {'pct': pct});
  String get expertSignalRisk => _v('expertSignalRisk');
  String expertSignalRiskPct(String pct) => _f('expertSignalRiskPct', {'pct': pct});

  // Expert dashboard (R6c)
  String get expertDashboard => _v('expertDashboard');
  String get expertDashboardSubtitle => _v('expertDashboardSubtitle');
  String expertDashboardNew(int count) =>
      count == 1 ? _v('expertDashboardNew1') : _f('expertDashboardNewMany', {'count': '$count'});
  String get dashSubscribers => _v('dashSubscribers');
  String get dashNewMessages => _v('dashNewMessages');
  String get dashPlans => _v('dashPlans');
  String dashPlansCount(int count) => count == 1 ? _v('dashPlansCount1') : _f('dashPlansCountMany', {'count': '$count'});
  String get dashMessages => _v('dashMessages');
  String get dashViewAll => _v('dashViewAll');
  String get dashNoMessages => _v('dashNoMessages');
  String get dashNoMessagesBody => _v('dashNoMessagesBody');
  String get dashMessagesError => _v('dashMessagesError');
  String dashUnread(int count) => _f('dashUnread', {'count': '$count'});
  String dashYou(String text) => _f('dashYou', {'text': text});
  String get dashYourPlans => _v('dashYourPlans');
  String get dashPlanActive => _v('dashPlanActive');
  String get dashPlanPaused => _v('dashPlanPaused');
  String dashPlanTrial(int days) => _f('dashPlanTrial', {'count': '$days'});
  String get dashNoPlans => _v('dashNoPlans');
  String get dashPlansError => _v('dashPlansError');
  String get dashEditOnWeb => _v('dashEditOnWeb');
  String get dashEditOnWebHint => _v('dashEditOnWebHint');
  String get dashLinkFailed => _v('dashLinkFailed');
  String get dashSeeAsTraders => _v('dashSeeAsTraders');
  String get dashProfileError => _v('dashProfileError');
  String get dashNoProfile => _v('dashNoProfile');
  String get dashOfflineSection => _v('dashOfflineSection');

  // Model forecast on the Market chart (H1)
  String get forecastToggle => _v('forecastToggle');
  String get forecastToggleLoading => _v('forecastToggleLoading');
  String forecastLabel(String probability, String direction) =>
      _f('forecastLabel', {'probability': probability, 'direction': direction});
  String get forecastLikelihoodHigh => _v('forecastLikelihoodHigh');
  String get forecastLikelihoodModerate => _v('forecastLikelihoodModerate');
  String get forecastLikelihoodLow => _v('forecastLikelihoodLow');
  String forecastDetail(String price, String time, String count, String likelihood, String probability) => _f(
      'forecastDetail', {'price': price, 'time': time, 'count': count, 'likelihood': likelihood, 'probability': probability});
  String forecastChartLabel(String direction, String likelihood, String probability, String price, String time) => _f(
      'forecastChartLabel',
      {'direction': direction, 'likelihood': likelihood, 'probability': probability, 'price': price, 'time': time});
  String get forecastReadout => _v('forecastReadout');
  String get forecastExpected => _v('forecastExpected');
  String get forecastRange => _v('forecastRange');
  String get forecastOutdated => _v('forecastOutdated');
  String get forecastOutdatedBody => _v('forecastOutdatedBody');
  String get forecastRefresh => _v('forecastRefresh');
  String get forecastNone => _v('forecastNone');
  String get forecastNoneBody => _v('forecastNoneBody');
  String forecastTimeframeBody(String timeframes) => _f('forecastTimeframeBody', {'timeframes': timeframes});
  String get forecastListSeparator => _v('forecastListSeparator');
  String forecastFollows(String basis, String timeframe) =>
      _f('forecastFollows', {'basis': basis, 'timeframe': timeframe});
  String get forecastError => _v('forecastError');
  String get forecastOffline => _v('forecastOffline');
  // H4b
  String get telegramNotConnected => _v('telegramNotConnected');
  String get telegramConnectFirst => _v('telegramConnectFirst');
  String get telegramConnected => _v('telegramConnected');
  String telegramConnectedAs(String handle) => _f('telegramConnectedAs', {'handle': handle});
  String get telegramConnect => _v('telegramConnect');
  String get telegramDisconnect => _v('telegramDisconnect');
  String get telegramDisconnectLabel => _v('telegramDisconnectLabel');
  String get telegramDisconnectedSnack => _v('telegramDisconnectedSnack');
  String get telegramConnectedSnack => _v('telegramConnectedSnack');
  String get telegramOffline => _v('telegramOffline');
  String get telegramStatusError => _v('telegramStatusError');
  String get telegramStatusLoading => _v('telegramStatusLoading');
  String get telegramSheetIntro => _v('telegramSheetIntro');
  String get telegramStepBot => _v('telegramStepBot');
  String get telegramStepCode => _v('telegramStepCode');
  String get telegramStepCheck => _v('telegramStepCheck');
  String telegramBotLabel(String name) => _f('telegramBotLabel', {'name': name});
  String telegramCodeLabel(String code) => _f('telegramCodeLabel', {'code': code});
  String telegramValidFor(String time) => _f('telegramValidFor', {'time': time});
  String telegramValidMinutes(String minutes) => _f('telegramValidMinutes', {'minutes': minutes});
  String get telegramValidUnderMinute => _v('telegramValidUnderMinute');
  String get telegramOneMinuteLeft => _v('telegramOneMinuteLeft');
  String get telegramCopy => _v('telegramCopy');
  String get telegramCopied => _v('telegramCopied');
  String get telegramCopyCode => _v('telegramCopyCode');
  String get telegramCopyBot => _v('telegramCopyBot');
  String get telegramCodeCopied => _v('telegramCodeCopied');
  String get telegramBotCopied => _v('telegramBotCopied');
  String get telegramCheck => _v('telegramCheck');
  String get telegramCodeExpired => _v('telegramCodeExpired');
  String get telegramCodeExpiredBody => _v('telegramCodeExpiredBody');
  String get telegramNewCode => _v('telegramNewCode');
  String get telegramNotYet => _v('telegramNotYet');
  String get telegramFailed => _v('telegramFailed');
  String get telegramGettingCode => _v('telegramGettingCode');
  String get telegramSheetNote => _v('telegramSheetNote');
  String get telegramOpen => _v('telegramOpen');
  String get telegramOpenFailed => _v('telegramOpenFailed');
  String get telegramDisconnectTitle => _v('telegramDisconnectTitle');
  String get telegramDisconnectBody => _v('telegramDisconnectBody');
  String get emailNotAvailable => _v('emailNotAvailable');
  String get notifPrefsLoadError => _v('notifPrefsLoadError');
  String get notifPrefsInboxNote => _v('notifPrefsInboxNote');
  String get pushNotAllowed => _v('pushNotAllowed');
  String get pushSettingsHint => _v('pushSettingsHint');
  String get pushWhyTitle => _v('pushWhyTitle');
  String get pushWhyBody => _v('pushWhyBody');
  String get pushWhyAlerts => _v('pushWhyAlerts');
  String get pushWhyOpportunities => _v('pushWhyOpportunities');
  String get pushWhyControl => _v('pushWhyControl');
  String get pushWhyNote => _v('pushWhyNote');
  String get pushWhyContinue => _v('pushWhyContinue');
  String get pushWhyNotNow => _v('pushWhyNotNow');
  String get pushTurnedOn => _v('pushTurnedOn');

  // ── R7a: AI setups ──
  String aiSetupsTitle(String symbol, String timeframe) => _f('aiSetupsTitle', {'symbol': symbol, 'timeframe': timeframe});
  String get aiGoldName => _v('aiGoldName');
  String get aiFollowGold => _v('aiFollowGold');
  String aiFollowSymbol(String symbol) => _f('aiFollowSymbol', {'symbol': symbol});
  String get aiFollowHint => _v('aiFollowHint');
  String get aiFollowOffline => _v('aiFollowOffline');
  String get aiFollowFailed => _v('aiFollowFailed');
  String get aiFollowError => _v('aiFollowError');
  String aiSetupsEmpty(String name) => _f('aiSetupsEmpty', {'name': name});
  String get aiSetupsLoadError => _v('aiSetupsLoadError');
  String aiSetupsEmptyClosed(String name, String day, String time) =>
      _f('aiSetupsEmptyClosed', {'name': name, 'day': day, 'time': time});
  String aiSetupsEmptyClosedUnknown(String name) => _f('aiSetupsEmptyClosedUnknown', {'name': name});
  String get aiSetupsCurrentTitle => _v('aiSetupsCurrentTitle');
  String get aiStateDeveloping => _v('aiStateDeveloping');
  String get aiStateArmed => _v('aiStateArmed');
  String get aiStateActive => _v('aiStateActive');
  String get aiStateClosed => _v('aiStateClosed');
  String get aiStateExpired => _v('aiStateExpired');
  String get aiStateInvalidated => _v('aiStateInvalidated');
  String get aiLate => _v('aiLate');
  String get aiPastTitle => _v('aiPastTitle');
  String aiSummarySetups(String count) => _f('aiSummarySetups', {'count': count});
  String get aiSummarySetupOne => _v('aiSummarySetupOne');
  String aiSummaryTarget(String count) => _f('aiSummaryTarget', {'count': count});
  String aiSummaryStop(String count) => _f('aiSummaryStop', {'count': count});
  String aiSummaryExpired(String count) => _f('aiSummaryExpired', {'count': count});
  String get aiPastNote => _v('aiPastNote');
  String get aiSmallSample => _v('aiSmallSample');
  String get aiPastEmpty => _v('aiPastEmpty');
  String get aiPastError => _v('aiPastError');
  String get aiPastMore => _v('aiPastMore');
  String get aiPastMoreError => _v('aiPastMoreError');
  String get aiOutcomeTarget => _v('aiOutcomeTarget');
  String get aiOutcomeStop => _v('aiOutcomeStop');
  String get aiOutcomeExpired => _v('aiOutcomeExpired');
  String get aiOutcomeOpen => _v('aiOutcomeOpen');
  String aiRPlus(String value) => _f('aiRPlus', {'value': value});
  String aiRMinus(String value) => _f('aiRMinus', {'value': value});
  String get aiSetupBadge => _v('aiSetupBadge');
  String aiSetupHomeBadge(String direction) => _f('aiSetupHomeBadge', {'direction': direction});
  String get aiSetupOpenHint => _v('aiSetupOpenHint');
  String get aiConfidenceTitle => _v('aiConfidenceTitle');
  String get aiConfidenceHigh => _v('aiConfidenceHigh');
  String get aiConfidenceModerate => _v('aiConfidenceModerate');
  String get aiConfidenceLow => _v('aiConfidenceLow');
  String get aiConfidenceNote => _v('aiConfidenceNote');
  String aiGrade(String grade) => _f('aiGrade', {'grade': grade});
  String get aiGradeNote => _v('aiGradeNote');
  String get aiReasonsTitle => _v('aiReasonsTitle');
  String get aiExplanationTitle => _v('aiExplanationTitle');
  String get aiExplanationLoading => _v('aiExplanationLoading');
  String get aiSizeLots => _v('aiSizeLots');
  String get aiSizeRisk => _v('aiSizeRisk');
  String get aiSizeMargin => _v('aiSizeMargin');
  String get aiSizeNotFeasible => _v('aiSizeNotFeasible');
  String get aiSizeNeedsProfile => _v('aiSizeNeedsProfile');
  String get aiSizeUnavailable => _v('aiSizeUnavailable');
  String get aiSizeLoading => _v('aiSizeLoading');
  String get aiSizeError => _v('aiSizeError');
  String aiSetupPublished(String time) => _f('aiSetupPublished', {'time': time});
  String aiSetupResolved(String time) => _f('aiSetupResolved', {'time': time});
  String get aiOutcomeTitle => _v('aiOutcomeTitle');
  String get aiResultR => _v('aiResultR');
  String get aiSetupNotFound => _v('aiSetupNotFound');
  String get aiSetupError => _v('aiSetupError');
  String get aiSetupEndedNote => _v('aiSetupEndedNote');
  String get aiSetupMadeBy => _v('aiSetupMadeBy');

  // ── R7a2: Signals tab redesign ──
  String aiHeaderSubtitle(String timeframe) => _f('aiHeaderSubtitle', {'timeframe': timeframe});
  String aiCurrentEmptyNotFollowing(String name) => _f('aiCurrentEmptyNotFollowing', {'name': name});
  String aiValidFor(String time) => _f('aiValidFor', {'time': time});
  String get aiValidUnderMinute => _v('aiValidUnderMinute');
  String aiDurDays(int count) => _f('aiDurDays', {'count': '$count'});
  String aiDurHours(int count) => _f('aiDurHours', {'count': '$count'});
  String aiDurMinutes(int count) => _f('aiDurMinutes', {'count': '$count'});
  String get aiViewSetup => _v('aiViewSetup');
  String get aiPerformanceTitle => _v('aiPerformanceTitle');
  String get aiStatSetups => _v('aiStatSetups');
  String get aiStatTarget => _v('aiStatTarget');
  String get aiStatStop => _v('aiStatStop');
  String get aiStatAvgR => _v('aiStatAvgR');
  String aiStatAvgRSpoken(String value) => _f('aiStatAvgRSpoken', {'value': value});
  String get aiPastSetupSpoken => _v('aiPastSetupSpoken');
  String aiSetupOpened(String time) => _f('aiSetupOpened', {'time': time});
  String aiSetupClosed(String time) => _f('aiSetupClosed', {'time': time});
  String get aiUnavailableTitle => _v('aiUnavailableTitle');
  String get aiUnavailableBody => _v('aiUnavailableBody');

  // Coach simulator
  String get coachTitle => _v('coachTitle');
  String get coachOpen => _v('coachOpen');
  String get coachLinkHint => _v('coachLinkHint');
  String get coachIntro => _v('coachIntro');
  String get coachOffTitle => _v('coachOffTitle');
  String get coachOffBody => _v('coachOffBody');
  String get coachYourSessions => _v('coachYourSessions');
  String get coachBeginner => _v('coachBeginner');
  String get coachIntermediate => _v('coachIntermediate');
  String get coachAdvanced => _v('coachAdvanced');
  String get coachStart => _v('coachStart');
  String coachAccountLine(String balance, String leverage) => _f('coachAccountLine', {'balance': balance, 'leverage': leverage});
  String get coachStepTitle => _v('coachStepTitle');
  String get coachStepHint => _v('coachStepHint');
  String get coachStatusActive => _v('coachStatusActive');
  String get coachStatusAbandoned => _v('coachStatusAbandoned');
  String get coachNoScore => _v('coachNoScore');
  String get coachMore => _v('coachMore');
  String get coachFinish => _v('coachFinish');
  String get coachFinishBody => _v('coachFinishBody');
  String get coachAbandon => _v('coachAbandon');
  String get coachAbandonBody => _v('coachAbandonBody');
  String get coachAbandonedTitle => _v('coachAbandonedTitle');
  String get coachAbandonedBody => _v('coachAbandonedBody');
  String get coachNoBars => _v('coachNoBars');
  String get coachProgress => _v('coachProgress');
  String coachNextEvent(String title) => _f('coachNextEvent', {'title': title});
  String coachForecast(String value) => _f('coachForecast', {'value': value});
  String coachPrevious(String value) => _f('coachPrevious', {'value': value});
  String get coachJump => _v('coachJump');
  String get coachBuy => _v('coachBuy');
  String get coachSell => _v('coachSell');
  String coachNext(String step) => _f('coachNext', {'step': step});
  String get coachEquity => _v('coachEquity');
  String get coachOpenPnl => _v('coachOpenPnl');
  String get coachReturn => _v('coachReturn');
  String get coachFreeMargin => _v('coachFreeMargin');
  String get coachOpenPositions => _v('coachOpenPositions');
  String get coachNoPositions => _v('coachNoPositions');
  String coachStopValue(String value) => _f('coachStopValue', {'value': value});
  String coachTargetValue(String value) => _f('coachTargetValue', {'value': value});
  String coachRiskValue(String value) => _f('coachRiskValue', {'value': value});
  String get coachEditLevels => _v('coachEditLevels');
  String get coachClose => _v('coachClose');
  String get coachPendingOrders => _v('coachPendingOrders');
  String coachClosedTrades(String count) => _f('coachClosedTrades', {'count': count});
  String get coachExitStop => _v('coachExitStop');
  String get coachExitTarget => _v('coachExitTarget');
  String get coachExitStopOut => _v('coachExitStopOut');
  String get coachExitEnd => _v('coachExitEnd');
  String get coachExitManual => _v('coachExitManual');
  String get coachMarket => _v('coachMarket');
  String get coachLimit => _v('coachLimit');
  String get coachStopOrder => _v('coachStopOrder');
  String coachLastPrice(String price) => _f('coachLastPrice', {'price': price});
  String get coachLots => _v('coachLots');
  String get coachPrice => _v('coachPrice');
  String get coachStopLoss => _v('coachStopLoss');
  String get coachTakeProfit => _v('coachTakeProfit');
  String coachPlannedRisk(String amount, String pct) => _f('coachPlannedRisk', {'amount': amount, 'pct': pct});
  String get coachNoStopWarning => _v('coachNoStopWarning');
  String get coachWhy => _v('coachWhy');
  String get coachTagTrend => _v('coachTagTrend');
  String get coachTagLevel => _v('coachTagLevel');
  String get coachTagNews => _v('coachTagNews');
  String get coachTagPattern => _v('coachTagPattern');
  String get coachTagGut => _v('coachTagGut');
  String get coachNote => _v('coachNote');
  String get coachPlaceBuy => _v('coachPlaceBuy');
  String get coachPlaceSell => _v('coachPlaceSell');
  String get coachWidenWarning => _v('coachWidenWarning');
  String get coachSave => _v('coachSave');
  String get coachErrMargin => _v('coachErrMargin');
  String get coachErrLots => _v('coachErrLots');
  String get coachErrPrice => _v('coachErrPrice');
  String get coachErrStop => _v('coachErrStop');
  String get coachErrTarget => _v('coachErrTarget');
  String get coachErrNotAvailable => _v('coachErrNotAvailable');
  String get coachErrTooMany => _v('coachErrTooMany');
  String get coachErrFinished => _v('coachErrFinished');
  String get coachScore => _v('coachScore');
  String coachScoreSpoken(String value) => _f('coachScoreSpoken', {'value': value});
  String get coachOutOf100 => _v('coachOutOf100');
  String coachCapped(String cap) => _f('coachCapped', {'cap': cap});
  String get coachAxes => _v('coachAxes');
  String get coachAxisRisk => _v('coachAxisRisk');
  String get coachAxisExecution => _v('coachAxisExecution');
  String get coachAxisDiscipline => _v('coachAxisDiscipline');
  String get coachAxisOutcome => _v('coachAxisOutcome');
  String get coachReport => _v('coachReport');
  String get coachReportByModel => _v('coachReportByModel');
  String get coachReportByTemplate => _v('coachReportByTemplate');
  String get coachStrengths => _v('coachStrengths');
  String get coachMistakes => _v('coachMistakes');
  String get coachDrills => _v('coachDrills');
  String get coachRules => _v('coachRules');
  String get coachHindsight => _v('coachHindsight');
  String get coachTryAgain => _v('coachTryAgain');

  // C1 (2026-12-13): حالات المدرّب، التسمية "حساب افتراضي"، الكلام المنطوق، ووسوم المهارات والقواعد
  String get coachEmptyTitle => _v('coachEmptyTitle');
  String get coachEmptyBody => _v('coachEmptyBody');
  String get coachPracticeLabel => _v('coachPracticeLabel');
  String coachProfitSpoken(String value) => _f('coachProfitSpoken', {'value': value});
  String coachLossSpoken(String value) => _f('coachLossSpoken', {'value': value});
  String get coachFlatSpoken => _v('coachFlatSpoken');
  String get coachNext10Spoken => _v('coachNext10Spoken');
  String coachPositionSpoken(String id, String side, String lots, String price, String pnl) =>
      _f('coachPositionSpoken', {'id': id, 'side': side, 'lots': lots, 'price': price, 'pnl': pnl});
  String coachOrderSpoken(String id, String side, String type, String lots, String price) =>
      _f('coachOrderSpoken', {'id': id, 'side': side, 'type': type, 'lots': lots, 'price': price});
  String coachTradeSpoken(String id, String side, String lots, String entry, String exit, String reason, String pnl) =>
      _f('coachTradeSpoken', {'id': id, 'side': side, 'lots': lots, 'entry': entry, 'exit': exit, 'reason': reason, 'pnl': pnl});
  String coachFinishedAt(String time) => _f('coachFinishedAt', {'time': time});
  String get coachSkillPositionSizeNews => _v('coachSkillPositionSizeNews');
  String get coachSkillStopLoss => _v('coachSkillStopLoss');
  String get coachSkillPatience => _v('coachSkillPatience');
  String get coachSkillVolSizing => _v('coachSkillVolSizing');
  String get coachSkillMargin => _v('coachSkillMargin');
  String get coachSkillDrawdown => _v('coachSkillDrawdown');
  String get coachSkillChaseTrend => _v('coachSkillChaseTrend');
  String get coachSkillTrailStop => _v('coachSkillTrailStop');
  String get coachSkillTakeProfit => _v('coachSkillTakeProfit');
  String get coachSkillGaps => _v('coachSkillGaps');
  String get coachSkillNewsStops => _v('coachSkillNewsStops');
  String get coachSkillNoRevenge => _v('coachSkillNoRevenge');
  String get coachSkillTradeNews => _v('coachSkillTradeNews');
  String get coachSkillRewardRisk => _v('coachSkillRewardRisk');
  String get coachSkillDiscipline => _v('coachSkillDiscipline');
  String get coachSkillReversal => _v('coachSkillReversal');
  String get coachSkillCutLosers => _v('coachSkillCutLosers');
  String get coachSkillLetWinners => _v('coachSkillLetWinners');
  String get coachRuleStopCoverage => _v('coachRuleStopCoverage');
  String get coachRuleRiskPerTrade => _v('coachRuleRiskPerTrade');
  String get coachRuleDrawdown => _v('coachRuleDrawdown');
  String get coachRulePlannedRr => _v('coachRulePlannedRr');
  String get coachRuleExitEfficiency => _v('coachRuleExitEfficiency');
  String get coachRulePayoff => _v('coachRulePayoff');
  String get coachRuleEntryTiming => _v('coachRuleEntryTiming');
  String get coachRuleStopWidened => _v('coachRuleStopWidened');
  String get coachRuleRevenge => _v('coachRuleRevenge');
  String get coachRuleOvertrading => _v('coachRuleOvertrading');
  String get coachRuleNews => _v('coachRuleNews');
  String get coachRuleReturn => _v('coachRuleReturn');
  String get subsWontRenew => _v('subsWontRenew');
  // R6e
  String get postVisibilityRejected => _v('postVisibilityRejected');
  String subsRenews(String date) => _f('subsRenews', {'date': date});
  String subsEnds(String date) => _f('subsEnds', {'date': date});
  String subsTrialEnds(String date) => _f('subsTrialEnds', {'date': date});
  String subsOverdueSince(String date) => _f('subsOverdueSince', {'date': date});
  String subsEnded(String date) => _f('subsEnded', {'date': date});
  String subsSince(String date) => _f('subsSince', {'date': date});
  String get subsStatusActive => _v('subsStatusActive');
  String get subsStatusTrialing => _v('subsStatusTrialing');
  String get subsStatusPastDue => _v('subsStatusPastDue');
  String get subsStatusCanceled => _v('subsStatusCanceled');
  String get subsStatusExpired => _v('subsStatusExpired');
  String get subsFilterAll => _v('subsFilterAll');
  String get subsEmptyActive => _v('subsEmptyActive');
  String get subsEmptyTrialing => _v('subsEmptyTrialing');
  String get subsEmptyPastDue => _v('subsEmptyPastDue');
  String get subsEmptyCanceled => _v('subsEmptyCanceled');
  String get subsEmptyExpired => _v('subsEmptyExpired');
  String get subsEmptyAll => _v('subsEmptyAll');
  String get subsEmptyAllBody => _v('subsEmptyAllBody');
  String get subsEmptyFilterBody => _v('subsEmptyFilterBody');
  String get subsOfflineTitle => _v('subsOfflineTitle');
  String get subsLoadError => _v('subsLoadError');
  String get subsLoading => _v('subsLoading');
  String get subsForbiddenTitle => _v('subsForbiddenTitle');
  String get subsForbiddenBody => _v('subsForbiddenBody');
  String get subsMoreFailed => _v('subsMoreFailed');
  String subsPlanSpoken(String plan) => _f('subsPlanSpoken', {'plan': plan});
  String get subsOpenHint => _v('subsOpenHint');
  String telegramWaiting(String time) => _f('telegramWaiting', {'time': time});
  String get telegramWaitingSpoken => _v('telegramWaitingSpoken');
  String get telegramLinkLabel => _v('telegramLinkLabel');
  String get telegramCopyLink => _v('telegramCopyLink');
  String get telegramLinkCopied => _v('telegramLinkCopied');
  String get notifSendTest => _v('notifSendTest');
  String get notifSendTestTelegram => _v('notifSendTestTelegram');
  String get notifSendTestEmail => _v('notifSendTestEmail');
  String get notifTestSentTelegram => _v('notifTestSentTelegram');
  String get notifTestSentEmail => _v('notifTestSentEmail');
  String get notifTestLinkFirst => _v('notifTestLinkFirst');
  String get notifTestUnavailable => _v('notifTestUnavailable');
  String get notifTestFailed => _v('notifTestFailed');
  String get notifTestWait => _v('notifTestWait');
}

class _AppLocalizationsDelegate
    extends LocalizationsDelegate<AppLocalizations> {
  const _AppLocalizationsDelegate();

  @override
  bool isSupported(Locale locale) =>
      AppLocalizations.supportedLocales.any((l) => l.languageCode == locale.languageCode);

  @override
  Future<AppLocalizations> load(Locale locale) {
    return SynchronousFuture<AppLocalizations>(AppLocalizations(locale));
  }

  @override
  bool shouldReload(_AppLocalizationsDelegate old) => false;
}
