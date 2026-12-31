import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/format/western_digits.dart';
import '../../../core/data/clock.dart';
import '../../../core/format/formatters.dart';
import '../../../core/theme/theme_context.dart';
import '../../../core/widgets/app_button.dart';
import '../../../core/widgets/app_card.dart';
import '../../../core/widgets/direction_badge.dart';
import '../../../core/widgets/stat_tiles.dart';
import '../../../l10n/app_localizations.dart';
import '../../markets/data/instrument_resolver.dart';
import '../../markets/models/instrument_catalog.dart';
import '../models/ai_setup.dart';

// ═══════════════════════════════════════════════════════════
// R7a: قطع مشتركة لعرض AI setup (Signals، التفاصيل، شاشة الأداة، Home)
// القاعدة: الاتجاه والحالة والنتيجة دايمًا أيقونة + كلمة (مش اللون لحالو)،
// وقيم R مع إشارة (+ / −) وبالقارئ الصوتي "plus" / "minus".
// ═══════════════════════════════════════════════════════════

/// دقة أسعار الأداة: من الخادم (الحلّ)، وإلا الكتالوج
int aiPrecision(WidgetRef ref, String? symbol) {
  if (symbol == null) return 2;
  return ref.watch(resolvedInstrumentsProvider).valueOrNull?[symbol]?.precision ??
      catalogInstrument(symbol)?.precision ??
      2;
}

String aiPrice(double value, int precision) => value.toStringAsFixed(precision);

/// "+0.41 R" / "−1.02 R" (علامة الناقص الحقيقية U+2212)
String aiSignedR(double value) {
  final abs = value.abs().toStringAsFixed(2);
  if (value > 0) return '+$abs R';
  if (value < 0) return '−$abs R';
  return '0.00 R';
}

/// للقارئ الصوتي: "plus 0.41 R" / "minus 1.02 R"
String aiSignedRLabel(AppLocalizations l10n, double value) {
  final abs = value.abs().toStringAsFixed(2);
  if (value > 0) return l10n.aiRPlus(abs);
  if (value < 0) return l10n.aiRMinus(abs);
  return '0.00 R';
}

/// "1 : 1.50"
String aiRiskReward(double value) => '1 : ${Formatters.trimZeros(value.toStringAsFixed(2))}';

/// تاريخ + ساعة بتوقيت الجهاز (اليوم = الساعة بس)
String aiTime(BuildContext context, DateTime time, {DateTime? now}) {
  final local = time.toLocal();
  final today = (now ?? DateTime.now()).toLocal();
  final sameDay = local.year == today.year && local.month == today.month && local.day == today.day;
  final clock = Formatters.clock(local);
  return westernDigits(sameDay ? clock : '${MaterialLocalizations.of(context).formatShortDate(local)} $clock');
}

/// تاريخ + ساعة دايمًا بتوقيت الجهاز ("Dec 7 14:00") - كروت الـ setups السابقة
String aiDateTime(BuildContext context, DateTime time) {
  final local = time.toLocal();
  return westernDigits('${MaterialLocalizations.of(context).formatShortMonthDay(local)} ${Formatters.clock(local)}');
}

/// الوقت الباقي لـ `valid_until`: "Valid for 2 h 15 min" (بيتحدّث كل دقيقة مع الساعة)
String aiValidForText(AppLocalizations l10n, DateTime validUntil, DateTime now) {
  final left = validUntil.difference(now);
  if (left.inMinutes < 1) return l10n.aiValidUnderMinute;
  final days = left.inDays;
  final hours = left.inHours % 24;
  final minutes = left.inMinutes % 60;
  final parts = [
    if (days > 0) l10n.aiDurDays(days),
    if (hours > 0) l10n.aiDurHours(hours),
    // بالأيام الدقايق ما إلها معنى
    if (minutes > 0 && days == 0) l10n.aiDurMinutes(minutes),
  ];
  return l10n.aiValidFor(parts.join(' '));
}

