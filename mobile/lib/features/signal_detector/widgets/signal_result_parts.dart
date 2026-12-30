import 'package:flutter/material.dart';

import '../../../core/format/text_direction.dart';
import '../../../core/format/unit_text.dart';
import '../../../core/theme/theme_context.dart';
import '../../../core/widgets/app_card.dart';
import '../../../core/widgets/headings.dart';
import '../../../core/widgets/stat_tiles.dart';
import '../../../l10n/app_localizations.dart';
import '../../coach/widgets/coach_format.dart';
import '../models/signal_check.dart';
import 'signal_detector_labels.dart';

// ═══════════════════════════════════════════════════════════
// أقسام شاشة نتيجة الفحص، بترتيب الويب: الدرجة والحكم والسعر الحالي ← المخاطرة
// مقابل العائد + الأرقام ← علامات التحذير ← الشرح ← ما قُرئ من الرسالة ← طريقة
// القراءة ومصدر السعر ← التنبيه. كل شي من جواب الخادم، ولا حساب.
// ═══════════════════════════════════════════════════════════

bool _largeText(BuildContext context) => MediaQuery.textScalerOf(context).scale(1) > StatTiles.largeTextScale;

class _SectionTitle extends StatelessWidget {
  const _SectionTitle(this.text);

  final String text;

  @override
  Widget build(BuildContext context) => Semantics(header: true, child: Eyebrow(text));
}

/// الدرجة (دائرة 0–100 بلون الحكم) + عنوان الحكم + السعر الحالي والفرق
class SignalScoreCard extends StatelessWidget {
  const SignalScoreCard({super.key, required this.result});

  final SignalCheck result;

  static const double gaugeSize = AppSpacing.huge * 2;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final c = context.colors;
    final u = UnitText(l10n);
    final color = verdictColor(c, result.verdict);
    final title = verdictTitle(l10n, result.verdict);
    final m = result.metrics;
    final live = m.livePrice;

    final gauge = SizedBox.square(
      dimension: gaugeSize,
      child: Stack(
        alignment: Alignment.center,
        children: [
          SizedBox.expand(
            child: CircularProgressIndicator(
              value: (result.score / 100).clamp(0.0, 1.0),
              strokeWidth: AppSpacing.xs,
              color: color,
              backgroundColor: c.inset,
              strokeCap: StrokeCap.round,
            ),
          ),
          Padding(
            padding: const EdgeInsets.all(AppSpacing.md),
            child: FittedBox(
              fit: BoxFit.scaleDown,
              child: Column(
                mainAxisSize: MainAxisSize.min,
                children: [
                  Text('${result.score}',
                      style: context.type.numLarge.copyWith(color: c.fg), textDirection: TextDirection.ltr),
                  Text('/ 100', style: context.type.numSmall.copyWith(color: c.fg3), textDirection: TextDirection.ltr),
                ],
              ),
            ),
          ),
        ],
      ),
    );

