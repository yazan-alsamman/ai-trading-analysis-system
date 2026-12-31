import 'package:flutter/material.dart';

import '../../../core/format/simple_markdown.dart';
import '../../../core/format/text_direction.dart';
import '../../../core/format/unit_text.dart';
import '../../../core/theme/theme_context.dart';
import '../../../core/widgets/app_card.dart';
import '../../../core/widgets/headings.dart';
import '../../../core/widgets/markdown_text.dart';
import '../../../core/widgets/not_advice_notice.dart';
import '../../../core/widgets/source_tag.dart';
import '../../../l10n/app_localizations.dart';
import '../../coach/widgets/coach_format.dart' show CoachPill;
import '../models/trader_report.dart';
import 'trader_labels.dart';

/// كم نقطة ضعف منعرض (المحرّك بيبعت لحد 5)
const int kShownWeakPoints = 3;

/// تقرير المتداول كامل. نفس لغة تقرير المدرّب (`CoachReportView`): كرت البطل
/// بالدرجة، بعدين أقسام بكروت، كل قسم عقدة وحدة لقارئ الشاشة.
class TraderReportView extends StatelessWidget {
  const TraderReportView({super.key, required this.report, this.header});

  final TraderReport report;

  /// شي فوق التقرير (مثلًا "انحفظ على هاتفك")
  final Widget? header;

  @override
  Widget build(BuildContext context) {
    final gutter = AppSpacing.gutter(context);
    const gap = SizedBox(height: AppSpacing.md);
    final weak = report.weakPoints.items.take(kShownWeakPoints).toList();
    return ListView(
      padding: EdgeInsets.fromLTRB(gutter, 0, gutter, AppSpacing.xxl),
      children: [
        if (header != null) ...[header!, gap],
        _ScoreCard(report: report),
        if (report.traderType != null) ...[gap, _TypeCard(type: report.traderType!)],
        gap,
        _WeakPointsCard(report: report, items: weak),
        if (report.narrative != null) ...[gap, _NarrativeCard(narrative: report.narrative!)],
        if (report.whatIf.isNotEmpty) ...[gap, _WhatIfCard(report: report)],
        gap,
        _WarningsCard(report: report),
        gap,
        _AboutCard(report: report),
        const SizedBox(height: AppSpacing.lg),
        const NotAdviceNotice(),
      ],
    );
  }
}

/// قسم بعنوان؛ كل القسم عقدة وحدة (متل CoachReportView)
class _Section extends StatelessWidget {
  const _Section({required this.title, required this.children, this.merge = true});

  final String title;
  final List<Widget> children;

  /// false لما القسم فيه أزرار (التوسيع)
  final bool merge;

  @override
  Widget build(BuildContext context) {
    final card = AppCard(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Semantics(header: true, child: Text(title, style: context.textTheme.titleSmall)),
          const SizedBox(height: AppSpacing.xs),
          ...children,
        ],
      ),
    );
    return merge ? MergeSemantics(child: card) : card;
  }
}

/// سطر أيقونة + نص (تحذيرات، ملاحظات)
class _IconLine extends StatelessWidget {
  const _IconLine({required this.icon, required this.text, this.color});

  final IconData icon;
  final String text;
  final Color? color;

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.only(bottom: AppSpacing.xs),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          ExcludeSemantics(child: Icon(icon, size: AppSizes.iconSm, color: color ?? context.colors.fg3)),
          const SizedBox(width: AppSpacing.xs),
          Expanded(child: Text(text, style: context.textTheme.bodyMedium)),
        ],
      ),
    );
  }
}

// ── الدرجة ───────────────────────────────────────────────

class _ScoreCard extends StatelessWidget {
  const _ScoreCard({required this.report});

  final TraderReport report;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final c = context.colors;
    final u = UnitText(l10n);
    final finalScore = report.scores.finalScore;
    final rule = report.scores.rule;
    final trades = report.closedTrades;

