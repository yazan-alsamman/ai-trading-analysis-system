import 'package:flutter/widgets.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/data/json.dart';
import '../../../l10n/app_localizations.dart';
import '../../comments/data/comments_source.dart';
import '../../comments/models/comment.dart';
import '../../markets/models/market_models.dart';
import '../models/news_models.dart';
import '../../../core/data/network_status.dart';
import '../../../core/database/cache_support.dart';
import '../../../core/database/database_providers.dart';
import '../../markets/data/market_providers.dart';
import 'caching_news_repository.dart';
import '../../../core/network/api_config.dart';
import '../../../core/network/api_providers.dart';
import '../../../core/network/api_client.dart';
import '../../../core/network/api_exception.dart';

/// `ArticleRead` (docs/api/openapi.json) → domain. العنصر بدون id / عنوان /
/// تاريخ بينرمى. الخادم ما عندو نص كامل: الصفحة بتعرض الملخص بس ([simulated]
/// بس بيقرأ `body` الجاهز). النبرة كما رجعت (`null` = لسّا ما انحلّلت).
/// الأدوات خارج الكاتالوج بتنشال.
NewsArticle? newsArticleFromJson(Json json, {bool simulated = false}) {
  final id = json.string('id');
  final title = json.string('title')?.trim();
  final publishedAt = json.dateTime('published_at');
  if (id == null || id.isEmpty || title == null || title.isEmpty || publishedAt == null) return null;
  final summary = json.string('summary')?.trim() ?? '';
  final symbols = <String>{
    for (final tag in json.objects('instruments'))
      if (tag.string('symbol')?.trim().toUpperCase() case final s? when kProductSymbols.contains(s)) s,
  };
  return NewsArticle(
    id: id,
    source: json.object('source')?.string('name')?.trim() ?? '',
    title: title,
    summary: summary,
    body: simulated ? (json.string('body')?.trim() ?? summary) : summary,
    publishedAt: publishedAt,
    symbols: [...symbols],
    commentsCount: switch (json.integer('comments_count')) { final n? when n > 0 => n, _ => 0 },
    sentiment: Sentiment.fromApi(json.object('sentiment')?.string('label')),
    analysed: json.raw['sentiment'] != null,
    url: json.string('url'),
    simulated: simulated,
  );
}

/// `Page[ArticleRead]` → صفحة. العنصر يلي ما بينقرا بينرمى (والـ offset بيحسبه
/// كمان). جسم مش صفحة → [FormatException] (خطأ خادم).
NewsPage parseNewsPage(Object? raw, {required int requestedOffset, bool simulated = false}) {
  final json = Json.from(raw);
  final rawItems = json?.raw['items'];
  if (json == null || rawItems is! List) throw const FormatException('Not a page');
  final items = [
    for (final item in rawItems)
      if (Json.from(item) case final entry?)
        if (newsArticleFromJson(entry, simulated: simulated) case final a?) a,
  ];
  final offset = json.integer('offset') ?? requestedOffset;
  final next = offset + rawItems.length;
  final total = json.integer('total');
  return NewsPage(
    items: items,
    hasMore: rawItems.isNotEmpty && total != null && next < total,
    nextOffset: next,
  );
}

/// `Page[NewsCommentRead]` → صفحة (نفس قاعدة [parseNewsPage])
CommentsPage parseCommentsPage(Object? raw, {required int requestedOffset}) {
  final json = Json.from(raw);
  final rawItems = json?.raw['items'];
  if (json == null || rawItems is! List) throw const FormatException('Not a page');
  final items = [
    for (final item in rawItems)
      if (Json.from(item) case final entry?)
        if (commentFromJson(entry) case final c?) c,
  ];
  final offset = json.integer('offset') ?? requestedOffset;
  final next = offset + rawItems.length;
  final total = json.integer('total');
  return CommentsPage(
    items: items,
    hasMore: rawItems.isNotEmpty && total != null && next < total,
    nextOffset: next,
  );
}

/// `SentimentAggregate.overall` → domain (null لو ناقص أو غير منطقي)
MarketMood? marketMoodFromJson(Json json) {
  final overall = json.object('overall');
  if (overall == null) return null;
  final positive = overall.integer('positive');
  final neutral = overall.integer('neutral');
  final negative = overall.integer('negative');
  if (positive == null || neutral == null || negative == null) return null;
  if (positive < 0 || neutral < 0 || negative < 0) return null;
  final mean = overall.number('mean_score');
  return MarketMood(
    positive: positive,
    neutral: neutral,
    negative: negative,
    meanScore: mean?.clamp(-1.0, 1.0),
  );
}

