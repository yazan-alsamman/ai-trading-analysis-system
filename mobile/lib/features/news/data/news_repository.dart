import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/data/json.dart';
import '../../comments/data/comments_source.dart';
import '../../comments/models/comment.dart';
import '../../markets/models/market_models.dart';
import '../models/news_models.dart';
import '../../../core/data/network_status.dart';
import '../../../core/database/cache_support.dart';
import '../../../core/database/database_providers.dart';
import '../../markets/data/market_providers.dart';
import 'caching_news_repository.dart';
import '../../../core/network/api_providers.dart';
import '../../../core/network/api_client.dart';
import '../../../core/network/api_exception.dart';

/// `ArticleRead` (docs/api/openapi.json) → domain. العنصر بدون id / عنوان /
/// تاريخ بينرمى. الخادم ما عندو نص كامل: الصفحة بتعرض الملخص بس. النبرة كما
/// رجعت (`null` = لسّا ما انحلّلت). الأدوات خارج الكاتالوج بتنشال.
NewsArticle? newsArticleFromJson(Json json) {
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
    publishedAt: publishedAt,
    symbols: [...symbols],
    commentsCount: switch (json.integer('comments_count')) { final n? when n > 0 => n, _ => 0 },
    sentiment: Sentiment.fromApi(json.object('sentiment')?.string('label')),
    analysed: json.raw['sentiment'] != null,
    url: json.string('url'),
  );
}

/// `Page[ArticleRead]` → صفحة. العنصر يلي ما بينقرا بينرمى (والـ offset بيحسبه
/// كمان). جسم مش صفحة → [FormatException] (خطأ خادم).
NewsPage parseNewsPage(Object? raw, {required int requestedOffset}) {
  final json = Json.from(raw);
  final rawItems = json?.raw['items'];
  if (json == null || rawItems is! List) throw const FormatException('Not a page');
  final items = [
    for (final item in rawItems)
      if (Json.from(item) case final entry?)
        if (newsArticleFromJson(entry) case final a?) a,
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

/// `list[SourceRead]` → المصادر المفعّلة بس (`is_active`)، بترتيب الخادم.
/// عنصر بلا `key` أو `name` بينرمى، والمفتاح المكرّر كمان. جسم مش قائمة →
/// [FormatException] (خطأ خادم).
List<NewsSourceOption> parseNewsSources(Object? raw) {
  if (raw is! List) throw const FormatException('Not a list');
  final seen = <String>{};
  return [
    for (final item in raw)
      if (Json.from(item) case final json?)
        if ((json.string('key')?.trim(), json.string('name')?.trim(), json.boolean('is_active'))
            case (final key?, final name?, true) when key.isNotEmpty && name.isNotEmpty && seen.add(key))
          NewsSourceOption(key: key, name: name),
  ];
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
    window: MoodWindow.fromApi(json.string('window')),
  );
}

/// مصدر الأخبار والتعليقات - الخادم دايمًا (N1، D0 2: المحاكاة انحذفت؛
/// `/news`, `/news/{id}`, `/news/sentiment`؛ التعليقات: [ThreadedCommentsSource]
/// - `/news/{id}/comments`). الاختبارات: `test/helpers/fake_news_repository.dart`.
abstract interface class NewsRepository implements ThreadedCommentsSource {
  /// صفحة من الأخبار بلغة [languageCode] (الأحدث أول). [source] = مفتاح
  /// مصدر واحد (`GET /news?source=`)، null = كل المصادر
  Future<NewsPage> page({required String languageCode, required int offset, String? source});

  /// المصادر المفعّلة (`GET /news/sources`) لفلتر القائمة
  Future<List<NewsSourceOption>> sources();

  /// خبر واحد - null = مش موجود (404)
  Future<NewsArticle?> article(String id, {required String languageCode});

  /// مزاج آخر 24 ساعة
  Future<MarketMood> mood();
}

/// مصدر الأخبار نفسه: الخادم دايمًا (N1، متل الدخول من R3). اسم `news`
/// ما عاد إلو flag (G1: ما في USE_REAL_API أبدًا).
final newsSourceRepositoryProvider = Provider<NewsRepository>(
  (ref) => ApiNewsRepository(ref.watch(apiClientProvider)),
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
//   GET    /news?language=&limit=&offset=&source=  → Page[ArticleRead]، الأحدث أول
//   GET    /news/sources                        → list[SourceRead] (الفلتر: المفعّلة بس)
//   GET    /news/{id}                           → ArticleRead (404 = مش موجود)
//   GET    /news/sentiment?window=24h           → SentimentAggregate
//   GET    /news/{id}/comments?limit=&offset=   → Page[NewsCommentRead] (الأحدث أول، مع الردود)
//   POST   /news/{id}/comments {body, parent_id?}   → 201 (1–2000 حرف، مستويين)
//   PATCH  /news/comments/{id} {body}           → صاحبه بس (`can_edit`)
//   DELETE /news/comments/{id}                  → 204 (`can_delete`)، ما في استرجاع
// N1: `language` = لغة الواجهة (`en` / `ar`)؛ إذا أول صفحة فاضية بلغة غير
// الإنجليزي، الـ ViewModel بيطلب `en` (NewsViewModel). المزاج ما إلو لغة
// (openapi: `window` + `instrument_id` بس). النص بينعرض كما هو، بدون ترجمة.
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
  bool get supportsRestore => false;

  @override
  int get maxCommentLength => 2000;

  @override
  Future<NewsPage> page({required String languageCode, required int offset, String? source}) {
    final from = offset < 0 ? 0 : offset;
    return _client.get<NewsPage>(
      '/news',
      query: {
        'language': languageCode,
        'limit': pageSize,
        'offset': from,
        if (source != null && source.isNotEmpty) 'source': source,
      },
      decode: (raw) => parseNewsPage(raw, requestedOffset: from),
    );
  }

  @override
  Future<List<NewsSourceOption>> sources() => _client.get<List<NewsSourceOption>>(
        '/news/sources',
        decode: (raw) {
          try {
            return parseNewsSources(raw);
          } on FormatException {
            throw const ApiException(ApiErrorKind.server, message: 'Sources response not a list');
          }
        },
      );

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

  /// Y2 (جواب صاحب الـ backend 2026-12-13): المهمّة بتشتغل كل 5 دقايق؛ 0 / 0 / 0
  /// = ما في أخبار ذهب آخر 24 ساعة (ويكند) → منطلب `window=7d` (موثّق بالعقد).
  /// الـ 7 أيام فشلت = منرجّع الـ 24 ساعة الصفر (الشاشة بتقول "No gold news right now").
  @override
  Future<MarketMood> mood() async {
    final day = await _mood(MoodWindow.day);
    if (day.scored > 0) return day;
    try {
      return await _mood(MoodWindow.week);
    } on ApiException {
      return day;
    }
  }

  Future<MarketMood> _mood(MoodWindow window) => _client.get<MarketMood>(
        '/news/sentiment',
        query: {'window': window.api},
        decode: (raw) {
          final json = Json.from(raw);
          final mood = json == null ? null : marketMoodFromJson(json);
          if (mood == null) throw const ApiException(ApiErrorKind.server, message: 'Sentiment response without overall');
          // الجواب بلا `window` (قديم): النافذة يلي طلبناها
          return json!.string('window') == null
              ? MarketMood(
                  positive: mood.positive,
                  neutral: mood.neutral,
                  negative: mood.negative,
                  meanScore: mood.meanScore,
                  window: window,
                )
              : mood;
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
