// فلتر مصادر الأخبار: قراءة `GET /news/sources` (المفعّلة بس)، `GET /news?source=`،
// الكاش ما بيحفظ القائمة المفلترة، والشرائح (كل المصادر + مصدر لكل مصدر)،
// الاختيار بالذاكرة للجلسة، العربي والخط الكبير.

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';

import 'package:trading_app/core/database/app_database_holder.dart';
import 'package:trading_app/core/network/api_exception.dart';
import 'package:trading_app/core/theme/theme_mode_provider.dart';
import 'package:trading_app/features/community/views/community_screen.dart';
import 'package:trading_app/features/news/data/caching_news_repository.dart';
import 'package:trading_app/features/news/data/news_repository.dart';
import 'package:trading_app/features/news/models/news_models.dart';
import 'package:trading_app/features/news/view_models/news_view_models.dart';
import 'package:trading_app/features/news/widgets/news_card.dart';
import 'package:trading_app/features/news/widgets/news_section.dart';

import '../../helpers/fake_api.dart';
import '../../helpers/fake_news_repository.dart';
import '../../helpers/test_app.dart';

Map<String, Object?> _source(String key, String name, {bool active = true}) => {
      'id': '00000000-0000-0000-0000-00000000000${key.length}',
      'key': key,
      'name': name,
      'kind': 'rss',
      'url': null,
      'language': 'en',
      'is_active': active,
      'fetch_interval_minutes': 15,
      'last_fetched_at': null,
      'last_error': null,
      'articles': 3,
    };

Future<FakeNewsRepository> _pump(
  WidgetTester tester, {
  String locale = 'en',
  String theme = 'light',
  FakeNewsRepository? repo,
}) async {
  final fake = repo ?? FakeNewsRepository(clock: () => kTestNow);
  usePhoneSize(tester, height: 1400);
  await tester.pumpWidget(await testScope(
    const TestApp(home: CommunityScreen()),
    locale: locale,
    prefs: {themeModeStorageKey: theme},
    overrides: [newsRepositoryProvider.overrideWith((ref) => fake)],
  ));
  await tester.pumpAndSettle();
  return fake;
}

Future<void> _tapChip(WidgetTester tester, Finder chip) async {
  await tester.ensureVisible(chip);
  await tester.pumpAndSettle();
  await tester.tap(chip);
  await tester.pumpAndSettle();
}