    final List<Widget> details;
    final Widget gauge;
    if (report.isWithheld) {
      // محجوبة: درجة القواعد بس + الشرح
      gauge = _Gauge(
        value: rule?.isScored ?? false ? rule!.total : null,
        caption: l10n.trRuleScore,
        color: c.fg2,
        spoken: rule?.isScored ?? false ? l10n.trRuleScoreSpoken(scoreText(u, rule!.total!)) : l10n.trNoScore,
      );
      details = [
        CoachPill(text: l10n.trWithheld, color: c.warning),
        const SizedBox(height: AppSpacing.xs),
        Text(l10n.trWithheldTitle, style: context.textTheme.titleSmall),
      ];
    } else if (finalScore?.isScored ?? false) {
      final grade = finalScore!.grade;
      gauge = _Gauge(
        value: finalScore.value,
        caption: l10n.trFinalScore,
        color: gradeColor(c, grade),
        spoken: l10n.trFinalScoreSpoken(scoreText(u, finalScore.value!), grade == null ? '' : u.iso(grade)),
      );
      details = [
        if (grade != null) CoachPill(text: l10n.trGrade(u.iso(grade)), color: gradeColor(c, grade)),
        const SizedBox(height: AppSpacing.xs),
        // سطرين عن شيئين مختلفين: نطاق الثقة (أيام التداول)، وعدد الصفقات (rule_score.confidence)
        Text(bandText(l10n, finalScore), style: context.textTheme.bodySmall),
        Text(report.lowConfidence ? lowConfidenceText(l10n) : l10n.trConfidenceFull, style: context.textTheme.bodySmall),
      ];
    } else {
      gauge = _Gauge(value: null, caption: l10n.trFinalScore, color: c.fg3, spoken: l10n.trNoScore);
      details = [
        CoachPill(text: l10n.trNoScore, color: c.fg3),
        const SizedBox(height: AppSpacing.xs),
        Text(l10n.trNotScoredTitle, style: context.textTheme.titleSmall),
      ];
    }

    return MergeSemantics(
      child: AppCard(
        highlight: true,
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            // Wrap: نفس الصف بالحجم العادي، وبالخط الكبير التفاصيل بتنزل تحت الدائرة
            Wrap(
              spacing: AppSpacing.md,
              runSpacing: AppSpacing.sm,
              crossAxisAlignment: WrapCrossAlignment.center,
              children: [
                gauge,
                ConstrainedBox(
                  constraints: const BoxConstraints(maxWidth: AppSpacing.huge * 4),
                  child: Column(
                    mainAxisSize: MainAxisSize.min,
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: details,
                  ),
                ),
              ],
            ),
            const SizedBox(height: AppSpacing.sm),
            if (report.isWithheld) ...[
              Text(l10n.trWithheldBody, style: context.textTheme.bodyMedium),
              if (finalScore?.priceCoverage != null)
                Padding(
                  padding: const EdgeInsets.only(top: AppSpacing.xxs),
                  child: Text(l10n.trPriceCoverage(shareText(u, finalScore!.priceCoverage!)), style: context.textTheme.bodySmall),
                ),
            ] else if (report.isInsufficientHistory)
              Text(minTradesText(l10n), style: context.textTheme.bodyMedium)
            else if (!(finalScore?.isScored ?? false))
              Text(l10n.trNotScoredOther, style: context.textTheme.bodyMedium),
            if (!report.isWithheld && rule?.isScored == true && (finalScore?.isScored ?? false)) ...[
              const SizedBox(height: AppSpacing.xs),
              Text(
                UnitText.join([
                  l10n.trRuleScoreLine(scoreText(u, rule!.total!)),
                  if (report.scores.outcome?.value != null) l10n.trOutcomeScoreLine(scoreText(u, report.scores.outcome!.value!)),
                ]),
                style: context.textTheme.bodySmall,
              ),
            ],
            if (trades != null) ...[
              const SizedBox(height: AppSpacing.xxs),
              Text(l10n.trTradesCount(u.iso('$trades')), style: context.textTheme.bodySmall),
            ],
            if (rule != null && rule.axes.isNotEmpty) ...[
              const SizedBox(height: AppSpacing.sm),
              for (final axis in rule.axes) _AxisRow(axis: axis),
            ],
          ],
        ),
      ),
    );
  }
}

/// دائرة الدرجة (0–100). الرقم بالنص، الحلقة زخرفة.
class _Gauge extends StatelessWidget {
  const _Gauge({required this.value, required this.caption, required this.color, required this.spoken});

  final double? value;
  final String caption;
  final Color color;
  final String spoken;

  static const double size = AppSpacing.huge * 2;