/// نص قيمة من الخادم ما منعرفها ("some_value" → "some value")
String aiRawLabel(String? raw) => (raw ?? '').replaceAll('_', ' ').trim();

String aiStateLabel(AppLocalizations l10n, AiSetupState state, [String? raw]) => switch (state) {
      AiSetupState.developing => l10n.aiStateDeveloping,
      AiSetupState.armed => l10n.aiStateArmed,
      AiSetupState.active => l10n.aiStateActive,
      AiSetupState.closed => l10n.aiStateClosed,
      AiSetupState.expired => l10n.aiStateExpired,
      AiSetupState.invalidated => l10n.aiStateInvalidated,
      AiSetupState.unknown => aiRawLabel(raw),
    };

String aiOutcomeLabel(AppLocalizations l10n, AiSetupOutcome outcome, [String? raw]) => switch (outcome) {
      AiSetupOutcome.tpHit => l10n.aiOutcomeTarget,
      AiSetupOutcome.slHit => l10n.aiOutcomeStop,
      AiSetupOutcome.expired => l10n.aiOutcomeExpired,
      AiSetupOutcome.open => l10n.aiOutcomeOpen,
      AiSetupOutcome.unknown => aiRawLabel(raw),
    };

/// مصدر التوقّع (`PredictionRead.source`): setup من الـ AI، أو إشارة استراتيجية
enum PredictionSource {
  ai,
  strategy;

  static PredictionSource fromApi(String? raw) => raw?.trim().toLowerCase() == 'strategy' ? strategy : ai;
}

/// B3: إشارة الاستراتيجية بتنحكم بعد هالعدد من الشموع (`prediction_resolver.py`)
const int kStrategySignalHorizonBars = 10;

/// R7c2 ((f) 31): نتيجة توقّع حسب مصدره. إشارة استراتيجية: `tp_hit` / `sl_hit`
/// معناهن "حركة الإغلاق بعد 10 شموع غلبت / ما غلبت التكلفة" (ولا وقف ولا هدف
/// انلمس)، فبتنكتب "Right / Wrong after 10 candles". setup الـ AI بيضل "Target hit / Stop hit".
String predictionOutcomeLabel(AppLocalizations l10n, PredictionSource source, AiSetupOutcome outcome, [String? raw]) =>
    switch ((source, outcome)) {
      (PredictionSource.strategy, AiSetupOutcome.tpHit) => l10n.stratOutcomeRight('$kStrategySignalHorizonBars'),
      (PredictionSource.strategy, AiSetupOutcome.slHit) => l10n.stratOutcomeWrong('$kStrategySignalHorizonBars'),
      _ => aiOutcomeLabel(l10n, outcome, raw),
    };

/// اسم الأداة بجمل الـ AI ("gold" / "الذهب")؛ رمز مش من الكتالوج = الرمز نفسه
String aiInstrumentName(AppLocalizations l10n, String symbol) =>
    catalogInstrument(symbol) != null ? l10n.aiGoldName : symbol;

/// شارة صغيرة: أيقونة + كلمة على خلفية ناعمة
class AiTagBadge extends StatelessWidget {
  const AiTagBadge({super.key, required this.icon, required this.label, required this.fg, required this.bg});

  final IconData icon;
  final String label;
  final Color fg;
  final Color bg;

  @override
  Widget build(BuildContext context) {
    return DecoratedBox(
      decoration: BoxDecoration(color: bg, borderRadius: AppRadii.badge),
      child: Padding(
        padding: const EdgeInsets.symmetric(horizontal: AppSpacing.xs, vertical: AppSpacing.xxs / 2),
        child: Row(
          mainAxisSize: MainAxisSize.min,
          children: [
            Icon(icon, size: AppSizes.iconSm - 2, color: fg),
            const SizedBox(width: AppSpacing.xxs),
            Flexible(child: Text(label, style: context.textTheme.labelSmall!.copyWith(color: fg))),
          ],
        ),
      ),
    );
  }
}

/// حالة الـ setup (Armed / Active / …)
class AiStateBadge extends StatelessWidget {
  const AiStateBadge({super.key, required this.state, this.raw});