/// مصدر الأخبار والتعليقات - محاكاة أو API (`/news`, `/news/{id}`,
/// `/news/sentiment`؛ التعليقات: [ThreadedCommentsSource] - `/news/{id}/comments`).
abstract interface class NewsRepository implements ThreadedCommentsSource {
  /// أخبار محاكاة (شارة "Simulated"؛ الكاش بمفتاح `sim:`)
  bool get isSimulated;

  /// صفحة من الأخبار (الأحدث أول)
  Future<NewsPage> page({required String languageCode, required int offset});

  /// خبر واحد - null = مش موجود (404)
  Future<NewsArticle?> article(String id, {required String languageCode});

  /// مزاج آخر 24 ساعة
  Future<MarketMood> mood();
}

/// أخبار محاكاة: 4 أخبار ثابتة، تعليقات تجريبية، وتعليقات المستخدم بالذاكرة
/// (بتضل طول ما التطبيق شغّال). كل شي بيطلع كـ JSON حتى الـ mappers تنفحص.
class SimulatedNewsRepository implements NewsRepository {
  SimulatedNewsRepository({DateTime Function()? clock, this.latency = Duration.zero})
      : _clock = clock ?? DateTime.now;

  final DateTime Function() _clock;
  final Duration latency;
  late final DateTime _created = _clock().toUtc();

  /// تعليقات المستخدم لكل خبر (الأحدث أول)
  final Map<String, List<Map<String, Object?>>> _own = {};

  /// تعليقات (تجريبية أو للمستخدم) انحذفت - بترجع بالـ Undo
  final Map<String, Set<String>> _deleted = {};
  var _nextId = 1;

  static const _articles = [
    _Article('fed-rate-decision', 'ForexLive', Duration(hours: 2), ['EUR/USD', 'XAU/USD', 'USD/JPY'], 'negative', -0.42, 5),
    _Article('ecb-rate-cuts', 'ForexLive', Duration(hours: 3), ['EUR/USD'], 'positive', 0.38, 3),
    _Article('gold-prices-steady', 'Kitco News', Duration(hours: 5), ['XAU/USD'], 'neutral', 0.02, 2),
    _Article('uk-retail-sales', 'ForexLive', Duration(hours: 7), ['GBP/USD'], 'positive', 0.51, 1),
  ];

  static const _authors = ['Ahmad_Trader', 'Sara.Fx', 'GoldBull22', 'Khaled_M', 'Nour_Invest'];

  Future<void> _wait() async {
    if (latency > Duration.zero) await Future<void>.delayed(latency);
  }

  int _count(_Article a) {
    final deleted = _deleted[a.id] ?? const {};
    final seeded = [for (var i = 0; i < a.seededComments; i++) '${a.id}-c$i'].where((id) => !deleted.contains(id));
    final own = (_own[a.id] ?? const []).where((c) => !deleted.contains(c['id']));
    return seeded.length + own.length;
  }

  @override
  bool get isSimulated => true;

  @override
  bool get supportsRestore => true;

  @override
  int get maxCommentLength => 2000;

  /// كل الأخبار بصفحة وحدة
  @override
  Future<NewsPage> page({required String languageCode, required int offset}) async {
    final items = offset > 0 ? const <NewsArticle>[] : await _list(languageCode);
    return NewsPage(items: items, hasMore: false, nextOffset: items.length);
  }

  @override
  Future<NewsArticle?> article(String id, {required String languageCode}) async {
    for (final a in await _list(languageCode)) {
      if (a.id == id) return a;
    }
    return null;
  }

  Future<List<NewsArticle>> _list(String languageCode) async {
    await _wait();
    final l10n = AppLocalizations(Locale(languageCode));
    return mapValid(
      [
        for (final a in _articles)
          {
            'id': a.id,
            'source': {'key': a.source.toLowerCase(), 'name': a.source},
            'url': 'https://example.com/${a.id}',
            'title': _title(l10n, a.id),
            'summary': _summary(l10n, a.id),
            'body': _body(l10n, a.id),
            'language': languageCode,
            'published_at': _created.subtract(a.age).toIso8601String(),
            'sentiment': {'label': a.sentiment, 'score': a.score, 'model': 'simulated'},
            'instruments': [for (final s in a.symbols) {'symbol': s, 'relevance': 1.0}],
            'comments_count': _count(a),
          },
      ],
      (m) => newsArticleFromJson(Json(m), simulated: true),
    );
  }

