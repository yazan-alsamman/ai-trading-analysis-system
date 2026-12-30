import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../app/shell/shell_tab.dart';
import '../../../core/data/low_data_mode.dart';
import '../../../core/data/network_status.dart';
import '../../../core/database/cache_support.dart';
import '../../../providers/locale_provider.dart';
import '../data/caching_news_repository.dart';
import '../data/news_repository.dart';
import '../models/news_models.dart';

/// N1: لغة الرجوع لما أول صفحة بلغة الواجهة فاضية
const String kNewsFallbackLanguage = 'en';

/// ViewModel قائمة News (المزاج لحاله: [newsMoodProvider]).
///
/// - تبديل اللغة بيعيد التحميل.
/// - N1: الطلب بلغة الواجهة؛ أول صفحة فاضية بلغة غير الإنجليزي → طلب واحد
///   بالإنجليزي، والصفحات الجاية بنفس اللغة يلي خدمت ([NewsFeed.language]).
///   السحب للتحديث بيجرّب لغة الواجهة من جديد. بدون اتصال: نفس القاعدة على
///   الكاش (عربي بدون نسخة محفوظة → الإنجليزي المحفوظ).
/// - سحب للتحديث مرتين ورا بعض: نتيجة الطلب الأقدم بتنرمى (عدّاد أجيال).
/// - R6a-news: صفحات ("Show more" → [loadMore])، بدون polling؛ طلب صفحة وحدة
///   بالمرة (ضغطة تانية وهو شغّال بتنتجاهل).
///
/// فلتر المصدر ([newsSourceFilterProvider]): تغييره بيعيد التحميل؛ القائمة
/// المفلترة ما بتنحفظ بالكاش (كل المصادر بس).
class NewsViewModel extends AsyncNotifier<NewsFeed> {
  var _generation = 0;
  bool _loadingMore = false;
  String? _source;

  @override
  Future<NewsFeed> build() {
    final language = ref.watch(localeProvider.select((l) => l.languageCode));
    final repo = ref.watch(newsRepositoryProvider);
    _source = ref.watch(newsSourceFilterProvider);
    // H5b: رجع الاتصال وإحنا على نسخة محفوظة أو حالة الـ offline → تحميل من
    // جديد (بالـ Low data mode بيستنّى لحد ما تبويب Community يبيّن)
    reloadWhenBackOnline(
      ref,
      tab: ShellTab.community,
      needed: () =>
          state.error is NoSavedDataException ||
          (repo is CachingNewsRepository &&
              repo.savedAt[CachingNewsRepository.articlesKey(state.valueOrNull?.language ?? language)] != null),
      reload: () {
        ref.invalidateSelf();
        ref.invalidate(newsMoodProvider);
      },
    );
    _generation++;
    _loadingMore = false;
    return _load(language);
  }

  Future<NewsFeed> _load(String language) async {
    final repo = ref.read(newsRepositoryProvider);
    final (page, served) = await _firstPage(repo, language, _source);
    return NewsFeed(
      articles: page.items,
      hasMore: page.hasMore,
      nextOffset: page.nextOffset,
      language: served,
    );
  }

  /// أول صفحة بلغة الواجهة؛ فاضية (أو بدون اتصال وما في نسخة محفوظة بهاللغة)
  /// ولغة غير الإنجليزي → الإنجليزي مرة وحدة
  static Future<(NewsPage, String)> _firstPage(NewsRepository repo, String language, String? source) async {
    if (language == kNewsFallbackLanguage) {
      return (await repo.page(languageCode: language, offset: 0, source: source), language);
    }
    try {
      final page = await repo.page(languageCode: language, offset: 0, source: source);
      if (page.items.isNotEmpty) return (page, language);
    } on NoSavedDataException {
      // بدون اتصال وما في نسخة بلغة الواجهة: منجرّب الإنجليزي المحفوظ
    }
    return (
      await repo.page(languageCode: kNewsFallbackLanguage, offset: 0, source: source),
      kNewsFallbackLanguage,
    );
  }

  /// بدون اتصال (H5b، فوق الكاش) ما في شي يتحدّث: الشاشة بتقول ليش
  Future<void> refresh() async {
    if (ref.read(newsRepositoryProvider) is CachingNewsRepository &&
        ref.read(networkStatusProvider) == NetworkStatus.offline) {
      throw const NoSavedDataException();
    }
    final generation = ++_generation;
    _loadingMore = false;
    ref.invalidate(newsMoodProvider);
    final feed = await _load(ref.read(localeProvider).languageCode);
    if (generation == _generation) state = AsyncData(feed);
  }

  bool get isLoadingMore => _loadingMore;