  final AiSetupState state;
  final String? raw;

  @override
  Widget build(BuildContext context) {
    final c = context.colors;
    final l10n = AppLocalizations.of(context)!;
    final (IconData icon, Color fg, Color bg) = switch (state) {
      AiSetupState.armed => (Icons.bolt_rounded, c.accent, c.accentSoft),
      AiSetupState.active => (Icons.play_circle_outline_rounded, c.forecast, c.forecastSoft),
      AiSetupState.developing => (Icons.hourglass_empty_rounded, c.fg2, c.selected),
      AiSetupState.closed => (Icons.check_circle_outline_rounded, c.fg2, c.selected),
      AiSetupState.expired => (Icons.schedule_rounded, c.fg2, c.selected),
      AiSetupState.invalidated => (Icons.block_rounded, c.fg2, c.selected),
      AiSetupState.unknown => (Icons.info_outline_rounded, c.fg2, c.selected),
    };
    return AiTagBadge(icon: icon, label: aiStateLabel(l10n, state, raw), fg: fg, bg: bg);
  }
}

/// نتيجة setup سابق: أيقونة + كلمة (Target hit = ✓، Stop hit = ✕، Expired = ساعة،
/// غيرها = محايد). لون محايد: المعنى بالأيقونة والكلمة، مش باللون (R بالإشارة جنبها).
class AiOutcomeBadge extends StatelessWidget {
  const AiOutcomeBadge({super.key, required this.outcome, this.raw});

  final AiSetupOutcome outcome;
  final String? raw;

  static IconData iconOf(AiSetupOutcome outcome) => switch (outcome) {
        AiSetupOutcome.tpHit => Icons.check_rounded,
        AiSetupOutcome.slHit => Icons.close_rounded,
        AiSetupOutcome.expired => Icons.schedule_rounded,
        AiSetupOutcome.open => Icons.radio_button_checked_rounded,
        AiSetupOutcome.unknown => Icons.info_outline_rounded,
      };

  @override
  Widget build(BuildContext context) {
    final c = context.colors;
    final l10n = AppLocalizations.of(context)!;
    return AiTagBadge(icon: iconOf(outcome), label: aiOutcomeLabel(l10n, outcome, raw), fg: c.fg, bg: c.selected);
  }
}

/// "+0.41 R" بلون الاتجاه (مع الإشارة: مش اللون لحالو)
class AiSignedRText extends StatelessWidget {
  const AiSignedRText(this.value, {super.key, this.style});

  final double value;
  final TextStyle? style;

  @override
  Widget build(BuildContext context) {
    final c = context.colors;
    final base = style ?? context.type.numSmall;
    return Text(
      aiSignedR(value),
      style: base.copyWith(color: value > 0 ? c.up : (value < 0 ? c.down : c.fg2)),
      textDirection: TextDirection.ltr,
    );
  }
}

/// سطر مستوى: علامة لون + كلمة + رقم (أبدًا اللون لحالو)
class AiLevelLine extends StatelessWidget {
  const AiLevelLine({super.key, required this.label, required this.value, this.marker});

  final String label;
  final String value;
  final Color? marker;

