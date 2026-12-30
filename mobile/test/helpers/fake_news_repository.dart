// N1: أخبار وهمية للاختبارات بس (D0 2: المحاكاة انحذفت من lib/، الأخبار حقيقية
// دايمًا). 4 أخبار ثابتة (نص إنجليزي / عربي حسب اللغة المطلوبة)، تعليقات
// تجريبية، وتعليقات المستخدم بالذاكرة. كل شي بيمرق بالـ mappers الحقيقية
// (`newsArticleFromJson`, `marketMoodFromJson`, `commentFromJson`) بشكل الخادم.

import 'package:trading_app/core/data/json.dart';
import 'package:trading_app/features/comments/data/comments_source.dart';
import 'package:trading_app/features/comments/models/comment.dart';
import 'package:trading_app/features/news/data/news_repository.dart';
import 'package:trading_app/features/news/models/news_models.dart';

class FakeNewsRepository implements NewsRepository {
  FakeNewsRepository({DateTime Function()? clock, this.latency = Duration.zero}) : _clock = clock ?? DateTime.now;

  final DateTime Function() _clock;
  final Duration latency;
  late final DateTime _created = _clock().toUtc();

  /// اللغات يلي طلبتها الاختبارات (`page`)
  final requestedLanguages = <String>[];

  /// فلتر المصدر بكل طلب `page` (null = كل المصادر)
  final requestedSources = <String?>[];

  /// جواب `sources()`؛ [sourcesError] مش null = بيفشل
  List<NewsSourceOption> sourceOptions = const [
    NewsSourceOption(key: 'forexlive', name: 'ForexLive'),
    NewsSourceOption(key: 'kitco news', name: 'Kitco News'),
  ];
  Object? sourcesError;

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

  /// (العنوان، الملخص) لكل لغة
  static const Map<String, Map<String, (String, String)>> _texts = {
    'en': {
      'fed-rate-decision': ('Federal Reserve Announces Interest Rate Decision', 'The Fed has decided to maintain current interest rates at 5.25-5.50% amid ongoing inflation concerns.'),
      'ecb-rate-cuts': ('ECB Signals Cautious Approach to Future Rate Cuts', 'European Central Bank officials hint at a slower pace of monetary easing as inflation remains above target.'),
      'gold-prices-steady': ('Gold Prices Steady Ahead of Jobs Report', 'Gold trades in a tight range as investors await the upcoming non-farm payrolls report for further direction.'),
      'uk-retail-sales': ('UK Retail Sales Beat Expectations in Latest Data', 'Stronger-than-expected consumer spending data offers modest support to the British pound against major peers.'),
    },
    'ar': {
      'fed-rate-decision': ('الاحتياطي الفيدرالي يعلن قرار سعر الفائدة', 'قرر الفيدرالي الإبقاء على أسعار الفائدة الحالية عند 5.25-5.50% وسط مخاوف مستمرة من التضخم.'),
      'ecb-rate-cuts': ('البنك المركزي الأوروبي يشير لنهج حذر تجاه خفض الفائدة', 'مسؤولو البنك المركزي الأوروبي يلمّحون لوتيرة أبطأ من التيسير النقدي مع بقاء التضخم فوق المستهدف.'),
      'gold-prices-steady': ('أسعار الذهب مستقرة قبل تقرير الوظائف', 'الذهب يتداول ضمن نطاق ضيق مع ترقب المستثمرين لتقرير الوظائف غير الزراعية القادم لمزيد من الاتجاه.'),
      'uk-retail-sales': ('مبيعات التجزئة البريطانية تتجاوز التوقعات بأحدث البيانات', 'بيانات إنفاق استهلاكي أقوى من المتوقع تقدم دعمًا معتدلًا للجنيه الإسترليني مقابل العملات الرئيسية.'),
    },
  };

  static const Map<String, List<String>> _commentTexts = {
    'en': ['This was expected, market already priced it in.', 'Curious how this affects EUR/USD next week.', 'Gold barely reacted, honestly surprised.', 'Good breakdown, thanks for sharing!', 'I\'m staying cautious until the next session.'],
    'ar': ['هذا كان متوقعًا، السوق سعّرها مسبقًا.', 'أتساءل كيف سيؤثر هذا على EUR/USD الأسبوع القادم.', 'الذهب بالكاد تفاعل، صراحة متفاجئ.', 'تحليل جيد، شكرًا للمشاركة!', 'سأبقى حذرًا حتى الجلسة القادمة.'],
  };

  static const _authors = ['Ahmad_Trader', 'Sara.Fx', 'GoldBull22', 'Khaled_M', 'Nour_Invest'];

  static Map<String, (String, String)> _textsFor(String languageCode) => _texts[languageCode] ?? _texts['en']!;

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
  bool get supportsRestore => true;

  @override
  int get maxCommentLength => 2000;

  /// كل الأخبار بصفحة وحدة
  @override
  Future<NewsPage> page({required String languageCode, required int offset, String? source}) async {
    requestedLanguages.add(languageCode);
    requestedSources.add(source);
    final all = offset > 0 ? const <NewsArticle>[] : await _list(languageCode);
    final items = source == null ? all : [for (final a in all) if (a.source.toLowerCase() == source) a];
    return NewsPage(items: items, hasMore: false, nextOffset: items.length);
  }

  @override
  Future<List<NewsSourceOption>> sources() async {
    await _wait();
    if (sourcesError case final error?) throw error;
    return sourceOptions;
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
    final texts = _textsFor(languageCode);
    return mapValid(
      [
        for (final a in _articles)
          {
            'id': a.id,
            'source': {'key': a.source.toLowerCase(), 'name': a.source},
            'url': 'https://example.com/news/${a.id}',
            'title': texts[a.id]!.$1,
            'summary': texts[a.id]!.$2,
            'language': languageCode,
            'published_at': _created.subtract(a.age).toIso8601String(),
            'sentiment': {'label': a.sentiment, 'score': a.score, 'model': 'finbert'},
            'instruments': [for (final s in a.symbols) {'symbol': s, 'relevance': 1.0}],
            'comments_count': _count(a),
          },
      ],
      (m) => newsArticleFromJson(Json(m)),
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
    final texts = _commentTexts[languageCode] ?? _commentTexts['en']!;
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
  Future<void> deleteComment(String articleId, String commentId) async => (_deleted[articleId] ??= {}).add(commentId);

  @override
  Future<void> restoreComment(String articleId, String commentId) async => _deleted[articleId]?.remove(commentId);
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
