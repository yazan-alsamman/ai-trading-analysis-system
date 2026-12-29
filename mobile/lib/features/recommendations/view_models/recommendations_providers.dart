import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/database/user_cache_guard.dart';
import '../../markets/data/instrument_resolver.dart';
import '../../markets/models/market_models.dart';
import '../../signals/view_models/ai_setups_view_model.dart';
import '../../strategy_lab/view_models/strategy_lab_providers.dart';
import '../../strategy_signals/view_models/strategy_activations_view_model.dart';
import '../data/recommendations_repository.dart';
import '../models/recommendation_models.dart';
import '../models/recommendations_failure.dart';

// MOBILE-08: حالة «مقترحات لك». الخطأ دايمًا [RecommendationsFailure].

/// اقتراحاتي (الأعلى درجة أول). قسم التبويب والشاشة الكاملة بيشاركوها.
final recommendationsProvider = FutureProvider.autoDispose<List<Recommendation>>((ref) async {
  ref.watch(cacheOwnerProvider);
  final repo = ref.watch(recommendationsRepositoryProvider);
  try {
    return await repo.mine();
  } catch (error) {
    throw recommendationsFailureFrom(error);
  }
});

/// نص الحالة الفاضية: «أعلمني بفرص الذهب الجديدة» شغّال؟ null = مش معروف (لسّا
/// بيحمّل، فشل، أو ما في ذهب)، فما منقول للمستخدم يشغّله وهو شغّال.
final recoFollowOnProvider = Provider.autoDispose<bool?>((ref) {
  final symbols = ref.watch(aiSetupSymbolsProvider);
  if (symbols.isEmpty) return null;
  return ref.watch(aiFollowViewModelProvider(symbols.first)).valueOrNull;
});

/// في استراتيجية مفعّلة (شغّالة)؟ null = مش معروف (منذكر التفعيل بس لما منعرف إنو ما في).
final recoHasActiveStrategyProvider = Provider.autoDispose<bool?>(
  (ref) => ref.watch(strategyActivationsProvider).valueOrNull?.any((a) => a.isActive),
);

/// إطار كتلة «استراتيجيات تناسب السوق الآن» (بيبلّش بإطار المختبر)
final strategyFitTimeframeProvider = StateProvider.autoDispose<Timeframe>(
  (ref) => ref.read(strategyLabSettingsProvider).timeframe,
);

/// ترتيب الاستراتيجيات على الذهب بإطار. الذهب مش محلول = قائمة فاضية.
final strategyFitsProvider = FutureProvider.autoDispose.family<List<StrategyFit>, Timeframe>((ref, timeframe) async {
  ref.watch(cacheOwnerProvider);
  final repo = ref.watch(recommendationsRepositoryProvider);
  try {
    final gold = await ref.watch(goldInstrumentProvider.future);
    if (gold == null) return const [];
    return await repo.strategies(instrumentId: gold.id, timeframe: timeframe.apiValue);
  } catch (error) {
    throw recommendationsFailureFrom(error);
  }
});