  @override
  Widget build(BuildContext context) {
    final c = context.colors;
    return Semantics(
      container: true,
      label: '$label, $value',
      excludeSemantics: true,
      child: Padding(
        padding: const EdgeInsets.symmetric(vertical: AppSpacing.xxs),
        child: Row(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Container(
              width: AppSpacing.xxs,
              height: AppSpacing.md,
              margin: const EdgeInsets.only(top: 2),
              decoration: BoxDecoration(color: marker ?? Colors.transparent, borderRadius: AppRadii.badge),
            ),
            const SizedBox(width: AppSpacing.xs),
            Expanded(
              child: Wrap(
                alignment: WrapAlignment.spaceBetween,
                spacing: AppSpacing.sm,
                children: [
                  Text(label, style: context.textTheme.bodyMedium),
                  Text(value, style: context.type.numSmall.copyWith(color: c.fg), textDirection: TextDirection.ltr),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }
}

/// الخطة بتلات أعمدة: Entry / Stop / Target (الموجود بس). كل عمود علامة لون +
/// كلمة + رقم (أبدًا اللون لحالو) وعقدة صوتية وحدة. بالخط الكبير (> 1.3) بيصيروا
/// سطور تحت بعض.
class AiPlanRow extends ConsumerWidget {
  const AiPlanRow({super.key, required this.setup, required this.symbol});

  final AiSetup setup;
  final String symbol;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final c = context.colors;
    final l10n = AppLocalizations.of(context)!;
    final p = aiPrecision(ref, symbol);
    final cells = [
      if (setup.entry case final v?) (l10n.zoneEntry, aiPrice(v, p), c.accent),
      if (setup.sl case final v?) (l10n.zoneStop, aiPrice(v, p), c.down),
      if (setup.tp case final v?) (l10n.zoneTarget, aiPrice(v, p), c.up),
    ];
    return LevelsRow(cells: cells);
  }
}

/// R7b: صف المستويات بتلات أعمدة (أو أقل) - نفس شكل [AiPlanRow]، لأي
/// (كلمة، رقم، لون العلامة). بالخط الكبير (> 1.3) بيصيروا سطور تحت بعض.
class LevelsRow extends StatelessWidget {
  const LevelsRow({super.key, required this.cells});

  final List<(String label, String value, Color marker)> cells;

  @override
  Widget build(BuildContext context) {
    final c = context.colors;
    if (cells.isEmpty) return const SizedBox.shrink();

    if (MediaQuery.textScalerOf(context).scale(1) > StatTiles.largeTextScale) {
      return Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          for (final (label, value, marker) in cells) AiLevelLine(label: label, value: value, marker: marker),
        ],
      );
    }
    return IntrinsicHeight(
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          for (final (i, (label, value, marker)) in cells.indexed) ...[
            if (i > 0) VerticalDivider(width: AppSpacing.lg, thickness: 1, color: c.hairline),
            Expanded(child: _PlanCell(label: label, value: value, marker: marker)),
          ],
        ],
      ),
    );
  }
}

class _PlanCell extends StatelessWidget {
  const _PlanCell({required this.label, required this.value, required this.marker});

  final String label;
  final String value;
  final Color marker;

  @override
  Widget build(BuildContext context) {
    final c = context.colors;
    return Semantics(
      container: true,
      label: '$label, $value',
      excludeSemantics: true,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Container(
                width: AppSpacing.xxs,
                height: AppSpacing.sm,
                decoration: BoxDecoration(color: marker, borderRadius: AppRadii.badge),
              ),
              const SizedBox(width: AppSpacing.xxs),
              Flexible(child: Text(label, style: context.textTheme.labelMedium!.copyWith(color: c.fg2))),
            ],
          ),
          const SizedBox(height: AppSpacing.xxs),
          // الرقم سطر واحد دايمًا: إذا ما وسع بيصغر شوي بدل ما ينقص
          FittedBox(
            fit: BoxFit.scaleDown,
            alignment: AlignmentDirectional.centerStart,
            child: Text(value, style: context.type.num.copyWith(color: c.fg), textDirection: TextDirection.ltr),
          ),
        ],
      ),
    );
  }
}

/// "Reward : risk  1 : 1.5" (الرقم LTR لحالو حتى ما ينقلب بالعربي)
class AiRiskRewardText extends StatelessWidget {
  const AiRiskRewardText(this.value, {super.key, this.small = false});

  final double value;
  final bool small;

  @override
  Widget build(BuildContext context) {
    final c = context.colors;
    final l10n = AppLocalizations.of(context)!;
    final labelStyle = (small ? context.textTheme.labelSmall! : context.textTheme.labelMedium!).copyWith(color: c.fg3);
    return Wrap(
      spacing: AppSpacing.xxs,
      crossAxisAlignment: WrapCrossAlignment.center,
      children: [
        Text(l10n.riskRewardLabel, style: labelStyle),
        Text(
          aiRiskReward(value),
          style: (small ? context.type.numSmall.copyWith(fontSize: 12) : context.type.numSmall).copyWith(color: c.fg2),
          textDirection: TextDirection.ltr,
        ),
      ],
    );
  }
}