void main() {
  group('parsing', () {
    test('enabled sources only, server names as-is, no blanks or duplicate keys', () {
      final parsed = parseNewsSources([
        _source('kitco', 'Kitco News'),
        _source('fxstreet', 'FXStreet', active: false),
        {'key': '', 'name': 'Blank', 'is_active': true},
        {'key': 'noname', 'is_active': true},
        _source('kitco', 'Kitco again'),
        _source('forexlive', 'ForexLive'),
        'not an object',
      ]);
      expect(parsed, const [
        NewsSourceOption(key: 'kitco', name: 'Kitco News'),
        NewsSourceOption(key: 'forexlive', name: 'ForexLive'),
      ]);
    });

    test('a body that is not a list is a format error', () {
      expect(() => parseNewsSources({'items': []}), throwsFormatException);
    });
  });

  group('API repository', () {
    test('GET /news/sources; a filtered page sends source=<key>; All sends none', () async {
      final adapter = FakeApiAdapter((o) {
        if (o.uri.path.endsWith('/news/sources')) {
          return FakeReply(200, [_source('kitco', 'Kitco News'), _source('old', 'Old', active: false)]);
        }
        return const FakeReply(200, {'items': [], 'total': 0, 'limit': 30, 'offset': 0});
      });
      final repo = ApiNewsRepository(fakeApiClient(adapter));
      expect(await repo.sources(), const [NewsSourceOption(key: 'kitco', name: 'Kitco News')]);

      await repo.page(languageCode: 'en', offset: 0, source: 'kitco');
      await repo.page(languageCode: 'en', offset: 0);
      final pages = adapter.to('/news');
      expect(pages.first.uri.queryParameters['source'], 'kitco');
      expect(pages.last.uri.queryParameters.containsKey('source'), isFalse);
    });

    test('a sources body that is not a list → server error; 401 / 503 pass through', () async {
      var reply = const FakeReply(200, {'detail': 'nope'});
      final repo = ApiNewsRepository(fakeApiClient(FakeApiAdapter((_) => reply)));
      await expectLater(
          repo.sources(), throwsA(isA<ApiException>().having((e) => e.kind, 'kind', ApiErrorKind.server)));
      reply = const FakeReply(401, {'detail': 'Not authenticated'});
      await expectLater(
        repo.sources(),
        throwsA(isA<ApiException>().having((e) => e.kind, 'kind', ApiErrorKind.unauthorized)),
      );
      reply = const FakeReply(503, {'detail': 'down'});
      await expectLater(repo.sources(), throwsA(isA<ApiException>().having((e) => e.statusCode, 'status', 503)));
    });

    test('the cache keeps only the all-sources list; a filtered page goes to the server', () async {
      final db = AppDatabaseHolder.memory();
      addTearDown(db.close);
      final cache = NewsCache(db);
      final caching = CachingNewsRepository(
        source: FakeNewsRepository(clock: () => kTestNow),
        cache: cache,
        isOffline: () => false,
        clock: () => kTestNow,
      );
      final filtered = await caching.page(languageCode: 'en', offset: 0, source: 'kitco news');
      expect(filtered.items.map((a) => a.source).toSet(), {'Kitco News'});
      await Future<void>.delayed(Duration.zero);
      expect(await cache.count(caching.cacheLanguage('en')), 0);
      await caching.page(languageCode: 'en', offset: 0);
      await Future<void>.delayed(Duration.zero);
      expect(await cache.count(caching.cacheLanguage('en')), 4);
    });
  });

  group('chips', () {
    testWidgets('All sources + one chip per enabled source; a chip filters the list', (tester) async {
      final fake = await _pump(tester);
      expect(find.text('All sources'), findsOneWidget);
      expect(find.text('ForexLive'), findsWidgets);
      expect(find.byKey(const ValueKey('news-source-kitco news')), findsOneWidget);
      expect(find.byType(NewsCard), findsNWidgets(4));

      await _tapChip(tester, find.byKey(const ValueKey('news-source-kitco news')));
      expect(fake.requestedSources.last, 'kitco news');
      expect(find.byType(NewsCard), findsOneWidget);
      final chip = tester.widget<ChoiceChip>(find.byKey(const ValueKey('news-source-kitco news')));
      expect(chip.selected, isTrue);

      await _tapChip(tester, find.text('All sources'));
      expect(fake.requestedSources.last, isNull);
      expect(find.byType(NewsCard), findsNWidgets(4));
    });

    testWidgets('the choice is kept in memory for the session (not saved on the device)', (tester) async {
      await _pump(tester);
      await _tapChip(tester, find.byKey(const ValueKey('news-source-forexlive')));
      final container = ProviderScope.containerOf(tester.element(find.byType(NewsSection)));
      expect(container.read(newsSourceFilterProvider), 'forexlive');
      expect(find.byType(NewsCard), findsNWidgets(3));
    });

    testWidgets('a source with no news: the calm empty state, chips still there', (tester) async {
      final fake = FakeNewsRepository(clock: () => kTestNow)
        ..sourceOptions = const [
          NewsSourceOption(key: 'forexlive', name: 'ForexLive'),
          NewsSourceOption(key: 'reuters', name: 'Reuters'),
        ];
      await _pump(tester, repo: fake);
      await _tapChip(tester, find.text('Reuters'));
      expect(find.byType(NewsCard), findsNothing);
      expect(find.textContaining('No news from this source'), findsOneWidget);
      expect(find.text('All sources'), findsOneWidget);
    });

    testWidgets('sources failing or fewer than two: no chips, the list stays', (tester) async {
      final fake = FakeNewsRepository(clock: () => kTestNow)..sourcesError = const ApiException(ApiErrorKind.server);
      await _pump(tester, repo: fake);
      expect(find.text('All sources'), findsNothing);
      expect(find.byType(NewsCard), findsNWidgets(4));
    });

    testWidgets('a chosen source that is no longer enabled falls back to All sources', (tester) async {
      final fake = await _pump(tester);
      await _tapChip(tester, find.byKey(const ValueKey('news-source-kitco news')));
      fake.sourceOptions = const [
        NewsSourceOption(key: 'forexlive', name: 'ForexLive'),
        NewsSourceOption(key: 'reuters', name: 'Reuters'),
      ];
      final container = ProviderScope.containerOf(tester.element(find.byType(NewsSection)));
      container.invalidate(newsSourcesProvider);
      await tester.pumpAndSettle();
      expect(container.read(newsSourceFilterProvider), isNull);
      expect(find.byType(NewsCard), findsNWidgets(4));
    });

    for (final theme in ['light', 'dark']) {
      testWidgets('Arabic ($theme): RTL, «كل المصادر», server names as-is', (tester) async {
        await _pump(tester, locale: 'ar', theme: theme);
        expect(find.text('كل المصادر'), findsOneWidget);
        expect(find.byKey(const ValueKey('news-source-kitco news')), findsOneWidget);
        expect(Directionality.of(tester.element(find.text('كل المصادر'))), TextDirection.rtl);
      });
    }

    testWidgets('text scale 2.0: chips scroll sideways, no overflow', (tester) async {
      useLargeText(tester);
      await _pump(tester, locale: 'ar');
      expect(tester.takeException(), isNull);
      expect(find.text('كل المصادر'), findsOneWidget);
    });
  });
}
