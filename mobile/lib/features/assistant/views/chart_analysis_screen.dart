import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/data/clock.dart';
import '../../../core/format/formatters.dart';
import '../../../core/format/simple_markdown.dart';
import '../../../core/format/text_direction.dart';
import '../../../core/theme/theme_context.dart';
import '../../../core/widgets/app_card.dart';
import '../../../core/widgets/feedback_states.dart';
import '../../../core/widgets/headings.dart';
import '../../../core/widgets/markdown_text.dart';
import '../../../core/widgets/page_header.dart';
import '../../../core/widgets/stat_tiles.dart';
import '../../../l10n/app_localizations.dart';
import '../../signals/widgets/ai_setup_widgets.dart';
import '../data/chart_analysis_repository.dart';
import '../models/chart_analysis.dart';
import '../view_models/chart_quota_view_model.dart';
import '../widgets/chart_result_parts.dart';
import '../widgets/quota_line.dart';

/// R7b: نتيجة تحليل صورة الشارت - نفس لغة تفاصيل AI setup (R7a2): كروت،
/// بنفسجي = ناتج نموذج، الفكرة أيقونة + كلمة، الخطة بتلات أعمدة. كل قسم بلا
/// بيانات من الخادم **مخفي** (قرار 2026-12-11). سطر الحصة، وآخر شي **تنبيه
/// واحد** (R7b2): نص "مش نصيحة" تبع الخادم إذا بعته، وإلا نص التطبيق للتحليل.
/// نصوص النموذج Markdown بسيط ([MarkdownText])، كل فقرة باتجاهها هي.
class ChartAnalysisScreen extends ConsumerWidget {
  const ChartAnalysisScreen({super.key, required this.analysisId});

  final String analysisId;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = AppLocalizations.of(context)!;
    final state = ref.watch(chartAnalysisDetailProvider(analysisId));
    final result = state.valueOrNull;

    Widget centered(Widget child) => Center(child: SingleChildScrollView(child: child));
    void retry() => ref.invalidate(chartAnalysisDetailProvider(analysisId));

    final body = state.when(
      skipLoadingOnRefresh: true,
      loading: () => LoadingRegion(
        child: ListView(
          padding: EdgeInsets.fromLTRB(AppSpacing.gutter(context), AppSpacing.xs, AppSpacing.gutter(context), 0),
          children: const [
            Skeleton(height: AppSpacing.huge * 2, radius: AppRadii.card),
            SizedBox(height: AppSpacing.md),
            Skeleton(height: AppSpacing.huge * 3, radius: AppRadii.card),
          ],
        ),
      ),
      error: (error, _) => centered(
        error is ChartAnalysisFailure && error.kind == ChartFailureKind.offline
            ? EmptyState(
                illustrated: true,
                icon: Icons.cloud_off_outlined,
                title: l10n.offlineBannerTitle,
                message: l10n.apiErrOffline,
                actionLabel: l10n.tryAgain,
                onAction: retry,
              )
            : ErrorState(message: l10n.chartResultError, onRetry: retry),
      ),
      data: (r) => r == null || !r.isOk
          ? centered(EmptyState(
              illustrated: true,
              icon: r == null ? Icons.search_off_rounded : Icons.image_not_supported_outlined,
              title: r == null ? l10n.chartResultNotFound : l10n.chartResultNotChart,
              actionLabel: l10n.chartBackToAssistant,
              onAction: () => Navigator.of(context).maybePop(),
            ))
          : _Body(result: r),
    );

    return Scaffold(
      body: SafeArea(
        bottom: false,
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            _Header(result: result),
            Expanded(child: body),
          ],
        ),
      ),
    );
  }
}

class _Header extends StatelessWidget {
  const _Header({required this.result});

