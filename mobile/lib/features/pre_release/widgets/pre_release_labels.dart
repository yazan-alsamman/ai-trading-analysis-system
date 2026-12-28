import 'package:flutter/widgets.dart';

import '../../../core/format/unit_text.dart';
import '../../../l10n/app_localizations.dart';
import '../../calendar/widgets/calendar_labels.dart';
import '../../volatility/widgets/volatility_parts.dart' show volAmount, volNumber;
import '../models/pre_release_models.dart';

// نصوص مشتركة بين كرت الـ Home وسطر التقويم والشرح

/// "CPI m/m at 15:30" / "CPI m/m الساعة 3:30 م" (توقيت الهاتف، الاسم معزول بالعربي)
String preReleaseWhen(BuildContext context, PreReleaseCluster cluster) {
  final l10n = AppLocalizations.of(context)!;
  return l10n.preRelWhen(event: UnitText(l10n).iso(cluster.title), time: calendarClock(context, cluster.scheduledAt));
}

/// "Gold usually moves 8.4–21 USD in the hour after (typical 13 USD)."؛ null = ولا رقم
String? preReleaseRangeText(BuildContext context, PreReleaseCluster cluster) {
  final range = cluster.range;
  if (range == null) return null;
  final l10n = AppLocalizations.of(context)!;
  final unit = UnitText(l10n);
  return l10n.preRelRange(
    low: volNumber(unit, range.p20!),
    high: volAmount(unit, range.p80!),
    mid: volAmount(unit, range.p50!),
  );
}
