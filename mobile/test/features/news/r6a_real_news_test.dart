// R6a-news: الأخبار والتعليقات الحقيقية (`news` flag) - خادم وهمي (FakeApiAdapter)
// و launcher وهمي، ولا مرة الشبكة أو المنصة. الصفحات، صفحة الخبر، النبرة
// (null / قيمة ما منعرفها)، المزاج، أدوات الكاتالوج بس، "Open original"،
// التعليقات (رد، تعديل، حذف مأجّل + Undo، أخطاء والمسودة بتضل)، تعليقات
// المنشورات متل قبل، فصل الكاش، الشارات، الخط الكبير والعربي.

import 'dart:async';

import 'package:dio/dio.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:url_launcher/url_launcher.dart' show LaunchMode;

import 'package:trading_app/app/router/app_routes.dart';
import 'package:trading_app/core/data/app_lifecycle.dart';
import 'package:trading_app/core/data/json.dart';
import 'package:trading_app/core/data/network_status.dart';
import 'package:trading_app/core/database/app_database_holder.dart';
import 'package:trading_app/core/database/cache_support.dart';
import 'package:trading_app/core/database/database_providers.dart';
import 'package:trading_app/core/links/external_link_launcher.dart';
import 'package:trading_app/core/network/api_config.dart';
import 'package:trading_app/core/network/api_exception.dart';
import 'package:trading_app/core/network/api_providers.dart';
import 'package:trading_app/core/storage/preferences_provider.dart';
import 'package:trading_app/core/widgets/source_tag.dart';
import 'package:trading_app/features/comments/comment_error_text.dart';
import 'package:trading_app/features/comments/models/comment.dart';
import 'package:trading_app/features/comments/view_models/comments_view_model.dart';
import 'package:trading_app/features/community/views/community_screen.dart';
import 'package:trading_app/features/markets/data/market_providers.dart';
import 'package:trading_app/features/home/views/home_screen.dart';
import 'package:trading_app/features/news/data/caching_news_repository.dart';
import 'package:trading_app/features/news/data/news_repository.dart';
import 'package:trading_app/features/news/models/news_models.dart';
import 'package:trading_app/features/news/view_models/news_view_models.dart';
import 'package:trading_app/features/news/views/news_detail_screen.dart';
import 'package:trading_app/features/news/widgets/news_card.dart';
import 'package:trading_app/features/news/widgets/news_section.dart';
import 'package:trading_app/features/news/widgets/reader_web_page.dart';
import 'package:trading_app/features/news/views/article_reader_screen.dart';
import 'package:trading_app/features/auth/auth_state.dart';
import 'package:trading_app/l10n/app_localizations.dart';
import 'package:trading_app/models/user_model.dart';

import '../../helpers/fake_api.dart';
import '../../helpers/fake_reader_web_page.dart';
import '../../helpers/test_app.dart';

const _url = 'https://www.fxstreet.com/news/gold-holds-near-record-202612101200';

Map<String, Object?> _article(
  String id, {
  String? title,
  Object? sentiment = const {'label': 'positive', 'score': 0.61, 'model': 'finbert', 'at': '2026-10-21T13:00:00Z'},
  List<String> symbols = const ['XAU/USD'],
  Object? url = _url,
  String summary = 'Gold holds near its record as traders wait for the Fed.',
  int comments = 2,
  Duration age = const Duration(hours: 1),
}) =>
    {
      'id': id,
      'source': {'key': 'fxstreet_rss', 'name': 'FXStreet'},
      'url': url,
      'title': title ?? 'Story $id',
      'summary': summary,
      'image_url': null,
      'author': null,
      'language': 'en',
      'published_at': kTestNow.subtract(age).toIso8601String(),
      'fetched_at': kTestNow.toIso8601String(),
      'sentiment': sentiment,
      'instruments': [
        for (final s in symbols) {'instrument_id': 'id-$s', 'symbol': s, 'relevance': 1.0},
      ],
      'comments_count': comments,
    };

Map<String, Object?> _comment(
  String id, {
  String body = 'Watching 2,650.',
  String? parent,
  bool own = false,
  String status = 'published',
  String name = 'Sara',
  Duration age = const Duration(minutes: 30),
  bool? canEdit,
  bool? canDelete,
}) =>
    {
      'id': id,
      'article_id': 'a1',
      'parent_id': parent,
      'author': {'id': 'u-$name', 'display_name': name, 'role': 'trader'},
      'body': body,
      'status': status,
      'created_at': kTestNow.subtract(age).toIso8601String(),
      'edited_at': null,
      'is_own': own,
      'can_edit': canEdit ?? own,
      'can_delete': canDelete ?? own,
    };

/// خادم أخبار بالذاكرة (المسارات من docs/api/openapi.json)
final class _NewsServer {
  _NewsServer({List<Map<String, Object?>>? articles, List<Map<String, Object?>>? comments})
      : articles = articles ?? [_article('a1'), _article('a2', sentiment: null, symbols: const ['XAU/USD', 'EUR/USD', 'BTC/USDT'])],
        comments = comments ??
            [
              _comment('c1', body: 'Gold looks strong.'),
              _comment('c2', body: 'Agreed, above 2,640.', parent: 'c1', name: 'Omar', age: const Duration(minutes: 10)),
            ] {
    adapter = FakeApiAdapter(_handle);
  }

  List<Map<String, Object?>> articles;
  List<Map<String, Object?>> comments;
  late final FakeApiAdapter adapter;
  final connectivity = FakeConnectivitySource();

  /// الرد الجاي على POST / PATCH / DELETE (خطأ)
  FakeReply? failNextWrite;

  /// الرد الجاي على `/news` (خطأ)
  FakeReply? failNextList;
  var _next = 1;

  List<RequestOptions> get deletes => [for (final r in adapter.requests) if (r.method == 'DELETE') r];

  FakeReply _page(List<Map<String, Object?>> all, Map<String, dynamic> query, {int defaultLimit = 30}) {
    final limit = int.tryParse('${query['limit'] ?? defaultLimit}') ?? defaultLimit;
    final offset = int.tryParse('${query['offset'] ?? 0}') ?? 0;
    return FakeReply(200, {
      'items': all.skip(offset).take(limit).toList(),
      'total': all.length,
      'limit': limit,
      'offset': offset,
    });
  }

