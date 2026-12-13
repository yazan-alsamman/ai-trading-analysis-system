import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/data/network_status.dart';
import '../../../core/format/formatters.dart';
import '../../../l10n/app_localizations.dart';
import '../data/market_status.dart';
import '../models/market_models.dart';
import 'last_updated_line.dart';
import 'market_status_pill.dart';

// ═══════════════════════════════════════════════════════════
// G2: قاعدة البيانات القديمة لكل عرض لسعر الذهب (قرار المستخدم 2026-12-13،
// شافها عالموبايل: "Last updated" + "Old data" تحت "Market closed" زيادة):
// - السوق مسكّر (متصل): الشارة + "Opens …" بس.
// - السوق مفتوح والسعر قديم (متصل): شارة "Delayed" لحالها بتشرح.
// - بلا اتصال (أي حالة): "Last updated <الوقت>" (توقيت الجهاز، لغة التطبيق)
//   حتى يعرف المستخدم عمر السعر المحفوظ.
// - شارة "Old data" ما بتطلع أبدًا على سعر الذهب.
// ═══════════════════════════════════════════════════════════

/// بلا اتصال = "Last updated" تحت السعر (القاعدة فوق)
bool goldShowsLastUpdated(WidgetRef ref) => ref.watch(networkStatusProvider) == NetworkStatus.offline;

/// "Last updated 14:05" بلا "Old data" - بلا اتصال بس، وإلا ولا شي
class GoldLastUpdated extends ConsumerWidget {
  const GoldLastUpdated({super.key, required this.updatedAt});

  final DateTime? updatedAt;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final at = updatedAt;
    if (at == null || !goldShowsLastUpdated(ref)) return const SizedBox.shrink();
    return LastUpdatedLine(updatedAt: at, showOldTag: false);
  }
}

/// النص المسموع لكرت الذهب (عقدة وحدة): "Gold, 3,731.27 US dollars, up 1.33
/// percent in 24 hours, Market closed, opens Monday 02:00" (+ "Last updated …"
/// بلا اتصال). سعر لسّا ما وصل = الاسم + الحالة بس.
String goldSpokenSummary(
  BuildContext context,
  AppLocalizations l10n, {
  required Instrument instrument,
  required Quote? quote,
  required MarketStatus? status,
  required bool offline,
  required DateTime now,
}) {
  final parts = <String>[l10n.goldName];
  if (quote != null) {
    parts
      ..add(l10n.goldPriceSpoken(Formatters.grouped(quote.price, decimals: instrument.precision)))
      ..add(change24hSpoken(l10n, quote.changePercent));
  }
  if (status != null) {
    parts.add(switch (status.kind) {
      MarketStatusKind.live => l10n.feedLive,
      MarketStatusKind.delayed => l10n.feedDelayed,
      MarketStatusKind.closed => l10n.feedMarketClosed,
    });
    final opensAt = status.isClosed ? status.opensAt : null;
    if (opensAt != null) {
      final (day, time) = marketOpensParts(l10n, opensAt);
      parts.add(l10n.marketOpensSpoken(day, time));
    }
  }
  if (offline && quote != null) {
    parts.add(l10n.lastUpdated(LastUpdatedLine.format(context, quote.time, now)));
  }
  return parts.join(', ');
}

/// "up 1.33 percent in 24 hours" / "down …" / "unchanged in 24 hours" (نفس تدوير DirectionText)
String change24hSpoken(AppLocalizations l10n, double changePercent) {
  final abs = changePercent.abs().toStringAsFixed(2);
  if (double.parse(abs) == 0) return l10n.change24hSpokenFlat;
  return changePercent > 0 ? l10n.change24hSpokenUp(abs) : l10n.change24hSpokenDown(abs);
}