    final details = Column(
      mainAxisSize: MainAxisSize.min,
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(l10n.sdScore, style: context.textTheme.labelMedium!.copyWith(color: c.fg2)),
        const SizedBox(height: AppSpacing.xxs),
        Row(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Icon(verdictIcon(result.verdict), size: AppSizes.iconMd, color: color),
            const SizedBox(width: AppSpacing.xxs),
            Flexible(child: Text(title, style: context.textTheme.titleMedium!.copyWith(color: c.fg))),
          ],
        ),
      ],
    );

    return AppCard(
      highlight: true,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Semantics(
            container: true,
            label: l10n.sdScoreSpoken('${result.score}', title),
            excludeSemantics: true,
            child: Wrap(
              spacing: AppSpacing.md,
              runSpacing: AppSpacing.sm,
              crossAxisAlignment: WrapCrossAlignment.center,
              children: [
                gauge,
                ConstrainedBox(constraints: const BoxConstraints(maxWidth: AppSpacing.huge * 4), child: details),
              ],
            ),
          ),
          if (live != null) ...[
            const SizedBox(height: AppSpacing.sm),
            Semantics(
              container: true,
              label: stripBidiIsolates([
                '${l10n.sdLivePill}: ${sdPrice(live)}',
                if (m.liveDeviation != null) sdDeviation(u, m.liveDeviation!),
              ].join(', ')),
              excludeSemantics: true,
              child: Wrap(
                spacing: AppSpacing.xxs,
                runSpacing: AppSpacing.xxs,
                crossAxisAlignment: WrapCrossAlignment.center,
                children: [
                  Icon(Icons.sensors_rounded, size: AppSizes.iconSm, color: c.fg3),
                  Text(l10n.sdLivePill, style: context.textTheme.labelMedium!.copyWith(color: c.fg2)),
                  Text(sdPrice(live),
                      style: context.type.numSmall.copyWith(color: c.fg), textDirection: TextDirection.ltr),
                  if (m.liveDeviation != null)
                    Text(
                      '(${stripBidiIsolates(sdDeviation(u, m.liveDeviation!))})',
                      style: context.type.numSmall.copyWith(color: c.fg2),
                      textDirection: TextDirection.ltr,
                    ),
                ],
              ),
            ),
          ],
        ],
      ),
    );
  }
}

/// المخاطرة مقابل العائد: شريطين على نفس المقياس (الوقف أحمر، الهدف أخضر)،
/// وتحتهم الأرقام الأربعة (الوقف، الهدف الأول، R:R، الفرق عن السعر الحالي)
class SignalRiskRewardCard extends StatelessWidget {
  const SignalRiskRewardCard({super.key, required this.metrics});

  final SignalMetrics metrics;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final c = context.colors;
    final u = UnitText(l10n);
    final m = metrics;
    final sl = m.slPoints, tp = m.tp1Points;
    final hasBars = sl != null && tp != null;
    final max = hasBars ? [sl, tp, 1.0].reduce((a, b) => a > b ? a : b) : 1.0;

    Widget bar(String label, double value, Color color) => Semantics(
          container: true,
          label: stripBidiIsolates('$label, ${sdPoints(u, value)}'),
          excludeSemantics: true,
          child: Padding(
            padding: const EdgeInsets.only(top: AppSpacing.xs),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                Row(
                  children: [
                    Expanded(child: Text(label, style: context.textTheme.labelMedium!.copyWith(color: c.fg2))),
                    Text(
                      sdPointsNumber(value),
                      style: context.type.numSmall.copyWith(color: c.fg),
                      textDirection: TextDirection.ltr,
                    ),
                  ],
                ),
                const SizedBox(height: AppSpacing.xxs),
                ClipRRect(
                  borderRadius: AppRadii.pillAll,
                  child: LinearProgressIndicator(
                    value: (value / max).clamp(0.0, 1.0),
                    minHeight: AppSpacing.xs,
                    color: color,
                    backgroundColor: c.inset,
                  ),
                ),
              ],
            ),
          ),
        );

    final tiles = <(String, String?)>[
      (l10n.sdSl, sl == null ? null : sdPoints(u, sl)),
      (l10n.sdTp1, tp == null ? null : sdPoints(u, tp)),
      (l10n.sdRatio, m.riskRewardFormatted == null ? null : u.iso(m.riskRewardFormatted!)),
      (l10n.sdDeviation, m.liveDeviation == null ? null : sdDeviation(u, m.liveDeviation!)),
    ];

    return AppCard(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          _SectionTitle(l10n.sdRrTitle),
          if (hasBars) ...[
            bar(l10n.sdRisk, sl, c.down),
            bar(l10n.sdReward, tp, c.up),
          ],
          const SizedBox(height: AppSpacing.md),
          _MetricGrid(tiles: tiles),
        ],
      ),
    );
  }
}

