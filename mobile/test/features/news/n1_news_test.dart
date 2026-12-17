// N1: الأخبار حقيقية دايمًا (المحاكاة انحذفت من lib/)، لغة الأخبار مع الرجوع
// للإنجليزي، قارئ المقال جوّا التطبيق (webview_flutter ورا interface: هون
// صفحة وهمية بس)، وأداء القائمة. خادم وهمي (FakeApiAdapter) و launcher وهمي،
// ولا مرة الشبكة أو المنصة.

import 'dart:async';
import 'dart:io';

import 'package:dio/dio.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:go_router/go_router.dart';
import 'package:shared_preferences/shared_preferences.dart';

import 'package:trading_app/app/router/app_routes.dart';
import 'package:trading_app/core/data/network_status.dart';
import 'package:trading_app/core/database/app_database_holder.dart';
import 'package:trading_app/core/database/database_providers.dart';
import 'package:trading_app/core/links/external_link_launcher.dart';
import 'package:trading_app/core/network/api_config.dart';
import 'package:trading_app/core/network/api_providers.dart';
import 'package:trading_app/core/storage/preferences_provider.dart';
import 'package:trading_app/features/auth/auth_state.dart';
import 'package:trading_app/features/community/views/community_screen.dart';
import 'package:trading_app/features/markets/data/market_providers.dart';
import 'package:trading_app/features/news/data/caching_news_repository.dart';
import 'package:trading_app/features/news/data/news_repository.dart';
import 'package:trading_app/features/news/view_models/news_view_models.dart';
import 'package:trading_app/features/news/views/article_reader_screen.dart';
import 'package:trading_app/features/news/views/news_detail_screen.dart';
import 'package:trading_app/features/news/widgets/news_card.dart';
import 'package:trading_app/features/news/widgets/news_section.dart';
import 'package:trading_app/features/news/widgets/reader_web_page.dart';
import 'package:trading_app/l10n/app_localizations.dart';
import 'package:trading_app/models/user_model.dart';
import 'package:trading_app/providers/locale_provider.dart';

import '../../helpers/fake_api.dart';
import '../../helpers/fake_reader_web_page.dart';
import '../../helpers/test_app.dart';

const _url = 'https://www.fxstreet.com/news/gold-holds-near-record-202612101200?utm=app#top';

Map<String, Object?> _article(String id, {String language = 'en', String? title, String url = _url}) => {
      'id': id,
      'source': {'key': 'fxstreet_rss', 'name': 'FXStreet'},
      'url': url,
      'title': title ?? 'Story $id',
      'summary': 'Summary $id.',
      'language': language,
      'published_at': kTestNow.subtract(const Duration(hours: 1)).toIso8601String(),
      'sentiment': {'label': 'positive', 'score': 0.6},
      'instruments': [
        {'symbol': 'XAU/USD'},
      ],
      'comments_count': 0,
    };

/// خادم أخبار بالذاكرة، الأخبار حسب `language`
final class _Server {
  _Server({Map<String, List<Map<String, Object?>>>? byLanguage})
      : byLanguage = byLanguage ?? {'en': [for (var i = 1; i <= 3; i++) _article('e$i')]} {
    adapter = FakeApiAdapter(_handle);
  }

  Map<String, List<Map<String, Object?>>> byLanguage;
  late final FakeApiAdapter adapter;
  final connectivity = FakeConnectivitySource();

  /// `/news` بيستنّى هالـ gate (طلب "بالطريق")
  Completer<void>? listGate;

  /// `/news/sentiment` بيستنّى هالـ gate، أو بيفشل
  Completer<void>? moodGate;
  bool moodFails = false;

  List<RequestOptions> get lists => adapter.to('/news');

  List<String> get languages => [for (final r in lists) '${r.queryParameters['language']}'];