  FutureOr<FakeReply> _handle(RequestOptions o) {
    final path = o.uri.path.replaceFirst('/api/v1', '');
    if (o.method == 'GET' && path == '/news') {
      final fail = failNextList;
      failNextList = null;
      return fail ?? _page(articles, o.queryParameters);
    }
    if (o.method == 'GET' && path == '/news/sentiment') {
      return const FakeReply(200, {
        'window': '24h',
        'since': '2026-10-20T14:05:00Z',
        'overall': {'articles': 3, 'scored': 2, 'positive': 2, 'neutral': 0, 'negative': 0, 'mean_score': 0.4},
        'instruments': [],
      });
    }
    final comments = RegExp(r'^/news/([^/]+)/comments$').firstMatch(path);
    if (comments != null) {
      if (o.method == 'GET') return _page(this.comments, o.queryParameters, defaultLimit: 30);
      final fail = failNextWrite;
      failNextWrite = null;
      if (fail != null) return fail;
      final body = Json.from(o.data)!;
      final row = _comment('new-${_next++}', body: body.string('body')!, parent: body.string('parent_id'), own: true, name: 'Me', age: Duration.zero);
      this.comments = [row, ...this.comments];
      return FakeReply(201, row);
    }
    final one = RegExp(r'^/news/comments/([^/]+)$').firstMatch(path);
    if (one != null) {
      final fail = failNextWrite;
      failNextWrite = null;
      if (fail != null) return fail;
      final id = one.group(1)!;
      if (o.method == 'DELETE') {
        this.comments = [for (final c in this.comments) if (c['id'] != id) c];
        return const FakeReply(204);
      }
      if (o.method == 'PATCH') {
        final index = this.comments.indexWhere((c) => c['id'] == id);
        if (index < 0) return const FakeReply(404, {'detail': 'Comment not found'});
        final row = {...this.comments[index], 'body': Json.from(o.data)!.string('body'), 'edited_at': kTestNow.toIso8601String()};
        this.comments[index] = row;
        return FakeReply(200, row);
      }
    }
    final article = RegExp(r'^/news/([^/]+)$').firstMatch(path);
    if (o.method == 'GET' && article != null) {
      for (final a in articles) {
        if (a['id'] == article.group(1)) return FakeReply(200, a);
      }
      return const FakeReply(404, {'detail': 'Article not found'});
    }
    return const FakeReply(404, {'detail': 'Not found'});
  }
}

final class _FakeLauncher implements ExternalLinkLauncher {
  _FakeLauncher({this.result = true});

  bool result;
  final opened = <Uri>[];

  @override
  Future<bool> openExternal(Uri uri) async {
    opened.add(uri);
    return result;
  }
}

final class _Active extends AppActiveNotifier {
  @override
  bool build() => true;

  void set(bool value) => state = value;
}

/// الأخبار على الخادم الوهمي: المصدر الحقيقي + طبقة الكاش الحقيقية
List<Override> _realOverrides(_NewsServer server, {_FakeLauncher? launcher, FakeReaderPages? pages}) => [
      apiConfigProvider.overrideWithValue(const ApiConfig(baseUrl: kTestApiBaseUrl)),
      apiClientProvider.overrideWithValue(fakeApiClient(server.adapter)),
      newsSourceRepositoryProvider.overrideWith((ref) => ApiNewsRepository(ref.watch(apiClientProvider), pageSize: 2)),
      newsRepositoryProvider.overrideWith(createNewsRepository),
      marketCacheClockProvider.overrideWithValue(() => kTestNow),
      connectivityOverride(server.connectivity),
      externalLinkLauncherProvider.overrideWithValue(launcher ?? _FakeLauncher()),
      readerWebPageFactoryProvider.overrideWithValue((pages ?? FakeReaderPages()).create),
      appActiveProvider.overrideWith(_Active.new),
    ];

Future<void> _pumpNews(
  WidgetTester tester,
  _NewsServer server, {
  String locale = 'en',
  double height = 1400,
  _FakeLauncher? launcher,
  FakeReaderPages? pages,
  String? initialRoute,
}) async {
  usePhoneSize(tester, height: height);
  await tester.pumpWidget(await testScope(
    initialRoute == null ? const TestApp(home: CommunityScreen()) : TestApp(initialRoute: initialRoute),
    locale: locale,
    overrides: _realOverrides(server, launcher: launcher, pages: pages),
  ));
  await tester.pumpAndSettle();
}

Future<void> _openArticle(WidgetTester tester, String title) async {
  await scrollTo(tester, find.text(title));
  await tester.tap(find.text(title));
  await tester.pumpAndSettle();
}

Future<void> _openComments(WidgetTester tester) async {
  await tester.tap(find.byIcon(Icons.mode_comment_outlined).last);
  await tester.pumpAndSettle();
}

Finder get _sheet => find.byType(BottomSheet);
Finder get _field => find.descendant(of: _sheet, matching: find.byType(TextField));

String _fieldText(WidgetTester tester) => tester.widget<TextField>(_field).controller!.text;

ProviderContainer _containerOf(WidgetTester tester) =>
    ProviderScope.containerOf(tester.element(find.byType(Scaffold).first));

Future<ProviderContainer> _container(_NewsServer server, {AppDatabaseHolder? db}) async {
  SharedPreferences.setMockInitialValues({});
  FlutterSecureStorage.setMockInitialValues({'app_locale': 'en'});
  final prefs = await SharedPreferences.getInstance();
  final holder = db ?? AppDatabaseHolder.memory();
  if (db == null) addTearDown(holder.close);
  final c = ProviderContainer(overrides: [
    sharedPreferencesProvider.overrideWithValue(prefs),
    authStateProvider.overrideWithValue(const SignedIn(UserModel(id: 'u1', email: 'trader@example.com'))),
    appDatabaseProvider.overrideWithValue(holder),
    ..._realOverrides(server),
  ]);
  addTearDown(c.dispose);
  return c;
}

