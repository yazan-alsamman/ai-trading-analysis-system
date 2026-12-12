import 'package:flutter/material.dart';

import '../../../core/format/formatters.dart';
import '../../../core/network/api_error_text.dart';
import '../../../core/network/api_exception.dart';
import '../../../core/theme/theme_context.dart';
import '../../../l10n/app_localizations.dart';

/// أرقام وتواريخ بنص عربي: عزل من اليسار لليمين حتى الإشارة والترتيب ما ينقلبوا
String ltr(String text) => '\u2066$text\u2069';

String _two(int v) => v.toString().padLeft(2, '0');

/// تاريخ السيناريو (UTC، متل ما صار)
String coachDate(DateTime t) {
  final u = t.toUtc();
  return '${u.year}-${_two(u.month)}-${_two(u.day)}';
}

/// وقت السيناريو مع الساعة (UTC إلا إذا مرّرت toLocal)
String coachDateTime(DateTime t) => '${t.year}-${_two(t.month)}-${_two(t.day)} ${_two(t.hour)}:${_two(t.minute)}';

String coachScenarioTime(DateTime t) => ltr('${coachDateTime(t.toUtc())} UTC');

String coachMoney(double v) => '\$${Formatters.grouped(v, decimals: 2)}';

String coachSignedMoney(double v) => ltr('${v >= 0 ? '+' : '−'}\$${Formatters.grouped(v.abs(), decimals: 2)}');

String coachSignedPct(double v) => ltr('${v >= 0 ? '+' : '−'}${Formatters.trimZeros(v.abs().toStringAsFixed(2))}%');

String coachScoreText(double v) => Formatters.trimZeros(v.toStringAsFixed(1));

String coachLots(double v) => Formatters.trimZeros(v.toStringAsFixed(2));

Color coachPnlColor(AppColorTokens c, double v) => v > 0 ? c.up : (v < 0 ? c.down : c.fg2);

String coachDifficulty(AppLocalizations l10n, String d) => switch (d) {
      'beginner' => l10n.coachBeginner,
      'advanced' => l10n.coachAdvanced,
      _ => l10n.coachIntermediate,
    };

Color coachDifficultyColor(AppColorTokens c, String d) => switch (d) {
      'beginner' => c.up,
      'advanced' => c.down,
      _ => c.warning,
    };

String coachAxis(AppLocalizations l10n, String axis) => switch (axis) {
      'risk' => l10n.coachAxisRisk,
      'execution' => l10n.coachAxisExecution,
      'discipline' => l10n.coachAxisDiscipline,
      _ => l10n.coachAxisOutcome,
    };

String coachSide(AppLocalizations l10n, String side) => side == 'buy' ? l10n.coachBuy : l10n.coachSell;

String coachExitReason(AppLocalizations l10n, String reason) => switch (reason) {
      'stop_loss' => l10n.coachExitStop,
      'take_profit' => l10n.coachExitTarget,
      'stop_out' => l10n.coachExitStopOut,
      'scenario_end' => l10n.coachExitEnd,
      _ => l10n.coachExitManual,
    };

/// أخطاء الخادم المعروفة بلغة المستخدم، والباقي متل باقي التطبيق
String coachErrorText(AppLocalizations l10n, Object error) {
  if (error is ApiException) {
    final text = switch (error.code) {
      'insufficient_margin' => l10n.coachErrMargin,
      'invalid_lots' => l10n.coachErrLots,
      'invalid_price' => l10n.coachErrPrice,
      'invalid_stop_loss' => l10n.coachErrStop,
      'invalid_take_profit' => l10n.coachErrTarget,
      'not_available' => l10n.coachErrNotAvailable,
      'too_many_sessions' => l10n.coachErrTooMany,
      'finished' => l10n.coachErrFinished,
      _ => null,
    };
    if (text != null) return text;
  }
  return apiErrorText(l10n, error);
}

/// شارة نص صغيرة بلون (المستوى، المهارات، الحالة)
class CoachPill extends StatelessWidget {
  const CoachPill({super.key, required this.text, required this.color});

  final String text;
  final Color color;

  @override
  Widget build(BuildContext context) => Container(
        padding: const EdgeInsets.symmetric(horizontal: AppSpacing.xs, vertical: 2),
        decoration: BoxDecoration(
          color: color.withValues(alpha: 0.12),
          borderRadius: AppRadii.pillAll,
          border: Border.all(color: color.withValues(alpha: 0.35)),
        ),
        child: Text(text, style: context.textTheme.labelSmall!.copyWith(color: color)),
      );
}