  final ChartAnalysisResult? result;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final gutter = AppSpacing.gutter(context);
    final instrument = result == null ? null : chartInstrumentLine(result!);
    return Padding(
      padding: EdgeInsetsDirectional.fromSTEB(gutter - AppSpacing.sm, AppSpacing.xs, gutter, AppSpacing.xs),
      child: Row(
        children: [
          const PageBackButton(),
          const SizedBox(width: AppSpacing.xxs),
          Expanded(
            child: Semantics(
              header: true,
              label: [l10n.chartResultTitle, if (instrument != null) instrument].join(', '),
              excludeSemantics: true,
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                mainAxisSize: MainAxisSize.min,
                children: [
                  Text(l10n.chartResultTitle, style: context.textTheme.titleLarge),
                  if (instrument != null)
                    Text(instrument, style: context.textTheme.bodySmall, textDirection: TextDirection.ltr),
                ],
              ),
            ),
          ),
        ],
      ),
    );
  }
}

class _Body extends ConsumerWidget {
  const _Body({required this.result});

  final ChartAnalysisResult result;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final c = context.colors;
    final gutter = AppSpacing.gutter(context);
    final now = ref.watch(clockProvider).valueOrNull ?? DateTime.now();
    final quota = ref.watch(chartQuotaNowProvider);
    final r = result;

    final sections = <Widget>[
      _IdeaCard(result: r, now: now),
      if (r.summary != null) _SummaryCard(text: r.summary!),
      if (r.hasLevels || r.reader != null || r.readerSkipped != null) _LevelsCard(result: r),
      if (r.patterns.isNotEmpty) _PatternsCard(patterns: r.patterns),
      if (r.indicators.isNotEmpty) _IndicatorsCard(indicators: r.indicators),
      if (r.reasoning.isNotEmpty)
        _ListCard(title: AppLocalizations.of(context)!.chartReasoningTitle, items: r.reasoning, icon: Icons.check_rounded),
      if (r.triad != null) _TriadCard(triad: r.triad!),
      if (r.warnings.isNotEmpty)
        _ListCard(
          title: AppLocalizations.of(context)!.chartWarningsTitle,
          items: r.warnings,
          icon: Icons.warning_amber_rounded,
          iconColor: c.warning,
        ),
      if (quota != null) QuotaLine(kind: QuotaKind.chart, quota: quota, now: now),
      ChartDisclaimer(serverText: r.disclaimer),
    ];

    return ListView(
      padding: EdgeInsets.fromLTRB(gutter, AppSpacing.xs, gutter, AppSpacing.xxl),
      children: [
        for (final (i, section) in sections.indexed) ...[
          if (i > 0) const SizedBox(height: AppSpacing.md),
          section,
        ],
      ],
    );
  }
}

/// الكرت البطل: الفكرة (أيقونة + كلمة) + الاتجاه، وقت التحليل، "نتيجة محفوظة"،
/// وتحتهم الخطة بتلات أعمدة + منطقة الدخول + R:R + تقدير النموذج (الموجود بس)
class _IdeaCard extends StatelessWidget {
  const _IdeaCard({required this.result, required this.now});

  final ChartAnalysisResult result;
  final DateTime now;

