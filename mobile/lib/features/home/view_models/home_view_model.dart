import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../markets/data/instrument_resolver.dart';
import '../../markets/data/market_providers.dart';
import '../../markets/models/instrument_catalog.dart';
import '../../markets/models/market_models.dart';
import '../../markets/view_models/market_view_model.dart';
import '../../signals/view_models/ai_setups_view_model.dart';

/// G2: ViewModel الـ Home = شاشة الذهب. الذهب من الخادم (null = ما انعرض:
/// حالة "Gold isn’t available right now" الهادية من G1)، والسحب للتحديث.
///
/// - تحديثين ورا بعض: نتيجة الأقدم بتنرمى (رقم جيل)، فما بترجع بيانات قديمة.
/// - تحديث فاشل بيخلّي البيانات الحالية ظاهرة وبيرمي الخطأ للشاشة (snackbar).
class HomeGoldViewModel extends AsyncNotifier<Instrument?> {
  int _generation = 0;

  @override
  Future<Instrument?> build() async => goldOf(await ref.watch(instrumentsProvider.future));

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
    final gold = goldOf(instruments);
    if (gold != null) {
      // الرسم بإطاره الحالي من الخادم من جديد (بيضل ظاهر لحد ما يوصل)
      final timeframe = ref.read(marketViewModelProvider(gold.symbol)).timeframe;
      ref.invalidate(liveCandlesProvider((gold.symbol, timeframe)));
      if (ref.exists(aiSetupsStoreProvider)) {
        ref.read(aiSetupsStoreProvider.notifier).refresh().ignore();
      }
    }
    state = AsyncData(gold);
  }

  Future<void> retry() async {
    retryInstrumentResolution(ref);
    ref.invalidate(instrumentsProvider);
    ref.invalidateSelf();
    await future;
  }
}

/// الذهب من قائمة الأدوات المحلولة (G1: الأداة الوحيدة)
Instrument? goldOf(List<Instrument> instruments) {
  for (final i in instruments) {
    if (i.symbol == kGoldSymbol) return i;
  }
  return null;
}

final homeGoldViewModelProvider = AsyncNotifierProvider<HomeGoldViewModel, Instrument?>(HomeGoldViewModel.new);