/// شبكة 2×2 (وبالخط الكبير تحت بعض)؛ القيمة الناقصة = "غير متاح"
class _MetricGrid extends StatelessWidget {
  const _MetricGrid({required this.tiles});

  final List<(String label, String? value)> tiles;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final c = context.colors;
    Widget tile((String, String?) t) {
      final (label, value) = t;
      return Semantics(
        container: true,
        label: stripBidiIsolates('$label, ${value ?? l10n.sdNa}'),
        excludeSemantics: true,
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(label, style: context.textTheme.labelMedium!.copyWith(color: c.fg2)),
            const SizedBox(height: AppSpacing.xxs),
            value == null
                ? Text(l10n.sdNa, style: context.textTheme.bodyMedium!.copyWith(color: c.fg3))
                : Text(value, style: context.type.numSmall.copyWith(color: c.fg)),
          ],
        ),
      );
    }

    if (_largeText(context)) {
      return Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          for (final (i, t) in tiles.indexed) ...[
            if (i > 0) const SizedBox(height: AppSpacing.sm),
            tile(t),
          ],
        ],
      );
    }
    final rows = <Widget>[];
    for (var i = 0; i < tiles.length; i += 2) {
      if (i > 0) rows.add(const SizedBox(height: AppSpacing.sm));
      rows.add(Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Expanded(child: tile(tiles[i])),
          const SizedBox(width: AppSpacing.md),
          Expanded(child: i + 1 < tiles.length ? tile(tiles[i + 1]) : const SizedBox.shrink()),
        ],
      ));
    }
    return Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: rows);
  }
}

/// علامات التحذير: الأخطر أول، كل وحدة: الخطورة، العنوان، النص (من الخادم بلغة
/// الشاشة كما هو)، والنقاط المخصومة بالخط الرقمي
class SignalFlagsCard extends StatelessWidget {
  const SignalFlagsCard({super.key, required this.result});

  final SignalCheck result;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final c = context.colors;
    final lang = languageOf(context);
    final flags = result.flagsBySeverity;

    return AppCard(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          _SectionTitle(l10n.sdFlagsTitle),
          const SizedBox(height: AppSpacing.xs),
          if (flags.isEmpty)
            Row(
              children: [
                Icon(Icons.check_circle_outline_rounded, size: AppSizes.iconSm, color: c.up),
                const SizedBox(width: AppSpacing.xs),
                Expanded(child: Text(l10n.sdNoFlags, style: context.textTheme.bodyMedium)),
              ],
            )
          else
            for (final (i, f) in flags.indexed) ...[
              if (i > 0) Divider(height: AppSpacing.lg, thickness: 1, color: c.hairline),
              SignalFlagRow(flag: f, language: lang),
            ],
        ],
      ),
    );
  }
}

class SignalFlagRow extends StatelessWidget {
  const SignalFlagRow({super.key, required this.flag, required this.language});

  final SignalFlag flag;
  final String language;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final c = context.colors;
    final color = severityColor(c, flag.severity);
    final title = flag.title.of(language);
    final body = flag.text.of(language);
    final severity = severityLabel(l10n, flag.severity);
    final dir = Directionality.of(context);

    return Semantics(
      container: true,
      label: [
        severity,
        title,
        if (body.isNotEmpty) body,
        if (flag.penalty > 0) l10n.sdPenaltySpoken('${flag.penalty}'),
      ].join('. '),
      excludeSemantics: true,
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Wrap(
                  spacing: AppSpacing.xs,
                  runSpacing: AppSpacing.xxs,
                  crossAxisAlignment: WrapCrossAlignment.center,
                  children: [
                    CoachPill(text: severity, color: color),
                    Text(title, style: context.textTheme.titleSmall, textDirection: textDirectionFor(title, dir)),
                  ],
                ),
                if (body.isNotEmpty) ...[
                  const SizedBox(height: AppSpacing.xxs),
                  Text(
                    isolateNumbersForRtl(body, textDirectionFor(body, dir)),
                    style: context.textTheme.bodyMedium!.copyWith(color: c.fg2),
                    textDirection: textDirectionFor(body, dir),
                  ),
                ],
              ],
            ),
          ),
          if (flag.penalty > 0) ...[
            const SizedBox(width: AppSpacing.sm),
            Text(
              '−${flag.penalty}',
              style: context.type.num.copyWith(color: c.danger),
              textDirection: TextDirection.ltr,
            ),
          ],
        ],
      ),
    );
  }
}