  @override
  Widget build(BuildContext context) {
    final c = context.colors;
    final l10n = AppLocalizations.of(context)!;
    final idea = result.idea;
    final trend = result.trend;
    final symbol = result.engine?.symbol ?? result.symbol;
    String price(double v) => chartPrice(v, symbol);
    final analysed = l10n.chartAnalysedAt(aiTime(context, result.createdAt, now: now));
    final rr = idea?.riskReward;
    final confidence = idea?.confidence;
    // الخطة بس لما في سعر وحدة عالأقل (أو منطقة / R:R)
    final plan = idea != null && (idea.hasPlan || idea.hasZone || rr != null) ? idea : null;

    return AppCard(
      highlight: true,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Semantics(
            container: true,
            label: [
              if (idea != null) '${l10n.chartIdeaTitle}: ${chartActionLabel(l10n, idea.action)}',
              if (trend != null) '${l10n.chartTrend}: ${chartTrendText(l10n, trend, result.trendStrength)}',
              analysed,
              if (result.cached) l10n.chartStored,
            ].join('. '),
            excludeSemantics: true,
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                if (idea != null || trend != null) ...[
                  Eyebrow(l10n.chartIdeaTitle, color: c.forecast),
                  const SizedBox(height: AppSpacing.xs),
                  Wrap(
                    spacing: AppSpacing.sm,
                    runSpacing: AppSpacing.xs,
                    crossAxisAlignment: WrapCrossAlignment.center,
                    children: [
                      if (idea != null) ChartBiasBadge(idea.action),
                      if (trend != null) ChartTrendText(trend: trend, strength: result.trendStrength),
                    ],
                  ),
                  const SizedBox(height: AppSpacing.xs),
                ],
                Text(analysed, style: context.textTheme.labelMedium!.copyWith(color: c.fg3)),
                if (result.cached) ...[
                  const SizedBox(height: AppSpacing.xxs),
                  AiNoteLine(icon: Icons.history_rounded, text: l10n.chartStored),
                ],
              ],
            ),
          ),
          if (plan != null) ...[
            const SizedBox(height: AppSpacing.md),
            Divider(height: 1, thickness: 1, color: c.hairline),
            const SizedBox(height: AppSpacing.md),
            Semantics(header: true, child: Eyebrow(l10n.signalPlanTitle)),
            const SizedBox(height: AppSpacing.sm),
            LevelsRow(cells: [
              if (plan.entry case final v?) (l10n.zoneEntry, price(v), c.accent),
              if (plan.stopLoss case final v?) (l10n.zoneStop, price(v), c.down),
              if (plan.takeProfit case final v?) (l10n.zoneTarget, price(v), c.up),
            ]),
            if (plan.hasZone) ...[
              const SizedBox(height: AppSpacing.sm),
              Text(
                l10n.chartEntryZone(price(plan.entryLow!), price(plan.entryHigh!)),
                style: context.textTheme.bodyMedium,
              ),
            ],
            if (rr != null) ...[
              const SizedBox(height: AppSpacing.sm),
              Semantics(
                container: true,
                label: '${l10n.riskRewardLabel}, ${aiRiskReward(rr)}',
                excludeSemantics: true,
                child: AiRiskRewardText(rr),
              ),
            ],
          ],
          if (confidence != null) ...[
            const SizedBox(height: AppSpacing.sm),
            Text(
              l10n.chartConfidence(Formatters.percent(confidence)),
              style: context.textTheme.bodyMedium!.copyWith(color: c.forecast),
            ),
          ],
        ],
      ),
    );
  }
}

/// عنوان القسم: بنفسجي (ناتج نموذج)
class _SectionTitle extends StatelessWidget {
  const _SectionTitle(this.text);

  final String text;

  @override
  Widget build(BuildContext context) =>
      Semantics(header: true, child: Eyebrow(text, color: context.colors.forecast));
}

class _SummaryCard extends StatelessWidget {
  const _SummaryCard({required this.text});

  final String text;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    return AppCard(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          _SectionTitle(l10n.chartSummaryTitle),
          const SizedBox(height: AppSpacing.xs),
          MarkdownText(text, style: context.textTheme.bodyLarge!.copyWith(height: 1.5)),
        ],
      ),
    );
  }
}

/// الدعم والمقاومة (عمودين، وبالخط الكبير تحت بعض) + من وين جت (levels_source،
/// المحرّك، قارئ الشارت، وليش القارئ ما اشتغل - الموجود بس)
class _LevelsCard extends StatelessWidget {
  const _LevelsCard({required this.result});

  final ChartAnalysisResult result;