  @override
  Widget build(BuildContext context) {
    final c = context.colors;
    final u = UnitText(AppLocalizations.of(context)!);
    return Semantics(
      label: '$caption. ${stripBidiIsolates(spoken)}',
      excludeSemantics: true,
      child: Column(
        mainAxisSize: MainAxisSize.min,
        children: [
          SizedBox.square(
            dimension: size,
            child: Stack(
              alignment: Alignment.center,
              children: [
                SizedBox.expand(
                  child: CircularProgressIndicator(
                    value: value == null ? 0 : (value! / 100).clamp(0.0, 1.0),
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
                    child: Text(
                      value == null ? '—' : scoreText(u, value!),
                      style: context.type.numLarge.copyWith(color: value == null ? c.fg3 : c.fg),
                    ),
                  ),
                ),
              ],
            ),
          ),
          const SizedBox(height: AppSpacing.xxs),
          Text(caption, style: context.textTheme.labelMedium!.copyWith(color: c.fg2)),
        ],
      ),
    );
  }
}

class _AxisRow extends StatelessWidget {
  const _AxisRow({required this.axis});

  final AxisScore axis;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final c = context.colors;
    final u = UnitText(l10n);
    final score = axis.score;
    return Padding(
      padding: const EdgeInsets.only(bottom: AppSpacing.sm),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Expanded(child: Text(axisName(l10n, axis.id), style: context.textTheme.bodyMedium)),
              const SizedBox(width: AppSpacing.xs),
              // "غير متاح" بيلتف بالخط الكبير بدل ما يطلع برّا الصف
              Flexible(
                child: Text(
                  score == null ? l10n.trAxisUnavailable : scoreText(u, score),
                  style: context.textTheme.labelLarge,
                  textAlign: TextAlign.end,
                ),
              ),
            ],
          ),
          const SizedBox(height: AppSpacing.xxs),
          LinearProgressIndicator(
            value: score == null ? 0 : (score / 100).clamp(0.0, 1.0),
            minHeight: AppSpacing.xs - AppSpacing.xxs / 2,
            borderRadius: AppRadii.pillAll,
            // مقياس نقاط مش اتجاه: لون العلامة (متل محاور المدرّب)
            color: c.accent,
            backgroundColor: c.inset,
          ),
        ],
      ),
    );
  }
}

// ── نمط المتداول ─────────────────────────────────────────

class _TypeCard extends StatefulWidget {
  const _TypeCard({required this.type});

  final TraderType type;

  @override
  State<_TypeCard> createState() => _TypeCardState();
}

class _TypeCardState extends State<_TypeCard> {
  bool _expanded = false;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final c = context.colors;
    final u = UnitText(l10n);
    final t = widget.type;

    if (!t.isClassified) {
      return _Section(title: l10n.trTypeTitle, children: [Text(typeInsufficientText(l10n), style: context.textTheme.bodyMedium)]);
    }
    final name = t.unclear ? l10n.trTypeMixed : traderTypeName(l10n, t.topType ?? t.label);
    final sorted = [
      for (final type in kTraderTypes)
        if (t.probabilities[type] != null) (type, t.probabilities[type]!),
    ]..sort((a, b) => b.$2.compareTo(a.$2));

