import 'dart:async' as async;

import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../app/shell/shell_tab.dart';
import '../../../core/data/low_data_mode.dart';
import '../../../core/data/network_status.dart';
import '../../../core/database/cache_support.dart';
import '../../../providers/locale_provider.dart';
import '../data/caching_news_repository.dart';
import '../data/news_repository.dart';
import '../models/news_models.dart';

/// ViewModel قسم News: الأخبار + مزاج السوق مع بعض.
///
/// - تبديل اللغة بيعيد التحميل (العناوين من الخادم بلغة الحساب).
/// - سحب للتحديث مرتين ورا بعض: نتيجة الطلب الأقدم بتنرمى (عدّاد أجيال).
/// - R6a-news: صفحات ("Show more" → [loadMore])، بدون polling.
class NewsViewModel extends AsyncNotifier<NewsFeed> {
  var _generation = 0;
  bool _loadingMore = false;

  @override
  Future<NewsFeed> build() {
    final language = ref.watch(localeProvider.select((l) => l.languageCode));
    final repo = ref.watch(newsRepositoryProvider);
    // H5b: رجع الاتصال وإحنا على نسخة محفوظة أو حالة الـ offline → تحميل من
    // جديد (بالـ Low data mode بيستنّى لحد ما تبويب Community يبيّن)
    reloadWhenBackOnline(
      ref,
      tab: ShellTab.community,
      needed: () =>
          state.error is NoSavedDataException ||
          (repo is CachingNewsRepository && repo.savedAt[CachingNewsRepository.articlesKey(language)] != null),
      reload: ref.invalidateSelf,
    );
    _generation++;
    return _load(language);
  }

  Future<NewsFeed> _load(String language) async {
    final repo = ref.read(newsRepositoryProvider);
    try {
      final (page, mood) = await (repo.page(languageCode: language, offset: 0), repo.mood()).wait;
      return NewsFeed(
        articles: page.items,
        mood: mood,
        hasMore: page.hasMore,
        nextOffset: page.nextOffset,
        simulated: repo.isSimulated,
      );
    } on ParallelWaitError catch (e) {
      // أول خطأ حقيقي (مثلًا [NoSavedDataException] بدون اتصال) بدل الغلاف
      // (`AsyncError` تبع dart:async، مش تبع Riverpod)
      if (e.errors case (final async.AsyncError? a, final async.AsyncError? b) when (a ?? b) != null) {
        final first = (a ?? b)!;
        Error.throwWithStackTrace(first.error, first.stackTrace);
      }
      rethrow;
    }
  }

  /// بدون اتصال (H5b، فوق الكاش) ما في شي يتحدّث: الشاشة بتقول ليش
  Future<void> refresh() async {
    if (ref.read(newsRepositoryProvider) is CachingNewsRepository &&
        ref.read(networkStatusProvider) == NetworkStatus.offline) {
      throw const NoSavedDataException();
    }
    final generation = ++_generation;
    final feed = await _load(ref.read(localeProvider).languageCode);
    if (generation == _generation) state = AsyncData(feed);
  }

  bool get isLoadingMore => _loadingMore;

  /// الصفحة الجاية (المكرّر بينشال). الخطأ بيوصل للمنادي (رسالة)، والقائمة بتضل.
  Future<void> loadMore() async {
    final feed = state.valueOrNull;
    if (feed == null || !feed.hasMore || _loadingMore) return;
    _loadingMore = true;
    final generation = _generation;
    try {
      final page = await ref
          .read(newsRepositoryProvider)
          .page(languageCode: ref.read(localeProvider).languageCode, offset: feed.nextOffset);
      final current = state.valueOrNull;
      if (generation != _generation || current == null) return;
      final ids = {for (final a in current.articles) a.id};
      state = AsyncData(current.copyWith(
        articles: [...current.articles, for (final a in page.items) if (ids.add(a.id)) a],
        hasMore: page.hasMore,
        nextOffset: page.nextOffset,
      ));
    } finally {
      _loadingMore = false;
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
    try {
      await ref.watch(newsViewModelProvider.future);
    } catch (_) {
      // القائمة فشلت: منجرّب الخبر لحاله
    }
    final listed = ref.read(newsArticleProvider(id));
    _fromList = listed != null;
    if (listed != null) return listed;
    final language = ref.watch(localeProvider.select((l) => l.languageCode));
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