/// الشرح (نص الخادم بلغة الشاشة كما هو)
class SignalExplanationCard extends StatelessWidget {
  const SignalExplanationCard({super.key, required this.text});

  final String text;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final direction = textDirectionFor(text, Directionality.of(context));
    return AppCard(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          _SectionTitle(l10n.sdExplanation),
          const SizedBox(height: AppSpacing.xs),
          Text(
            isolateNumbersForRtl(text, direction),
            style: context.textTheme.bodyLarge,
            textDirection: direction,
          ),
        ],
      ),
    );
  }
}

/// ما قُرئ من الرسالة (جدول المستويات): الأداة، الاتجاه، الدخول، الوقف، الأهداف،
/// عبارات المبالغة، "مجرد إعلان"، ومقياس النقاط
class SignalLevelsCard extends StatelessWidget {
  const SignalLevelsCard({super.key, required this.extraction});

  final SignalExtraction extraction;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final c = context.colors;
    final u = UnitText(l10n);
    final e = extraction;
    const dash = '–';

    final String entry;
    if (e.entryPrice != null) {
      entry = sdPrice(e.entryPrice!);
    } else if (e.entryZone case (final low, final high)) {
      entry = stripBidiIsolates(l10n.sdEntryZone(sdPrice(low), sdPrice(high)));
    } else {
      entry = dash;
    }
    final stop = e.stopLoss != null ? sdPrice(e.stopLoss!) : (e.openOrTrailingStop ? null : dash);

    // (العنوان، القيمة، رقم؟)
    final rows = <(String, String, bool)>[
      (l10n.sdInstrument, e.symbol ?? dash, e.symbol != null),
      (l10n.sdDirection, directionLabel(l10n, e.direction), false),
      (l10n.sdEntry, entry, entry != dash),
      (l10n.sdStopLoss, stop ?? l10n.sdOpenTrailing, stop != null && stop != dash),
      (l10n.sdTargets, e.takeProfits.isEmpty ? dash : e.takeProfits.map(sdPrice).join(', '), e.takeProfits.isNotEmpty),
      (l10n.sdHype, e.hypePhrases.isEmpty ? dash : e.hypePhrases.join('، '), false),
      (l10n.sdOnlyAd, e.pureAdvertisement ? l10n.sdYes : l10n.sdNo, false),
    ];
    final large = _largeText(context);
    final dir = Directionality.of(context);

    Widget row((String, String, bool) r) {
      final (label, value, numeric) = r;
      final valueText = Text(
        value,
        style:
            numeric ? context.type.numSmall.copyWith(color: c.fg) : context.textTheme.bodyMedium!.copyWith(color: c.fg),
        textDirection: numeric ? TextDirection.ltr : textDirectionFor(value, dir),
      );
      final labelText = Text(label, style: context.textTheme.bodyMedium!.copyWith(color: c.fg2));
      return Semantics(
        container: true,
        label: '$label: $value',
        excludeSemantics: true,
        child: Padding(
          padding: const EdgeInsets.symmetric(vertical: AppSpacing.xxs),
          child: large
              ? Column(crossAxisAlignment: CrossAxisAlignment.start, children: [labelText, valueText])
              : Row(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Expanded(flex: 2, child: labelText),
                    const SizedBox(width: AppSpacing.sm),
                    Expanded(
                      flex: 3,
                      child: Align(alignment: AlignmentDirectional.centerStart, child: valueText),
                    ),
                  ],
                ),
        ),
      );
    }

    return AppCard(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          _SectionTitle(l10n.sdExtracted),
          const SizedBox(height: AppSpacing.xs),
          for (final (i, r) in rows.indexed) ...[
            if (i > 0) Divider(height: AppSpacing.xs, thickness: 1, color: c.hairline),
            row(r),
          ],
          const SizedBox(height: AppSpacing.xs),
          Text(
            l10n.sdPointScale(
              u.money(1, 'USD'),
              u.iso('${SignalRulesDoc.pointsPerUsd}'),
              u.iso('${SignalRulesDoc.pipsPerUsd}'),
            ),
            style: context.textTheme.bodySmall!.copyWith(color: c.fg3),
          ),
        ],
      ),
    );
  }
}