const _thread = (target: CommentTarget.article, id: 'a1');

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  group('parsing (Page[ArticleRead])', () {
    test('invalid items dropped (offset still counts them), catalog tags only, sentiment as returned', () {
      final page = parseNewsPage({
        'items': [
          _article('a1', symbols: const ['xau/usd', 'BTC/USDT', 'XAU/USD', 'EUR/USD']),
          {..._article('no-title'), 'title': '  '},
          {..._article('no-date'), 'published_at': null},
          {..._article('no-id'), 'id': null},
          'not a map',
          _article('a2', sentiment: null),
          _article('a3', sentiment: const {'label': 'bullish-ish', 'score': 0.9}),
          {..._article('a4'), 'body': 'An app-built body', 'comments_count': -3},
        ],
        'total': 20,
        'limit': 8,
        'offset': 0,
      }, requestedOffset: 0);
      expect([for (final a in page.items) a.id], ['a1', 'a2', 'a3', 'a4']);
      expect(page.nextOffset, 8, reason: 'dropped items still move the offset');
      expect(page.hasMore, isTrue);
      // G1: the catalog is gold only → a pair the server tags is dropped too
      expect(page.items[0].symbols, ['XAU/USD']);
      expect(page.items[0].sentiment, Sentiment.positive);
      expect(page.items[0].url, _url);
      // null = "Not analysed yet"؛ قيمة ما منعرفها = بدون شارة (ما منخمّن)
      expect((page.items[1].sentiment, page.items[1].analysed), (null, false));
      expect((page.items[2].sentiment, page.items[2].analysed), (null, true));
      // الملخص بس: الخادم ما عندو نص كامل، والتطبيق ما بيبني نص (`body` بيتجاهل)
      expect(page.items[3].summary, 'Gold holds near its record as traders wait for the Fed.');
      expect(page.items[3].commentsCount, 0);
      expect(() => parseNewsPage({'nope': 1}, requestedOffset: 0), throwsFormatException);
    });

    test('mood: unknown or broken payloads never crash', () {
      expect(marketMoodFromJson(const Json({'overall': {'positive': 'x'}})), isNull);
      expect(marketMoodFromJson(const Json({'overall': null})), isNull);
      final mood = marketMoodFromJson(const Json({
        'overall': {'positive': 1, 'neutral': 0, 'negative': 3, 'mean_score': -9},
      }))!;
      expect(mood.meanScore, -1, reason: 'clamped to −1..1');
      expect(mood.leaning, Sentiment.negative);
    });
  });

  group('ApiNewsRepository (routes from openapi.json)', () {
    test('list pages with language + limit + offset (N1), detail, 404 = null, mood 24h (no language)', () async {
      final server = _NewsServer(articles: [for (var i = 1; i <= 3; i++) _article('a$i')]);
      final repo = ApiNewsRepository(fakeApiClient(server.adapter), pageSize: 2);
      final first = await repo.page(languageCode: 'ar', offset: 0);
      expect([for (final a in first.items) a.id], ['a1', 'a2']);
      expect(first.hasMore, isTrue);
      final second = await repo.page(languageCode: 'ar', offset: first.nextOffset);
      expect([for (final a in second.items) a.id], ['a3']);
      expect(second.hasMore, isFalse);
      final list = server.adapter.to('/news');
      expect(list.first.queryParameters, {'language': 'ar', 'limit': 2, 'offset': 0});
      expect(list.last.queryParameters, {'language': 'ar', 'limit': 2, 'offset': 2});

      expect((await repo.article('a2', languageCode: 'en'))!.title, 'Story a2');
      expect(await repo.article('missing', languageCode: 'en'), isNull);

      final mood = await repo.mood();
      expect(mood.positive, 2);
      expect(server.adapter.to('/news/sentiment').single.queryParameters, {'window': '24h'});
    });

    test('a server error on the detail is not "not found"', () async {
      final server = _NewsServer();
      server.adapter.handler = (_) => const FakeReply(500, {'detail': 'boom'});
      final repo = ApiNewsRepository(fakeApiClient(server.adapter));
      await expectLater(repo.article('a1', languageCode: 'en'), throwsA(isA<ApiException>()));
    });

    test('comments: page, post + reply body, PATCH, DELETE (404 ok), no restore route', () async {
      final server = _NewsServer();
      final repo = ApiNewsRepository(fakeApiClient(server.adapter), commentsPageSize: 50);
      final page = await repo.commentsPage('a1', languageCode: 'en', offset: 0);
      expect([for (final c in page.items) c.id], ['c1', 'c2']);
      expect(server.adapter.to('/news/a1/comments').single.queryParameters, {'limit': 50, 'offset': 0});

      final reply = await repo.postComment('a1', '  Same here  ', parentId: 'c1');
      expect(server.adapter.requests.last.data, {'body': 'Same here', 'parent_id': 'c1'});
      expect((reply.parentId, reply.isOwn, reply.canEdit, reply.canDelete), ('c1', true, true, true));
      await repo.postComment('a1', 'Top level');
      expect(server.adapter.requests.last.data, {'body': 'Top level'});

      final edited = await repo.editComment('a1', reply.id, 'Same here, 2,660');
      expect(server.adapter.requests.last.method, 'PATCH');
      expect(server.adapter.requests.last.uri.path, endsWith('/news/comments/${reply.id}'));
      expect((edited.body, edited.edited), ('Same here, 2,660', true));

      await repo.deleteComment('a1', reply.id);
      expect(server.deletes.single.uri.path, endsWith('/news/comments/${reply.id}'));
      server.failNextWrite = const FakeReply(404, {'detail': 'gone'});
      await repo.deleteComment('a1', 'c1');
      server.failNextWrite = const FakeReply(500, {'detail': 'boom'});
      await expectLater(repo.deleteComment('a1', 'c1'), throwsA(isA<ApiException>()));
      expect(() => repo.restoreComment('a1', 'c1'), throwsUnsupportedError);
      expect(repo.supportsRestore, isFalse);
      expect(repo.maxCommentLength, 2000);
    });

    test('comment fields: hidden only for its author, deleted / unknown status dropped', () {
      final page = parseCommentsPage({
        'items': [
          _comment('mine', own: true, status: 'hidden'),
          _comment('theirs', status: 'hidden'),
          _comment('gone', status: 'deleted'),
          _comment('odd', status: 'quarantined'),
          {..._comment('noauthor'), 'author': null},
          _comment('ok', canEdit: false, canDelete: true),
        ],
        'total': 6,
      }, requestedOffset: 0);
      expect([for (final c in page.items) c.id], ['mine', 'ok']);
      expect(page.items.first.hidden, isTrue);
      expect((page.items.last.isOwn, page.items.last.canEdit, page.items.last.canDelete), (false, false, true));
      expect(page.nextOffset, 6);
    });

    test('threads: replies under their parent (oldest first), orphans wait for more pages', () {
      Comment c(String id, int minutesAgo, {String? parent}) =>
          Comment(id: id, author: 'A', body: id, createdAt: kTestNow.subtract(Duration(minutes: minutesAgo)), isOwn: false, parentId: parent);
      final list = [c('r2', 1, parent: 'p1'), c('p2', 2), c('r1', 3, parent: 'p1'), c('p1', 9), c('orphan', 4, parent: 'x')];
      expect([for (final r in threadComments(list, complete: false)) '${r.comment.id}:${r.depth}'], ['p2:0', 'p1:0', 'r1:1', 'r2:1']);
      expect([for (final r in threadComments(list)) r.comment.id], ['p2', 'p1', 'r1', 'r2', 'orphan']);
    });
  });

  group('Open original: URL rule + launcher', () {
    test('only http/https, exactly as sent; empty / malformed / other schemes hidden', () {
      expect(safeHttpUrl(_url).toString(), _url);
      expect(safeHttpUrl('http://example.com/a?b=1#c').toString(), 'http://example.com/a?b=1#c');
      for (final bad in [null, '', '   ', 'ftp://x.com/a', 'javascript:alert(1)', 'mailto:a@b.c', 'https://', 'not a url', 'https://a b.com', '/news/a1', 'data:text/html,hi']) {
        expect(safeHttpUrl(bad), isNull, reason: '$bad');
      }
      NewsArticle a(Object? url) => newsArticleFromJson(Json(_article('a', url: url)))!;
      expect(a(_url).originalUri.toString(), _url);
      expect(a(' $_url ').originalUri.toString(), _url, reason: 'outer spaces only');
      expect(a('ftp://x').originalUri, isNull);
      expect(a(null).originalUri, isNull);
    });

    // N1: بدل "in-app browser view first" (المسار انشال): المتصفح الخارجي بس
    test('Open in browser: external app only, the exact URL; failures and non-http = false', () async {
      final calls = <(Uri, LaunchMode)>[];
      var works = true;
      final launcher = UrlLauncherExternalLinkLauncher(
        launch: (uri, mode) async {
          calls.add((uri, mode));
          if (!works) throw StateError('no browser');
          return true;
        },
      );
      final uri = Uri.parse(_url);
      expect(await launcher.openExternal(uri), isTrue);
      expect(calls.single, (uri, LaunchMode.externalApplication));
      expect(calls.single.$1.toString(), _url);

      calls.clear();
      works = false;
      // capture the launcher's expected failure log (checked, not printed)
      final logs = <String?>[];
      final print = debugPrint;
      debugPrint = (message, {wrapWidth}) => logs.add(message);
      try {
        expect(await launcher.openExternal(uri), isFalse);
      } finally {
        debugPrint = print;
      }
      expect(logs.single, startsWith('ExternalLinkLauncher:'));
      expect([for (final c in calls) c.$2], [LaunchMode.externalApplication], reason: 'no in-app attempt');

      calls.clear();
      expect(await UrlLauncherExternalLinkLauncher(launch: (_, __) async => false).openExternal(uri), isFalse);
      expect(await launcher.openExternal(Uri.parse('file:///etc/hosts')), isFalse);
      expect(await launcher.openExternal(Uri.parse('intent://x#Intent;end')), isFalse);
      expect(calls, isEmpty);
    });
  });

  group('errors (EN + AR through the R2 parser)', () {
    test('401 / 403 / 404 / 422 / 429 Retry-After / offline / timeout', () {
      for (final locale in ['en', 'ar']) {
        final l10n = AppLocalizations(Locale(locale));
        String t(Object e) => commentErrorText(l10n, e);
        expect(t(const ApiException(ApiErrorKind.forbidden, statusCode: 403)), l10n.commentForbidden);
        expect(t(const ApiException(ApiErrorKind.notFound, statusCode: 404)), l10n.commentGone);
        expect(t(const ApiException(ApiErrorKind.validation, statusCode: 422)), l10n.commentRejected);
        expect(t(const ApiException(ApiErrorKind.rateLimited, statusCode: 429, retryAfter: Duration(seconds: 42))),
            l10n.apiErrRateLimitedIn(42));
        expect(t(const ApiException(ApiErrorKind.network)), l10n.commentsOfflineAction);
        expect(t(const ApiException(ApiErrorKind.timeout)), l10n.commentsOfflineAction);
        expect(t(const CommentsOfflineException()), l10n.commentsOfflineAction);
        expect(t(const ApiException(ApiErrorKind.unauthorized, statusCode: 401, message: 'Not authenticated')),
            'Not authenticated');
        expect(t(StateError('x')), l10n.commentActionFailed);
      }
      expect(AppLocalizations(const Locale('ar')).commentRejected, contains('2000'));
    });
  });

  // N1: بدل "real and simulated never mixed" (المحاكاة انحذفت): بس `real:` بينقرا
  group('offline cache: real only, old sim: and legacy rows never read', () {
    test('real rows under real:<lang>; old sim: rows and legacy rows never read', () async {
      final db = AppDatabaseHolder.memory();
      addTearDown(db.close);
      final cache = NewsCache(db);
      var offline = false;
      final server = _NewsServer();
      final real = CachingNewsRepository(
        source: ApiNewsRepository(fakeApiClient(server.adapter)),
        cache: cache,
        isOffline: () => offline,
        clock: () => kTestNow,
      );
      expect(real.sourceKey, CachingNewsRepository.realSourceKey);
      // صفوف قديمة: قبل R6a-news (`en`، مزاج `''`) ومن المحاكاة (`sim:en`، مزاج `sim:`)
      await cache.saveArticles('en', [newsArticleFromJson(Json(_article('legacy')))!], kTestNow);
      await cache.saveArticles('sim:en', [newsArticleFromJson(Json(_article('old-sim')))!], kTestNow);
      await cache.saveArticles('sim:ar', [newsArticleFromJson(Json(_article('old-sim-ar')))!], kTestNow);
      await db.run((d) => d.customStatement(
          "INSERT INTO cached_news (language, kind, id, position, payload, saved_at) VALUES ('', 'mood', 'overall', 0, '{\"overall\":{\"positive\":9,\"neutral\":9,\"negative\":9,\"mean_score\":0.9}}', 0)"));
      await cache.saveMood(
          marketMoodFromJson(const Json({'overall': {'positive': 7, 'neutral': 7, 'negative': 7, 'mean_score': 0.1}}))!,
          kTestNow,
          source: 'sim');
      offline = true;
      await expectLater(real.page(languageCode: 'en', offset: 0), throwsA(isA<NoSavedDataException>()),
          reason: 'legacy and sim rows are never read');
      await expectLater(real.page(languageCode: 'ar', offset: 0), throwsA(isA<NoSavedDataException>()));
      await expectLater(real.mood(), throwsA(isA<NoSavedDataException>()));
      offline = false;
      await real.page(languageCode: 'en', offset: 0);
      await real.mood();
      await real.flushWrites();

      offline = true;
      final realSaved = await real.page(languageCode: 'en', offset: 0);
      expect([for (final a in realSaved.items) a.id], ['a1', 'a2']);
      expect(realSaved.items[1].analysed, isFalse, reason: '"Not analysed yet" survives the cache');
      expect(realSaved.items.first.url, _url);
      expect((await real.mood()).positive, 2);
      expect(await cache.count('real:en'), 2);
      expect(await cache.count('sim:en'), 1, reason: 'old sim rows left alone, never read');
      expect(await cache.count('en'), 1, reason: 'legacy row left alone, never read');
      // صفحة الخبر بدون اتصال: من النسخة الحقيقية بس
      expect((await real.article('a1', languageCode: 'en'))!.id, 'a1');
      await expectLater(real.article('old-sim', languageCode: 'en'), throwsA(isA<NoSavedDataException>()));
    });
  });

  group('view models', () {
    test('real feed: served language, "Show more" appends without duplicates, then stops', () async {
      final server = _NewsServer(articles: [for (var i = 1; i <= 5; i++) _article('a$i')]);
      final c = await _container(server);
      final feed = await c.read(newsViewModelProvider.future);
      expect(feed.language, 'en');
      expect([for (final a in feed.articles) a.id], ['a1', 'a2']);
      expect(feed.hasMore, isTrue);
      server.articles = [_article('a0'), ...server.articles]; // a2 shifted to page 2 → dropped as a duplicate
      await c.read(newsViewModelProvider.notifier).loadMore();
      await c.read(newsViewModelProvider.notifier).loadMore();
      final all = c.read(newsViewModelProvider).requireValue;
      expect([for (final a in all.articles) a.id], ['a1', 'a2', 'a3', 'a4', 'a5']);
      expect(all.hasMore, isFalse);
      final before = server.adapter.to('/news').length;
      await c.read(newsViewModelProvider.notifier).loadMore();
      expect(server.adapter.to('/news').length, before);
    });

    test('comments: create, reply, edit; counts move by one on the list', () async {
      final server = _NewsServer();
      final c = await _container(server);
      await c.read(newsViewModelProvider.future);
      final sub = c.listen(commentsViewModelProvider(_thread), (_, __) {});
      addTearDown(sub.close);
      final vm = c.read(commentsViewModelProvider(_thread).notifier);
      await c.read(commentsViewModelProvider(_thread).future);
      expect(vm.supportsThreads, isTrue);
      expect(vm.maxLength, 2000);
      int count() => c.read(newsViewModelProvider).requireValue.articles.first.commentsCount;
      expect(count(), 2);

      await vm.add('New idea');
      await vm.add('A reply', parentId: 'c1');
      expect(count(), 4);
      final list = c.read(commentsViewModelProvider(_thread)).requireValue;
      expect(list.first.parentId, 'c1');
      await vm.edit(list.first.id, 'A better reply');
      expect(c.read(commentsViewModelProvider(_thread)).requireValue.first.body, 'A better reply');
      expect(count(), 4, reason: 'editing does not change the count');
    });

    test('delete = deferred: Undo sends nothing, commit sends one DELETE, failure puts it back', () async {
      final server = _NewsServer();
      final c = await _container(server);
      await c.read(newsViewModelProvider.future);
      final sub = c.listen(commentsViewModelProvider(_thread), (_, __) {});
      addTearDown(sub.close);
      final vm = c.read(commentsViewModelProvider(_thread).notifier);
      await c.read(commentsViewModelProvider(_thread).future);
      await vm.add('Mine');
      final mine = c.read(commentsViewModelProvider(_thread)).requireValue.first;
      List<String> ids() => [for (final x in c.read(commentsViewModelProvider(_thread)).requireValue) x.id];
      int count() => c.read(newsViewModelProvider).requireValue.articles.first.commentsCount;

      final removed = await vm.remove(mine.id);
      expect(ids(), isNot(contains(mine.id)));
      expect(count(), 2);
      await vm.undoRemove(removed!);
      expect(ids().first, mine.id);
      expect(count(), 3);
      expect(server.deletes, isEmpty, reason: 'Undo never sends (and never re-posts)');
      expect(server.adapter.requests.where((r) => r.method == 'POST'), hasLength(1));

      await vm.remove(mine.id);
      await vm.commitRemove(mine.id);
      expect(server.deletes, hasLength(1));
      await vm.undoRemove(removed);
      expect(ids(), isNot(contains(mine.id)), reason: 'already sent: no restore route, nothing re-created');

      await vm.add('Another');
      final other = c.read(commentsViewModelProvider(_thread)).requireValue.first;
      await vm.remove(other.id);
      server.failNextWrite = const FakeReply(500, {'detail': 'boom'});
      await expectLater(vm.commitRemove(other.id), throwsA(isA<ApiException>()));
      expect(ids().first, other.id);
    });

    test('pending deletes go out when the app goes to the background or the sheet closes', () async {
      final server = _NewsServer(comments: [_comment('m1', own: true), _comment('m2', own: true)]);
      final c = await _container(server);
      await c.read(newsViewModelProvider.future);
      final sub = c.listen(commentsViewModelProvider(_thread), (_, __) {});
      final vm = c.read(commentsViewModelProvider(_thread).notifier);
      await c.read(commentsViewModelProvider(_thread).future);
      await vm.remove('m1');
      (c.read(appActiveProvider.notifier) as _Active).set(false);
      await pumpEventQueue();
      expect(server.deletes.single.uri.path, endsWith('/m1'));

      await vm.remove('m2');
      sub.close();
      await pumpEventQueue();
      expect(server.deletes.last.uri.path, endsWith('/m2'), reason: 'auto-dispose commits');
    });

    test('offline: no request, the action says it needs a connection', () async {
      final server = _NewsServer();
      final c = await _container(server);
      await c.read(newsViewModelProvider.future);
      final sub = c.listen(commentsViewModelProvider(_thread), (_, __) {});
      addTearDown(sub.close);
      await c.read(commentsViewModelProvider(_thread).future);
      server.connectivity.emit(NetworkStatus.offline);
      await pumpEventQueue();
      final requests = server.adapter.requests.length;
      await expectLater(c.read(commentsViewModelProvider(_thread).notifier).add('x'), throwsA(isA<CommentsOfflineException>()));
      expect(server.adapter.requests.length, requests);
    });
  });

  group('screens', () {
    testWidgets('real list: summaries, "Not analysed yet", catalog tags only, no source tag, no polling', (tester) async {
      final server = _NewsServer();
      await _pumpNews(tester, server);
      expect(find.byType(NewsCard), findsNWidgets(2));
      expect(find.byType(NotAnalysedTag), findsOneWidget);
      expect(find.text('Not analysed yet'), findsOneWidget);
      expect(find.text('BTC/USDT'), findsNothing);
      expect(find.text('EUR/USD'), findsNothing, reason: 'G1: gold is the only catalog tag');
      expect(find.text('XAU/USD'), findsNWidgets(2));
      // U2/U3: الخادم بدون شارة؛ ولا "Simulated" بالـ mood line أو بالـ semantics
      expect(find.byType(SourceTag), findsNothing);
      expect(find.text('Simulated'), findsNothing);
      final mood = tester.getSemantics(find.byType(MoodLine));
      expect(mood.label, isNot(contains('Simulated')));
      expect(mood.label, contains('Market mood'));
      final requests = server.adapter.requests.length;
      await tester.pump(const Duration(minutes: 10));
      expect(server.adapter.requests.length, requests, reason: 'no polling');
    });

    testWidgets('real list (AR): no "محاكاة" anywhere, RTL, server text shown as is', (tester) async {
      final server = _NewsServer(articles: [_article('a1', title: 'Gold steadies'), _article('a2', title: 'الذهب يستقر')]);
      await _pumpNews(tester, server, locale: 'ar');
      expect(find.text('Gold steadies'), findsOneWidget);
      expect(find.text('الذهب يستقر'), findsOneWidget);
      expect(find.text('محاكاة'), findsNothing);
      expect(tester.getSemantics(find.byType(MoodLine)).label, isNot(contains('محاكاة')));
      expect(Directionality.of(tester.element(find.byType(NewsSection))), TextDirection.rtl);
    });

    // N1: بدل "simulated news keeps Simulated" (المحاكاة انحذفت): الأخبار حقيقية
    // حتى بدون `news` بـ USE_REAL_API، وبدون "Simulated" بأي مكان
    for (final locale in ['en', 'ar']) {
      testWidgets('news is real without `news` in USE_REAL_API; no "Simulated" on the list or article ($locale)',
          (tester) async {
        usePhoneSize(tester, height: 1400);
        final server = _NewsServer();
        await tester.pumpWidget(await testScope(
          const TestApp(home: CommunityScreen()),
          locale: locale,
          overrides: [
            apiConfigProvider.overrideWithValue(const ApiConfig(baseUrl: kTestApiBaseUrl)),
            apiClientProvider.overrideWithValue(fakeApiClient(server.adapter)),
            // المنطق الحقيقي (testScope بيحط الـ fake مباشرة)
            newsRepositoryProvider.overrideWith(createNewsRepository),
            marketCacheClockProvider.overrideWithValue(() => kTestNow),
            connectivityOverride(server.connectivity),
          ],
        ));
        await settleMocks(tester);
        final container = _containerOf(tester);
        expect(container.read(newsSourceRepositoryProvider), isA<ApiNewsRepository>());
        expect(server.adapter.to('/news'), isNotEmpty);
        expect(find.text('Story a1'), findsOneWidget);
        final simulated = locale == 'en' ? 'Simulated' : 'محاكاة';
        expect(tester.getSemantics(find.byType(MoodLine)).label, isNot(contains(simulated)));
        expect(find.byType(SourceTag), findsNothing);
        await tester.tap(find.byType(NewsCard).first);
        await tester.pumpAndSettle();
        expect(find.byType(NewsDetailScreen), findsOneWidget);
        expect(find.byType(SourceTag), findsNothing);
        expect(find.text(simulated), findsNothing);
      });
    }

    testWidgets('"Show more news" loads the next page (one tap = one request)', (tester) async {
      final server = _NewsServer(articles: [for (var i = 1; i <= 3; i++) _article('a$i')]);
      await _pumpNews(tester, server);
      expect(find.byType(NewsCard), findsNWidgets(2));
      await scrollTo(tester, find.text('Show more news'));
      await tester.tap(find.text('Show more news'));
      await tester.pumpAndSettle();
      expect(find.byType(NewsCard), findsNWidgets(3));
      expect(find.text('Show more news'), findsNothing);
      expect(server.adapter.to('/news').last.queryParameters['offset'], 2);
    });

    testWidgets('article: summary only, Open original opens our reader with the exact server URL', (tester) async {
      final server = _NewsServer();
      final launcher = _FakeLauncher();
      final pages = FakeReaderPages();
      await _pumpNews(tester, server, launcher: launcher, pages: pages);
      await _openArticle(tester, 'Story a1');
      expect(find.byType(NewsDetailScreen), findsOneWidget);
      expect(find.text('Gold holds near its record as traders wait for the Fed.'), findsOneWidget);
      expect(find.byType(SourceTag), findsNothing);
      final open = find.widgetWithText(OutlinedButton, 'Open original');
      expect(open, findsOneWidget);
      expect(tester.getSize(open).height, greaterThanOrEqualTo(48));
      final node = tester.getSemantics(open).getSemanticsData();
      expect(node.hint, 'Opens the full article inside the app');
      expect(node.label, contains('Open original'));
      await tester.tap(open);
      await tester.pumpAndSettle();
      // N1: قارئنا (مش المتصفح): الرابط كما رجع، وما في شي برّا التطبيق
      expect(find.byType(ArticleReaderScreen), findsOneWidget);
      expect(pages.single.loads.single.toString(), _url);
      expect(launcher.opened, isEmpty);
      expect(find.byType(SnackBar), findsNothing);
      expect(server.adapter.to('/news/a1'), isEmpty, reason: 'the article came from the list');
    });

    // N1: بدل "launch failure" على "Open original" (ما عاد بيفتح المتصفح): فشل
    // "Open in browser" بالقارئ = رسالة وحدة؛ بدون اتصال = رسالة الـ offline
    for (final locale in ['en', 'ar']) {
      testWidgets('reader Open in browser failure = one snackbar; Open original offline = the offline message ($locale)',
          (tester) async {
        final server = _NewsServer();
        final launcher = _FakeLauncher(result: false);
        final pages = FakeReaderPages();
        await _pumpNews(tester, server, launcher: launcher, pages: pages, locale: locale);
        final l10n = AppLocalizations(Locale(locale));
        await _openArticle(tester, 'Story a1');
        await tester.tap(find.text(l10n.newsOpenOriginal));
        await tester.pumpAndSettle();
        await tester.tap(find.byTooltip(l10n.readerOpenInBrowser));
        await tester.pumpAndSettle();
        expect(find.text(l10n.newsOpenOriginalFailed), findsOneWidget);
        expect(launcher.opened.single.toString(), _url);
        await tester.tap(find.byTooltip(l10n.readerBack));
        await tester.pumpAndSettle();

        server.connectivity.emit(NetworkStatus.offline);
        await tester.pumpAndSettle();
        expect(find.text(l10n.newsOpenOriginal), findsOneWidget, reason: 'still visible offline');
        await tester.tap(find.text(l10n.newsOpenOriginal));
        await tester.pumpAndSettle();
        expect(find.text(l10n.apiErrOffline), findsOneWidget);
        expect(find.byType(ArticleReaderScreen), findsNothing, reason: 'nothing opened offline');
        expect(pages.pages, hasLength(1));
        expect(tester.takeException(), isNull);
      });
    }

    testWidgets('no Open original for an empty, malformed or non-http URL', (tester) async {
      final server = _NewsServer(articles: [
        _article('a1', url: 'javascript:alert(1)'),
        _article('a2', url: ''),
        _article('a3', url: null),
      ]);
      await _pumpNews(tester, server);
      for (final title in ['Story a1', 'Story a2']) {
        await _openArticle(tester, title);
        expect(find.text('Open original'), findsNothing);
        await tester.tap(find.byType(BackButton));
        await tester.pumpAndSettle();
      }
    });

    testWidgets('G2: a catalog tag opens Home (the gold screen); "Not analysed yet" on the article', (tester) async {
      final server = _NewsServer();
      await _pumpNews(tester, server);
      await _openArticle(tester, 'Story a2');
      expect(find.text('Not analysed yet'), findsOneWidget);
      expect(find.text('The tone tag is a model’s reading of the text, not a price forecast.'), findsNothing);
      final tag = find.widgetWithText(InkWell, 'XAU/USD');
      expect(tester.getSize(tag).height, greaterThanOrEqualTo(48));
      await tester.tap(tag);
      await tester.pumpAndSettle();
      expect(find.byType(HomeScreen), findsOneWidget);
      expect(testRouter(tester).routerDelegate.currentConfiguration.uri.path, AppRoutes.home);
    });

    testWidgets('an article outside the loaded list comes from GET /news/{id}; unknown = not found', (tester) async {
      final server = _NewsServer();
      server.articles = [...server.articles];
      final extra = _article('zz', title: 'Old story');
      await _pumpNews(tester, server, initialRoute: AppRoutes.newsDetail('zz'));
      expect(find.text('This story is no longer available.'), findsOneWidget);

      server.articles.add(extra);
      await _pumpNews(tester, server, initialRoute: AppRoutes.newsDetail('zz'));
      expect(find.text('Old story'), findsOneWidget);
      expect(server.adapter.to('/news/zz'), isNotEmpty);
    });

    testWidgets('comments sheet: two levels, reply, edit, hidden own comment greyed', (tester) async {
      final server = _NewsServer(comments: [
        _comment('c1', body: 'Gold looks strong.'),
        _comment('c2', body: 'Agreed.', parent: 'c1', name: 'Omar', age: const Duration(minutes: 10)),
        _comment('h1', body: 'Spam?', own: true, status: 'hidden', age: const Duration(minutes: 5)),
        _comment('x1', body: 'Someone else hidden', status: 'hidden'),
      ]);
      await _pumpNews(tester, server);
      await _openArticle(tester, 'Story a1');
      await _openComments(tester);
      expect(find.text('Someone else hidden'), findsNothing);
      expect(find.text('Hidden by moderators. Only you can see it.'), findsOneWidget);
      expect(find.ancestor(of: find.text('Spam?'), matching: find.byType(Opacity)), findsOneWidget);
      // الرد تحت أبوه
      expect(tester.getTopLeft(find.text('Agreed.')).dx, greaterThan(tester.getTopLeft(find.text('Gold looks strong.')).dx));

      await tester.tap(find.bySemanticsLabel('Reply to Sara'));
      await tester.pumpAndSettle();
      expect(find.text('Replying to Sara'), findsOneWidget);
      await tester.enterText(_field, 'Watching 2,650 too.');
      await tester.pump();
      await tester.tap(find.byTooltip('Post comment'));
      await tester.pumpAndSettle();
      expect(server.adapter.requests.last.data, {'body': 'Watching 2,650 too.', 'parent_id': 'c1'});
      expect(find.text('Replying to Sara'), findsNothing);

      await tester.tap(find.bySemanticsLabel('Edit').first);
      await tester.pumpAndSettle();
      expect(_fieldText(tester), isNotEmpty);
      await tester.enterText(_field, 'Edited text');
      await tester.pump();
      await tester.tap(find.byTooltip('Save changes'));
      await tester.pumpAndSettle();
      expect(server.adapter.requests.last.method, 'PATCH');
      expect(find.text('Edited text'), findsOneWidget);
      expect(find.text('Comment updated'), findsOneWidget);
    });

    testWidgets('comments sheet: delete + Undo sends nothing; closing the snackbar sends the DELETE', (tester) async {
      final server = _NewsServer(comments: [_comment('m1', body: 'Mine', own: true), _comment('c1')]);
      await _pumpNews(tester, server);
      await _openArticle(tester, 'Story a1');
      await _openComments(tester);
      expect(find.byTooltip('Delete comment'), findsOneWidget, reason: 'only where the server allows it');
      await tester.tap(find.byTooltip('Delete comment'));
      await tester.pumpAndSettle();
      expect(find.text('Mine'), findsNothing);
      await tester.tap(find.text('Undo'));
      await tester.pumpAndSettle();
      expect(find.text('Mine'), findsOneWidget);
      expect(server.deletes, isEmpty);

      await tester.tap(find.byTooltip('Delete comment'));
      await tester.pumpAndSettle();
      ScaffoldMessenger.of(tester.element(_field)).hideCurrentSnackBar();
      await tester.pumpAndSettle();
      await tester.pump(const Duration(milliseconds: 10)); // dio's own zero timer
      expect(server.deletes.single.uri.path, endsWith('/news/comments/m1'));
      expect(find.text('Mine'), findsNothing);
      expect(_containerOf(tester).read(newsViewModelProvider).requireValue.articles.first.commentsCount, 1);
    });

    testWidgets('closing the comments sheet sends a pending delete', (tester) async {
      final server = _NewsServer(comments: [_comment('m1', body: 'Mine', own: true)]);
      await _pumpNews(tester, server);
      await _openArticle(tester, 'Story a1');
      await _openComments(tester);
      await tester.tap(find.byTooltip('Delete comment'));
      await tester.pumpAndSettle();
      expect(server.deletes, isEmpty);
      Navigator.of(tester.element(_field)).pop();
      await tester.pumpAndSettle();
      await tester.pump(const Duration(milliseconds: 10));
      expect(server.deletes.single.uri.path, endsWith('/news/comments/m1'));
    });

    for (final locale in ['en', 'ar']) {
      testWidgets('comment errors keep the draft and show one message ($locale)', (tester) async {
        final server = _NewsServer();
        await _pumpNews(tester, server, locale: locale);
        final l10n = AppLocalizations(Locale(locale));
        await _openArticle(tester, 'Story a1');
        await _openComments(tester);
        final cases = <(FakeReply, String)>[
          (const FakeReply(429, {'detail': 'Too many comments'}, {'Retry-After': '30'}), l10n.apiErrRateLimitedIn(30)),
          (const FakeReply(422, {'detail': [{'loc': ['body', 'body'], 'msg': 'too long', 'type': 'value_error'}]}), l10n.commentRejected),
          (const FakeReply(403, {'detail': 'Forbidden'}), l10n.commentForbidden),
          (const FakeReply(404, {'detail': 'Article not found'}), l10n.commentGone),
        ];
        for (final (reply, message) in cases) {
          server.failNextWrite = reply;
          await tester.enterText(_field, 'My draft');
          await tester.pump();
          await tester.tap(find.byTooltip(l10n.commentSend));
          await tester.pumpAndSettle();
          expect(find.text(message), findsOneWidget, reason: '${reply.status}');
          expect(_fieldText(tester), 'My draft');
          ScaffoldMessenger.of(tester.element(_field)).removeCurrentSnackBar();
          await tester.pumpAndSettle();
        }
        server.connectivity.emit(NetworkStatus.offline);
        await tester.pumpAndSettle();
        await tester.tap(find.byTooltip(l10n.commentSend));
        await tester.pumpAndSettle();
        expect(find.text(l10n.commentsOfflineAction), findsOneWidget);
        expect(_fieldText(tester), 'My draft');
      });
    }

    // R6b: تعليقات المنشورات صارت حقيقية متل الأخبار (نفس الـ sheet: رد، 2000 حرف،
    // حذف مأجّل)، بس من مصدر المنشورات: ولا طلب على /news
    testWidgets('Post comments share the threaded sheet (Reply, 2000 chars, deferred Undo) and never hit /news',
        (tester) async {
      usePhoneSize(tester, height: 1400);
      final server = _NewsServer();
      await tester.pumpWidget(await testScope(const TestApp(home: CommunityScreen()), overrides: _realOverrides(server)));
      await settleMocks(tester);
      await tester.tap(find.text('Posts'));
      await tester.pumpAndSettle();
      await tester.tap(find.bySemanticsLabel(RegExp(r'^Comments · \d+$')).first);
      await tester.pumpAndSettle();
      expect(tester.widget<TextField>(_field).maxLength, 2000);
      await tester.enterText(_field, 'On a post');
      await tester.pump();
      await tester.tap(find.byTooltip('Post comment'));
      await tester.pumpAndSettle();
      expect(find.text('On a post'), findsOneWidget);
      expect(find.text('Reply'), findsWidgets);
      expect(find.text('Edit'), findsOneWidget);
      await tester.tap(find.byTooltip('Delete comment'));
      await tester.pumpAndSettle();
      await tester.tap(find.text('Undo'));
      await tester.pumpAndSettle();
      expect(find.text('On a post'), findsOneWidget);
      expect(server.adapter.requests.where((r) => r.uri.path.contains('/comments')), isEmpty,
          reason: 'post comments come from the posts source, not /news');
    });

    for (final locale in ['en', 'ar']) {
      testWidgets('text scale 2.0 ($locale): list, article with Open original, comments without overflow', (tester) async {
        useLargeText(tester);
        final server = _NewsServer(comments: [
          _comment('c1', body: 'Gold looks strong.'),
          _comment('c2', body: 'Agreed.', parent: 'c1', name: 'Omar', age: const Duration(minutes: 10)),
          _comment('h1', body: 'Mine, hidden', own: true, status: 'hidden'),
        ]);
        await _pumpNews(tester, server, locale: locale, height: 812);
        expect(tester.takeException(), isNull);
        await _openArticle(tester, 'Story a2');
        expect(tester.takeException(), isNull);
        final l10n = AppLocalizations(Locale(locale));
        await scrollTo(tester, find.text(l10n.newsOpenOriginal));
        expect(tester.takeException(), isNull);
        await _openComments(tester);
        await tester.tap(find.bySemanticsLabel(l10n.commentReplyTo('Sara')));
        await tester.pumpAndSettle();
        expect(find.text(l10n.commentReplyingTo('Sara')), findsOneWidget);
        await tester.drag(find.descendant(of: _sheet, matching: find.byType(ListView)), const Offset(0, -800));
        await tester.pumpAndSettle();
        expect(tester.takeException(), isNull);
        if (locale == 'ar') {
          expect(Directionality.of(tester.element(_field)), TextDirection.rtl);
        }
      });
    }
  });
}
