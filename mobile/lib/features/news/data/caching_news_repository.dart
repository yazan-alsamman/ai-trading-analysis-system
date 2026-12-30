import 'dart:convert';

import 'package:drift/drift.dart';

import '../../../core/data/json.dart';
import '../../../core/database/app_database.dart';
import '../../../core/database/app_database_holder.dart';
import '../../../core/database/cache_support.dart';
import '../../comments/data/comments_source.dart';
import '../../comments/models/comment.dart';
import '../../markets/data/market_cache.dart';
import '../models/news_models.dart';
import 'news_repository.dart';

/// خبر → شكل `ArticleRead` (حتى يرجع من [newsArticleFromJson] نفسه)
Map<String, Object?> newsArticleToJson(NewsArticle a) => {
      'id': a.id,
      'source': {'name': a.source},
      'url': a.url,
      'title': a.title,
      'summary': a.summary,
      'published_at': a.publishedAt.toUtc().toIso8601String(),
      'instruments': [for (final s in a.symbols) {'symbol': s}],
      'comments_count': a.commentsCount,
      // حلّلها الخادم بقيمة ما منعرفها → label null (بتضل بدون شارة)
      'sentiment': a.analysed ? {'label': a.sentiment?.name} : null,
    };

/// مزاج السوق → شكل `SentimentAggregate`
Map<String, Object?> marketMoodToJson(MarketMood m) => {
      'window': m.window.api,
      'overall': {
        'positive': m.positive,
        'neutral': m.neutral,
        'negative': m.negative,
        'mean_score': m.meanScore,
      },
    };

T? _decode<T>(String payload, T? Function(Json json) map) {
  try {
    final json = Json.from(jsonDecode(payload));
    return json == null ? null : map(json);
  } on FormatException {
    return null;
  }
}

/// H5b: آخر قائمة أخبار لكل لغة + آخر مزاج سوق (جدول `cached_news`). القائمة
/// بتنكتب كلها بـ transaction وحدة (بتحلّ محل القديمة، أول [maxArticles] بس).
/// الأخبار مش خاصة بمستخدم.
///
/// R6a-news: عمود `language` بيحمل المصدر كمان (`real:en`، والمزاج `real:`)
/// بدون migration. N1: الأخبار حقيقية دايمًا، فبس `real:` بينقرا: صفوف `sim:`
/// القديمة والصفوف الأقدم (`en`، والمزاج `''`) ما بتنقرا أبدًا. اللغة بالمفتاح
/// = اللغة يلي خدمها الخادم (`real:en` بعد الرجوع للإنجليزي).
class NewsCache {
  NewsCache(this._db, {this.maxArticles = 50});

  final AppDatabaseHolder _db;
  final int maxArticles;

  static const String _article = 'article';
  static const String _mood = 'mood';

  Future<void> saveArticles(String language, List<NewsArticle> articles, DateTime at) =>
      _db.run((db) => db.transaction(() async {
            await (db.delete(db.cachedNews)..where((n) => n.language.equals(language) & n.kind.equals(_article))).go();
            final ms = at.toUtc().millisecondsSinceEpoch;
            await db.batch((b) {
              b.insertAll(db.cachedNews, [
                for (final (i, a) in articles.take(maxArticles).indexed)
                  CachedNewsCompanion.insert(
                    language: language,
                    kind: _article,
                    id: a.id,
                    position: i,
                    payload: jsonEncode(newsArticleToJson(a)),
                    savedAt: ms,
                  ),
              ]);
            });
            await db.into(db.cacheMeta).insertOnConflictUpdate(
                  CacheMetaCompanion.insert(key: 'news:$language', updatedAt: ms),
                );
          }));

  /// [language] = مفتاح الكاش (`real:<lang>`)
  Future<Cached<List<NewsArticle>>?> readArticles(String language) => _db.run((db) async {
        final meta = await (db.select(db.cacheMeta)..where((m) => m.key.equals('news:$language'))).getSingleOrNull();
        if (meta == null) return null;
        final rows = await (db.select(db.cachedNews)
              ..where((n) => n.language.equals(language) & n.kind.equals(_article))
              ..orderBy([(n) => OrderingTerm.asc(n.position)]))
            .get();
        return Cached(
          [
            for (final r in rows)
              if (_decode(r.payload, newsArticleFromJson) case final a?) a,
          ],
          DateTime.fromMillisecondsSinceEpoch(meta.updatedAt, isUtc: true),
        );
      });

  /// [source] = `real` (العمود `language` = `<source>:`)
  Future<void> saveMood(MarketMood mood, DateTime at, {required String source}) =>
      _db.run((db) => db.into(db.cachedNews).insertOnConflictUpdate(
        CachedNewsCompanion.insert(
          language: '$source:',
          kind: _mood,
          id: 'overall',
          position: 0,
          payload: jsonEncode(marketMoodToJson(mood)),
          savedAt: at.toUtc().millisecondsSinceEpoch,
        ),
      ));

  Future<Cached<MarketMood>?> readMood({required String source}) => _db.run((db) async {
        final row = await (db.select(db.cachedNews)
              ..where((n) => n.language.equals('$source:') & n.kind.equals(_mood) & n.id.equals('overall')))
            .getSingleOrNull();
        final mood = row == null ? null : _decode(row.payload, marketMoodFromJson);
        return mood == null ? null : Cached(mood, DateTime.fromMillisecondsSinceEpoch(row!.savedAt, isUtc: true));
      });