  @override
  Widget build(BuildContext context) {
    final c = context.colors;
    final l10n = AppLocalizations.of(context)!;
    final text = context.textTheme;
    final symbol = result.engine?.symbol ?? result.symbol;
    final engine = result.engine;
    final reader = result.reader;

    final source = <String>[
      if (result.hasLevels)
        switch (result.levelsSource) {
          ChartLevelsSource.engine when engine?.symbol != null && engine?.timeframe != null =>
            l10n.chartLevelsEngine(engine!.symbol!, engine.timeframe!),
          ChartLevelsSource.engine => l10n.chartLevelsModel,
          ChartLevelsSource.reader when reader?.candles != null => l10n.chartLevelsReaderCandles('${reader!.candles}'),
          ChartLevelsSource.reader => l10n.chartLevelsReader,
          ChartLevelsSource.model => l10n.chartLevelsModel,
        },
      if (result.hasLevels && result.levelsSource == ChartLevelsSource.engine && (engine?.latest ?? false))
        l10n.chartLevelsEngineLatest,
      if (result.readerSkipped case final skipped?) l10n.chartReaderSkipped(_readerReason(l10n, skipped)),
    ];

    Widget side(String title, List<double> levels) => Semantics(
          container: true,
          label: '$title: ${levels.map((v) => chartPrice(v, symbol)).join(', ')}',
          excludeSemantics: true,
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(title, style: text.labelMedium!.copyWith(color: c.fg2)),
              const SizedBox(height: AppSpacing.xxs),
              for (final v in levels)
                Text(chartPrice(v, symbol), style: context.type.numSmall.copyWith(color: c.fg), textDirection: TextDirection.ltr),
            ],
          ),
        );

    final sides = [
      if (result.supportLevels.isNotEmpty) side(l10n.chartSupport, result.supportLevels),
      if (result.resistanceLevels.isNotEmpty) side(l10n.chartResistance, result.resistanceLevels),
    ];
    final large = MediaQuery.textScalerOf(context).scale(1) > StatTiles.largeTextScale;

    return AppCard(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          _SectionTitle(l10n.chartKeyLevels),
          if (sides.isNotEmpty) ...[
            const SizedBox(height: AppSpacing.sm),
            if (large)
              for (final (i, s) in sides.indexed) ...[
                if (i > 0) const SizedBox(height: AppSpacing.sm),
                s,
              ]
            else
              IntrinsicHeight(
                child: Row(
                  crossAxisAlignment: CrossAxisAlignment.stretch,
                  children: [
                    for (final (i, s) in sides.indexed) ...[
                      if (i > 0) VerticalDivider(width: AppSpacing.lg, thickness: 1, color: c.hairline),
                      Expanded(child: s),
                    ],
                  ],
                ),
              ),
          ],
          for (final line in source) ...[
            const SizedBox(height: AppSpacing.xs),
            Text(line, style: text.bodySmall!.copyWith(color: c.fg3)),
          ],
        ],
      ),
    );
  }

  static String _readerReason(AppLocalizations l10n, String raw) => switch (raw) {
        'unavailable' => l10n.chartReaderUnavailable,
        'error' => l10n.chartReaderError,
        'no_plot_area' => l10n.chartReaderNoPlot,
        'no_axis' => l10n.chartReaderNoAxis,
        'no_levels' => l10n.chartReaderNoLevels,
        _ => aiRawLabel(raw),
      };
}

class _PatternsCard extends StatelessWidget {
  const _PatternsCard({required this.patterns});

  final List<ChartPatternRead> patterns;

  @override
  Widget build(BuildContext context) {
    final c = context.colors;
    final l10n = AppLocalizations.of(context)!;
    final text = context.textTheme;
    return AppCard(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          _SectionTitle(l10n.chartPatternsTitle),
          for (final p in patterns) ...[
            const SizedBox(height: AppSpacing.sm),
            Semantics(
              container: true,
              label: [
                chartPatternLabel(l10n, p.name),
                if (p.confidence != null) Formatters.percent(p.confidence!),
                if (p.description != null) plainMarkdown(p.description!),
              ].join('. '),
              excludeSemantics: true,
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Wrap(
                    spacing: AppSpacing.xs,
                    crossAxisAlignment: WrapCrossAlignment.center,
                    children: [
                      Text(chartPatternLabel(l10n, p.name), style: text.titleSmall),
                      if (p.confidence != null)
                        Text(
                          Formatters.percent(p.confidence!),
                          style: context.type.numSmall.copyWith(color: c.forecast),
                          textDirection: TextDirection.ltr,
                        ),
                    ],
                  ),
                  if (p.description != null)
                    MarkdownText(p.description!, style: text.bodyMedium, selectable: false, semantics: false),
                ],
              ),
            ),
          ],
        ],
      ),
    );
  }
}

class _IndicatorsCard extends StatelessWidget {
  const _IndicatorsCard({required this.indicators});

  final List<ChartIndicatorRead> indicators;