    return _Section(
      title: l10n.trTypeTitle,
      merge: false,
      children: [
        MergeSemantics(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              Wrap(
                spacing: AppSpacing.xs,
                runSpacing: AppSpacing.xxs,
                crossAxisAlignment: WrapCrossAlignment.center,
                children: [
                  Text(name, style: context.textTheme.titleMedium),
                  if (t.unclear) CoachPill(text: l10n.trUnclear, color: c.warning),
                ],
              ),
              if (t.topProbability != null)
                Text(
                  t.unclear && t.topType != null
                      ? l10n.trTypeClosest(traderTypeName(l10n, t.topType), shareText(u, t.topProbability!))
                      : l10n.trTypeProbability(shareText(u, t.topProbability!)),
                  style: context.textTheme.bodySmall,
                ),
              if (t.unclear)
                for (final r in t.unclearReasons.isEmpty ? const ['other'] : t.unclearReasons)
                  Padding(
                    padding: const EdgeInsets.only(top: AppSpacing.xxs),
                    child: _IconLine(icon: Icons.help_outline_rounded, text: unclearReasonText(l10n, r), color: c.warning),
                  ),
              if (t.note != null) _IconLine(icon: Icons.info_outline_rounded, text: l10n.trTypeNoPrices),
              if (t.styleChange?.detected ?? false)
                _IconLine(
                  icon: Icons.swap_horiz_rounded,
                  text: l10n.trStyleChange(traderTypeName(l10n, t.styleChange!.earlyType), traderTypeName(l10n, t.styleChange!.recentType)),
                ),
              Text(l10n.trTypeNote, style: context.textTheme.bodySmall),
            ],
          ),
        ),
        if (sorted.isNotEmpty) ...[
          const SizedBox(height: AppSpacing.xs),
          Align(
            alignment: AlignmentDirectional.centerStart,
            child: TextButton.icon(
              onPressed: () => setState(() => _expanded = !_expanded),
              style: TextButton.styleFrom(minimumSize: const Size(AppSizes.minTap, AppSizes.minTap)),
              icon: Icon(_expanded ? Icons.expand_less_rounded : Icons.expand_more_rounded, size: AppSizes.iconMd),
              label: Text(_expanded ? l10n.trHideTypes : l10n.trShowTypes),
            ),
          ),
          if (_expanded)
            for (final (type, p) in sorted)
              MergeSemantics(
                child: Padding(
                  padding: const EdgeInsets.only(bottom: AppSpacing.xs),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.stretch,
                    children: [
                      Row(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Expanded(child: Text(traderTypeName(l10n, type), style: context.textTheme.bodyMedium)),
                          const SizedBox(width: AppSpacing.xs),
                          Text(shareText(u, p), style: context.textTheme.labelLarge),
                        ],
                      ),
                      const SizedBox(height: AppSpacing.xxs),
                      LinearProgressIndicator(
                        value: p.clamp(0.0, 1.0),
                        minHeight: AppSpacing.xxs,
                        borderRadius: AppRadii.pillAll,
                        color: c.forecast,
                        backgroundColor: c.inset,
                      ),
                    ],
                  ),
                ),
              ),
        ],
      ],
    );
  }
}

// ── نقاط الضعف ───────────────────────────────────────────

class _WeakPointsCard extends StatelessWidget {
  const _WeakPointsCard({required this.report, required this.items});

  final TraderReport report;
  final List<WeakPoint> items;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final weak = report.weakPoints;
    if (items.isEmpty) {
      return _Section(title: l10n.trWeakTitle, children: [
        Text(weak.status == 'assessed' ? l10n.trWeakNone : weakNotAssessedText(l10n), style: context.textTheme.bodyMedium),
      ]);
    }
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Semantics(header: true, child: Text(l10n.trWeakTitle, style: context.textTheme.titleMedium)),
        const SizedBox(height: AppSpacing.xs),
        for (final (i, w) in items.indexed) ...[
          if (i > 0) const SizedBox(height: AppSpacing.sm),
          _WeakPointTile(point: w, currency: report.input.currency),
        ],
        const SizedBox(height: AppSpacing.xs),
        Text(l10n.trHindsightNote, style: context.textTheme.bodySmall),
      ],
    );
  }
}

class _WeakPointTile extends StatelessWidget {
  const _WeakPointTile({required this.point, required this.currency});

