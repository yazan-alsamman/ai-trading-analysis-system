import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/database/user_cache_guard.dart';
import '../../markets/data/instrument_resolver.dart';
import '../../markets/models/market_models.dart';
import '../../strategy_lab/view_models/strategy_lab_providers.dart';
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
