import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../markets/data/instrument_resolver.dart';
import '../../markets/data/market_providers.dart';
import '../../markets/models/market_models.dart';

/// ViewModel قائمة المتابعة بالـ Home: الأدوات بالترتيب، والسحب للتحديث.
///
/// - كل صف بيقرأ سعره ورسمه من providers صغيرة خاصة فيه، فنبضة
///   سعر بتعيد بناء صف واحد بس.
/// - تحديثين ورا بعض: نتيجة الأقدم بتنرمى (رقم جيل)، فما بترجع بيانات قديمة.
/// - تحديث فاشل بيخلّي البيانات الحالية ظاهرة وبيرمي الخطأ للشاشة (snackbar).
class WatchlistViewModel extends AsyncNotifier<List<Instrument>> {
  int _generation = 0;

  @override
  Future<List<Instrument>> build() => ref.watch(instrumentsProvider.future);

  Future<void> refresh() async {
    final generation = ++_generation;
    // R4: سحب = بيانات جديدة من الخادم (مش النتيجة المحفوظة لدقيقة)، وحلّ
    // الأدوات بينعاد إذا آخر مرة فشل (بعد 429 منستنى Retry-After)
    ref.read(realCandleRequestsProvider).expire();
    retryInstrumentResolution(ref);
    final repo = ref.read(marketDataRepositoryProvider);
    final (instruments, _) = await (
      repo.instruments(),
      ref.read(liveQuotesProvider.notifier).refresh(),
    ).wait;
    if (generation != _generation) return; // في تحديث أحدث
    ref.invalidate(sparklineProvider);
    state = AsyncData(instruments);
  }

  Future<void> retry() async {
    retryInstrumentResolution(ref);
    ref.invalidate(instrumentsProvider);
    ref.invalidateSelf();
    await future;
  }
}

final watchlistViewModelProvider =
    AsyncNotifierProvider<WatchlistViewModel, List<Instrument>>(WatchlistViewModel.new);

/// الأدوات يلي بتبيّن بالـ Home (G1: الذهب بس، من الخادم؛ ما عاد في مساحات عمل).
final homeWatchlistProvider = Provider<AsyncValue<List<Instrument>>>(
  (ref) => ref.watch(watchlistViewModelProvider),
);