  final WeakPoint point;
  final String? currency;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final c = context.colors;
    final u = UnitText(l10n);
    final w = point;
    final ev = w.evidence;
    final advice = adviceText(l10n, w.adviceKey, segmentValue: w.segmentValue);
    final skip = w.skip;
    return MergeSemantics(
      child: AppCard(
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Text(adviceLabel(l10n, w.adviceKey, segmentValue: w.segmentValue), style: context.textTheme.titleSmall),
            const SizedBox(height: AppSpacing.xxs),
            if (ev?.trades != null && ev?.netPnl != null)
              Text.rich(
                TextSpan(children: [
                  TextSpan(text: l10n.trEvidenceTrades(u.iso('${ev!.trades}'))),
                  const TextSpan(text: kPhraseSeparator),
                  TextSpan(
                    text: l10n.trEvidenceNet(moneyText(u, ev.netPnl!, currency, signed: true)),
                    style: TextStyle(color: pnlColor(c, ev.netPnl!)),
                  ),
                  if (ev.netShareOfStart != null) TextSpan(text: ' (${l10n.trShareOfStart(signedShareText(u, ev.netShareOfStart!))})'),
                ]),
                style: context.textTheme.bodyMedium,
              ),
            if (ev?.meanR != null && ev?.restMeanR != null)
              Text(l10n.trMeanR(rText(u, ev!.meanR!), rText(u, ev.restMeanR!)), style: context.textTheme.bodySmall),
            if (ev?.outcomePoints != null) Text(l10n.trModelPoints(scoreText(u, ev!.outcomePoints!)), style: context.textTheme.bodyMedium),
            if (skip != null && (skip.hasBalance || skip.hasDrawdown)) ...[
              const SizedBox(height: AppSpacing.xs),
              Text(l10n.trSkipTitle, style: context.textTheme.labelLarge),
              if (skip.hasBalance)
                Text(
                  // after = من دون هالصفقات (السيناريو)، before = الفعلي
                  l10n.trBalanceChange(after: moneyText(u, skip.balanceAfter!, currency), before: moneyText(u, skip.balanceBefore!, currency)),
                  style: context.textTheme.bodySmall,
                ),
              if (skip.hasDrawdown)
                Text(
                  l10n.trDrawdownChange(after: shareText(u, skip.drawdownAfter!), before: shareText(u, skip.drawdownBefore!)),
                  style: context.textTheme.bodySmall,
                ),
            ] else if (w.skipReason == 'trades_profitable')
              Text(l10n.trSkipProfitable, style: context.textTheme.bodySmall)
            else if (w.skipReason == 'no_balance')
              Text(l10n.trSkipNoBalance, style: context.textTheme.bodySmall),
            if (advice != null) ...[
              const SizedBox(height: AppSpacing.xs),
              _IconLine(icon: Icons.lightbulb_outline_rounded, text: advice, color: c.accent),
            ],
            for (final v in w.validation)
              if (v.status.trim().toLowerCase() != 'validated')
                _IconLine(
                  icon: Icons.report_outlined,
                  color: c.warning,
                  text: UnitText.join([
                    l10n.trDetectorStatus(detectorName(l10n, v.detector), validationStatusText(l10n, v.status)),
                    if (caveatText(l10n, v.caveat) case final caveat?) caveat,
                  ]),
                ),
            if (w.kind == 'model') Text(l10n.trPossibleSign, style: context.textTheme.bodySmall),
          ],
        ),
      ),
    );
  }
}

// ── النص المكتوب ─────────────────────────────────────────

class _NarrativeCard extends StatelessWidget {
  const _NarrativeCard({required this.narrative});

  final TraderNarrative narrative;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final c = context.colors;
    final plain = plainMarkdown(narrative.text);
    return _Section(
      title: l10n.trNarrativeTitle,
      children: [
        Align(
          alignment: AlignmentDirectional.centerStart,
          child: SourceTag(narrative.byModel ? SourceKind.model : SourceKind.historical),
        ),
        const SizedBox(height: AppSpacing.xs),
        // نص المحرّك (عربي) باتجاهه؛ القارئ الصوتي بيسمعه بلا رموز
        Semantics(
          label: plain,
          textDirection: firstStrongDirection(plain),
          child: MarkdownText(narrative.text, style: context.textTheme.bodyMedium, selectable: false, semantics: false),
        ),
        const SizedBox(height: AppSpacing.xs),
        Text(
          narrative.byModel ? l10n.trNarrativeByModel : fallbackText(l10n, narrative.fallbackReason),
          style: context.textTheme.labelSmall!.copyWith(color: c.fg3),
        ),
        if (narrative.byModel) ...[
          const SizedBox(height: AppSpacing.xxs),
          Text(l10n.trNarrativeDisclosure, style: context.textTheme.labelSmall!.copyWith(color: c.fg3)),
        ],
      ],
    );
  }
}

// ── ماذا لو ──────────────────────────────────────────────

class _WhatIfCard extends StatelessWidget {
  const _WhatIfCard({required this.report});

