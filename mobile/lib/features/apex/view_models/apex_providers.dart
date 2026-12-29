import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../data/apex_repository.dart';
import '../models/apex_models.dart';

// ═══════════════════════════════════════════════════════════
// GOLD APEX v5.06 — Riverpod Providers
// ═══════════════════════════════════════════════════════════

final apexOverviewProvider = FutureProvider.autoDispose<ApexOverview>(
  (ref) => ref.watch(apexRepositoryProvider).overview(),
);

final apexOpenSetupsProvider = FutureProvider.autoDispose<List<ApexSetup>>(
  (ref) => ref.watch(apexRepositoryProvider).openSetups(),
);

final apexClosedSetupsProvider = FutureProvider.autoDispose<List<ApexSetup>>(
  (ref) => ref.watch(apexRepositoryProvider).closedSetups(limit: 25),
);

final apexRadarProvider = FutureProvider.autoDispose<ApexRadar>(
  (ref) => ref.watch(apexRepositoryProvider).radar(symbol: 'XAUUSD'),
);

final apexTraderProfileProvider = FutureProvider.autoDispose<ApexTraderProfile>(
  (ref) => ref.watch(apexRepositoryProvider).getTraderProfile(),
);

final apexChatSuggestionsProvider = FutureProvider.autoDispose.family<List<ApexChatSuggestion>, String>(
  (ref, lang) async {
    try {
      return await ref.watch(apexRepositoryProvider).chatSuggestions(language: lang);
    } catch (_) {
      return const [];
    }
  },
);

/// Checks whether GOLD APEX endpoints are active on the connected backend.
final apexAvailableProvider = FutureProvider.autoDispose<bool>((ref) async {
  try {
    final ov = await ref.watch(apexOverviewProvider.future);
    return ov.enabled;
  } catch (_) {
    return false;
  }
});