  @override
  Future<MarketMood> mood() async {
    await _wait();
    int count(String label) => _articles.where((a) => a.sentiment == label).length;
    final mean = _articles.map((a) => a.score).reduce((a, b) => a + b) / _articles.length;
    final parsed = marketMoodFromJson(Json({
      'window': '24h',
      'overall': {
        'articles': _articles.length,
        'scored': _articles.length,
        'positive': count('positive'),
        'neutral': count('neutral'),
        'negative': count('negative'),
        'mean_score': mean,
      },
      'instruments': const [],
    }));
    if (parsed == null) throw StateError('invalid sentiment payload');
    return parsed;
  }

  @override
  Future<List<Comment>> comments(String articleId, {required String languageCode}) async {
    await _wait();
    final article = _articles.firstWhere((a) => a.id == articleId, orElse: () => throw StateError('no article $articleId'));
    final l10n = AppLocalizations(Locale(languageCode));
    final texts = [l10n.commentText1, l10n.commentText2, l10n.commentText3, l10n.commentText4, l10n.commentText5];
    final deleted = _deleted[articleId] ?? const {};
    final seeded = [
      for (var i = 0; i < article.seededComments; i++)
        {
          'id': '$articleId-c$i',
          'author': {'name': _authors[(i + article.symbols.length) % _authors.length]},
          'body': texts[(i + article.age.inHours) % texts.length],
          'status': 'visible',
          'created_at': _created.subtract(article.age).add(Duration(minutes: 20 * (article.seededComments - i))).toIso8601String(),
          'is_own': false,
          'can_edit': false,
          'can_delete': false,
        },
    ];
    return mapValid(
      [...?_own[articleId], ...seeded].where((c) => !deleted.contains(c['id'])),
      (m) => commentFromJson(Json(m)),
    );
  }

  @override
  Future<CommentsPage> commentsPage(String threadId, {required String languageCode, required int offset}) async {
    final items = offset > 0 ? const <Comment>[] : await comments(threadId, languageCode: languageCode);
    return CommentsPage(items: items, hasMore: false, nextOffset: items.length);
  }

  @override
  Future<Comment> addComment(String articleId, String body) => postComment(articleId, body);

  @override
  Future<Comment> postComment(String articleId, String body, {String? parentId}) async {
    await _wait();
    final trimmed = body.trim();
    if (trimmed.isEmpty) throw ArgumentError.value(body, 'body', 'empty');
    final row = <String, Object?>{
      'id': 'own-${_nextId++}',
      'parent_id': parentId,
      'author': {'name': 'You'},
      'body': trimmed,
      'status': 'visible',
      'created_at': DateTime.now().toUtc().toIso8601String(),
      'is_own': true,
      'can_edit': true,
      'can_delete': true,
    };
    (_own[articleId] ??= []).insert(0, row);
    return commentFromJson(Json(row))!;
  }

  @override
  Future<Comment> editComment(String articleId, String commentId, String body) async {
    await _wait();
    final trimmed = body.trim();
    if (trimmed.isEmpty) throw ArgumentError.value(body, 'body', 'empty');
    final rows = _own[articleId] ?? const <Map<String, Object?>>[];
    final index = rows.indexWhere((c) => c['id'] == commentId);
    if (index < 0) throw StateError('not your comment $commentId');
    rows[index] = {...rows[index], 'body': trimmed, 'edited_at': DateTime.now().toUtc().toIso8601String()};
    return commentFromJson(Json(rows[index]))!;
  }

  @override
  Future<void> deleteComment(String articleId, String commentId) async =>
      (_deleted[articleId] ??= {}).add(commentId);

  @override
  Future<void> restoreComment(String articleId, String commentId) async =>
      _deleted[articleId]?.remove(commentId);