  final TraderReport report;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final c = context.colors;
    final u = UnitText(l10n);
    final currency = report.input.currency;
    return _Section(
      title: l10n.trWhatIfTitle,
      children: [
        for (final w in report.whatIf)
          Padding(
            padding: const EdgeInsets.only(bottom: AppSpacing.sm),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                Text(adviceLabel(l10n, w.adviceKey), style: context.textTheme.bodyMedium!.copyWith(color: c.fg)),
                if (adviceText(l10n, w.adviceKey) case final advice?) Text(advice, style: context.textTheme.bodySmall),
                if (w.isComputed) ...[
                  if (w.netBefore != null && w.netAfter != null)
                    Text(
                      // المحرّك: `net_pnl_after` = السيناريو، `net_pnl_before` = الفعلي
                      l10n.trNetChange(after: moneyText(u, w.netAfter!, currency, signed: true), before: moneyText(u, w.netBefore!, currency, signed: true)),
                      style: context.textTheme.bodySmall,
                    ),
                  if (w.drawdownBefore != null && w.drawdownAfter != null)
                    Text(
                      l10n.trDrawdownChange(after: shareText(u, w.drawdownAfter!), before: shareText(u, w.drawdownBefore!)),
                      style: context.textTheme.bodySmall,
                    ),
                  if (w.tradesAffected != null) Text(l10n.trTradesAffected(u.iso('${w.tradesAffected}')), style: context.textTheme.bodySmall),
                ] else
                  Text(
                    switch (w.reason) {
                      'too_few_trades' => l10n.trWhatIfTooFew,
                      'no_balance' => l10n.trSkipNoBalance,
                      _ => l10n.trWhatIfUnavailable,
                    },
                    style: context.textTheme.bodySmall,
                  ),
              ],
            ),
          ),
        Text(l10n.trWhatIfNote, style: context.textTheme.bodySmall),
      ],
    );
  }
}

// ── تنبيهات البيانات ─────────────────────────────────────

class _WarningsCard extends StatelessWidget {
  const _WarningsCard({required this.report});

  final TraderReport report;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final c = context.colors;
    final u = UnitText(l10n);
    final w = report.warnings;
    final coverage = report.scores.finalScore?.priceCoverage;
    final lines = <Widget>[
      if (coverage != null) _IconLine(icon: Icons.candlestick_chart_outlined, color: c.warning, text: l10n.trPriceCoverage(shareText(u, coverage))),
      if (w.otherSymbols > 0) _IconLine(icon: Icons.filter_alt_outlined, text: l10n.trOtherSymbols(u.iso('${w.otherSymbols}'), u.symbol('XAUUSD'))),
      // الأسباب لكل مجموعة لما المحرّك بيبعتها (`status` / `needed`)، وإلا السطر العام
      if (w.insufficientEvidence > 0 && w.gapsBySource.isNotEmpty)
        _IconLine(
          icon: Icons.hourglass_empty_rounded,
          text: [
            l10n.trInsufficientEvidenceTitle(u.iso('${w.insufficientEvidence}')),
            for (final e in w.gapsBySource.entries) evidenceGroupText(l10n, e.key, e.value),
          ].join('\n'),
        )
      else if (w.insufficientEvidence > 0)
        _IconLine(
          icon: Icons.hourglass_empty_rounded,
          text: l10n.trInsufficientEvidence(
            u.iso('${w.insufficientEvidence}'),
            [for (final s in w.insufficientBySource.keys) evidenceSourceText(l10n, s)].join(l10n.trListSeparator),
          ),
        ),
      // نفس الملاحظة مرة وحدة: إذا المحرّك بعت رمز balance_mismatch، سطره (بلون شدّته) بيكفي
      if (w.balanceMismatch && !w.issues.any((i) => i.code == 'balance_mismatch'))
        _IconLine(icon: Icons.account_balance_wallet_outlined, color: c.warning, text: l10n.trBalanceMismatch),
      for (final issue in w.issues) _IconLine(icon: Icons.info_outline_rounded, color: severityColor(c, issue.severity), text: issueText(l10n, issue.code)),
    ];
    return _Section(
      title: l10n.trWarningsTitle,
      children: lines.isEmpty ? [Text(l10n.trNoWarnings, style: context.textTheme.bodyMedium)] : lines,
    );
  }
}

// ── عن التقرير ───────────────────────────────────────────

class _AboutCard extends StatelessWidget {
  const _AboutCard({required this.report});

  final TraderReport report;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final u = UnitText(l10n);
    return _Section(
      title: l10n.trAboutTitle,
      children: [
        _IconLine(icon: Icons.date_range_outlined, text: l10n.trPeriodLine(periodText(context, report.period.from, report.period.to))),
        if (report.input.accountMasked != null) _IconLine(icon: Icons.badge_outlined, text: l10n.trAccountLine(u.iso(report.input.accountMasked!))),
        _IconLine(icon: Icons.lock_outline_rounded, text: l10n.trSavedOnPhone),
        if (report.engine.version != null)
          Padding(
            padding: const EdgeInsets.only(top: AppSpacing.xxs),
            child: Eyebrow(l10n.trEngineLine(u.iso(report.engine.version!))),
          ),
      ],
    );
  }
}