  /// الصفحة الجاية بنفس اللغة يلي خدمت (المكرّر بينشال). طلب واحد بالمرة.
  /// الخطأ بيوصل للمنادي (رسالة)، والقائمة بتضل.
  Future<void> loadMore() async {
    final feed = state.valueOrNull;
    if (feed == null || !feed.hasMore || _loadingMore) return;
    _loadingMore = true;
    final generation = _generation;
    try {
      final page = await ref
          .read(newsRepositoryProvider)
          .page(languageCode: feed.language, offset: feed.nextOffset, source: _source);
      final current = state.valueOrNull;
      if (generation != _generation || current == null) return;
      final ids = {for (final a in current.articles) a.id};
      state = AsyncData(current.copyWith(
        articles: [...current.articles, for (final a in page.items) if (ids.add(a.id)) a],
        hasMore: page.hasMore,
        nextOffset: page.nextOffset,
      ));
    } finally {
      if (generation == _generation) _loadingMore = false;
    }
  }

  /// عدد التعليقات بعد إضافة / حذف / Undo (بيتحدّث بالقائمة وبصفحة الخبر سوا)
  void adjustCommentsCount(String articleId, int delta) {
    final feed = state.valueOrNull;
    if (feed == null || delta == 0) return;
    state = AsyncData(feed.copyWith(articles: [
      for (final a in feed.articles) a.id == articleId ? a.withCommentsCount(a.commentsCount + delta) : a,
    ]));
  }
}

final newsViewModelProvider = AsyncNotifierProvider<NewsViewModel, NewsFeed>(NewsViewModel.new);

/// فلتر المصدر بقائمة News: مفتاح المصدر (`SourceRead.key`)، null = كل
/// المصادر. بالذاكرة لهالجلسة بس (ما بينحفظ على الجهاز).
final newsSourceFilterProvider = StateProvider<String?>((ref) => null);

/// المصادر المفعّلة لشرائح الفلتر. فشل أو فاضي = ما في شرائح (القائمة بتضل).
final newsSourcesProvider = FutureProvider<List<NewsSourceOption>>(
  (ref) => ref.watch(newsRepositoryProvider).sources(),
);

/// N1: مزاج السوق (24 ساعة) لحاله: القائمة ما بتستنّاه، وفشله بيخفي السطر
/// بس (قبل كانت القائمة كلها بتستنّى `/news/sentiment` وبتفشل معه). بيتحدّث
/// مع السحب للتحديث ورجوع الاتصال ([NewsViewModel]).
final newsMoodProvider = FutureProvider<MarketMood>((ref) => ref.watch(newsRepositoryProvider).mood());

/// خبر واحد من القائمة (صفحة الخبر) - null لو ما عاد موجود
final newsArticleProvider = Provider.family<NewsArticle?, String>((ref, id) {
  final articles = ref.watch(newsViewModelProvider.select((v) => v.valueOrNull?.articles));
  for (final a in articles ?? const <NewsArticle>[]) {
    if (a.id == id) return a;
  }
  return null;
});

/// صفحة الخبر: من القائمة إذا موجود (بدون طلب)، غير هيك `GET /news/{id}`
/// (رابط قديم، صفحة ما انحمّلت). null = مش موجود.
class NewsArticleDetailViewModel extends AutoDisposeFamilyAsyncNotifier<NewsArticle?, String> {
  bool _fromList = false;

  @override
  Future<NewsArticle?> build(String id) async {
    final fromList = ref.watch(newsArticleProvider(id));
    _fromList = fromList != null;
    if (fromList != null) return fromList;
    // القائمة عم تتحمّل: منستنّاها قبل ما نطلب الخبر لحاله
    NewsFeed? feed;
    try {
      feed = await ref.watch(newsViewModelProvider.future);
    } catch (_) {
      // القائمة فشلت: منجرّب الخبر لحاله
    }
    final listed = ref.read(newsArticleProvider(id));
    _fromList = listed != null;
    if (listed != null) return listed;
    // بدون اتصال: من النسخة المحفوظة باللغة يلي خدمت القائمة
    final ui = ref.watch(localeProvider.select((l) => l.languageCode));
    final language = feed?.language ?? ui;
    return ref.read(newsRepositoryProvider).article(id, languageCode: language);
  }

  /// خبر مش من القائمة: العدد بيتحدّث هون (القائمة بتحدّث حالها)
  void adjustCommentsCount(int delta) {
    final article = state.valueOrNull;
    if (_fromList || article == null || delta == 0) return;
    state = AsyncData(article.withCommentsCount(article.commentsCount + delta));
  }
}

final newsArticleDetailProvider =
    AsyncNotifierProvider.autoDispose.family<NewsArticleDetailViewModel, NewsArticle?, String>(
  NewsArticleDetailViewModel.new,
);