/// طريقة القراءة + مصدر السعر ووقته، و"تم التحليل بالقواعد فقط" + سبب الخادم
class SignalMethodNote extends StatelessWidget {
  const SignalMethodNote({super.key, required this.meta, required this.now});

  final SignalCheckMeta meta;
  final DateTime now;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final c = context.colors;
    final u = UnitText(l10n);
    final rules = meta.method == SignalReadMethod.rules;
    final method = rules
        ? l10n.sdRulesOnly
        : meta.model == null
            ? l10n.sdReadByModel
            : l10n.sdReadByModelNamed(u.iso(meta.model!));
    final source = switch (meta.priceSource) {
      SignalPriceSource.market when meta.priceAt != null =>
        l10n.sdSourceMarketAt(u.iso(sdPriceTime(context, meta.priceAt!, now))),
      SignalPriceSource.market => l10n.sdSourceMarket,
      SignalPriceSource.request => l10n.sdSourceRequest,
      null => l10n.sdSourceNone,
    };
    final note = meta.note;
    final small = context.textTheme.bodySmall!;

    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Row(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            ExcludeSemantics(
              child: Icon(
                rules ? Icons.rule_rounded : Icons.auto_awesome_outlined,
                size: AppSizes.iconSm,
                color: rules ? c.warning : c.forecast,
              ),
            ),
            const SizedBox(width: AppSpacing.xs),
            Expanded(
              child: Text(method,
                  style: (rules ? context.textTheme.labelLarge! : small).copyWith(color: rules ? c.fg : c.fg2)),
            ),
          ],
        ),
        if (note != null) ...[
          const SizedBox(height: AppSpacing.xxs),
          Padding(
            padding: const EdgeInsetsDirectional.only(start: AppSizes.iconSm + AppSpacing.xs),
            child: Text(note,
                style: small.copyWith(color: c.fg2), textDirection: textDirectionFor(note, Directionality.of(context))),
          ),
        ],
        const SizedBox(height: AppSpacing.xxs),
        Padding(
          padding: const EdgeInsetsDirectional.only(start: AppSizes.iconSm + AppSpacing.xs),
          child: Text(l10n.sdPriceSource(source), style: small.copyWith(color: c.fg3)),
        ),
      ],
    );
  }
}

/// تنبيه الخادم (بالإنجليزي متل ما بعته؛ بالعربي نص الويب المترجم) - سطر صغير
class SignalDisclaimer extends StatelessWidget {
  const SignalDisclaimer({super.key, this.serverText});

  final String? serverText;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final c = context.colors;
    final server = serverText?.trim();
    final text = l10n.isArabic || server == null || server.isEmpty ? l10n.sdDisclaimer : server;
    return Row(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        ExcludeSemantics(child: Icon(Icons.shield_outlined, size: AppSizes.iconSm, color: c.fg3)),
        const SizedBox(width: AppSpacing.xs),
        Expanded(child: Text(text, style: context.textTheme.bodySmall!.copyWith(color: c.fg2))),
      ],
    );
  }
}