/// سطر صغير أيقونة + نص (الصلاحية، "Late")
class AiNoteLine extends StatelessWidget {
  const AiNoteLine({super.key, required this.icon, required this.text, this.iconColor});

  final IconData icon;
  final String text;
  final Color? iconColor;

  @override
  Widget build(BuildContext context) {
    final c = context.colors;
    return Row(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Padding(
          padding: const EdgeInsets.only(top: 1),
          child: Icon(icon, size: AppSizes.iconSm, color: iconColor ?? c.fg2),
        ),
        const SizedBox(width: AppSpacing.xxs),
        Expanded(child: Text(text, style: context.textTheme.labelMedium!.copyWith(color: c.fg2))),
      ],
    );
  }
}

/// كرت الـ setup الحالي الكبير (Signals + شاشة الأداة): الاتجاه، الحالة، الخطة
/// بتلات أعمدة، R:R، الوقت الباقي (كل دقيقة)، "Late"، وزر "View setup". كله
/// عقدة صوتية وحدة (زر)؛ الضغط بأي مكان = التفاصيل.
class AiSetupCard extends ConsumerWidget {
  const AiSetupCard({super.key, required this.setup, required this.symbol, required this.onTap, this.title});

  final AiSetup setup;
  final String symbol;
  final VoidCallback onTap;

  /// عنوان فوق (شاشة الأداة: "AI setup")؛ بتبويب Signals العنوان فوق الكرت
  final String? title;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final c = context.colors;
    final l10n = AppLocalizations.of(context)!;
    final p = aiPrecision(ref, symbol);
    final now = ref.watch(clockProvider).valueOrNull ?? DateTime.now();
    final validity = setup.validUntil == null ? null : aiValidForText(l10n, setup.validUntil!, now);
    final rr = setup.riskReward;
    final label = [
      if (title != null) title!,
      setup.direction.label(l10n),
      aiStateLabel(l10n, setup.state, setup.stateRaw),
      if (setup.entry case final v?) '${l10n.zoneEntry} ${aiPrice(v, p)}',
      if (setup.sl case final v?) '${l10n.zoneStop} ${aiPrice(v, p)}',
      if (setup.tp case final v?) '${l10n.zoneTarget} ${aiPrice(v, p)}',
      if (rr != null) '${l10n.riskRewardLabel} ${aiRiskReward(rr)}',
      if (validity != null) validity,
      if (setup.late) l10n.aiLate,
    ].join(', ');

    return Semantics(
      container: true,
      button: true,
      label: label,
      hint: l10n.aiSetupOpenHint,
      onTap: onTap,
      excludeSemantics: true,
      child: AppCard(
        onTap: onTap,
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            if (title != null) ...[
              Row(
                children: [
                  Icon(Icons.auto_awesome_outlined, size: AppSizes.iconSm, color: c.forecast),
                  const SizedBox(width: AppSpacing.xxs),
                  Expanded(child: Text(title!, style: context.textTheme.titleSmall!.copyWith(color: c.forecast))),
                ],
              ),
              const SizedBox(height: AppSpacing.xs),
            ],
            Wrap(
              spacing: AppSpacing.xs,
              runSpacing: AppSpacing.xs,
              crossAxisAlignment: WrapCrossAlignment.center,
              children: [
                DirectionBadge(setup.direction),
                AiStateBadge(state: setup.state, raw: setup.stateRaw),
                Text(setup.timeframe, style: context.type.numSmall, textDirection: TextDirection.ltr),
              ],
            ),
            const SizedBox(height: AppSpacing.md),
            AiPlanRow(setup: setup, symbol: symbol),
            if (rr != null || validity != null) ...[
              const SizedBox(height: AppSpacing.sm),
              Divider(height: 1, thickness: 1, color: c.hairline),
              const SizedBox(height: AppSpacing.sm),
              Wrap(
                spacing: AppSpacing.md,
                runSpacing: AppSpacing.xs,
                crossAxisAlignment: WrapCrossAlignment.center,
                children: [
                  if (rr != null) AiRiskRewardText(rr),
                  if (validity != null)
                    Row(
                      mainAxisSize: MainAxisSize.min,
                      children: [
                        Icon(Icons.schedule_rounded, size: AppSizes.iconSm, color: c.fg2),
                        const SizedBox(width: AppSpacing.xxs),
                        Flexible(
                          child: Text(validity, style: context.textTheme.labelMedium!.copyWith(color: c.fg2)),
                        ),
                      ],
                    ),
                ],
              ),
            ],
            if (setup.late) ...[
              const SizedBox(height: AppSpacing.xs),
              AiNoteLine(icon: Icons.history_toggle_off_rounded, text: l10n.aiLate, iconColor: c.warning),
            ],
            const SizedBox(height: AppSpacing.md),
            AppButton(label: l10n.aiViewSetup, onPressed: onTap, expand: true, trailingIcon: Icons.chevron_right_rounded),
          ],
        ),
      ),
    );
  }
}