  Future<FakeReply> _handle(RequestOptions o) async {
    final path = o.uri.path.replaceFirst('/api/v1', '');
    if (path == '/news') {
      await listGate?.future;
      final all = byLanguage['${o.queryParameters['language']}'] ?? const <Map<String, Object?>>[];
      final limit = int.tryParse('${o.queryParameters['limit'] ?? 30}') ?? 30;
      final offset = int.tryParse('${o.queryParameters['offset'] ?? 0}') ?? 0;
      return FakeReply(200, {
        'items': all.skip(offset).take(limit).toList(),
        'total': all.length,
        'limit': limit,
        'offset': offset,
      });
    }
    if (path == '/news/sentiment') {
      await moodGate?.future;
      if (moodFails) return const FakeReply(500, {'detail': 'boom'});
      return const FakeReply(200, {
        'overall': {'positive': 2, 'neutral': 0, 'negative': 0, 'mean_score': 0.4},
      });
    }
    final one = RegExp(r'^/news/([^/]+)$').firstMatch(path);
    if (one != null) {
      for (final list in byLanguage.values) {
        for (final a in list) {
          if (a['id'] == one.group(1)) return FakeReply(200, a);
        }
      }
      return const FakeReply(404, {'detail': 'Article not found'});
    }
    if (path.endsWith('/comments')) return const FakeReply(200, {'items': [], 'total': 0, 'limit': 50, 'offset': 0});
    return const FakeReply(404, {'detail': 'Not found'});
  }
}

final class _Launcher implements ExternalLinkLauncher {
  final opened = <Uri>[];

  @override
  Future<bool> openExternal(Uri uri) async {
    opened.add(uri);
    return true;
  }
}

/// الأخبار على الخادم الوهمي (المصدر الحقيقي + الكاش الحقيقي، بدون `news` بـ
/// USE_REAL_API: الأخبار حقيقية دايمًا)
List<Override> _overrides(_Server server, {int pageSize = 30, _Launcher? launcher, FakeReaderPages? pages}) => [
      apiConfigProvider.overrideWithValue(const ApiConfig(baseUrl: kTestApiBaseUrl)),
      apiClientProvider.overrideWithValue(fakeApiClient(server.adapter)),
      newsSourceRepositoryProvider.overrideWith((ref) => ApiNewsRepository(ref.watch(apiClientProvider), pageSize: pageSize)),
      newsRepositoryProvider.overrideWith(createNewsRepository),
      marketCacheClockProvider.overrideWithValue(() => kTestNow),
      connectivityOverride(server.connectivity),
      externalLinkLauncherProvider.overrideWithValue(launcher ?? _Launcher()),
      readerWebPageFactoryProvider.overrideWithValue((pages ?? FakeReaderPages()).create),
    ];

Future<ProviderContainer> _container(_Server server, {String locale = 'en', int pageSize = 30, AppDatabaseHolder? db}) async {
  SharedPreferences.setMockInitialValues({});
  FlutterSecureStorage.setMockInitialValues({'app_locale': locale});
  final prefs = await SharedPreferences.getInstance();
  final holder = db ?? AppDatabaseHolder.memory();
  if (db == null) addTearDown(holder.close);
  final c = ProviderContainer(overrides: [
    sharedPreferencesProvider.overrideWithValue(prefs),
    authStateProvider.overrideWithValue(const SignedIn(UserModel(id: 'u1', email: 'trader@example.com'))),
    appDatabaseProvider.overrideWithValue(holder),
    ..._overrides(server, pageSize: pageSize),
  ]);
  addTearDown(c.dispose);
  // teardowns run last-first: pending cache writes finish before dispose / close
  addTearDown(() => (c.read(newsRepositoryProvider) as CachingNewsRepository).flushWrites());
  // لغة الواجهة (قبل أول قراءة للأخبار)
  await c.read(localeProvider.notifier).setLocale(Locale(locale));
  expect(c.read(localeProvider).languageCode, locale);
  return c;
}

