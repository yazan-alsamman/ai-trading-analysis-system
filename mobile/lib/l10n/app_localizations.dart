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

      // Markets (redesign 2026-10)
      'selected': 'Selected',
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
      'appearanceSubtitle': 'Light, dark, or follow your device',
      'editProfileHint': 'Edit profile',
      'loggingOut': 'Logging out…',
      'offlineBannerTitle': 'You’re offline',
      'offlineBannerBody': 'Showing the last received data.',
      'developer': 'Developer',

      // FX sessions (redesign 2026-10)
      'directionLong': 'Long',
      'directionShort': 'Short',
      'directionNeutral': 'Neutral',
      // Home + Market (redesign 2026-10, stage A)
      'ohlcOpen': 'Open',
      'ohlcHigh': 'High',
      'ohlcLow': 'Low',
      'ohlcClose': 'Close',
      'watchlistEmpty': 'Gold isn’t available right now',
      'watchlistEmptyBody': 'The server didn’t list the gold instrument. Try again in a moment.',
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
      'workspaceLabel': 'Workspace: {name}',
      'workspacePickerTitle': 'Workspaces',
      'workspacePickerNote': 'Synced with your workspaces on the web. Only the timeframe, chart type and indicators this chart can show are used.',
      'workspaceDefault': 'Default',
      'done': 'Done',
      'chartEmpty': 'No price history for this timeframe yet.',
      'chartError': 'The chart could not be loaded.',
      'chartLabel': '{symbol} {timeframe} chart. Last price {price}, {change} over the visible candles. High {high}, low {low}.',
      'zoneEntry': 'Entry',
      'zoneTarget': 'Target',
      'zoneStop': 'Stop',
      'probabilityCaption': 'chance the target is reached before the stop',
      'riskRewardLabel': 'Reward : risk',
      'validUntil': 'Valid until {time}',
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
      'alertActive': 'Active',
      'alertPaused': 'Paused',
      'alertTriggered': 'Triggered',
      'alertPause': 'Pause',
      'alertResume': 'Resume',
      'alertDelete': 'Delete',
      'alertDeleted': 'Alert deleted',
      'alertRestoreInexact': 'Couldn\'t restore the alert as it was.',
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
      'sourceUnavailable': 'Not connected',
      'directionUp': 'Up',
      'directionDown': 'Down',
      'directionFlat': 'Unchanged',
      'tryAgain': 'Try again',
      'pickerInterrupted': 'The last file or photo picker didn’t finish. Please try again.',
      'somethingWentWrong': 'Something went wrong',
      'loading': 'Loading',
      'showPassword': 'Show password',
      'hidePassword': 'Hide password',
      // Profile + Settings (redesign 2026-10, stage B)
      'passwordAndSecurity': 'Password & security',
      'passwordAndSecuritySubtitle': 'Change your password',
      'settings': 'Settings',
      'settingsSubtitle': 'Appearance, language, low data mode',
      // AUD1a: ساعة الجهاز + WebView قديم + ردود أكتر
      'secureConnectionFailedTitle': 'Couldn’t connect securely',
      'checkDeviceDateTimeHint': 'Check your phone’s date and time, then try again.',
      'apiErrCertificate': 'Couldn’t connect securely. Check your phone’s date and time, then try again.',
      'webViewOldHint': 'Pages may not show correctly. Update Android System WebView from Google Play.',
      'webViewUpdate': 'Update',
      'webViewHintDismiss': 'Dismiss',
      'webViewUpdateFailed': 'Couldn’t open Google Play.',
      'commentsShowMoreReplies': 'Show more replies',
      'helpAndAbout': 'Help & about',
      'helpAndAboutSubtitle': 'Questions, legal and app version',
      'save': 'Save',
      'changePhoto': 'Change photo',
      'discardChangesTitle': 'Discard changes?',
      'discardChangesBody': 'Your edits to your profile will be lost.',
      'discard': 'Discard',
      'keepEditing': 'Keep editing',
      'changePasswordIntro': 'Enter your current password, then choose a new one.',
      'riskLimits': 'Risk limits',
      'riskPerTradeLabel': 'Risk per trade',
      'riskDailyLabel': 'Daily loss limit',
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
      'faqAccuracyQ': 'How accurate is the model?',
      'faqAccuracyA': 'Signals shows the share of past signals that reached the target before the stop, and how many signals that share is based on. Past accuracy is not a promise of future results.',
      'thirdPartyNotices': 'Third-party notices',
      'thirdPartyNoticesSubtitle': 'Open-source licences, fonts included',
      'versionLine': 'Version {version} ({build})',
      'legalDataTitle': 'Data on this phone',
      'legalUpdated': 'Last updated 25 October 2026',
      'legalRiskIntro': 'Please read this before using any analysis in the app. It explains what the app does, what it does not do, and the limits of everything it shows.',
      'legalRisk1Title': '1. What the app is',
      'legalRisk1Body': 'AI Trading Assistance is a research and decision-support tool for gold (XAU/USD). It shows charts, a model’s assessment and position-sizing calculations based on figures you enter. It is not financial advice, it is not a broker, and it never places, changes or closes trades. Any trading decision, and its consequences, are yours.',
      'legalRisk2Title': '2. Trading risk',
      'legalRisk2Body': 'Trading gold carries a high level of risk and may not suit everyone. Leveraged products can lose value quickly. Do not trade money you cannot afford to lose. A stop-loss is an instruction, not a promise: prices can gap past it. An entry zone is an area of interest, and an order there may not be filled.',
      'legalRisk3Title': '3. Model outputs are estimates',
      'legalRisk3Body': 'The probability is the model’s estimate that the target is reached before the stop. It can be wrong, and it is not a prediction that something will happen. The reasons shown explain the output; they do not prove the market will follow.',
      'legalRisk5Title': '4. Risk calculations depend on your inputs',
      'legalRisk5Body': 'Position size, money at risk and limit checks are calculated from the capital, risk percentage, entry and stop you enter, and assume the stop fills at its price. The app never guesses broker details: it shows size in units of the base asset, not lots, and does not calculate margin.',
      'legalRisk6Title': '5. About this document',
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
      'sizeTrade': 'Size this trade',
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
      'moodTitleWindow': 'Market mood · {period}',
      'moodLastPeriod': 'Last {period}',
      'moodNoGoldNews': 'No gold news right now',
      'sentimentPositive': 'Positive',
      'sentimentNegative': 'Negative',
      'sentimentLabel': 'News tone: {label}',
      'sentimentNote': 'The tone tag is a model’s reading of the text, not a price forecast.',
      'newsEmpty': 'No news right now',
      'newsEmptyBody': 'Pull down to check again.',
      'newsAllSources': 'All sources',
      'newsSourcesFilter': 'News source',
      'newsSourceEmpty': 'No news from this source right now. Choose another source or pull down to check again.',
      'headlineTitle': 'Headline impact on gold',
      'headlineHint': 'Paste one or more headlines to see their likely impact on gold',
      'headlineFieldLabel': 'Headlines, one per line',
      'headlineCounter': 'Headlines: {count}/{max}',
      'headlineTooMany': 'Up to {max} headlines at a time.',
      'headlineTooLong': 'Line {line} is longer than {max} characters.',
      'headlineCheck': 'Check impact',
      'headlineClear': 'Clear',
      'headlinePositive': 'Positive for gold',
      'headlineNegative': 'Negative for gold',
      'headlineNeutral': 'Neutral',
      'headlineModel': 'Model: {model}',
      'headlineModelNote': 'Estimate from a language model, not investment advice.',
      'headlineUnavailable': 'Headline check isn\'t available right now.',
      'headlineResults': 'Results',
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
      'chartStillAnalysing': 'Still analysing, this can take up to {duration}',
      'chartTakingLong': 'This is taking longer than expected',
      'chartCheckResult': 'Check result',
      'chartStored': 'Same image within 24 hours: saved result, not counted',
      'chartResultTitle': 'Chart analysis',
      'chartViewAnalysis': 'View analysis',
      'chartMore': 'More options',
      'chartDelete': 'Delete',
      'chartDeleteTitle': 'Delete this analysis?',
      'chartDeleteBody': 'This can\'t be undone.',
      'chartDeleted': 'Analysis deleted.',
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
      'postEdit': 'Edit post',
      'editPostTitle': 'Edit post',
      'postSaveChanges': 'Save changes',
      'postEdited': '(edited)',
      'postEditSaved': 'Changes saved',
      'postEditExpired': 'The editing period for this post has ended',
      'postEditRejected': 'This change can’t be saved as written. Check the text and links, then try again.',
      'postEditOffline': 'You’re offline. Your changes were not saved.',
      'postDiscardEditsTitle': 'Discard changes?',
      'postDiscardEditsBody': 'Your changes to this post will be lost.',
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
      'signalsOfflineAction': 'You’re offline. Try again when connected.',
      'signalPlanTitle': 'The plan',
      // Strategy (A3): method reasons, influence, request analysis
      // Strategy UI (A3b): method section, card line, Request analysis
      'strategyCardSummary': '{method} · {instruments}',
      'reasonsShowMore': 'More reasons ({count})',
      'reasonsShowLess': 'Fewer reasons',
      'backToSignals': 'Back to Signals',

      // Insights

      // Backtest
      // Workspaces (D4)
      'workspaces': 'Workspaces',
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
      'chatOptions': 'Chat options',
      'chatBlock': 'Block chat',
      'chatUnblock': 'Unblock',
      'chatBlockTitle': 'Block this chat?',
      'chatBlockBody': 'Neither side can send messages until it is unblocked.',
      'chatBlockConfirm': 'Block',
      'chatBlockedByMe': 'You blocked this chat',
      'chatBlockedByOther': 'This chat is blocked by the other side',
      'chatBlockedLabel': 'Blocked',
      'chatBlockedDone': 'Chat blocked',
      'chatUnblockedDone': 'Chat unblocked',
      'chatUnblockNotAllowed': 'Only the side that blocked this chat can unblock it.',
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
      'studioTitle': 'Expert studio',
      'studioSubtitle': 'Your profile, plans and earnings',
      'studioProfile': 'Profile',
      'studioProfileHint': 'What traders see on your page',
      'studioPlans': 'Subscription plans',
      'studioPlansHint': 'Up to 3 active plans',
      'studioEarnings': 'Earnings',
      'studioEarningsHint': 'Summary of demo payments',
      'studioOpenWeb': 'Open on web',
      'studioOpenWebHint': 'Opens Expert Studio in your browser app',
      'studioDemoBadge': 'Demo payments',
      'studioDemoNote': 'Payments are demo only. No real money is charged or paid out.',
      'studioCreateProfile': 'Create profile',
      'studioNoProfileTitle': 'No expert profile yet',
      'studioNoProfileBody': 'Create it so traders can find you and subscribe to your plans.',
      'studioHeadline': 'Headline',
      'studioHeadlineHint': 'One line about your trading',
      'studioCounter': '{count} / {max}',
      'studioCounterSpoken': '{count} of {max} characters',
      'studioBio': 'Bio',
      'studioBioHint': 'Markdown is supported',
      'studioPreview': 'Preview',
      'studioEditText': 'Edit',
      'studioBioEmpty': 'Nothing to preview yet.',
      'studioMarkets': 'Markets',
      'studioLanguages': 'Languages',
      'studioChatEnabled': 'Chat with subscribers',
      'studioChatEnabledHint': 'Subscribers on plans with chat can message you',
      'studioResponseHint': 'Usual reply time',
      'studioResponseHintHint': 'For example: within a few hours',
      'studioListed': 'Show the profile in the experts list',
      'studioListedHint': 'When off, your page is hidden from the experts list.',
      'studioSave': 'Save',
      'studioSaved': 'Saved.',
      'studioHeadlineRequired': 'Enter a headline.',
      'studioTooLong': 'Too long (at most {max}).',
      'studioDiscardBody': 'Your changes here will be lost.',
      'studioNewPlan': 'New plan',
      'studioEditPlan': 'Edit plan',
      'studioNoPlans': 'No plans yet',
      'studioNoPlansBody': 'Add a plan so traders can subscribe.',
      'studioActiveCount': '{count} of 3 active',
      'studioPlanLimit': 'At most 3 plans can be active.',
      'studioPlanName': 'Plan name',
      'studioPlanNameRequired': 'Enter a plan name.',
      'studioPlanDescription': 'Description (optional)',
      'studioPlanPrice': 'Price',
      'studioPlanPriceInvalid': 'Enter a price from 0 to 100,000 with up to 2 decimals.',
      'studioPlanCurrency': 'Currency',
      'studioPlanInterval': 'Billing period',
      'studioMonthly': 'Monthly',
      'studioYearly': 'Yearly',
      'studioLockedAfterCreate': 'Currency and billing period can’t be changed after the plan is created.',
      'studioTrialDays': 'Free trial (days)',
      'studioTrialInvalid': 'From 0 to 30 days.',
      'studioPerks': 'Included in the plan',
      'studioPlanActiveToggle': 'Plan is active',
      'studioPlanActiveToggleHint': 'Traders can subscribe to active plans',
      'studioStopPlan': 'Stop plan',
      'studioStopPlanTitle': 'Stop this plan?',
      'studioStopPlanBody': 'New traders can’t subscribe to it. Current subscriptions keep renewing at their price.',
      'studioPlanStopped': 'Plan stopped.',
      'studioPlanSaved': 'Plan saved.',
      'studioPriceChangeNote': 'A new price applies to new subscriptions and to each subscription from its next renewal.',
      'studioNeedProfileFirst': 'Create your expert profile first.',
      'studioPlanNotFound': 'This plan no longer exists.',
      'studioNotExpert': 'Expert studio is for expert accounts only.',
      'studioCheckFields': 'Some details weren’t accepted. Please check them.',
      'studioLoadError': 'This couldn’t be loaded.',
      'studioMrr': 'Monthly recurring revenue',
      'studioActiveSubscribers': 'Active subscribers',
      'studioChurn': 'Ended in the last 30 days',
      'studioChurnValue': '{pct} ({count})',
      'studioPlatformFee': 'Platform fee: {pct}',
      'studioMonths': 'By month',
      'studioMonthLine': 'Gross {gross} · Net {net} · Invoices: {count}',
      'studioRecentInvoices': 'Recent invoices',
      'studioNoEarnings': 'No payments yet',
      'studioNoEarningsBody': 'Demo payments from your subscribers show here.',
      'studioInvoicePaid': 'Paid',
      'studioInvoiceRefunded': 'Refunded',
      'studioInvoiceFailed': 'Failed',
      'studioInvoicePending': 'Pending',
      'studioEditInStudio': 'Edit your profile and plans',
      // Model forecast on the Market chart (H1)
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
      'pushWhyTitle': 'Why we ask',
      'pushWhyBody': 'Get alerts and AI setups even when the app is closed.',
      'pushWhyAlerts': 'Your price alerts when a level is reached',
      'pushWhyOpportunities': 'New AI setups for what you follow',
      'pushWhyControl': 'You choose the kinds here and can turn Push off any time.',
      'pushWhyNote': 'Notifications can arrive late or not at all, so check the app for the latest.',
      'pushWhyContinue': 'Continue',
      'pushWhyNotNow': 'Not now',
      'pushTurnedOn': 'Push notifications on',
      'pushAllowHint': 'Allow notifications to get them on this phone.',
      'pushAllow': 'Allow',
      'pushDeniedHint': 'Notifications are off for this app on this phone.',
      'pushOpenSettings': 'Open settings',
      'pushOpenSettingsFailed': 'Couldn’t open Settings. Turn on notifications for this app in your phone’s Settings.',
      'notifSendTestPush': 'Send a test notification to this phone',
      'notifTestSentPush': 'Test sent. It appears on this phone in a moment.',
      'pushTestArrived': 'Test notification arrived on this phone.',
      'pushNoticeOpen': 'Open',
      'pushChannelName': 'Alerts and AI setups',
      'pushChannelDescription': 'Price alerts, AI setups, messages and account notices.',
      'aiSetupsTitle': 'AI setups · {symbol} · {timeframe}',
      'aiGoldName': 'gold',
      'aiFollowGold': 'Notify me of new gold setups',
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
      'aiSetupLineBuy': 'AI setup: Buy gold',
      'aiSetupLineSell': 'AI setup: Sell gold',
      'aiSetupLineView': 'View',
      'goldName': 'Gold',
      'goldPriceSpoken': '{price} US dollars',
      'change24hSpokenUp': 'up {value} percent in 24 hours',
      'change24hSpokenDown': 'down {value} percent in 24 hours',
      'goldRange24h': '24h range {low} – {high}',
      'change24hSpokenFlat': 'unchanged in 24 hours',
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
      'aiSizeNotFeasible': 'This size is not possible with your account.',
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
      'aiPeriodLabel': 'Period',
      'aiPeriod30d': '30 days',
      'aiPeriod90d': '90 days',
      'aiPeriodAll': 'All',
      'aiStatHitRate': 'Hit rate',
      'aiHitRateSpoken': 'Hit rate, {value}',
      'aiHitRateLower': 'At least {value} with {confidence} confidence',
      'aiHitRateNone': 'No setup has reached its target or stop yet.',
      'aiHitRateHelp': 'What does this mean?',
      'aiHitRateHelpTitle': 'How to read the hit rate',
      'aiHitRateHelpRate': 'The hit rate is the share of setups that reached the target before the stop. Expired setups are not counted in it.',
      'aiHitRateHelpLower': 'With few setups, the real rate can be lower than the one shown. "At least" is the lowest rate that still fits these results with {confidence} confidence (the Wilson lower bound).',
      'aiHitRateHelpSample': 'The more setups close, the closer this floor gets to the hit rate. With fewer than {count} setups that reached the target or stop, the results are marked "Small sample".',
      'aiHitRateHelpServer': 'Every number is computed on the server from all resolved AI setups in the chosen period, not only the setups listed below.',
      'aiStatsEmpty': 'No AI setups in this period.',
      'aiStatsError': 'Couldn’t load AI performance.',
      'aiStatsUnavailable': 'AI performance isn’t available on the server right now. Please try again later.',
      'aiPastSetupSpoken': 'Past setup',
      'aiSetupOpened': 'Opened {time}',
      'aiSetupClosed': 'Closed {time}',
      'aiUnavailableTitle': 'AI setups are not available',
      'aiUnavailableBody': 'Gold setups found by the platform’s AI appear here when the service is connected.',
      'exitTime': 'time',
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
      'loginWithCode': 'Sign in with a WhatsApp code',
      'loginCodeTitle': 'Sign in with WhatsApp',
      'loginCodeSubtitle': 'We’ll send a 5-digit code to the WhatsApp number verified on your account.',
      'loginCodePhoneLabel': 'WhatsApp number',
      'loginCodeSend': 'Send code',
      'loginCodeSendIn': 'Send code in {time}',
      'loginCodeUsePassword': 'Use email and password',
      'otpLoginCodeTitle': 'Enter your sign-in code',
      'otpLoginChangeNumber': 'Change number',
      'otpLoginNote': 'The code arrives on WhatsApp only if this number is verified on an account.',
      'otpLoginUnavailable': 'Sign-in with a WhatsApp code isn’t available right now. Log in with your email and password.',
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
      'coachAccountLine': 'Account {balance} · leverage {leverage}',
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
      'coachClosePart': 'Close part',
      'coachClosePartHint': 'Securing part of a winner at 1R or more, or moving the stop to your entry, scores under trade management.',
      'coachLotsToClose': 'Lots to close (of {total})',
      'coachPartOf': 'part of #{id}',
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
      'coachReportRewrite': 'Write the report again',
      'coachReportStillTemplate': 'The AI model didn\'t answer, so the report still comes from the template. Try again later.',
      'coachReportLimited': 'The report can\'t be rewritten right now. Please try again in a little while.',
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
      'labTitle': 'Strategy lab',
      'labRuleBased': 'Rule-based · not AI',
      'labOpen': 'Open strategy lab',
      'labIntro': 'Test the server’s built-in rules on past gold candles. The server finds every signal and runs every test.',
      'labStrategy': 'Strategy',
      'labChooseStrategy': 'Choose a strategy',
      'labChangeStrategy': 'Change strategy',
      'labParameters': 'Parameters',
      'labResetDefaults': 'Reset to defaults',
      'labParamRange': 'Between {min} and {max}',
      'labParamErrNumber': 'Enter a number',
      'labParamErrInteger': 'Enter a whole number',
      'labParamErrRange': 'Must be between {min} and {max}',
      'labParamErrFastSlow': 'Fast must be smaller than slow',
      'labParamErrOversold': 'Oversold must be below overbought',
      'labFixParams': 'Fix the parameters to see the signal and run a test.',
      'labCurrentSignal': 'Current signal',
      'labSignalBuy': 'Buy',
      'labSignalSell': 'Sell',
      'labSignalNone': 'No signal',
      'labSignalOnCandle': 'On the {time} candle',
      'labSignalNoneDetail': 'Nothing on the last closed candle',
      'labLastSignal': 'Last signal: {side} · {time}',
      'labMarketClosedBasis': 'Market closed · based on the last closed candle',
      'labMarkersSpoken': '{count} signals marked on the chart',
      'labBacktest': 'Backtest',
      'labRange': 'Period',
      'labRange1m': '1 month',
      'labRange3m': '3 months',
      'labRange6m': '6 months',
      'labRange1y': '1 year',
      'labRangeNotOn1m': '{range}: Not available on 1-minute candles',
      'labRangeSwitched': '{from} isn\'t available on 1-minute candles, so the period is now {to}.',
      'labGoldDataStarts': 'Gold data starts on {date}',
      'labRun': 'Run backtest',
      'labQuota': '{left} of {limit} backtests left today',
      'labRules': 'Fills at the next candle open; if stop and target are hit in the same candle, the stop counts; gold cost {cost} per unit.',
      'labPastNotPromise': 'Past results, not a promise',
      'labQueued': 'Queued',
      'labRunning': 'Running · {progress}',
      'labRunningHint': 'The server is testing. You can leave this screen; the test keeps running.',
      'labQueueLong': 'Waiting for the server to start this backtest…',
      'labKeepWaiting': 'Keep waiting',
      'labQueueGaveUp': 'The server hasn’t started it yet. Try again later.',
      'labQueueGaveUpHint': 'It stays in Past backtests.',
      'labCancel': 'Cancel backtest',
      'labCancelled': 'Backtest cancelled',
      'labFailed': 'The backtest failed.',
      'labLimitRunning': 'You already have {count} backtests running. Wait for one to finish or cancel it.',
      'labLimitDaily': 'Daily limit reached ({limit} backtests). Try again after {time}.',
      'labLimitDailyShort': 'Daily backtest limit reached. Try again after {time}.',
      'labOffline': 'You’re offline. Backtests need a connection.',
      'labResults': 'Results',
      'labStatTrades': 'Trades',
      'labStatWinRate': 'Win rate',
      'labStatReturn': 'Total return',
      'labStatAvgTrade': 'Average per trade',
      'labStatDrawdown': 'Max drawdown',
      'labStatProfitFactor': 'Profit factor',
      'labStatTradesSpoken': '{value} trades',
      'labStatWinRateSpoken': 'Win rate {value}',
      'labStatReturnSpoken': 'Total return {value}',
      'labStatAvgTradeSpoken': 'Average per trade {value}',
      'labStatDrawdownSpoken': 'Maximum drawdown {value}',
      'labStatProfitFactorSpoken': 'Profit factor {value}',
      'labCompare': 'Compare',
      'labCompareSelected': '{count} of {max} selected',
      'labCompareGo': 'Compare',
      'labCompareHint': 'Choose 2 to 6 completed backtests.',
      'labCompareOnlyCompleted': 'Only completed backtests can be compared',
      'labCompareSelectedSpoken': 'Selected for comparison',
      'labCompareTitle': 'Compare backtests',
      'labCompareMetric': 'Metric',
      'labCompareStrategy': 'Strategy',
      'labCompareSettings': 'Settings',
      'labComparePeriod': 'Period',
      'labCompareBest': 'best in this row',
      'labCompareNoTrades': 'No trades',
      'labCompareBestNote': '★ Best value in each row. Past results are not a promise of future results.',
      'labCompareChartTitle': 'Equity, starting at 100',
      'labCompareChartHint': 'Each line starts at 100, so different account sizes compare fairly.',
      'labCompareChartSpoken': 'Equity chart with {count} lines, each starting at 100. {lines}',
      'labCompareLineSpoken': '{name} ends at {value}',
      'labCompareNotCompleted': 'One of these backtests is not completed yet. Please choose completed ones only.',
      'labCompareNotFound': 'One of these backtests is no longer available.',
      'labCompareError': 'The comparison could not be loaded.',
      'labFeatureOff': 'Backtests are not available on the server right now.',
      'labExportCsv': 'Export trades (CSV)',
      'labExportOffline': 'Connect to the internet to export the trades.',
      'labExportNotFound': 'This backtest is no longer available.',
      'labExportFailed': 'The trades could not be exported. Please try again.',
      'labEquity': 'Equity curve',
      'labEquitySpoken': 'Equity from {start} on {startDate} to {end} on {endDate}. Lowest {low} on {lowDate}, highest {high} on {highDate}.',
      'labEquityStart': 'Start {value}',
      'labEquityEnd': 'End {value}',
      'labEquityHigh': 'High {value}',
      'labEquityLow': 'Low {value}',
      'labTrades': 'Trades',
      'labTradesEmpty': 'No trades in this period.',
      'labShowMoreTrades': 'Show more trades',
      'labTradesError': 'Couldn’t load the trades.',
      'labTradeWin': 'Win',
      'labTradeLoss': 'Loss',
      'labTradeEven': 'Even',
      'labTradeNumber': 'Trade {number}',
      'labTradeEntryAt': 'Entry {time} at {price}',
      'labTradeExitAt': 'Exit {time} at {price}',
      'labExitStop': 'Stop',
      'labExitTarget': 'Target',
      'labExitPartial': 'Partial target',
      'labExitTrailing': 'Trailing stop',
      'labExitBreakeven': 'Breakeven stop',
      'labExitOpposite': 'Opposite signal',
      'labExitTime': 'Time exit',
      'labExitEnd': 'End of data',
      'labPastBacktests': 'Past backtests',
      'labPastEmpty': 'No backtests yet.',
      'labPastError': 'Couldn’t load your past backtests.',
      'labPastOffline': 'You’re offline. Past backtests will load when you’re back online.',
      'labStatusCompleted': 'Completed',
      'labStatusFailed': 'Failed',
      'labStatusCancelled': 'Cancelled',
      'labResultTitle': 'Backtest result',
      'labLastBacktest': 'Last backtest',
      'labLoadError': 'Couldn’t load the strategies.',
      'labOpensResult': 'Opens the result',
      'stratMaCrossover': 'Moving average crossover (EMA {fast} / {slow})',
      'stratRsiReversal': 'RSI reversal (RSI {length}, {oversold} / {overbought})',
      'stratMacdCross': 'MACD signal cross ({fast} / {slow} / {signal})',
      'stratBollinger': 'Bollinger band reversion ({length}, {std}σ)',
      'stratSupertrend': 'Supertrend flip (ATR {length} × {multiplier})',
      'stratDonchian': 'Donchian channel breakout ({length})',
      'stratMaCrossoverName': 'Moving average crossover',
      'stratRsiReversalName': 'RSI reversal',
      'stratMacdCrossName': 'MACD signal cross',
      'stratBollingerName': 'Bollinger band reversion',
      'stratSupertrendName': 'Supertrend flip',
      'stratDonchianName': 'Donchian channel breakout',
      'stratMaCrossoverDesc': 'Buy when the fast EMA crosses above the slow one; sell when it crosses below.',
      'stratRsiReversalDesc': 'Buy when RSI climbs back above oversold; sell when it falls back below overbought.',
      'stratMacdCrossDesc': 'Buy when the MACD line crosses above its signal line; sell when it crosses below.',
      'stratBollingerDesc': 'Buy when a close comes back inside the lower band; sell when it comes back inside the upper band.',
      'stratSupertrendDesc': 'Buy when Supertrend flips up; sell when it flips down.',
      'stratDonchianDesc': 'Buy on the first close above the channel high; sell on the first close below its low.',
      'paramFast': 'Fast EMA',
      'paramSlow': 'Slow EMA',
      'paramAdxMin': 'Minimum ADX',
      'paramRsiLength': 'RSI length',
      'paramOversold': 'Oversold level',
      'paramOverbought': 'Overbought level',
      'paramSignal': 'Signal EMA',
      'paramZeroFilter': 'Zero-line filter',
      'paramLength': 'Length',
      'paramStd': 'Standard deviations',
      'paramAtrLength': 'ATR length',
      'paramMultiplier': 'ATR multiplier',
      'paramChannelLength': 'Channel length',
      'paramVolumeFactor': 'Volume factor',
      'paramZeroFilterHelp': 'Only keep buys below the zero line and sells above it, turns after a real move',
      'labParamZeroOff': '0 turns this filter off',
      'labParamOff': 'Off',
      'stratCatTrend': 'Trend following',
      'stratCatMeanReversion': 'Mean reversion',
      'stratCatMomentum': 'Momentum',
      'stratCatBreakout': 'Breakout',
      'stratOutcomeRight': 'Right after {bars} candles',
      'stratOutcomeWrong': 'Wrong after {bars} candles',
      'reasonEmaCrossUp': 'Fast EMA crossed above the slow EMA',
      'reasonEmaCrossDown': 'Fast EMA crossed below the slow EMA',
      'reasonRsiUp': 'RSI came back above oversold',
      'reasonRsiDown': 'RSI came back below overbought',
      'reasonMacdUp': 'MACD crossed above its signal line',
      'reasonMacdDown': 'MACD crossed below its signal line',
      'reasonBbUp': 'Close came back above the lower band',
      'reasonBbDown': 'Close came back below the upper band',
      'reasonStUp': 'Supertrend flipped up',
      'reasonStDown': 'Supertrend flipped down',
      'reasonDcUp': 'Close broke above the channel high',
      'reasonDcDown': 'Close broke below the channel low',
      'myStrategies': 'My strategies',
      'myStrategiesCount': '{used} of {limit} strategies',
      'myStrategiesEmptyTitle': 'No strategies of your own yet',
      'myStrategiesEmptyBody': 'Build your own rules from indicators, for example “RSI 14 is below 30”, then test them on past gold prices.',
      'myStrategiesCreate': 'Create strategy',
      'myStrategiesLimitReached': 'You’ve reached the limit of {limit} strategies. Delete one to create another.',
      'myStrategiesError': 'Couldn’t load your strategies.',
      'myStrategiesOffline': 'You’re offline. Your strategies will load when you’re back online.',
      'myStrategiesNeedConnection': 'You’re offline. Creating, editing and deleting strategies needs a connection.',
      'myStrategyEdited': 'Edited {time}',
      'myStrategyInUse': 'In use',
      'myStrategyUse': 'Use in lab',
      'myStrategyEdit': 'Edit rules',
      'myStrategyRename': 'Rename',
      'myStrategyDuplicate': 'Duplicate',
      'myStrategyDelete': 'Delete',
      'myStrategyMore': 'More actions',
      'myStrategyDeleted': 'Strategy deleted',
      'myStrategyDuplicated': 'Copy created: {name}',
      'myStrategyRenamed': 'Name saved',
      'myStrategySaved': 'Strategy saved',
      'myStrategyActionFailed': 'Couldn’t do that. Try again.',
      'myStrategyUsedByComposite': 'This strategy is part of one of your combined strategies, so it can’t be deleted.',
      'myStrategyNotEditable': 'This strategy uses nested groups or combines strategies, so it can only be edited on the web. You can still test it here.',
      'myStrategyCantRun': 'This strategy can’t run right now.',
      'myStrategyRulesOffline': 'The rules will show when you’re back online.',
      'myStrategyRulesError': 'Couldn’t load the rules.',
      'myStrategyLabel': 'My strategy',
      'myStrategyRenameTitle': 'Rename strategy',
      'myStrategyOpensInLab': 'Uses it in the lab',
      'customStrategyFallbackName': 'Custom strategy',
      'labStrategyRules': 'Rules',
      'ruleEditorNewTitle': 'New strategy',
      'ruleEditorEditTitle': 'Edit strategy',
      'ruleIntro': 'Rules run on closed candles. A signal appears on the candle where the rule becomes true.',
      'ruleName': 'Name',
      'ruleNameHelp': 'Up to 60 characters',
      'ruleType': 'Type',
      'ruleSignals': 'Signals',
      'ruleSidesBoth': 'Both',
      'ruleBuyWhen': 'Buy when',
      'ruleSellWhen': 'Sell when',
      'ruleJoinAll': 'All are true (AND)',
      'ruleJoinAny': 'Any is true (OR)',
      'ruleAddCondition': 'Add condition',
      'ruleNoConditions': 'Add at least one condition.',
      'ruleSummaryTitle': 'Summary',
      'ruleSummaryEmpty': 'Add conditions to see the whole rule here.',
      'ruleSave': 'Save strategy',
      'ruleMoveUp': 'Move up',
      'ruleMoveDown': 'Move down',
      'ruleRemove': 'Remove',
      'ruleEditCondition': 'Edit condition',
      'ruleNewCondition': 'New condition',
      'ruleConditionN': 'Condition {n}',
      'ruleSaveFailed': 'Couldn’t save the strategy.',
      'ruleFixErrors': 'Check the highlighted fields.',
      'ruleVersionConflict': 'This strategy was changed on another device. Reload it, then apply your change again.',
      'ruleReload': 'Reload',
      'ruleSchemaError': 'Couldn’t load the strategy builder.',
      'ruleEditorOffline': 'You’re offline. Saving needs a connection; your changes stay here.',
      'ruleEditorOfflineNoData': 'You’re offline. The strategy builder needs a connection.',
      'ruleDiscardBody': 'Your changes to this strategy will be lost.',
      'ruleOperator': 'Condition',
      'ruleLeft': 'Value',
      'ruleRight': 'Compared with',
      'ruleLower': 'From',
      'ruleUpper': 'To',
      'ruleBars': 'Candles in a row',
      'ruleOperandIndicator': 'Indicator',
      'ruleOperandPrice': 'Price',
      'ruleOperandNumber': 'Number',
      'ruleOutput': 'Line',
      'ruleShift': 'Candles ago',
      'ruleShiftHelp': '0 = the current candle',
      'ruleMultiplier': 'Multiplier',
      'ruleMultiplierHelp': '1 = the value as it is',
      'ruleDone': 'Done',
      'ruleOpGt': 'is above',
      'ruleOpLt': 'is below',
      'ruleOpGte': 'is at or above',
      'ruleOpLte': 'is at or below',
      'ruleOpCrossAbove': 'crosses above',
      'ruleOpCrossBelow': 'crosses below',
      'ruleOpBetween': 'is between',
      'ruleOpRising': 'is rising',
      'ruleOpFalling': 'is falling',
      'ruleSentGt': '{a} is above {b}',
      'ruleSentLt': '{a} is below {b}',
      'ruleSentGte': '{a} is at or above {b}',
      'ruleSentLte': '{a} is at or below {b}',
      'ruleSentCrossAbove': '{a} crosses above {b}',
      'ruleSentCrossBelow': '{a} crosses below {b}',
      'ruleSentBetween': '{a} is between {lower} and {upper}',
      'ruleSentRising': '{a} is rising over {bars}',
      'ruleSentFalling': '{a} is falling over {bars}',
      'ruleSentBuy': 'Buy when {rules}',
      'ruleSentSell': 'Sell when {rules}',
      'ruleAnd': 'and',
      'ruleOr': 'or',
      'ruleCandles1': '1 candle',
      'ruleCandles2': '2 candles',
      'ruleCandlesFew': '{n} candles',
      'ruleCandlesMany': '{n} candles',
      'ruleTimes': '{m} × {x}',
      'ruleAgo': '{x}, {n} ago',
      'ruleErrRequired': 'Required',
      'ruleErrChooseType': 'Choose a type.',
      'ruleErrNameTaken': 'You already have a strategy with this name.',
      'ruleErrTooLong': 'At most {max} characters',
      'ruleErrTooMany': 'At most {max} conditions in one strategy.',
      'ruleErrUnknownIndicator': 'This indicator isn’t available.',
      'ruleErrOutput': 'Choose a line.',
      'ruleErrLowerUpper': '“From” must not be above “To”.',
      'ruleErrRow': 'Fix this condition.',
      'tradingGroup': 'Trading',
      'riskLimitsRowHint': 'Account size and risk per trade',
      'riskLimitsNotSet': 'Not set yet',
      'riskIntroTitle': 'Set your risk limits',
      'riskIntroBody': 'Tell us your account size and how much of it you’re ready to risk. We use them to estimate a position size on AI setups. We never connect to your broker.',
      'riskSetMine': 'Set my limits',
      'riskFormIntro': 'Saved to your account and used to estimate a position size on AI setups.',
      'riskAccountLabel': 'Account size',
      'riskAccountHelper': 'The balance you trade with, in {currency}. We never connect to your broker.',
      'riskPerTradeUnit': '% of account per trade',
      'riskDailyUnit': '% of account per day',
      'riskDrawdownLabel': 'Maximum drawdown',
      'riskDrawdownUnit': '% of account below its highest point',
      'riskLeverageLabel': 'Leverage',
      'riskLeverageUnit': 'Used for the margin of AI setups. {ratio} = {n}.',
      'riskErrRequired': 'Enter a number',
      'riskErrRange': 'Enter a number above 0, up to {max}',
      'riskErrServer': 'Some values were not accepted. Check them and try again.',
      'riskSaveFailed': 'Your limits couldn’t be saved. Try again.',
      'riskOfflineLine': 'You’re offline. These are your last loaded limits.',
      'riskOfflineSave': 'Saving your risk limits needs a connection.',
      'riskOfflineNoData': 'Your risk limits will load when you’re back online.',
      'riskLoadError': 'Your risk limits couldn’t be loaded.',
      'riskFooter': 'Used only to estimate a position size. The app never places trades.',
      'sizeSetLimitsLine': 'Set your risk limits to see a position size for this setup',
      'sizeSetAction': 'Set',
      'sizeInputs': '{pct} of {balance}, stop {distance} away',
      'sizeEstimateNote': 'Estimate from your risk limits, not advice',
      'sizeEditLimits': 'Edit my limits',
      'sizeBelowMinimum': 'Below the minimum lot for this risk',
      'sizeDailyReached': 'Your daily loss limit is reached. No new trade today.',
      'sizeDrawdownReached': 'Your maximum drawdown is reached. No new trade for now.',
      'sizeSpoken': 'Position size estimate: {lots} lots, {risk} at risk',
      'sizeOfflineNoSpec': 'Connect to see the size for this setup.',
      // R9b: number + unit templates (one per unit; {pct} = "1%" as one piece)
      'unitUsd': '{amount} USD',
      'unitMoney': '{amount} {code}',
      'unitUsdName': 'USD',
      'unitPctPerTrade': '{pct} per trade',
      'unitPctPerDay': '{pct} a day',
      'unitPctBelowPeak': '{pct} below the peak',
      'unitLeverage': '1:{n}',
      'unitLots': '{lots} lots',
      'unitMinutes': '{n} minutes',
      'unitDays': '{n} days',
      'unitPricePerMonth': '{amount} / month',
      'unitPricePerYear': '{amount} / year',
      // MOBILE-TRADER-REPORT l10n (engine labels from ai-service/app/trader/config/narrative_v1.toml)
      'trTitle': 'Analyse my trades',
      'trLinkHint': 'Upload your MT5 history report and see how you trade',
      'trLinkOpen': 'Analyse my trades. Opens your saved reports',
      'trListTitle': 'My trades',
      'trListIntro': 'Upload the History report you export from MT5. We analyse your gold trades and show a trader report. Reports are saved on this phone only.',
      'trNewAnalysis': 'Analyse a new report',
      'trHowToExport': 'How to export the report from MT5',
      'trSavedReports': 'Saved on this phone',
      'trSwipeHint': 'Swipe a report to delete it.',
      'trDeleteAction': 'Delete report',
      'trDeleted': 'Report deleted',
      'trEmptyTitle': 'No reports yet',
      'trEmptyBody': 'Export your History report from MT5, then analyse it here.',
      'trListError': 'Your saved reports couldn\'t be read.',
      'trAnalysedOn': 'Analysed {date}',
      'trWithheld': 'Withheld',
      'trNoScore': 'No score',
      'trGrade': 'Grade {grade}',
      'trPeriod': '{from} – {to}',
      'trPeriodUnknown': 'Period not known',
      'trHelpTitle': 'Export your History report',
      'trHelpIntro': 'The analysis needs the History report file from MetaTrader 5, as HTML or Excel (.xlsx).',
      'trHelpDesktopTitle': 'On a computer (MT5 desktop)',
      'trHelpDesktop1': 'Open the Toolbox (Ctrl+T) and choose the History tab.',
      'trHelpDesktop2': 'Right-click the list and choose Positions.',
      'trHelpDesktop3': 'Right-click again and pick the period, for example All History.',
      'trHelpDesktop4': 'Right-click, choose Report, then HTML or Open XML (MS Office Excel 2007).',
      'trHelpDesktop5': 'Save the file and send it to your phone, for example by email or cloud storage.',
      'trHelpMobileTitle': 'On this phone',
      'trHelpMobile1': 'The MT5 mobile app can\'t save this report as a file. Export it on a computer, or ask your broker for the History report file.',
      'trHelpMobile2': 'Save the file in Files, Downloads or your cloud drive.',
      'trHelpMobile3': 'Tap “Analyse a new report” and choose the file.',
      'trHelpNote': 'Files up to {size}. Only gold trades are analysed. The file is not stored on our servers.',
      'trFileWrongType': 'Choose an .html, .htm or .xlsx file exported from MT5.',
      'trFileNotReport': 'This file doesn\'t look like an MT5 report.',
      'trFileUnreadable': 'The file couldn\'t be read. Try again or choose another file.',
      'trConfirmTitle': 'Analyse this report?',
      'trConfirmNotStored': 'Your report is not stored on our servers.',
      'trConfirmSavedHere': 'The result is saved on this phone only.',
      'trConfirmGoldOnly': 'Only gold ({symbol}) is analysed.',
      'trConfirmDuration': 'The analysis can take up to a minute.',
      'trAnalyse': 'Analyse',
      'trAnalysingTitle': 'Analysing',
      'trStepUploading': 'Uploading…',
      'trStepAnalysing': 'Analysing, this can take up to a minute',
      'trAnalysingNote': 'You can cancel at any time. Nothing is saved until the report is ready.',
      'trNoFileTitle': 'No file chosen',
      'trPickAnother': 'Choose another file',
      'trBackToList': 'Back to my trades',
      'trSaveFailed': 'The report was analysed but couldn\'t be saved on this phone.',
      'trErrTitle': 'Analysis failed',
      'trErrFileTitle': 'This file can\'t be analysed',
      'trErrOfflineTitle': 'You\'re offline',
      'trErrUnavailableTitle': 'Analysis not available',
      'trErrBusyTitle': 'Service busy',
      'trErrNotConfigured': 'Trade analysis isn\'t available right now.',
      'trErrInvalid': 'The upload wasn\'t accepted. Choose the file again.',
      'trErrTooLarge': 'The file is too large. The limit is {size}.',
      'trErrUnsupported': 'This isn\'t a readable MT5 History report (.html, .htm or .xlsx).',
      'trErrBusy': 'Every analysis slot is busy. Try again shortly.',
      'trErrBusyWait': 'Every analysis slot is busy. Try again in {time}.',
      'trErrAnalysisTimeout': 'The analysis took too long. Try again later.',
      'trErrFailed': 'The report couldn\'t be analysed.',
      'trErrUnavailable': 'The analysis service can\'t be reached right now.',
      'trErrSession': 'Your session ended. Sign in again.',
      'trErrForbidden': 'Your account can\'t use this feature.',
      'trErrOffline': 'Nothing was sent. Connect and try again.',
      'trErrTimeout': 'The connection took too long.',
      'trErrGeneric': 'Something went wrong.',
      'trReportTitle': 'Trader report',
      'trSavedNotice': 'Saved on this phone. You\'ll find it in My trades.',
      'trReportMissingTitle': 'Report not found',
      'trReportMissingBody': 'It may have been deleted from this phone.',
      'trFinalScore': 'Final score',
      'trRuleScore': 'Rule score',
      'trFinalScoreSpoken': '{score} out of 100, grade {grade}',
      'trRuleScoreSpoken': '{score} out of 100',
      'trBand': 'Confidence band {low} to {high}',
      'trNoBand': 'Couldn\'t calculate a confidence band for this history',
      'trNoBandFewDays': 'Couldn\'t calculate a confidence band: it needs at least {n} trading days',
      'trConfidenceLow': 'Fewer than {n} closed trades, so confidence in the score is low',
      'trConfidenceFull': 'Enough closed trades for the score',
      'trWithheldTitle': 'Final score withheld',
      'trWithheldBody': 'Price data was missing for part of this history, so the outcome and final scores aren\'t given. The rule score is still valid.',
      'trPriceCoverage': 'Trades with price data: {pct}',
      'trNotScoredTitle': 'Not enough trades for a score',
      'trNotScoredBody': 'A score needs at least {n} closed gold trades in the report.',
      'trNotScoredOther': 'No final score could be computed for this history.',
      'trRuleScoreLine': 'Rule score {score}',
      'trOutcomeScoreLine': 'Outcome score {score}',
      'trTradesCount': '{n} closed gold trades',
      'trAxisUnavailable': 'Not available',
      'trAxisOther': 'Other part of the score',
      'trTypeTitle': 'Trader type',
      'trTypeProbability': 'Probability {pct}',
      'trTypeClosest': 'Closest: {type} ({pct})',
      'trUnclear': 'Unclear',
      'trUnclearLow': 'No type has a high enough probability.',
      'trUnclearOod': 'This history is unlike the histories the model learned from.',
      'trUnclearOther': 'The type isn\'t clear for this history.',
      'trTypeInsufficient': 'The trader type needs at least {n} closed trades.',
      'trTypeNoPrices': 'Estimated without price features.',
      'trStyleChange': 'Your recent trades look more like {recent} than your earlier ones ({early}).',
      'trTypeNote': 'Estimated by a model trained on simulated traders.',
      'trShowTypes': 'Show all 8 types',
      'trHideTypes': 'Hide the types',
      'trTypeMixed': 'Mixed profile',
      'trTypeOther': 'Other type',
      'trWeakTitle': 'Weak points',
      'trWeakNone': 'No weak point passed the tests for this history.',
      'trWeakNotAssessed': 'Weak points need at least {n} closed trades.',
      'trWeakOther': 'A pattern in your trades',
      'trEvidenceTrades': '{n} trades',
      'trEvidenceNet': 'net {amount}',
      'trShareOfStart': '{pct} of the starting balance',
      'trMeanR': 'Average {r} per trade, against {rest} for your other trades',
      'trModelPoints': 'Lowers your outcome score by about {points} points compared with the average training trader.',
      'trSkipTitle': 'Without these trades (hindsight estimate)',
      'trBalanceChange': 'Final balance {after} instead of {before}',
      'trDrawdownChange': 'Largest drawdown {after} instead of {before}',
      'trSkipProfitable': 'These trades were profitable overall, so skipping them wouldn\'t help.',
      'trSkipNoBalance': 'Not computed: the report has no starting balance.',
      'trHindsightNote': 'Estimates for chosen trades are made after the fact, so they overstate the gain.',
      'trDetectorStatus': '{detector}: {status}',
      'trValidated': 'validated',
      'trValidatedCaveat': 'validated with a caveat',
      'trExperimental': 'experimental',
      'trValidationOther': 'check status unknown',
      'trCaveatLowRecall': 'may miss some cases',
      'trCaveatFalsePositives': 'may flag some cases by mistake',
      'trCaveatNotValidated': 'not validated yet',
      'trCaveatOther': 'read with care',
      'trDetectorOther': 'A pattern check',
      'trPossibleSign': 'A possible sign, not a certain finding.',
      'trSessionOther': 'one trading session',
      'trWeekdayOther': 'one weekday',
      'trNarrativeTitle': 'Explanation',
      'trNarrativeByModel': 'Written by a language model from this report\'s numbers.',
      'trNarrativeTemplate': 'Written from a fixed template using this report\'s numbers.',
      'trFallbackTimeout': 'The language model took too long, so a fixed template was used.',
      'trFallbackError': 'The language model wasn\'t available, so a fixed template was used.',
      'trFallbackRejected': 'The language model\'s text didn\'t pass the checks, so a fixed template was used.',
      'trNarrativeDisclosure': 'This explanation is written by an external language-model service. No account identifiers are sent to it.',
      'trWhatIfTitle': 'What if',
      'trNetChange': 'Net result {after} instead of {before}',
      'trTradesAffected': '{n} trades affected',
      'trWhatIfTooFew': 'Not computed: too few trades.',
      'trWhatIfUnavailable': 'Not available for this history.',
      'trWhatIfNote': 'Estimates: your other trades are assumed unchanged.',
      'trWarningsTitle': 'About the data',
      'trNoWarnings': 'No data problems were found.',
      'trOtherSymbols': '{n} trades on instruments other than {symbol} were not analysed.',
      'trInsufficientEvidence': '{n} items couldn\'t be assessed ({sources}).',
      'trInsufficientEvidenceTitle': '{n} items couldn\'t be assessed:',
      'trInsufficientGroup': '{group}: {reasons}.',
      'trGapPrices': 'not enough price data for this period',
      'trGapDays': 'it needs more trading days',
      'trGapTrades': 'it needs more trades',
      'trGapSpread': 'no spread data for these trades',
      'trGapClock': 'the report\'s time couldn\'t be matched to market time',
      'trGapCalendar': 'the news calendar doesn\'t cover this period',
      'trGapStop': 'some trades have no stop loss',
      'trGapCurrency': 'the account isn\'t in US dollars',
      'trGapOpen': 'some positions are still open',
      'trGapData': 'some data it needs isn\'t in the file',
      'trListSeparator': ', ',
      'trSourceProfile': 'trading profile',
      'trSourceRules': 'rules',
      'trSourceContext': 'market context',
      'trSourceOther': 'other',
      'trBalanceMismatch': 'The report\'s balance doesn\'t exactly match the sum of its deals.',
      'trIssueOther': 'A note about the report\'s data.',
      'trAboutTitle': 'About this report',
      'trPeriodLine': 'Period: {period}',
      'trAccountLine': 'Account {account}',
      'trSavedOnPhone': 'Saved on this phone only. The original file was not kept.',
      'trEngineLine': 'Engine {version}',
      'unitMegabytes': '{n} MB',
      'unitSeconds': '{n} seconds',
      'tr.type.conservative': 'Conservative',
      'tr.type.disciplined': 'Disciplined',
      'tr.type.aggressive': 'Aggressive',
      'tr.type.gambler': 'Gambler',
      'tr.type.revenge': 'Revenge',
      'tr.type.martingale': 'Martingale',
      'tr.type.overtrader': 'Overtrader',
      'tr.type.novice': 'Novice',
      'tr.axis.risk': 'Risk management',
      'tr.axis.discipline': 'Discipline',
      'tr.axis.psychology': 'Trading psychology',
      'tr.axis.entry_quality': 'Entry quality',
      'tr.axis.performance': 'Performance and edge',
      'tr.session.asia': 'the Asia session',
      'tr.session.london': 'the London session',
      'tr.session.london_new_york_overlap': 'the London and New York overlap',
      'tr.session.new_york': 'the New York session',
      'tr.session.late': 'the late session',
      'tr.weekday.mon': 'Monday',
      'tr.weekday.tue': 'Tuesday',
      'tr.weekday.wed': 'Wednesday',
      'tr.weekday.thu': 'Thursday',
      'tr.weekday.fri': 'Friday',
      'tr.weekday.sat': 'Saturday',
      'tr.weekday.sun': 'Sunday',
      'tr.detector.revenge': 'Bursts of rushed trading after losses',
      'tr.detector.martingale': 'Raising size after losses',
      'tr.detector.grid': 'Grid-style stacking of positions',
      'tr.detector.overtrading': 'Trading far more often than usual',
      'tr.detector.tilt': 'Emotional trading after a run of losses',
      'tr.detector.no_stop': 'Trading without a stop loss',
      'tr.detector.stop_moved_away': 'Moving the stop loss further away',
      'tr.label.seg_session': 'Trades in {session}',
      'tr.advice.seg_session': 'Review your trades in {session} and consider trading less in that session.',
      'tr.label.seg_weekday': 'Trades on {weekday}',
      'tr.advice.seg_weekday': 'Review your trades on {weekday} and consider trading less on that day.',
      'tr.label.seg_direction_long': 'Long trades',
      'tr.advice.seg_direction_long': 'Review your long trades on their own and check that they follow your trading plan.',
      'tr.label.seg_direction_short': 'Short trades',
      'tr.advice.seg_direction_short': 'Review your short trades on their own and check that they follow your trading plan.',
      'tr.label.seg_after_loss': 'Trades opened soon after a loss',
      'tr.advice.seg_after_loss': 'Take a break after a loss before opening the next trade.',
      'tr.label.seg_news': 'Trades opened around news releases',
      'tr.advice.seg_news': 'Avoid opening trades in the minutes around major news releases.',
      'tr.label.seg_trend_aligned': 'Trades with the recent trend',
      'tr.advice.seg_trend_aligned': 'Review the timing of your trades that follow the recent trend.',
      'tr.label.seg_trend_counter': 'Trades against the recent trend',
      'tr.advice.seg_trend_counter': 'Be more selective with trades against the recent trend.',
      'tr.label.seg_hold_scalper': 'Very short trades',
      'tr.advice.seg_hold_scalper': 'Review your very short trades; costs weigh more heavily on them.',
      'tr.label.seg_hold_intraday': 'Trades held within the day',
      'tr.advice.seg_hold_intraday': 'Review your trades held within the day and check your exit plan for them.',
      'tr.label.seg_hold_swing': 'Trades held over several days',
      'tr.advice.seg_hold_swing': 'Review the trades you hold for several days, including their overnight costs.',
      'tr.label.seg_volume_above_median': 'Trades larger than your usual size',
      'tr.advice.seg_volume_above_median': 'Keep your trade size close to your usual size.',
      'tr.label.seg_volume_at_or_below_median': 'Trades at or below your usual size',
      'tr.advice.seg_volume_at_or_below_median': 'Review your smaller trades and check that they follow your trading plan.',
      'tr.label.seg_day_after_large_loss': 'Trades on the day after a large loss',
      'tr.advice.seg_day_after_large_loss': 'After a large loss, trade less on the next day or take the day off.',
      'tr.label.seg_weekend_hold': 'Trades held over the weekend',
      'tr.advice.seg_weekend_hold': 'Decide in advance whether to hold trades over the weekend.',
      'tr.label.seg_with_initial_stop': 'Trades with an initial stop loss',
      'tr.advice.seg_with_initial_stop': 'Review where you place your stop loss so that it is not too tight for normal moves.',
      'tr.label.seg_no_initial_stop': 'Trades without an initial stop loss',
      'tr.advice.seg_no_initial_stop': 'Place a stop loss on every trade when you open it.',
      'tr.label.det_emotional_burst': 'Bursts of rushed trading after losses',
      'tr.advice.det_emotional_burst': 'After a loss, pause before the next trade and keep to your usual size.',
      'tr.label.det_martingale': 'Raising size after losses',
      'tr.advice.det_martingale': 'Do not increase your trade size to recover earlier losses.',
      'tr.label.det_grid': 'Grid-style stacking of positions',
      'tr.advice.det_grid': 'Avoid adding positions at fixed steps while earlier ones are losing.',
      'tr.label.det_overtrading': 'Trading far more often than usual',
      'tr.advice.det_overtrading': 'Set a daily limit on the number of trades and keep to it.',
      'tr.label.det_no_stop': 'Trading without a stop loss',
      'tr.advice.det_no_stop': 'Place a stop loss on every trade when you open it.',
      'tr.label.det_stop_moved_away': 'Moving the stop loss further away',
      'tr.advice.det_stop_moved_away': 'Do not move your stop loss further away once a trade is open.',
      'tr.label.whatif_fixed_1pct_risk': 'A fixed {risk_pct} risk per trade',
      'tr.advice.whatif_fixed_1pct_risk': 'Risk a fixed {risk_pct} of your balance on each trade.',
      'tr.label.whatif_no_trade_30min_after_loss': 'No new trade within {minutes} minutes after a loss',
      'tr.advice.whatif_no_trade_30min_after_loss': 'Wait {minutes} minutes after a loss before opening a new trade.',
      'tr.featureLabel.no_sl_rate': 'Trades without a stop loss',
      'tr.featureAdvice.no_sl_rate': 'Place a stop loss on every trade when you open it.',
      'tr.featureLabel.risk_pct_median': 'Risk on a typical trade',
      'tr.featureAdvice.risk_pct_median': 'Lower the share of your balance you risk on a typical trade.',
      'tr.featureLabel.risk_pct_p95': 'Risk on your largest trades',
      'tr.featureAdvice.risk_pct_p95': 'Keep your largest trades within the same risk limit as the rest.',
      'tr.featureLabel.max_loss_pct': 'Largest single loss',
      'tr.featureAdvice.max_loss_pct': 'Set a limit on the most you can lose in one trade and keep to it.',
      'tr.featureLabel.loss_beyond_sl_rate': 'Losses beyond the planned stop loss',
      'tr.featureAdvice.loss_beyond_sl_rate': 'Check why some losses went beyond the planned stop loss and remove the cause.',
      'tr.featureLabel.max_drawdown': 'Largest drawdown',
      'tr.featureAdvice.max_drawdown': 'Lower the risk per trade so that losing streaks cut less deeply into your balance.',
      'tr.featureLabel.exposure_peak': 'Peak open exposure',
      'tr.featureAdvice.exposure_peak': 'Limit how many positions and how much volume you hold open at the same time.',
      'tr.featureLabel.leverage_used_p95': 'Leverage on your largest positions',
      'tr.featureAdvice.leverage_used_p95': 'Use less leverage on your largest positions.',
      'tr.featureLabel.risk_cv': 'Uneven risk from trade to trade',
      'tr.featureAdvice.risk_cv': 'Keep the risk per trade more consistent from one trade to the next.',
      'tr.featureLabel.trades_per_day_cv': 'Uneven number of trades per day',
      'tr.featureAdvice.trades_per_day_cv': 'Keep the number of trades per day more even and avoid very busy days.',
      'tr.featureLabel.disposition_ratio': 'Holding losers longer than winners',
      'tr.featureAdvice.disposition_ratio': 'Do not hold losing trades longer than winning ones; follow your exit plan for both.',
      'tr.featureLabel.hour_entropy': 'Trading at scattered hours',
      'tr.featureAdvice.hour_entropy': 'Trade at planned times of day rather than at scattered hours.',
      'tr.featureLabel.early_close_rate': 'Closing trades early',
      'tr.featureAdvice.early_close_rate': 'Let trades reach their planned exit instead of closing them early.',
      'tr.featureLabel.weekend_hold_rate': 'Holding trades over the weekend',
      'tr.featureAdvice.weekend_hold_rate': 'Decide in advance whether to hold trades over the weekend.',
      'tr.featureLabel.size_after_loss': 'Larger size after a loss',
      'tr.featureAdvice.size_after_loss': 'Keep your trade size the same after a loss.',
      'tr.featureLabel.reentry_gap_after_loss': 'Quick re-entry after a loss',
      'tr.featureAdvice.reentry_gap_after_loss': 'Take a break after a loss before opening the next trade.',
      'tr.featureLabel.martingale_index': 'Raising size to recover losses',
      'tr.featureAdvice.martingale_index': 'Do not increase your trade size to recover earlier losses.',
      'tr.featureLabel.tilt_score': 'Signs of emotional trading after losses',
      'tr.featureAdvice.tilt_score': 'Pause after a run of losses so that emotions do not drive the next trades.',
      'tr.featureLabel.overconfidence': 'Larger size after a run of wins',
      'tr.featureAdvice.overconfidence': 'Do not raise your size after a run of wins.',
      'tr.featureLabel.pnl_after_loss': 'Results of trades taken after a loss',
      'tr.featureAdvice.pnl_after_loss': 'Apply your usual entry rules to the trades you take after a loss.',
      'tr.featureLabel.same_side_reentry': 'Reopening the same direction after a loss',
      'tr.featureAdvice.same_side_reentry': 'Do not reopen a trade in the same direction straight after a loss; check your plan first.',
      'tr.featureLabel.mae_r': 'How far trades move against you',
      'tr.featureAdvice.mae_r': 'Check that your stop loss placement matches how far your trades usually move against you.',
      'tr.featureLabel.entry_efficiency': 'Entry timing',
      'tr.featureAdvice.entry_efficiency': 'Plan your entries in advance rather than entering after the move has started.',
      'tr.featureLabel.exit_efficiency': 'Exit timing',
      'tr.featureAdvice.exit_efficiency': 'Plan your exits in advance and follow them.',
      'tr.featureLabel.news_entry_rate': 'Entries around news releases',
      'tr.featureAdvice.news_entry_rate': 'Avoid opening trades in the minutes around major news releases.',
      'tr.featureLabel.spread_cost_r': 'Spread cost against your stop',
      'tr.featureAdvice.spread_cost_r': 'Trade when costs are small compared with your stop and target.',
      'tr.featureLabel.chase_rate': 'Entering after a sharp move',
      'tr.featureAdvice.chase_rate': 'Avoid entering after a sharp move has already happened.',
      'tr.featureLabel.profit_factor': 'Losses outweighing wins',
      'tr.featureAdvice.profit_factor': 'Review your losing trades, which together outweigh your winning ones.',
      'tr.featureLabel.expectancy_r': 'Average result per trade against the risk taken',
      'tr.featureAdvice.expectancy_r': 'Review your trading plan: on average a trade loses compared with the risk taken.',
      'tr.featureLabel.sharpe_trade': 'Uneven results from trade to trade',
      'tr.featureAdvice.sharpe_trade': 'Aim for steadier results from one trade to the next.',
      'tr.featureLabel.skill_vs_random': 'Entries compared with random timing',
      'tr.featureAdvice.skill_vs_random': 'Check whether your entries do better than random timing and review your entry rules.',
      'tr.issue.balance_chain_not_applicable': 'The balance couldn\'t be checked for this report.',
      'tr.issue.balance_mismatch': 'The report\'s balance doesn\'t exactly match the sum of its deals.',
      'tr.issue.balance_summary_mismatch': 'The report\'s summary doesn\'t match its deals exactly.',
      'tr.issue.candle_clock_change': 'The price data\'s clock changed during this period.',
      'tr.issue.close_by_ambiguous': 'Some positions closed by an opposite position were unclear.',
      'tr.issue.close_by_pair_mismatch': 'Some positions closed by an opposite position didn\'t match.',
      'tr.issue.close_by_pair_not_checked': 'Some positions closed by an opposite position weren\'t checked.',
      'tr.issue.contract_size_disagreement': 'The contract size differs between parts of the report.',
      'tr.issue.contract_size_unusable': 'The contract size couldn\'t be read.',
      'tr.issue.entry_deal_missing': 'Some positions have no opening deal in the report.',
      'tr.issue.missing_cells': 'Some cells in the report are empty.',
      'tr.issue.netting_account': 'This is a netting account; some checks are limited.',
      'tr.issue.netting_reversal': 'Some positions were reversed on a netting account.',
      'tr.issue.not_assessable_non_usd': 'Some values can\'t be assessed because the account isn\'t in US dollars.',
      'tr.issue.open_positions_may_be_missing': 'Some open positions may be missing from the report.',
      'tr.issue.opening_order_missing': 'Some positions have no opening order in the report.',
      'tr.issue.position_not_evaluated': 'Some positions couldn\'t be evaluated.',
      'tr.issue.profit_recompute_mismatch': 'Some profits in the report don\'t match a recomputation.',
      'tr.issue.section_unreadable': 'A section of the report couldn\'t be read.',
      'tr.issue.summary_bars_removed': 'Some summary price bars were removed from the price data.',
      'tr.issue.unknown_section': 'The report has a section that wasn\'t recognised.',
      // MOBILE-CALENDAR: التقويم الاقتصادي
      'calTitle': 'Economic calendar',
      'calHomeHint': 'Key US data releases that can move gold',
      'calHomeNext': 'Next: {title} · {when}',
      'calHomeNoneThisWeek': 'No high-impact US releases in the next 7 days',
      'calOpenHint': 'Opens the economic calendar',
      'calFilters': 'Filters',
      'calJumpToday': 'Go to today',
      'calToday': 'Today',
      'calTomorrow': 'Tomorrow',
      'calYesterday': 'Yesterday',
      'calDayHeader': '{weekday}, {date}',
      'calNothingToday': 'Nothing scheduled today',
      'calTimesLocal': 'Times are shown in your phone’s time zone.',
      'calDates': 'Dates',
      'calThisWeek': 'This week',
      'calNextWeek': 'Next week',
      'calCustomRange': 'Custom dates',
      'calRange': '{start} – {end}',
      'calRangeTooLong': 'Pick 31 days or fewer.',
      'calImpact': 'Impact',
      'calImpactHigh': 'High',
      'calImpactMedium': 'Medium',
      'calImpactLow': 'Low',
      'calImpactHoliday': 'Holiday',
      'calImpactSpoken': '{level} impact',
      'calImpactAll': 'All impact levels',
      'calImpactPickOne': 'Keep at least one impact level.',
      'calCurrency': 'Currency',
      'calCurrencyUsd': 'USD',
      'calCurrencyAll': 'All currencies',
      'calApply': 'Apply',
      'calReset': 'Reset',
      'calAllDay': 'All day',
      'calTentative': 'Tentative',
      'calNoTime': 'Time not set',
      'calActual': 'Actual',
      'calForecast': 'Forecast',
      'calPrevious': 'Previous',
      'calActualValue': 'Actual {value}',
      'calForecastValue': 'Forecast {value}',
      'calPreviousValue': 'Previous {value}',
      'calNoValue': '—',
      'calNotPublished': 'Not published yet',
      'calNotReleasedYet': 'Not released yet',
      'calNoFigures': 'This event has no figures (e.g. speeches, minutes)',
      'calAboveForecast': 'Above forecast',
      'calBelowForecast': 'Below forecast',
      'calInLine': 'In line with forecast',
      'calOutcomeNote': 'Compared by number only. Whether this is good or bad depends on the indicator.',
      'calEmptyTitle': 'No events in this range',
      'calEmptyBody': 'Try another week, or add more impact levels or currencies.',
      'calChangeFilters': 'Change filters',
      'calLoadError': 'The calendar couldn’t be loaded.',
      'calOfflineNoCache': 'Connect to the internet to load the calendar. It will then be saved on this phone for offline use.',
      'calUnavailableTitle': 'The calendar is paused',
      'calUnavailableBody': 'The economic calendar is turned off on the server right now. Check back later.',
      'calErrSession': 'Your session ended. Sign in again.',
      'calErrForbidden': 'Your account can’t open the calendar.',
      'calErrRange': 'The server couldn’t use these dates. Pick 31 days or fewer.',
      'calErrConflict': 'The calendar changed while loading. Try again.',
      'calNotFoundTitle': 'Event not found',
      'calNotFoundBody': 'It may have been removed from the calendar.',
      'calEventTitle': 'Release details',
      'calHistoryTitle': 'Update history',
      'calHistoryHint': 'Each change the source made to this release, newest first.',
      'calLatest': 'Latest',
      'calUpdatedAt': 'Updated {time}',
      'calChartTitle': 'Actual values',
      'calChartHigh': 'High {value}',
      'calChartLow': 'Low {value}',
      'calChartSpoken': 'Actual values from {first} to {last}, {count} updates.',
      // MOBILE-TRIAD
      'triadTitle': 'TRIAD',
      'triadLinkTitle': 'TRIAD demo trades',
      'triadLinkHint': 'Open and closed trades of the TRIAD engine on a demo account',
      'triadOpenHint': 'Opens TRIAD\'s open and closed trades',
      'triadLive': 'Live',
      'triadOpenCount': '{count} open',
      'triadStaleSince': 'No update since {time}',
      'triadWaiting': 'Waiting for the first update',
      'triadOff': 'Not available right now',
      'triadStatusUnknown': 'Couldn\'t check the service status',
      'triadTabOpen': 'Open',
      'triadTabClosed': 'Closed',
      'triadSourceDemo': 'Demo account',
      'triadSourcePaper': 'Paper',
      'triadSourceAll': 'All',
      'triadSourceTitle': 'Results source',
      'triadSourceDemoHelp': 'Orders filled on an MT5 demo account.',
      'triadSourcePaperHelp': 'Virtual results tracked by the LEVELS model, including books that never reach the demo account.',
      'triadSourceAllHelp': 'Demo account and paper results together. Each trade shows its source.',
      'triadSummaryTitle': 'Track record',
      'triadTrades': 'Trades',
      'triadWinsLosses': 'Won / lost',
      'triadTotalR': 'Total R',
      'triadMeanR': 'Average R',
      'triadProfitDemo': 'Demo account profit',
      'triadNoValue': '—',
      'triadStateSignalled': 'Signal',
      'triadStateOpen': 'Trade open',
      'triadStateExpired': 'Expired',
      'triadStateClosed': 'Closed',
      'triadStateSkipped': 'Not taken',
      'triadEntry': 'Entry',
      'triadSignalPrice': 'Signal price',
      'triadStop': 'Stop',
      'triadTarget': 'Target',
      'triadNoTargetNote': 'No fixed target: the trade closes at the time stop.',
      'triadTimeLeft': 'Time stop in {time}',
      'triadUnderMinute': 'less than a minute',
      'triadTimeStopPassed': 'Time stop passed',
      'triadSignalAt': 'Signal {time}',
      'triadClosedAtLine': 'Closed {time}',
      'triadExitStop': 'Stop hit',
      'triadExitTarget': 'Target hit',
      'triadExitTime': 'Time stop',
      'triadExitEa': 'Closed by the Expert Advisor',
      'triadExitManual': 'Closed manually',
      'triadExitStopOut': 'Broker stop-out',
      'triadRUnknown': 'R unknown',
      'triadRLabel': 'R (risk multiple)',
      'triadSetupTitle': 'TRIAD trade',
      'triadSetupOpenHint': 'Opens the trade details',
      'triadLevels': 'Levels',
      'triadTimeline': 'Timeline',
      'triadSignalLabel': 'Signal',
      'triadOpenedLabel': 'Opened',
      'triadClosedLabel': 'Closed',
      'triadTimeStopLabel': 'Time stop',
      'triadResult': 'Result',
      'triadExitPrice': 'Exit price',
      'triadExitReason': 'Reason',
      'triadSize': 'Size',
      'triadCosts': 'Costs (demo)',
      'triadPaperResult': 'Paper result',
      'triadSkippedReason': 'Why it wasn\'t taken',
      'triadBrainSpoken': 'Model {name}',
      'triadAdvisory': 'TRIAD trades are tracked on a demo account and as paper trades: no real money is used. Past results don\'t predict future results.',
      'triadNoteDemo': 'Demo account: this trade was filled on an MT5 demo account, with no real money. Past results don\'t predict future results.',
      'triadNotePaper': 'Paper trading: this result is virtual, tracked by TRIAD without placing any order. Past results don\'t predict future results.',
      'triadOpenEmptyTitle': 'No open trades',
      'triadOpenEmptyBody': 'New TRIAD signals will appear here.',
      'triadClosedEmptyTitle': 'No closed trades yet',
      'triadClosedEmptyBody': 'Closed trades from this source will appear here.',
      'triadOffTitle': 'TRIAD isn\'t available',
      'triadOffBody': 'The service is turned off on the server right now. Please check back later.',
      'triadLoadError': 'Couldn\'t load TRIAD trades.',
      'triadOfflineBody': 'TRIAD trades will load when the connection is back.',
      'triadErrSession': 'Your session has ended. Please log in again.',
      'triadForbiddenTitle': 'Not available for this account',
      'triadForbiddenBody': 'TRIAD trades are limited to some accounts right now.',
      'triadNotFoundTitle': 'This trade isn\'t available',
      'triadNotFoundBody': 'It may have been removed.',
      'triadErrConflict': 'Something changed on the server. Please try again.',
      'triadErrInvalid': 'The request was rejected. Please try again later.',
      'triadMoreFailed': 'Couldn\'t load more trades.',
      'triadLoadingMore': 'Loading more trades',
      'triadRefreshOffline': 'No internet connection.',
      'triadRefreshFailed': 'Couldn\'t refresh.',
      // MOBILE-VOLATILITY
      'volTitle': 'Today\'s expected move',
      'volHomeAbout': '≈ {amount} today',
      'volBandLine': 'Usually {low} – {high}',
      'volBandSpoken': 'Usually between {low} and {high}, typical {mid}',
      'volPctOfPrice': '≈ {pct} of the price',
      'volPendingBeforeWindow': 'Today\'s forecast appears after {time} your time.',
      'volPendingWeekend': 'Gold is closed for the weekend. The next forecast appears {day} after {time} your time.',
      'volPendingNotReceived': 'Today\'s forecast hasn\'t arrived yet. It will show here as soon as it\'s ready.',
      'volFixedForDay': 'Fixed for the whole trading day',
      'volWindowLine': 'Trading day: {start} – {end} your time',
      'volLevelSpoken': 'Expected activity: {level}',
      'volLower': 'Lower',
      'volTypical': 'Typical',
      'volUpper': 'Upper',
      'volBandExplain': 'On about 6 days in 10, gold\'s range for the day falls between the lower and upper values.',
      'volRangeNote': 'Range = the distance between the day\'s high and low.',
      'volCostRegime': 'Trading costs (last 20 days)',
      'volNewsTitle': 'Today\'s key releases',
      'volNewsTop': 'Key',
      'volNewsEmpty': 'No major releases listed for today.',
      'volHistoryTitle': 'Previous days',
      'volHistoryEmpty': 'No previous days yet.',
      'volChartTitle': 'Typical expected range by day',
      'volChartSpoken': 'Typical expected range from {first} to {last}, over {count} days.',
      'volEstimateNote': 'A statistical estimate of how far gold may move today, not a forecast of its direction. Not financial advice.',
      'volCalculatedAt': 'Calculated at {time} and fixed for the whole day',
      'volHomeError': 'Couldn\'t load today\'s forecast.',
      'volHomeOffline': 'Shows when you\'re back online.',
      'volHomeUnavailable': 'Not available right now.',
      'volUnavailableTitle': 'Expected move unavailable',
      'volUnavailableBody': 'This feature is turned off on the server right now. Please try again later.',
      'volOfflineNoCache': 'Today\'s expected move will load when you\'re back online.',
      'volLoadError': 'Couldn\'t load the expected move.',
      'volErrSession': 'Your session has ended. Please log in again.',
      'volErrForbidden': 'Your account can\'t view this right now.',
      'volNotFoundTitle': 'Gold isn\'t available',
      'volNotFoundBody': 'The server doesn\'t recognise this instrument right now.',
      'volErrConflict': 'Something changed on the server. Please try again.',
      'volErrInvalid': 'The request was rejected. Please try again later.',
      'volMoreFailed': 'Couldn\'t load more days.',
      'volLoadingMore': 'Loading more days',
      'volRefreshOffline': 'You\'re offline. Showing the saved forecast.',
      'volRefreshFailed': 'Couldn\'t refresh. Showing the last forecast.',
      'volOpenHint': 'Opens details and previous days',
      'volNoValue': '—',
      'volHowToRead': 'How to read this?',
      'volWindowNextDay': 'Trading day: {start} until {end} (next day)',
      'volTypicalExplain': 'Typical = the middle estimate: about half of similar days move less than it, and half move more.',
      'volLevelExplain': 'The activity level sums up how large today\'s expected range is.',
      'volFixedExplain': 'The estimate is fixed for the whole trading day and does not change as the price moves.',
      'volHowMade': 'It is calculated once at the start of the trading day from gold\'s recent price behaviour and the day\'s scheduled economic releases.',
      'volChartHint': 'Tap the chart to see a day\'s value.',
      // MOBILE-PRE-RELEASE
      'preRelTitle': 'Expected gold move after the news',
      'preRelWhen': '{event} at {time}',
      'preRelRange': 'Gold usually moves {low}–{high} in the hour after (typical {mid}).',
      'preRelNoDirection': 'No direction.',
      'preRelProvisional': 'May change until the release.',
      'preRelTogether': 'Released together:\n{events}',
      'preRelRangeExplain': 'Move = the distance between gold\'s highest and lowest price in the hour after the release.',
      'preRelBandExplain': 'In about 6 out of 10 similar releases, the move falls between the lower and upper values.',
      'preRelDirectionExplain': 'This estimates the size of gold\'s move only. It does not say whether the price will rise or fall.',
      'preRelProvisionalExplain': 'The estimate follows gold\'s latest price movement, so it may change until the release.',
      'preRelServerLabel': 'Estimate description',
      'calRefreshOffline': 'You’re offline. The calendar will update when you reconnect.',
      'calRefreshFailed': 'Couldn’t refresh the calendar.',
      'calOpenEventHint': 'Opens the release details',
      // MOBILE-AI-TRADES
      'aiTrTitle': 'AI trades I took',
      'aiTrOpenHint': 'Opens your journal of AI trades you took',
      'aiTrProfileHint': 'Your journal of AI setups you took, with results',
      'aiTrIntro': 'Your personal journal of the AI setups you took, with each result. Nothing here is sent to a broker.',
      'aiTrTake': 'I took this trade',
      'aiTrTakeHint': 'Saves it to your personal journal in the app only. Nothing is sent to a broker.',
      'aiTrTakenTitle': 'In your journal: you took this trade',
      'aiTrTakenFinal': 'This setup has ended, so its journal record is final.',
      'aiTrUndoHint': 'Removes it from your journal',
      'aiTrLots': 'Size (lots)',
      'aiTrYourEntry': 'Your entry',
      'aiTrSheetIntro': 'Record the trade in your journal to follow its result.',
      'aiTrLotsHelper': 'Suggested from your risk limits: {lots}',
      'aiTrEntryLabel': 'Entry price (optional)',
      'aiTrEntryHelper': 'Leave it empty to use the setup’s entry: {price}',
      'aiTrLotsInvalid': 'Enter a size above 0.',
      'aiTrEntryInvalid': 'Enter a price above 0, or leave it empty.',
      'aiTrSave': 'Save to my journal',
      'aiTrJournalNote': 'A personal journal only. Nothing is sent to a broker and no real order is placed.',
      'aiTrSaved': 'Saved to your journal.',
      'aiTrAlreadySaved': 'It was already in your journal.',
      'aiTrRemoved': 'Removed from your journal.',
      'aiTrWasNotSaved': 'It wasn’t in your journal.',
      'aiTrErrOffline': 'You’re offline. Connect to the internet and try again.',
      'aiTrErrTakeConflict': 'This setup can’t be recorded any more: it is no longer armed or active.',
      'aiTrErrUndoConflict': 'This setup has ended, so its record is final and can’t be undone.',
      'aiTrErrNotFound': 'This setup wasn’t found.',
      'aiTrErrSession': 'Your session ended. Sign in again.',
      'aiTrErrForbidden': 'Your account can’t use AI trades.',
      'aiTrErrInvalid': 'The server couldn’t use these values. Check the size and price.',
      'aiTrErrConflict': 'Something changed on the server. Try again.',
      'aiTrErrAction': 'Couldn’t save the change. Try again.',
      'aiTrUnavailableTitle': 'AI trades are paused',
      'aiTrUnavailableBody': 'This feature is turned off on the server right now. Try again later.',
      'aiTrOfflineBody': 'Connect to the internet to see your AI trades.',
      'aiTrLoadError': 'Your AI trades couldn’t be loaded.',
      'aiTrMoreError': 'Couldn’t load more trades.',
      'aiTrRefreshFailed': 'Couldn’t refresh. Showing the last list.',
      'aiTrRefreshOffline': 'You’re offline. Showing the last list.',
      'aiTrEmptyTitle': 'No AI trades yet',
      'aiTrEmptyBody': 'When you take an AI setup, open it and tap “I took this trade”. It will show here with its result.',
      'aiTrSummaryTitle': 'Summary',
      'aiTrStatTrades': 'Trades',
      'aiTrStatWins': 'Wins',
      'aiTrStatLosses': 'Losses',
      'aiTrStatTotalR': 'Total R',
      'aiTrSpokenTrades': 'Trades: {count}',
      'aiTrSpokenWins': 'Wins: {count}',
      'aiTrSpokenLosses': 'Losses: {count}',
      'aiTrSpokenTotalR': 'Total R: {value}',
      'aiTrSummaryLoaded': 'Worked out on this phone from the loaded trades only ({count} of {total}).',
      'aiTrSummaryAll': 'Worked out on this phone from all your trades.',
      'aiTrSummaryClosedOnly': 'Wins, losses and total R count ended trades only.',
      'aiTrTakenAt': 'Taken {time}',
      'aiTrPnl': 'Profit / loss',
      'aiTrResultPending': 'The result shows when the setup ends.',
      'aiTrNoResult': 'Ended without a recorded result.',
      'aiTrRowSpoken': 'AI trade',
      'ssLiveTitle': 'Live signals',
      'ssActivateIntro': 'Once activated, new signals from this strategy on gold reach you as soon as a candle closes with a signal.',
      'ssActivate': 'Activate on this chart',
      'ssStatusActive': 'Active',
      'ssStatusPaused': 'Paused',
      'ssReceiveSwitch': 'Receive live signals',
      'ssPausedHelp': 'Paused: no new signals until it is turned back on.',
      'ssNotifySwitch': 'Notifications',
      'ssNotifyHelp': 'A notification for every new signal.',
      'ssMyActive': 'My active strategies',
      'ssMySignals': 'My strategy signals',
      'ssOpenActiveHint': 'Opens My active strategies',
      'ssOpenSignalsHint': 'Opens My strategy signals',
      'ssSheetTitle': 'Activate for live signals',
      'ssSheetStrategy': 'Strategy: {name}',
      'ssSheetName': 'Name (optional)',
      'ssSheetNameHelp': 'Shown in My active strategies.',
      'ssSheetNotify': 'Notify me of new signals',
      'ssSheetConfirm': 'Activate',
      'ssSheetNote': 'Signals are rule-based analysis for practice. No trade is placed.',
      'ssSheetOffline': 'Activation needs a connection.',
      'ssActivated': 'Activated. New signals will appear in My strategy signals.',
      'ssErrDuplicate': 'This strategy is already active with these settings on this timeframe.',
      'ssErrLimit': 'The limit is 20 activations. Delete one to add another.',
      'ssErrInvalid': 'This strategy can’t run on this market right now.',
      'ssErrOffline': 'You’re offline. Nothing was changed.',
      'ssErrSession': 'Your session ended. Please sign in again.',
      'ssErrForbidden': 'This account can’t use live signals.',
      'ssErrNotFound': 'This activation no longer exists.',
      'ssErrAction': 'Couldn’t save the change. Please try again.',
      'ssUnavailableTitle': 'Live signals are off for now',
      'ssUnavailableBody': 'This feature is turned off on the server. Please check again later.',
      'ssActiveLoadError': 'Couldn’t load your active strategies.',
      'ssSignalsLoadError': 'Couldn’t load the signals.',
      'ssOfflineBody': 'Connect to the internet to see the latest.',
      'ssActiveEmptyTitle': 'No active strategies yet',
      'ssActiveEmptyBody': 'In the Strategy lab, choose a strategy, then use “Activate on this chart”.',
      'ssSignalsEmptyTitle': 'No signals yet',
      'ssSignalsEmptyBody': 'New signals from active strategies appear here when a candle closes with a signal.',
      'ssRename': 'Rename',
      'ssDelete': 'Delete',
      'ssMoreOptions': 'More options',
      'ssRenameHelp': 'Leave empty to use the strategy name.',
      'ssNameTooLong': 'Use 100 characters or fewer.',
      'ssDeleted': 'Activation deleted.',
      'ssRestored': 'Activation restored.',
      'ssRestoreFailed': 'Couldn’t restore the activation.',
      'ssPausedDone': 'Paused. No new signals until it is turned back on.',
      'ssResumedDone': 'Live signals are on again.',
      'ssRefreshFailed': 'Couldn’t refresh.',
      'ssRefreshOffline': 'You’re offline. The list will update when you reconnect.',
      'ssMoreError': 'Couldn’t load more.',
      'ssShowMore': 'Show more',
      'ssSignalsIntro': 'Signals from active strategies on gold, each with a trade plan sized for the declared account. Practice only: nothing is sent to a broker.',
      'ssPlanTitle': 'Trade plan',
      'ssNoPlan': 'No trade plan for this signal.',
      'ssPlansFailed': 'Trade plans couldn’t load. Pull down to refresh.',
      'ssTargetN': 'Target {n}',
      'ssLots': 'Lots',
      'ssQuantity': 'Quantity',
      'ssRisk': 'Risk',
      'ssRiskPct': 'Risk {pct}',
      'ssPrice': 'Price',
      'ssSizedFor': 'Sized for a {amount} account · practice only',
      'ssInvalidStop': 'No usable stop for this signal.',
      'ssInvalidStopSide': 'The stop is on the wrong side of the entry.',
      'ssInvalidAtr': 'Not enough price history to size this signal.',
      'ssInvalidEquity': 'An account size is needed in the risk limits to get a size.',
      'ssInvalidMinSize': 'The size is below the minimum lot at this risk.',
      'ssInvalidOther': 'This plan is not usable as it is.',
      'ssNotFromLink': 'The signal from the notification isn’t in the latest list.',
      'ssFromNotification': 'From the notification',
      // MOBILE-08: Recommendations («For you»)
      'recoTitle': 'For you',
      'recoSeeAll': 'See all ({count})',
      'recoIntro': 'Ranked from the gold AI setups you follow and the strategies you activated. The score orders what to look at first, from past results only: it is not a forecast or a probability, and past hit rates can change.',
      'recoNoneTitle': 'No suggestions right now',
      'recoNoneHintFollowOff': 'Turn on gold setup alerts first',
      'recoNoneHintFollowOn': 'No gold opportunity is ready yet',
      'recoNoneHintGeneric': 'See how suggestions appear',
      'recoNoneOpen': 'Opens For you, with how suggestions appear',
      'recoRetry': 'Retry',
      'recoEmptyFollowOff': 'To get suggestions, turn on “{follow}” on the gold card in the {tab} tab.',
      'recoEmptyFollowOn': 'There are no gold opportunities right now. Suggestions will appear here as soon as one is ready.',
      'recoEmptyNoStrategy': 'Activating a strategy in the Strategy lab with “{activate}” adds suggestions too.',
      'recoSourceStrategy': 'Active strategy',
      'recoScore': 'Score',
      'recoScoreSpoken': 'Score {value} out of 100',
      'recoTrack': 'Won {won} of {total} · at least {pct}',
      'recoTrackNone': 'No track record on this market yet',
      'recoReasonsTitle': 'Why this score',
      'recoReasonTrack': 'Track record: {won} of {total} hit ({pct}), 95% lower bound {lower}',
      'recoReasonPrior': 'Not enough history yet ({n} of {min} decided): neutral score 0.5',
      'recoReasonFresh': 'On the last closed candle',
      'recoReasonAge': 'Candles since it appeared: {bars} (×{factor})',
      'recoReasonRisk': 'Risk profile complete: +{bonus}',
      'recoReasonRiskNone': 'Risk profile uses defaults: no bonus',
      'recoNoPlanStored': 'No trade plan stored for this signal.',
      'recoNotSized': 'Not sized yet for the declared account.',
      'recoSizeNow': 'Calculate size',
      'recoSizeFailed': 'Couldn’t calculate the size.',
      'recoSizeNeedsLimits': 'Risk limits are needed to get a size.',
      'recoSetLimits': 'Set risk limits',
      'recoOpenSignal': 'Opens the signal and its trade plan',
      'recoLoadError': 'Couldn’t load suggestions.',
      'recoUnavailableTitle': 'Suggestions are off for now',
      'recoErrForbidden': 'This account can’t see suggestions.',
      'recoErrNotFound': 'This market isn’t available.',
      'recoErrInvalid': 'The server couldn’t use this request.',
      'recoFitTitle': 'Strategies that fit now',
      'recoFitIntro': 'Gold · ranked by the lower bound of each strategy’s past hit rate on this timeframe.',
      'recoFitInsufficient': 'Not enough history yet',
      'recoFitActive': 'Active here',
      'recoFitBacktest': 'Last backtest here: {ret}',
      'recoFitRank': 'Rank {n}',
      'recoFitEmpty': 'No strategies to compare on this timeframe yet.',
      'recoFitLoadError': 'Couldn’t load the strategy ranking.',
      'recoFitOpen': 'Opens it in the Strategy lab',
      'recoFromForYou': 'From “For you”',
      'recoSignalNotInList': 'That signal isn’t in the latest list.',
      // MOBILE-PAPER
      'paperTitle': 'Practice account',
      'paperLinkHint': 'Practise on live gold prices with virtual dollars',
      'paperOpen': 'Practice account, opens your virtual portfolio',
      'paperVirtualNote': 'Balances are in virtual US dollars (USD) for practice only. No real money is used and no order is sent to any broker.',
      'paperVirtualPill': 'Virtual · Practice',
      'paperEquity': 'Equity',
      'paperReturn': 'Return',
      'paperToday': 'Today',
      'paperBalance': 'Balance',
      'paperOpenPnl': 'Open P/L',
      'paperRealizedPnl': 'Realized P/L',
      'paperMarginUsed': 'Margin used',
      'paperFreeMargin': 'Free margin',
      'paperMarginLevel': 'Margin level',
      'paperNewOrder': 'New practice order',
      'paperHomeOrder': 'New practice order',
      'paperTabOpen': 'Open ({count})',
      'paperTabPending': 'Pending ({count})',
      'paperTabHistory': 'History',
      'paperOpenEmpty': 'No open practice trades. Place a practice order to start.',
      'paperPendingEmpty': 'No pending orders.',
      'paperHistoryEmpty': 'No closed trades yet.',
      'paperMoreFailed': 'Couldn\'t load more trades.',
      'paperLoadingMore': 'Loading more trades',
      'paperRefreshOffline': 'You\'re offline. The account will update when you reconnect.',
      'paperRefreshFailed': 'Couldn\'t refresh the practice account.',
      'paperLoadFailed': 'Couldn\'t load the practice account.',
      'paperOfflineBody': 'The practice account will load when you reconnect.',
      'paperUnavailableTitle': 'Practice account is unavailable',
      'paperUnavailableBody': 'The practice account is turned off on the server for now. Please try again later.',
      'paperFocusMissing': 'This practice trade is no longer available.',
      'paperBuy': 'Buy',
      'paperSell': 'Sell',
      'paperTypeMarket': 'Market',
      'paperTypeLimit': 'Limit',
      'paperTypeStop': 'Stop',
      'paperStatusPending': 'Pending',
      'paperStatusFilled': 'Filled',
      'paperStatusCancelled': 'Cancelled',
      'paperStatusRejected': 'Rejected',
      'paperReasonManual': 'Closed manually',
      'paperReasonStopLoss': 'Stop loss reached',
      'paperReasonTakeProfit': 'Take profit reached',
      'paperReasonReset': 'Closed by account reset',
      'paperTicketTitle': 'Practice order',
      'paperCurrentPrice': 'Current price {price}',
      'paperNoLivePrice': 'No live price right now (the market may be closed).',
      'paperLots': 'Lots',
      'paperLotsLess': 'Decrease lots',
      'paperLotsMore': 'Increase lots',
      'paperLotsRules': 'Min {min} · step {step} · max {max}',
      'paperPrice': 'Order price',
      'paperStopLoss': 'Stop loss',
      'paperTakeProfit': 'Take profit',
      'paperStopLossOptional': 'Stop loss (optional)',
      'paperTakeProfitOptional': 'Take profit (optional)',
      'paperRuleLimitBuy': 'A buy limit must be below the current price.',
      'paperRuleLimitSell': 'A sell limit must be above the current price.',
      'paperRuleStopBuy': 'A buy stop must be above the current price.',
      'paperRuleStopSell': 'A sell stop must be below the current price.',
      'paperMarginPreview': 'Required margin ≈ {margin} · free margin {free}',
      'paperReview': 'Review order',
      'paperConfirmTitle': 'Confirm practice order',
      'paperConfirmVirtual': 'This is a practice order with virtual money. No real money is used and nothing is sent to a broker.',
      'paperInstrument': 'Instrument',
      'paperOrder': 'Order',
      'paperApproxEntry': 'Approximate entry',
      'paperMarginRequired': 'Required margin',
      'paperMarketFillNote': 'A market order fills at the latest price, which may differ slightly from the one shown.',
      'paperConfirmBuy': 'Place practice buy',
      'paperConfirmSell': 'Place practice sell',
      'paperEdit': 'Edit order',
      'paperNone': '—',
      'paperOrderFilled': 'Practice order filled. The position is open.',
      'paperOrderPlaced': 'Practice order placed. It waits for its price.',
      'paperEntry': 'Entry',
      'paperCurrent': 'Current price',
      'paperExit': 'Exit',
      'paperResult': 'Result',
      'paperCost': 'Trading cost',
      'paperClosedBy': 'Closed by',
      'paperMargin': 'Margin',
      'paperOpenedAt': 'Opened',
      'paperClosedAt': 'Closed',
      'paperPlacedAt': 'Placed',
      'paperEditLevels': 'Stop loss and take profit',
      'paperLevelsHint': 'Leave a field empty to remove it.',
      'paperSaveLevels': 'Save levels',
      'paperLevelsSaved': 'Levels saved.',
      'paperClosePosition': 'Close trade',
      'paperCloseTitle': 'Close this practice trade?',
      'paperCloseBody': 'It closes at the latest price. The result is virtual.',
      'paperClosed': 'Practice trade closed.',
      'paperStatus': 'Status',
      'paperRejectReason': 'Reason',
      'paperFillPrice': 'Fill price',
      'paperPendingHint': 'It fills when the price reaches the order price (checked every minute).',
      'paperCancelOrder': 'Cancel order',
      'paperCancelTitle': 'Cancel this order?',
      'paperCancelBody': 'The pending practice order will be removed.',
      'paperCancelled': 'Order cancelled.',
      'paperSettings': 'Account settings',
      'paperLeverage': 'Leverage',
      'paperLeverageHint': 'Applies to new practice trades.',
      'paperLeverageLocked': 'Can be changed only when no trade is open.',
      'paperLeverageSaved': 'Leverage changed.',
      'paperResetSection': 'Reset account',
      'paperResetHint': 'Deletes every practice order and trade and starts again with a new virtual balance.',
      'paperStartBalance': 'Starting balance (USD)',
      'paperStartBalanceHelp': 'From 100 to 10,000,000',
      'paperReset': 'Reset account',
      'paperResetTitle': 'Reset the practice account?',
      'paperResetBody': 'All practice orders, trades and history will be deleted. This can\'t be undone.',
      'paperResetDone': 'Practice account reset.',
      'paperErrBalanceRange': 'The starting balance must be between 100 and 10,000,000.',
      'paperErrLotsMissing': 'Please enter the lots.',
      'paperErrLotsRange': 'Lots must be between {min} and {max}.',
      'paperErrLotsStep': 'Lots must be a multiple of {step}.',
      'paperErrPriceMissing': 'Please enter the order price.',
      'paperErrNoLivePrice': 'There is no live price now. A limit or stop order can be placed instead.',
      'paperErrStopBelow': 'For a buy, the stop loss must be below the entry.',
      'paperErrStopAbove': 'For a sell, the stop loss must be above the entry.',
      'paperErrTargetAbove': 'For a buy, the take profit must be above the entry.',
      'paperErrTargetBelow': 'For a sell, the take profit must be below the entry.',
      'paperErrMarketClosed': 'There is no live price now (the market is closed). A limit or stop order can be placed instead.',
      'paperErrNoPrice': 'This instrument has no price data yet.',
      'paperErrTooManyPositions': 'The limit of open practice trades has been reached.',
      'paperErrTooManyOrders': 'The limit of pending practice orders has been reached.',
      'paperErrInvalidLots': 'This lot size is not allowed for the instrument.',
      'paperErrInvalidPrice': 'The order price is on the wrong side of the current price.',
      'paperErrInvalidStopLoss': 'The stop loss is on the wrong side of the entry.',
      'paperErrInvalidTakeProfit': 'The take profit is on the wrong side of the entry.',
      'paperErrInsufficientMargin': 'Not enough free virtual margin. Lower the lots or raise the leverage.',
      'paperErrNotTradable': 'This instrument can\'t be used in the practice account.',
      'paperErrNotPending': 'This order is no longer pending.',
      'paperErrNotOpen': 'This trade is already closed.',
      'paperErrInvalidLeverage': 'This leverage is not allowed.',
      'paperErrSession': 'Your session has ended. Please log in again.',
      'paperErrForbidden': 'This account can\'t use the practice account.',
      'paperErrNotFound': 'This practice trade or order no longer exists.',
      'paperErrConflict': 'Something changed on the server. Please refresh and try again.',
      'paperErrRejected': 'The server rejected the request. Please check the values.',
      'paperEntryAt': 'Entry {price}',
      'paperNowAt': 'Now {price}',
      'paperSlAt': 'SL {price}',
      'paperTpAt': 'TP {price}',
      'paperAtPrice': 'at {price}',
      'paperEntryExit': '{entry} → {exit}',
      'paperOpenPnlSpoken': 'open P/L {value}',
      'paperResultSpoken': 'result {value}',
      // Follows (mobile prompt 11)
      'followFollow': 'Follow',
      'followFollowing': 'Following',
      'followFollowSpoken': 'Follow {name}',
      'followFollowingSpoken': 'Following {name}. Tap to unfollow.',
      'followUnfollowTitle': 'Unfollow?',
      'followUnfollowBody': 'Posts {name} shares with followers only will no longer appear for you.',
      'followUnfollowConfirm': 'Unfollow',
      'followKeep': 'Keep following',
      'followErrNotFollowable': 'Only analysts and experts can be followed.',
      'followErrNotFound': 'This account is no longer available.',
      'followErrForbidden': 'This action is not available for this account right now.',
      'followErrSession': 'Your session ended. Please sign in again.',
      'followErrOffline': 'No connection. Please try again when you are online.',
      'followErrFailed': 'Following could not be updated. Please try again.',
      'followUnavailableTitle': 'Following is paused',
      'followUnavailableBody': 'This feature is turned off on the server for now. Please try again later.',
      'followOfflineBody': 'Connect to the internet to see this.',
      'followListFollowing': 'Following',
      'followListFollowers': 'Followers',
      'followCountSpoken': '{label}: {count}',
      'followOpensList': 'Opens the list',
      'followCountUnknown': '—',
      'followFollowingEmptyTitle': 'You are not following anyone yet',
      'followFollowingEmptyBody': 'Follow analysts and experts from their profiles to see them here.',
      'followFollowersEmptyTitle': 'No followers yet',
      'followFollowersEmptyBody': 'People who follow you appear here.',
      'followSince': 'Since {date}',
      'followListLoadError': 'The list could not be loaded.',
      'followLoadMoreError': 'More could not be loaded.',
      'followProfilePosts': 'Posts',
      'followProfileFollowers': 'Followers',
      'followJoined': 'Joined {date}',
      'followOwnNote': 'This is how others see your profile.',
      'followViewPlans': 'View expert plans',
      'followViewPosts': 'View posts',
      'followOpenProfile': 'Open the profile of {name}',
      'followProfileLoadError': 'This profile could not be loaded.',
      'followProfileGoneTitle': 'Profile not available',
      'followProfileGoneBody': 'This account may have been removed or deactivated.',
      'followPostsLocked': 'Posts shared with followers only appear after following.',
      'followPostsLoadError': 'Posts could not be loaded.',
      'postsScopeAll': 'All',
      'postsScopeFollowing': 'Following',
      'postsFollowingEmptyTitle': 'No posts from people you follow',
      'postsFollowingEmptyBody': 'Follow analysts and experts from their profiles to see their posts here.',
      'postsShowAll': 'Show all posts',
      'sizeFromServer': 'Calculated on the server',
      'sizeOfflineEstimate': 'Estimate (offline)',
      'sizeDeviceEstimate': 'Estimate on this device (couldn’t reach the server)',
      'sizeServerGuard': 'The server paused new trades under your risk limits. No size for this trade.',
      'sizeUnavailableNow': 'A size isn’t available for this trade right now.',
      'sizeCheckingServer': 'Checking on the server…',
      'riskTemplateStart': 'Start from a template',
      'riskTemplateSheetBody': 'Values come from the server. Nothing is saved until you press Save.',
      'riskTemplateConservative': 'Conservative',
      'riskTemplateBalanced': 'Balanced',
      'riskTemplateAggressive': 'Aggressive',
      'riskTemplateConfirmTitle': 'Replace your current settings with this template’s values?',
      'riskTemplateConfirmKeep': 'Account size and leverage stay as they are. Nothing is saved until you press Save.',
      'riskTemplateReplace': 'Replace',
      'riskTemplateApplied': '“{name}” template applied. Press Save to keep it.',
      'riskTemplateValue': '{label}: {value}',
      'riskTemplateStopAtr': 'Stop: {multiplier} × ATR of the last {length} bars',
      'riskTemplateStopPercent': 'Stop: {pct} from the entry',
      'riskTemplateStopSwing': 'Stop: beyond the swing of the last {count} bars',
      'riskTemplateStopNone': 'No stop',
      'riskTemplatesLoadError': 'Templates could not be loaded.',
      'riskTemplatesOff': 'Templates are not available on the server right now.',
      'riskTemplatesOffline': 'Connect to the internet to load templates.',
      // فحص توصية (signal detector)
      'sdToolTitle': 'Check a signal',
      'sdToolHint': 'Paste a signal from a channel to see how credible it is.',
      'sdOpenHint': 'Opens the signal check',
      'sdTitle': 'Check a signal’s credibility',
      'sdIntro': 'Paste a gold signal from Telegram. Fixed rules check its stop, its reward against its risk, how far it is from the live price, and scam wording.',
      'sdMethodNote': 'The message is read by AI, the score comes from fixed rules',
      'sdFieldLabel': 'Signal message',
      'sdFieldNote': 'Arabic or English. Not stored.',
      'sdCounter': '{count} / {max}',
      'sdCounterSpoken': '{count} of {max} characters',
      'sdTooLong': 'Keep it under {max} characters.',
      'sdPaste': 'Paste',
      'sdPasteEmpty': 'The clipboard has no text.',
      'sdExamples': 'Examples',
      'sdExamplesBody': 'Choosing an example puts it in the field. Examples are illustrations, not real signals.',
      'sdExPro': 'Pro 1:3 RR setup',
      'sdExSlTrap': '800-pt SL vs 15-pt TP trap',
      'sdExNoStop': 'Missing stop loss',
      'sdExVipAd': 'Pure VIP scam ad',
      'sdExProText': 'XAUUSD BUY @ {entry}\nSL: {sl}\nTP1: {tp1}\nTP2: {tp2}\nRisk 1% per trade.',
      'sdExSlTrapText': 'GOLD SELL {entry}\nTP {tp}\nSL {sl}\nEasy money, sure shot!',
      'sdExNoStopText': 'الذهب شراء الآن {entry}\nالهدف الأول {tp1}\nالهدف الثاني {tp2}\nبدون ستوب، دبل حسابك، بدون انعكاس',
      'sdExVipAdText': 'VIP GOLD SIGNALS 100% zero risk! Join now and double your account. اشترك الآن في القناة',
      'sdCheck': 'Check signal',
      'sdChecking': 'Checking…',
      'sdLivePrice': 'Live XAU/USD: {price}',
      'sdStaleRule': 'An entry more than {usd} away is flagged.',
      'sdQuotaLeft': '{remaining} of {limit} AI reads left today (shared with the chat)',
      'sdQuotaNone': 'Today’s AI limit is used up, so checks use the rules only. {reset}',
      'sdOfflineLine': 'You’re offline. Checking needs a connection.',
      'sdRecentTitle': 'Recent checks',
      'sdRecentNote': 'Kept only until the app is closed.',
      'sdRecentSpoken': '{verdict}, score {score} out of 100, {time}. {preview}',
      'sdRulesTitle': 'How the score is computed',
      'sdRulesMeta': 'Starts at 100 · fixed rules, no AI',
      'sdRuleCol': 'Rule',
      'sdPointsCol': 'Points',
      'sdRuleMissingStop': 'No stop-loss, or an open one',
      'sdRuleInverted': 'Stop or target on the wrong side of the entry',
      'sdRuleRrTrap': 'The first target is smaller than the risk',
      'sdRuleWideStop': 'Stop wider than {points} points',
      'sdRuleStale': 'Entry more than {usd} from the live price',
      'sdRuleHype': 'Each hype or scam phrase (at most {max})',
      'sdRuleAd': 'Only an advertisement',
      'sdRulesBands': '{pro}–100: professional setup. {high}–{below}: high risk. Below {high}: likely misleading.',
      'sdResultTitle': 'Audit result',
      'sdScore': 'Credibility score',
      'sdScoreSpoken': 'Credibility score {score} out of 100. {verdict}',
      'sdVerdictPro': 'Professional setup',
      'sdVerdictHighRisk': 'High risk, use caution',
      'sdVerdictTrap': 'Likely a misleading trap',
      'sdLivePill': 'Live XAU/USD',
      'sdRrTitle': 'Risk vs. reward (first target)',
      'sdRisk': 'Risk (SL)',
      'sdReward': 'Reward (TP1)',
      'sdSl': 'Stop loss',
      'sdTp1': 'First target',
      'sdRatio': 'Risk : Reward',
      'sdDeviation': 'Entry vs. live XAU/USD',
      'sdPoints': '{n} pts',
      'sdNa': 'Not available',
      'sdFlagsTitle': 'Red flags',
      'sdNoFlags': 'No red flags detected.',
      'sdSevCritical': 'Critical',
      'sdSevHigh': 'High risk',
      'sdSevWarning': 'Warning',
      'sdSevInfo': 'Note',
      'sdPenaltySpoken': '{points} points off',
      'sdExplanation': 'Grounded explanation',
      'sdReadByModel': 'Read by the model',
      'sdReadByModelNamed': 'Read by the model ({model})',
      'sdRulesOnly': 'Analysed with rules only',
      'sdPriceSource': 'Live price source: {source}',
      'sdSourceMarket': 'platform market',
      'sdSourceMarketAt': 'platform market ({time})',
      'sdSourceRequest': 'request',
      'sdSourceNone': 'none (stale-entry check skipped)',
      'sdDisclaimer': 'Educational risk analysis only, not financial advice.',
      'sdExtracted': 'What was read from the message',
      'sdInstrument': 'Instrument',
      'sdDirection': 'Direction',
      'sdEntry': 'Entry',
      'sdStopLoss': 'Stop-loss',
      'sdTargets': 'Targets',
      'sdHype': 'Hype wording',
      'sdOnlyAd': 'Only an advertisement',
      'sdYes': 'yes',
      'sdNo': 'no',
      'sdOpenTrailing': 'open or trailing',
      'sdDirBuy': 'Buy',
      'sdDirSell': 'Sell',
      'sdDirUnknown': 'Not stated',
      'sdEntryZone': '{low} to {high}',
      'sdPointScale': '{usd} = {points} points ({pips} pips).',
      'sdNotFoundTitle': 'This check is no longer here',
      'sdNotFoundBody': 'Checks are kept only while the app is open.',
      'sdErrOffline': 'You’re offline, so the signal wasn’t sent. Check the connection and try again.',
      'sdErrTimeout': 'The check took too long. Please try again.',
      'sdErrInvalidText': 'The text must be 1 to 800 characters and not only spaces.',
      'sdErrInvalid': 'The request was rejected. Please check the text and try again.',
      'sdErrSession': 'Your session has ended. Please log in again.',
      'sdErrForbidden': 'This account can’t use the signal check.',
      'sdErrNotFound': 'The signal check isn’t available on the server right now.',
      'sdErrConflict': 'The request conflicts with the server state. Please try again.',
      'sdErrRateLimited': 'Too many checks. Please wait a moment.',
      'sdErrRateLimitedIn': 'Too many checks. Try again in {seconds} s.',
      'sdErrBusy': 'The checker is busy right now. Please try again in a moment.',
      'sdErrServer': 'Something went wrong on the server. Please try again.',
      'sdErrGeneric': 'The signal couldn’t be checked. Please try again.',
      'communityStrategies': 'Community strategies',
      'communityEntryBody': 'Browse strategies other users share and copy one to your list.',
      'communityIntro': 'Rules shared by analysts and experts. Copying one adds a private copy to My strategies.',
      'communityCopy': 'Copy to my strategies',
      'communityCopying': 'Copying…',
      'communityCopied': 'Strategy copied to your strategies',
      'communityOpen': 'Open',
      'communityLimitReached': 'You’ve reached the maximum number of strategies',
      'communityAuthor': 'By {name}',
      'communityComposite': 'Combined strategy ({count} members)',
      'communityRulesUnavailable': 'The rules summary isn’t available.',
      'communityEmptyTitle': 'No community strategies yet',
      'communityEmptyBody': 'Strategies appear here once analysts and experts share them.',
      'communityLoadError': 'Couldn’t load community strategies.',
      'communityLoadMoreError': 'Couldn’t load more strategies.',
      'communityOffline': 'Community strategies will load when you’re back online.',
      'communityUnavailableTitle': 'Temporarily unavailable',
      'communityUnavailableBody': 'Community strategies are paused for a moment. Please try again shortly.',
      'communityGone': 'This strategy is no longer shared.',
      'communityCopyNeedsConnection': 'Copying needs a connection.',
      'communityUpdated': 'Updated {time}',
      'ruleValidating': 'Checking on the server…',
      'ruleServerUnreachable': 'Couldn’t check on the server; the local check was used.',
      'ruleServerInvalid': 'The server check found problems. Fix the highlighted fields to save.',
      'ruleShareCommunity': 'Share with the community',
      'ruleShareCommunityNote': 'Other users can see and copy this strategy.',
      'ruleShareFailed': 'The strategy was saved, but the sharing setting couldn’t be updated.',
      'apiKeys': 'API keys',
      'apiKeysEntrySubtitle': 'Keys for your own programs and scripts',
      'apiKeysIntro': 'API keys let your own programs read market data, indicators and signals without your password. Analysis only: a key can’t place orders or move money.',
      'apiKeysCreate': 'Create key',
      'apiKeysEmptyTitle': 'No API keys yet',
      'apiKeysEmptyBody': 'Create a key to connect a script or notebook, and choose what it can read.',
      'apiKeysLoadError': 'Couldn’t load your API keys.',
      'apiKeysOffline': 'Your API keys will load when you’re back online.',
      'apiKeysUnavailableTitle': 'Temporarily unavailable',
      'apiKeysUnavailableBody': 'API keys are paused for a moment. Please try again shortly.',
      'apiKeyPrefix': 'Prefix',
      'apiKeyLastUsed': 'Last used {time}',
      'apiKeyNeverUsed': 'Never used',
      'apiKeyExpires': 'Expires {date}',
      'apiKeyNoExpiry': 'Never expires',
      'apiKeyExpired': 'Expired',
      'apiKeyRevoked': 'Revoked',
      'apiKeyActive': 'Active',
      'apiKeyMore': 'More actions',
      'apiKeyRename': 'Rename',
      'apiKeyRevoke': 'Revoke key',
      'apiKeyUsage': 'Usage',
      'apiKeyRenameTitle': 'Rename key',
      'apiKeyRenamed': 'Name saved',
      'apiKeyRevokeBody': 'Revoke this key? Every program using it will stop working immediately.',
      'apiKeyKeep': 'Keep key',
      'apiKeyRevokedDone': 'Key revoked',
      'apiKeyName': 'Name',
      'apiKeyNameHelp': 'Only for you, e.g. “Analysis bot”. Up to 100 characters.',
      'apiKeyNameRequired': 'Enter a name.',
      'apiKeyScopesTitle': 'What the key can read',
      'apiKeyScopesRequired': 'Choose at least one scope.',
      'apiKeyScopeAdminOnly': 'Admins only',
      'apiKeyScopesError': 'Couldn’t load the scopes.',
      'apiKeyExpiry': 'Expiry',
      'apiKeyExpiryDays': '{days} days',
      'apiKeyExpiryNever': 'No expiry',
      'apiKeyCreateTitle': 'New API key',
      'apiKeyLimitReached': 'You’ve reached the maximum of {limit} active keys. Revoke one to create another.',
      'apiKeyNeedsConnection': 'Managing keys needs a connection.',
      'apiKeySecretTitle': 'Your new API key',
      'apiKeySecretWarning': 'This key won’t be shown again. Copy it and keep it somewhere safe.',
      'apiKeySecretCopy': 'Copy key',
      'apiKeySecretCopied': 'Copied',
      'apiKeySecretDone': 'Got it',
      'apiKeyUsageTitle': 'Key usage',
      'apiKeyUsageIntro': 'Requests per day (UTC) over the last 7 days.',
      'apiKeyUsageRequests': 'Requests',
      'apiKeyUsageRejected': 'Rejected (rate limit)',
      'apiKeyUsageEmpty': 'No requests in the last 7 days.',
      'apiKeyUsageError': 'Couldn’t load the usage.',
      'apiKeyUsageDay': '{date}: {requests} requests, {rejected} rejected',
      'apiKeyNotFound': 'This key no longer exists.',
      'apiKeyAlreadyRevoked': 'This key has already been revoked.',
      'apiKeyForbidden': 'This scope can’t be granted on your account.',
      'apiScopeMarketRead': 'Market data (prices and candles)',
      'apiScopeIndicatorsRead': 'Technical indicators',
      'apiScopeStrategiesRead': 'Strategies and previews',
      'apiScopeSignalsRead': 'Signals',
      'apiScopeStream': 'Live price stream',
      'apiScopeBacktestsRead': 'Your backtests',
      'apiScopeNewsRead': 'News',
      'apiScopeNewsWrite': 'Add news (admins only)',
      'apiScopeTriadWrite': 'Send TRIAD events (admins only)',
      'apiScopeApexWrite': 'Send GOLD APEX events (admins only)',
      'apiScopeOther': 'Other permission',
      'apiKeyUsageRejectedShort': 'Rejected',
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
      'verify': 'التحقق',

      // Validators
      'emailRequired': 'البريد الإلكتروني مطلوب',
      'enterValidEmail': 'يُرجى إدخال بريد إلكتروني صحيح',
      'passwordRequired': 'كلمة المرور مطلوبة',
      'passwordMinChars': '8 أحرف على الأقل',
      'passwordNeedsNumber': 'يُرجى إضافة رقم واحد على الأقل',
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
      'chooseAlerts': 'اختيار التنبيهات المراد استلامها',
      'logOut': 'تسجيل الخروج',
      'confirmLogOut': 'هل أنت متأكد أنك تريد تسجيل الخروج؟',
      'guestEmail': 'guest@example.com',
      'language': 'اللغة',
      'chooseAppLanguage': 'اختيار لغة التطبيق',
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
      'enterYourName': 'يُرجى إدخال اسمك',
      'enterYourEmail': 'يُرجى إدخال بريدك الإلكتروني',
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

      // Markets (redesign 2026-10)
      'selected': 'محدد',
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
      'appearanceSubtitle': 'فاتح أو داكن أو حسب جهازك',
      'editProfileHint': 'تعديل الملف الشخصي',
      'loggingOut': 'جارٍ تسجيل الخروج…',
      'offlineBannerTitle': 'أنت غير متصل',
      'offlineBannerBody': 'نعرض آخر بيانات وصلت.',
      'developer': 'المطوّر',

      // FX sessions (redesign 2026-10)
      'directionLong': 'صعود',
      'directionShort': 'هبوط',
      'directionNeutral': 'محايد',
      // Home + Market (redesign 2026-10, stage A)
      'ohlcOpen': 'افتتاح',
      'ohlcHigh': 'أعلى',
      'ohlcLow': 'أدنى',
      'ohlcClose': 'إغلاق',
      'watchlistEmpty': 'الذهب غير متاح حاليًا',
      'watchlistEmptyBody': 'لم يُدرج الخادم أداة الذهب. يُرجى المحاولة مرة أخرى بعد قليل.',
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
      'marketCacheClearFailed': 'تعذّر مسح بيانات السوق المحفوظة. يُرجى المحاولة مجددًا.',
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
      'workspaceLabel': 'مساحة العمل: {name}',
      'workspacePickerTitle': 'مساحات العمل',
      'workspacePickerNote': 'تُزامَن مع مساحات العمل على الويب، ويُستخدم منها فقط الإطار الزمني ونوع الرسم والمؤشرات التي يعرضها هذا الرسم.',
      'workspaceDefault': 'الافتراضية',
      'done': 'تم',
      'chartEmpty': 'لا يوجد سجل أسعار لهذا الإطار الزمني بعد.',
      'chartError': 'تعذّر تحميل الرسم البياني.',
      'chartLabel': 'رسم {symbol} على {timeframe}. آخر سعر {price}، {change} خلال الشموع الظاهرة. الأعلى {high}، الأدنى {low}.',
      'zoneEntry': 'الدخول',
      'zoneTarget': 'الهدف',
      'zoneStop': 'الوقف',
      'probabilityCaption': 'فرصة بلوغ الهدف قبل الوقف',
      'riskRewardLabel': 'العائد : المخاطرة',
      'validUntil': 'صالحة حتى {time}',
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
      'alertErrorEmpty': 'يُرجى إدخال سعر',
      'alertErrorInvalid': 'يُرجى إدخال رقم صحيح',
      'alertErrorPositive': 'يجب أن يكون السعر أكبر من صفر',
      'alertErrorCurrent': 'هذا هو السعر الحالي',
      'alertCreateFailed': 'تعذّر حفظ التنبيه. يُرجى المحاولة مجددًا.',
      'alertActive': 'نشط',
      'alertPaused': 'متوقف',
      'alertTriggered': 'تم التنبيه',
      'alertPause': 'إيقاف مؤقت',
      'alertResume': 'استئناف',
      'alertDelete': 'حذف',
      'alertDeleted': 'تم حذف التنبيه',
      'alertRestoreInexact': 'تعذّرت استعادة التنبيه كما كان.',
      'alertActionFailed': 'لم تنجح العملية. يُرجى المحاولة مجددًا.',
      'undo': 'تراجع',
      'alertRowRises': 'يرتفع إلى {price}',
      'alertRowFalls': 'ينخفض إلى {price}',
      'alertRowMoves': 'يتحرك ±{pct}%',
      'alertRowMovesWithin': 'يتحرك ±{pct}% خلال {minutes} دقيقة',
      'alertLimitReached': 'بلغ عدد التنبيهات النشطة الحد الأقصى. يُرجى إيقاف تنبيه أو حذفه ثم المحاولة مجددًا.',
      'alertRejected': 'لم يقبل الخادم هذا التنبيه. يُرجى التحقق من المستوى ومدة الصلاحية ثم المحاولة مجددًا.',
      'alertGone': 'لم يعد هذا التنبيه موجودًا. يُرجى السحب لتحديث القائمة.',
      'alertRowLabel': '{rule}، {state}. يمكن السحب للحذف.',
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
      'sourceUnavailable': 'غير متصل',
      'directionUp': 'صعود',
      'directionDown': 'هبوط',
      'directionFlat': 'دون تغيير',
      'tryAgain': 'إعادة المحاولة',
      'pickerInterrupted': 'لم يكتمل اختيار الملف أو الصورة في المرة السابقة. يُرجى المحاولة مجددًا.',
      'somethingWentWrong': 'حدث خطأ ما',
      'loading': 'جارٍ التحميل',
      'showPassword': 'إظهار كلمة المرور',
      'hidePassword': 'إخفاء كلمة المرور',
      // Profile + Settings (redesign 2026-10, stage B)
      'passwordAndSecurity': 'كلمة المرور والأمان',
      'passwordAndSecuritySubtitle': 'تغيير كلمة المرور',
      'settings': 'الإعدادات',
      'settingsSubtitle': 'المظهر، اللغة، وضع البيانات المنخفضة',
      // AUD1a
      'secureConnectionFailedTitle': 'تعذّر الاتصال الآمن',
      'checkDeviceDateTimeHint': 'يُرجى التحقق من تاريخ ووقت هاتفك، ثم المحاولة مرة أخرى.',
      'apiErrCertificate': 'تعذّر الاتصال الآمن. يُرجى التحقق من تاريخ ووقت هاتفك، ثم المحاولة مرة أخرى.',
      'webViewOldHint': 'قد لا تظهر الصفحات بشكل صحيح. حدّث Android System WebView من Google Play.',
      'webViewUpdate': 'تحديث',
      'webViewHintDismiss': 'إغلاق',
      'webViewUpdateFailed': 'تعذّر فتح Google Play.',
      'commentsShowMoreReplies': 'عرض المزيد من الردود',
      'helpAndAbout': 'المساعدة وحول التطبيق',
      'helpAndAboutSubtitle': 'أسئلة، معلومات قانونية، نسخة التطبيق',
      'save': 'حفظ',
      'changePhoto': 'تغيير الصورة',
      'discardChangesTitle': 'تجاهل التغييرات؟',
      'discardChangesBody': 'ستضيع التعديلات التي أجريتها على ملفك.',
      'discard': 'تجاهل',
      'keepEditing': 'متابعة التعديل',
      'changePasswordIntro': 'يُرجى إدخال كلمة المرور الحالية، ثم اختيار كلمة جديدة.',
      'riskLimits': 'حدود المخاطرة',
      'riskPerTradeLabel': 'المخاطرة لكل صفقة',
      'riskDailyLabel': 'حد الخسارة اليومي',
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
      'faqAccuracyQ': 'ما مدى دقة النموذج؟',
      'faqAccuracyA': 'يعرض تبويب الإشارات نسبة الإشارات السابقة التي بلغت الهدف قبل الوقف، وعدد الإشارات التي بُنيت عليها النسبة. الدقة السابقة ليست وعدًا بنتائج مستقبلية.',
      'thirdPartyNotices': 'تراخيص الطرف الثالث',
      'thirdPartyNoticesSubtitle': 'تراخيص المصادر المفتوحة، ومنها الخطوط',
      'versionLine': 'الإصدار {version} ({build})',
      'legalDataTitle': 'البيانات على هذا الهاتف',
      'legalUpdated': 'آخر تحديث: 25 تشرين الأول 2026',
      'legalRiskIntro': 'يُرجى قراءة هذا قبل استخدام أي تحليل في التطبيق. يوضّح ما يفعله التطبيق وما لا يفعله، وحدود كل ما يعرضه.',
      'legalRisk1Title': '1. ما هو التطبيق',
      'legalRisk1Body': 'AI Trading Assistance أداة بحث ودعم قرار للذهب (XAU/USD). يعرض الرسوم البيانية وتقييم النموذج وحسابات حجم الصفقة بناءً على أرقام تُدخلها. ليس نصيحة مالية، وليس وسيطًا، ولا يفتح الصفقات أو يعدّلها أو يغلقها أبدًا. أي قرار تداول وعواقبه تعود إليك.',
      'legalRisk2Title': '2. مخاطر التداول',
      'legalRisk2Body': 'ينطوي تداول الذهب على مخاطر عالية وقد لا يناسب الجميع. المنتجات ذات الرافعة قد تفقد قيمتها بسرعة. لا تتداول بمال لا تستطيع تحمّل خسارته. أمر وقف الخسارة تعليمة وليس وعدًا، فقد يقفز السعر متجاوزًا إياه. ومنطقة الدخول منطقة اهتمام، وقد لا يُنفَّذ أمر عندها.',
      'legalRisk3Title': '3. مخرجات النموذج تقديرات',
      'legalRisk3Body': 'الاحتمال هو تقدير النموذج لبلوغ الهدف قبل الوقف. قد يكون خاطئًا، وليس تنبؤًا بأن شيئًا ما سيحدث. الأسباب المعروضة تشرح المخرجات، ولا تثبت أن السوق سيتبعها.',
      'legalRisk5Title': '4. حسابات المخاطرة تعتمد على مدخلاتك',
      'legalRisk5Body': 'يُحسب حجم الصفقة والمبلغ المعرّض للخسارة ومطابقة الحدود من رأس المال ونسبة المخاطرة والدخول والوقف التي تُدخلها، مع افتراض تنفيذ الوقف عند سعره. لا يخمّن التطبيق تفاصيل الوسيط: يعرض الحجم بوحدات الأصل الأساسي لا باللوتات، ولا يحسب الهامش.',
      'legalRisk6Title': '5. عن هذه الوثيقة',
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
      'expertSubscribe': 'الاشتراك',
      'sizeTrade': 'احسب حجم الصفقة',
      // Auth, Assistant, Notifications, News (redesign 2026-10, stage C)
      'welcomeBody': 'رسوم بيانية واحتمالات نموذج وحدود مخاطرك الخاصة للذهب والعملات، وكل قرار يبقى لك.',
      'createAccountAction': 'إنشاء حساب',
      'logIn': 'تسجيل الدخول',
      'haveAccount': 'لديك حساب؟',
      'noAccount': 'جديد هنا؟',
      'registerTitle': 'إنشاء حساب',
      'fullName': 'الاسم الكامل',
      'fullNameRequired': 'يُرجى إدخال اسمك الكامل.',
      'fullNameTooLong': 'يُرجى أن يكون الاسم أقل من 60 حرفًا.',
      'confirmPasswordLabel': 'تأكيد كلمة المرور',
      'passwordCheckLength': '8 أحرف أو أكثر',
      'passwordCheckLetter': 'حرف',
      'passwordCheckNumber': 'رقم',
      'passwordMaxChars': '128 حرفًا كحد أقصى',
      'passwordNeedsLetter': 'يُرجى إضافة حرف واحد على الأقل',
      'checkMet': 'متحقق',
      'checkNotMet': 'غير متحقق',
      'registerAdviceAck': 'أفهم أن هذا ليس نصيحة مالية.',
      'registerAdviceRequired': 'يُرجى تأكيد أنك تفهم أن التطبيق لا يقدّم نصيحة مالية.',
      'registerFailed': 'تعذّر إنشاء حسابك. يُرجى المحاولة مجددًا.',
      'loginTitle': 'أهلًا بعودتك',
      'loginFailed': 'تعذّر تسجيل دخولك. يُرجى المحاولة مجددًا.',
      'otpTitle': 'التحقق من رقم واتساب',
      'otpBody': 'يُرجى إدخال الرمز المكوّن من 5 أرقام الذي أُرسل عبر واتساب إلى',
      'otpLabel': 'رمز التحقق',
      'otpIncomplete': 'يُرجى إدخال الأرقام الخمسة كلها.',
      'otpVerify': 'التحقق',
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
      'notifActionFailed': 'لم ينجح ذلك. يُرجى المحاولة مجددًا.',
      'notifLoadError': 'تعذّر تحميل الإشعارات.',
      'notifEmptyTitle': 'لا جديد لديك',
      'notifEmptyBody': 'ستظهر هنا تنبيهات الأسعار وفرص النموذج وإشعارات الحساب.',
      'notifFilterEmpty': 'لا شيء ضمن «{kind}»',
      'alertsEmptyTitle': 'لا توجد تنبيهات أسعار',
      'alertsEmptyBody': 'يُرجى فتح أداة من الرئيسية والضغط على «ضبط تنبيه» لتلقّي إشعار عندما يبلغ السعر مستوى محددًا.',
      'alertsHint': 'يُحذف الصف بسحبه، ويفتح الضغط عليه الأداة.',
      'moodTitle': 'مزاج السوق · 24 ساعة',
      'moodPositive': 'يميل للإيجابية',
      'moodNegative': 'يميل للسلبية',
      'moodMixed': 'متباين',
      'moodNone': 'لا توجد أخبار كافية بعد',
      'moodCounts': '{positive} إيجابي، {neutral} محايد، {negative} سلبي',
      'moodTitleWindow': 'مزاج السوق · {period}',
      'moodLastPeriod': 'آخر {period}',
      'moodNoGoldNews': 'لا توجد أخبار عن الذهب حاليًا',
      'sentimentPositive': 'إيجابي',
      'sentimentNegative': 'سلبي',
      'sentimentLabel': 'نبرة الخبر: {label}',
      'sentimentNote': 'وسم النبرة قراءة نموذج للنص، وليس توقعًا للسعر.',
      'newsEmpty': 'لا توجد أخبار حاليًا',
      'newsEmptyBody': 'يُرجى السحب للأسفل للتحقق مجددًا.',
      'newsAllSources': 'كل المصادر',
      'newsSourcesFilter': 'مصدر الأخبار',
      'newsSourceEmpty': 'لا توجد أخبار من هذا المصدر حاليًا. يُرجى اختيار مصدر آخر أو السحب للأسفل للتحقق مجددًا.',
      'headlineTitle': 'أثر عنوان على الذهب',
      'headlineHint': 'يُرجى لصق عنوان أو أكثر لمعرفة أثره المحتمل على الذهب',
      'headlineFieldLabel': 'العناوين، عنوان واحد في كل سطر',
      'headlineCounter': 'العناوين: {count}/{max}',
      'headlineTooMany': 'الحد الأقصى {max} عنوانًا في كل مرة.',
      'headlineTooLong': 'السطر {line} أطول من الحد المسموح ({max} حرف).',
      'headlineCheck': 'فحص الأثر',
      'headlineClear': 'مسح',
      'headlinePositive': 'إيجابي للذهب',
      'headlineNegative': 'سلبي للذهب',
      'headlineNeutral': 'محايد',
      'headlineModel': 'النموذج: {model}',
      'headlineModelNote': 'تقدير من نموذج لغوي، وليس نصيحة استثمارية.',
      'headlineUnavailable': 'فحص العناوين غير متاح حاليًا.',
      'headlineResults': 'النتائج',
      'newsLoadError': 'تعذّر تحميل الأخبار.',
      'newsNotFound': 'هذا الخبر لم يعد متاحًا.',
      'comments': 'التعليقات',
      'commentsTitle': 'التعليقات · {count}',
      'commentsEmpty': 'لا توجد تعليقات بعد',
      'commentsEmptyBody': 'لم يشارك أحد رأيه في هذا الخبر بعد.',
      'commentHint': 'إضافة تعليق',
      'commentSend': 'نشر التعليق',
      'commentDelete': 'حذف التعليق',
      'commentDeleted': 'تم حذف التعليق',
      'commentActionFailed': 'لم ينجح ذلك. يُرجى المحاولة مجددًا.',
      'newsOpenOriginal': 'فتح المقال الأصلي',
      'newsOpenOriginalHint': 'يفتح المقال كاملًا داخل التطبيق',
      'newsOpenOriginalFailed': 'تعذّر فتح المقال. يُرجى المحاولة مرة أخرى.',
      'newsNoSummary': 'لا يوجد ملخص لهذا الخبر.',
      'readerBack': 'العودة إلى الخبر',
      'readerOpenInBrowser': 'فتح في المتصفح',
      'readerOpenInBrowserHint': 'يفتح هذه الصفحة في تطبيق المتصفح',
      'readerLoadingPage': 'جارٍ تحميل المقال',
      'readerErrorTitle': 'تعذّر تحميل الصفحة',
      'readerErrorBody': 'قد يكون الموقع بطيئًا أو غير متاح. يُرجى المحاولة مجددًا أو فتحه في المتصفح.',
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
      'asstContextBody': 'يُرجى اختيار أداة. يقرأ المساعد سعرها الحي وتغيّرها خلال 24 ساعة، إضافةً إلى آخر الأخبار وأحداث الدولار القادمة.',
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
      'chatErrInvalid': 'تعذّر إرسال هذه المحادثة. يُرجى بدء محادثة جديدة ثم المحاولة مرة أخرى.',
      'chatErrUnavailable': 'المساعد غير متاح الآن. يُرجى المحاولة لاحقًا.',
      'chatErrBusy': 'المساعد مشغول الآن. يُرجى المحاولة بعد قليل.',
      'chatErrBusyIn': 'المساعد مشغول الآن. يُرجى المحاولة بعد {seconds} ث.',
      'chatErrUnknownInstrument': 'لا يستطيع المساعد استخدام هذه الأداة. يُرجى اختيار أداة أخرى من «السياق».',
      'chatErrTimeout': 'استغرق المساعد وقتًا طويلًا. يُرجى المحاولة مرة أخرى.',
      'chatErrOffline': 'أنت غير متصل. لم يُرسَل.',
      'chatErrStopped': 'أُوقف قبل الإجابة.',
      'chartActionTitle': 'حلّل صورة رسم بياني',
      'chartActionBody': 'يُرجى إرسال لقطة شاشة لرسم أسعار. يقرأ الذكاء الاصطناعي الاتجاه والمستويات الرئيسية والأشكال الفنية.',
      'chartPreviewLabel': 'صورة الرسم البياني للتحليل',
      'chartFileSize': '{type} · {size} ميغابايت',
      'chartFileSizeUnknownType': '{size} ميغابايت',
      'chartRemove': 'إزالة',
      'chartAnalyzing': 'جارٍ تحليل صورة الرسم البياني…',
      'chartFailed': 'تعذّر تحليل الرسم البياني.',
      'chartOffline': 'أنت غير متصل. لم يُرسَل أي شيء.',
      'chartOrAsk': 'أو اطرح سؤالًا',
      'chartErrQuota': 'استخدمت كل تحليلات الرسوم لهذا اليوم.',
      'chartErrTooLarge': 'هذه الصورة أكبر من 5 ميغابايت. يُرجى اختيار صورة أصغر أو قصّها.',
      'chartErrWrongType': 'يُرجى استخدام صورة PNG أو JPEG أو WebP.',
      'chartErrTooSmall': 'الصورة صغيرة جدًا. يُرجى استخدام 200 × 200 بكسل على الأقل.',
      'chartErrTooManyPixels': 'عدد بكسلات الصورة كبير جدًا. يُرجى استخدام لقطة شاشة عادية.',
      'chartErrInvalid': 'تعذّرت قراءة هذا الملف كصورة.',
      'chartErrNotChart': 'لا تبدو هذه الصورة رسمًا بيانيًا للأسعار، وقد احتُسب لها تحليل.',
      'chartErrCouldNot': 'تعذّر تحليل الصورة واحتُسب لها تحليل. يُرجى تجربة صورة أخرى.',
      'chartErrBusy': 'خدمة التحليل مشغولة الآن. يُرجى المحاولة بعد قليل.',
      'chartErrBusyIn': 'خدمة التحليل مشغولة الآن. يُرجى المحاولة بعد {seconds} ث.',
      'chartErrUnavailable': 'تحليل الرسوم غير متاح الآن. يُرجى المحاولة لاحقًا.',
      'chartErrTimeout': 'استغرق التحليل وقتًا طويلًا. يُرجى المحاولة مرة أخرى.',
      'chartStillAnalysing': 'ما زال التحليل جاريًا، قد يستغرق حتى {duration}',
      'chartTakingLong': 'يستغرق هذا وقتًا أطول من المتوقع',
      'chartCheckResult': 'التحقق من النتيجة',
      'chartStored': 'الصورة نفسها خلال 24 ساعة: نتيجة محفوظة لم تُحتسب',
      'chartResultTitle': 'تحليل الرسم',
      'chartViewAnalysis': 'عرض التحليل',
      'chartMore': 'خيارات إضافية',
      'chartDelete': 'حذف',
      'chartDeleteTitle': 'حذف هذا التحليل؟',
      'chartDeleteBody': 'لا يمكن التراجع.',
      'chartDeleted': 'تم حذف التحليل.',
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
      'authOffline': 'أنت غير متصل. يُرجى الاتصال بالإنترنت ثم المحاولة مجددًا.',
      'welcomeTitle': 'طريقة أوضح لقراءة الأسواق.',
      'loginSubtitle': 'يُرجى تسجيل الدخول لمتابعة الأبحاث.',
      'registerSubtitle': 'يستغرق الأمر دقيقة، ثم تؤكّد بريدك.',
      'authDisclaimer': 'للتحليل ودعم القرار فقط. ليس نصيحة مالية، وليس وسيطًا.',
      'notAdviceNotice': 'الإشارات لأغراض تعليمية وليست نصيحة استثمارية.',
      'otpVerifiedRow': 'تم التحقق من رقم واتساب',
      'communityPosts': 'المنشورات',
      'postsIntro': 'أفكار يشاركها أعضاء المجتمع. ليست نصيحة مالية.',
      'postsEmptyTitle': 'لا منشورات بعد',
      'postsEmptyBody': 'يمكن هنا مشاركة ما تجري مراقبته في الذهب أو العملات.',
      'postsLoadError': 'تعذّر تحميل المنشورات.',
      'newPost': 'منشور جديد',
      'newPostTitle': 'منشور جديد',
      'newPostAs': 'تنشر باسم {name}',
      'newPostLabel': 'منشورك',
      'newPostHint': 'ماذا تراقب في الذهب أو العملات؟',
      'newPostInstrument': 'الأداة (اختياري)',
      'newPostNote': 'المنشورات علنية لكل من في المجتمع. يُرجى مشاركة التحليل، لا تعليمات التداول.',
      'newPostNotAdvice': 'الآراء المشاركة ليست نصيحة مالية.',
      'postAction': 'نشر',
      'postShared': 'تم نشر المنشور',
      'postFailed': 'لم يُنشر المنشور. يُرجى التحقق من الاتصال ثم المحاولة مجددًا.',
      'postOffline': 'أنت غير متصل. لم يُرسَل منشورك.',
      'postOptions': 'خيارات المنشور',
      'postDelete': 'حذف المنشور',
      'postDeleted': 'تم حذف المنشور',
      'postActionFailed': 'لم ينجح ذلك. يُرجى المحاولة مجددًا.',
      'postLikes': 'إعجاب، {count}',
      'postOpenInstrument': 'فتح {symbol}',
      'postReport': 'الإبلاغ عن المنشور',
      'postReported': 'تم الإبلاغ',
      'reportTitle': 'الإبلاغ عن هذا المنشور',
      'reportBody': 'أخبرنا ما المشكلة. سيراجعه مشرف، ولن يعرف الكاتب من أبلغ.',
      'reportSpam': 'رسائل مزعجة أو إعلان',
      'reportMisleading': 'مضلّل أو يعد بأرباح',
      'reportAbusive': 'مسيء أو يحضّ على الكراهية',
      'reportOther': 'سبب آخر',
      'reportSend': 'إرسال البلاغ',
      'reportSent': 'شكرًا. سيراجع مشرف هذا المنشور.',
      // R6b: الأدوار + المنشورات الحقيقية
      'postAuthorWithRole': '{name}، {role}',
      'postLockedNote': 'للمشتركين',
      'postCommentsLocked': 'التعليقات للمشتركين',
      'postReadMore': 'قراءة المزيد',
      'postShowLess': 'عرض أقل',
      'newPostSubscribersOnly': 'للمشتركين فقط',
      'newPostSubscribersOnlyHint': 'يقرأ المنشور كاملًا مشتركوك فقط، ويرى غيرهم مقتطفًا قصيرًا.',
      'postForbidden': 'لا يمكنك النشر من هذا الحساب الآن. نصّك محفوظ.',
      'postDailyLimit': 'بلغت حدّ المنشورات اليوم. يُرجى المحاولة مجددًا بعد {wait}.',
      'postDailyLimitLater': 'بلغت حدّ المنشورات اليوم. يُرجى المحاولة مجددًا لاحقًا.',
      'waitHours': '{n} س',
      'postRejected': 'لا يمكن نشر هذا المنشور كما هو. يُرجى مراجعة النص والروابط ثم المحاولة مجددًا.',
      'postGone': 'لم يعد هذا المنشور موجودًا.',
      'postNotAllowed': 'لا يمكنك تنفيذ ذلك على هذا المنشور.',
      'postEdit': 'تعديل',
      'editPostTitle': 'تعديل المنشور',
      'postSaveChanges': 'حفظ التعديلات',
      'postEdited': '(مُعدَّل)',
      'postEditSaved': 'تم حفظ التعديلات',
      'postEditExpired': 'انتهت مدة التعديل المتاحة لهذا المنشور',
      'postEditRejected': 'يتعذّر حفظ هذا التعديل كما هو. يُرجى مراجعة النص والروابط ثم المحاولة مجددًا.',
      'postEditOffline': 'لا يوجد اتصال. لم تُحفَظ التعديلات.',
      'postDiscardEditsTitle': 'تجاهل التعديلات؟',
      'postDiscardEditsBody': 'ستُفقَد التعديلات التي أُجريت على هذا المنشور.',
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
      'expertOpenProfile': '{name}، خبير. فتح الملف',
      'expertSubscribeToPlan': 'الاشتراك مع {name}، خطة {plan}',
      'subscribeDemoPayments': 'لا أموال حقيقية: مدفوعات تجريبية. تُدخل بطاقة تجريبية في الصفحة التالية، وليس في التطبيق.',
      'subscribeContinue': 'متابعة إلى الدفع',
      'checkoutAlreadySubscribed': 'أنت مشترك أصلًا مع {name}.',
      'checkoutPlanUnavailable': 'هذه الخطة لم تعد متاحة. لم يُسحب أي مبلغ.',
      'checkoutOwnPlan': 'لا يمكنك الاشتراك في خطتك أنت.',
      'checkoutSignedOut': 'انتهت الجلسة. يُرجى تسجيل الدخول من جديد للاشتراك.',
      'checkoutRateLimited': 'محاولات كثيرة. يُرجى المحاولة بعد قليل.',
      'checkoutRateLimitedIn': 'محاولات كثيرة. يُرجى المحاولة بعد {wait}.',
      'checkoutFailed': 'فشل الدفع. لم يُسحب أي مبلغ.',
      'checkoutPending': 'جارٍ تأكيد الدفع. يُرجى السحب للتحديث بعد قليل.',
      'checkoutExpired': 'انتهت صلاحية صفحة الدفع. لم يتغيّر شيء.',
      'checkoutNothingChanged': 'أُغلقت صفحة الدفع. لم يتغيّر شيء.',
      'checkoutOffline': 'ستُفتح صفحة الدفع عند عودة الاتصال. لم يُسحب أي مبلغ.',
      'checkoutLoading': 'جارٍ تحميل صفحة الدفع',
      'checkoutClose': 'إغلاق صفحة الدفع',
      'checkoutTitle': 'الدفع',
      'checkoutErrorTitle': 'لم تُحمَّل صفحة الدفع',
      'checkoutErrorBody': 'لم يُسحب أي مبلغ. يُرجى التحقق من الاتصال ثم المحاولة مجددًا.',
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
      'planStartTrial': 'بدء التجربة المجانية ({days})',
      'planTrialThen': '{days} مجانًا، ثم {price}',
      'planSubscribeFor': 'الاشتراك · {price}',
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
      'postsOfflineAction': 'أنت غير متصل. يُرجى المحاولة مجددًا عند الاتصال.',
      // Signals list + detail (stage D1)
      'signalsListTitle': 'الفرص',
      'signalsOfflineAction': 'أنت غير متصل. يُرجى المحاولة مجددًا عند الاتصال.',
      'signalPlanTitle': 'الخطة',
      // الاستراتيجية (A3): أسباب الطرق، درجة التأثير، طلب التحليل
      // واجهة الاستراتيجية (A3b): قسم الطريقة، سطر البطاقة، طلب التحليل
      'strategyCardSummary': '{method} · {instruments}',
      'reasonsShowMore': 'أسباب أخرى ({count})',
      'reasonsShowLess': 'أسباب أقل',
      'backToSignals': 'العودة إلى الإشارات',

      // Insights

      // Backtest
      // Workspaces (D4)
      'workspaces': 'مساحات العمل',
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
      'expertActionFailed': 'لم ينجح ذلك ولم يتغيّر شيء. يُرجى المحاولة مجددًا.',
      'subscribeNote': 'هذه نصيحة من شخص يشارك رأيه الخاص. ليست نصيحة مالية، وهذا التطبيق ليس وسيطًا.',
      'subscribeOffline': 'أنت غير متصل. لم يُرسل شيء. يُرجى المحاولة مجددًا عند الاتصال.',
      'subscribeFailed': 'لم يكتمل الاشتراك ولم يُحتسب أي مبلغ. يُرجى المحاولة مجددًا.',
      'chatDisclaimer': 'الخبراء يشاركون آراءهم، وليست نصيحة مالية. لسنا وسيطًا.',
      'chatEmptyTitle': 'بدء المحادثة',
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
      'chatActionFailed': 'لم ينجح ذلك. يُرجى المحاولة مجددًا.',
      'chatOptions': 'خيارات المحادثة',
      'chatBlock': 'حظر المحادثة',
      'chatUnblock': 'إلغاء الحظر',
      'chatBlockTitle': 'حظر هذه المحادثة؟',
      'chatBlockBody': 'لن يتمكن أي طرف من إرسال رسائل حتى يُلغى الحظر.',
      'chatBlockConfirm': 'حظر',
      'chatBlockedByMe': 'هذه المحادثة محظورة من جهتك',
      'chatBlockedByOther': 'هذه المحادثة محظورة من الطرف الآخر',
      'chatBlockedLabel': 'محظورة',
      'chatBlockedDone': 'تم حظر المحادثة',
      'chatUnblockedDone': 'تم إلغاء الحظر',
      'chatUnblockNotAllowed': 'لا يُلغى الحظر إلا من الطرف الذي فعّله.',
      'chatActionOffline': 'أنت غير متصل. يُرجى المحاولة مجددًا عند عودة الاتصال.',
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
      'dashEditOnWeb': 'تعديل الملف والخطط على الويب',
      'dashEditOnWebHint': 'يفتح استوديو الخبير في متصفحك',
      'dashLinkFailed': 'تعذّر فتح الصفحة. يُرجى المحاولة مجددًا.',
      'dashSeeAsTraders': 'شاهد صفحتك كما يراها المتداولون',
      'dashProfileError': 'تعذّر تحميل ملفك كخبير.',
      'dashNoProfile': 'ليس لديك ملف خبير بعد. أنشئه على الويب.',
      'dashOfflineSection': 'أنت غير متصل. يظهر هذا عند عودة الاتصال.',
      'studioTitle': 'استوديو الخبير',
      'studioSubtitle': 'الملف التعريفي والخطط والأرباح',
      'studioProfile': 'الملف التعريفي',
      'studioProfileHint': 'ما يظهر للمتداولين في صفحتك',
      'studioPlans': 'خطط الاشتراك',
      'studioPlansHint': 'حتى 3 خطط مفعّلة',
      'studioEarnings': 'الأرباح',
      'studioEarningsHint': 'ملخّص المدفوعات التجريبية',
      'studioOpenWeb': 'فتح على الويب',
      'studioOpenWebHint': 'يفتح استوديو الخبير في المتصفح',
      'studioDemoBadge': 'مدفوعات تجريبية',
      'studioDemoNote': 'المدفوعات تجريبية فقط، ولا تُحصَّل أي أموال حقيقية ولا تُدفَع.',
      'studioCreateProfile': 'إنشاء الملف التعريفي',
      'studioNoProfileTitle': 'لا يوجد ملف تعريفي بعد',
      'studioNoProfileBody': 'يُرجى إنشاؤه ليتمكّن المتداولون من العثور على صفحتك والاشتراك في خططك.',
      'studioHeadline': 'العنوان التعريفي',
      'studioHeadlineHint': 'سطر واحد عن أسلوب التداول',
      'studioCounter': '{count} / {max}',
      'studioCounterSpoken': '{count} من {max} حرفًا',
      'studioBio': 'النبذة',
      'studioBioHint': 'يدعم تنسيق Markdown',
      'studioPreview': 'معاينة',
      'studioEditText': 'تحرير',
      'studioBioEmpty': 'لا يوجد ما يُعرض بعد.',
      'studioMarkets': 'الأسواق',
      'studioLanguages': 'اللغات',
      'studioChatEnabled': 'المحادثة مع المشتركين',
      'studioChatEnabledHint': 'يمكن لمشتركي الخطط التي تشمل المحادثة إرسال الرسائل',
      'studioResponseHint': 'مدة الرد المعتادة',
      'studioResponseHintHint': 'مثال: خلال بضع ساعات',
      'studioListed': 'إظهار الملف في قائمة الخبراء',
      'studioListedHint': 'عند الإيقاف، تُخفى الصفحة من قائمة الخبراء.',
      'studioSave': 'حفظ',
      'studioSaved': 'تم الحفظ.',
      'studioHeadlineRequired': 'يُرجى إدخال العنوان التعريفي.',
      'studioTooLong': 'النص طويل جدًا (الحد الأقصى {max}).',
      'studioDiscardBody': 'ستضيع التغييرات التي أُجريت هنا.',
      'studioNewPlan': 'خطة جديدة',
      'studioEditPlan': 'تعديل الخطة',
      'studioNoPlans': 'لا توجد خطط بعد',
      'studioNoPlansBody': 'يُرجى إضافة خطة ليتمكّن المتداولون من الاشتراك.',
      'studioActiveCount': 'المفعّلة: {count} من 3',
      'studioPlanLimit': 'يمكن تفعيل 3 خطط كحد أقصى',
      'studioPlanName': 'اسم الخطة',
      'studioPlanNameRequired': 'يُرجى إدخال اسم الخطة.',
      'studioPlanDescription': 'الوصف (اختياري)',
      'studioPlanPrice': 'السعر',
      'studioPlanPriceInvalid': 'يُرجى إدخال سعر بين 0 و100,000 بمنزلتين عشريتين كحد أقصى.',
      'studioPlanCurrency': 'العملة',
      'studioPlanInterval': 'مدة الدفع',
      'studioMonthly': 'شهري',
      'studioYearly': 'سنوي',
      'studioLockedAfterCreate': 'لا يمكن تغيير العملة ومدة الدفع بعد إنشاء الخطة.',
      'studioTrialDays': 'التجربة المجانية (بالأيام)',
      'studioTrialInvalid': 'من 0 إلى 30 يومًا.',
      'studioPerks': 'ما تشمله الخطة',
      'studioPlanActiveToggle': 'الخطة مفعّلة',
      'studioPlanActiveToggleHint': 'يمكن للمتداولين الاشتراك في الخطط المفعّلة',
      'studioStopPlan': 'إيقاف الخطة',
      'studioStopPlanTitle': 'إيقاف هذه الخطة؟',
      'studioStopPlanBody': 'لن يتمكّن متداولون جدد من الاشتراك فيها، وتستمر الاشتراكات الحالية في التجدد بسعرها.',
      'studioPlanStopped': 'تم إيقاف الخطة.',
      'studioPlanSaved': 'تم حفظ الخطة.',
      'studioPriceChangeNote': 'يسري السعر الجديد على الاشتراكات الجديدة، وعلى كل اشتراك عند تجديده التالي.',
      'studioNeedProfileFirst': 'يُرجى إنشاء الملف التعريفي أولًا.',
      'studioPlanNotFound': 'لم تعد هذه الخطة موجودة.',
      'studioNotExpert': 'استوديو الخبير متاح لحسابات الخبراء فقط.',
      'studioCheckFields': 'لم تُقبل بعض البيانات، يُرجى مراجعتها.',
      'studioLoadError': 'تعذّر التحميل.',
      'studioMrr': 'الإيراد الشهري المتكرر',
      'studioActiveSubscribers': 'المشتركون الفعّالون',
      'studioChurn': 'انتهت خلال آخر 30 يومًا',
      'studioChurnValue': '{pct} ({count})',
      'studioPlatformFee': 'رسوم المنصة: {pct}',
      'studioMonths': 'حسب الشهر',
      'studioMonthLine': 'الإجمالي {gross} · الصافي {net} · الفواتير: {count}',
      'studioRecentInvoices': 'أحدث الفواتير',
      'studioNoEarnings': 'لا توجد مدفوعات بعد',
      'studioNoEarningsBody': 'تظهر هنا المدفوعات التجريبية من المشتركين.',
      'studioInvoicePaid': 'مدفوعة',
      'studioInvoiceRefunded': 'مستردّة',
      'studioInvoiceFailed': 'فشلت',
      'studioInvoicePending': 'قيد الانتظار',
      'studioEditInStudio': 'تعديل الملف والخطط',
      // توقّع النموذج على رسم الأداة (H1)
      // ربط تيليغرام وإذن الإشعارات (H4b)
      'telegramNotConnected': 'غير مربوط',
      'telegramConnectFirst': 'يُرجى ربط تيليغرام أولًا لتشغيل هذه القناة.',
      'telegramConnected': 'مربوط',
      'telegramConnectedAs': 'مربوط بالحساب {handle}',
      'telegramConnect': 'ربط تيليغرام',
      'telegramDisconnect': 'فك الربط',
      'telegramDisconnectLabel': 'فك ربط تيليغرام',
      'telegramDisconnectedSnack': 'تم فك ربط تيليغرام',
      'telegramConnectedSnack': 'تم ربط تيليغرام',
      'telegramOffline': 'أنت غير متصل، لذلك لم يُرسل شيء. يُرجى المحاولة مجددًا عند عودة الاتصال.',
      'telegramStatusError': 'تعذّر التحقق من ربط تيليغرام.',
      'telegramStatusLoading': 'جارٍ التحقق من ربط تيليغرام',
      'telegramSheetIntro': 'يُرجى فتح البوت في تيليغرام والضغط على «ابدأ» (Start). هذا يربط تيليغرام بهذا الحساب لتصل الإشعارات هناك.',
      'telegramStepBot': '1. فتح البوت في تيليغرام',
      'telegramStepCode': '2. الضغط على «ابدأ» (Start)، أو إرسال هذه الرسالة إليه',
      'telegramStepCheck': '3. العودة إلى هنا والتحقق من الربط',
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
      'telegramCodeExpiredBody': 'لم يعد بالإمكان استخدام هذا الرمز. يُرجى المحاولة مجددًا للحصول على رمز جديد.',
      'telegramNewCode': 'الحصول على رمز جديد',
      'telegramNotYet': 'لم يتم الربط بعد. يُرجى إرسال الرمز إلى البوت، ثم التحقق مجددًا.',
      'telegramFailed': 'حدث خطأ ما. يُرجى المحاولة مجددًا.',
      'telegramGettingCode': 'جارٍ تجهيز الرمز',
      'telegramSheetNote': 'يمكنك فك الربط في أي وقت من تفضيلات الإشعارات.',
      'telegramOpen': 'فتح تيليغرام',
      'telegramOpenFailed': 'لم يُفتح تيليغرام. يُرجى نسخ الرابط وفتحه على جهاز فيه تيليغرام، أو إرسال الرسالة أدناه إلى البوت.',
      'telegramDisconnectTitle': 'فصل تيليغرام؟',
      'telegramDisconnectBody': 'ستتوقف الإشعارات عن الوصول إلى تيليغرام. لإعادة الربط ستحتاج إلى رمز جديد.',
      'emailNotAvailable': 'البريد الإلكتروني غير متاح',
      'notifPrefsLoadError': 'تعذّر تحميل إعدادات الإشعارات.',
      'notifPrefsInboxNote': 'كل إشعار يظهر أيضًا في صندوق الإشعارات داخل التطبيق.',
      'pushWhyTitle': 'لماذا نطلب الإذن',
      'pushWhyBody': 'احصل على التنبيهات وفرص الذكاء الاصطناعي حتى عندما يكون التطبيق مغلقًا.',
      'pushWhyAlerts': 'تنبيهات السعر عند الوصول إلى المستوى',
      'pushWhyOpportunities': 'فرص الذكاء الاصطناعي الجديدة لما تتابعه',
      'pushWhyControl': 'تختار الأنواع من هنا ويمكنك إيقاف الإشعارات الفورية في أي وقت.',
      'pushWhyNote': 'قد تتأخر الإشعارات أو لا تصل، لذلك يُرجى مراجعة التطبيق لمعرفة الأحدث.',
      'pushWhyContinue': 'متابعة',
      'pushWhyNotNow': 'ليس الآن',
      'pushTurnedOn': 'الإشعارات الفورية مفعّلة',
      'pushAllowHint': 'يُرجى السماح بالإشعارات لتلقّيها على هذا الهاتف.',
      'pushAllow': 'السماح',
      'pushDeniedHint': 'الإشعارات متوقفة لهذا التطبيق على هذا الهاتف.',
      'pushOpenSettings': 'فتح الإعدادات',
      'pushOpenSettingsFailed': 'تعذّر فتح الإعدادات. يُرجى تفعيل إشعارات هذا التطبيق من إعدادات هاتفك.',
      'notifSendTestPush': 'إرسال إشعار تجريبي إلى هذا الهاتف',
      'notifTestSentPush': 'أُرسلت التجربة. ستظهر على هذا الهاتف بعد لحظات.',
      'pushTestArrived': 'وصل الإشعار التجريبي إلى هذا الهاتف.',
      'pushNoticeOpen': 'فتح',
      'pushChannelName': 'التنبيهات وفرص الذكاء الاصطناعي',
      'pushChannelDescription': 'تنبيهات الأسعار وفرص الذكاء الاصطناعي والرسائل وإشعارات الحساب.',
      'aiSetupsTitle': 'فرص الذكاء الاصطناعي · {symbol} · {timeframe}',
      'aiGoldName': 'الذهب',
      'aiFollowGold': 'أعلمني بفرص الذهب الجديدة',
      'aiFollowHint': 'المتابعة لتلقّي الفرص الجديدة عندما يجد الذكاء الاصطناعي واحدة.',
      'aiFollowOffline': 'المتابعة تحتاج إلى اتصال.',
      'aiFollowFailed': 'تعذّر تغيير ذلك. يُرجى المحاولة مجددًا.',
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
      'aiSetupLineBuy': 'فرصة ذكاء اصطناعي: شراء الذهب',
      'aiSetupLineSell': 'فرصة ذكاء اصطناعي: بيع الذهب',
      'aiSetupLineView': 'عرض',
      'goldName': 'الذهب',
      'goldPriceSpoken': '{price} دولار أمريكي',
      'change24hSpokenUp': 'صعود {value} بالمئة خلال 24 ساعة',
      'change24hSpokenDown': 'هبوط {value} بالمئة خلال 24 ساعة',
      'goldRange24h': 'نطاق 24 ساعة {low} – {high}',
      'change24hSpokenFlat': 'دون تغيير خلال 24 ساعة',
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
      'aiSizeNotFeasible': 'هذا الحجم غير ممكن مع حسابك.',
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
      'aiPeriodLabel': 'الفترة',
      'aiPeriod30d': '30 يومًا',
      'aiPeriod90d': '90 يومًا',
      'aiPeriodAll': 'الكل',
      'aiStatHitRate': 'نسبة الإصابة',
      'aiHitRateSpoken': 'نسبة الإصابة، {value}',
      'aiHitRateLower': 'لا تقل عن {value} بثقة {confidence}',
      'aiHitRateNone': 'لم تبلغ أي فرصة هدفها أو وقفها بعد.',
      'aiHitRateHelp': 'ماذا يعني هذا؟',
      'aiHitRateHelpTitle': 'كيف تُقرأ نسبة الإصابة',
      'aiHitRateHelpRate': 'نسبة الإصابة هي حصة الفرص التي بلغت الهدف قبل الوقف. ولا تُحتسب فيها الفرص التي انتهت صلاحيتها.',
      'aiHitRateHelpLower': 'عندما تكون الفرص قليلة، قد تكون النسبة الحقيقية أقل من النسبة المعروضة. وعبارة «لا تقل عن» تعني أدنى نسبة تتوافق مع هذه النتائج بثقة {confidence} (الحد الأدنى لمجال ويلسون).',
      'aiHitRateHelpSample': 'كلما أُغلقت فرص أكثر، اقترب هذا الحد الأدنى من نسبة الإصابة. وإذا كانت الفرص التي بلغت الهدف أو الوقف أقل من {count}، تظهر النتائج بعلامة «عيّنة صغيرة».',
      'aiHitRateHelpServer': 'تُحسب كل الأرقام على الخادم من جميع فرص الذكاء الاصطناعي المحسومة في الفترة المختارة، لا من الفرص المعروضة أدناه فقط.',
      'aiStatsEmpty': 'لا توجد فرص ذكاء اصطناعي في هذه الفترة.',
      'aiStatsError': 'تعذّر تحميل أداء الذكاء الاصطناعي.',
      'aiStatsUnavailable': 'أداء الذكاء الاصطناعي غير متاح على الخادم حاليًا. يُرجى المحاولة لاحقًا.',
      'aiPastSetupSpoken': 'فرصة سابقة',
      'aiSetupOpened': 'فُتحت {time}',
      'aiSetupClosed': 'أُغلقت {time}',
      'aiUnavailableTitle': 'فرص الذكاء الاصطناعي غير متاحة',
      'aiUnavailableBody': 'تظهر هنا فرص الذهب التي يجدها الذكاء الاصطناعي في المنصّة عند اتصال الخدمة.',
      'exitTime': 'الوقت',
      // R2: أخطاء الـ API (api_error_text.dart)
      'apiErrOffline': 'أنت غير متصل. يُرجى التحقق من الاتصال ثم المحاولة مرة أخرى.',
      'apiErrTimeout': 'استغرق الطلب وقتًا طويلًا. يُرجى المحاولة مرة أخرى.',
      'apiErrRateLimited': 'طلبات كثيرة. يُرجى الانتظار قليلًا ثم المحاولة مرة أخرى.',
      'apiErrRateLimitedIn': 'طلبات كثيرة. يُرجى المحاولة مرة أخرى بعد {seconds} ث.',
      'apiErrGeneric': 'حدث خطأ. يُرجى المحاولة مرة أخرى.',
      'apiErrInvalidCode': 'الرمز غير صحيح أو انتهت صلاحيته.',
      'apiErrPhoneTaken': 'هذا الرقم موثّق مسبقًا في حساب آخر.',
      'apiErrInvalidPhone': 'لا يمكن الوصول إلى هذا الرقم عبر واتساب. يُرجى التحقق منه ثم المحاولة مرة أخرى.',
      'apiErrOtpResendWait': 'يُرجى الانتظار قليلًا قبل طلب رمز جديد.',
      'apiErrOtpTooMany': 'طُلبت رموز كثيرة لهذا الرقم. يُرجى المحاولة لاحقًا.',
      'apiErrBusy': 'الخدمة مشغولة الآن. يُرجى المحاولة بعد قليل.',
      'apiErrServiceUnavailable': 'هذه الخدمة غير متاحة الآن. يُرجى المحاولة لاحقًا.',
      'apiErrImageTooLarge': 'الصورة كبيرة جدًا. الحد الأقصى 5 ميغابايت.',
      'apiErrUnsupportedImage': 'يُرجى استخدام صورة PNG أو JPEG أو WebP.',
      'apiErrImageTooSmall': 'الصورة صغيرة جدًا ولا يمكن قراءتها.',
      'apiErrInvalidImage': 'تعذّرت قراءة هذا الملف كصورة.',
      'apiErrNotAChart': 'لا تبدو هذه الصورة رسمًا بيانيًا للأسعار.',
      'apiErrBlocked': 'لا يمكن الرد على هذا الطلب. يُرجى تجربة صياغته بشكل آخر.',
      'apiErrCouldNotAnalyse': 'تعذّر تحليل الصورة. يُرجى تجربة صورة أخرى.',
      'apiErrQuotaExceeded': 'استخدمت الحد المتاح لليوم. يتجدد غدًا.',
      'apiErrRephrase': 'لم نحصل على جواب هذه المرة. يُرجى تجربة صياغة السؤال بشكل آخر.',
      // R3: الدخول على الخادم الحقيقي
      'authErrWrongCredentials': 'البريد الإلكتروني أو كلمة المرور غير صحيحة.',
      'authErrEmailTaken': 'يوجد حساب بهذا البريد الإلكتروني. يُرجى تسجيل الدخول بدلًا من ذلك.',
      'authErrInactive': 'هذا الحساب معطّل.',
      'authErrTooManyAttempts': 'محاولات دخول كثيرة. يُرجى المحاولة مرة أخرى بعد {wait}.',
      'authErrTooManyAttemptsLater': 'محاولات دخول كثيرة. يُرجى الانتظار بضع دقائق ثم المحاولة مرة أخرى.',
      'authWaitSeconds': '{n} ث',
      'authWaitMinutes': '{n} د',
      'authErrCheckDetails': 'يُرجى التحقق من البيانات ثم المحاولة مرة أخرى.',
      'authErrCurrentPassword': 'كلمة المرور الحالية غير صحيحة.',
      'authErrWeakPassword': 'يُرجى اختيار كلمة مرور أقوى: من 8 إلى 128 حرفًا، فيها حرف ورقم.',
      'phoneLabel': 'رقم واتساب (اختياري)',
      'phoneHelper': 'مع رمز الدولة، مثل ‎+963 944 123 456‎',
      'phoneInvalid': 'يُرجى إدخال الرقم مع رمز الدولة، مثل ‎+963944123456‎.',
      'otpSkip': 'تخطَّ الآن',
      'otpSending': 'جارٍ إرسال الرمز عبر واتساب…',
      'otpNotSent': 'لم يُرسَل الرمز.',
      'otpSkipNote': 'يمكنك التحقق منه لاحقًا من كلمة المرور والأمان.',
      'loginWithCode': 'الدخول برمز واتساب',
      'loginCodeTitle': 'الدخول عبر واتساب',
      'loginCodeSubtitle': 'سنرسل رمزًا من 5 أرقام إلى رقم واتساب الموثّق في حسابك.',
      'loginCodePhoneLabel': 'رقم واتساب',
      'loginCodeSend': 'إرسال الرمز',
      'loginCodeSendIn': 'إرسال الرمز بعد {time}',
      'loginCodeUsePassword': 'الدخول بالبريد الإلكتروني وكلمة المرور',
      'otpLoginCodeTitle': 'إدخال رمز الدخول',
      'otpLoginChangeNumber': 'تغيير الرقم',
      'otpLoginNote': 'لا يصل الرمز عبر واتساب إلا إذا كان هذا الرقم موثّقًا في حساب.',
      'otpLoginUnavailable': 'الدخول برمز واتساب غير متاح الآن. يُرجى تسجيل الدخول بالبريد الإلكتروني وكلمة المرور.',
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
      'whatsappCouldNotRemove': 'تعذّرت إزالة الرقم. يُرجى المحاولة مرة أخرى.',
      'passwordChangedLogInAgain': 'تم تحديث كلمة المرور. يُرجى تسجيل الدخول مجددًا بكلمة المرور الجديدة.',
      'emailCannotChange': 'لا يمكن تغيير البريد الإلكتروني من التطبيق.',
      // Coach simulator
      'coachTitle': 'المدرّب التدريبي',
      'coachOpen': 'فتح المدرّب التدريبي',
      'coachLinkHint': 'تداول على أزمات تاريخية حقيقية بحساب تجريبي وخود درجة',
      'coachIntro': 'إعادة مواقف صعبة على الذهب شمعة بشمعة، بحساب تجريبي فيه 10,000 دولار. يُعرض الماضي فقط، وتقيّم الدرجة إدارة المخاطرة والانضباط أكثر من الربح.',
      'coachOffTitle': 'المدرّب مش متاح هلق',
      'coachOffBody': 'رح يفتح أول ما تصير البيانات التاريخية عالسيرفر.',
      'coachYourSessions': 'جلساتك',
      'coachBeginner': 'مبتدئ',
      'coachIntermediate': 'متوسط',
      'coachAdvanced': 'متقدّم',
      'coachStart': 'البدء',
      'coachAccountLine': 'الحساب {balance} · رافعة {leverage}',
      'coachStepTitle': 'خطوة الإعادة',
      'coachStepHint': 'كل "التالي" بيكشف شمعة وحدة من هالحجم. الأصغر أبطأ بس أقرب للتداول الحقيقي.',
      'coachStatusActive': 'شغّالة',
      'coachStatusAbandoned': 'متروكة',
      'coachNoScore': 'بلا درجة',
      'coachMore': 'المزيد',
      'coachFinish': 'الإنهاء والتقييم',
      'coachFinishBody': 'الصفقات المفتوحة بتتسكّر على آخر سعر، وبعدين بتاخد درجتك وتقريرك.',
      'coachAbandon': 'ترك الجلسة',
      'coachAbandonBody': 'الجلسة بتنتهي بلا درجة.',
      'coachAbandonedTitle': 'الجلسة متروكة',
      'coachAbandonedBody': 'انتهت بلا درجة. يُرجى بدء السيناريو من جديد من المدرّب.',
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
      'coachEditLevels': 'تعديل الوقف والهدف',
      'coachClose': 'سكّر',
      'coachClosePart': 'سكّر جزء',
      'coachClosePartHint': 'تأمين جزء من صفقة رابحة عند 1R أو أكتر، أو نقل الوقف لسعر الدخول، بينحسب لك بتقييم إدارة الصفقة.',
      'coachLotsToClose': 'كم لوت بدك تسكّر (من {total})',
      'coachPartOf': 'جزء من #{id}',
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
      'coachSave': 'حفظ',
      'coachErrMargin': 'الهامش الحر ما بيكفي لهالحجم.',
      'coachErrLots': 'يُرجى التأكد من الحجم (اللوت).',
      'coachErrPrice': 'يُرجى التأكد من سعر الأمر: شراء حد تحت السعر، وشراء إيقاف فوقه.',
      'coachErrStop': 'وقف الخسارة بالجهة الغلط من السعر.',
      'coachErrTarget': 'الهدف بالجهة الغلط من السعر.',
      'coachErrNotAvailable': 'بيانات هالسيناريو مش عالسيرفر لسّا.',
      'coachErrTooMany': 'يُرجى إنهاء إحدى الجلسات المفتوحة أو تركها أولًا.',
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
      'coachReportRewrite': 'إعادة كتابة التقرير',
      'coachReportStillTemplate': 'لم يستجب النموذج، لذا ما زال التقرير مكتوبًا من القالب. يُرجى المحاولة لاحقًا.',
      'coachReportLimited': 'تعذّرت إعادة كتابة التقرير الآن. يُرجى المحاولة بعد قليل.',
      'coachStrengths': 'شو مشي منيح',
      'coachMistakes': 'شو لازم تصلّح',
      'coachDrills': 'تمارين للمرة الجاية',
      'coachRules': 'كل القواعد',
      'coachHindsight': 'إعادة تدريبية للماضي، مش نصيحة: وقتها ما حدا كان بيعرف شو رح يصير.',
      'coachTryAgain': 'إعادة تجربة السيناريو',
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
      'subsEmptyFilterBody': 'يُرجى تجربة فلتر آخر.',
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
      'notifTestSentTelegram': 'أُرسلت التجربة. يُرجى التحقق من تيليغرام.',
      'notifTestSentEmail': 'أُرسلت التجربة. يُرجى التحقق من بريدك.',
      'notifTestLinkFirst': 'يُرجى ربط تيليغرام أولًا.',
      'notifTestUnavailable': 'لا يمكن الإرسال عبر هذه القناة الآن. يُرجى المحاولة لاحقًا.',
      'notifTestFailed': 'تعذّر إرسال التجربة. يُرجى المحاولة بعد قليل.',
      'notifTestWait': 'متاح مجددًا بعد 30 ثانية',
      'labTitle': 'مختبر الاستراتيجيات',
      'labRuleBased': 'قواعد ثابتة · ليس ذكاءً اصطناعيًا',
      'labOpen': 'فتح مختبر الاستراتيجيات',
      'labIntro': 'اختبار قواعد الخادم الجاهزة على شموع الذهب السابقة. يحدّد الخادم كل إشارة ويشغّل كل اختبار.',
      'labStrategy': 'الاستراتيجية',
      'labChooseStrategy': 'اختيار استراتيجية',
      'labChangeStrategy': 'تغيير الاستراتيجية',
      'labParameters': 'الإعدادات',
      'labResetDefaults': 'الرجوع إلى الافتراضي',
      'labParamRange': 'بين {min} و{max}',
      'labParamErrNumber': 'يُرجى إدخال رقم',
      'labParamErrInteger': 'يُرجى إدخال رقم صحيح',
      'labParamErrRange': 'يجب أن يكون بين {min} و{max}',
      'labParamErrFastSlow': 'يجب أن يكون السريع أصغر من البطيء',
      'labParamErrOversold': 'يجب أن يكون مستوى التشبّع البيعي أقل من الشرائي',
      'labFixParams': 'صحّح الإعدادات لرؤية الإشارة وتشغيل اختبار.',
      'labCurrentSignal': 'الإشارة الحالية',
      'labSignalBuy': 'شراء',
      'labSignalSell': 'بيع',
      'labSignalNone': 'لا إشارة',
      'labSignalOnCandle': 'على شمعة {time}',
      'labSignalNoneDetail': 'لا شيء على آخر شمعة مغلقة',
      'labLastSignal': 'آخر إشارة: {side} · {time}',
      'labMarketClosedBasis': 'السوق مغلق · بناءً على آخر شمعة مغلقة',
      'labMarkersSpoken': '{count} إشارات معلّمة على الرسم',
      'labBacktest': 'اختبار على البيانات السابقة',
      'labRange': 'الفترة',
      'labRange1m': 'شهر',
      'labRange3m': '3 أشهر',
      'labRange6m': '6 أشهر',
      'labRange1y': 'سنة',
      'labRangeNotOn1m': '{range}: غير متاحة على شموع الدقيقة الواحدة',
      'labRangeSwitched': 'مدة {from} غير متاحة على شموع الدقيقة الواحدة، لذلك أصبحت المدة {to}.',
      'labGoldDataStarts': 'تبدأ بيانات الذهب في {date}',
      'labRun': 'تشغيل الاختبار',
      'labQuota': 'تبقّى {left} من {limit} اختبارًا اليوم',
      'labRules': 'التنفيذ عند افتتاح الشمعة التالية؛ إذا لُمس الوقف والهدف في الشمعة نفسها يُحتسب الوقف؛ تكلفة الذهب {cost} لكل وحدة.',
      'labPastNotPromise': 'نتائج سابقة، وليست وعدًا',
      'labQueued': 'في الانتظار',
      'labRunning': 'قيد التشغيل · {progress}',
      'labRunningHint': 'الخادم يختبر الآن. يمكنك مغادرة هذه الشاشة؛ الاختبار يستمر.',
      'labQueueLong': 'بانتظار أن يبدأ الخادم هذا الاختبار…',
      'labKeepWaiting': 'متابعة الانتظار',
      'labQueueGaveUp': 'لم يبدأ الخادم هذا الاختبار بعد. يُرجى المحاولة لاحقًا.',
      'labQueueGaveUpHint': 'يبقى في الاختبارات السابقة.',
      'labCancel': 'إلغاء الاختبار',
      'labCancelled': 'أُلغي الاختبار',
      'labFailed': 'فشل الاختبار.',
      'labLimitRunning': 'لديك {count} اختبارات قيد التشغيل. يُرجى انتظار انتهاء أحدها أو إلغاؤه.',
      'labLimitDaily': 'بلغت الحد اليومي ({limit} اختبارًا). يُرجى المحاولة مجددًا بعد {time}.',
      'labLimitDailyShort': 'بلغت الحد اليومي للاختبارات. يُرجى المحاولة مجددًا بعد {time}.',
      'labOffline': 'أنت غير متصل. الاختبارات تحتاج إلى اتصال.',
      'labResults': 'النتائج',
      'labStatTrades': 'الصفقات',
      'labStatWinRate': 'نسبة الربح',
      'labStatReturn': 'العائد الكلي',
      'labStatAvgTrade': 'المتوسط لكل صفقة',
      'labStatDrawdown': 'أكبر تراجع',
      'labStatProfitFactor': 'معامل الربح',
      'labStatTradesSpoken': '{value} صفقات',
      'labStatWinRateSpoken': 'نسبة الربح {value}',
      'labStatReturnSpoken': 'العائد الكلي {value}',
      'labStatAvgTradeSpoken': 'المتوسط لكل صفقة {value}',
      'labStatDrawdownSpoken': 'أكبر تراجع {value}',
      'labStatProfitFactorSpoken': 'معامل الربح {value}',
      'labCompare': 'مقارنة',
      'labCompareSelected': 'تم اختيار {count} من {max}',
      'labCompareGo': 'مقارنة',
      'labCompareHint': 'يُرجى اختيار من 2 إلى 6 اختبارات مكتملة.',
      'labCompareOnlyCompleted': 'يمكن مقارنة الاختبارات المكتملة فقط',
      'labCompareSelectedSpoken': 'مُختار للمقارنة',
      'labCompareTitle': 'مقارنة الاختبارات',
      'labCompareMetric': 'المقياس',
      'labCompareStrategy': 'الاستراتيجية',
      'labCompareSettings': 'الإعدادات',
      'labComparePeriod': 'الفترة',
      'labCompareBest': 'الأفضل في هذا الصف',
      'labCompareNoTrades': 'لا توجد صفقات',
      'labCompareBestNote': '★ أفضل قيمة في كل صف. النتائج السابقة لا تَعِد بنتائج مستقبلية.',
      'labCompareChartTitle': 'رأس المال، بدءًا من 100',
      'labCompareChartHint': 'يبدأ كل خط من 100، لتكون المقارنة عادلة مهما اختلف حجم الحساب.',
      'labCompareChartSpoken': 'رسم رأس المال فيه {count} خطوط، يبدأ كلٌّ منها من 100. {lines}',
      'labCompareLineSpoken': '{name} ينتهي عند {value}',
      'labCompareNotCompleted': 'أحد هذه الاختبارات لم يكتمل بعد. يُرجى اختيار اختبارات مكتملة فقط.',
      'labCompareNotFound': 'أحد هذه الاختبارات لم يعد متاحًا.',
      'labCompareError': 'تعذّر تحميل المقارنة.',
      'labFeatureOff': 'الاختبارات غير متاحة على الخادم حاليًا.',
      'labExportCsv': 'تصدير الصفقات (CSV)',
      'labExportOffline': 'يُرجى الاتصال بالإنترنت لتصدير الصفقات.',
      'labExportNotFound': 'هذا الاختبار لم يعد متاحًا.',
      'labExportFailed': 'تعذّر تصدير الصفقات. يُرجى المحاولة مجددًا.',
      'labEquity': 'منحنى رأس المال',
      'labEquitySpoken': 'رأس المال من {start} في {startDate} إلى {end} في {endDate}. الأدنى {low} في {lowDate}، الأعلى {high} في {highDate}.',
      'labEquityStart': 'البداية {value}',
      'labEquityEnd': 'النهاية {value}',
      'labEquityHigh': 'الأعلى {value}',
      'labEquityLow': 'الأدنى {value}',
      'labTrades': 'الصفقات',
      'labTradesEmpty': 'لا صفقات في هذه الفترة.',
      'labShowMoreTrades': 'عرض المزيد من الصفقات',
      'labTradesError': 'تعذّر تحميل الصفقات.',
      'labTradeWin': 'رابحة',
      'labTradeLoss': 'خاسرة',
      'labTradeEven': 'تعادل',
      'labTradeNumber': 'الصفقة {number}',
      'labTradeEntryAt': 'الدخول {time} عند {price}',
      'labTradeExitAt': 'الخروج {time} عند {price}',
      'labExitStop': 'وقف الخسارة',
      'labExitTarget': 'الهدف',
      'labExitPartial': 'هدف جزئي',
      'labExitTrailing': 'وقف متحرّك',
      'labExitBreakeven': 'وقف عند التعادل',
      'labExitOpposite': 'إشارة معاكسة',
      'labExitTime': 'خروج بالوقت',
      'labExitEnd': 'نهاية البيانات',
      'labPastBacktests': 'الاختبارات السابقة',
      'labPastEmpty': 'لا اختبارات بعد.',
      'labPastError': 'تعذّر تحميل اختباراتك السابقة.',
      'labPastOffline': 'أنت غير متصل. ستظهر اختباراتك السابقة عند عودة الاتصال.',
      'labStatusCompleted': 'مكتمل',
      'labStatusFailed': 'فشل',
      'labStatusCancelled': 'ملغى',
      'labResultTitle': 'نتيجة الاختبار',
      'labLastBacktest': 'آخر اختبار',
      'labLoadError': 'تعذّر تحميل الاستراتيجيات.',
      'labOpensResult': 'يفتح النتيجة',
      'stratMaCrossover': 'تقاطع المتوسطات المتحركة (EMA {fast} / {slow})',
      'stratRsiReversal': 'ارتداد RSI (RSI {length}، {oversold} / {overbought})',
      'stratMacdCross': 'تقاطع إشارة MACD ({fast} / {slow} / {signal})',
      'stratBollinger': 'الارتداد عن نطاقات بولينجر ({length}، {std}σ)',
      'stratSupertrend': 'انقلاب Supertrend (ATR {length} × {multiplier})',
      'stratDonchian': 'اختراق قناة دونشيان ({length})',
      'stratMaCrossoverName': 'تقاطع المتوسطات المتحركة',
      'stratRsiReversalName': 'ارتداد RSI',
      'stratMacdCrossName': 'تقاطع إشارة MACD',
      'stratBollingerName': 'الارتداد عن نطاقات بولينجر',
      'stratSupertrendName': 'انقلاب Supertrend',
      'stratDonchianName': 'اختراق قناة دونشيان',
      'stratMaCrossoverDesc': 'شراء عندما يقطع المتوسط الأسي السريع البطيءَ صعودًا، وبيع عندما يقطعه هبوطًا.',
      'stratRsiReversalDesc': 'شراء عندما يعود RSI فوق مستوى التشبّع البيعي، وبيع عندما يعود تحت مستوى التشبّع الشرائي.',
      'stratMacdCrossDesc': 'شراء عندما يقطع خط MACD خطَّ الإشارة صعودًا، وبيع عندما يقطعه هبوطًا.',
      'stratBollingerDesc': 'شراء عندما يعود الإغلاق إلى داخل النطاق السفلي، وبيع عندما يعود إلى داخل النطاق العلوي.',
      'stratSupertrendDesc': 'شراء عندما ينقلب Supertrend للأعلى، وبيع عندما ينقلب للأسفل.',
      'stratDonchianDesc': 'شراء عند أول إغلاق فوق أعلى القناة، وبيع عند أول إغلاق تحت أدناها.',
      'paramFast': 'المتوسط السريع',
      'paramSlow': 'المتوسط البطيء',
      'paramAdxMin': 'أدنى ADX',
      'paramRsiLength': 'طول RSI',
      'paramOversold': 'مستوى التشبّع البيعي',
      'paramOverbought': 'مستوى التشبّع الشرائي',
      'paramSignal': 'متوسط الإشارة',
      'paramZeroFilter': 'فلتر خط الصفر',
      'paramLength': 'الطول',
      'paramStd': 'الانحرافات المعيارية',
      'paramAtrLength': 'طول ATR',
      'paramMultiplier': 'مضاعف ATR',
      'paramChannelLength': 'طول القناة',
      'paramVolumeFactor': 'معامل الحجم',
      'paramZeroFilterHelp': 'يُبقي فقط الشراء تحت خط الصفر والبيع فوقه، أي الانعطافات بعد حركة حقيقية',
      'labParamZeroOff': 'القيمة 0 توقف هذا الفلتر',
      'labParamOff': 'متوقف',
      'stratCatTrend': 'تتبّع الاتجاه',
      'stratCatMeanReversion': 'العودة إلى المتوسط',
      'stratCatMomentum': 'الزخم',
      'stratCatBreakout': 'الاختراق',
      'stratOutcomeRight': 'صحيحة بعد {bars} شموع',
      'stratOutcomeWrong': 'خاطئة بعد {bars} شموع',
      'reasonEmaCrossUp': 'المتوسط السريع قطع البطيء صعودًا',
      'reasonEmaCrossDown': 'المتوسط السريع قطع البطيء هبوطًا',
      'reasonRsiUp': 'عاد RSI فوق مستوى التشبّع البيعي',
      'reasonRsiDown': 'عاد RSI تحت مستوى التشبّع الشرائي',
      'reasonMacdUp': 'MACD قطع خط الإشارة صعودًا',
      'reasonMacdDown': 'MACD قطع خط الإشارة هبوطًا',
      'reasonBbUp': 'عاد الإغلاق فوق النطاق السفلي',
      'reasonBbDown': 'عاد الإغلاق تحت النطاق العلوي',
      'reasonStUp': 'انقلب Supertrend للأعلى',
      'reasonStDown': 'انقلب Supertrend للأسفل',
      'reasonDcUp': 'اخترق الإغلاق أعلى القناة',
      'reasonDcDown': 'كسر الإغلاق أدنى القناة',
      'myStrategies': 'استراتيجياتي',
      'myStrategiesCount': '{used} من {limit} استراتيجيات',
      'myStrategiesEmptyTitle': 'لا استراتيجيات خاصة بك بعد',
      'myStrategiesEmptyBody': 'ابنِ قواعدك من المؤشرات، مثل «RSI 14 أدنى من 30»، ثم اختبرها على أسعار الذهب السابقة.',
      'myStrategiesCreate': 'إنشاء استراتيجية',
      'myStrategiesLimitReached': 'تم بلوغ الحد ({limit} استراتيجيات). يُرجى حذف واحدة لإنشاء أخرى.',
      'myStrategiesError': 'تعذّر تحميل استراتيجياتك.',
      'myStrategiesOffline': 'أنت غير متصل. ستظهر استراتيجياتك عند عودة الاتصال.',
      'myStrategiesNeedConnection': 'أنت غير متصل. إنشاء الاستراتيجيات وتعديلها وحذفها يحتاج إلى اتصال.',
      'myStrategyEdited': 'آخر تعديل {time}',
      'myStrategyInUse': 'مستخدمة',
      'myStrategyUse': 'استخدامها في المختبر',
      'myStrategyEdit': 'تعديل القواعد',
      'myStrategyRename': 'إعادة التسمية',
      'myStrategyDuplicate': 'نسخ',
      'myStrategyDelete': 'حذف',
      'myStrategyMore': 'إجراءات أخرى',
      'myStrategyDeleted': 'تم حذف الاستراتيجية',
      'myStrategyDuplicated': 'تم إنشاء نسخة: {name}',
      'myStrategyRenamed': 'تم حفظ الاسم',
      'myStrategySaved': 'تم حفظ الاستراتيجية',
      'myStrategyActionFailed': 'تعذّر تنفيذ ذلك. يُرجى المحاولة مجددًا.',
      'myStrategyUsedByComposite': 'هذه الاستراتيجية جزء من استراتيجية مركّبة لديك، لذا لا يمكن حذفها.',
      'myStrategyNotEditable': 'تستخدم هذه الاستراتيجية مجموعات متداخلة أو تجمع استراتيجيات، لذا تُعدَّل على الويب فقط. ما زال بإمكانك اختبارها هنا.',
      'myStrategyCantRun': 'لا يمكن تشغيل هذه الاستراتيجية حاليًا.',
      'myStrategyRulesOffline': 'ستظهر القواعد عند عودة الاتصال.',
      'myStrategyRulesError': 'تعذّر تحميل القواعد.',
      'myStrategyLabel': 'استراتيجيتي',
      'myStrategyRenameTitle': 'إعادة تسمية الاستراتيجية',
      'myStrategyOpensInLab': 'يستخدمها في المختبر',
      'customStrategyFallbackName': 'استراتيجية مخصّصة',
      'labStrategyRules': 'القواعد',
      'ruleEditorNewTitle': 'استراتيجية جديدة',
      'ruleEditorEditTitle': 'تعديل الاستراتيجية',
      'ruleIntro': 'تعمل القواعد على الشموع المغلقة. تظهر الإشارة على الشمعة التي تصبح فيها القاعدة صحيحة.',
      'ruleName': 'الاسم',
      'ruleNameHelp': 'حتى 60 حرفًا',
      'ruleType': 'النوع',
      'ruleSignals': 'الإشارات',
      'ruleSidesBoth': 'كلاهما',
      'ruleBuyWhen': 'شراء عندما',
      'ruleSellWhen': 'بيع عندما',
      'ruleJoinAll': 'كلها صحيحة (و)',
      'ruleJoinAny': 'أيٌّ منها صحيح (أو)',
      'ruleAddCondition': 'إضافة شرط',
      'ruleNoConditions': 'يُرجى إضافة شرط واحد على الأقل.',
      'ruleSummaryTitle': 'الملخّص',
      'ruleSummaryEmpty': 'تظهر القاعدة كاملة هنا بعد إضافة الشروط.',
      'ruleSave': 'حفظ الاستراتيجية',
      'ruleMoveUp': 'نقل للأعلى',
      'ruleMoveDown': 'نقل للأسفل',
      'ruleRemove': 'إزالة',
      'ruleEditCondition': 'تعديل الشرط',
      'ruleNewCondition': 'شرط جديد',
      'ruleConditionN': 'الشرط {n}',
      'ruleSaveFailed': 'تعذّر حفظ الاستراتيجية.',
      'ruleFixErrors': 'يُرجى مراجعة الحقول المحدّدة.',
      'ruleVersionConflict': 'تم تغيير هذه الاستراتيجية من جهاز آخر. يُرجى إعادة تحميلها ثم تطبيق التغيير مجددًا.',
      'ruleReload': 'إعادة التحميل',
      'ruleSchemaError': 'تعذّر تحميل منشئ الاستراتيجيات.',
      'ruleEditorOffline': 'أنت غير متصل. الحفظ يحتاج إلى اتصال، وتبقى تغييراتك هنا.',
      'ruleEditorOfflineNoData': 'أنت غير متصل. منشئ الاستراتيجيات يحتاج إلى اتصال.',
      'ruleDiscardBody': 'ستضيع تغييراتك على هذه الاستراتيجية.',
      'ruleOperator': 'الشرط',
      'ruleLeft': 'القيمة',
      'ruleRight': 'مقارنةً بـ',
      'ruleLower': 'من',
      'ruleUpper': 'إلى',
      'ruleBars': 'عدد الشموع المتتالية',
      'ruleOperandIndicator': 'مؤشر',
      'ruleOperandPrice': 'السعر',
      'ruleOperandNumber': 'رقم',
      'ruleOutput': 'الخط',
      'ruleShift': 'قبل كم شمعة',
      'ruleShiftHelp': '0 = الشمعة الحالية',
      'ruleMultiplier': 'المضاعف',
      'ruleMultiplierHelp': '1 = القيمة كما هي',
      'ruleDone': 'تم',
      'ruleOpGt': 'أعلى من',
      'ruleOpLt': 'أدنى من',
      'ruleOpGte': 'أعلى من أو يساوي',
      'ruleOpLte': 'أدنى من أو يساوي',
      'ruleOpCrossAbove': 'يقطع صعودًا',
      'ruleOpCrossBelow': 'يقطع هبوطًا',
      'ruleOpBetween': 'بين',
      'ruleOpRising': 'صاعد',
      'ruleOpFalling': 'هابط',
      'ruleSentGt': '{a} أعلى من {b}',
      'ruleSentLt': '{a} أدنى من {b}',
      'ruleSentGte': '{a} أعلى من {b} أو يساويه',
      'ruleSentLte': '{a} أدنى من {b} أو يساويه',
      'ruleSentCrossAbove': '{a} يقطع {b} صعودًا',
      'ruleSentCrossBelow': '{a} يقطع {b} هبوطًا',
      'ruleSentBetween': '{a} بين {lower} و{upper}',
      'ruleSentRising': '{a} صاعد خلال {bars}',
      'ruleSentFalling': '{a} هابط خلال {bars}',
      'ruleSentBuy': 'شراء عندما {rules}',
      'ruleSentSell': 'بيع عندما {rules}',
      'ruleAnd': 'و',
      'ruleOr': 'أو',
      'ruleCandles1': 'شمعة واحدة',
      'ruleCandles2': 'شمعتين',
      'ruleCandlesFew': '{n} شموع',
      'ruleCandlesMany': '{n} شمعة',
      'ruleTimes': '{m} × {x}',
      'ruleAgo': '{x} قبل {n}',
      'ruleErrRequired': 'مطلوب',
      'ruleErrChooseType': 'يُرجى اختيار نوع.',
      'ruleErrNameTaken': 'لديك استراتيجية بهذا الاسم.',
      'ruleErrTooLong': 'بحد أقصى {max} حرفًا',
      'ruleErrTooMany': 'بحد أقصى {max} شرطًا في الاستراتيجية الواحدة.',
      'ruleErrUnknownIndicator': 'هذا المؤشر غير متاح.',
      'ruleErrOutput': 'يُرجى اختيار خط.',
      'ruleErrLowerUpper': 'يجب ألا تكون «من» أعلى من «إلى».',
      'ruleErrRow': 'صحّح هذا الشرط.',
      'tradingGroup': 'التداول',
      'riskLimitsRowHint': 'حجم الحساب والمخاطرة لكل صفقة',
      'riskLimitsNotSet': 'غير محددة بعد',
      'riskIntroTitle': 'تحديد حدود المخاطرة',
      'riskIntroBody': 'أخبرنا بحجم حسابك وبالقدر الذي تقبل أن تخاطر به منه. نستخدمها لتقدير حجم الصفقة في فرص الذكاء الاصطناعي. لا نتصل بحسابك لدى الوسيط أبدًا.',
      'riskSetMine': 'تحديد حدودي',
      'riskFormIntro': 'تُحفظ في حسابك وتُستخدم لتقدير حجم الصفقة في فرص الذكاء الاصطناعي.',
      'riskAccountLabel': 'حجم الحساب',
      'riskAccountHelper': 'الرصيد الذي تتداول به، بعملة {currency}. لا نتصل بوسيطك أبدًا.',
      'riskPerTradeUnit': '% من الحساب لكل صفقة',
      'riskDailyUnit': '% من الحساب في اليوم',
      'riskDrawdownLabel': 'أقصى تراجع',
      'riskDrawdownUnit': '% من الحساب تحت أعلى نقطة وصلها',
      'riskLeverageLabel': 'الرافعة المالية',
      'riskLeverageUnit': 'تُستخدم لحساب الهامش في فرص الذكاء الاصطناعي. {ratio} = {n}.',
      'riskErrRequired': 'يُرجى إدخال رقم',
      'riskErrRange': 'يُرجى إدخال رقم أكبر من 0 وحتى {max}',
      'riskErrServer': 'لم تُقبل بعض القيم. يُرجى مراجعتها ثم المحاولة مجددًا.',
      'riskSaveFailed': 'تعذّر حفظ حدودك. يُرجى المحاولة مجددًا.',
      'riskOfflineLine': 'أنت غير متصل. هذه آخر حدود تم تحميلها.',
      'riskOfflineSave': 'حفظ حدود المخاطرة يحتاج إلى اتصال.',
      'riskOfflineNoData': 'ستُحمَّل حدود المخاطرة عند عودة الاتصال.',
      'riskLoadError': 'تعذّر تحميل حدود المخاطرة.',
      'riskFooter': 'تُستخدم لتقدير حجم الصفقة فقط. التطبيق لا ينفّذ أي صفقة.',
      'sizeSetLimitsLine': 'يظهر حجم الصفقة لهذه الفرصة بعد تحديد حدود المخاطرة',
      'sizeSetAction': 'تحديد',
      'sizeInputs': '{pct} من {balance}، والوقف على بُعد {distance}',
      'sizeEstimateNote': 'تقدير من حدود المخاطرة الخاصة بك، وليس نصيحة',
      'sizeEditLimits': 'تعديل حدودي',
      'sizeBelowMinimum': 'أقل من الحد الأدنى للوت لهذه المخاطرة',
      'sizeDailyReached': 'وصلت إلى حد الخسارة اليومي. لا صفقات جديدة اليوم.',
      'sizeDrawdownReached': 'وصلت إلى أقصى تراجع. لا صفقات جديدة حاليًا.',
      'sizeSpoken': 'تقدير حجم الصفقة: {lots} لوت، والمخاطرة {risk}',
      'sizeOfflineNoSpec': 'يلزم الاتصال بالإنترنت لعرض الحجم لهذه الفرصة.',
      // R9b: قوالب رقم + وحدة (الرقم معزول LRI … PDI من UnitText)
      'unitUsd': '{amount} دولار',
      'unitMoney': '{amount} {code}',
      'unitUsdName': 'الدولار',
      'unitPctPerTrade': '{pct} لكل صفقة',
      'unitPctPerDay': '{pct} يومياً',
      'unitPctBelowPeak': '{pct} تحت القمة',
      'unitLeverage': '1:{n}',
      'unitLots': '{lots} لوت',
      'unitMinutes': '{n} دقائق',
      'unitDays': '{n} أيام',
      'unitPricePerMonth': '{amount} / شهر',
      'unitPricePerYear': '{amount} / سنة',
      // MOBILE-TRADER-REPORT l10n (engine labels from ai-service/app/trader/config/narrative_v1.toml)
      'trTitle': 'تحليل صفقاتي',
      'trLinkHint': 'رفع تقرير السجل من MT5 لمعرفة أسلوب التداول',
      'trLinkOpen': 'تحليل صفقاتي. يفتح تقاريرك المحفوظة',
      'trListTitle': 'صفقاتي',
      'trListIntro': 'يُرجى رفع تقرير السجل المُصدَّر من MT5، فنحلّل صفقات الذهب ونعرض تقرير المتداول. تُحفظ التقارير على هذا الهاتف فقط.',
      'trNewAnalysis': 'تحليل تقرير جديد',
      'trHowToExport': 'كيف أصدّر التقرير من MT5',
      'trSavedReports': 'محفوظة على هذا الهاتف',
      'trSwipeHint': 'يُحذف التقرير بسحبه.',
      'trDeleteAction': 'حذف التقرير',
      'trDeleted': 'حُذف التقرير',
      'trEmptyTitle': 'لا توجد تقارير بعد',
      'trEmptyBody': 'يُرجى تصدير تقرير السجل من MT5 ثم تحليله هنا.',
      'trListError': 'تعذّرت قراءة تقاريرك المحفوظة.',
      'trAnalysedOn': 'حُلّل في {date}',
      'trWithheld': 'محجوبة',
      'trNoScore': 'بلا درجة',
      'trGrade': 'التقدير {grade}',
      'trPeriod': '{from} – {to}',
      'trPeriodUnknown': 'الفترة غير معروفة',
      'trHelpTitle': 'تصدير تقرير السجل',
      'trHelpIntro': 'يحتاج التحليل إلى ملف تقرير السجل من ميتاتريدر 5، بصيغة HTML أو Excel (.xlsx).',
      'trHelpDesktopTitle': 'على الكمبيوتر (MT5 لسطح المكتب)',
      'trHelpDesktop1': 'فتح نافذة صندوق الأدوات (Ctrl+T) واختيار تبويب السجل (History).',
      'trHelpDesktop2': 'النقر بالزر الأيمن على القائمة واختيار المراكز (Positions).',
      'trHelpDesktop3': 'النقر بالزر الأيمن مرة أخرى واختيار الفترة، مثل كل السجل (All History).',
      'trHelpDesktop4': 'النقر بالزر الأيمن واختيار التقرير (Report)، ثم HTML أو Open XML (MS Office Excel 2007).',
      'trHelpDesktop5': 'حفظ الملف ونقله إلى الهاتف، مثلًا بالبريد أو التخزين السحابي.',
      'trHelpMobileTitle': 'على هذا الهاتف',
      'trHelpMobile1': 'تطبيق MT5 للهاتف لا يحفظ هذا التقرير كملف. يُرجى تصديره من الكمبيوتر، أو طلب ملف تقرير السجل من الوسيط.',
      'trHelpMobile2': 'حفظ الملف في الملفات أو التنزيلات أو التخزين السحابي.',
      'trHelpMobile3': 'الضغط على «تحليل تقرير جديد» واختيار الملف.',
      'trHelpNote': 'الملفات حتى {size}. تُحلَّل صفقات الذهب فقط، ولا يُحفظ الملف على خوادمنا.',
      'trFileWrongType': 'يُرجى اختيار ملف ‎.html أو ‎.htm أو ‎.xlsx مُصدَّر من MT5.',
      'trFileNotReport': 'لا يبدو هذا الملف تقريرًا من MT5.',
      'trFileUnreadable': 'تعذّرت قراءة الملف. يُرجى المحاولة مجددًا أو اختيار ملف آخر.',
      'trConfirmTitle': 'تحليل هذا التقرير؟',
      'trConfirmNotStored': 'لا يُحفظ تقريرك على خوادمنا.',
      'trConfirmSavedHere': 'تُحفظ النتيجة على هذا الهاتف فقط.',
      'trConfirmGoldOnly': 'يُحلَّل الذهب فقط ({symbol}).',
      'trConfirmDuration': 'قد يستغرق التحليل حتى دقيقة.',
      'trAnalyse': 'تحليل',
      'trAnalysingTitle': 'التحليل',
      'trStepUploading': 'جارٍ الرفع…',
      'trStepAnalysing': 'جارٍ التحليل، قد يستغرق حتى دقيقة',
      'trAnalysingNote': 'يمكنك الإلغاء في أي وقت. لا يُحفظ شيء قبل أن يجهز التقرير.',
      'trNoFileTitle': 'لم يُختر ملف',
      'trPickAnother': 'اختيار ملف آخر',
      'trBackToList': 'العودة إلى صفقاتي',
      'trSaveFailed': 'حُلّل التقرير لكن تعذّر حفظه على هذا الهاتف.',
      'trErrTitle': 'تعذّر التحليل',
      'trErrFileTitle': 'لا يمكن تحليل هذا الملف',
      'trErrOfflineTitle': 'أنت غير متصل',
      'trErrUnavailableTitle': 'التحليل غير متاح',
      'trErrBusyTitle': 'الخدمة مشغولة',
      'trErrNotConfigured': 'تحليل الصفقات غير متاح حاليًا.',
      'trErrInvalid': 'لم يُقبل الرفع. يُرجى اختيار الملف مرة أخرى.',
      'trErrTooLarge': 'الملف كبير جدًا. الحد الأقصى {size}.',
      'trErrUnsupported': 'هذا ليس تقرير سجل MT5 قابلًا للقراءة (‎.html أو ‎.htm أو ‎.xlsx).',
      'trErrBusy': 'كل مواقع التحليل مشغولة. يُرجى المحاولة مجددًا بعد قليل.',
      'trErrBusyWait': 'كل مواقع التحليل مشغولة. يُرجى المحاولة مجددًا بعد {time}.',
      'trErrAnalysisTimeout': 'استغرق التحليل وقتًا طويلًا. يُرجى المحاولة مجددًا لاحقًا.',
      'trErrFailed': 'تعذّر تحليل التقرير.',
      'trErrUnavailable': 'تعذّر الوصول إلى خدمة التحليل حاليًا.',
      'trErrSession': 'انتهت الجلسة. يُرجى تسجيل الدخول مجددًا.',
      'trErrForbidden': 'لا يمكن لحسابك استخدام هذه الميزة.',
      'trErrOffline': 'لم يُرسل شيء. يُرجى الاتصال بالإنترنت ثم المحاولة مجددًا.',
      'trErrTimeout': 'استغرق الاتصال وقتًا طويلًا.',
      'trErrGeneric': 'حدث خطأ ما.',
      'trReportTitle': 'تقرير المتداول',
      'trSavedNotice': 'حُفظ على هذا الهاتف، وتجده في صفقاتي.',
      'trReportMissingTitle': 'التقرير غير موجود',
      'trReportMissingBody': 'ربما حُذف من هذا الهاتف.',
      'trFinalScore': 'الدرجة النهائية',
      'trRuleScore': 'درجة القواعد',
      'trFinalScoreSpoken': '{score} من 100، التقدير {grade}',
      'trRuleScoreSpoken': '{score} من 100',
      'trBand': 'نطاق الثقة من {low} إلى {high}',
      'trNoBand': 'تعذّر حساب نطاق الثقة لهذا السجل',
      'trNoBandFewDays': 'تعذّر حساب نطاق الثقة: يلزم {n} أيام تداول على الأقل',
      'trConfidenceLow': 'عدد الصفقات المغلقة أقل من {n}، لذا الثقة بالدرجة منخفضة',
      'trConfidenceFull': 'عدد الصفقات المغلقة كافٍ للتقييم',
      'trWithheldTitle': 'الدرجة النهائية محجوبة',
      'trWithheldBody': 'كانت بيانات الأسعار ناقصة لجزء من هذا السجل، لذلك لا تُعطى درجة النتائج ولا الدرجة النهائية. تبقى درجة القواعد صالحة.',
      'trPriceCoverage': 'الصفقات التي لها بيانات أسعار: {pct}',
      'trNotScoredTitle': 'الصفقات غير كافية لإعطاء درجة',
      'trNotScoredBody': 'تحتاج الدرجة إلى ما لا يقل عن {n} من صفقات الذهب المغلقة في التقرير.',
      'trNotScoredOther': 'تعذّر حساب درجة نهائية لهذا السجل.',
      'trRuleScoreLine': 'درجة القواعد {score}',
      'trOutcomeScoreLine': 'درجة النتائج {score}',
      'trTradesCount': '{n} صفقة ذهب مغلقة',
      'trAxisUnavailable': 'غير متاح',
      'trAxisOther': 'جزء آخر من الدرجة',
      'trTypeTitle': 'نمط التداول',
      'trTypeProbability': 'الاحتمال {pct}',
      'trTypeClosest': 'الأقرب: {type} ({pct})',
      'trUnclear': 'غير واضح',
      'trUnclearLow': 'لا يوجد نمط باحتمال مرتفع بما يكفي.',
      'trUnclearOod': 'هذا السجل لا يشبه السجلات التي تعلّم منها النموذج.',
      'trUnclearOther': 'النمط غير واضح لهذا السجل.',
      'trTypeInsufficient': 'يحتاج تحديد نمط التداول إلى ما لا يقل عن {n} من الصفقات المغلقة.',
      'trTypeNoPrices': 'قُدِّر النمط دون الاستفادة من بيانات الأسعار.',
      'trStyleChange': 'تبدو صفقاتك الأخيرة أقرب إلى {recent} من صفقاتك السابقة ({early}).',
      'trTypeNote': 'يُقدَّر النمط بنموذج دُرِّب على متداولين افتراضيين.',
      'trShowTypes': 'عرض الأنماط الثمانية',
      'trHideTypes': 'إخفاء الأنماط',
      'trTypeMixed': 'ملف مختلط',
      'trTypeOther': 'نمط آخر',
      'trWeakTitle': 'نقاط الضعف',
      'trWeakNone': 'لم تجتز أي نقطة ضعف الاختبارات في هذا السجل.',
      'trWeakNotAssessed': 'تحتاج نقاط الضعف إلى ما لا يقل عن {n} من الصفقات المغلقة.',
      'trWeakOther': 'نمط في صفقاتك',
      'trEvidenceTrades': '{n} صفقة',
      'trEvidenceNet': 'الصافي {amount}',
      'trShareOfStart': '{pct} من الرصيد الابتدائي',
      'trMeanR': 'متوسط {r} للصفقة، مقابل {rest} لبقية صفقاتك',
      'trModelPoints': 'يخفض درجة النتائج لديك بنحو {points} نقطة مقارنة بمتوسط متداولي التدريب.',
      'trSkipTitle': 'من دون هذه الصفقات (تقدير بأثر رجعي)',
      'trBalanceChange': 'الرصيد النهائي {after} بدلًا من {before}',
      'trDrawdownChange': 'أكبر تراجع {after} بدلًا من {before}',
      'trSkipProfitable': 'كانت هذه الصفقات رابحة إجمالًا، فتركها لن يفيد.',
      'trSkipNoBalance': 'لم يُحسب: لا يوجد رصيد ابتدائي في التقرير.',
      'trHindsightNote': 'تقديرات الصفقات المختارة تُحسب بعد وقوعها، لذلك قد تبالغ في تقدير المكسب.',
      'trDetectorStatus': '{detector}: {status}',
      'trValidated': 'مُتحقَّق منه',
      'trValidatedCaveat': 'مُتحقَّق منه مع تحفّظ',
      'trExperimental': 'تجريبي',
      'trValidationOther': 'حالة التحقق غير معروفة',
      'trCaveatLowRecall': 'قد يفوّت بعض الحالات',
      'trCaveatFalsePositives': 'قد يُنبّه أحيانًا إلى حالات غير صحيحة',
      'trCaveatNotValidated': 'لم يُتحقَّق منه بعد',
      'trCaveatOther': 'يُنصح بقراءته بحذر',
      'trDetectorOther': 'فحص نمط',
      'trPossibleSign': 'علامة محتملة وليست نتيجة مؤكدة.',
      'trSessionOther': 'إحدى جلسات التداول',
      'trWeekdayOther': 'أحد أيام الأسبوع',
      'trNarrativeTitle': 'الشرح',
      'trNarrativeByModel': 'كتبه نموذج لغوي من أرقام هذا التقرير.',
      'trNarrativeTemplate': 'كُتب من قالب ثابت بأرقام هذا التقرير.',
      'trFallbackTimeout': 'تأخّر النموذج اللغوي، فاستُخدم قالب ثابت.',
      'trFallbackError': 'لم يكن النموذج اللغوي متاحًا، فاستُخدم قالب ثابت.',
      'trFallbackRejected': 'لم يجتز نص النموذج اللغوي الفحوص، فاستُخدم قالب ثابت.',
      'trNarrativeDisclosure': 'كُتب هذا الشرح بواسطة خدمة نماذج لغوية خارجية، ولا تُرسل إليها أي معرّفات للحساب.',
      'trWhatIfTitle': 'ماذا لو',
      'trNetChange': 'صافي النتيجة {after} بدلًا من {before}',
      'trTradesAffected': '{n} صفقة متأثرة',
      'trWhatIfTooFew': 'لم يُحسب: الصفقات قليلة جدًا.',
      'trWhatIfUnavailable': 'غير متاح لهذا السجل.',
      'trWhatIfNote': 'هذه تقديرات تفترض بقاء صفقاتك الأخرى كما هي.',
      'trWarningsTitle': 'عن البيانات',
      'trNoWarnings': 'لم يُعثر على مشكلات في البيانات.',
      'trOtherSymbols': 'لم تُحلَّل {n} من الصفقات لأنها على أدوات غير {symbol}.',
      'trInsufficientEvidence': 'تعذّر تقييم {n} من العناصر ({sources}).',
      'trInsufficientEvidenceTitle': 'تعذّر تقييم {n} من العناصر:',
      'trInsufficientGroup': '{group}: {reasons}.',
      'trGapPrices': 'لم تتوفّر بيانات أسعار كافية لهذه الفترة',
      'trGapDays': 'يلزم عدد أكبر من أيام التداول',
      'trGapTrades': 'يلزم عدد أكبر من الصفقات',
      'trGapSpread': 'لم تتوفّر بيانات فرق السعر (السبريد) لهذه الصفقات',
      'trGapClock': 'تعذّرت مطابقة توقيت التقرير مع توقيت السوق',
      'trGapCalendar': 'تقويم الأخبار لا يغطي هذه الفترة',
      'trGapStop': 'بعض الصفقات بلا وقف خسارة',
      'trGapCurrency': 'عملة الحساب ليست الدولار الأمريكي',
      'trGapOpen': 'بعض المراكز ما زالت مفتوحة',
      'trGapData': 'بعض البيانات اللازمة غير موجودة في الملف',
      'trListSeparator': '، ',
      'trSourceProfile': 'نمط التداول',
      'trSourceRules': 'القواعد',
      'trSourceContext': 'سياق السوق',
      'trSourceOther': 'أخرى',
      'trBalanceMismatch': 'رصيد التقرير لا يتطابق تمامًا مع مجموع صفقاته.',
      'trIssueOther': 'ملاحظة عن بيانات التقرير.',
      'trAboutTitle': 'عن هذا التقرير',
      'trPeriodLine': 'الفترة: {period}',
      'trAccountLine': 'الحساب {account}',
      'trSavedOnPhone': 'محفوظ على هذا الهاتف فقط، ولم يُحتفظ بالملف الأصلي.',
      'trEngineLine': 'المحرّك {version}',
      'unitMegabytes': '{n} ميغابايت',
      'unitSeconds': '{n} ثانية',
      'tr.type.conservative': 'المحافظ',
      'tr.type.disciplined': 'المنضبط',
      'tr.type.aggressive': 'العدواني',
      'tr.type.gambler': 'المقامر',
      'tr.type.revenge': 'الانتقامي',
      'tr.type.martingale': 'المضاعف',
      'tr.type.overtrader': 'المفرط في التداول',
      'tr.type.novice': 'المبتدئ',
      'tr.axis.risk': 'إدارة المخاطر',
      'tr.axis.discipline': 'الانضباط',
      'tr.axis.psychology': 'الجانب النفسي في التداول',
      'tr.axis.entry_quality': 'جودة الدخول',
      'tr.axis.performance': 'الأداء والأفضلية',
      'tr.session.asia': 'جلسة آسيا',
      'tr.session.london': 'جلسة لندن',
      'tr.session.london_new_york_overlap': 'فترة تداخل لندن ونيويورك',
      'tr.session.new_york': 'جلسة نيويورك',
      'tr.session.late': 'الجلسة المتأخرة',
      'tr.weekday.mon': 'الاثنين',
      'tr.weekday.tue': 'الثلاثاء',
      'tr.weekday.wed': 'الأربعاء',
      'tr.weekday.thu': 'الخميس',
      'tr.weekday.fri': 'الجمعة',
      'tr.weekday.sat': 'السبت',
      'tr.weekday.sun': 'الأحد',
      'tr.detector.revenge': 'اندفاعات تداول متسرعة بعد الخسائر',
      'tr.detector.martingale': 'رفع حجم الصفقات بعد الخسائر',
      'tr.detector.grid': 'تكديس الصفقات على شكل شبكة',
      'tr.detector.overtrading': 'التداول بوتيرة تفوق المعتاد كثيرا',
      'tr.detector.tilt': 'التداول الانفعالي بعد سلسلة خسائر',
      'tr.detector.no_stop': 'التداول من دون وقف خسارة',
      'tr.detector.stop_moved_away': 'إبعاد وقف الخسارة بعد فتح الصفقة',
      'tr.label.seg_session': 'الصفقات في {session}',
      'tr.advice.seg_session': 'يُستحسن مراجعة صفقاتك في {session} والتفكير في تقليل التداول خلالها.',
      'tr.label.seg_weekday': 'صفقات يوم {weekday}',
      'tr.advice.seg_weekday': 'يُستحسن مراجعة صفقاتك يوم {weekday} والتفكير في تقليل التداول في ذلك اليوم.',
      'tr.label.seg_direction_long': 'صفقات الشراء',
      'tr.advice.seg_direction_long': 'يُستحسن مراجعة صفقات الشراء على حدة والتحقق من أنها تتبع خطة التداول.',
      'tr.label.seg_direction_short': 'صفقات البيع',
      'tr.advice.seg_direction_short': 'يُستحسن مراجعة صفقات البيع على حدة والتحقق من أنها تتبع خطة التداول.',
      'tr.label.seg_after_loss': 'الصفقات المفتوحة بعد خسارة بوقت قصير',
      'tr.advice.seg_after_loss': 'يُستحسن أخذ استراحة بعد الخسارة قبل فتح الصفقة التالية.',
      'tr.label.seg_news': 'الصفقات المفتوحة حول صدور الأخبار',
      'tr.advice.seg_news': 'يُستحسن تجنب فتح الصفقات في الدقائق المحيطة بصدور الأخبار المهمة.',
      'tr.label.seg_trend_aligned': 'الصفقات مع الاتجاه الأخير',
      'tr.advice.seg_trend_aligned': 'يُستحسن مراجعة توقيت الصفقات التي تسير مع الاتجاه الأخير.',
      'tr.label.seg_trend_counter': 'الصفقات عكس الاتجاه الأخير',
      'tr.advice.seg_trend_counter': 'يُستحسن مزيد من الانتقائية في الصفقات التي تسير عكس الاتجاه الأخير.',
      'tr.label.seg_hold_scalper': 'الصفقات القصيرة جدا',
      'tr.advice.seg_hold_scalper': 'يُستحسن مراجعة الصفقات القصيرة جدًا؛ فالتكاليف تثقل عليها أكثر.',
      'tr.label.seg_hold_intraday': 'الصفقات المحتفظ بها خلال اليوم',
      'tr.advice.seg_hold_intraday': 'يُستحسن مراجعة الصفقات المحتفظ بها خلال اليوم والتحقق من خطة الخروج منها.',
      'tr.label.seg_hold_swing': 'الصفقات المحتفظ بها عدة أيام',
      'tr.advice.seg_hold_swing': 'يُستحسن مراجعة الصفقات المحتفظ بها عدة أيام، بما في ذلك تكاليف إبقائها ليلًا.',
      'tr.label.seg_volume_above_median': 'الصفقات الأكبر من حجمك المعتاد',
      'tr.advice.seg_volume_above_median': 'حافظ على حجم صفقاتك قريبا من حجمك المعتاد.',
      'tr.label.seg_volume_at_or_below_median': 'الصفقات بحجمك المعتاد أو أقل',
      'tr.advice.seg_volume_at_or_below_median': 'يُستحسن مراجعة الصفقات الأصغر والتحقق من أنها تتبع خطة التداول.',
      'tr.label.seg_day_after_large_loss': 'الصفقات في اليوم التالي لخسارة كبيرة',
      'tr.advice.seg_day_after_large_loss': 'بعد خسارة كبيرة، يُستحسن تقليل التداول في اليوم التالي أو أخذ ذلك اليوم استراحة.',
      'tr.label.seg_weekend_hold': 'الصفقات المحتفظ بها خلال عطلة نهاية الأسبوع',
      'tr.advice.seg_weekend_hold': 'قرر مسبقا ما إذا كنت ستحتفظ بالصفقات خلال عطلة نهاية الأسبوع.',
      'tr.label.seg_with_initial_stop': 'الصفقات ذات وقف الخسارة الأولي',
      'tr.advice.seg_with_initial_stop': 'يُستحسن مراجعة موضع وقف الخسارة حتى لا يكون ضيقًا جدًا على الحركة المعتادة.',
      'tr.label.seg_no_initial_stop': 'الصفقات من دون وقف خسارة أولي',
      'tr.advice.seg_no_initial_stop': 'يُستحسن وضع وقف خسارة لكل صفقة عند فتحها.',
      'tr.label.det_emotional_burst': 'اندفاعات تداول متسرعة بعد الخسائر',
      'tr.advice.det_emotional_burst': 'بعد الخسارة، توقف قليلا قبل الصفقة التالية والتزم بحجمك المعتاد.',
      'tr.label.det_martingale': 'رفع حجم الصفقات بعد الخسائر',
      'tr.advice.det_martingale': 'لا ترفع حجم صفقاتك لتعويض خسائر سابقة.',
      'tr.label.det_grid': 'تكديس الصفقات على شكل شبكة',
      'tr.advice.det_grid': 'يُستحسن تجنب إضافة صفقات على خطوات ثابتة بينما الصفقات السابقة خاسرة.',
      'tr.label.det_overtrading': 'التداول بوتيرة تفوق المعتاد كثيرا',
      'tr.advice.det_overtrading': 'يُستحسن وضع حد يومي لعدد الصفقات والالتزام به.',
      'tr.label.det_no_stop': 'التداول من دون وقف خسارة',
      'tr.advice.det_no_stop': 'يُستحسن وضع وقف خسارة لكل صفقة عند فتحها.',
      'tr.label.det_stop_moved_away': 'إبعاد وقف الخسارة بعد فتح الصفقة',
      'tr.advice.det_stop_moved_away': 'لا تبعد وقف الخسارة بعد فتح الصفقة.',
      'tr.label.whatif_fixed_1pct_risk': 'مخاطرة ثابتة بنسبة {risk_pct} لكل صفقة',
      'tr.advice.whatif_fixed_1pct_risk': 'خاطر بنسبة ثابتة قدرها {risk_pct} من رصيدك في كل صفقة.',
      'tr.label.whatif_no_trade_30min_after_loss': 'عدم فتح صفقة جديدة خلال {minutes} دقيقة بعد الخسارة',
      'tr.advice.whatif_no_trade_30min_after_loss': 'يُستحسن الانتظار {minutes} دقيقة بعد الخسارة قبل فتح صفقة جديدة.',
      'tr.featureLabel.no_sl_rate': 'الصفقات من دون وقف خسارة',
      'tr.featureAdvice.no_sl_rate': 'يُستحسن وضع وقف خسارة لكل صفقة عند فتحها.',
      'tr.featureLabel.risk_pct_median': 'المخاطرة في الصفقة المعتادة',
      'tr.featureAdvice.risk_pct_median': 'خفض نسبة رصيدك التي تخاطر بها في الصفقة المعتادة.',
      'tr.featureLabel.risk_pct_p95': 'المخاطرة في أكبر صفقاتك',
      'tr.featureAdvice.risk_pct_p95': 'أبق أكبر صفقاتك ضمن حد المخاطرة نفسه الذي تلتزم به في بقية الصفقات.',
      'tr.featureLabel.max_loss_pct': 'أكبر خسارة في صفقة واحدة',
      'tr.featureAdvice.max_loss_pct': 'يُستحسن وضع حد لأقصى خسارة ممكنة في صفقة واحدة والالتزام به.',
      'tr.featureLabel.loss_beyond_sl_rate': 'خسائر تتجاوز وقف الخسارة المخطط',
      'tr.featureAdvice.loss_beyond_sl_rate': 'يُستحسن التحقق من سبب تجاوز بعض الخسائر وقف الخسارة المخطط ومعالجة السبب.',
      'tr.featureLabel.max_drawdown': 'أكبر تراجع في الرصيد',
      'tr.featureAdvice.max_drawdown': 'خفض المخاطرة لكل صفقة حتى لا تقتطع سلاسل الخسائر جزءا كبيرا من رصيدك.',
      'tr.featureLabel.exposure_peak': 'ذروة الانكشاف المفتوح',
      'tr.featureAdvice.exposure_peak': 'يُستحسن تحديد عدد الصفقات المفتوحة في الوقت نفسه وحجمها.',
      'tr.featureLabel.leverage_used_p95': 'الرافعة المالية في أكبر صفقاتك',
      'tr.featureAdvice.leverage_used_p95': 'يُستحسن استخدام رافعة مالية أقل في أكبر الصفقات.',
      'tr.featureLabel.risk_cv': 'تفاوت المخاطرة من صفقة إلى أخرى',
      'tr.featureAdvice.risk_cv': 'يُستحسن جعل المخاطرة لكل صفقة أكثر ثباتًا من صفقة إلى أخرى.',
      'tr.featureLabel.trades_per_day_cv': 'تفاوت عدد الصفقات اليومية',
      'tr.featureAdvice.trades_per_day_cv': 'يُستحسن جعل عدد الصفقات اليومية أكثر انتظامًا وتجنب الأيام المزدحمة جدًا.',
      'tr.featureLabel.disposition_ratio': 'الاحتفاظ بالصفقات الخاسرة أطول من الرابحة',
      'tr.featureAdvice.disposition_ratio': 'لا تحتفظ بالصفقات الخاسرة أطول من الرابحة، والتزم بخطة الخروج في الحالتين.',
      'tr.featureLabel.hour_entropy': 'التداول في ساعات متفرقة',
      'tr.featureAdvice.hour_entropy': 'تداول في أوقات مخططة من اليوم بدلا من الساعات المتفرقة.',
      'tr.featureLabel.early_close_rate': 'إغلاق الصفقات مبكرا',
      'tr.featureAdvice.early_close_rate': 'يُستحسن ترك الصفقات تصل إلى نقطة الخروج المخططة بدلًا من إغلاقها مبكرًا.',
      'tr.featureLabel.weekend_hold_rate': 'الاحتفاظ بالصفقات خلال عطلة نهاية الأسبوع',
      'tr.featureAdvice.weekend_hold_rate': 'قرر مسبقا ما إذا كنت ستحتفظ بالصفقات خلال عطلة نهاية الأسبوع.',
      'tr.featureLabel.size_after_loss': 'حجم أكبر بعد الخسارة',
      'tr.featureAdvice.size_after_loss': 'حافظ على حجم صفقتك نفسه بعد الخسارة.',
      'tr.featureLabel.reentry_gap_after_loss': 'العودة السريعة إلى التداول بعد الخسارة',
      'tr.featureAdvice.reentry_gap_after_loss': 'يُستحسن أخذ استراحة بعد الخسارة قبل فتح الصفقة التالية.',
      'tr.featureLabel.martingale_index': 'رفع الحجم لتعويض الخسائر',
      'tr.featureAdvice.martingale_index': 'لا ترفع حجم صفقاتك لتعويض خسائر سابقة.',
      'tr.featureLabel.tilt_score': 'علامات التداول الانفعالي بعد الخسائر',
      'tr.featureAdvice.tilt_score': 'توقف بعد سلسلة من الخسائر حتى لا تقود الانفعالات صفقاتك التالية.',
      'tr.featureLabel.overconfidence': 'حجم أكبر بعد سلسلة أرباح',
      'tr.featureAdvice.overconfidence': 'لا ترفع حجم صفقاتك بعد سلسلة من الأرباح.',
      'tr.featureLabel.pnl_after_loss': 'نتائج الصفقات بعد الخسارة',
      'tr.featureAdvice.pnl_after_loss': 'طبق قواعد الدخول المعتادة على الصفقات التي تفتحها بعد الخسارة.',
      'tr.featureLabel.same_side_reentry': 'إعادة الدخول في الاتجاه نفسه بعد الخسارة',
      'tr.featureAdvice.same_side_reentry': 'يُستحسن عدم إعادة فتح صفقة في الاتجاه نفسه مباشرة بعد الخسارة، ومراجعة الخطة أولًا.',
      'tr.featureLabel.mae_r': 'مدى تحرك الصفقات ضدك',
      'tr.featureAdvice.mae_r': 'يُستحسن التحقق من أن موضع وقف الخسارة يناسب المدى الذي تتحركه الصفقات عكسيًا عادةً.',
      'tr.featureLabel.entry_efficiency': 'توقيت الدخول',
      'tr.featureAdvice.entry_efficiency': 'خطط لنقاط دخولك مسبقا بدلا من الدخول بعد بدء الحركة.',
      'tr.featureLabel.exit_efficiency': 'توقيت الخروج',
      'tr.featureAdvice.exit_efficiency': 'خطط لنقاط خروجك مسبقا والتزم بها.',
      'tr.featureLabel.news_entry_rate': 'الدخول حول صدور الأخبار',
      'tr.featureAdvice.news_entry_rate': 'يُستحسن تجنب فتح الصفقات في الدقائق المحيطة بصدور الأخبار المهمة.',
      'tr.featureLabel.spread_cost_r': 'تكلفة فرق السعر مقارنة بوقف الخسارة',
      'tr.featureAdvice.spread_cost_r': 'تداول عندما تكون التكاليف صغيرة مقارنة بوقف الخسارة والهدف.',
      'tr.featureLabel.chase_rate': 'الدخول بعد حركة حادة',
      'tr.featureAdvice.chase_rate': 'يُستحسن تجنب الدخول بعد وقوع حركة حادة بالفعل.',
      'tr.featureLabel.profit_factor': 'خسائر تفوق الأرباح',
      'tr.featureAdvice.profit_factor': 'يُستحسن مراجعة الصفقات الخاسرة التي تفوق في مجموعها الصفقات الرابحة.',
      'tr.featureLabel.expectancy_r': 'متوسط نتيجة الصفقة مقارنة بالمخاطرة',
      'tr.featureAdvice.expectancy_r': 'يُستحسن مراجعة خطة التداول: فالصفقة تخسر في المتوسط مقارنة بالمخاطرة المتخذة.',
      'tr.featureLabel.sharpe_trade': 'تفاوت النتائج من صفقة إلى أخرى',
      'tr.featureAdvice.sharpe_trade': 'اسع إلى نتائج أكثر ثباتا من صفقة إلى أخرى.',
      'tr.featureLabel.skill_vs_random': 'الدخول مقارنة بالتوقيت العشوائي',
      'tr.featureAdvice.skill_vs_random': 'يُستحسن التحقق مما إذا كانت نقاط الدخول أفضل من التوقيت العشوائي ومراجعة قواعد الدخول.',
      'tr.issue.balance_chain_not_applicable': 'تعذّر التحقق من الرصيد في هذا التقرير.',
      'tr.issue.balance_mismatch': 'رصيد التقرير لا يتطابق تمامًا مع مجموع صفقاته.',
      'tr.issue.balance_summary_mismatch': 'ملخّص التقرير لا يطابق صفقاته تمامًا.',
      'tr.issue.candle_clock_change': 'تغيّر توقيت بيانات الأسعار خلال هذه الفترة.',
      'tr.issue.close_by_ambiguous': 'بعض المراكز المغلقة بمركز معاكس غير واضحة.',
      'tr.issue.close_by_pair_mismatch': 'بعض المراكز المغلقة بمركز معاكس لم تتطابق.',
      'tr.issue.close_by_pair_not_checked': 'لم يُتحقَّق من بعض المراكز المغلقة بمركز معاكس.',
      'tr.issue.contract_size_disagreement': 'حجم العقد مختلف بين أجزاء التقرير.',
      'tr.issue.contract_size_unusable': 'تعذّرت قراءة حجم العقد.',
      'tr.issue.entry_deal_missing': 'بعض المراكز بلا صفقة فتح في التقرير.',
      'tr.issue.missing_cells': 'بعض خانات التقرير فارغة.',
      'tr.issue.netting_account': 'هذا حساب من نوع Netting (صافي المراكز)، لذلك بعض الفحوص محدودة.',
      'tr.issue.netting_reversal': 'انعكس اتجاه بعض المراكز في حساب من نوع Netting.',
      'tr.issue.not_assessable_non_usd': 'تعذّر تقييم بعض القيم لأن الحساب ليس بالدولار.',
      'tr.issue.open_positions_may_be_missing': 'قد تكون بعض المراكز المفتوحة غير موجودة في التقرير.',
      'tr.issue.opening_order_missing': 'بعض المراكز بلا أمر فتح في التقرير.',
      'tr.issue.position_not_evaluated': 'تعذّر تقييم بعض المراكز.',
      'tr.issue.profit_recompute_mismatch': 'بعض الأرباح في التقرير لا تطابق إعادة الحساب.',
      'tr.issue.section_unreadable': 'تعذّرت قراءة قسم من التقرير.',
      'tr.issue.summary_bars_removed': 'أُزيلت بعض الشموع التجميعية من بيانات الأسعار.',
      'tr.issue.unknown_section': 'يحتوي التقرير على قسم غير معروف.',
      // MOBILE-CALENDAR: التقويم الاقتصادي
      'calTitle': 'التقويم الاقتصادي',
      'calHomeHint': 'أهم البيانات الأمريكية التي قد تحرّك الذهب',
      'calHomeNext': 'التالي: {title} · {when}',
      'calHomeNoneThisWeek': 'لا بيانات أمريكية مرتفعة الأثر خلال الأيام السبعة القادمة',
      'calOpenHint': 'يفتح التقويم الاقتصادي',
      'calFilters': 'التصفية',
      'calJumpToday': 'انتقل إلى اليوم',
      'calToday': 'اليوم',
      'calTomorrow': 'غدًا',
      'calYesterday': 'أمس',
      'calDayHeader': '{weekday}، {date}',
      'calNothingToday': 'لا أحداث مجدولة اليوم',
      'calTimesLocal': 'الأوقات معروضة بتوقيت هاتفك.',
      'calDates': 'التواريخ',
      'calThisWeek': 'هذا الأسبوع',
      'calNextWeek': 'الأسبوع القادم',
      'calCustomRange': 'تواريخ مخصّصة',
      'calRange': '{start} – {end}',
      'calRangeTooLong': 'يُرجى اختيار مدة لا تزيد على 31 يومًا.',
      'calImpact': 'الأثر',
      'calImpactHigh': 'مرتفع',
      'calImpactMedium': 'متوسط',
      'calImpactLow': 'منخفض',
      'calImpactHoliday': 'عطلة',
      'calImpactSpoken': 'أثر {level}',
      'calImpactAll': 'كل مستويات الأثر',
      'calImpactPickOne': 'أبقِ مستوى أثر واحدًا على الأقل.',
      'calCurrency': 'العملة',
      'calCurrencyUsd': 'الدولار الأمريكي',
      'calCurrencyAll': 'كل العملات',
      'calApply': 'تطبيق',
      'calReset': 'إعادة الضبط',
      'calAllDay': 'طوال اليوم',
      'calTentative': 'موعد غير مؤكد',
      'calNoTime': 'الموعد غير محدد',
      'calActual': 'الفعلي',
      'calForecast': 'المتوقع',
      'calPrevious': 'السابق',
      'calActualValue': 'الفعلي {value}',
      'calForecastValue': 'المتوقع {value}',
      'calPreviousValue': 'السابق {value}',
      'calNoValue': '—',
      'calNotPublished': 'لم يُنشر بعد',
      'calNotReleasedYet': 'لم يصدر بعد',
      'calNoFigures': 'هذا الحدث لا يتضمّن أرقامًا (مثل الخطابات والمحاضر)',
      'calAboveForecast': 'أعلى من المتوقع',
      'calBelowForecast': 'أدنى من المتوقع',
      'calInLine': 'مطابق للمتوقع',
      'calOutcomeNote': 'المقارنة بالأرقام فقط، وتقدير إن كانت النتيجة جيدة أو سيئة يعتمد على المؤشر.',
      'calEmptyTitle': 'لا أحداث في هذه الفترة',
      'calEmptyBody': 'يُرجى تجربة أسبوع آخر، أو إضافة مستويات أثر أو عملات أخرى.',
      'calChangeFilters': 'تغيير التصفية',
      'calLoadError': 'تعذّر تحميل التقويم.',
      'calOfflineNoCache': 'يلزم الاتصال بالإنترنت لتحميل التقويم، وسيُحفظ بعدها على هذا الهاتف لتصفّحه دون اتصال.',
      'calUnavailableTitle': 'التقويم متوقف مؤقتًا',
      'calUnavailableBody': 'التقويم الاقتصادي متوقف على الخادم حاليًا. عُد إليه لاحقًا.',
      'calErrSession': 'انتهت الجلسة. يُرجى تسجيل الدخول مجددًا.',
      'calErrForbidden': 'لا يمكن لحسابك فتح التقويم.',
      'calErrRange': 'تعذّر على الخادم استخدام هذه التواريخ. يُرجى اختيار مدة لا تزيد على 31 يومًا.',
      'calErrConflict': 'تغيّر التقويم أثناء التحميل. يُرجى المحاولة مجددًا.',
      'calNotFoundTitle': 'الحدث غير موجود',
      'calNotFoundBody': 'ربما أُزيل من التقويم.',
      'calEventTitle': 'تفاصيل الحدث',
      'calHistoryTitle': 'سجل التحديثات',
      'calHistoryHint': 'كل تعديل أجراه المصدر على هذا الحدث، الأحدث أولًا.',
      'calLatest': 'الأحدث',
      'calUpdatedAt': 'حُدّث {time}',
      'calChartTitle': 'القيم الفعلية',
      'calChartHigh': 'الأعلى {value}',
      'calChartLow': 'الأدنى {value}',
      'calChartSpoken': 'القيم الفعلية من {first} إلى {last}، وعدد التحديثات {count}.',
      // MOBILE-TRIAD
      'triadTitle': 'TRIAD',
      'triadLinkTitle': 'صفقات TRIAD التجريبية',
      'triadLinkHint': 'الصفقات المفتوحة والمغلقة لمحرك TRIAD على حساب تجريبي',
      'triadOpenHint': 'يفتح صفقات TRIAD المفتوحة والمغلقة',
      'triadLive': 'يعمل الآن',
      'triadOpenCount': 'المفتوحة: {count}',
      'triadStaleSince': 'لم يصل تحديث منذ {time}',
      'triadWaiting': 'بانتظار أول تحديث',
      'triadOff': 'غير متاح حاليًا',
      'triadStatusUnknown': 'تعذّر التحقق من حالة الخدمة',
      'triadTabOpen': 'المفتوحة',
      'triadTabClosed': 'المغلقة',
      'triadSourceDemo': 'حساب تجريبي',
      'triadSourcePaper': 'تداول ورقي',
      'triadSourceAll': 'الكل',
      'triadSourceTitle': 'مصدر النتائج',
      'triadSourceDemoHelp': 'أوامر نُفِّذت على حساب MT5 تجريبي.',
      'triadSourcePaperHelp': 'نتائج افتراضية يتتبّعها نموذج LEVELS، ومنها دفاتر لا تصل إلى الحساب التجريبي.',
      'triadSourceAllHelp': 'نتائج الحساب التجريبي والتداول الورقي معًا، مع ذكر مصدر كل صفقة.',
      'triadSummaryTitle': 'سجل النتائج',
      'triadTrades': 'الصفقات',
      'triadWinsLosses': 'رابحة / خاسرة',
      'triadTotalR': 'مجموع R',
      'triadMeanR': 'متوسط R',
      'triadProfitDemo': 'ربح الحساب التجريبي',
      'triadNoValue': '—',
      'triadStateSignalled': 'إشارة',
      'triadStateOpen': 'صفقة مفتوحة',
      'triadStateExpired': 'منتهية',
      'triadStateClosed': 'مغلقة',
      'triadStateSkipped': 'لم تُنفَّذ',
      'triadEntry': 'الدخول',
      'triadSignalPrice': 'سعر الإشارة',
      'triadStop': 'وقف الخسارة',
      'triadTarget': 'الهدف',
      'triadNoTargetNote': 'لا يوجد هدف ثابت: تُغلق الصفقة عند انتهاء وقتها.',
      'triadTimeLeft': 'تُغلق بالوقت خلال {time}',
      'triadUnderMinute': 'أقل من دقيقة',
      'triadTimeStopPassed': 'انتهى وقت الإشارة',
      'triadSignalAt': 'الإشارة: {time}',
      'triadClosedAtLine': 'أُغلقت: {time}',
      'triadExitStop': 'ضُرب وقف الخسارة',
      'triadExitTarget': 'تحقق الهدف',
      'triadExitTime': 'إغلاق بانتهاء الوقت',
      'triadExitEa': 'أغلقها المستشار الآلي',
      'triadExitManual': 'أُغلقت يدويًا',
      'triadExitStopOut': 'إغلاق قسري من الوسيط',
      'triadRUnknown': 'R غير معروف',
      'triadRLabel': 'R (مضاعف المخاطرة)',
      'triadSetupTitle': 'صفقة TRIAD',
      'triadSetupOpenHint': 'يفتح تفاصيل الصفقة',
      'triadLevels': 'المستويات',
      'triadTimeline': 'التسلسل الزمني',
      'triadSignalLabel': 'الإشارة',
      'triadOpenedLabel': 'فُتحت',
      'triadClosedLabel': 'أُغلقت',
      'triadTimeStopLabel': 'انتهاء الوقت',
      'triadResult': 'النتيجة',
      'triadExitPrice': 'سعر الخروج',
      'triadExitReason': 'السبب',
      'triadSize': 'الحجم',
      'triadCosts': 'التكاليف (تجريبي)',
      'triadPaperResult': 'نتيجة التداول الورقي',
      'triadSkippedReason': 'سبب عدم التنفيذ',
      'triadBrainSpoken': 'النموذج {name}',
      'triadAdvisory': 'تُتابَع صفقات TRIAD على حساب تجريبي وبالتداول الورقي دون استخدام أي أموال حقيقية، ولا تدل النتائج السابقة على النتائج المستقبلية.',
      'triadNoteDemo': 'حساب تجريبي: نُفِّذت هذه الصفقة على حساب MT5 تجريبي دون استخدام أي أموال حقيقية. ولا تدل النتائج السابقة على النتائج المستقبلية.',
      'triadNotePaper': 'تداول ورقي: نتيجة هذه الصفقة افتراضية يتتبّعها TRIAD دون تنفيذ أي أمر. ولا تدل النتائج السابقة على النتائج المستقبلية.',
      'triadOpenEmptyTitle': 'لا توجد صفقات مفتوحة',
      'triadOpenEmptyBody': 'ستظهر إشارات TRIAD الجديدة هنا.',
      'triadClosedEmptyTitle': 'لا توجد صفقات مغلقة بعد',
      'triadClosedEmptyBody': 'ستظهر هنا الصفقات المغلقة من هذا المصدر.',
      'triadOffTitle': 'TRIAD غير متاح حاليًا',
      'triadOffBody': 'الخدمة متوقفة على الخادم حاليًا. يُرجى المحاولة لاحقًا.',
      'triadLoadError': 'تعذّر تحميل صفقات TRIAD.',
      'triadOfflineBody': 'ستُحمَّل صفقات TRIAD عند عودة الاتصال.',
      'triadErrSession': 'انتهت الجلسة. يُرجى تسجيل الدخول مجددًا.',
      'triadForbiddenTitle': 'غير متاح لهذا الحساب',
      'triadForbiddenBody': 'صفقات TRIAD متاحة لبعض الحسابات فقط حاليًا.',
      'triadNotFoundTitle': 'هذه الصفقة غير متاحة',
      'triadNotFoundBody': 'ربما حُذفت.',
      'triadErrConflict': 'تغيّر شيء على الخادم. يُرجى المحاولة مجددًا.',
      'triadErrInvalid': 'رُفض الطلب. يُرجى المحاولة لاحقًا.',
      'triadMoreFailed': 'تعذّر تحميل المزيد من الصفقات.',
      'triadLoadingMore': 'جارٍ تحميل المزيد من الصفقات',
      'triadRefreshOffline': 'لا يوجد اتصال بالإنترنت.',
      'triadRefreshFailed': 'تعذّر التحديث.',
      // MOBILE-VOLATILITY
      'volTitle': 'حركة الذهب المتوقعة اليوم',
      'volHomeAbout': '≈ {amount} اليوم',
      'volBandLine': 'غالبًا بين {low} و{high}',
      'volBandSpoken': 'غالبًا بين {low} و{high}، والمعتاد {mid}',
      'volPctOfPrice': '≈ {pct} من السعر',
      'volPendingBeforeWindow': 'يظهر توقع اليوم بعد الساعة {time} بتوقيتك.',
      'volPendingWeekend': 'سوق الذهب مغلق في عطلة نهاية الأسبوع. يظهر التوقع التالي يوم {day} بعد الساعة {time} بتوقيتك.',
      'volPendingNotReceived': 'لم يصل توقع اليوم بعد، وسيظهر هنا فور جاهزيته.',
      'volFixedForDay': 'ثابت طوال يوم التداول',
      'volWindowLine': 'يوم التداول: من {start} إلى {end} بتوقيتك',
      'volLevelSpoken': 'النشاط المتوقع: {level}',
      'volLower': 'الأدنى',
      'volTypical': 'المعتاد',
      'volUpper': 'الأعلى',
      'volBandExplain': 'في نحو 6 أيام من كل 10، يقع مدى حركة الذهب خلال اليوم بين القيمتين الأدنى والأعلى.',
      'volRangeNote': 'المدى = الفرق بين أعلى سعر وأدنى سعر خلال اليوم.',
      'volCostRegime': 'تكاليف التداول (آخر 20 يومًا)',
      'volNewsTitle': 'أهم البيانات الاقتصادية اليوم',
      'volNewsTop': 'رئيسي',
      'volNewsEmpty': 'لا توجد بيانات رئيسية مُدرجة لليوم.',
      'volHistoryTitle': 'الأيام السابقة',
      'volHistoryEmpty': 'لا توجد أيام سابقة بعد.',
      'volChartTitle': 'المدى المتوقع المعتاد حسب اليوم',
      'volChartSpoken': 'المدى المتوقع المعتاد من {first} إلى {last}، وعدد الأيام {count}.',
      'volEstimateNote': 'تقدير إحصائي لمدى حركة الذهب المحتملة اليوم، وليس توقعًا لاتجاهها. ليس نصيحة مالية.',
      'volCalculatedAt': 'حُسب هذا التوقع الساعة {time} ويبقى ثابتًا طوال اليوم',
      'volHomeError': 'تعذّر تحميل توقع اليوم.',
      'volHomeOffline': 'يظهر عند عودة الاتصال.',
      'volHomeUnavailable': 'غير متاح حاليًا.',
      'volUnavailableTitle': 'توقع الحركة غير متاح',
      'volUnavailableBody': 'هذه الميزة متوقفة على الخادم حاليًا. يُرجى المحاولة مجددًا لاحقًا.',
      'volOfflineNoCache': 'سيُحمَّل توقع اليوم عند عودة الاتصال.',
      'volLoadError': 'تعذّر تحميل توقع الحركة.',
      'volErrSession': 'انتهت جلستك. يُرجى تسجيل الدخول مجددًا.',
      'volErrForbidden': 'لا يمكن لحسابك عرض هذه البيانات حاليًا.',
      'volNotFoundTitle': 'الذهب غير متاح',
      'volNotFoundBody': 'الخادم لا يتعرّف على هذه الأداة حاليًا.',
      'volErrConflict': 'تغيّر شيء على الخادم. يُرجى المحاولة مجددًا.',
      'volErrInvalid': 'رُفض الطلب. يُرجى المحاولة مجددًا لاحقًا.',
      'volMoreFailed': 'تعذّر تحميل المزيد من الأيام.',
      'volLoadingMore': 'جارٍ تحميل المزيد من الأيام',
      'volRefreshOffline': 'أنت غير متصل. يُعرض التوقع المحفوظ.',
      'volRefreshFailed': 'تعذّر التحديث. يُعرض آخر توقع.',
      'volOpenHint': 'يفتح التفاصيل والأيام السابقة',
      'volNoValue': '—',
      'volHowToRead': 'كيف أقرأ هذا؟',
      'volWindowNextDay': 'يوم التداول: من {start} حتى {end} بعد منتصف الليل',
      'volTypicalExplain': 'المعتاد = التقدير الأوسط: نحو نصف الأيام المشابهة يتحرك أقل منه، والنصف الآخر أكثر.',
      'volLevelExplain': 'مستوى النشاط يلخّص حجم المدى المتوقع لهذا اليوم.',
      'volFixedExplain': 'التقدير ثابت طوال يوم التداول ولا يتغيّر مع حركة السعر.',
      'volHowMade': 'يُحسب مرة واحدة في بداية يوم التداول، اعتمادًا على سلوك سعر الذهب في الفترة الأخيرة وعلى البيانات الاقتصادية المجدولة لليوم.',
      'volChartHint': 'الضغط على الرسم يعرض قيمة أي يوم.',
      // MOBILE-PRE-RELEASE
      'preRelTitle': 'حركة الذهب المتوقعة بعد الخبر',
      'preRelWhen': '{event} الساعة {time}',
      'preRelRange': 'يتحرك الذهب عادةً بين {low} و{high} خلال الساعة التالية للخبر (المعتاد {mid}).',
      'preRelNoDirection': 'دون تحديد الاتجاه.',
      'preRelProvisional': 'قد يتغيّر التقدير حتى صدور الخبر.',
      'preRelTogether': 'أخبار تصدر في الوقت نفسه:\n{events}',
      'preRelRangeExplain': 'الحركة = الفرق بين أعلى سعر وأدنى سعر للذهب خلال الساعة التالية للخبر.',
      'preRelBandExplain': 'في نحو 6 من كل 10 أخبار مشابهة، تقع الحركة بين القيمتين الأدنى والأعلى.',
      'preRelDirectionExplain': 'هذا تقدير لحجم حركة الذهب فقط، ولا يحدد ما إذا كان السعر سيرتفع أو سينخفض.',
      'preRelProvisionalExplain': 'يعتمد التقدير على أحدث حركة لسعر الذهب، لذلك قد يتغيّر حتى صدور الخبر.',
      'preRelServerLabel': 'وصف التقدير (بالإنجليزية)',
      'calRefreshOffline': 'أنت غير متصل. سيتحدّث التقويم عند عودة الاتصال.',
      'calRefreshFailed': 'تعذّر تحديث التقويم.',
      'calOpenEventHint': 'يفتح تفاصيل الحدث',
      // MOBILE-AI-TRADES
      'aiTrTitle': 'صفقات الذكاء الاصطناعي التي أخذتها',
      'aiTrOpenHint': 'يفتح سجل صفقات الذكاء الاصطناعي المأخوذة',
      'aiTrProfileHint': 'سجل فرص الذكاء الاصطناعي المأخوذة ونتائجها',
      'aiTrIntro': 'سجلك الشخصي لفرص الذكاء الاصطناعي المسجّلة كصفقات مأخوذة، مع نتيجة كل منها. لا يُرسَل شيء من هنا إلى أي وسيط.',
      'aiTrTake': 'أخذتُ هذه الصفقة',
      'aiTrTakeHint': 'تُحفظ في سجلك الشخصي داخل التطبيق فقط، ولا يُرسَل شيء إلى أي وسيط.',
      'aiTrTakenTitle': 'مسجّلة في سجلك: تم تسجيل أخذ هذه الصفقة',
      'aiTrTakenFinal': 'انتهت هذه الفرصة، لذا أصبح تسجيلها في سجلك نهائيًا.',
      'aiTrUndoHint': 'يزيلها من سجلك',
      'aiTrLots': 'الحجم (لوت)',
      'aiTrYourEntry': 'سعر دخولك',
      'aiTrSheetIntro': 'يُسجَّل أخذ الصفقة في سجلك لمتابعة نتيجتها.',
      'aiTrLotsHelper': 'الحجم المقترح حسب حدود المخاطرة: {lots}',
      'aiTrEntryLabel': 'سعر الدخول (اختياري)',
      'aiTrEntryHelper': 'عند ترك الحقل فارغًا يُعتمد سعر الدخول في الفرصة: {price}',
      'aiTrLotsInvalid': 'يجب أن يكون الحجم أكبر من 0.',
      'aiTrEntryInvalid': 'يجب أن يكون السعر أكبر من 0، أو يُترك الحقل فارغًا.',
      'aiTrSave': 'حفظ في السجل',
      'aiTrJournalNote': 'سجل شخصي فقط: لا يُرسَل شيء إلى أي وسيط، ولا يُفتح أي أمر حقيقي.',
      'aiTrSaved': 'حُفظت في سجلك.',
      'aiTrAlreadySaved': 'كانت مسجّلة في سجلك من قبل.',
      'aiTrRemoved': 'أُزيلت من سجلك.',
      'aiTrWasNotSaved': 'لم تكن مسجّلة في سجلك.',
      'aiTrErrOffline': 'لا يوجد اتصال بالإنترنت. يُرجى المحاولة مجددًا بعد الاتصال.',
      'aiTrErrTakeConflict': 'لم يعد بالإمكان تسجيل هذه الفرصة، فهي لم تعد جاهزة أو نشطة.',
      'aiTrErrUndoConflict': 'انتهت هذه الفرصة، لذا أصبح تسجيلها نهائيًا ولا يمكن التراجع عنه.',
      'aiTrErrNotFound': 'لم يُعثر على هذه الفرصة.',
      'aiTrErrSession': 'انتهت الجلسة. يُرجى تسجيل الدخول مجددًا.',
      'aiTrErrForbidden': 'لا يمكن لحسابك استخدام صفقات الذكاء الاصطناعي.',
      'aiTrErrInvalid': 'تعذّر على الخادم استخدام هذه القيم. يُرجى التحقق من الحجم والسعر.',
      'aiTrErrConflict': 'تغيّر شيء على الخادم. يُرجى المحاولة مجددًا.',
      'aiTrErrAction': 'تعذّر حفظ التغيير. يُرجى المحاولة مجددًا.',
      'aiTrUnavailableTitle': 'صفقات الذكاء الاصطناعي متوقفة مؤقتًا',
      'aiTrUnavailableBody': 'هذه الميزة متوقفة على الخادم حاليًا. يُرجى المحاولة لاحقًا.',
      'aiTrOfflineBody': 'يلزم الاتصال بالإنترنت لعرض صفقات الذكاء الاصطناعي المأخوذة.',
      'aiTrLoadError': 'تعذّر تحميل صفقات الذكاء الاصطناعي المأخوذة.',
      'aiTrMoreError': 'تعذّر تحميل المزيد من الصفقات.',
      'aiTrRefreshFailed': 'تعذّر التحديث. تُعرض آخر قائمة.',
      'aiTrRefreshOffline': 'لا يوجد اتصال بالإنترنت. تُعرض آخر قائمة.',
      'aiTrEmptyTitle': 'لا توجد صفقات بعد',
      'aiTrEmptyBody': 'عند أخذ فرصة من فرص الذكاء الاصطناعي، يكفي فتحها والضغط على «أخذتُ هذه الصفقة» لتظهر هنا مع نتيجتها.',
      'aiTrSummaryTitle': 'الملخّص',
      'aiTrStatTrades': 'الصفقات',
      'aiTrStatWins': 'الرابحة',
      'aiTrStatLosses': 'الخاسرة',
      'aiTrStatTotalR': 'مجموع R',
      'aiTrSpokenTrades': 'عدد الصفقات: {count}',
      'aiTrSpokenWins': 'الرابحة: {count}',
      'aiTrSpokenLosses': 'الخاسرة: {count}',
      'aiTrSpokenTotalR': 'مجموع R: {value}',
      'aiTrSummaryLoaded': 'محسوب على هذا الهاتف من الصفقات المحمّلة فقط ({count} من أصل {total}).',
      'aiTrSummaryAll': 'محسوب على هذا الهاتف من كل صفقاتك.',
      'aiTrSummaryClosedOnly': 'الرابحة والخاسرة ومجموع R تشمل الصفقات المنتهية فقط.',
      'aiTrTakenAt': 'أُخذت {time}',
      'aiTrPnl': 'الربح / الخسارة',
      'aiTrResultPending': 'تظهر النتيجة عند انتهاء الفرصة.',
      'aiTrNoResult': 'انتهت دون نتيجة مسجّلة.',
      'aiTrRowSpoken': 'صفقة ذكاء اصطناعي',
      'ssLiveTitle': 'الإشارات الحية',
      'ssActivateIntro': 'بعد التفعيل تصل الإشارات الجديدة لهذه الاستراتيجية على الذهب فور إغلاق شمعة فيها إشارة.',
      'ssActivate': 'التفعيل على هذا الرسم البياني',
      'ssStatusActive': 'مفعّلة',
      'ssStatusPaused': 'متوقفة مؤقتًا',
      'ssReceiveSwitch': 'استلام الإشارات الحية',
      'ssPausedHelp': 'متوقفة مؤقتًا: لن تصل إشارات جديدة حتى إعادة التشغيل.',
      'ssNotifySwitch': 'الإشعارات',
      'ssNotifyHelp': 'إشعار عند كل إشارة جديدة.',
      'ssMyActive': 'استراتيجياتي المفعّلة',
      'ssMySignals': 'إشارات استراتيجياتي',
      'ssOpenActiveHint': 'يفتح «استراتيجياتي المفعّلة»',
      'ssOpenSignalsHint': 'يفتح «إشارات استراتيجياتي»',
      'ssSheetTitle': 'التفعيل للإشارات الحية',
      'ssSheetStrategy': 'الاستراتيجية: {name}',
      'ssSheetName': 'الاسم (اختياري)',
      'ssSheetNameHelp': 'يظهر في «استراتيجياتي المفعّلة».',
      'ssSheetNotify': 'إشعار عند كل إشارة جديدة',
      'ssSheetConfirm': 'تفعيل',
      'ssSheetNote': 'الإشارات تحليل قائم على قواعد للتدريب فقط، ولا تُنفَّذ أي صفقة.',
      'ssSheetOffline': 'يتطلّب التفعيل اتصالًا بالإنترنت.',
      'ssActivated': 'تم التفعيل. ستظهر الإشارات الجديدة في «إشارات استراتيجياتي».',
      'ssErrDuplicate': 'هذه الاستراتيجية مفعّلة مسبقًا بالإعدادات نفسها على هذا الإطار.',
      'ssErrLimit': 'الحد الأقصى 20 تفعيلًا. يُرجى حذف تفعيل لإضافة آخر.',
      'ssErrInvalid': 'لا يمكن تشغيل هذه الاستراتيجية على هذا السوق حاليًا.',
      'ssErrOffline': 'لا يوجد اتصال. لم يتغيّر شيء.',
      'ssErrSession': 'انتهت الجلسة. يُرجى تسجيل الدخول مجددًا.',
      'ssErrForbidden': 'هذا الحساب لا يملك صلاحية استخدام الإشارات الحية.',
      'ssErrNotFound': 'هذا التفعيل لم يعد موجودًا.',
      'ssErrAction': 'تعذّر حفظ التغيير. يُرجى المحاولة مجددًا.',
      'ssUnavailableTitle': 'الإشارات الحية متوقفة حاليًا',
      'ssUnavailableBody': 'هذه الميزة متوقفة على الخادم حاليًا. يُرجى المحاولة لاحقًا.',
      'ssActiveLoadError': 'تعذّر تحميل الاستراتيجيات المفعّلة.',
      'ssSignalsLoadError': 'تعذّر تحميل الإشارات.',
      'ssOfflineBody': 'يُرجى الاتصال بالإنترنت لعرض أحدث البيانات.',
      'ssActiveEmptyTitle': 'لا توجد استراتيجيات مفعّلة بعد',
      'ssActiveEmptyBody': 'من مختبر الاستراتيجيات، يُرجى اختيار استراتيجية ثم «التفعيل على هذا الرسم البياني».',
      'ssSignalsEmptyTitle': 'لا توجد إشارات بعد',
      'ssSignalsEmptyBody': 'تظهر هنا الإشارات الجديدة للاستراتيجيات المفعّلة عند إغلاق شمعة فيها إشارة.',
      'ssRename': 'إعادة التسمية',
      'ssDelete': 'حذف',
      'ssMoreOptions': 'خيارات أخرى',
      'ssRenameHelp': 'يُترك فارغًا لاستخدام اسم الاستراتيجية.',
      'ssNameTooLong': 'يُرجى ألا يتجاوز الاسم 100 حرف.',
      'ssDeleted': 'تم حذف التفعيل.',
      'ssRestored': 'تمت استعادة التفعيل.',
      'ssRestoreFailed': 'تعذّرت استعادة التفعيل.',
      'ssPausedDone': 'تم الإيقاف المؤقت. لن تصل إشارات جديدة حتى إعادة التشغيل.',
      'ssResumedDone': 'عادت الإشارات الحية للعمل.',
      'ssRefreshFailed': 'تعذّر التحديث.',
      'ssRefreshOffline': 'لا يوجد اتصال. ستُحدَّث القائمة عند عودة الاتصال.',
      'ssMoreError': 'تعذّر تحميل المزيد.',
      'ssShowMore': 'عرض المزيد',
      'ssSignalsIntro': 'إشارات الاستراتيجيات المفعّلة على الذهب، ولكل إشارة خطة صفقة محسوبة على حجم الحساب المُعلَن. للتدريب فقط، ولا يُرسَل شيء إلى أي وسيط.',
      'ssPlanTitle': 'خطة الصفقة',
      'ssNoPlan': 'لا توجد خطة صفقة لهذه الإشارة.',
      'ssPlansFailed': 'تعذّر تحميل خطط الصفقات. يُرجى السحب للأسفل للتحديث.',
      'ssTargetN': 'الهدف {n}',
      'ssLots': 'اللوت',
      'ssQuantity': 'الكمية',
      'ssRisk': 'المخاطرة',
      'ssRiskPct': 'المخاطرة {pct}',
      'ssPrice': 'السعر',
      'ssSizedFor': 'محسوبة لحساب بقيمة {amount} · للتدريب فقط',
      'ssInvalidStop': 'لا يوجد وقف خسارة صالح لهذه الإشارة.',
      'ssInvalidStopSide': 'وقف الخسارة في الجهة الخطأ من سعر الدخول.',
      'ssInvalidAtr': 'لا يوجد تاريخ أسعار كافٍ لحساب حجم هذه الإشارة.',
      'ssInvalidEquity': 'يلزم تحديد حجم الحساب في حدود المخاطرة للحصول على الحجم.',
      'ssInvalidMinSize': 'الحجم أقل من الحد الأدنى للوت عند هذه المخاطرة.',
      'ssInvalidOther': 'هذه الخطة غير صالحة للاستخدام كما هي.',
      'ssNotFromLink': 'الإشارة الواردة في الإشعار غير موجودة في أحدث القائمة.',
      'ssFromNotification': 'من الإشعار',
      // MOBILE-08: المقترحات («مقترحات لك»)
      'recoTitle': 'مقترحات لك',
      'recoSeeAll': 'عرض الكل ({count})',
      'recoIntro': 'مرتّبة من فرص الذهب المتابَعة والاستراتيجيات المفعّلة في الحساب. تحدّد الدرجة ما يُستحسن النظر إليه أولًا بناءً على نتائج سابقة فقط، فهي ليست توقعًا ولا احتمالًا، وقد تتغيّر نسب الإصابة السابقة.',
      'recoNoneTitle': 'لا توجد مقترحات الآن',
      'recoNoneHintFollowOff': 'يُرجى تشغيل تنبيه فرص الذهب',
      'recoNoneHintFollowOn': 'لا توجد فرصة جاهزة على الذهب حاليًا',
      'recoNoneHintGeneric': 'طريقة ظهور المقترحات',
      'recoNoneOpen': 'يفتح «مقترحات لك» مع شرح طريقة ظهورها',
      'recoRetry': 'إعادة المحاولة',
      'recoEmptyFollowOff': 'لتلقّي المقترحات، يُرجى تشغيل «{follow}» في بطاقة الذهب ضمن تبويب {tab}.',
      'recoEmptyFollowOn': 'لا توجد فرص على الذهب حاليًا، وستظهر المقترحات هنا فور جاهزية فرصة جديدة.',
      'recoEmptyNoStrategy': 'يمكن أيضًا الحصول على مقترحات بتفعيل استراتيجية من مختبر الاستراتيجيات عبر «{activate}».',
      'recoSourceStrategy': 'استراتيجية مفعّلة',
      'recoScore': 'الدرجة',
      'recoScoreSpoken': 'الدرجة {value} من 100',
      'recoTrack': 'أصابت {won} من {total} · {pct} على الأقل',
      'recoTrackNone': 'لا يوجد سجل نتائج على هذا السوق بعد',
      'recoReasonsTitle': 'سبب هذه الدرجة',
      'recoReasonTrack': 'السجل: أصابت {won} من {total} ({pct})، والحد الأدنى بثقة 95% هو {lower}',
      'recoReasonPrior': 'السجل غير كافٍ بعد ({n} من {min} محسومة): درجة محايدة 0.5',
      'recoReasonFresh': 'على آخر شمعة مغلقة',
      'recoReasonAge': 'الشموع منذ ظهورها: {bars} (×{factor})',
      'recoReasonRisk': 'ملف المخاطرة مكتمل: +{bonus}',
      'recoReasonRiskNone': 'ملف المخاطرة يستخدم القيم الافتراضية: دون إضافة',
      'recoNoPlanStored': 'لا توجد خطة صفقة محفوظة لهذه الإشارة.',
      'recoNotSized': 'لم يُحسب حجم الصفقة للحساب المعلن بعد.',
      'recoSizeNow': 'حساب الحجم',
      'recoSizeFailed': 'تعذّر حساب الحجم.',
      'recoSizeNeedsLimits': 'يلزم ضبط حدود المخاطرة للحصول على الحجم.',
      'recoSetLimits': 'ضبط حدود المخاطرة',
      'recoOpenSignal': 'يفتح الإشارة وخطة صفقتها',
      'recoLoadError': 'تعذّر تحميل المقترحات.',
      'recoUnavailableTitle': 'المقترحات متوقفة حاليًا',
      'recoErrForbidden': 'لا يملك هذا الحساب صلاحية عرض المقترحات.',
      'recoErrNotFound': 'هذا السوق غير متاح.',
      'recoErrInvalid': 'تعذّر على الخادم استخدام هذا الطلب.',
      'recoFitTitle': 'استراتيجيات تناسب السوق الآن',
      'recoFitIntro': 'الذهب · مرتّبة حسب الحد الأدنى لنسبة إصابة كل استراتيجية سابقًا على هذا الإطار.',
      'recoFitInsufficient': 'السجل غير كافٍ بعد',
      'recoFitActive': 'مفعّلة هنا',
      'recoFitBacktest': 'آخر اختبار هنا: {ret}',
      'recoFitRank': 'المرتبة {n}',
      'recoFitEmpty': 'لا توجد استراتيجيات للمقارنة على هذا الإطار بعد.',
      'recoFitLoadError': 'تعذّر تحميل ترتيب الاستراتيجيات.',
      'recoFitOpen': 'تُفتح في مختبر الاستراتيجيات',
      'recoFromForYou': 'من «مقترحات لك»',
      'recoSignalNotInList': 'هذه الإشارة غير موجودة في أحدث قائمة.',
      // MOBILE-PAPER
      'paperTitle': 'حساب التدريب',
      'paperLinkHint': 'تدرّب على أسعار الذهب الحية بدولارات افتراضية',
      'paperOpen': 'حساب التدريب، يفتح محفظتك الافتراضية',
      'paperVirtualNote': 'الأرصدة بدولارات افتراضية (USD) للتدريب فقط. لا تُستخدم أموال حقيقية، ولا يُرسَل أي أمر إلى أي وسيط.',
      'paperVirtualPill': 'افتراضي · تدريب',
      'paperEquity': 'الرصيد مع الأرباح المفتوحة',
      'paperReturn': 'العائد',
      'paperToday': 'اليوم',
      'paperBalance': 'الرصيد',
      'paperOpenPnl': 'الربح المفتوح',
      'paperRealizedPnl': 'الربح المحقّق',
      'paperMarginUsed': 'الهامش المستخدم',
      'paperFreeMargin': 'الهامش المتاح',
      'paperMarginLevel': 'مستوى الهامش',
      'paperNewOrder': 'أمر تدريبي جديد',
      'paperHomeOrder': 'أمر تدريبي جديد',
      'paperTabOpen': 'المفتوحة ({count})',
      'paperTabPending': 'المعلّقة ({count})',
      'paperTabHistory': 'السجل',
      'paperOpenEmpty': 'لا توجد صفقات تدريبية مفتوحة. يمكن البدء بأمر تدريبي جديد.',
      'paperPendingEmpty': 'لا توجد أوامر معلّقة.',
      'paperHistoryEmpty': 'لا توجد صفقات مغلقة بعد.',
      'paperMoreFailed': 'تعذّر تحميل المزيد من الصفقات.',
      'paperLoadingMore': 'جارٍ تحميل المزيد من الصفقات',
      'paperRefreshOffline': 'لا يوجد اتصال. سيُحدَّث الحساب عند عودة الاتصال.',
      'paperRefreshFailed': 'تعذّر تحديث حساب التدريب.',
      'paperLoadFailed': 'تعذّر تحميل حساب التدريب.',
      'paperOfflineBody': 'سيُحمَّل حساب التدريب عند عودة الاتصال.',
      'paperUnavailableTitle': 'حساب التدريب غير متاح حاليًا',
      'paperUnavailableBody': 'حساب التدريب متوقف على الخادم حاليًا. يُرجى المحاولة لاحقًا.',
      'paperFocusMissing': 'لم تعد هذه الصفقة التدريبية متاحة.',
      'paperBuy': 'شراء',
      'paperSell': 'بيع',
      'paperTypeMarket': 'بسعر السوق',
      'paperTypeLimit': 'محدد السعر',
      'paperTypeStop': 'إيقاف',
      'paperStatusPending': 'معلّق',
      'paperStatusFilled': 'منفَّذ',
      'paperStatusCancelled': 'ملغى',
      'paperStatusRejected': 'مرفوض',
      'paperReasonManual': 'أُغلقت يدويًا',
      'paperReasonStopLoss': 'بلغت وقف الخسارة',
      'paperReasonTakeProfit': 'بلغت جني الربح',
      'paperReasonReset': 'أُغلقت بإعادة ضبط الحساب',
      'paperTicketTitle': 'أمر تدريبي',
      'paperCurrentPrice': 'السعر الحالي {price}',
      'paperNoLivePrice': 'لا يوجد سعر حي الآن (قد تكون السوق مغلقة).',
      'paperLots': 'اللوتات',
      'paperLotsLess': 'إنقاص اللوتات',
      'paperLotsMore': 'زيادة اللوتات',
      'paperLotsRules': 'الحد الأدنى {min} · الخطوة {step} · الحد الأعلى {max}',
      'paperPrice': 'سعر الأمر',
      'paperStopLoss': 'وقف الخسارة',
      'paperTakeProfit': 'جني الربح',
      'paperStopLossOptional': 'وقف الخسارة (اختياري)',
      'paperTakeProfitOptional': 'جني الربح (اختياري)',
      'paperRuleLimitBuy': 'يجب أن يكون سعر أمر الشراء المحدد أقل من السعر الحالي.',
      'paperRuleLimitSell': 'يجب أن يكون سعر أمر البيع المحدد أعلى من السعر الحالي.',
      'paperRuleStopBuy': 'يجب أن يكون سعر أمر الشراء بالإيقاف أعلى من السعر الحالي.',
      'paperRuleStopSell': 'يجب أن يكون سعر أمر البيع بالإيقاف أقل من السعر الحالي.',
      'paperMarginPreview': 'الهامش المطلوب ≈ {margin} · الهامش المتاح {free}',
      'paperReview': 'مراجعة الأمر',
      'paperConfirmTitle': 'تأكيد الأمر التدريبي',
      'paperConfirmVirtual': 'هذا أمر تدريبي بأموال افتراضية. لا تُستخدم أموال حقيقية ولا يُرسل أي شيء إلى وسيط.',
      'paperInstrument': 'الأداة',
      'paperOrder': 'الأمر',
      'paperApproxEntry': 'سعر الدخول التقريبي',
      'paperMarginRequired': 'الهامش المطلوب',
      'paperMarketFillNote': 'يُنفَّذ أمر السوق بآخر سعر، وقد يختلف قليلًا عن السعر المعروض.',
      'paperConfirmBuy': 'تنفيذ شراء تدريبي',
      'paperConfirmSell': 'تنفيذ بيع تدريبي',
      'paperEdit': 'تعديل الأمر',
      'paperNone': '—',
      'paperOrderFilled': 'نُفِّذ الأمر التدريبي وفُتحت الصفقة.',
      'paperOrderPlaced': 'أُضيف الأمر التدريبي وهو بانتظار بلوغ سعره.',
      'paperEntry': 'الدخول',
      'paperCurrent': 'السعر الحالي',
      'paperExit': 'الخروج',
      'paperResult': 'النتيجة',
      'paperCost': 'تكلفة التداول',
      'paperClosedBy': 'سبب الإغلاق',
      'paperMargin': 'الهامش',
      'paperOpenedAt': 'وقت الفتح',
      'paperClosedAt': 'وقت الإغلاق',
      'paperPlacedAt': 'وقت الإضافة',
      'paperEditLevels': 'وقف الخسارة وجني الربح',
      'paperLevelsHint': 'يُترك الحقل فارغًا لإزالته.',
      'paperSaveLevels': 'حفظ المستويات',
      'paperLevelsSaved': 'حُفظت المستويات.',
      'paperClosePosition': 'إغلاق الصفقة',
      'paperCloseTitle': 'إغلاق هذه الصفقة التدريبية؟',
      'paperCloseBody': 'تُغلق بآخر سعر، والنتيجة افتراضية.',
      'paperClosed': 'أُغلقت الصفقة التدريبية.',
      'paperStatus': 'الحالة',
      'paperRejectReason': 'السبب',
      'paperFillPrice': 'سعر التنفيذ',
      'paperPendingHint': 'يُنفَّذ عند بلوغ السعر سعرَ الأمر (يُفحص كل دقيقة).',
      'paperCancelOrder': 'إلغاء الأمر',
      'paperCancelTitle': 'إلغاء هذا الأمر؟',
      'paperCancelBody': 'سيُحذف الأمر التدريبي المعلّق.',
      'paperCancelled': 'أُلغي الأمر.',
      'paperSettings': 'إعدادات الحساب',
      'paperLeverage': 'الرافعة المالية',
      'paperLeverageHint': 'تُطبَّق على الصفقات التدريبية الجديدة.',
      'paperLeverageLocked': 'لا يمكن تغييرها إلا عند عدم وجود صفقات مفتوحة.',
      'paperLeverageSaved': 'غُيّرت الرافعة المالية.',
      'paperResetSection': 'إعادة ضبط الحساب',
      'paperResetHint': 'يحذف كل الأوامر والصفقات التدريبية ويبدأ من جديد برصيد افتراضي جديد.',
      'paperStartBalance': 'الرصيد الابتدائي (USD)',
      'paperStartBalanceHelp': 'من 100 إلى 10,000,000',
      'paperReset': 'إعادة ضبط الحساب',
      'paperResetTitle': 'إعادة ضبط حساب التدريب؟',
      'paperResetBody': 'ستُحذف كل الأوامر والصفقات التدريبية وسجلها، ولا يمكن التراجع عن ذلك.',
      'paperResetDone': 'أُعيد ضبط حساب التدريب.',
      'paperErrBalanceRange': 'يجب أن يكون الرصيد الابتدائي بين 100 و10,000,000.',
      'paperErrLotsMissing': 'يُرجى إدخال اللوتات.',
      'paperErrLotsRange': 'يجب أن تكون اللوتات بين {min} و{max}.',
      'paperErrLotsStep': 'يجب أن تكون اللوتات من مضاعفات {step}.',
      'paperErrPriceMissing': 'يُرجى إدخال سعر الأمر.',
      'paperErrNoLivePrice': 'لا يوجد سعر حي الآن. يمكن استخدام أمر محدد السعر أو أمر إيقاف بدلًا من ذلك.',
      'paperErrStopBelow': 'في الشراء، يجب أن يكون وقف الخسارة أقل من سعر الدخول.',
      'paperErrStopAbove': 'في البيع، يجب أن يكون وقف الخسارة أعلى من سعر الدخول.',
      'paperErrTargetAbove': 'في الشراء، يجب أن يكون جني الربح أعلى من سعر الدخول.',
      'paperErrTargetBelow': 'في البيع، يجب أن يكون جني الربح أقل من سعر الدخول.',
      'paperErrMarketClosed': 'لا يوجد سعر حي الآن (السوق مغلقة). يمكن استخدام أمر محدد السعر أو أمر إيقاف بدلًا من ذلك.',
      'paperErrNoPrice': 'لا تتوفر بيانات أسعار لهذه الأداة بعد.',
      'paperErrTooManyPositions': 'بُلغ الحد الأعلى للصفقات التدريبية المفتوحة.',
      'paperErrTooManyOrders': 'بُلغ الحد الأعلى للأوامر التدريبية المعلّقة.',
      'paperErrInvalidLots': 'حجم اللوتات هذا غير مسموح لهذه الأداة.',
      'paperErrInvalidPrice': 'سعر الأمر في الجهة الخطأ من السعر الحالي.',
      'paperErrInvalidStopLoss': 'وقف الخسارة في الجهة الخطأ من سعر الدخول.',
      'paperErrInvalidTakeProfit': 'جني الربح في الجهة الخطأ من سعر الدخول.',
      'paperErrInsufficientMargin': 'الهامش الافتراضي المتاح غير كافٍ. يُرجى تقليل اللوتات أو رفع الرافعة المالية.',
      'paperErrNotTradable': 'لا يمكن استخدام هذه الأداة في حساب التدريب.',
      'paperErrNotPending': 'لم يعد هذا الأمر معلّقًا.',
      'paperErrNotOpen': 'هذه الصفقة مغلقة بالفعل.',
      'paperErrInvalidLeverage': 'هذه الرافعة المالية غير مسموحة.',
      'paperErrSession': 'انتهت الجلسة. يُرجى تسجيل الدخول مجددًا.',
      'paperErrForbidden': 'لا يتيح هذا الحساب استخدام حساب التدريب.',
      'paperErrNotFound': 'لم تعد هذه الصفقة أو هذا الأمر التدريبي موجودًا.',
      'paperErrConflict': 'تغيّر شيء على الخادم. يُرجى التحديث والمحاولة مجددًا.',
      'paperErrRejected': 'رفض الخادم الطلب. يُرجى مراجعة القيم.',
      'paperEntryAt': 'الدخول {price}',
      'paperNowAt': 'الآن {price}',
      'paperSlAt': 'الوقف {price}',
      'paperTpAt': 'الهدف {price}',
      'paperAtPrice': 'عند {price}',
      'paperEntryExit': '{entry} ← {exit}',
      'paperOpenPnlSpoken': 'الربح المفتوح {value}',
      'paperResultSpoken': 'النتيجة {value}',
      // المتابعة (mobile prompt 11)
      'followFollow': 'متابعة',
      'followFollowing': 'تتم المتابعة',
      'followFollowSpoken': 'متابعة {name}',
      'followFollowingSpoken': 'تتم متابعة {name}. الضغط يلغي المتابعة.',
      'followUnfollowTitle': 'إلغاء المتابعة؟',
      'followUnfollowBody': 'لن تظهر بعد الآن منشورات {name} المخصّصة للمتابعين.',
      'followUnfollowConfirm': 'إلغاء المتابعة',
      'followKeep': 'الإبقاء على المتابعة',
      'followErrNotFollowable': 'لا تتوفر المتابعة إلا للمحللين والخبراء.',
      'followErrNotFound': 'هذا الحساب لم يعد متاحًا.',
      'followErrForbidden': 'هذا الإجراء غير متاح لهذا الحساب حاليًا.',
      'followErrSession': 'انتهت الجلسة. يُرجى تسجيل الدخول مجددًا.',
      'followErrOffline': 'لا يوجد اتصال. يُرجى المحاولة عند توفر الاتصال.',
      'followErrFailed': 'تعذّر تحديث المتابعة. يُرجى المحاولة مجددًا.',
      'followUnavailableTitle': 'المتابعة متوقفة مؤقتًا',
      'followUnavailableBody': 'هذه الميزة متوقفة على الخادم حاليًا. يُرجى المحاولة لاحقًا.',
      'followOfflineBody': 'يُرجى الاتصال بالإنترنت لعرض هذا المحتوى.',
      'followListFollowing': 'أتابعهم',
      'followListFollowers': 'يتابعونني',
      'followCountSpoken': '{label}: {count}',
      'followOpensList': 'يفتح القائمة',
      'followCountUnknown': '—',
      'followFollowingEmptyTitle': 'لا أحد في هذه القائمة بعد',
      'followFollowingEmptyBody': 'عند متابعة محللين أو خبراء من ملفاتهم الشخصية تظهر حساباتهم هنا.',
      'followFollowersEmptyTitle': 'لا يوجد متابعون بعد',
      'followFollowersEmptyBody': 'يظهر هنا من يتابع حسابك.',
      'followSince': 'منذ {date}',
      'followListLoadError': 'تعذّر تحميل القائمة.',
      'followLoadMoreError': 'تعذّر تحميل المزيد.',
      'followProfilePosts': 'المنشورات',
      'followProfileFollowers': 'المتابعون',
      'followJoined': 'تاريخ الانضمام: {date}',
      'followOwnNote': 'هكذا يظهر ملفك الشخصي للآخرين.',
      'followViewPlans': 'عرض خطط الخبير',
      'followViewPosts': 'عرض المنشورات',
      'followOpenProfile': 'فتح الملف الشخصي لـ {name}',
      'followProfileLoadError': 'تعذّر تحميل الملف الشخصي.',
      'followProfileGoneTitle': 'الملف الشخصي غير متاح',
      'followProfileGoneBody': 'ربما حُذف هذا الحساب أو أُوقف.',
      'followPostsLocked': 'تظهر المنشورات المخصّصة للمتابعين بعد المتابعة.',
      'followPostsLoadError': 'تعذّر تحميل المنشورات.',
      'postsScopeAll': 'الكل',
      'postsScopeFollowing': 'من أتابعهم',
      'postsFollowingEmptyTitle': 'لا منشورات ممن أتابعهم بعد',
      'postsFollowingEmptyBody': 'عند متابعة محللين أو خبراء من ملفاتهم الشخصية تظهر منشوراتهم هنا.',
      'postsShowAll': 'عرض كل المنشورات',
      'sizeFromServer': 'حُسبت على الخادم',
      'sizeOfflineEstimate': 'تقدير (دون اتصال)',
      'sizeDeviceEstimate': 'تقدير على الجهاز (تعذّر الوصول إلى الخادم)',
      'sizeServerGuard': 'أوقف الخادم الصفقات الجديدة حسب حدود المخاطرة. لا حجم لهذه الصفقة.',
      'sizeUnavailableNow': 'حجم هذه الصفقة غير متاح الآن.',
      'sizeCheckingServer': 'جارٍ التحقق على الخادم…',
      'riskTemplateStart': 'البدء من قالب',
      'riskTemplateSheetBody': 'القيم من الخادم. لا يُحفظ أي شيء قبل الضغط على «حفظ».',
      'riskTemplateConservative': 'متحفّظ',
      'riskTemplateBalanced': 'متوازن',
      'riskTemplateAggressive': 'جريء',
      'riskTemplateConfirmTitle': 'استبدال الإعدادات الحالية بقيم هذا القالب؟',
      'riskTemplateConfirmKeep': 'يبقى حجم الحساب والرافعة كما هما. لا يُحفظ أي شيء قبل الضغط على «حفظ».',
      'riskTemplateReplace': 'استبدال',
      'riskTemplateApplied': 'طُبّق قالب «{name}». يُرجى الضغط على «حفظ» لاعتماده.',
      'riskTemplateValue': '{label}: {value}',
      'riskTemplateStopAtr': 'الوقف: {multiplier} × ATR لآخر {length} شمعة',
      'riskTemplateStopPercent': 'الوقف: على بُعد {pct} من الدخول',
      'riskTemplateStopSwing': 'الوقف: خلف القمة أو القاع لآخر {count} شمعة',
      'riskTemplateStopNone': 'بلا وقف',
      'riskTemplatesLoadError': 'تعذّر تحميل القوالب.',
      'riskTemplatesOff': 'القوالب غير متاحة على الخادم حاليًا.',
      'riskTemplatesOffline': 'يُرجى الاتصال بالإنترنت لتحميل القوالب.',
      // فحص توصية (signal detector)
      'sdToolTitle': 'فحص توصية',
      'sdToolHint': 'لصق توصية من قناة لمعرفة مدى مصداقيتها',
      'sdOpenHint': 'يفتح فحص التوصيات',
      'sdTitle': 'فحص مصداقية توصية',
      'sdIntro': 'يُرجى لصق توصية ذهب من تيليغرام. نفحص وقفها، وعائدها مقابل مخاطرتها، وبعدها عن السعر الحالي، وعبارات الاحتيال.',
      'sdMethodNote': 'يقرأ الذكاء الاصطناعي الرسالة، والدرجة من قواعد ثابتة',
      'sdFieldLabel': 'نص التوصية',
      'sdFieldNote': 'عربي أو إنجليزي. لا نحفظ النص.',
      'sdCounter': '{count} / {max}',
      'sdCounterSpoken': '{count} من {max} حرف',
      'sdTooLong': 'يُرجى ألا يزيد النص على {max} حرف.',
      'sdPaste': 'لصق',
      'sdPasteEmpty': 'لا يوجد نص في الحافظة.',
      'sdExamples': 'أمثلة',
      'sdExamplesBody': 'يُضاف المثال إلى الحقل عند اختياره. الأمثلة للتوضيح فقط وليست توصيات حقيقية.',
      'sdExPro': 'توصية جيدة 1:3',
      'sdExSlTrap': 'وقف كبير وهدف صغير',
      'sdExNoStop': 'بلا وقف خسارة',
      'sdExVipAd': 'إعلان احتيالي',
      'sdExProText': 'XAUUSD BUY @ {entry}\nSL: {sl}\nTP1: {tp1}\nTP2: {tp2}\nRisk 1% per trade.',
      'sdExSlTrapText': 'GOLD SELL {entry}\nTP {tp}\nSL {sl}\nEasy money, sure shot!',
      'sdExNoStopText': 'الذهب شراء الآن {entry}\nالهدف الأول {tp1}\nالهدف الثاني {tp2}\nبدون ستوب، دبل حسابك، بدون انعكاس',
      'sdExVipAdText': 'VIP GOLD SIGNALS 100% zero risk! Join now and double your account. اشترك الآن في القناة',
      'sdCheck': 'افحص التوصية',
      'sdChecking': 'جارٍ الفحص…',
      'sdLivePrice': 'سعر الذهب الآن: {price}',
      'sdStaleRule': 'يُنبَّه إلى الدخول الذي يبعد أكثر من {usd} عن السعر.',
      'sdQuotaLeft': 'القراءات المتبقية بالذكاء الاصطناعي اليوم: {remaining} من {limit} (مشتركة مع المحادثة)',
      'sdQuotaNone': 'انتهت حصة الذكاء الاصطناعي لهذا اليوم، لذا يتم الفحص بالقواعد فقط. {reset}',
      'sdOfflineLine': 'لا يوجد اتصال. يحتاج الفحص إلى اتصال بالإنترنت.',
      'sdRecentTitle': 'آخر الفحوص',
      'sdRecentNote': 'تبقى حتى إغلاق التطبيق فقط.',
      'sdRecentSpoken': '{verdict}، الدرجة {score} من 100، {time}. {preview}',
      'sdRulesTitle': 'كيف نحسب الدرجة',
      'sdRulesMeta': 'يبدأ من 100 · قواعد ثابتة بلا ذكاء اصطناعي',
      'sdRuleCol': 'القاعدة',
      'sdPointsCol': 'النقاط',
      'sdRuleMissingStop': 'بلا وقف خسارة، أو وقف مفتوح',
      'sdRuleInverted': 'الوقف أو الهدف في الجهة الخطأ من الدخول',
      'sdRuleRrTrap': 'الهدف الأول أصغر من المخاطرة',
      'sdRuleWideStop': 'وقف أوسع من {points} نقطة',
      'sdRuleStale': 'دخول يبعد أكثر من {usd} عن السعر الحالي',
      'sdRuleHype': 'كل عبارة مبالغة أو احتيال (حتى {max} نقطة)',
      'sdRuleAd': 'مجرد إعلان',
      'sdRulesBands': '{pro}–100: توصية احترافية. {high}–{below}: مخاطرة عالية. أقل من {high}: غالبًا مضللة.',
      'sdResultTitle': 'نتيجة التدقيق',
      'sdScore': 'درجة المصداقية',
      'sdScoreSpoken': 'درجة المصداقية {score} من 100. {verdict}',
      'sdVerdictPro': 'إعداد احترافي',
      'sdVerdictHighRisk': 'مخاطرة عالية: يُنصح بالحذر',
      'sdVerdictTrap': 'على الأرجح فخ مضلل',
      'sdLivePill': 'سعر XAU/USD الحالي',
      'sdRrTitle': 'المخاطرة مقابل العائد (الهدف الأول)',
      'sdRisk': 'المخاطرة (SL)',
      'sdReward': 'العائد (TP1)',
      'sdSl': 'وقف الخسارة',
      'sdTp1': 'الهدف الأول',
      'sdRatio': 'المخاطرة : العائد',
      'sdDeviation': 'الدخول مقابل XAU/USD',
      'sdPoints': '{n} نقطة',
      'sdNa': 'غير متاح',
      'sdFlagsTitle': 'علامات التحذير',
      'sdNoFlags': 'لم تُكتشف أي علامات تحذير.',
      'sdSevCritical': 'حرج',
      'sdSevHigh': 'مخاطرة عالية',
      'sdSevWarning': 'تحذير',
      'sdSevInfo': 'ملاحظة',
      'sdPenaltySpoken': 'خصم {points} نقطة',
      'sdExplanation': 'الشرح المبني على الأرقام',
      'sdReadByModel': 'قُرئت بواسطة النموذج',
      'sdReadByModelNamed': 'قُرئت بواسطة النموذج ({model})',
      'sdRulesOnly': 'تم التحليل بالقواعد فقط',
      'sdPriceSource': 'مصدر السعر الحي: {source}',
      'sdSourceMarket': 'سوق المنصة',
      'sdSourceMarketAt': 'سوق المنصة ({time})',
      'sdSourceRequest': 'مُرسل مع الطلب',
      'sdSourceNone': 'غير متاح (تم تخطي فحص قدم السعر)',
      'sdDisclaimer': 'تحليل تعليمي للمخاطر فقط وليس نصيحة مالية.',
      'sdExtracted': 'ما قُرئ من الرسالة',
      'sdInstrument': 'الأداة',
      'sdDirection': 'الاتجاه',
      'sdEntry': 'الدخول',
      'sdStopLoss': 'وقف الخسارة',
      'sdTargets': 'الأهداف',
      'sdHype': 'عبارات مبالغة',
      'sdOnlyAd': 'مجرد إعلان',
      'sdYes': 'نعم',
      'sdNo': 'لا',
      'sdOpenTrailing': 'مفتوح أو متحرك',
      'sdDirBuy': 'شراء',
      'sdDirSell': 'بيع',
      'sdDirUnknown': 'غير محدد',
      'sdEntryZone': '{low} إلى {high}',
      'sdPointScale': '{usd} = {points} نقطة صغيرة ({pips} نقاط).',
      'sdNotFoundTitle': 'لم يعد هذا الفحص متاحًا',
      'sdNotFoundBody': 'تُحفظ الفحوص طوال فتح التطبيق فقط.',
      'sdErrOffline': 'لا يوجد اتصال، ولم تُرسل التوصية. يُرجى التحقق من الاتصال ثم إعادة المحاولة.',
      'sdErrTimeout': 'استغرق الفحص وقتًا طويلًا. يُرجى إعادة المحاولة.',
      'sdErrInvalidText': 'يجب أن يكون النص بين 1 و800 حرف وألا يكون فراغات فقط.',
      'sdErrInvalid': 'رُفض الطلب. يُرجى مراجعة النص ثم إعادة المحاولة.',
      'sdErrSession': 'انتهت الجلسة. يُرجى تسجيل الدخول من جديد.',
      'sdErrForbidden': 'لا يتيح هذا الحساب استخدام فحص التوصيات.',
      'sdErrNotFound': 'فحص التوصيات غير متاح على الخادم حاليًا.',
      'sdErrConflict': 'تعارض الطلب مع حالة الخادم. يُرجى إعادة المحاولة.',
      'sdErrRateLimited': 'عدد كبير من الفحوص. يُرجى الانتظار قليلًا.',
      'sdErrRateLimitedIn': 'عدد كبير من الفحوص. يمكن إعادة المحاولة بعد {seconds} ث.',
      'sdErrBusy': 'خدمة الفحص مشغولة الآن. يُرجى المحاولة بعد قليل.',
      'sdErrServer': 'حدث خطأ في الخادم. يُرجى إعادة المحاولة.',
      'sdErrGeneric': 'تعذّر فحص التوصية. يُرجى إعادة المحاولة.',
      'communityStrategies': 'استراتيجيات المجتمع',
      'communityEntryBody': 'استعراض الاستراتيجيات التي يشاركها مستخدمون آخرون ونسخها إلى قائمتك.',
      'communityIntro': 'قواعد يشاركها المحللون والخبراء. يضيف النسخ نسخةً خاصة إلى «استراتيجياتي».',
      'communityCopy': 'نسخ إلى استراتيجياتي',
      'communityCopying': 'جارٍ النسخ…',
      'communityCopied': 'تم نسخ الاستراتيجية إلى استراتيجياتك',
      'communityOpen': 'فتح',
      'communityLimitReached': 'تم بلوغ الحد الأقصى لعدد الاستراتيجيات',
      'communityAuthor': 'من {name}',
      'communityComposite': 'استراتيجية مركّبة (عدد الأعضاء: {count})',
      'communityRulesUnavailable': 'ملخّص القواعد غير متاح.',
      'communityEmptyTitle': 'لا توجد استراتيجيات مشتركة بعد',
      'communityEmptyBody': 'تظهر الاستراتيجيات هنا عند مشاركتها من المحللين والخبراء.',
      'communityLoadError': 'تعذّر تحميل استراتيجيات المجتمع.',
      'communityLoadMoreError': 'تعذّر تحميل مزيد من الاستراتيجيات.',
      'communityOffline': 'ستُحمَّل استراتيجيات المجتمع عند عودة الاتصال.',
      'communityUnavailableTitle': 'غير متاح مؤقتًا',
      'communityUnavailableBody': 'استراتيجيات المجتمع متوقفة مؤقتًا. يُرجى المحاولة بعد قليل.',
      'communityGone': 'لم تعد هذه الاستراتيجية مشتركة.',
      'communityCopyNeedsConnection': 'يتطلّب النسخ اتصالًا بالإنترنت.',
      'communityUpdated': 'آخر تحديث {time}',
      'ruleValidating': 'جارٍ التحقق على الخادم…',
      'ruleServerUnreachable': 'تعذّر التحقق على الخادم، تم الاعتماد على الفحص المحلي',
      'ruleServerInvalid': 'كشف التحقق على الخادم عن مشكلات. يُرجى تصحيح الحقول المظلّلة لإتاحة الحفظ.',
      'ruleShareCommunity': 'مشاركة مع المجتمع',
      'ruleShareCommunityNote': 'يمكن للمستخدمين الآخرين رؤية هذه الاستراتيجية ونسخها.',
      'ruleShareFailed': 'تم حفظ الاستراتيجية، لكن تعذّر تحديث إعداد المشاركة.',
      'apiKeys': 'مفاتيح API',
      'apiKeysEntrySubtitle': 'مفاتيح لبرامجك ونصوصك البرمجية',
      'apiKeysIntro': 'تتيح مفاتيح API لبرامجك قراءة بيانات السوق والمؤشرات والإشارات دون كلمة المرور. للتحليل فقط: لا يمكن تنفيذ أوامر أو تحريك أموال بالمفتاح.',
      'apiKeysCreate': 'إنشاء مفتاح',
      'apiKeysEmptyTitle': 'لا توجد مفاتيح API بعد',
      'apiKeysEmptyBody': 'يُرجى إنشاء مفتاح لربط نص برمجي أو دفتر ملاحظات، مع تحديد ما يمكنه قراءته.',
      'apiKeysLoadError': 'تعذّر تحميل مفاتيح API.',
      'apiKeysOffline': 'ستُحمَّل مفاتيح API عند عودة الاتصال.',
      'apiKeysUnavailableTitle': 'غير متاح مؤقتًا',
      'apiKeysUnavailableBody': 'إدارة مفاتيح API متوقفة مؤقتًا. يُرجى المحاولة بعد قليل.',
      'apiKeyPrefix': 'البادئة',
      'apiKeyLastUsed': 'آخر استخدام: {time}',
      'apiKeyNeverUsed': 'لم يُستخدم بعد',
      'apiKeyExpires': 'ينتهي في {date}',
      'apiKeyNoExpiry': 'بلا تاريخ انتهاء',
      'apiKeyExpired': 'منتهي الصلاحية',
      'apiKeyRevoked': 'ملغى',
      'apiKeyActive': 'فعّال',
      'apiKeyMore': 'مزيد من الإجراءات',
      'apiKeyRename': 'إعادة التسمية',
      'apiKeyRevoke': 'إلغاء المفتاح',
      'apiKeyUsage': 'الاستخدام',
      'apiKeyRenameTitle': 'إعادة تسمية المفتاح',
      'apiKeyRenamed': 'تم حفظ الاسم',
      'apiKeyRevokeBody': 'إلغاء هذا المفتاح؟ ستتوقف كل البرامج التي تستخدمه فورًا.',
      'apiKeyKeep': 'الإبقاء على المفتاح',
      'apiKeyRevokedDone': 'تم إلغاء المفتاح',
      'apiKeyName': 'الاسم',
      'apiKeyNameHelp': 'للتمييز فقط، مثل «بوت التحليل». حتى 100 حرف.',
      'apiKeyNameRequired': 'يُرجى إدخال اسم.',
      'apiKeyScopesTitle': 'ما يمكن للمفتاح الوصول إليه',
      'apiKeyScopesRequired': 'يُرجى اختيار صلاحية واحدة على الأقل.',
      'apiKeyScopeAdminOnly': 'للمسؤولين فقط',
      'apiKeyScopesError': 'تعذّر تحميل الصلاحيات.',
      'apiKeyExpiry': 'مدة الصلاحية',
      'apiKeyExpiryDays': '{days} يومًا',
      'apiKeyExpiryNever': 'بلا انتهاء',
      'apiKeyCreateTitle': 'مفتاح API جديد',
      'apiKeyLimitReached': 'تم بلوغ الحد الأقصى للمفاتيح الفعّالة ({limit}). يُرجى إلغاء مفتاح لإنشاء آخر.',
      'apiKeyNeedsConnection': 'تتطلّب إدارة المفاتيح اتصالًا بالإنترنت.',
      'apiKeySecretTitle': 'مفتاح API الجديد',
      'apiKeySecretWarning': 'لن يُعرض هذا المفتاح مرة أخرى. يُرجى نسخه وحفظه في مكان آمن.',
      'apiKeySecretCopy': 'نسخ المفتاح',
      'apiKeySecretCopied': 'تم النسخ',
      'apiKeySecretDone': 'فهمت',
      'apiKeyUsageTitle': 'استخدام المفتاح',
      'apiKeyUsageIntro': 'الطلبات يوميًا بتوقيت UTC خلال آخر 7 أيام.',
      'apiKeyUsageRequests': 'الطلبات',
      'apiKeyUsageRejected': 'المرفوضة (تجاوز الحد)',
      'apiKeyUsageEmpty': 'لا توجد طلبات خلال آخر 7 أيام.',
      'apiKeyUsageError': 'تعذّر تحميل الاستخدام.',
      'apiKeyUsageDay': '{date}: الطلبات {requests}، المرفوضة {rejected}',
      'apiKeyNotFound': 'لم يعد هذا المفتاح موجودًا.',
      'apiKeyAlreadyRevoked': 'تم إلغاء هذا المفتاح مسبقًا.',
      'apiKeyForbidden': 'لا يمكن منح هذه الصلاحية لحسابك.',
      'apiScopeMarketRead': 'بيانات السوق (الأسعار والشموع)',
      'apiScopeIndicatorsRead': 'المؤشرات الفنية',
      'apiScopeStrategiesRead': 'الاستراتيجيات ومعايناتها',
      'apiScopeSignalsRead': 'الإشارات',
      'apiScopeStream': 'بث الأسعار المباشر',
      'apiScopeBacktestsRead': 'اختباراتك التاريخية',
      'apiScopeNewsRead': 'الأخبار',
      'apiScopeNewsWrite': 'إدخال الأخبار (للمسؤولين فقط)',
      'apiScopeTriadWrite': 'إرسال أحداث TRIAD (للمسؤولين فقط)',
      'apiScopeApexWrite': 'إرسال أحداث GOLD APEX (للمسؤولين فقط)',
      'apiScopeOther': 'صلاحية أخرى',
      'apiKeyUsageRejectedShort': 'المرفوضة',
    },
  };

  // Follows (mobile prompt 11)
  String get followFollow => _v('followFollow');
  String get followFollowing => _v('followFollowing');
  String followFollowSpoken(String name) => _f('followFollowSpoken', {'name': name});
  String followFollowingSpoken(String name) => _f('followFollowingSpoken', {'name': name});
  String get followUnfollowTitle => _v('followUnfollowTitle');
  String followUnfollowBody(String name) => _f('followUnfollowBody', {'name': name});
  String get followUnfollowConfirm => _v('followUnfollowConfirm');
  String get followKeep => _v('followKeep');
  String get followErrNotFollowable => _v('followErrNotFollowable');
  String get followErrNotFound => _v('followErrNotFound');
  String get followErrForbidden => _v('followErrForbidden');
  String get followErrSession => _v('followErrSession');
  String get followErrOffline => _v('followErrOffline');
  String get followErrFailed => _v('followErrFailed');
  String get followUnavailableTitle => _v('followUnavailableTitle');
  String get followUnavailableBody => _v('followUnavailableBody');
  String get followOfflineBody => _v('followOfflineBody');
  String get followListFollowing => _v('followListFollowing');
  String get followListFollowers => _v('followListFollowers');
  String followCountSpoken(String label, String count) => _f('followCountSpoken', {'label': label, 'count': count});
  String get followOpensList => _v('followOpensList');
  String get followCountUnknown => _v('followCountUnknown');
  String get followFollowingEmptyTitle => _v('followFollowingEmptyTitle');
  String get followFollowingEmptyBody => _v('followFollowingEmptyBody');
  String get followFollowersEmptyTitle => _v('followFollowersEmptyTitle');
  String get followFollowersEmptyBody => _v('followFollowersEmptyBody');
  String followSince(String date) => _f('followSince', {'date': date});
  String get followListLoadError => _v('followListLoadError');
  String get followLoadMoreError => _v('followLoadMoreError');
  String get followProfilePosts => _v('followProfilePosts');
  String get followProfileFollowers => _v('followProfileFollowers');
  String followJoined(String date) => _f('followJoined', {'date': date});
  String get followOwnNote => _v('followOwnNote');
  String get followViewPlans => _v('followViewPlans');
  String get followViewPosts => _v('followViewPosts');
  String followOpenProfile(String name) => _f('followOpenProfile', {'name': name});
  String get followProfileLoadError => _v('followProfileLoadError');
  String get followProfileGoneTitle => _v('followProfileGoneTitle');
  String get followProfileGoneBody => _v('followProfileGoneBody');
  String get followPostsLocked => _v('followPostsLocked');
  String get followPostsLoadError => _v('followPostsLoadError');
  String get postsScopeAll => _v('postsScopeAll');
  String get postsScopeFollowing => _v('postsScopeFollowing');
  String get postsFollowingEmptyTitle => _v('postsFollowingEmptyTitle');
  String get postsFollowingEmptyBody => _v('postsFollowingEmptyBody');
  String get postsShowAll => _v('postsShowAll');

  String _v(String key) {
    return _values[locale.languageCode]?[key] ?? _values['en']![key] ?? key;
  }

  /// استبدال placeholders بالشكل {name} داخل نص مترجم (مثلاً
  /// fieldRequired: '{field} is required')
  String _f(String key, Map<String, String> args) {
    var result = _v(key);
    if (locale.languageCode == 'ar') result = _arAgree(key, result, args);
    args.forEach((k, v) {
      result = result.replaceAll('{$k}', v);
    });
    return result;
  }

  // FINAL-AR-COUNT: مطابقة العدد والمعدود بالعربي (قواعد CLDR): 0–2 و100، 200…
  // = مفرد مجرور («2 دولار»، «100 دولار»)، 3–10 = جمع («5 دولارات»)، 11–99 =
  // تمييز منصوب («37 دولارًا»)؛ رقم عشري = مفرد («2.5 دولار»). المفتاح →
  // (المتغيّر، الكلمة بالنص، مفرد، جمع، منصوب).
  static const _arCounted = <String, List<(String, String, String, String, String)>>{
    'unitUsd': [('amount', 'دولار', 'دولار', 'دولارات', 'دولارًا')],
    'goldPriceSpoken': [('price', 'دولار أمريكي', 'دولار أمريكي', 'دولارات أمريكية', 'دولارًا أمريكيًا')],
    'unitMinutes': [('n', 'دقائق', 'دقيقة', 'دقائق', 'دقيقة')],
    'alertRowMovesWithin': [('minutes', 'دقيقة', 'دقيقة', 'دقائق', 'دقيقة')],
    'telegramValidMinutes': [('minutes', 'دقيقة', 'دقيقة', 'دقائق', 'دقيقة')],
    'tr.label.whatif_no_trade_30min_after_loss': [('minutes', 'دقيقة', 'دقيقة', 'دقائق', 'دقيقة')],
    'tr.advice.whatif_no_trade_30min_after_loss': [('minutes', 'دقيقة', 'دقيقة', 'دقائق', 'دقيقة')],
    'unitDays': [('n', 'أيام', 'يوم', 'أيام', 'يومًا')],
    'trNoBandFewDays': [('n', 'أيام', 'يوم', 'أيام', 'يومًا')],
    'dashPlanTrial': [('count', 'أيام', 'يوم', 'أيام', 'يومًا')],
    'apiKeyExpiryDays': [('days', 'يومًا', 'يوم', 'أيام', 'يومًا')],
    'unitSeconds': [('n', 'ثانية', 'ثانية', 'ثوانٍ', 'ثانية')],
    'labStatTradesSpoken': [('value', 'صفقات', 'صفقة', 'صفقات', 'صفقة')],
    'trTradesCount': [('n', 'صفقة', 'صفقة', 'صفقات', 'صفقة')],
    'trEvidenceTrades': [('n', 'صفقة', 'صفقة', 'صفقات', 'صفقة')],
    'trTradesAffected': [('n', 'صفقة', 'صفقة', 'صفقات', 'صفقة')],
    'labMarkersSpoken': [('count', 'إشارات', 'إشارة', 'إشارات', 'إشارة')],
    'stratOutcomeRight': [('bars', 'شموع', 'شمعة', 'شموع', 'شمعة')],
    'stratOutcomeWrong': [('bars', 'شموع', 'شمعة', 'شموع', 'شمعة')],
    'chartLevelsReaderCandles': [('count', 'شمعة', 'شمعة', 'شموع', 'شمعة')],
    'riskTemplateStopAtr': [('length', 'شمعة', 'شمعة', 'شموع', 'شمعة')],
    'riskTemplateStopSwing': [('count', 'شمعة', 'شمعة', 'شموع', 'شمعة')],
    'sdPoints': [('n', 'نقطة', 'نقطة', 'نقاط', 'نقطة')],
    'sdPenaltySpoken': [('points', 'نقطة', 'نقطة', 'نقاط', 'نقطة')],
    'sdRuleWideStop': [('points', 'نقطة', 'نقطة', 'نقاط', 'نقطة')],
    'sdRuleHype': [('max', 'نقطة', 'نقطة', 'نقاط', 'نقطة')],
    'trModelPoints': [('points', 'نقطة', 'نقطة', 'نقاط', 'نقطة')],
    'sdPointScale': [('points', 'نقطة صغيرة', 'نقطة صغيرة', 'نقاط صغيرة', 'نقطة صغيرة'), ('pips', 'نقاط', 'نقطة', 'نقاط', 'نقطة')],
    'headlineTooLong': [('max', 'حرف', 'حرف', 'أحرف', 'حرفًا')],
    'sdCounterSpoken': [('max', 'حرف', 'حرف', 'أحرف', 'حرفًا')],
    'sdTooLong': [('max', 'حرف', 'حرف', 'أحرف', 'حرفًا')],
    'chatCount': [('max', 'حرفًا', 'حرف', 'أحرف', 'حرفًا')],
    'studioCounterSpoken': [('max', 'حرفًا', 'حرف', 'أحرف', 'حرفًا')],
    'ruleErrTooLong': [('max', 'حرفًا', 'حرف', 'أحرف', 'حرفًا')],
  };

  /// 0 = مفرد، 1 = جمع (3–10)، 2 = منصوب (11–99)؛ null = مش رقم
  static int? arCountForm(String value) {
    final cleaned = value.replaceAll(RegExp(r'[^0-9.]'), '');
    if (!RegExp(r'[0-9]').hasMatch(cleaned)) return null;
    final dot = cleaned.indexOf('.');
    if (dot >= 0 && RegExp(r'[1-9]').hasMatch(cleaned.substring(dot + 1))) return 0;
    final whole = int.tryParse(dot >= 0 ? cleaned.substring(0, dot) : cleaned);
    if (whole == null) return null;
    final m = whole % 100;
    if (m >= 3 && m <= 10) return 1;
    if (m >= 11) return 2;
    return 0;
  }

  static String _arAgree(String key, String template, Map<String, String> args) {
    final rules = _arCounted[key];
    if (rules == null) return template;
    var result = template;
    for (final (arg, word, one, few, many) in rules) {
      final value = args[arg];
      if (value == null) continue;
      final form = switch (arCountForm(value)) { 0 => one, 1 => few, 2 => many, _ => null };
      if (form == null) continue;
      result = result.replaceFirst('{$arg} $word', '{$arg} $form');
    }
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
  String get appearanceSubtitle => _v('appearanceSubtitle');
  String get editProfileHint => _v('editProfileHint');
  String get loggingOut => _v('loggingOut');
  String get offlineBannerTitle => _v('offlineBannerTitle');
  String get offlineBannerBody => _v('offlineBannerBody');
  String get developer => _v('developer');

  // FX sessions (redesign 2026-10)
  String get directionLong => _v('directionLong');
  String get directionShort => _v('directionShort');
  String get directionNeutral => _v('directionNeutral');

  // Home + Market (redesign 2026-10, stage A)
  String get ohlcOpen => _v('ohlcOpen');
  String get ohlcHigh => _v('ohlcHigh');
  String get ohlcLow => _v('ohlcLow');
  String get ohlcClose => _v('ohlcClose');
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
  String workspaceLabel(String name) => _f('workspaceLabel', {'name': name});
  String get workspacePickerTitle => _v('workspacePickerTitle');
  String get workspacePickerNote => _v('workspacePickerNote');
  String get workspaceDefault => _v('workspaceDefault');
  String get done => _v('done');
  String get chartEmpty => _v('chartEmpty');
  String get chartError => _v('chartError');
  String chartLabel(String symbol, String timeframe, String price, String change, String high, String low) =>
      _f('chartLabel', {'symbol': symbol, 'timeframe': timeframe, 'price': price, 'change': change, 'high': high, 'low': low});
  String get zoneEntry => _v('zoneEntry');
  String get zoneTarget => _v('zoneTarget');
  String get zoneStop => _v('zoneStop');
  String get probabilityCaption => _v('probabilityCaption');
  String get riskRewardLabel => _v('riskRewardLabel');
  String validUntil(String time) => _f('validUntil', {'time': time});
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
  String get alertActive => _v('alertActive');
  String get alertPaused => _v('alertPaused');
  String get alertTriggered => _v('alertTriggered');
  String get alertPause => _v('alertPause');
  String get alertResume => _v('alertResume');
  String get alertDelete => _v('alertDelete');
  String get alertDeleted => _v('alertDeleted');
  String get alertRestoreInexact => _v('alertRestoreInexact');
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
  String get sourceUnavailable => _v('sourceUnavailable');
  String get directionUp => _v('directionUp');
  String get directionDown => _v('directionDown');
  String get directionFlat => _v('directionFlat');
  String get tryAgain => _v('tryAgain');
  String get pickerInterrupted => _v('pickerInterrupted');
  String get somethingWentWrong => _v('somethingWentWrong');
  String get loading => _v('loading');
  String get showPassword => _v('showPassword');
  String get hidePassword => _v('hidePassword');

  // Profile + Settings (redesign 2026-10, stage B)
  String get passwordAndSecurity => _v('passwordAndSecurity');
  String get passwordAndSecuritySubtitle => _v('passwordAndSecuritySubtitle');
  String get settings => _v('settings');
  String get settingsSubtitle => _v('settingsSubtitle');
  String get secureConnectionFailedTitle => _v('secureConnectionFailedTitle');
  String get checkDeviceDateTimeHint => _v('checkDeviceDateTimeHint');
  String get apiErrCertificate => _v('apiErrCertificate');
  String get webViewOldHint => _v('webViewOldHint');
  String get webViewUpdate => _v('webViewUpdate');
  String get webViewHintDismiss => _v('webViewHintDismiss');
  String get webViewUpdateFailed => _v('webViewUpdateFailed');
  String get commentsShowMoreReplies => _v('commentsShowMoreReplies');
  String get helpAndAbout => _v('helpAndAbout');
  String get helpAndAboutSubtitle => _v('helpAndAboutSubtitle');
  String get save => _v('save');
  String get changePhoto => _v('changePhoto');
  String get discardChangesTitle => _v('discardChangesTitle');
  String get discardChangesBody => _v('discardChangesBody');
  String get discard => _v('discard');
  String get keepEditing => _v('keepEditing');
  String get changePasswordIntro => _v('changePasswordIntro');
  String get riskLimits => _v('riskLimits');
  String get riskPerTradeLabel => _v('riskPerTradeLabel');
  String get riskDailyLabel => _v('riskDailyLabel');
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
  String get faqAccuracyQ => _v('faqAccuracyQ');
  String get faqAccuracyA => _v('faqAccuracyA');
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
  String get sizeTrade => _v('sizeTrade');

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
  /// Y2: عنوان المزاج بنافذة غير الـ 24 ساعة
  String moodTitleWindow(String period) => _f('moodTitleWindow', {'period': period});
  /// Y2: "Last 7 days" ({period} = UnitText.days(7))
  String moodLastPeriod(String period) => _f('moodLastPeriod', {'period': period});
  /// Y2: الـ 24 ساعة والـ 7 أيام صفر (ولا مرة 0 / 0 / 0)
  String get moodNoGoldNews => _v('moodNoGoldNews');
  String get sentimentPositive => _v('sentimentPositive');
  String get sentimentNegative => _v('sentimentNegative');
  String sentimentLabel(String label) => _f('sentimentLabel', {'label': label});
  String get sentimentNote => _v('sentimentNote');
  String get newsEmpty => _v('newsEmpty');
  String get newsEmptyBody => _v('newsEmptyBody');
  String get newsAllSources => _v('newsAllSources');
  String get newsSourcesFilter => _v('newsSourcesFilter');
  String get newsSourceEmpty => _v('newsSourceEmpty');
  String get headlineTitle => _v('headlineTitle');
  String get headlineHint => _v('headlineHint');
  String get headlineFieldLabel => _v('headlineFieldLabel');
  String headlineCounter(String count, String max) => _f('headlineCounter', {'count': count, 'max': max});
  String headlineTooMany(String max) => _f('headlineTooMany', {'max': max});
  String headlineTooLong(String line, String max) => _f('headlineTooLong', {'line': line, 'max': max});
  String get headlineCheck => _v('headlineCheck');
  String get headlineClear => _v('headlineClear');
  String get headlinePositive => _v('headlinePositive');
  String get headlineNegative => _v('headlineNegative');
  String get headlineNeutral => _v('headlineNeutral');
  String headlineModel(String model) => _f('headlineModel', {'model': model});
  String get headlineModelNote => _v('headlineModelNote');
  String get headlineUnavailable => _v('headlineUnavailable');
  String get headlineResults => _v('headlineResults');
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
  /// Y2: بعد 20 ث من الانتظار ({duration} = UnitText.minutes(2))
  String chartStillAnalysing(String duration) => _f('chartStillAnalysing', {'duration': duration});
  /// Y2: الطلب انقطع (مهلة أو اتصال) والخادم ممكن يكون خلّص
  String get chartTakingLong => _v('chartTakingLong');
  /// Y2: نفس الصورة من جديد (المحفوظ بلا حساب)
  String get chartCheckResult => _v('chartCheckResult');
  String get chartStored => _v('chartStored');
  String get chartResultTitle => _v('chartResultTitle');
  String get chartViewAnalysis => _v('chartViewAnalysis');
  String get chartMore => _v('chartMore');
  String get chartDelete => _v('chartDelete');
  String get chartDeleteTitle => _v('chartDeleteTitle');
  String get chartDeleteBody => _v('chartDeleteBody');
  String get chartDeleted => _v('chartDeleted');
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
  String get postEdit => _v('postEdit');
  String get editPostTitle => _v('editPostTitle');
  String get postSaveChanges => _v('postSaveChanges');
  String get postEdited => _v('postEdited');
  String get postEditSaved => _v('postEditSaved');
  String get postEditExpired => _v('postEditExpired');
  String get postEditRejected => _v('postEditRejected');
  String get postEditOffline => _v('postEditOffline');
  String get postDiscardEditsTitle => _v('postDiscardEditsTitle');
  String get postDiscardEditsBody => _v('postDiscardEditsBody');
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
  String get signalsOfflineAction => _v('signalsOfflineAction');
  String get signalPlanTitle => _v('signalPlanTitle');
  String strategyCardSummary(String method, String instruments) =>
      _f('strategyCardSummary', {'method': method, 'instruments': instruments});
  String reasonsShowMore(String count) => _f('reasonsShowMore', {'count': count});
  String get reasonsShowLess => _v('reasonsShowLess');
  String get backToSignals => _v('backToSignals');

  // Insights

  // ── AI insights ──
  String get exitTime => _v('exitTime');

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
  String get loginWithCode => _v('loginWithCode');
  String get loginCodeTitle => _v('loginCodeTitle');
  String get loginCodeSubtitle => _v('loginCodeSubtitle');
  String get loginCodePhoneLabel => _v('loginCodePhoneLabel');
  String get loginCodeSend => _v('loginCodeSend');
  String loginCodeSendIn(String time) => _f('loginCodeSendIn', {'time': time});
  String get loginCodeUsePassword => _v('loginCodeUsePassword');
  String get otpLoginCodeTitle => _v('otpLoginCodeTitle');
  String get otpLoginChangeNumber => _v('otpLoginChangeNumber');
  String get otpLoginNote => _v('otpLoginNote');
  String get otpLoginUnavailable => _v('otpLoginUnavailable');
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

  // Workspaces (D4)
  String get workspaces => _v('workspaces');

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
  String get chatOptions => _v('chatOptions');
  String get chatBlock => _v('chatBlock');
  String get chatUnblock => _v('chatUnblock');
  String get chatBlockTitle => _v('chatBlockTitle');
  String get chatBlockBody => _v('chatBlockBody');
  String get chatBlockConfirm => _v('chatBlockConfirm');
  String get chatBlockedByMe => _v('chatBlockedByMe');
  String get chatBlockedByOther => _v('chatBlockedByOther');
  String get chatBlockedLabel => _v('chatBlockedLabel');
  String get chatBlockedDone => _v('chatBlockedDone');
  String get chatUnblockedDone => _v('chatUnblockedDone');
  String get chatUnblockNotAllowed => _v('chatUnblockNotAllowed');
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
  String get studioTitle => _v('studioTitle');
  String get studioSubtitle => _v('studioSubtitle');
  String get studioProfile => _v('studioProfile');
  String get studioProfileHint => _v('studioProfileHint');
  String get studioPlans => _v('studioPlans');
  String get studioPlansHint => _v('studioPlansHint');
  String get studioEarnings => _v('studioEarnings');
  String get studioEarningsHint => _v('studioEarningsHint');
  String get studioOpenWeb => _v('studioOpenWeb');
  String get studioOpenWebHint => _v('studioOpenWebHint');
  String get studioDemoBadge => _v('studioDemoBadge');
  String get studioDemoNote => _v('studioDemoNote');
  String get studioCreateProfile => _v('studioCreateProfile');
  String get studioNoProfileTitle => _v('studioNoProfileTitle');
  String get studioNoProfileBody => _v('studioNoProfileBody');
  String get studioHeadline => _v('studioHeadline');
  String get studioHeadlineHint => _v('studioHeadlineHint');
  String studioCounter(String count, String max) => _f('studioCounter', {'count': count, 'max': max});
  String studioCounterSpoken(String count, String max) => _f('studioCounterSpoken', {'count': count, 'max': max});
  String get studioBio => _v('studioBio');
  String get studioBioHint => _v('studioBioHint');
  String get studioPreview => _v('studioPreview');
  String get studioEditText => _v('studioEditText');
  String get studioBioEmpty => _v('studioBioEmpty');
  String get studioMarkets => _v('studioMarkets');
  String get studioLanguages => _v('studioLanguages');
  String get studioChatEnabled => _v('studioChatEnabled');
  String get studioChatEnabledHint => _v('studioChatEnabledHint');
  String get studioResponseHint => _v('studioResponseHint');
  String get studioResponseHintHint => _v('studioResponseHintHint');
  String get studioListed => _v('studioListed');
  String get studioListedHint => _v('studioListedHint');
  String get studioSave => _v('studioSave');
  String get studioSaved => _v('studioSaved');
  String get studioHeadlineRequired => _v('studioHeadlineRequired');
  String studioTooLong(String max) => _f('studioTooLong', {'max': max});
  String get studioDiscardBody => _v('studioDiscardBody');
  String get studioNewPlan => _v('studioNewPlan');
  String get studioEditPlan => _v('studioEditPlan');
  String get studioNoPlans => _v('studioNoPlans');
  String get studioNoPlansBody => _v('studioNoPlansBody');
  String studioActiveCount(String count) => _f('studioActiveCount', {'count': count});
  String get studioPlanLimit => _v('studioPlanLimit');
  String get studioPlanName => _v('studioPlanName');
  String get studioPlanNameRequired => _v('studioPlanNameRequired');
  String get studioPlanDescription => _v('studioPlanDescription');
  String get studioPlanPrice => _v('studioPlanPrice');
  String get studioPlanPriceInvalid => _v('studioPlanPriceInvalid');
  String get studioPlanCurrency => _v('studioPlanCurrency');
  String get studioPlanInterval => _v('studioPlanInterval');
  String get studioMonthly => _v('studioMonthly');
  String get studioYearly => _v('studioYearly');
  String get studioLockedAfterCreate => _v('studioLockedAfterCreate');
  String get studioTrialDays => _v('studioTrialDays');
  String get studioTrialInvalid => _v('studioTrialInvalid');
  String get studioPerks => _v('studioPerks');
  String get studioPlanActiveToggle => _v('studioPlanActiveToggle');
  String get studioPlanActiveToggleHint => _v('studioPlanActiveToggleHint');
  String get studioStopPlan => _v('studioStopPlan');
  String get studioStopPlanTitle => _v('studioStopPlanTitle');
  String get studioStopPlanBody => _v('studioStopPlanBody');
  String get studioPlanStopped => _v('studioPlanStopped');
  String get studioPlanSaved => _v('studioPlanSaved');
  String get studioPriceChangeNote => _v('studioPriceChangeNote');
  String get studioNeedProfileFirst => _v('studioNeedProfileFirst');
  String get studioPlanNotFound => _v('studioPlanNotFound');
  String get studioNotExpert => _v('studioNotExpert');
  String get studioCheckFields => _v('studioCheckFields');
  String get studioLoadError => _v('studioLoadError');
  String get studioMrr => _v('studioMrr');
  String get studioActiveSubscribers => _v('studioActiveSubscribers');
  String get studioChurn => _v('studioChurn');
  String studioChurnValue(String pct, String count) => _f('studioChurnValue', {'pct': pct, 'count': count});
  String studioPlatformFee(String pct) => _f('studioPlatformFee', {'pct': pct});
  String get studioMonths => _v('studioMonths');
  String studioMonthLine(String gross, String net, String count) => _f('studioMonthLine', {'gross': gross, 'net': net, 'count': count});
  String get studioRecentInvoices => _v('studioRecentInvoices');
  String get studioNoEarnings => _v('studioNoEarnings');
  String get studioNoEarningsBody => _v('studioNoEarningsBody');
  String get studioInvoicePaid => _v('studioInvoicePaid');
  String get studioInvoiceRefunded => _v('studioInvoiceRefunded');
  String get studioInvoiceFailed => _v('studioInvoiceFailed');
  String get studioInvoicePending => _v('studioInvoicePending');
  String get studioEditInStudio => _v('studioEditInStudio');

  // Model forecast on the Market chart (H1)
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
  String get pushWhyTitle => _v('pushWhyTitle');
  String get pushWhyBody => _v('pushWhyBody');
  String get pushWhyAlerts => _v('pushWhyAlerts');
  String get pushWhyOpportunities => _v('pushWhyOpportunities');
  String get pushWhyControl => _v('pushWhyControl');
  String get pushWhyNote => _v('pushWhyNote');
  String get pushWhyContinue => _v('pushWhyContinue');
  String get pushWhyNotNow => _v('pushWhyNotNow');
  String get pushTurnedOn => _v('pushTurnedOn');
  String get pushAllowHint => _v('pushAllowHint');
  String get pushAllow => _v('pushAllow');
  String get pushDeniedHint => _v('pushDeniedHint');
  String get pushOpenSettings => _v('pushOpenSettings');
  String get pushOpenSettingsFailed => _v('pushOpenSettingsFailed');
  String get notifSendTestPush => _v('notifSendTestPush');
  String get notifTestSentPush => _v('notifTestSentPush');
  String get pushTestArrived => _v('pushTestArrived');
  String get pushNoticeOpen => _v('pushNoticeOpen');
  String get pushChannelName => _v('pushChannelName');
  String get pushChannelDescription => _v('pushChannelDescription');

  // ── R7a: AI setups ──
  String aiSetupsTitle(String symbol, String timeframe) => _f('aiSetupsTitle', {'symbol': symbol, 'timeframe': timeframe});
  String get aiGoldName => _v('aiGoldName');
  String get aiFollowGold => _v('aiFollowGold');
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
  String get aiSetupLineBuy => _v('aiSetupLineBuy');
  String get aiSetupLineSell => _v('aiSetupLineSell');
  String get aiSetupLineView => _v('aiSetupLineView');
  String get goldName => _v('goldName');
  String goldPriceSpoken(String price) => _f('goldPriceSpoken', {'price': price});
  String change24hSpokenUp(String value) => _f('change24hSpokenUp', {'value': value});
  String change24hSpokenDown(String value) => _f('change24hSpokenDown', {'value': value});
  /// Y2: سطر النطاق بكرت الذهب (high_24h / low_24h من الخادم)
  String goldRange24h(String low, String high) => _f('goldRange24h', {'low': low, 'high': high});
  String get change24hSpokenFlat => _v('change24hSpokenFlat');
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
  String get aiSizeNotFeasible => _v('aiSizeNotFeasible');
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
  String get aiPeriodLabel => _v('aiPeriodLabel');
  String get aiPeriod30d => _v('aiPeriod30d');
  String get aiPeriod90d => _v('aiPeriod90d');
  String get aiPeriodAll => _v('aiPeriodAll');
  String get aiStatHitRate => _v('aiStatHitRate');
  String aiHitRateSpoken(String value) => _f('aiHitRateSpoken', {'value': value});
  String aiHitRateLower(String value, String confidence) =>
      _f('aiHitRateLower', {'value': value, 'confidence': confidence});
  String get aiHitRateNone => _v('aiHitRateNone');
  String get aiHitRateHelp => _v('aiHitRateHelp');
  String get aiHitRateHelpTitle => _v('aiHitRateHelpTitle');
  String get aiHitRateHelpRate => _v('aiHitRateHelpRate');
  String aiHitRateHelpLower(String confidence) => _f('aiHitRateHelpLower', {'confidence': confidence});
  String aiHitRateHelpSample(String count) => _f('aiHitRateHelpSample', {'count': count});
  String get aiHitRateHelpServer => _v('aiHitRateHelpServer');
  String get aiStatsEmpty => _v('aiStatsEmpty');
  String get aiStatsError => _v('aiStatsError');
  String get aiStatsUnavailable => _v('aiStatsUnavailable');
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
  String get coachClosePart => _v('coachClosePart');
  String get coachClosePartHint => _v('coachClosePartHint');
  String coachLotsToClose(String total) => _f('coachLotsToClose', {'total': total});
  String coachPartOf(String id) => _f('coachPartOf', {'id': id});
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
  String get coachReportRewrite => _v('coachReportRewrite');
  String get coachReportStillTemplate => _v('coachReportStillTemplate');
  String get coachReportLimited => _v('coachReportLimited');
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

  // ── R7c: Strategy lab ──
  String get labTitle => _v('labTitle');
  String get labRuleBased => _v('labRuleBased');
  String get labOpen => _v('labOpen');
  String get labIntro => _v('labIntro');
  String get labStrategy => _v('labStrategy');
  String get labChooseStrategy => _v('labChooseStrategy');
  String get labChangeStrategy => _v('labChangeStrategy');
  String get labParameters => _v('labParameters');
  String get labResetDefaults => _v('labResetDefaults');
  String labParamRange(String min, String max) => _f('labParamRange', {'min': min, 'max': max});
  String get labParamErrNumber => _v('labParamErrNumber');
  String get labParamErrInteger => _v('labParamErrInteger');
  String labParamErrRange(String min, String max) => _f('labParamErrRange', {'min': min, 'max': max});
  String get labParamErrFastSlow => _v('labParamErrFastSlow');
  String get labParamErrOversold => _v('labParamErrOversold');
  String get labFixParams => _v('labFixParams');
  String get labCurrentSignal => _v('labCurrentSignal');
  String get labSignalBuy => _v('labSignalBuy');
  String get labSignalSell => _v('labSignalSell');
  String get labSignalNone => _v('labSignalNone');
  String labSignalOnCandle(String time) => _f('labSignalOnCandle', {'time': time});
  String get labSignalNoneDetail => _v('labSignalNoneDetail');
  String labLastSignal(String side, String time) => _f('labLastSignal', {'side': side, 'time': time});
  String get labMarketClosedBasis => _v('labMarketClosedBasis');
  String labMarkersSpoken(String count) => _f('labMarkersSpoken', {'count': count});
  String get labBacktest => _v('labBacktest');
  String get labRange => _v('labRange');
  String get labRange1m => _v('labRange1m');
  String get labRange3m => _v('labRange3m');
  String get labRange6m => _v('labRange6m');
  String get labRange1y => _v('labRange1y');
  /// Y2: تحت الفترات لما الإطار 1m (ونفسها لـ 422 شموع كتير)
  String labRangeNotOn1m(String range) => _f('labRangeNotOn1m', {'range': range});
  /// Y2: سنة + التبديل لـ 1m → 6 شهور (أسماء الفترات من rangeLabel)
  String labRangeSwitched(String from, String to) => _f('labRangeSwitched', {'from': from, 'to': to});
  /// Y2: {date} = labDate (تاريخ الجهاز)
  String labGoldDataStarts(String date) => _f('labGoldDataStarts', {'date': date});
  String get labRun => _v('labRun');
  String labQuota(String left, String limit) => _f('labQuota', {'left': left, 'limit': limit});
  String labRules(String cost) => _f('labRules', {'cost': cost});
  String get labPastNotPromise => _v('labPastNotPromise');
  String get labQueued => _v('labQueued');
  String labRunning(String progress) => _f('labRunning', {'progress': progress});
  String get labRunningHint => _v('labRunningHint');
  String get labCancel => _v('labCancel');
  String get labCancelled => _v('labCancelled');
  String get labFailed => _v('labFailed');
  String labLimitRunning(String count) => _f('labLimitRunning', {'count': count});
  String labLimitDaily(String limit, String time) => _f('labLimitDaily', {'limit': limit, 'time': time});
  String labLimitDailyShort(String time) => _f('labLimitDailyShort', {'time': time});
  String get labOffline => _v('labOffline');
  String get labResults => _v('labResults');
  String get labStatTrades => _v('labStatTrades');
  String get labStatWinRate => _v('labStatWinRate');
  String get labStatReturn => _v('labStatReturn');
  String get labStatAvgTrade => _v('labStatAvgTrade');
  String get labStatDrawdown => _v('labStatDrawdown');
  String get labStatProfitFactor => _v('labStatProfitFactor');
  String labStatTradesSpoken(String value) => _f('labStatTradesSpoken', {'value': value});
  String labStatWinRateSpoken(String value) => _f('labStatWinRateSpoken', {'value': value});
  String labStatReturnSpoken(String value) => _f('labStatReturnSpoken', {'value': value});
  String labStatAvgTradeSpoken(String value) => _f('labStatAvgTradeSpoken', {'value': value});
  String labStatDrawdownSpoken(String value) => _f('labStatDrawdownSpoken', {'value': value});
  String labStatProfitFactorSpoken(String value) => _f('labStatProfitFactorSpoken', {'value': value});
  String get labCompare => _v('labCompare');
  String labCompareSelected(String count, String max) => _f('labCompareSelected', {'count': count, 'max': max});
  String get labCompareGo => _v('labCompareGo');
  String get labCompareHint => _v('labCompareHint');
  String get labCompareOnlyCompleted => _v('labCompareOnlyCompleted');
  String get labCompareSelectedSpoken => _v('labCompareSelectedSpoken');
  String get labCompareTitle => _v('labCompareTitle');
  String get labCompareMetric => _v('labCompareMetric');
  String get labCompareStrategy => _v('labCompareStrategy');
  String get labCompareSettings => _v('labCompareSettings');
  String get labComparePeriod => _v('labComparePeriod');
  String get labCompareBest => _v('labCompareBest');
  String get labCompareNoTrades => _v('labCompareNoTrades');
  String get labCompareBestNote => _v('labCompareBestNote');
  String get labCompareChartTitle => _v('labCompareChartTitle');
  String get labCompareChartHint => _v('labCompareChartHint');
  String labCompareChartSpoken(String count, String lines) => _f('labCompareChartSpoken', {'count': count, 'lines': lines});
  String labCompareLineSpoken(String name, String value) => _f('labCompareLineSpoken', {'name': name, 'value': value});
  String get labCompareNotCompleted => _v('labCompareNotCompleted');
  String get labCompareNotFound => _v('labCompareNotFound');
  String get labCompareError => _v('labCompareError');
  String get labFeatureOff => _v('labFeatureOff');
  String get labExportCsv => _v('labExportCsv');
  String get labExportOffline => _v('labExportOffline');
  String get labExportNotFound => _v('labExportNotFound');
  String get labExportFailed => _v('labExportFailed');
  String get labEquity => _v('labEquity');
  String labEquitySpoken({required String start, required String startDate, required String end, required String endDate, required String low, required String lowDate, required String high, required String highDate}) =>
      _f('labEquitySpoken', {'start': start, 'startDate': startDate, 'end': end, 'endDate': endDate, 'low': low, 'lowDate': lowDate, 'high': high, 'highDate': highDate});
  String labEquityStart(String value) => _f('labEquityStart', {'value': value});
  String labEquityEnd(String value) => _f('labEquityEnd', {'value': value});
  String labEquityHigh(String value) => _f('labEquityHigh', {'value': value});
  String labEquityLow(String value) => _f('labEquityLow', {'value': value});
  String get labQueueLong => _v('labQueueLong');
  String get labKeepWaiting => _v('labKeepWaiting');
  String get labQueueGaveUp => _v('labQueueGaveUp');
  String get labQueueGaveUpHint => _v('labQueueGaveUpHint');
  String get labTrades => _v('labTrades');
  String get labTradesEmpty => _v('labTradesEmpty');
  String get labShowMoreTrades => _v('labShowMoreTrades');
  String get labTradesError => _v('labTradesError');
  String get labTradeWin => _v('labTradeWin');
  String get labTradeLoss => _v('labTradeLoss');
  String get labTradeEven => _v('labTradeEven');
  String labTradeNumber(String number) => _f('labTradeNumber', {'number': number});
  String labTradeEntryAt(String time, String price) => _f('labTradeEntryAt', {'time': time, 'price': price});
  String labTradeExitAt(String time, String price) => _f('labTradeExitAt', {'time': time, 'price': price});
  String get labExitStop => _v('labExitStop');
  String get labExitTarget => _v('labExitTarget');
  String get labExitPartial => _v('labExitPartial');
  String get labExitTrailing => _v('labExitTrailing');
  String get labExitBreakeven => _v('labExitBreakeven');
  String get labExitOpposite => _v('labExitOpposite');
  String get labExitTime => _v('labExitTime');
  String get labExitEnd => _v('labExitEnd');
  String get labPastBacktests => _v('labPastBacktests');
  String get labPastEmpty => _v('labPastEmpty');
  String get labPastError => _v('labPastError');
  String get labPastOffline => _v('labPastOffline');
  String get labStatusCompleted => _v('labStatusCompleted');
  String get labStatusFailed => _v('labStatusFailed');
  String get labStatusCancelled => _v('labStatusCancelled');
  String get labResultTitle => _v('labResultTitle');
  String get labLastBacktest => _v('labLastBacktest');
  String get labLoadError => _v('labLoadError');
  String get labOpensResult => _v('labOpensResult');
  String stratMaCrossover(String fast, String slow) => _f('stratMaCrossover', {'fast': fast, 'slow': slow});
  String stratRsiReversal(String length, String oversold, String overbought) => _f('stratRsiReversal', {'length': length, 'oversold': oversold, 'overbought': overbought});
  String stratMacdCross(String fast, String slow, String signal) => _f('stratMacdCross', {'fast': fast, 'slow': slow, 'signal': signal});
  String stratBollinger(String length, String std) => _f('stratBollinger', {'length': length, 'std': std});
  String stratSupertrend(String length, String multiplier) => _f('stratSupertrend', {'length': length, 'multiplier': multiplier});
  String stratDonchian(String length) => _f('stratDonchian', {'length': length});
  String get stratMaCrossoverName => _v('stratMaCrossoverName');
  String get stratRsiReversalName => _v('stratRsiReversalName');
  String get stratMacdCrossName => _v('stratMacdCrossName');
  String get stratBollingerName => _v('stratBollingerName');
  String get stratSupertrendName => _v('stratSupertrendName');
  String get stratDonchianName => _v('stratDonchianName');
  String get stratMaCrossoverDesc => _v('stratMaCrossoverDesc');
  String get stratRsiReversalDesc => _v('stratRsiReversalDesc');
  String get stratMacdCrossDesc => _v('stratMacdCrossDesc');
  String get stratBollingerDesc => _v('stratBollingerDesc');
  String get stratSupertrendDesc => _v('stratSupertrendDesc');
  String get stratDonchianDesc => _v('stratDonchianDesc');
  String get paramFast => _v('paramFast');
  String get paramSlow => _v('paramSlow');
  String get paramAdxMin => _v('paramAdxMin');
  String get paramRsiLength => _v('paramRsiLength');
  String get paramOversold => _v('paramOversold');
  String get paramOverbought => _v('paramOverbought');
  String get paramSignal => _v('paramSignal');
  String get paramZeroFilter => _v('paramZeroFilter');
  String get paramLength => _v('paramLength');
  String get paramStd => _v('paramStd');
  String get paramAtrLength => _v('paramAtrLength');
  String get paramMultiplier => _v('paramMultiplier');
  String get paramChannelLength => _v('paramChannelLength');
  String get paramVolumeFactor => _v('paramVolumeFactor');
  String get paramZeroFilterHelp => _v('paramZeroFilterHelp');
  String get labParamZeroOff => _v('labParamZeroOff');
  String get labParamOff => _v('labParamOff');
  String get stratCatTrend => _v('stratCatTrend');
  String get stratCatMeanReversion => _v('stratCatMeanReversion');
  String get stratCatMomentum => _v('stratCatMomentum');
  String get stratCatBreakout => _v('stratCatBreakout');
  String stratOutcomeRight(String bars) => _f('stratOutcomeRight', {'bars': bars});
  String stratOutcomeWrong(String bars) => _f('stratOutcomeWrong', {'bars': bars});
  String get reasonEmaCrossUp => _v('reasonEmaCrossUp');
  String get reasonEmaCrossDown => _v('reasonEmaCrossDown');
  String get reasonRsiUp => _v('reasonRsiUp');
  String get reasonRsiDown => _v('reasonRsiDown');
  String get reasonMacdUp => _v('reasonMacdUp');
  String get reasonMacdDown => _v('reasonMacdDown');
  String get reasonBbUp => _v('reasonBbUp');
  String get reasonBbDown => _v('reasonBbDown');
  String get reasonStUp => _v('reasonStUp');
  String get reasonStDown => _v('reasonStDown');
  String get reasonDcUp => _v('reasonDcUp');
  String get reasonDcDown => _v('reasonDcDown');

  // R7d: استراتيجيات المستخدم
  String get myStrategies => _v('myStrategies');
  String myStrategiesCount(String used, String limit) => _f('myStrategiesCount', {'used': used, 'limit': limit});
  String get myStrategiesEmptyTitle => _v('myStrategiesEmptyTitle');
  String get myStrategiesEmptyBody => _v('myStrategiesEmptyBody');
  String get myStrategiesCreate => _v('myStrategiesCreate');
  String myStrategiesLimitReached(String limit) => _f('myStrategiesLimitReached', {'limit': limit});
  String get myStrategiesError => _v('myStrategiesError');
  String get myStrategiesOffline => _v('myStrategiesOffline');
  String get myStrategiesNeedConnection => _v('myStrategiesNeedConnection');
  String myStrategyEdited(String time) => _f('myStrategyEdited', {'time': time});
  String get myStrategyInUse => _v('myStrategyInUse');
  String get myStrategyUse => _v('myStrategyUse');
  String get myStrategyEdit => _v('myStrategyEdit');
  String get myStrategyRename => _v('myStrategyRename');
  String get myStrategyDuplicate => _v('myStrategyDuplicate');
  String get myStrategyDelete => _v('myStrategyDelete');
  String get myStrategyMore => _v('myStrategyMore');
  String get myStrategyDeleted => _v('myStrategyDeleted');
  String myStrategyDuplicated(String name) => _f('myStrategyDuplicated', {'name': name});
  String get myStrategyRenamed => _v('myStrategyRenamed');
  String get myStrategySaved => _v('myStrategySaved');
  String get myStrategyActionFailed => _v('myStrategyActionFailed');
  String get myStrategyUsedByComposite => _v('myStrategyUsedByComposite');
  String get myStrategyNotEditable => _v('myStrategyNotEditable');
  String get myStrategyCantRun => _v('myStrategyCantRun');
  String get myStrategyRulesOffline => _v('myStrategyRulesOffline');
  String get myStrategyRulesError => _v('myStrategyRulesError');
  String get myStrategyLabel => _v('myStrategyLabel');
  String get myStrategyRenameTitle => _v('myStrategyRenameTitle');
  String get myStrategyOpensInLab => _v('myStrategyOpensInLab');
  String get customStrategyFallbackName => _v('customStrategyFallbackName');
  String get labStrategyRules => _v('labStrategyRules');
  String get ruleEditorNewTitle => _v('ruleEditorNewTitle');
  String get ruleEditorEditTitle => _v('ruleEditorEditTitle');
  String get ruleIntro => _v('ruleIntro');
  String get ruleName => _v('ruleName');
  String get ruleNameHelp => _v('ruleNameHelp');
  String get ruleType => _v('ruleType');
  String get ruleSignals => _v('ruleSignals');
  String get ruleSidesBoth => _v('ruleSidesBoth');
  String get ruleBuyWhen => _v('ruleBuyWhen');
  String get ruleSellWhen => _v('ruleSellWhen');
  String get ruleJoinAll => _v('ruleJoinAll');
  String get ruleJoinAny => _v('ruleJoinAny');
  String get ruleAddCondition => _v('ruleAddCondition');
  String get ruleNoConditions => _v('ruleNoConditions');
  String get ruleSummaryTitle => _v('ruleSummaryTitle');
  String get ruleSummaryEmpty => _v('ruleSummaryEmpty');
  String get ruleSave => _v('ruleSave');
  String get ruleMoveUp => _v('ruleMoveUp');
  String get ruleMoveDown => _v('ruleMoveDown');
  String get ruleRemove => _v('ruleRemove');
  String get ruleEditCondition => _v('ruleEditCondition');
  String get ruleNewCondition => _v('ruleNewCondition');
  String ruleConditionN(String n) => _f('ruleConditionN', {'n': n});
  String get ruleSaveFailed => _v('ruleSaveFailed');
  String get ruleFixErrors => _v('ruleFixErrors');
  String get ruleVersionConflict => _v('ruleVersionConflict');
  String get ruleReload => _v('ruleReload');
  String get ruleSchemaError => _v('ruleSchemaError');
  String get ruleEditorOffline => _v('ruleEditorOffline');
  String get ruleEditorOfflineNoData => _v('ruleEditorOfflineNoData');
  String get ruleDiscardBody => _v('ruleDiscardBody');
  String get ruleOperator => _v('ruleOperator');
  String get ruleLeft => _v('ruleLeft');
  String get ruleRight => _v('ruleRight');
  String get ruleLower => _v('ruleLower');
  String get ruleUpper => _v('ruleUpper');
  String get ruleBars => _v('ruleBars');
  String get ruleOperandIndicator => _v('ruleOperandIndicator');
  String get ruleOperandPrice => _v('ruleOperandPrice');
  String get ruleOperandNumber => _v('ruleOperandNumber');
  String get ruleOutput => _v('ruleOutput');
  String get ruleShift => _v('ruleShift');
  String get ruleShiftHelp => _v('ruleShiftHelp');
  String get ruleMultiplier => _v('ruleMultiplier');
  String get ruleMultiplierHelp => _v('ruleMultiplierHelp');
  String get ruleDone => _v('ruleDone');
  String get ruleOpGt => _v('ruleOpGt');
  String get ruleOpLt => _v('ruleOpLt');
  String get ruleOpGte => _v('ruleOpGte');
  String get ruleOpLte => _v('ruleOpLte');
  String get ruleOpCrossAbove => _v('ruleOpCrossAbove');
  String get ruleOpCrossBelow => _v('ruleOpCrossBelow');
  String get ruleOpBetween => _v('ruleOpBetween');
  String get ruleOpRising => _v('ruleOpRising');
  String get ruleOpFalling => _v('ruleOpFalling');
  String ruleSentGt(String a, String b) => _f('ruleSentGt', {'a': a, 'b': b});
  String ruleSentLt(String a, String b) => _f('ruleSentLt', {'a': a, 'b': b});
  String ruleSentGte(String a, String b) => _f('ruleSentGte', {'a': a, 'b': b});
  String ruleSentLte(String a, String b) => _f('ruleSentLte', {'a': a, 'b': b});
  String ruleSentCrossAbove(String a, String b) => _f('ruleSentCrossAbove', {'a': a, 'b': b});
  String ruleSentCrossBelow(String a, String b) => _f('ruleSentCrossBelow', {'a': a, 'b': b});
  String ruleSentBetween(String a, String lower, String upper) => _f('ruleSentBetween', {'a': a, 'lower': lower, 'upper': upper});
  String ruleSentRising(String a, String bars) => _f('ruleSentRising', {'a': a, 'bars': bars});
  String ruleSentFalling(String a, String bars) => _f('ruleSentFalling', {'a': a, 'bars': bars});
  String ruleSentBuy(String rules) => _f('ruleSentBuy', {'rules': rules});
  String ruleSentSell(String rules) => _f('ruleSentSell', {'rules': rules});
  String get ruleAnd => _v('ruleAnd');
  String get ruleOr => _v('ruleOr');
  String get ruleCandles1 => _v('ruleCandles1');
  String get ruleCandles2 => _v('ruleCandles2');
  String ruleCandlesFew(String n) => _f('ruleCandlesFew', {'n': n});
  String ruleCandlesMany(String n) => _f('ruleCandlesMany', {'n': n});
  String ruleTimes(String m, String x) => _f('ruleTimes', {'m': m, 'x': x});
  String ruleAgo(String x, String n) => _f('ruleAgo', {'x': x, 'n': n});
  String get ruleErrRequired => _v('ruleErrRequired');
  String get ruleErrChooseType => _v('ruleErrChooseType');
  String get ruleErrNameTaken => _v('ruleErrNameTaken');
  String ruleErrTooLong(String max) => _f('ruleErrTooLong', {'max': max});
  String ruleErrTooMany(String max) => _f('ruleErrTooMany', {'max': max});
  String get ruleErrUnknownIndicator => _v('ruleErrUnknownIndicator');
  String get ruleErrOutput => _v('ruleErrOutput');
  String get ruleErrLowerUpper => _v('ruleErrLowerUpper');
  String get ruleErrRow => _v('ruleErrRow');
  String get tradingGroup => _v('tradingGroup');
  String get riskLimitsRowHint => _v('riskLimitsRowHint');
  String get riskLimitsNotSet => _v('riskLimitsNotSet');
  String get riskIntroTitle => _v('riskIntroTitle');
  String get riskIntroBody => _v('riskIntroBody');
  String get riskSetMine => _v('riskSetMine');
  String get riskFormIntro => _v('riskFormIntro');
  String get riskAccountLabel => _v('riskAccountLabel');
  String riskAccountHelper(String currency) => _f('riskAccountHelper', {'currency': currency});
  String get riskPerTradeUnit => _v('riskPerTradeUnit');
  String get riskDailyUnit => _v('riskDailyUnit');
  String get riskDrawdownLabel => _v('riskDrawdownLabel');
  String get riskDrawdownUnit => _v('riskDrawdownUnit');
  String get riskLeverageLabel => _v('riskLeverageLabel');
  String riskLeverageUnit(String ratio, String n) => _f('riskLeverageUnit', {'ratio': ratio, 'n': n});
  String get riskErrRequired => _v('riskErrRequired');
  String riskErrRange(String max) => _f('riskErrRange', {'max': max});
  String get riskErrServer => _v('riskErrServer');
  String get riskSaveFailed => _v('riskSaveFailed');
  String get riskOfflineLine => _v('riskOfflineLine');
  String get riskOfflineSave => _v('riskOfflineSave');
  String get riskOfflineNoData => _v('riskOfflineNoData');
  String get riskLoadError => _v('riskLoadError');
  String get riskFooter => _v('riskFooter');
  String get sizeSetLimitsLine => _v('sizeSetLimitsLine');
  String get sizeSetAction => _v('sizeSetAction');
  String sizeInputs(String pct, String balance, String distance) => _f('sizeInputs', {'pct': pct, 'balance': balance, 'distance': distance});
  String get sizeEstimateNote => _v('sizeEstimateNote');
  String get sizeEditLimits => _v('sizeEditLimits');
  String get sizeBelowMinimum => _v('sizeBelowMinimum');
  String get sizeDailyReached => _v('sizeDailyReached');
  String get sizeDrawdownReached => _v('sizeDrawdownReached');
  String sizeSpoken(String lots, String risk) => _f('sizeSpoken', {'lots': lots, 'risk': risk});
  String get sizeOfflineNoSpec => _v('sizeOfflineNoSpec');
  String get sizeFromServer => _v('sizeFromServer');
  String get sizeOfflineEstimate => _v('sizeOfflineEstimate');
  String get sizeDeviceEstimate => _v('sizeDeviceEstimate');
  String get sizeServerGuard => _v('sizeServerGuard');
  String get sizeUnavailableNow => _v('sizeUnavailableNow');
  String get sizeCheckingServer => _v('sizeCheckingServer');
  String get riskTemplateStart => _v('riskTemplateStart');
  String get riskTemplateSheetBody => _v('riskTemplateSheetBody');
  String get riskTemplateConservative => _v('riskTemplateConservative');
  String get riskTemplateBalanced => _v('riskTemplateBalanced');
  String get riskTemplateAggressive => _v('riskTemplateAggressive');
  String get riskTemplateConfirmTitle => _v('riskTemplateConfirmTitle');
  String get riskTemplateConfirmKeep => _v('riskTemplateConfirmKeep');
  String get riskTemplateReplace => _v('riskTemplateReplace');
  String riskTemplateApplied(String name) => _f('riskTemplateApplied', {'name': name});
  String riskTemplateValue(String label, String value) => _f('riskTemplateValue', {'label': label, 'value': value});
  String riskTemplateStopAtr(String multiplier, String length) => _f('riskTemplateStopAtr', {'multiplier': multiplier, 'length': length});
  String riskTemplateStopPercent(String pct) => _f('riskTemplateStopPercent', {'pct': pct});
  String riskTemplateStopSwing(String count) => _f('riskTemplateStopSwing', {'count': count});
  String get riskTemplateStopNone => _v('riskTemplateStopNone');
  String get riskTemplatesLoadError => _v('riskTemplatesLoadError');
  String get riskTemplatesOff => _v('riskTemplatesOff');
  String get riskTemplatesOffline => _v('riskTemplatesOffline');

  // R9b: رقم + وحدة (بتنستعمل من UnitText بس)
  String unitUsd(String amount) => _f('unitUsd', {'amount': amount});
  String unitMoney(String amount, String code) => _f('unitMoney', {'amount': amount, 'code': code});
  String get unitUsdName => _v('unitUsdName');
  String unitPctPerTrade(String pct) => _f('unitPctPerTrade', {'pct': pct});
  String unitPctPerDay(String pct) => _f('unitPctPerDay', {'pct': pct});
  String unitPctBelowPeak(String pct) => _f('unitPctBelowPeak', {'pct': pct});
  String unitLeverage(String n) => _f('unitLeverage', {'n': n});
  String unitLots(String lots) => _f('unitLots', {'lots': lots});
  /// Y2: "2 minutes" / "2 دقائق" (الرقم معزول بالعربي)
  String unitMinutes(String n) => _f('unitMinutes', {'n': n});
  /// Y2: "7 days" / "7 أيام"
  String unitDays(String n) => _f('unitDays', {'n': n});
  String unitPricePerMonth(String amount) => _f('unitPricePerMonth', {'amount': amount});
  String unitPricePerYear(String amount) => _f('unitPricePerYear', {'amount': amount});

  // MOBILE-TRADER-REPORT: تحليل صفقاتي
  String get trTitle => _v('trTitle');
  String get trLinkHint => _v('trLinkHint');
  String get trLinkOpen => _v('trLinkOpen');
  String get trListTitle => _v('trListTitle');
  String get trListIntro => _v('trListIntro');
  String get trNewAnalysis => _v('trNewAnalysis');
  String get trHowToExport => _v('trHowToExport');
  String get trSavedReports => _v('trSavedReports');
  String get trSwipeHint => _v('trSwipeHint');
  String get trDeleteAction => _v('trDeleteAction');
  String get trDeleted => _v('trDeleted');
  String get trEmptyTitle => _v('trEmptyTitle');
  String get trEmptyBody => _v('trEmptyBody');
  String get trListError => _v('trListError');
  String trAnalysedOn(String date) => _f('trAnalysedOn', {'date': date});
  String get trWithheld => _v('trWithheld');
  String get trNoScore => _v('trNoScore');
  String trGrade(String grade) => _f('trGrade', {'grade': grade});
  String trPeriod(String from_, String to) => _f('trPeriod', {'from': from_, 'to': to});
  String get trPeriodUnknown => _v('trPeriodUnknown');
  String get trHelpTitle => _v('trHelpTitle');
  String get trHelpIntro => _v('trHelpIntro');
  String get trHelpDesktopTitle => _v('trHelpDesktopTitle');
  String get trHelpDesktop1 => _v('trHelpDesktop1');
  String get trHelpDesktop2 => _v('trHelpDesktop2');
  String get trHelpDesktop3 => _v('trHelpDesktop3');
  String get trHelpDesktop4 => _v('trHelpDesktop4');
  String get trHelpDesktop5 => _v('trHelpDesktop5');
  String get trHelpMobileTitle => _v('trHelpMobileTitle');
  String get trHelpMobile1 => _v('trHelpMobile1');
  String get trHelpMobile2 => _v('trHelpMobile2');
  String get trHelpMobile3 => _v('trHelpMobile3');
  String trHelpNote(String size) => _f('trHelpNote', {'size': size});
  String get trFileWrongType => _v('trFileWrongType');
  String get trFileNotReport => _v('trFileNotReport');
  String get trFileUnreadable => _v('trFileUnreadable');
  String get trConfirmTitle => _v('trConfirmTitle');
  String get trConfirmNotStored => _v('trConfirmNotStored');
  String get trConfirmSavedHere => _v('trConfirmSavedHere');
  String trConfirmGoldOnly(String symbol) => _f('trConfirmGoldOnly', {'symbol': symbol});
  String get trConfirmDuration => _v('trConfirmDuration');
  String get trAnalyse => _v('trAnalyse');
  String get trAnalysingTitle => _v('trAnalysingTitle');
  String get trStepUploading => _v('trStepUploading');
  String get trStepAnalysing => _v('trStepAnalysing');
  String get trAnalysingNote => _v('trAnalysingNote');
  String get trNoFileTitle => _v('trNoFileTitle');
  String get trPickAnother => _v('trPickAnother');
  String get trBackToList => _v('trBackToList');
  String get trSaveFailed => _v('trSaveFailed');
  String get trErrTitle => _v('trErrTitle');
  String get trErrFileTitle => _v('trErrFileTitle');
  String get trErrOfflineTitle => _v('trErrOfflineTitle');
  String get trErrUnavailableTitle => _v('trErrUnavailableTitle');
  String get trErrBusyTitle => _v('trErrBusyTitle');
  String get trErrNotConfigured => _v('trErrNotConfigured');
  String get trErrInvalid => _v('trErrInvalid');
  String trErrTooLarge(String size) => _f('trErrTooLarge', {'size': size});
  String get trErrUnsupported => _v('trErrUnsupported');
  String get trErrBusy => _v('trErrBusy');
  String trErrBusyWait(String time) => _f('trErrBusyWait', {'time': time});
  String get trErrAnalysisTimeout => _v('trErrAnalysisTimeout');
  String get trErrFailed => _v('trErrFailed');
  String get trErrUnavailable => _v('trErrUnavailable');
  String get trErrSession => _v('trErrSession');
  String get trErrForbidden => _v('trErrForbidden');
  String get trErrOffline => _v('trErrOffline');
  String get trErrTimeout => _v('trErrTimeout');
  String get trErrGeneric => _v('trErrGeneric');
  String get trReportTitle => _v('trReportTitle');
  String get trSavedNotice => _v('trSavedNotice');
  String get trReportMissingTitle => _v('trReportMissingTitle');
  String get trReportMissingBody => _v('trReportMissingBody');
  String get trFinalScore => _v('trFinalScore');
  String get trRuleScore => _v('trRuleScore');
  String trFinalScoreSpoken(String score, String grade) => _f('trFinalScoreSpoken', {'score': score, 'grade': grade});
  String trRuleScoreSpoken(String score) => _f('trRuleScoreSpoken', {'score': score});
  String trBand(String low, String high) => _f('trBand', {'low': low, 'high': high});
  String get trNoBand => _v('trNoBand');
  String trNoBandFewDays(String n) => _f('trNoBandFewDays', {'n': n});
  String trConfidenceLow(String n) => _f('trConfidenceLow', {'n': n});
  String get trConfidenceFull => _v('trConfidenceFull');
  String get trWithheldTitle => _v('trWithheldTitle');
  String get trWithheldBody => _v('trWithheldBody');
  String trPriceCoverage(String pct) => _f('trPriceCoverage', {'pct': pct});
  String get trNotScoredTitle => _v('trNotScoredTitle');
  String trNotScoredBody(String n) => _f('trNotScoredBody', {'n': n});
  String get trNotScoredOther => _v('trNotScoredOther');
  String trRuleScoreLine(String score) => _f('trRuleScoreLine', {'score': score});
  String trOutcomeScoreLine(String score) => _f('trOutcomeScoreLine', {'score': score});
  String trTradesCount(String n) => _f('trTradesCount', {'n': n});
  String get trAxisUnavailable => _v('trAxisUnavailable');
  String get trAxisOther => _v('trAxisOther');
  String get trTypeTitle => _v('trTypeTitle');
  String trTypeProbability(String pct) => _f('trTypeProbability', {'pct': pct});
  String trTypeClosest(String type, String pct) => _f('trTypeClosest', {'type': type, 'pct': pct});
  String get trUnclear => _v('trUnclear');
  String get trUnclearLow => _v('trUnclearLow');
  String get trUnclearOod => _v('trUnclearOod');
  String get trUnclearOther => _v('trUnclearOther');
  String trTypeInsufficient(String n) => _f('trTypeInsufficient', {'n': n});
  String get trTypeNoPrices => _v('trTypeNoPrices');
  String trStyleChange(String recent, String early) => _f('trStyleChange', {'recent': recent, 'early': early});
  String get trTypeNote => _v('trTypeNote');
  String get trShowTypes => _v('trShowTypes');
  String get trHideTypes => _v('trHideTypes');
  String get trTypeMixed => _v('trTypeMixed');
  String get trTypeOther => _v('trTypeOther');
  String get trWeakTitle => _v('trWeakTitle');
  String get trWeakNone => _v('trWeakNone');
  String trWeakNotAssessed(String n) => _f('trWeakNotAssessed', {'n': n});
  String get trWeakOther => _v('trWeakOther');
  String trEvidenceTrades(String n) => _f('trEvidenceTrades', {'n': n});
  String trEvidenceNet(String amount) => _f('trEvidenceNet', {'amount': amount});
  String trShareOfStart(String pct) => _f('trShareOfStart', {'pct': pct});
  String trMeanR(String r, String rest) => _f('trMeanR', {'r': r, 'rest': rest});
  String trModelPoints(String points) => _f('trModelPoints', {'points': points});
  String get trSkipTitle => _v('trSkipTitle');
  /// [after] = قيمة السيناريو، [before] = القيمة الفعلية ("{after} بدلًا من {before}")
  String trBalanceChange({required String after, required String before}) => _f('trBalanceChange', {'after': after, 'before': before});
  /// [after] = قيمة السيناريو، [before] = القيمة الفعلية ("{after} بدلًا من {before}")
  String trDrawdownChange({required String after, required String before}) => _f('trDrawdownChange', {'after': after, 'before': before});
  String get trSkipProfitable => _v('trSkipProfitable');
  String get trSkipNoBalance => _v('trSkipNoBalance');
  String get trHindsightNote => _v('trHindsightNote');
  String trDetectorStatus(String detector, String status) => _f('trDetectorStatus', {'detector': detector, 'status': status});
  String get trValidated => _v('trValidated');
  String get trValidatedCaveat => _v('trValidatedCaveat');
  String get trExperimental => _v('trExperimental');
  String get trValidationOther => _v('trValidationOther');
  String get trCaveatLowRecall => _v('trCaveatLowRecall');
  String get trCaveatFalsePositives => _v('trCaveatFalsePositives');
  String get trCaveatNotValidated => _v('trCaveatNotValidated');
  String get trCaveatOther => _v('trCaveatOther');
  String get trDetectorOther => _v('trDetectorOther');
  String get trPossibleSign => _v('trPossibleSign');
  String get trSessionOther => _v('trSessionOther');
  String get trWeekdayOther => _v('trWeekdayOther');
  String get trNarrativeTitle => _v('trNarrativeTitle');
  String get trNarrativeByModel => _v('trNarrativeByModel');
  String get trNarrativeTemplate => _v('trNarrativeTemplate');
  String get trFallbackTimeout => _v('trFallbackTimeout');
  String get trFallbackError => _v('trFallbackError');
  String get trFallbackRejected => _v('trFallbackRejected');
  String get trNarrativeDisclosure => _v('trNarrativeDisclosure');
  String get trWhatIfTitle => _v('trWhatIfTitle');
  /// [after] = قيمة السيناريو، [before] = القيمة الفعلية ("{after} بدلًا من {before}")
  String trNetChange({required String after, required String before}) => _f('trNetChange', {'after': after, 'before': before});
  String trTradesAffected(String n) => _f('trTradesAffected', {'n': n});
  String get trWhatIfTooFew => _v('trWhatIfTooFew');
  String get trWhatIfUnavailable => _v('trWhatIfUnavailable');
  String get trWhatIfNote => _v('trWhatIfNote');
  String get trWarningsTitle => _v('trWarningsTitle');
  String get trNoWarnings => _v('trNoWarnings');
  String trOtherSymbols(String n, String symbol) => _f('trOtherSymbols', {'n': n, 'symbol': symbol});
  String trInsufficientEvidence(String n, String sources) => _f('trInsufficientEvidence', {'n': n, 'sources': sources});
  String get trListSeparator => _v('trListSeparator');
  String trInsufficientEvidenceTitle(String n) => _f('trInsufficientEvidenceTitle', {'n': n});
  String trInsufficientGroup(String group, String reasons) => _f('trInsufficientGroup', {'group': group, 'reasons': reasons});
  String get trGapPrices => _v('trGapPrices');
  String get trGapDays => _v('trGapDays');
  String get trGapTrades => _v('trGapTrades');
  String get trGapSpread => _v('trGapSpread');
  String get trGapClock => _v('trGapClock');
  String get trGapCalendar => _v('trGapCalendar');
  String get trGapStop => _v('trGapStop');
  String get trGapCurrency => _v('trGapCurrency');
  String get trGapOpen => _v('trGapOpen');
  String get trGapData => _v('trGapData');
  String get trSourceProfile => _v('trSourceProfile');
  String get trSourceRules => _v('trSourceRules');
  String get trSourceContext => _v('trSourceContext');
  String get trSourceOther => _v('trSourceOther');
  String get trBalanceMismatch => _v('trBalanceMismatch');
  String get trIssueOther => _v('trIssueOther');
  String get trAboutTitle => _v('trAboutTitle');
  String trPeriodLine(String period) => _f('trPeriodLine', {'period': period});
  String trAccountLine(String account) => _f('trAccountLine', {'account': account});
  String get trSavedOnPhone => _v('trSavedOnPhone');
  String trEngineLine(String version) => _f('trEngineLine', {'version': version});
  String unitMegabytes(String n) => _f('unitMegabytes', {'n': n});
  String unitSeconds(String n) => _f('unitSeconds', {'n': n});

  // MOBILE-CALENDAR
  String get calTitle => _v('calTitle');
  String get calHomeHint => _v('calHomeHint');
  String calHomeNext({required String title, required String when}) => _f('calHomeNext', {'title': title, 'when': when});
  String get calHomeNoneThisWeek => _v('calHomeNoneThisWeek');
  String get calOpenHint => _v('calOpenHint');
  String get calFilters => _v('calFilters');
  String get calJumpToday => _v('calJumpToday');
  String get calToday => _v('calToday');
  String get calTomorrow => _v('calTomorrow');
  String get calYesterday => _v('calYesterday');
  String calDayHeader({required String weekday, required String date}) => _f('calDayHeader', {'weekday': weekday, 'date': date});
  String get calNothingToday => _v('calNothingToday');
  String get calTimesLocal => _v('calTimesLocal');
  String get calDates => _v('calDates');
  String get calThisWeek => _v('calThisWeek');
  String get calNextWeek => _v('calNextWeek');
  String get calCustomRange => _v('calCustomRange');
  String calRange({required String start, required String end}) => _f('calRange', {'start': start, 'end': end});
  String get calRangeTooLong => _v('calRangeTooLong');
  String get calImpact => _v('calImpact');
  String get calImpactHigh => _v('calImpactHigh');
  String get calImpactMedium => _v('calImpactMedium');
  String get calImpactLow => _v('calImpactLow');
  String get calImpactHoliday => _v('calImpactHoliday');
  String calImpactSpoken(String level) => _f('calImpactSpoken', {'level': level});
  String get calImpactAll => _v('calImpactAll');
  String get calImpactPickOne => _v('calImpactPickOne');
  String get calCurrency => _v('calCurrency');
  String get calCurrencyUsd => _v('calCurrencyUsd');
  String get calCurrencyAll => _v('calCurrencyAll');
  String get calApply => _v('calApply');
  String get calReset => _v('calReset');
  String get calAllDay => _v('calAllDay');
  String get calTentative => _v('calTentative');
  String get calNoTime => _v('calNoTime');
  String get calActual => _v('calActual');
  String get calForecast => _v('calForecast');
  String get calPrevious => _v('calPrevious');
  String calActualValue(String value) => _f('calActualValue', {'value': value});
  String calForecastValue(String value) => _f('calForecastValue', {'value': value});
  String calPreviousValue(String value) => _f('calPreviousValue', {'value': value});
  String get calNoValue => _v('calNoValue');
  String get calNotPublished => _v('calNotPublished');
  String get calNotReleasedYet => _v('calNotReleasedYet');
  String get calNoFigures => _v('calNoFigures');
  String get calAboveForecast => _v('calAboveForecast');
  String get calBelowForecast => _v('calBelowForecast');
  String get calInLine => _v('calInLine');
  String get calOutcomeNote => _v('calOutcomeNote');
  String get calEmptyTitle => _v('calEmptyTitle');
  String get calEmptyBody => _v('calEmptyBody');
  String get calChangeFilters => _v('calChangeFilters');
  String get calLoadError => _v('calLoadError');
  String get calOfflineNoCache => _v('calOfflineNoCache');
  String get calUnavailableTitle => _v('calUnavailableTitle');
  String get calUnavailableBody => _v('calUnavailableBody');
  String get calErrSession => _v('calErrSession');
  String get calErrForbidden => _v('calErrForbidden');
  String get calErrRange => _v('calErrRange');
  String get calErrConflict => _v('calErrConflict');
  String get calNotFoundTitle => _v('calNotFoundTitle');
  String get calNotFoundBody => _v('calNotFoundBody');
  String get calEventTitle => _v('calEventTitle');
  String get calHistoryTitle => _v('calHistoryTitle');
  String get calHistoryHint => _v('calHistoryHint');
  String get calLatest => _v('calLatest');
  String calUpdatedAt(String time) => _f('calUpdatedAt', {'time': time});
  String get calChartTitle => _v('calChartTitle');
  String calChartHigh(String value) => _f('calChartHigh', {'value': value});
  String calChartLow(String value) => _f('calChartLow', {'value': value});
  String calChartSpoken({required String first, required String last, required String count}) => _f('calChartSpoken', {'first': first, 'last': last, 'count': count});
  String get calRefreshOffline => _v('calRefreshOffline');
  String get calRefreshFailed => _v('calRefreshFailed');
  String get calOpenEventHint => _v('calOpenEventHint');

  // MOBILE-PAPER
  String get paperTitle => _v('paperTitle');
  String get paperLinkHint => _v('paperLinkHint');
  String get paperOpen => _v('paperOpen');
  String get paperVirtualNote => _v('paperVirtualNote');
  String get paperVirtualPill => _v('paperVirtualPill');
  String get paperEquity => _v('paperEquity');
  String get paperReturn => _v('paperReturn');
  String get paperToday => _v('paperToday');
  String get paperBalance => _v('paperBalance');
  String get paperOpenPnl => _v('paperOpenPnl');
  String get paperRealizedPnl => _v('paperRealizedPnl');
  String get paperMarginUsed => _v('paperMarginUsed');
  String get paperFreeMargin => _v('paperFreeMargin');
  String get paperMarginLevel => _v('paperMarginLevel');
  String get paperNewOrder => _v('paperNewOrder');
  String get paperHomeOrder => _v('paperHomeOrder');
  String paperTabOpen(String count) => _f('paperTabOpen', {'count': count});
  String paperTabPending(String count) => _f('paperTabPending', {'count': count});
  String get paperTabHistory => _v('paperTabHistory');
  String get paperOpenEmpty => _v('paperOpenEmpty');
  String get paperPendingEmpty => _v('paperPendingEmpty');
  String get paperHistoryEmpty => _v('paperHistoryEmpty');
  String get paperMoreFailed => _v('paperMoreFailed');
  String get paperLoadingMore => _v('paperLoadingMore');
  String get paperRefreshOffline => _v('paperRefreshOffline');
  String get paperRefreshFailed => _v('paperRefreshFailed');
  String get paperLoadFailed => _v('paperLoadFailed');
  String get paperOfflineBody => _v('paperOfflineBody');
  String get paperUnavailableTitle => _v('paperUnavailableTitle');
  String get paperUnavailableBody => _v('paperUnavailableBody');
  String get paperFocusMissing => _v('paperFocusMissing');
  String get paperBuy => _v('paperBuy');
  String get paperSell => _v('paperSell');
  String get paperTypeMarket => _v('paperTypeMarket');
  String get paperTypeLimit => _v('paperTypeLimit');
  String get paperTypeStop => _v('paperTypeStop');
  String get paperStatusPending => _v('paperStatusPending');
  String get paperStatusFilled => _v('paperStatusFilled');
  String get paperStatusCancelled => _v('paperStatusCancelled');
  String get paperStatusRejected => _v('paperStatusRejected');
  String get paperReasonManual => _v('paperReasonManual');
  String get paperReasonStopLoss => _v('paperReasonStopLoss');
  String get paperReasonTakeProfit => _v('paperReasonTakeProfit');
  String get paperReasonReset => _v('paperReasonReset');
  String get paperTicketTitle => _v('paperTicketTitle');
  String paperCurrentPrice(String price) => _f('paperCurrentPrice', {'price': price});
  String get paperNoLivePrice => _v('paperNoLivePrice');
  String get paperLots => _v('paperLots');
  String get paperLotsLess => _v('paperLotsLess');
  String get paperLotsMore => _v('paperLotsMore');
  String paperLotsRules({required String min, required String step, required String max}) => _f('paperLotsRules', {'min': min, 'step': step, 'max': max});
  String get paperPrice => _v('paperPrice');
  String get paperStopLoss => _v('paperStopLoss');
  String get paperTakeProfit => _v('paperTakeProfit');
  String get paperStopLossOptional => _v('paperStopLossOptional');
  String get paperTakeProfitOptional => _v('paperTakeProfitOptional');
  String get paperRuleLimitBuy => _v('paperRuleLimitBuy');
  String get paperRuleLimitSell => _v('paperRuleLimitSell');
  String get paperRuleStopBuy => _v('paperRuleStopBuy');
  String get paperRuleStopSell => _v('paperRuleStopSell');
  String paperMarginPreview({required String margin, required String free}) => _f('paperMarginPreview', {'margin': margin, 'free': free});
  String get paperReview => _v('paperReview');
  String get paperConfirmTitle => _v('paperConfirmTitle');
  String get paperConfirmVirtual => _v('paperConfirmVirtual');
  String get paperInstrument => _v('paperInstrument');
  String get paperOrder => _v('paperOrder');
  String get paperApproxEntry => _v('paperApproxEntry');
  String get paperMarginRequired => _v('paperMarginRequired');
  String get paperMarketFillNote => _v('paperMarketFillNote');
  String get paperConfirmBuy => _v('paperConfirmBuy');
  String get paperConfirmSell => _v('paperConfirmSell');
  String get paperEdit => _v('paperEdit');
  String get paperNone => _v('paperNone');
  String get paperOrderFilled => _v('paperOrderFilled');
  String get paperOrderPlaced => _v('paperOrderPlaced');
  String get paperEntry => _v('paperEntry');
  String get paperCurrent => _v('paperCurrent');
  String get paperExit => _v('paperExit');
  String get paperResult => _v('paperResult');
  String get paperCost => _v('paperCost');
  String get paperClosedBy => _v('paperClosedBy');
  String get paperMargin => _v('paperMargin');
  String get paperOpenedAt => _v('paperOpenedAt');
  String get paperClosedAt => _v('paperClosedAt');
  String get paperPlacedAt => _v('paperPlacedAt');
  String get paperEditLevels => _v('paperEditLevels');
  String get paperLevelsHint => _v('paperLevelsHint');
  String get paperSaveLevels => _v('paperSaveLevels');
  String get paperLevelsSaved => _v('paperLevelsSaved');
  String get paperClosePosition => _v('paperClosePosition');
  String get paperCloseTitle => _v('paperCloseTitle');
  String get paperCloseBody => _v('paperCloseBody');
  String get paperClosed => _v('paperClosed');
  String get paperStatus => _v('paperStatus');
  String get paperRejectReason => _v('paperRejectReason');
  String get paperFillPrice => _v('paperFillPrice');
  String get paperPendingHint => _v('paperPendingHint');
  String get paperCancelOrder => _v('paperCancelOrder');
  String get paperCancelTitle => _v('paperCancelTitle');
  String get paperCancelBody => _v('paperCancelBody');
  String get paperCancelled => _v('paperCancelled');
  String get paperSettings => _v('paperSettings');
  String get paperLeverage => _v('paperLeverage');
  String get paperLeverageHint => _v('paperLeverageHint');
  String get paperLeverageLocked => _v('paperLeverageLocked');
  String get paperLeverageSaved => _v('paperLeverageSaved');
  String get paperResetSection => _v('paperResetSection');
  String get paperResetHint => _v('paperResetHint');
  String get paperStartBalance => _v('paperStartBalance');
  String get paperStartBalanceHelp => _v('paperStartBalanceHelp');
  String get paperReset => _v('paperReset');
  String get paperResetTitle => _v('paperResetTitle');
  String get paperResetBody => _v('paperResetBody');
  String get paperResetDone => _v('paperResetDone');
  String get paperErrBalanceRange => _v('paperErrBalanceRange');
  String get paperErrLotsMissing => _v('paperErrLotsMissing');
  String paperErrLotsRange({required String min, required String max}) => _f('paperErrLotsRange', {'min': min, 'max': max});
  String paperErrLotsStep(String step) => _f('paperErrLotsStep', {'step': step});
  String get paperErrPriceMissing => _v('paperErrPriceMissing');
  String get paperErrNoLivePrice => _v('paperErrNoLivePrice');
  String get paperErrStopBelow => _v('paperErrStopBelow');
  String get paperErrStopAbove => _v('paperErrStopAbove');
  String get paperErrTargetAbove => _v('paperErrTargetAbove');
  String get paperErrTargetBelow => _v('paperErrTargetBelow');
  String get paperErrMarketClosed => _v('paperErrMarketClosed');
  String get paperErrNoPrice => _v('paperErrNoPrice');
  String get paperErrTooManyPositions => _v('paperErrTooManyPositions');
  String get paperErrTooManyOrders => _v('paperErrTooManyOrders');
  String get paperErrInvalidLots => _v('paperErrInvalidLots');
  String get paperErrInvalidPrice => _v('paperErrInvalidPrice');
  String get paperErrInvalidStopLoss => _v('paperErrInvalidStopLoss');
  String get paperErrInvalidTakeProfit => _v('paperErrInvalidTakeProfit');
  String get paperErrInsufficientMargin => _v('paperErrInsufficientMargin');
  String get paperErrNotTradable => _v('paperErrNotTradable');
  String get paperErrNotPending => _v('paperErrNotPending');
  String get paperErrNotOpen => _v('paperErrNotOpen');
  String get paperErrInvalidLeverage => _v('paperErrInvalidLeverage');
  String get paperErrSession => _v('paperErrSession');
  String get paperErrForbidden => _v('paperErrForbidden');
  String get paperErrNotFound => _v('paperErrNotFound');
  String get paperErrConflict => _v('paperErrConflict');
  String get paperErrRejected => _v('paperErrRejected');
  String paperEntryAt(String price) => _f('paperEntryAt', {'price': price});
  String paperNowAt(String price) => _f('paperNowAt', {'price': price});
  String paperSlAt(String price) => _f('paperSlAt', {'price': price});
  String paperTpAt(String price) => _f('paperTpAt', {'price': price});
  String paperAtPrice(String price) => _f('paperAtPrice', {'price': price});
  String paperEntryExit({required String entry, required String exit}) => _f('paperEntryExit', {'entry': entry, 'exit': exit});
  String paperOpenPnlSpoken(String value) => _f('paperOpenPnlSpoken', {'value': value});
  String paperResultSpoken(String value) => _f('paperResultSpoken', {'value': value});


  // MOBILE-TRIAD
  String get triadTitle => _v('triadTitle');
  String get triadLinkTitle => _v('triadLinkTitle');
  String get triadLinkHint => _v('triadLinkHint');
  String get triadOpenHint => _v('triadOpenHint');
  String get triadLive => _v('triadLive');
  String triadOpenCount(String count) => _f('triadOpenCount', {'count': count});
  String triadStaleSince(String time) => _f('triadStaleSince', {'time': time});
  String get triadWaiting => _v('triadWaiting');
  String get triadOff => _v('triadOff');
  String get triadStatusUnknown => _v('triadStatusUnknown');
  String get triadTabOpen => _v('triadTabOpen');
  String get triadTabClosed => _v('triadTabClosed');
  String get triadSourceDemo => _v('triadSourceDemo');
  String get triadSourcePaper => _v('triadSourcePaper');
  String get triadSourceAll => _v('triadSourceAll');
  String get triadSourceTitle => _v('triadSourceTitle');
  String get triadSourceDemoHelp => _v('triadSourceDemoHelp');
  String get triadSourcePaperHelp => _v('triadSourcePaperHelp');
  String get triadSourceAllHelp => _v('triadSourceAllHelp');
  String get triadSummaryTitle => _v('triadSummaryTitle');
  String get triadTrades => _v('triadTrades');
  String get triadWinsLosses => _v('triadWinsLosses');
  String get triadTotalR => _v('triadTotalR');
  String get triadMeanR => _v('triadMeanR');
  String get triadProfitDemo => _v('triadProfitDemo');
  String get triadNoValue => _v('triadNoValue');
  String get triadStateSignalled => _v('triadStateSignalled');
  String get triadStateOpen => _v('triadStateOpen');
  String get triadStateExpired => _v('triadStateExpired');
  String get triadStateClosed => _v('triadStateClosed');
  String get triadStateSkipped => _v('triadStateSkipped');
  String get triadEntry => _v('triadEntry');
  String get triadSignalPrice => _v('triadSignalPrice');
  String get triadStop => _v('triadStop');
  String get triadTarget => _v('triadTarget');
  String get triadNoTargetNote => _v('triadNoTargetNote');
  String triadTimeLeft(String time) => _f('triadTimeLeft', {'time': time});
  String get triadUnderMinute => _v('triadUnderMinute');
  String get triadTimeStopPassed => _v('triadTimeStopPassed');
  String triadSignalAt(String time) => _f('triadSignalAt', {'time': time});
  String triadClosedAtLine(String time) => _f('triadClosedAtLine', {'time': time});
  String get triadExitStop => _v('triadExitStop');
  String get triadExitTarget => _v('triadExitTarget');
  String get triadExitTime => _v('triadExitTime');
  String get triadExitEa => _v('triadExitEa');
  String get triadExitManual => _v('triadExitManual');
  String get triadExitStopOut => _v('triadExitStopOut');
  String get triadRUnknown => _v('triadRUnknown');
  String get triadRLabel => _v('triadRLabel');
  String get triadSetupTitle => _v('triadSetupTitle');
  String get triadSetupOpenHint => _v('triadSetupOpenHint');
  String get triadLevels => _v('triadLevels');
  String get triadTimeline => _v('triadTimeline');
  String get triadSignalLabel => _v('triadSignalLabel');
  String get triadOpenedLabel => _v('triadOpenedLabel');
  String get triadClosedLabel => _v('triadClosedLabel');
  String get triadTimeStopLabel => _v('triadTimeStopLabel');
  String get triadResult => _v('triadResult');
  String get triadExitPrice => _v('triadExitPrice');
  String get triadExitReason => _v('triadExitReason');
  String get triadSize => _v('triadSize');
  String get triadCosts => _v('triadCosts');
  String get triadPaperResult => _v('triadPaperResult');
  String get triadSkippedReason => _v('triadSkippedReason');
  String triadBrainSpoken(String name) => _f('triadBrainSpoken', {'name': name});
  String get triadAdvisory => _v('triadAdvisory');
  String get triadNoteDemo => _v('triadNoteDemo');
  String get triadNotePaper => _v('triadNotePaper');
  String get triadOpenEmptyTitle => _v('triadOpenEmptyTitle');
  String get triadOpenEmptyBody => _v('triadOpenEmptyBody');
  String get triadClosedEmptyTitle => _v('triadClosedEmptyTitle');
  String get triadClosedEmptyBody => _v('triadClosedEmptyBody');
  String get triadOffTitle => _v('triadOffTitle');
  String get triadOffBody => _v('triadOffBody');
  String get triadLoadError => _v('triadLoadError');
  String get triadOfflineBody => _v('triadOfflineBody');
  String get triadErrSession => _v('triadErrSession');
  String get triadForbiddenTitle => _v('triadForbiddenTitle');
  String get triadForbiddenBody => _v('triadForbiddenBody');
  String get triadNotFoundTitle => _v('triadNotFoundTitle');
  String get triadNotFoundBody => _v('triadNotFoundBody');
  String get triadErrConflict => _v('triadErrConflict');
  String get triadErrInvalid => _v('triadErrInvalid');
  String get triadMoreFailed => _v('triadMoreFailed');
  String get triadLoadingMore => _v('triadLoadingMore');
  String get triadRefreshOffline => _v('triadRefreshOffline');
  String get triadRefreshFailed => _v('triadRefreshFailed');
  // MOBILE-VOLATILITY
  String get volTitle => _v('volTitle');
  String volHomeAbout(String amount) => _f('volHomeAbout', {'amount': amount});
  String volBandLine({required String low, required String high}) => _f('volBandLine', {'low': low, 'high': high});
  String volBandSpoken({required String low, required String high, required String mid}) => _f('volBandSpoken', {'low': low, 'high': high, 'mid': mid});
  String volPctOfPrice(String pct) => _f('volPctOfPrice', {'pct': pct});
  String volPendingBeforeWindow(String time) => _f('volPendingBeforeWindow', {'time': time});
  String volPendingWeekend({required String day, required String time}) => _f('volPendingWeekend', {'day': day, 'time': time});
  String get volPendingNotReceived => _v('volPendingNotReceived');
  String get volFixedForDay => _v('volFixedForDay');
  String volWindowLine({required String start, required String end}) => _f('volWindowLine', {'start': start, 'end': end});
  String volLevelSpoken(String level) => _f('volLevelSpoken', {'level': level});
  String get volLower => _v('volLower');
  String get volTypical => _v('volTypical');
  String get volUpper => _v('volUpper');
  String get volBandExplain => _v('volBandExplain');
  String get volRangeNote => _v('volRangeNote');
  String get volCostRegime => _v('volCostRegime');
  String get volNewsTitle => _v('volNewsTitle');
  String get volNewsTop => _v('volNewsTop');
  String get volNewsEmpty => _v('volNewsEmpty');
  String get volHistoryTitle => _v('volHistoryTitle');
  String get volHistoryEmpty => _v('volHistoryEmpty');
  String get volChartTitle => _v('volChartTitle');
  String volChartSpoken({required String first, required String last, required String count}) => _f('volChartSpoken', {'first': first, 'last': last, 'count': count});
  String get volEstimateNote => _v('volEstimateNote');
  String volCalculatedAt(String time) => _f('volCalculatedAt', {'time': time});
  String get volHomeError => _v('volHomeError');
  String get volHomeOffline => _v('volHomeOffline');
  String get volHomeUnavailable => _v('volHomeUnavailable');
  String get volUnavailableTitle => _v('volUnavailableTitle');
  String get volUnavailableBody => _v('volUnavailableBody');
  String get volOfflineNoCache => _v('volOfflineNoCache');
  String get volLoadError => _v('volLoadError');
  String get volErrSession => _v('volErrSession');
  String get volErrForbidden => _v('volErrForbidden');
  String get volNotFoundTitle => _v('volNotFoundTitle');
  String get volNotFoundBody => _v('volNotFoundBody');
  String get volErrConflict => _v('volErrConflict');
  String get volErrInvalid => _v('volErrInvalid');
  String get volMoreFailed => _v('volMoreFailed');
  String get volLoadingMore => _v('volLoadingMore');
  String get volRefreshOffline => _v('volRefreshOffline');
  String get volRefreshFailed => _v('volRefreshFailed');
  String get volOpenHint => _v('volOpenHint');
  String get volNoValue => _v('volNoValue');
  String get volHowToRead => _v('volHowToRead');
  String volWindowNextDay({required String start, required String end}) => _f('volWindowNextDay', {'start': start, 'end': end});
  String get volTypicalExplain => _v('volTypicalExplain');
  String get volLevelExplain => _v('volLevelExplain');
  String get volFixedExplain => _v('volFixedExplain');
  String get volHowMade => _v('volHowMade');
  String get volChartHint => _v('volChartHint');

  // MOBILE-PRE-RELEASE
  String get preRelTitle => _v('preRelTitle');
  String preRelWhen({required String event, required String time}) => _f('preRelWhen', {'event': event, 'time': time});
  String preRelRange({required String low, required String high, required String mid}) => _f('preRelRange', {'low': low, 'high': high, 'mid': mid});
  String get preRelNoDirection => _v('preRelNoDirection');
  String get preRelProvisional => _v('preRelProvisional');
  String preRelTogether(String events) => _f('preRelTogether', {'events': events});
  String get preRelRangeExplain => _v('preRelRangeExplain');
  String get preRelBandExplain => _v('preRelBandExplain');
  String get preRelDirectionExplain => _v('preRelDirectionExplain');
  String get preRelProvisionalExplain => _v('preRelProvisionalExplain');
  String get preRelServerLabel => _v('preRelServerLabel');

  // MOBILE-AI-TRADES
  String get aiTrTitle => _v('aiTrTitle');
  String get aiTrOpenHint => _v('aiTrOpenHint');
  String get aiTrProfileHint => _v('aiTrProfileHint');
  String get aiTrIntro => _v('aiTrIntro');
  String get aiTrTake => _v('aiTrTake');
  String get aiTrTakeHint => _v('aiTrTakeHint');
  String get aiTrTakenTitle => _v('aiTrTakenTitle');
  String get aiTrTakenFinal => _v('aiTrTakenFinal');
  String get aiTrUndoHint => _v('aiTrUndoHint');
  String get aiTrLots => _v('aiTrLots');
  String get aiTrYourEntry => _v('aiTrYourEntry');
  String get aiTrSheetIntro => _v('aiTrSheetIntro');
  String aiTrLotsHelper(String lots) => _f('aiTrLotsHelper', {'lots': lots});
  String get aiTrEntryLabel => _v('aiTrEntryLabel');
  String aiTrEntryHelper(String price) => _f('aiTrEntryHelper', {'price': price});
  String get aiTrLotsInvalid => _v('aiTrLotsInvalid');
  String get aiTrEntryInvalid => _v('aiTrEntryInvalid');
  String get aiTrSave => _v('aiTrSave');
  String get aiTrJournalNote => _v('aiTrJournalNote');
  String get aiTrSaved => _v('aiTrSaved');
  String get aiTrAlreadySaved => _v('aiTrAlreadySaved');
  String get aiTrRemoved => _v('aiTrRemoved');
  String get aiTrWasNotSaved => _v('aiTrWasNotSaved');
  String get aiTrErrOffline => _v('aiTrErrOffline');
  String get aiTrErrTakeConflict => _v('aiTrErrTakeConflict');
  String get aiTrErrUndoConflict => _v('aiTrErrUndoConflict');
  String get aiTrErrNotFound => _v('aiTrErrNotFound');
  String get aiTrErrSession => _v('aiTrErrSession');
  String get aiTrErrForbidden => _v('aiTrErrForbidden');
  String get aiTrErrInvalid => _v('aiTrErrInvalid');
  String get aiTrErrConflict => _v('aiTrErrConflict');
  String get aiTrErrAction => _v('aiTrErrAction');
  String get aiTrUnavailableTitle => _v('aiTrUnavailableTitle');
  String get aiTrUnavailableBody => _v('aiTrUnavailableBody');
  String get aiTrOfflineBody => _v('aiTrOfflineBody');
  String get aiTrLoadError => _v('aiTrLoadError');
  String get aiTrMoreError => _v('aiTrMoreError');
  String get aiTrRefreshFailed => _v('aiTrRefreshFailed');
  String get aiTrRefreshOffline => _v('aiTrRefreshOffline');
  String get aiTrEmptyTitle => _v('aiTrEmptyTitle');
  String get aiTrEmptyBody => _v('aiTrEmptyBody');
  String get aiTrSummaryTitle => _v('aiTrSummaryTitle');
  String get aiTrStatTrades => _v('aiTrStatTrades');
  String get aiTrStatWins => _v('aiTrStatWins');
  String get aiTrStatLosses => _v('aiTrStatLosses');
  String get aiTrStatTotalR => _v('aiTrStatTotalR');
  String aiTrSpokenTrades(String count) => _f('aiTrSpokenTrades', {'count': count});
  String aiTrSpokenWins(String count) => _f('aiTrSpokenWins', {'count': count});
  String aiTrSpokenLosses(String count) => _f('aiTrSpokenLosses', {'count': count});
  String aiTrSpokenTotalR(String value) => _f('aiTrSpokenTotalR', {'value': value});
  String aiTrSummaryLoaded({required String count, required String total}) => _f('aiTrSummaryLoaded', {'count': count, 'total': total});
  String get aiTrSummaryAll => _v('aiTrSummaryAll');
  String get aiTrSummaryClosedOnly => _v('aiTrSummaryClosedOnly');
  String aiTrTakenAt(String time) => _f('aiTrTakenAt', {'time': time});
  String get aiTrPnl => _v('aiTrPnl');
  String get aiTrResultPending => _v('aiTrResultPending');
  String get aiTrNoResult => _v('aiTrNoResult');
  String get aiTrRowSpoken => _v('aiTrRowSpoken');
  // MOBILE-07: تفعيل الاستراتيجيات + إشاراتها + خطط الصفقات
  String get ssLiveTitle => _v('ssLiveTitle');
  String get ssActivateIntro => _v('ssActivateIntro');
  String get ssActivate => _v('ssActivate');
  String get ssStatusActive => _v('ssStatusActive');
  String get ssStatusPaused => _v('ssStatusPaused');
  String get ssReceiveSwitch => _v('ssReceiveSwitch');
  String get ssPausedHelp => _v('ssPausedHelp');
  String get ssNotifySwitch => _v('ssNotifySwitch');
  String get ssNotifyHelp => _v('ssNotifyHelp');
  String get ssMyActive => _v('ssMyActive');
  String get ssMySignals => _v('ssMySignals');
  String get ssOpenActiveHint => _v('ssOpenActiveHint');
  String get ssOpenSignalsHint => _v('ssOpenSignalsHint');
  String get ssSheetTitle => _v('ssSheetTitle');
  String ssSheetStrategy(String name) => _f('ssSheetStrategy', {'name': name});
  String get ssSheetName => _v('ssSheetName');
  String get ssSheetNameHelp => _v('ssSheetNameHelp');
  String get ssSheetNotify => _v('ssSheetNotify');
  String get ssSheetConfirm => _v('ssSheetConfirm');
  String get ssSheetNote => _v('ssSheetNote');
  String get ssSheetOffline => _v('ssSheetOffline');
  String get ssActivated => _v('ssActivated');
  String get ssErrDuplicate => _v('ssErrDuplicate');
  String get ssErrLimit => _v('ssErrLimit');
  String get ssErrInvalid => _v('ssErrInvalid');
  String get ssErrOffline => _v('ssErrOffline');
  String get ssErrSession => _v('ssErrSession');
  String get ssErrForbidden => _v('ssErrForbidden');
  String get ssErrNotFound => _v('ssErrNotFound');
  String get ssErrAction => _v('ssErrAction');
  String get ssUnavailableTitle => _v('ssUnavailableTitle');
  String get ssUnavailableBody => _v('ssUnavailableBody');
  String get ssActiveLoadError => _v('ssActiveLoadError');
  String get ssSignalsLoadError => _v('ssSignalsLoadError');
  String get ssOfflineBody => _v('ssOfflineBody');
  String get ssActiveEmptyTitle => _v('ssActiveEmptyTitle');
  String get ssActiveEmptyBody => _v('ssActiveEmptyBody');
  String get ssSignalsEmptyTitle => _v('ssSignalsEmptyTitle');
  String get ssSignalsEmptyBody => _v('ssSignalsEmptyBody');
  String get ssRename => _v('ssRename');
  String get ssDelete => _v('ssDelete');
  String get ssMoreOptions => _v('ssMoreOptions');
  String get ssRenameHelp => _v('ssRenameHelp');
  String get ssNameTooLong => _v('ssNameTooLong');
  String get ssDeleted => _v('ssDeleted');
  String get ssRestored => _v('ssRestored');
  String get ssRestoreFailed => _v('ssRestoreFailed');
  String get ssPausedDone => _v('ssPausedDone');
  String get ssResumedDone => _v('ssResumedDone');
  String get ssRefreshFailed => _v('ssRefreshFailed');
  String get ssRefreshOffline => _v('ssRefreshOffline');
  String get ssMoreError => _v('ssMoreError');
  String get ssShowMore => _v('ssShowMore');
  String get ssSignalsIntro => _v('ssSignalsIntro');
  String get ssPlanTitle => _v('ssPlanTitle');
  String get ssNoPlan => _v('ssNoPlan');
  String get ssPlansFailed => _v('ssPlansFailed');
  String ssTargetN(String n) => _f('ssTargetN', {'n': n});
  String get ssLots => _v('ssLots');
  String get ssQuantity => _v('ssQuantity');
  String get ssRisk => _v('ssRisk');
  String ssRiskPct(String pct) => _f('ssRiskPct', {'pct': pct});
  String get ssPrice => _v('ssPrice');
  String ssSizedFor(String amount) => _f('ssSizedFor', {'amount': amount});
  String get ssInvalidStop => _v('ssInvalidStop');
  String get ssInvalidStopSide => _v('ssInvalidStopSide');
  String get ssInvalidAtr => _v('ssInvalidAtr');
  String get ssInvalidEquity => _v('ssInvalidEquity');
  String get ssInvalidMinSize => _v('ssInvalidMinSize');
  String get ssInvalidOther => _v('ssInvalidOther');
  String get ssNotFromLink => _v('ssNotFromLink');
  String get ssFromNotification => _v('ssFromNotification');

  // MOBILE-08: Recommendations
  String get recoTitle => _v('recoTitle');
  String recoSeeAll(String count) => _f('recoSeeAll', {'count': count});
  String get recoIntro => _v('recoIntro');
  String get recoNoneTitle => _v('recoNoneTitle');
  String get recoNoneHintFollowOff => _v('recoNoneHintFollowOff');
  String get recoNoneHintFollowOn => _v('recoNoneHintFollowOn');
  String get recoNoneHintGeneric => _v('recoNoneHintGeneric');
  String get recoNoneOpen => _v('recoNoneOpen');
  String get recoRetry => _v('recoRetry');
  String recoEmptyFollowOff(String follow, String tab) => _f('recoEmptyFollowOff', {'follow': follow, 'tab': tab});
  String get recoEmptyFollowOn => _v('recoEmptyFollowOn');
  String recoEmptyNoStrategy(String activate) => _f('recoEmptyNoStrategy', {'activate': activate});
  String get recoSourceStrategy => _v('recoSourceStrategy');
  String get recoScore => _v('recoScore');
  String recoScoreSpoken(String value) => _f('recoScoreSpoken', {'value': value});
  String recoTrack(String won, String total, String pct) => _f('recoTrack', {'won': won, 'total': total, 'pct': pct});
  String get recoTrackNone => _v('recoTrackNone');
  String get recoReasonsTitle => _v('recoReasonsTitle');
  String recoReasonTrack(String won, String total, String pct, String lower) => _f('recoReasonTrack', {'won': won, 'total': total, 'pct': pct, 'lower': lower});
  String recoReasonPrior(String n, String min) => _f('recoReasonPrior', {'n': n, 'min': min});
  String get recoReasonFresh => _v('recoReasonFresh');
  String recoReasonAge(String bars, String factor) => _f('recoReasonAge', {'bars': bars, 'factor': factor});
  String recoReasonRisk(String bonus) => _f('recoReasonRisk', {'bonus': bonus});
  String get recoReasonRiskNone => _v('recoReasonRiskNone');
  String get recoNoPlanStored => _v('recoNoPlanStored');
  String get recoNotSized => _v('recoNotSized');
  String get recoSizeNow => _v('recoSizeNow');
  String get recoSizeFailed => _v('recoSizeFailed');
  String get recoSizeNeedsLimits => _v('recoSizeNeedsLimits');
  String get recoSetLimits => _v('recoSetLimits');
  String get recoOpenSignal => _v('recoOpenSignal');
  String get recoLoadError => _v('recoLoadError');
  String get recoUnavailableTitle => _v('recoUnavailableTitle');
  String get recoErrForbidden => _v('recoErrForbidden');
  String get recoErrNotFound => _v('recoErrNotFound');
  String get recoErrInvalid => _v('recoErrInvalid');
  String get recoFitTitle => _v('recoFitTitle');
  String get recoFitIntro => _v('recoFitIntro');
  String get recoFitInsufficient => _v('recoFitInsufficient');
  String get recoFitActive => _v('recoFitActive');
  String recoFitBacktest(String ret) => _f('recoFitBacktest', {'ret': ret});
  String recoFitRank(String n) => _f('recoFitRank', {'n': n});
  String get recoFitEmpty => _v('recoFitEmpty');
  String get recoFitLoadError => _v('recoFitLoadError');
  String get recoFitOpen => _v('recoFitOpen');
  String get recoFromForYou => _v('recoFromForYou');
  String get recoSignalNotInList => _v('recoSignalNotInList');


  // ── فحص توصية (signal detector) ─────────────────────────
  String get sdToolTitle => _v('sdToolTitle');
  String get sdToolHint => _v('sdToolHint');
  String get sdOpenHint => _v('sdOpenHint');
  String get sdTitle => _v('sdTitle');
  String get sdIntro => _v('sdIntro');
  String get sdMethodNote => _v('sdMethodNote');
  String get sdFieldLabel => _v('sdFieldLabel');
  String get sdFieldNote => _v('sdFieldNote');
  String sdCounter(String count, String max) => _f('sdCounter', {'count': count, 'max': max});
  String sdCounterSpoken(String count, String max) => _f('sdCounterSpoken', {'count': count, 'max': max});
  String sdTooLong(String max) => _f('sdTooLong', {'max': max});
  String get sdPaste => _v('sdPaste');
  String get sdPasteEmpty => _v('sdPasteEmpty');
  String get sdExamples => _v('sdExamples');
  String get sdExamplesBody => _v('sdExamplesBody');
  String get sdExPro => _v('sdExPro');
  String get sdExSlTrap => _v('sdExSlTrap');
  String get sdExNoStop => _v('sdExNoStop');
  String get sdExVipAd => _v('sdExVipAd');
  String sdExProText(String entry, String sl, String tp1, String tp2) => _f('sdExProText', {'entry': entry, 'sl': sl, 'tp1': tp1, 'tp2': tp2});
  String sdExSlTrapText(String entry, String tp, String sl) => _f('sdExSlTrapText', {'entry': entry, 'tp': tp, 'sl': sl});
  String sdExNoStopText(String entry, String tp1, String tp2) => _f('sdExNoStopText', {'entry': entry, 'tp1': tp1, 'tp2': tp2});
  String get sdExVipAdText => _v('sdExVipAdText');
  String get sdCheck => _v('sdCheck');
  String get sdChecking => _v('sdChecking');
  String sdLivePrice(String price) => _f('sdLivePrice', {'price': price});
  String sdStaleRule(String usd) => _f('sdStaleRule', {'usd': usd});
  String sdQuotaLeft(String remaining, String limit) => _f('sdQuotaLeft', {'remaining': remaining, 'limit': limit});
  String sdQuotaNone(String reset) => _f('sdQuotaNone', {'reset': reset});
  String get sdOfflineLine => _v('sdOfflineLine');
  String get sdRecentTitle => _v('sdRecentTitle');
  String get sdRecentNote => _v('sdRecentNote');
  String sdRecentSpoken(String verdict, String score, String time, String preview) => _f('sdRecentSpoken', {'verdict': verdict, 'score': score, 'time': time, 'preview': preview});
  String get sdRulesTitle => _v('sdRulesTitle');
  String get sdRulesMeta => _v('sdRulesMeta');
  String get sdRuleCol => _v('sdRuleCol');
  String get sdPointsCol => _v('sdPointsCol');
  String get sdRuleMissingStop => _v('sdRuleMissingStop');
  String get sdRuleInverted => _v('sdRuleInverted');
  String get sdRuleRrTrap => _v('sdRuleRrTrap');
  String sdRuleWideStop(String points) => _f('sdRuleWideStop', {'points': points});
  String sdRuleStale(String usd) => _f('sdRuleStale', {'usd': usd});
  String sdRuleHype(String max) => _f('sdRuleHype', {'max': max});
  String get sdRuleAd => _v('sdRuleAd');
  String sdRulesBands(String pro, String high, String below) => _f('sdRulesBands', {'pro': pro, 'high': high, 'below': below});
  String get sdResultTitle => _v('sdResultTitle');
  String get sdScore => _v('sdScore');
  String sdScoreSpoken(String score, String verdict) => _f('sdScoreSpoken', {'score': score, 'verdict': verdict});
  String get sdVerdictPro => _v('sdVerdictPro');
  String get sdVerdictHighRisk => _v('sdVerdictHighRisk');
  String get sdVerdictTrap => _v('sdVerdictTrap');
  String get sdLivePill => _v('sdLivePill');
  String get sdRrTitle => _v('sdRrTitle');
  String get sdRisk => _v('sdRisk');
  String get sdReward => _v('sdReward');
  String get sdSl => _v('sdSl');
  String get sdTp1 => _v('sdTp1');
  String get sdRatio => _v('sdRatio');
  String get sdDeviation => _v('sdDeviation');
  String sdPoints(String n) => _f('sdPoints', {'n': n});
  String get sdNa => _v('sdNa');
  String get sdFlagsTitle => _v('sdFlagsTitle');
  String get sdNoFlags => _v('sdNoFlags');
  String get sdSevCritical => _v('sdSevCritical');
  String get sdSevHigh => _v('sdSevHigh');
  String get sdSevWarning => _v('sdSevWarning');
  String get sdSevInfo => _v('sdSevInfo');
  String sdPenaltySpoken(String points) => _f('sdPenaltySpoken', {'points': points});
  String get sdExplanation => _v('sdExplanation');
  String get sdReadByModel => _v('sdReadByModel');
  String sdReadByModelNamed(String model) => _f('sdReadByModelNamed', {'model': model});
  String get sdRulesOnly => _v('sdRulesOnly');
  String sdPriceSource(String source) => _f('sdPriceSource', {'source': source});
  String get sdSourceMarket => _v('sdSourceMarket');
  String sdSourceMarketAt(String time) => _f('sdSourceMarketAt', {'time': time});
  String get sdSourceRequest => _v('sdSourceRequest');
  String get sdSourceNone => _v('sdSourceNone');
  String get sdDisclaimer => _v('sdDisclaimer');
  String get sdExtracted => _v('sdExtracted');
  String get sdInstrument => _v('sdInstrument');
  String get sdDirection => _v('sdDirection');
  String get sdEntry => _v('sdEntry');
  String get sdStopLoss => _v('sdStopLoss');
  String get sdTargets => _v('sdTargets');
  String get sdHype => _v('sdHype');
  String get sdOnlyAd => _v('sdOnlyAd');
  String get sdYes => _v('sdYes');
  String get sdNo => _v('sdNo');
  String get sdOpenTrailing => _v('sdOpenTrailing');
  String get sdDirBuy => _v('sdDirBuy');
  String get sdDirSell => _v('sdDirSell');
  String get sdDirUnknown => _v('sdDirUnknown');
  String sdEntryZone(String low, String high) => _f('sdEntryZone', {'low': low, 'high': high});
  String sdPointScale(String usd, String points, String pips) => _f('sdPointScale', {'usd': usd, 'points': points, 'pips': pips});
  String get sdNotFoundTitle => _v('sdNotFoundTitle');
  String get sdNotFoundBody => _v('sdNotFoundBody');
  String get sdErrOffline => _v('sdErrOffline');
  String get sdErrTimeout => _v('sdErrTimeout');
  String get sdErrInvalidText => _v('sdErrInvalidText');
  String get sdErrInvalid => _v('sdErrInvalid');
  String get sdErrSession => _v('sdErrSession');
  String get sdErrForbidden => _v('sdErrForbidden');
  String get sdErrNotFound => _v('sdErrNotFound');
  String get sdErrConflict => _v('sdErrConflict');
  String get sdErrRateLimited => _v('sdErrRateLimited');
  String sdErrRateLimitedIn(String seconds) => _f('sdErrRateLimitedIn', {'seconds': seconds});
  String get sdErrBusy => _v('sdErrBusy');
  String get sdErrServer => _v('sdErrServer');
  String get sdErrGeneric => _v('sdErrGeneric');

  String get communityStrategies => _v('communityStrategies');
  String get communityEntryBody => _v('communityEntryBody');
  String get communityIntro => _v('communityIntro');
  String get communityCopy => _v('communityCopy');
  String get communityCopying => _v('communityCopying');
  String get communityCopied => _v('communityCopied');
  String get communityOpen => _v('communityOpen');
  String get communityLimitReached => _v('communityLimitReached');
  String communityAuthor(String name) => _f('communityAuthor', {'name': name});
  String communityComposite(String count) => _f('communityComposite', {'count': count});
  String get communityRulesUnavailable => _v('communityRulesUnavailable');
  String get communityEmptyTitle => _v('communityEmptyTitle');
  String get communityEmptyBody => _v('communityEmptyBody');
  String get communityLoadError => _v('communityLoadError');
  String get communityLoadMoreError => _v('communityLoadMoreError');
  String get communityOffline => _v('communityOffline');
  String get communityUnavailableTitle => _v('communityUnavailableTitle');
  String get communityUnavailableBody => _v('communityUnavailableBody');
  String get communityGone => _v('communityGone');
  String get communityCopyNeedsConnection => _v('communityCopyNeedsConnection');
  String communityUpdated(String time) => _f('communityUpdated', {'time': time});
  String get ruleValidating => _v('ruleValidating');
  String get ruleServerUnreachable => _v('ruleServerUnreachable');
  String get ruleServerInvalid => _v('ruleServerInvalid');
  String get ruleShareCommunity => _v('ruleShareCommunity');
  String get ruleShareCommunityNote => _v('ruleShareCommunityNote');
  String get ruleShareFailed => _v('ruleShareFailed');
  String get apiKeys => _v('apiKeys');
  String get apiKeysEntrySubtitle => _v('apiKeysEntrySubtitle');
  String get apiKeysIntro => _v('apiKeysIntro');
  String get apiKeysCreate => _v('apiKeysCreate');
  String get apiKeysEmptyTitle => _v('apiKeysEmptyTitle');
  String get apiKeysEmptyBody => _v('apiKeysEmptyBody');
  String get apiKeysLoadError => _v('apiKeysLoadError');
  String get apiKeysOffline => _v('apiKeysOffline');
  String get apiKeysUnavailableTitle => _v('apiKeysUnavailableTitle');
  String get apiKeysUnavailableBody => _v('apiKeysUnavailableBody');
  String get apiKeyPrefix => _v('apiKeyPrefix');
  String apiKeyLastUsed(String time) => _f('apiKeyLastUsed', {'time': time});
  String get apiKeyNeverUsed => _v('apiKeyNeverUsed');
  String apiKeyExpires(String date) => _f('apiKeyExpires', {'date': date});
  String get apiKeyNoExpiry => _v('apiKeyNoExpiry');
  String get apiKeyExpired => _v('apiKeyExpired');
  String get apiKeyRevoked => _v('apiKeyRevoked');
  String get apiKeyActive => _v('apiKeyActive');
  String get apiKeyMore => _v('apiKeyMore');
  String get apiKeyRename => _v('apiKeyRename');
  String get apiKeyRevoke => _v('apiKeyRevoke');
  String get apiKeyUsage => _v('apiKeyUsage');
  String get apiKeyRenameTitle => _v('apiKeyRenameTitle');
  String get apiKeyRenamed => _v('apiKeyRenamed');
  String get apiKeyRevokeBody => _v('apiKeyRevokeBody');
  String get apiKeyKeep => _v('apiKeyKeep');
  String get apiKeyRevokedDone => _v('apiKeyRevokedDone');
  String get apiKeyName => _v('apiKeyName');
  String get apiKeyNameHelp => _v('apiKeyNameHelp');
  String get apiKeyNameRequired => _v('apiKeyNameRequired');
  String get apiKeyScopesTitle => _v('apiKeyScopesTitle');
  String get apiKeyScopesRequired => _v('apiKeyScopesRequired');
  String get apiKeyScopeAdminOnly => _v('apiKeyScopeAdminOnly');
  String get apiKeyScopesError => _v('apiKeyScopesError');
  String get apiKeyExpiry => _v('apiKeyExpiry');
  String apiKeyExpiryDays(String days) => _f('apiKeyExpiryDays', {'days': days});
  String get apiKeyExpiryNever => _v('apiKeyExpiryNever');
  String get apiKeyCreateTitle => _v('apiKeyCreateTitle');
  String apiKeyLimitReached(String limit) => _f('apiKeyLimitReached', {'limit': limit});
  String get apiKeyNeedsConnection => _v('apiKeyNeedsConnection');
  String get apiKeySecretTitle => _v('apiKeySecretTitle');
  String get apiKeySecretWarning => _v('apiKeySecretWarning');
  String get apiKeySecretCopy => _v('apiKeySecretCopy');
  String get apiKeySecretCopied => _v('apiKeySecretCopied');
  String get apiKeySecretDone => _v('apiKeySecretDone');
  String get apiKeyUsageTitle => _v('apiKeyUsageTitle');
  String get apiKeyUsageIntro => _v('apiKeyUsageIntro');
  String get apiKeyUsageRequests => _v('apiKeyUsageRequests');
  String get apiKeyUsageRejected => _v('apiKeyUsageRejected');
  String get apiKeyUsageEmpty => _v('apiKeyUsageEmpty');
  String get apiKeyUsageError => _v('apiKeyUsageError');
  String apiKeyUsageDay(String date, String requests, String rejected) => _f('apiKeyUsageDay', {'date': date, 'requests': requests, 'rejected': rejected});
  String get apiKeyNotFound => _v('apiKeyNotFound');
  String get apiKeyAlreadyRevoked => _v('apiKeyAlreadyRevoked');
  String get apiKeyForbidden => _v('apiKeyForbidden');
  String get apiScopeMarketRead => _v('apiScopeMarketRead');
  String get apiScopeIndicatorsRead => _v('apiScopeIndicatorsRead');
  String get apiScopeStrategiesRead => _v('apiScopeStrategiesRead');
  String get apiScopeSignalsRead => _v('apiScopeSignalsRead');
  String get apiScopeStream => _v('apiScopeStream');
  String get apiScopeBacktestsRead => _v('apiScopeBacktestsRead');
  String get apiScopeNewsRead => _v('apiScopeNewsRead');
  String get apiScopeNewsWrite => _v('apiScopeNewsWrite');
  String get apiScopeTriadWrite => _v('apiScopeTriadWrite');
  String get apiScopeApexWrite => _v('apiScopeApexWrite');
  String get apiScopeOther => _v('apiScopeOther');

  String get apiKeyUsageRejectedShort => _v('apiKeyUsageRejectedShort');

  /// MOBILE-TRADER-REPORT: نص مفتاح من محرّك تقرير المتداول (`tr.<مجموعة>.<مفتاح>`)
  /// مع متغيّراته؛ null = مفتاح مش معروف (المتّصل بيعرض نص عام، ولا مرة المفتاح).
  String? engineText(String key, [Map<String, String> args = const {}]) {
    final text = _values[locale.languageCode]?[key] ?? _values['en']![key];
    if (text == null) return null;
    var result = text;
    args.forEach((k, v) => result = result.replaceAll('{$k}', v));
    return result;
  }

  /// للاختبارات: كل المفاتيح بلغة (تطابق الإنجليزي والعربي)
  @visibleForTesting
  static Set<String> keysFor(String languageCode) => _values[languageCode]?.keys.toSet() ?? const {};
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