/// كرت setup سابق: التاريخ + الساعة (توقيت الجهاز)، الاتجاه، النتيجة (أيقونة +
/// كلمة)، R المحقّق كبير بالإشارة، R:R صغير. عقدة صوتية وحدة: "Past setup, Dec 7
/// 14:00, Long, Target hit, plus 0.41 R, …".
class AiPastSetupCard extends StatelessWidget {
  const AiPastSetupCard({super.key, required this.setup, required this.onTap});

  final AiSetup setup;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final c = context.colors;
    final l10n = AppLocalizations.of(context)!;
    final when = setup.generatedAt == null ? null : aiDateTime(context, setup.generatedAt!);
    final outcome = setup.outcome;
    final r = setup.realizedR;
    final rr = setup.riskReward;
    final label = [
      l10n.aiPastSetupSpoken,
      if (when != null) when,
      setup.direction.label(l10n),
      if (outcome != null) aiOutcomeLabel(l10n, outcome, setup.outcomeRaw),
      if (r != null) aiSignedRLabel(l10n, r),
      if (rr != null) '${l10n.riskRewardLabel} ${aiRiskReward(rr)}',
    ].join(', ');
    final large = MediaQuery.textScalerOf(context).scale(1) > StatTiles.largeTextScale;

    final info = Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      mainAxisSize: MainAxisSize.min,
      children: [
        if (when != null) ...[
          Text(when, style: context.textTheme.labelMedium!.copyWith(color: c.fg2)),
          const SizedBox(height: AppSpacing.xs),
        ],
        Wrap(
          spacing: AppSpacing.xs,
          runSpacing: AppSpacing.xxs,
          crossAxisAlignment: WrapCrossAlignment.center,
          children: [
            DirectionBadge(setup.direction),
            if (outcome != null) AiOutcomeBadge(outcome: outcome, raw: setup.outcomeRaw),
          ],
        ),
        if (rr != null) ...[
          const SizedBox(height: AppSpacing.xxs),
          AiRiskRewardText(rr, small: true),
        ],
      ],
    );
    final result = r == null ? null : AiSignedRText(r, style: context.type.numLarge);

    return Semantics(
      container: true,
      button: true,
      label: label,
      hint: l10n.aiSetupOpenHint,
      onTap: onTap,
      excludeSemantics: true,
      child: AppCard(
        onTap: onTap,
        child: ConstrainedBox(
          constraints: const BoxConstraints(minHeight: AppSizes.minTap),
          child: large
              ? Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [info, if (result != null) ...[const SizedBox(height: AppSpacing.xs), result]],
                )
              : Row(
                  children: [
                    Expanded(child: info),
                    if (result != null) ...[const SizedBox(width: AppSpacing.sm), result],
                  ],
                ),
        ),
      ),
    );
  }
}