  static String _title(AppLocalizations l10n, String id) => switch (id) {
        'fed-rate-decision' => l10n.newsFedTitle,
        'ecb-rate-cuts' => l10n.newsEcbTitle,
        'gold-prices-steady' => l10n.newsGoldTitle,
        _ => l10n.newsUkTitle,
      };

  static String _summary(AppLocalizations l10n, String id) => switch (id) {
        'fed-rate-decision' => l10n.newsFedDescription,
        'ecb-rate-cuts' => l10n.newsEcbDescription,
        'gold-prices-steady' => l10n.newsGoldDescription,
        _ => l10n.newsUkDescription,
      };

  static String _body(AppLocalizations l10n, String id) => switch (id) {
        'fed-rate-decision' => l10n.newsFedContent,
        'ecb-rate-cuts' => l10n.newsEcbContent,
        'gold-prices-steady' => l10n.newsGoldContent,
        _ => l10n.newsUkContent,
      };
}

final class _Article {
  const _Article(this.id, this.source, this.age, this.symbols, this.sentiment, this.score, this.seededComments);

  final String id;
  final String source;
  final Duration age;
  final List<String> symbols;
  final String sentiment;
  final double score;
  final int seededComments;
}

/// مصدر الأخبار نفسه (محاكاة أو API) - يلي بيتبدّل بالـ API
final newsSourceRepositoryProvider = Provider<NewsRepository>(
  (ref) => apiSource(
    ref,
    ApiFeature.news,
    simulated: () => SimulatedNewsRepository(latency: const Duration(milliseconds: 350)),
    real: () => ApiNewsRepository(ref.watch(apiClientProvider)),
  ),
);

/// H5b: كاش الأخبار (نفس قاعدة Drift)
final newsCacheProvider = Provider<NewsCache>((ref) => NewsCache(ref.watch(appDatabaseProvider)));

/// يلي بتقرأه الشاشات: المصدر، وفوقه طبقة الكاش (H5b، نفس مفتاح `kMarketOfflineCache`)
final newsRepositoryProvider = Provider<NewsRepository>(createNewsRepository);

/// منطق [newsRepositoryProvider] (الاختبارات بترجّعه)
NewsRepository createNewsRepository(Ref ref) {
  final source = ref.watch(newsSourceRepositoryProvider);
  if (!ref.watch(marketCacheEnabledProvider)) return source;
  final caching = CachingNewsRepository(
    source: source,
    sourceKey: source.isSimulated ? CachingNewsRepository.simulatedSourceKey : CachingNewsRepository.realSourceKey,
    cache: ref.watch(newsCacheProvider),
    isOffline: () => ref.read(networkStatusProvider) == NetworkStatus.offline,
    clock: ref.watch(marketCacheClockProvider),
  );
  ref.onDispose(caching.savedAt.dispose);
  return caching;
}

/// H5b: وقت النسخة المحفوظة المعروضة (`articles:<lang>`، `mood`) - null = حيّة
final newsSavedAtProvider = Provider.family<DateTime?, String>((ref, key) {
  final repo = ref.watch(newsRepositoryProvider);
  return watchSavedAt(ref, repo is CachingNewsRepository ? repo.savedAt : null, key);
});

// ═══════════════════════════════════════════════════════════
// R6a-news: الأخبار الحقيقية (docs/api/openapi.json + docs/news-posts.md +
// docs/news-comments.md؛ بيربحوا على BACKEND_GUIDE)
// ═══════════════════════════════════════════════════════════
//
//   GET    /news?limit=&offset=                 → Page[ArticleRead]، الأحدث أول
//   GET    /news/{id}                           → ArticleRead (404 = مش موجود)
//   GET    /news/sentiment?window=24h           → SentimentAggregate
//   GET    /news/{id}/comments?limit=&offset=   → Page[NewsCommentRead] (الأحدث أول، مع الردود)
//   POST   /news/{id}/comments {body, parent_id?}   → 201 (1–2000 حرف، مستويين)
//   PATCH  /news/comments/{id} {body}           → صاحبه بس (`can_edit`)
//   DELETE /news/comments/{id}                  → 204 (`can_delete`)، ما في استرجاع
// `language` موجود كفلتر بس ما منبعته: المصادر إنجليزي (والتحليل للإنجليزي بس)،
// فالواجهة العربية كانت بتطلع فاضية. النص بينعرض كما هو (إنجليزي أو عربي).
// ما في polling: فتح القسم + السحب للتحديث + "Show more". الـ WS `news` لسّا لأ.

