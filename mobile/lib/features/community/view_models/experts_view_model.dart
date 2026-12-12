import 'package:flutter/foundation.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../app/shell/shell_tab.dart';
import '../../../core/data/low_data_mode.dart';
import '../../../core/data/network_status.dart';
import '../data/experts_repository.dart';
import '../models/expert.dart';

/// أول تحميل للخبراء بدون اتصال (بيرجع يحمّل لحالو لما يرجع الاتصال)
final class ExpertsListOfflineException implements Exception {
  const ExpertsListOfflineException();
}

/// القائمة المحمّلة + الصفحات (نفس قواعد N1 / R6b)
@immutable
final class ExpertsFeed {
  const ExpertsFeed({
    required this.items,
    required this.hasMore,
    required this.nextOffset,
    this.loadingMore = false,
    this.loadMoreFailed = false,
  });

  final List<Expert> items;
  final bool hasMore;
  final int nextOffset;
  final bool loadingMore;

  /// آخر "صفحة كمان" فشلت: ما في طلب تلقائي تاني، "Try again" بس
  final bool loadMoreFailed;

  ExpertsFeed copyWith({List<Expert>? items, bool? hasMore, int? nextOffset, bool? loadingMore, bool? loadMoreFailed}) =>
      ExpertsFeed(
        items: items ?? this.items,
        hasMore: hasMore ?? this.hasMore,
        nextOffset: nextOffset ?? this.nextOffset,
        loadingMore: loadingMore ?? this.loadingMore,
        loadMoreFailed: loadMoreFailed ?? this.loadMoreFailed,
      );
}

/// قائمة الخبراء (R8، الخادم دايمًا): صفحة أولى، [loadMore] قرب الآخر (طلب
/// واحد بنفس الوقت، المكرّر بينشال)، [refresh] بالسحب (الأقدم بينرمى).
class ExpertsViewModel extends AsyncNotifier<ExpertsFeed> {
  var _generation = 0;

  ExpertsRepository get _repo => ref.read(expertsRepositoryProvider);

  @override
  Future<ExpertsFeed> build() async {
    final repo = ref.watch(expertsRepositoryProvider);
    reloadWhenBackOnline(
      ref,
      tab: ShellTab.community,
      needed: () => state.error is ExpertsListOfflineException,
      reload: ref.invalidateSelf,
    );
    ++_generation;
    _requireOnline();
    final page = await repo.page(offset: 0);
    return ExpertsFeed(items: _unique(page.items), hasMore: page.hasMore, nextOffset: page.nextOffset);
  }

  static List<Expert> _unique(Iterable<Expert> list) {
    final ids = <String>{};
    return [for (final e in list) if (ids.add(e.id)) e];
  }

  void _requireOnline() {
    if (ref.read(networkStatusProvider) == NetworkStatus.offline) throw const ExpertsListOfflineException();
  }

  Future<void> refresh() async {
    _requireOnline();
    final generation = ++_generation;
    final page = await _repo.page(offset: 0);
    if (generation != _generation) return;
    state = AsyncData(ExpertsFeed(items: _unique(page.items), hasMore: page.hasMore, nextOffset: page.nextOffset));
  }

  /// الصفحة الجاية (مرة وحدة بنفس الوقت). صفحة كل عناصرها مكرّرة / انرمت →
  /// الجاية فورًا (لحد 3). الفشل = [ExpertsFeed.loadMoreFailed].
  Future<void> loadMore() async {
    final feed = state.valueOrNull;
    if (feed == null || !feed.hasMore || feed.loadingMore) return;
    final generation = _generation;
    state = AsyncData(feed.copyWith(loadingMore: true, loadMoreFailed: false));
    try {
      _requireOnline();
      var offset = feed.nextOffset;
      for (var attempt = 0; attempt < 3; attempt++) {
        final page = await _repo.page(offset: offset);
        if (generation != _generation) return;
        final current = state.valueOrNull ?? feed;
        final ids = {for (final e in current.items) e.id};
        final added = [for (final e in page.items) if (ids.add(e.id)) e];
        offset = page.nextOffset;
        final done = added.isNotEmpty || !page.hasMore || attempt == 2;
        state = AsyncData(current.copyWith(
          items: added.isEmpty ? null : [...current.items, ...added],
          hasMore: page.hasMore,
          nextOffset: page.nextOffset,
          loadingMore: !done,
        ));
        if (done) return;
      }
    } catch (_) {
      if (generation != _generation) return;
      final current = state.valueOrNull ?? feed;
      state = AsyncData(current.copyWith(loadingMore: false, loadMoreFailed: true));
    }
  }
}

final expertsViewModelProvider = AsyncNotifierProvider<ExpertsViewModel, ExpertsFeed>(ExpertsViewModel.new);