Future<void> _pump(
  WidgetTester tester,
  _Server server, {
  String locale = 'en',
  double height = 1400,
  int pageSize = 30,
  _Launcher? launcher,
  FakeReaderPages? pages,
  String? initialRoute,
}) async {
  usePhoneSize(tester, height: height);
  await tester.pumpWidget(await testScope(
    initialRoute == null ? const TestApp(home: CommunityScreen()) : TestApp(initialRoute: initialRoute),
    locale: locale,
    overrides: _overrides(server, pageSize: pageSize, launcher: launcher, pages: pages),
  ));
  await tester.pumpAndSettle();
}

/// القارئ من صفحة الخبر ("Open original"). ما في pumpAndSettle وهو عم
/// يحمّل: شريط التقدّم (بدون نسبة) بيتحرّك لحد ما المهلة تخلص
Future<void> _openReader(WidgetTester tester, {String locale = 'en'}) async {
  final l10n = AppLocalizations(Locale(locale));
  await scrollTo(tester, find.text(l10n.newsOpenOriginal));
  await tester.tap(find.text(l10n.newsOpenOriginal));
  await tester.pump();
  await tester.pump(const Duration(milliseconds: 600));
}

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  group('news is always real (simulated news deleted)', () {
    test('the real repository, with no flag at all (G1: USE_REAL_API is gone)', () async {
      final c = ProviderContainer(overrides: [
        apiConfigProvider.overrideWithValue(const ApiConfig(baseUrl: kTestApiBaseUrl)),
      ]);
      addTearDown(c.dispose);
      expect(c.read(newsSourceRepositoryProvider), isA<ApiNewsRepository>());
    });

    test('nothing in lib/ references SimulatedNewsRepository or a simulated news path', () {
      final hits = <String>[];
      for (final file in Directory('lib').listSync(recursive: true).whereType<File>()) {
        if (!file.path.endsWith('.dart')) continue;
        final text = file.readAsStringSync();
        for (final needle in ['SimulatedNewsRepository', 'newsFedTitle', 'commentText1']) {
          if (text.contains(needle)) hits.add('${file.path}: $needle');
        }
        final newsFile = file.path.replaceAll(r'\', '/').contains('features/news/');
        if (newsFile && RegExp(r'simulatedSourceKey|isSimulated|SourceKind\.demo').hasMatch(text)) {
          hits.add('${file.path}: simulated news path');
        }
      }
      expect(hits, isEmpty);
    });
  });

  group('language: UI language, English fallback', () {
    test('Arabic UI with Arabic items → Arabic, one request', () async {
      final server = _Server(byLanguage: {
        'ar': [_article('a1', language: 'ar', title: 'الذهب يستقر')],
        'en': [_article('e1')],
      });
      final c = await _container(server, locale: 'ar');
      final feed = await c.read(newsViewModelProvider.future);
      expect(feed.language, 'ar');
      expect([for (final a in feed.articles) a.title], ['الذهب يستقر']);
      expect(server.languages, ['ar']);
    });

    test('Arabic UI with an empty Arabic page → one English request, English items', () async {
      final server = _Server();
      final c = await _container(server, locale: 'ar');
      final feed = await c.read(newsViewModelProvider.future);
      expect(feed.language, 'en');
      expect([for (final a in feed.articles) a.id], ['e1', 'e2', 'e3']);
      expect(server.languages, ['ar', 'en']);
    });

    test('English UI → one request', () async {
      final server = _Server();
      final c = await _container(server);
      await c.read(newsViewModelProvider.future);
      expect(server.languages, ['en']);
    });

    test('paging continues in the served language; refresh retries the UI language', () async {
      final server = _Server(byLanguage: {'en': [for (var i = 1; i <= 5; i++) _article('e$i')]});
      final c = await _container(server, locale: 'ar', pageSize: 2);
      await c.read(newsViewModelProvider.future);
      await c.read(newsViewModelProvider.notifier).loadMore();
      expect(server.languages, ['ar', 'en', 'en']);
      expect(server.lists.last.queryParameters['offset'], 2);
      expect(c.read(newsViewModelProvider).requireValue.articles, hasLength(4));

      // السحب للتحديث: لغة الواجهة من جديد (والعربي صار فيه أخبار)
      server.byLanguage = {...server.byLanguage, 'ar': [_article('a1', language: 'ar')]};
      await c.read(newsViewModelProvider.notifier).refresh();
      final feed = c.read(newsViewModelProvider).requireValue;
      expect(server.languages.skip(3), ['ar']);
      expect(feed.language, 'ar');
      expect([for (final a in feed.articles) a.id], ['a1']);
    });

    test('cache key = served language; offline after a fallback shows the cached English', () async {
      final db = AppDatabaseHolder.memory();
      addTearDown(db.close);
      final server = _Server();
      final c = await _container(server, locale: 'ar', db: db);
      await c.read(newsViewModelProvider.future);
      final repo = c.read(newsRepositoryProvider) as CachingNewsRepository;
      await repo.flushWrites();
      expect(await NewsCache(db).count('real:en'), 3);
      expect(await NewsCache(db).count('real:ar'), 0, reason: 'the empty Arabic page holds nothing');

      server.connectivity.emit(NetworkStatus.offline);
      await Future<void>.delayed(Duration.zero);
      final before = server.adapter.requests.length;
      c.invalidate(newsViewModelProvider);
      final offline = await c.read(newsViewModelProvider.future);
      expect(offline.language, 'en');
      expect([for (final a in offline.articles) a.id], ['e1', 'e2', 'e3']);
      expect(server.adapter.requests.length, before, reason: 'offline: no request');
      expect(repo.savedAt[CachingNewsRepository.articlesKey('en')], kTestNow);
    });

    testWidgets('Arabic UI offline with only English saved: the English stories show', (tester) async {
      final server = _Server();
      await _pump(tester, server, locale: 'ar');
      expect(find.text('Story e1'), findsOneWidget);
      final container = ProviderScope.containerOf(tester.element(find.byType(NewsSection)));
      await (container.read(newsRepositoryProvider) as CachingNewsRepository).flushWrites();
      server.connectivity.emit(NetworkStatus.offline);
      await tester.pumpAndSettle();
      container.invalidate(newsViewModelProvider);
      await tester.pumpAndSettle();
      expect(find.text('Story e1'), findsOneWidget);
      expect(tester.takeException(), isNull);
    });
  });

  group('reader (our own, webview_flutter behind an interface)', () {
    test('only http/https navigation; every other scheme is blocked', () {
      expect(readerAllowsUrl(_url), isTrue);
      expect(readerAllowsUrl('http://example.com/a'), isTrue);
      for (final bad in [
        'intent://scan/#Intent;scheme=zxing;end',
        'tel:+123',
        'file:///etc/hosts',
        'javascript:alert(1)',
        'mailto:a@b.c',
        'market://details?id=x',
        'data:text/html,hi',
        'about:blank',
        'https://',
      ]) {
        expect(readerAllowsUrl(bad), isFalse, reason: bad);
      }
    });

    testWidgets('opens from the article with the exact server URL; the header back closes it', (tester) async {
      final pages = FakeReaderPages();
      final launcher = _Launcher();
      await _pump(tester, _Server(), pages: pages, launcher: launcher, initialRoute: AppRoutes.newsDetail('e1'));
      await _openReader(tester);
      expect(find.byType(ArticleReaderScreen), findsOneWidget);
      expect(pages.single.loads.single.toString(), _url);
      expect(find.text('Story e1'), findsOneWidget, reason: 'the title in our header');
      expect(find.byType(LinearProgressIndicator), findsOneWidget);
      expect(find.byKey(FakeReaderWebPage.viewKey), findsOneWidget);
      // ولا شريط سفلي (شاشة كاملة على الجذر)
      expect(find.byType(NavigationBar), findsNothing);
      pages.single.progress(60);
      pages.single.finish();
      await tester.pumpAndSettle();
      expect(find.byType(LinearProgressIndicator), findsNothing);

      // "Open in browser" = الرابط كما هو، بالمتصفح الخارجي
      await tester.tap(find.byTooltip('Open in browser'));
      await tester.pumpAndSettle();
      expect(launcher.opened.single.toString(), _url);

      pages.single.tapLink('https://www.fxstreet.com/other');
      await tester.pumpAndSettle();
      await tester.tap(find.byTooltip('Back to the story'));
      await tester.pumpAndSettle();
      expect(find.byType(ArticleReaderScreen), findsNothing);
      expect(find.byType(NewsDetailScreen), findsOneWidget);
      expect(pages.single.backs, 0, reason: 'the header arrow always closes the reader');
    });

    testWidgets('system Back goes back in the page history, then closes the reader', (tester) async {
      final pages = FakeReaderPages();
      await _pump(tester, _Server(), pages: pages, initialRoute: AppRoutes.newsDetail('e1'));
      await _openReader(tester);
      pages.single.finish();
      expect(pages.single.tapLink('https://www.fxstreet.com/next'), isTrue);
      pages.single.finish();
      await tester.pumpAndSettle();

      await tester.binding.handlePopRoute();
      await tester.pumpAndSettle();
      expect(pages.single.backs, 1);
      expect(find.byType(ArticleReaderScreen), findsOneWidget);

      await tester.binding.handlePopRoute();
      await tester.pumpAndSettle();
      expect(find.byType(ArticleReaderScreen), findsNothing);
      expect(find.byType(NewsDetailScreen), findsOneWidget);
    });

    testWidgets('a page that does not finish in 20 s → error state with Try again + Open in browser', (tester) async {
      final pages = FakeReaderPages();
      final launcher = _Launcher();
      await _pump(tester, _Server(), pages: pages, launcher: launcher, initialRoute: AppRoutes.newsDetail('e1'));
      await _openReader(tester);
      await tester.pump(const Duration(seconds: 19));
      expect(find.text('This page didn’t load'), findsNothing);
      await tester.pump(const Duration(seconds: 2));
      expect(find.text('This page didn’t load'), findsOneWidget);
      expect(find.text('Try again'), findsOneWidget);
      expect(find.text('Open in browser'), findsOneWidget);
      expect(find.byType(LinearProgressIndicator), findsNothing);

      await tester.tap(find.text('Open in browser'));
      await tester.pumpAndSettle();
      expect(launcher.opened.single.toString(), _url);

      await tester.tap(find.text('Try again'));
      await tester.pump();
      await tester.pump();
      expect(pages.single.loads, hasLength(2));
      expect(pages.single.loads.last.toString(), _url);
      expect(find.text('This page didn’t load'), findsNothing);
      pages.single.finish();
      await tester.pumpAndSettle();
      expect(find.text('This page didn’t load'), findsNothing);
    });

    testWidgets('a slow page that finishes after the timeout clears the error', (tester) async {
      final pages = FakeReaderPages();
      await _pump(tester, _Server(), pages: pages, initialRoute: AppRoutes.newsDetail('e1'));
      await _openReader(tester);
      await tester.pump(ArticleReaderScreen.loadTimeout + const Duration(seconds: 1));
      expect(find.text('This page didn’t load'), findsOneWidget);
      pages.single.finish();
      await tester.pump();
      expect(find.text('This page didn’t load'), findsNothing);
    });

    testWidgets('a main-frame failure → the error state (never a blank page); it stays when the page "finishes"',
        (tester) async {
      final pages = FakeReaderPages();
      await _pump(tester, _Server(), pages: pages, initialRoute: AppRoutes.newsDetail('e1'));
      await _openReader(tester);
      pages.single.failMainFrame();
      pages.single.finish(); // Android بيبعت onPageFinished بعد الخطأ
      await tester.pumpAndSettle();
      expect(find.text('This page didn’t load'), findsOneWidget);
      expect(find.text('Try again'), findsOneWidget);
      expect(find.text('Open in browser'), findsOneWidget);
      expect(tester.takeException(), isNull);
    });

    testWidgets('a non-http(s) link inside the page is blocked', (tester) async {
      final pages = FakeReaderPages();
      await _pump(tester, _Server(), pages: pages, initialRoute: AppRoutes.newsDetail('e1'));
      await _openReader(tester);
      pages.single.finish();
      for (final url in ['intent://x#Intent;end', 'tel:123', 'file:///sdcard/a', 'javascript:alert(1)']) {
        expect(pages.single.tapLink(url), isFalse, reason: url);
      }
      expect(pages.single.history, [_url]);
    });

    testWidgets('offline: Open original shows the offline message; a reader opened offline loads nothing until online',
        (tester) async {
      final pages = FakeReaderPages();
      final server = _Server();
      await _pump(tester, server, pages: pages, initialRoute: AppRoutes.newsDetail('e1'));
      server.connectivity.emit(NetworkStatus.offline);
      await tester.pumpAndSettle();
      await _openReader(tester);
      expect(find.text('You’re offline. Check your connection and try again.'), findsOneWidget);
      expect(find.byType(ArticleReaderScreen), findsNothing);

      // القارئ مفتوح بدون اتصال (رابط مباشر): الرسالة، وما في صفحة
      GoRouter.of(tester.element(find.byType(NewsDetailScreen))).push(AppRoutes.newsReader('e1'));
      await tester.pumpAndSettle();
      expect(find.byType(ArticleReaderScreen), findsOneWidget);
      expect(find.text('You’re offline'), findsOneWidget);
      expect(pages.pages, isEmpty);
      server.connectivity.emit(NetworkStatus.online);
      await tester.pumpAndSettle();
      expect(pages.single.loads.single.toString(), _url);
    });

    testWidgets('a double tap on Open original opens one reader', (tester) async {
      final pages = FakeReaderPages();
      await _pump(tester, _Server(), pages: pages, initialRoute: AppRoutes.newsDetail('e1'));
      await scrollTo(tester, find.text('Open original'));
      await tester.tap(find.text('Open original'));
      await tester.tap(find.text('Open original'), warnIfMissed: false);
      await tester.pumpAndSettle();
      expect(find.byType(ArticleReaderScreen), findsOneWidget);
      expect(pages.pages, hasLength(1));
      await tester.binding.handlePopRoute();
      await tester.pumpAndSettle();
      expect(find.byType(NewsDetailScreen), findsOneWidget);
    });

    for (final locale in ['en', 'ar']) {
      testWidgets('header at text scale 2.0 ($locale): the title wraps, 48 dp targets, labels, RTL', (tester) async {
        useLargeText(tester);
        final longTitle = locale == 'en'
            ? 'Gold holds near its record high as traders wait for the Federal Reserve decision and US jobs data'
            : 'الذهب يستقر قرب أعلى مستوى قياسي بينما ينتظر المتداولون قرار الاحتياطي الفيدرالي وبيانات الوظائف';
        final server = _Server(byLanguage: {
          locale: [_article('e1', language: locale, title: longTitle)],
        });
        await _pump(tester, server, locale: locale, height: 812, initialRoute: AppRoutes.newsDetail('e1'));
        await _openReader(tester, locale: locale);
        final l10n = AppLocalizations(Locale(locale));
        expect(tester.takeException(), isNull);
        final title = tester.widget<Text>(find.descendant(of: find.byType(ArticleReaderScreen), matching: find.text(longTitle)));
        expect(title.maxLines, isNull);
        expect(title.overflow, isNull);
        expect(tester.getSize(find.text(longTitle)).height, greaterThan(40), reason: 'wraps onto several lines');
        for (final tip in [l10n.readerBack, l10n.readerOpenInBrowser]) {
          final button = find.byTooltip(tip);
          expect(button, findsOneWidget);
          expect(tester.getSize(button).width, greaterThanOrEqualTo(48));
          expect(tester.getSize(button).height, greaterThanOrEqualTo(48));
        }
        expect(Directionality.of(tester.element(find.byType(ArticleReaderScreen))),
            locale == 'ar' ? TextDirection.rtl : TextDirection.ltr);
        if (locale == 'ar') {
          // السهم بأول الصف (يمين بالعربي)
          final back = tester.getCenter(find.byTooltip(l10n.readerBack));
          final open = tester.getCenter(find.byTooltip(l10n.readerOpenInBrowser));
          expect(back.dx, greaterThan(open.dx));
        }
        // حالة الخطأ بالخط الكبير بدون overflow
        await tester.pump(ArticleReaderScreen.loadTimeout);
        await tester.pumpAndSettle();
        expect(find.text(l10n.readerErrorTitle), findsOneWidget);
        expect(find.text(l10n.tryAgain), findsOneWidget);
        expect(tester.takeException(), isNull);
      });
    }
  });

  group('performance', () {
    testWidgets('the news list builds lazily (only visible cards are built)', (tester) async {
      final server = _Server(byLanguage: {'en': [for (var i = 1; i <= 30; i++) _article('e$i')]});
      await _pump(tester, server, height: 812);
      final built = find.byType(NewsCard, skipOffstage: false).evaluate().length;
      expect(built, greaterThan(0));
      expect(built, lessThan(30));
      expect(tester.widget<ListView>(find.byType(ListView).first).childrenDelegate, isA<SliverChildBuilderDelegate>());
    });

    testWidgets('"Show more news": a double tap requests the next page once', (tester) async {
      final server = _Server(byLanguage: {'en': [for (var i = 1; i <= 5; i++) _article('e$i')]});
      await _pump(tester, server, pageSize: 2);
      server.listGate = Completer<void>();
      await scrollTo(tester, find.text('Show more news'));
      final button = tester.getCenter(find.text('Show more news'));
      await tester.tapAt(button);
      await tester.pump();
      await tester.tapAt(button); // الزر عم يحمّل: الضغطة التانية ما بتعمل شي
      await tester.pump();
      server.listGate!.complete();
      await tester.pumpAndSettle();
      expect([for (final r in server.lists) r.queryParameters['offset']], [0, 2]);
      expect(find.byType(NewsCard), findsNWidgets(4));
    });

    test('no duplicate in-flight page requests', () async {
      final server = _Server(byLanguage: {'en': [for (var i = 1; i <= 5; i++) _article('e$i')]});
      final c = await _container(server, pageSize: 2);
      await c.read(newsViewModelProvider.future);
      server.listGate = Completer<void>();
      final vm = c.read(newsViewModelProvider.notifier);
      final first = vm.loadMore();
      final second = vm.loadMore();
      await Future<void>.delayed(Duration.zero);
      server.listGate!.complete();
      await Future.wait([first, second]);
      expect(server.lists, hasLength(2));
      expect(c.read(newsViewModelProvider).requireValue.articles, hasLength(4));
    });

    testWidgets('the list does not wait for the mood', (tester) async {
      final server = _Server()..moodGate = Completer<void>();
      await _pump(tester, server);
      expect(find.byType(NewsCard), findsNWidgets(3));
      expect(find.byType(MoodLine), findsNothing);
      server.moodGate!.complete();
      await tester.pumpAndSettle();
      expect(find.byType(MoodLine), findsOneWidget);
    });

    testWidgets('a mood error only hides the mood line (the list stays)', (tester) async {
      final failing = _Server()..moodFails = true;
      await _pump(tester, failing);
      expect(find.byType(NewsCard), findsNWidgets(3));
      expect(find.byType(MoodLine), findsNothing);
      expect(find.text(AppLocalizations(const Locale('en')).newsLoadError), findsNothing);
    });
  });
}