class ApiNewsRepository implements NewsRepository {
  ApiNewsRepository(this._client, {this.pageSize = 30, this.commentsPageSize = 50});

  final ApiClient _client;

  /// أخبار بكل صفحة (الخادم: 1–100، الافتراضي 30)
  final int pageSize;

  /// تعليقات بكل صفحة (الخادم: 1–100)
  final int commentsPageSize;

  static String _id(String id) => Uri.encodeComponent(id);

  @override
  bool get isSimulated => false;

  @override
  bool get supportsRestore => false;

  @override
  int get maxCommentLength => 2000;

  @override
  Future<NewsPage> page({required String languageCode, required int offset}) {
    final from = offset < 0 ? 0 : offset;
    return _client.get<NewsPage>(
      '/news',
      query: {'limit': pageSize, 'offset': from},
      decode: (raw) => parseNewsPage(raw, requestedOffset: from),
    );
  }

  /// 404 (أو معرّف مش UUID: 422) = مش موجود
  @override
  Future<NewsArticle?> article(String id, {required String languageCode}) async {
    try {
      return await _client.get<NewsArticle?>(
        '/news/${_id(id)}',
        decode: (raw) {
          final json = Json.from(raw);
          final article = json == null ? null : newsArticleFromJson(json);
          if (article == null) throw const FormatException('Article not readable');
          return article;
        },
      );
    } on ApiException catch (e) {
      if (e.kind == ApiErrorKind.notFound || e.statusCode == 422) return null;
      rethrow;
    }
  }

  @override
  Future<MarketMood> mood() => _client.get<MarketMood>(
        '/news/sentiment',
        query: {'window': '24h'},
        decode: (raw) {
          final json = Json.from(raw);
          final mood = json == null ? null : marketMoodFromJson(json);
          if (mood == null) throw const ApiException(ApiErrorKind.server, message: 'Sentiment response without overall');
          return mood;
        },
      );

  @override
  Future<List<Comment>> comments(String articleId, {required String languageCode}) async =>
      (await commentsPage(articleId, languageCode: languageCode, offset: 0)).items;

  @override
  Future<CommentsPage> commentsPage(String articleId, {required String languageCode, required int offset}) {
    final from = offset < 0 ? 0 : offset;
    return _client.get<CommentsPage>(
      '/news/${_id(articleId)}/comments',
      query: {'limit': commentsPageSize, 'offset': from},
      decode: (raw) => parseCommentsPage(raw, requestedOffset: from),
    );
  }

  @override
  Future<Comment> addComment(String articleId, String body) => postComment(articleId, body);

  @override
  Future<Comment> postComment(String articleId, String body, {String? parentId}) {
    final trimmed = body.trim();
    if (trimmed.isEmpty) throw ArgumentError.value(body, 'body', 'empty');
    return _client.post<Comment>(
      '/news/${_id(articleId)}/comments',
      body: {'body': trimmed, if (parentId != null) 'parent_id': parentId},
      decode: _decodeComment,
    );
  }

  @override
  Future<Comment> editComment(String articleId, String commentId, String body) {
    final trimmed = body.trim();
    if (trimmed.isEmpty) throw ArgumentError.value(body, 'body', 'empty');
    return _client.patch<Comment>(
      '/news/comments/${_id(commentId)}',
      body: {'body': trimmed},
      decode: _decodeComment,
    );
  }

  /// 404 = انحذف أصلًا (من جهاز تاني): نفس النتيجة
  @override
  Future<void> deleteComment(String articleId, String commentId) async {
    try {
      await _client.delete<void>('/news/comments/${_id(commentId)}', decode: (_) {});
    } on ApiException catch (e) {
      if (e.kind != ApiErrorKind.notFound) rethrow;
    }
  }

  /// ما في route: الحذف بيتأجّل (DeferredCommits)، وما منعيد نشر شي
  @override
  Future<void> restoreComment(String articleId, String commentId) async =>
      throw UnsupportedError('The server has no restore route');

  static Comment _decodeComment(Object? raw) {
    final json = Json.from(raw);
    final comment = json == null ? null : commentFromJson(json);
    if (comment == null) throw const ApiException(ApiErrorKind.server, message: 'Comment response not readable');
    return comment;
  }
}