  /// عدد الأخبار المحفوظة للغة (الاختبارات)
  Future<int> count(String language) => _db.run((db) async =>
      (await (db.select(db.cachedNews)..where((n) => n.language.equals(language) & n.kind.equals(_article))).get())
          .length);
}

/// H5b: Decorator فوق أي [NewsRepository] - نفس نمط H5a. الأخبار والمزاج
/// بينحفظوا وبيرجعوا من الكاش بدون اتصال أو لما المصدر يفشل. التعليقات
/// (قراءة وكتابة) بتروح للمصدر دايمًا: بدون اتصال الشاشة بتقول إنها بدها اتصال.
class CachingNewsRepository with BackgroundCacheWrites implements NewsRepository {
  CachingNewsRepository({
    required this.source,
    required this.cache,
    required this.isOffline,
    DateTime Function()? clock,
  }) : _clock = clock ?? DateTime.now;

  /// R6a-news: مفتاح المصدر بالكاش (N1: الخادم بس؛ `sim:` القديم ما بينقرا)
  static const realSourceKey = 'real';

  final NewsRepository source;

  /// مفتاح المصدر بالكاش
  String get sourceKey => realSourceKey;

  /// مفتاح الكاش (عمود `language`): `real:<lang>` - [languageCode] = اللغة المطلوبة
  String cacheLanguage(String languageCode) => '$sourceKey:$languageCode';
  final NewsCache cache;
  final bool Function() isOffline;
  final DateTime Function() _clock;

  /// `articles:<lang>` / `mood` → وقت النسخة المحفوظة المعروضة
  final SavedAtTracker savedAt = SavedAtTracker();

  static String articlesKey(String language) => 'articles:$language';

  static const String moodKey = 'mood';

  @override
  String get cacheLabel => 'NewsCache';

  @override
  bool get supportsRestore => source.supportsRestore;

  @override
  int get maxCommentLength => source.maxCommentLength;

  /// الصفحة الأولى بس بتنحفظ؛ بدون اتصال (أو المصدر فشل) → المحفوظة، بدون صفحات كمان
  ///
  /// فلتر مصدر ([source] مش null): من المصدر مباشرة، بدون كاش (الكاش لكل المصادر بس)
  @override
  Future<NewsPage> page({required String languageCode, required int offset, String? source}) async {
    if (source != null) return this.source.page(languageCode: languageCode, offset: offset, source: source);
    if (offset > 0) return this.source.page(languageCode: languageCode, offset: offset);
    final key = articlesKey(languageCode);
    final cacheKey = cacheLanguage(languageCode);
    Future<NewsPage> fromCache(Object error) async {
      final cached = await readSafely(() => cache.readArticles(cacheKey));
      if (cached == null) throw error;
      savedAt.served([key], cached.updatedAt);
      return NewsPage(items: cached.value, hasMore: false, nextOffset: cached.value.length);
    }

    if (isOffline()) return fromCache(const NoSavedDataException());
    try {
      final first = await this.source.page(languageCode: languageCode, offset: 0);
      savedAt.live([key]);
      writeInBackground(() => cache.saveArticles(cacheKey, first.items, _clock()));
      return first;
    } catch (error) {
      return fromCache(error);
    }
  }

  /// بدون اتصال → من القائمة المحفوظة (نفس المصدر)، وإلا من المصدر
  /// المصادر ما بتنحفظ: بدون اتصال الفلتر ما بيطلع
  @override
  Future<List<NewsSourceOption>> sources() => source.sources();

  @override
  Future<NewsArticle?> article(String id, {required String languageCode}) async {
    Future<NewsArticle?> fromCache(Object error) async {
      final cached = await readSafely(() => cache.readArticles(cacheLanguage(languageCode)));
      for (final a in cached?.value ?? const <NewsArticle>[]) {
        if (a.id == id) return a;
      }
      throw error;
    }

    if (isOffline()) return fromCache(const NoSavedDataException());
    try {
      return await source.article(id, languageCode: languageCode);
    } catch (error) {
      return fromCache(error);
    }
  }

  @override
  Future<MarketMood> mood() async {
    Future<MarketMood> fromCache(Object error) async {
      final cached = await readSafely(() => cache.readMood(source: sourceKey));
      if (cached == null) throw error;
      savedAt.served([moodKey], cached.updatedAt);
      return cached.value;
    }

    if (isOffline()) return fromCache(const NoSavedDataException());
    try {
      final mood = await source.mood();
      savedAt.live([moodKey]);
      writeInBackground(() => cache.saveMood(mood, _clock(), source: sourceKey));
      return mood;
    } catch (error) {
      return fromCache(error);
    }
  }

  @override
  Future<List<Comment>> comments(String articleId, {required String languageCode}) =>
      source.comments(articleId, languageCode: languageCode);

  @override
  Future<CommentsPage> commentsPage(String articleId, {required String languageCode, required int offset}) =>
      source.commentsPage(articleId, languageCode: languageCode, offset: offset);

  @override
  Future<Comment> addComment(String articleId, String body) => source.addComment(articleId, body);

  @override
  Future<Comment> postComment(String articleId, String body, {String? parentId}) =>
      source.postComment(articleId, body, parentId: parentId);

  @override
  Future<Comment> editComment(String articleId, String commentId, String body) =>
      source.editComment(articleId, commentId, body);

  @override
  Future<void> deleteComment(String articleId, String commentId) => source.deleteComment(articleId, commentId);

  @override
  Future<void> restoreComment(String articleId, String commentId) => source.restoreComment(articleId, commentId);
}