  @override
  Widget build(BuildContext context) {
    final c = context.colors;
    final l10n = AppLocalizations.of(context)!;
    return AppCard(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          _SectionTitle(l10n.chartIndicatorsTitle),
          for (final i in indicators) ...[
            const SizedBox(height: AppSpacing.xs),
            Semantics(
              container: true,
              label: [i.name, if (i.reading != null) plainMarkdown(i.reading!)].join(': '),
              excludeSemantics: true,
              child: Wrap(
                spacing: AppSpacing.xs,
                children: [
                  Text(i.name, style: context.textTheme.labelLarge),
                  if (i.reading != null)
                    Builder(builder: (context) {
                      final reading = plainMarkdown(i.reading!);
                      final direction = textDirectionFor(reading, Directionality.of(context));
                      return Text(
                        isolateNumbersForRtl(reading, direction),
                        style: context.textTheme.bodyMedium!.copyWith(color: c.fg2),
                        textDirection: direction,
                      );
                    }),
                ],
              ),
            ),
          ],
        ],
      ),
    );
  }
}

/// قائمة نقاط (لماذا / تنبيهات)
class _ListCard extends StatelessWidget {
  const _ListCard({required this.title, required this.items, required this.icon, this.iconColor});

  final String title;
  final List<String> items;
  final IconData icon;
  final Color? iconColor;

  @override
  Widget build(BuildContext context) {
    final c = context.colors;
    return AppCard(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          _SectionTitle(title),
          for (final item in items) ...[
            const SizedBox(height: AppSpacing.xs),
            Row(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                ExcludeSemantics(child: Icon(icon, size: AppSizes.iconSm, color: iconColor ?? c.forecast)),
                const SizedBox(width: AppSpacing.xs),
                Expanded(child: MarkdownText(item, style: context.textTheme.bodyMedium)),
              ],
            ),
          ],
        ],
      ),
    );
  }
}

/// قراءة TRIAD (تجربة / forward test): الحكم + النص، بس لما الخادم بعتهم
class _TriadCard extends StatelessWidget {
  const _TriadCard({required this.triad});

  final ChartTriadRead triad;

  @override
  Widget build(BuildContext context) {
    final c = context.colors;
    final l10n = AppLocalizations.of(context)!;
    final verdict = switch (triad.verdict) {
      'SIGNAL' => l10n.chartTriadSignal,
      'NO_TRADE' => l10n.chartTriadNoTrade,
      _ => aiRawLabel(triad.verdict),
    };
    return AppCard(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          _SectionTitle(l10n.chartTriadTitle),
          const SizedBox(height: AppSpacing.xs),
          Wrap(
            spacing: AppSpacing.sm,
            runSpacing: AppSpacing.xxs,
            crossAxisAlignment: WrapCrossAlignment.center,
            children: [
              Text(verdict, style: context.textTheme.titleSmall),
              Text(l10n.chartTriadDemo, style: context.textTheme.labelSmall!.copyWith(color: c.fg3)),
            ],
          ),
          if (triad.text != null) ...[
            const SizedBox(height: AppSpacing.xs),
            MarkdownText(triad.text!, style: context.textTheme.bodyMedium),
          ],
        ],
      ),
    );
  }
}

/// R7b2: تنبيه واحد آخر الشاشة: نص الخادم (`result.disclaimer`، بلغة الجواب
/// وباتجاهه هو) إذا بعته، وإلا نص التطبيق للتحليل "This analysis is educational,
/// not investment advice." (مش نص الإشارات). شاشات Signals بتضل على NotAdviceNotice.
class ChartDisclaimer extends StatelessWidget {
  const ChartDisclaimer({super.key, this.serverText});

  final String? serverText;

  @override
  Widget build(BuildContext context) {
    final c = context.colors;
    final server = serverText?.trim();
    final text = server == null || server.isEmpty ? AppLocalizations.of(context)!.chartNotAdvice : server;
    return Row(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Padding(
          padding: const EdgeInsets.only(top: 1),
          child: ExcludeSemantics(child: Icon(Icons.info_outline_rounded, size: AppSizes.iconSm, color: c.fg3)),
        ),
        const SizedBox(width: AppSpacing.xs),
        Expanded(
          child: Text(
            text,
            style: context.textTheme.bodySmall!.copyWith(color: c.fg2),
            textDirection: textDirectionFor(text, Directionality.of(context)),
          ),
        ),
      ],
    );
  }
}
