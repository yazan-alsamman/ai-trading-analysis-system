import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/data/clock.dart';
import '../../../core/data/low_data_mode.dart';
import '../../../core/format/formatters.dart';
import '../../../core/network/api_exception.dart';
import '../../../core/theme/theme_context.dart';
import '../../../core/widgets/app_button.dart';
import '../../../core/widgets/app_card.dart';
import '../../../core/widgets/direction_badge.dart';
import '../../../core/widgets/feedback_states.dart';
import '../../../core/widgets/headings.dart';
import '../../../core/widgets/not_advice_notice.dart';
import '../../../core/widgets/page_header.dart';
import '../../../l10n/app_localizations.dart';
import '../../forecast/models/forecast_path.dart';
import '../../markets/data/caching_market_data_repository.dart';
import '../../markets/data/market_providers.dart';
import '../../markets/models/market_models.dart';
import '../../markets/view_models/market_view_model.dart';
import '../../markets/widgets/price_chart.dart';
import '../models/ai_setup.dart';
import '../models/signal_rationale.dart' show kTopReasons;
import '../view_models/ai_setups_view_model.dart';
import '../widgets/ai_setup_widgets.dart';

/// R7a: تفاصيل AI setup حقيقي. كل قسم ما عنده بيانات من الخادم **مخفي** (قرار
/// المستخدم 2026-12-11، بدل D0 4): الثقة بس مع `probability`، الدرجة بس مع `grade`،
/// الأسباب بس مع سبب واحد عالأقل، الشرح بس لما الـ endpoint يرجّع نص.
/// setup خلص (أو من التاريخ) = قراءة بس: النتيجة + R + التواريخ، بلا "Size this trade".
class AiSetupDetailScreen extends ConsumerWidget {
  const AiSetupDetailScreen({super.key, required this.setupId});

  final String setupId;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = AppLocalizations.of(context)!;
    final state = ref.watch(aiSetupDetailProvider(setupId));
    final setup = state.valueOrNull;
    // الاشتراك الحي طول ما التفاصيل مفتوحة (تتحدّث الحالة لحالها)
    if (setup?.symbol case final symbol?) ref.watch(aiSetupsLiveProvider(symbol));

    Widget centered(Widget child) => Center(child: SingleChildScrollView(child: child));

    final body = state.when(
      skipLoadingOnRefresh: true,
      loading: () => LoadingRegion(
        child: ListView(
          padding: EdgeInsets.fromLTRB(AppSpacing.gutter(context), AppSpacing.xs, AppSpacing.gutter(context), 0),
          children: const [
            Skeleton(width: AppSpacing.huge * 3, height: AppSpacing.xl),
            SizedBox(height: AppSpacing.lg),
            Skeleton(height: AppSpacing.huge * 3, radius: AppRadii.card),
          ],
        ),
      ),
      error: (error, _) => centered(
        error is ApiException && error.isOffline
            ? EmptyState(
                illustrated: true,
                icon: Icons.cloud_off_outlined,
                title: l10n.offlineBannerTitle,
                message: l10n.apiErrOffline,
                actionLabel: l10n.tryAgain,
                onAction: () => retryAiSetupDetail(ref, setupId),
              )
            : ErrorState(message: l10n.aiSetupError, onRetry: () => retryAiSetupDetail(ref, setupId)),
      ),
      data: (s) => s == null
          ? centered(EmptyState(
              illustrated: true,
              icon: Icons.search_off_rounded,
              title: l10n.aiSetupNotFound,
              actionLabel: l10n.backToSignals,
              onAction: () => Navigator.of(context).maybePop(),
            ))
          : _Body(setup: s),
    );

    return Scaffold(
      body: SafeArea(
        bottom: false,
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            _Header(symbol: setup?.symbol),
            Expanded(child: body),
          ],
        ),
      ),
    );
  }
}

class _Header extends StatelessWidget {
  const _Header({required this.symbol});

  final String? symbol;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final gutter = AppSpacing.gutter(context);
    final title = symbol ?? l10n.aiSetupBadge;
    return Padding(
      padding: EdgeInsetsDirectional.fromSTEB(gutter - AppSpacing.sm, AppSpacing.xs, gutter, AppSpacing.xs),
      child: Row(
        children: [
          const PageBackButton(),
          const SizedBox(width: AppSpacing.xxs),
          Expanded(
            child: Semantics(
              header: true,
              label: [title, if (symbol != null) l10n.instrumentName(symbol!), l10n.aiSetupBadge].join(', '),
              excludeSemantics: true,
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                mainAxisSize: MainAxisSize.min,
                children: [
                  Text(title, style: context.textTheme.titleLarge),
                  Text(
                    symbol == null ? '' : '${l10n.instrumentName(symbol!)} · ${l10n.aiSetupBadge}',
                    style: context.textTheme.bodySmall,
                  ),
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
  const _Body({required this.setup});

  final AiSetup setup;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final gutter = AppSpacing.gutter(context);
    final now = ref.watch(clockProvider).valueOrNull ?? DateTime.now();
    final current = setup.isCurrentAt(now);
    // خلص فعلًا (نتيجة / حالة نهائية / صلاحيته راحت) - "open" بلا حالة معروفة مش "خلص"
    final ended = !current &&
        (setup.state.isFinal ||
            setup.state.isLive ||
            (setup.outcome != null && setup.outcome != AiSetupOutcome.open));
    final language = Localizations.localeOf(context).languageCode == 'ar' ? 'ar' : 'en';
    final explanation = ref.watch(aiSetupExplanationProvider((setupId: setup.setupId, language: language)));

    final sections = <Widget>[
      _Summary(setup: setup, current: current, now: now),
      if (ended) const _EndedNote(),
      if (setup.hasLevels || setup.riskReward != null || setup.validUntil != null) _PlanCard(setup: setup, current: current),
      if (!current && (setup.outcome != null || setup.realizedR != null || setup.resolvedAt != null))
        _OutcomeCard(setup: setup, now: now),
      if (current && setup.hasLevels && setup.symbol != null) _LevelsChart(setup: setup),
      if (setup.probability != null) _ConfidenceCard(probability: setup.probability!),
      if (setup.grade != null) _GradeCard(grade: setup.grade!),
      if (setup.reasons.isNotEmpty) _ReasonsCard(reasons: setup.reasons),
      // الشرح: سطر تحميل صغير، وبعدين النص أو ولا شي (غير متاح / خطأ = مخفي)
      if (explanation.isLoading) const _ExplanationLoading(),
      if (explanation.valueOrNull case final text?) _ExplanationCard(text: text),
      if (current) _SizeCard(setupId: setup.setupId),
      const _MadeByNote(),
      const NotAdviceNotice(),
    ];

    return ListView(
      padding: EdgeInsets.fromLTRB(gutter, AppSpacing.xs, gutter, AppSpacing.xxl),
      children: [
        for (final (i, section) in sections.indexed) ...[
          if (i > 0) const SizedBox(height: AppSpacing.md),
          KeyedSubtree(key: ValueKey(section.runtimeType), child: section),
        ],
      ],
    );
  }
}

/// الاتجاه (سهم + كلمة) + الحالة (أو النتيجة) + الإطار، وتحتهن الأوقات
class _Summary extends StatelessWidget {
  const _Summary({required this.setup, required this.current, required this.now});

  final AiSetup setup;
  final bool current;
  final DateTime now;

  @override
  Widget build(BuildContext context) {
    final c = context.colors;
    final l10n = AppLocalizations.of(context)!;
    final showState = setup.state != AiSetupState.unknown || setup.stateRaw != null;
    final times = [
      if (setup.generatedAt case final t?) l10n.aiSetupPublished(aiTime(context, t, now: now)),
    ].join(' · ');

    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Semantics(
          container: true,
          label: [
            setup.direction.label(l10n),
            if (showState) aiStateLabel(l10n, setup.state, setup.stateRaw),
            setup.timeframe,
          ].join(', '),
          excludeSemantics: true,
          child: Wrap(
            spacing: AppSpacing.sm,
            runSpacing: AppSpacing.xs,
            crossAxisAlignment: WrapCrossAlignment.center,
            children: [
              DirectionBadge(setup.direction),
              if (showState) AiStateBadge(state: setup.state, raw: setup.stateRaw),
              Text(setup.timeframe, style: context.type.numSmall),
            ],
          ),
        ),
        if (times.isNotEmpty) ...[
          const SizedBox(height: AppSpacing.xs),
          Text(times, style: context.textTheme.labelMedium!.copyWith(color: c.fg3)),
        ],
        if (current && setup.late) ...[
          const SizedBox(height: AppSpacing.xs),
          Text(l10n.aiLate, style: context.textTheme.labelMedium!.copyWith(color: c.fg2)),
        ],
      ],
    );
  }
}

class _EndedNote extends StatelessWidget {
  const _EndedNote();

  @override
  Widget build(BuildContext context) {
    final c = context.colors;
    final l10n = AppLocalizations.of(context)!;
    return Row(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        ExcludeSemantics(child: Icon(Icons.history_rounded, size: AppSizes.iconSm, color: c.fg2)),
        const SizedBox(width: AppSpacing.xs),
        Expanded(child: Text(l10n.aiSetupEndedNote, style: context.textTheme.bodySmall!.copyWith(color: c.fg2))),
      ],
    );
  }
}

/// الخطة: الدخول / الوقف / الهدف / العائد : المخاطرة / الصلاحية (الموجود بس)
class _PlanCard extends StatelessWidget {
  const _PlanCard({required this.setup, required this.current});

  final AiSetup setup;
  final bool current;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    return AppCard(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Semantics(header: true, child: Eyebrow(l10n.signalPlanTitle)),
          const SizedBox(height: AppSpacing.xs),
          AiPlanLines(setup: setup, symbol: setup.symbol ?? ''),
          if (current && setup.validUntil != null)
            AiLevelLine(label: l10n.validUntil('').trim(), value: aiTime(context, setup.validUntil!)),
        ],
      ),
    );
  }
}

/// setup خلص: النتيجة (شارة) + R بالإشارة + وقت الانتهاء
class _OutcomeCard extends StatelessWidget {
  const _OutcomeCard({required this.setup, required this.now});

  final AiSetup setup;
  final DateTime now;

  @override
  Widget build(BuildContext context) {
    final c = context.colors;
    final l10n = AppLocalizations.of(context)!;
    final r = setup.realizedR;
    return AppCard(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Semantics(header: true, child: Eyebrow(l10n.aiOutcomeTitle)),
          const SizedBox(height: AppSpacing.xs),
          Semantics(
            container: true,
            label: [
              if (setup.outcome case final o?) aiOutcomeLabel(l10n, o, setup.outcomeRaw),
              if (r != null) '${l10n.aiResultR} ${aiSignedRLabel(l10n, r)}',
              if (setup.resolvedAt case final t?) l10n.aiSetupResolved(aiTime(context, t, now: now)),
            ].join(', '),
            excludeSemantics: true,
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Wrap(
                  spacing: AppSpacing.sm,
                  runSpacing: AppSpacing.xs,
                  crossAxisAlignment: WrapCrossAlignment.center,
                  children: [
                    if (setup.outcome case final o?) AiOutcomeBadge(outcome: o, raw: setup.outcomeRaw),
                    if (r != null)
                      Row(
                        mainAxisSize: MainAxisSize.min,
                        children: [
                          Text('${l10n.aiResultR} ', style: context.textTheme.bodyMedium),
                          AiSignedRText(r, style: context.type.num),
                        ],
                      ),
                  ],
                ),
                if (setup.resolvedAt case final t?) ...[
                  const SizedBox(height: AppSpacing.xs),
                  Text(
                    l10n.aiSetupResolved(aiTime(context, t, now: now)),
                    style: context.textTheme.labelMedium!.copyWith(color: c.fg3),
                  ),
                ],
              ],
            ),
          ),
        ],
      ),
    );
  }
}

/// رسم صغير 15m بخطوط الدخول / الوقف / الهدف الحقيقية بس
class _LevelsChart extends ConsumerWidget {
  const _LevelsChart({required this.setup});

  final AiSetup setup;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = AppLocalizations.of(context)!;
    final symbol = setup.symbol!;
    final instrument = ref.watch(instrumentProvider(symbol));
    if (instrument == null) return const SizedBox.shrink();
    final key = (symbol, Timeframe.m15);
    final candles = ref.watch(liveCandlesProvider(key));

    Widget box(Widget child) => SizedBox(
          height: PriceChart.compactHeight,
          child: Center(child: SingleChildScrollView(child: child)),
        );

    return AppCard(
      padding: const EdgeInsets.fromLTRB(AppSpacing.sm, AppSpacing.sm, AppSpacing.xs, AppSpacing.sm),
      child: candles.when(
        skipLoadingOnRefresh: true,
        loading: () => const Skeleton(height: PriceChart.compactHeight, radius: AppRadii.card),
        error: (error, __) => box(
          error is MarketOfflineException
              ? EmptyState(icon: Icons.cloud_off_outlined, title: l10n.offlineBannerTitle, message: l10n.chartOfflineNoCache)
              : ErrorState(message: l10n.chartError, onRetry: () => ref.invalidate(liveCandlesProvider(key))),
        ),
        data: (list) => list.isEmpty
            ? box(EmptyState(icon: Icons.candlestick_chart_outlined, title: l10n.chartEmpty))
            : PriceChart(
                candles: list,
                instrument: instrument,
                timeframe: Timeframe.m15,
                chartType: ChartType.candles,
                indicators: const {},
                levels: ChartLevels(entry: setup.entry, stop: setup.sl, target: setup.tp),
                height: PriceChart.compactHeight,
                animated: !ref.watch(lowDataModeProvider),
              ),
      ),
    );
  }
}

/// "Confidence": بس مع احتمال من الخادم. كلمة الاحتمال بنفس قاعدة التوقّع
/// ("High probability")، وأبدًا كلمة وعد.
class _ConfidenceCard extends StatelessWidget {
  const _ConfidenceCard({required this.probability});

  final double probability;

  @override
  Widget build(BuildContext context) {
    final c = context.colors;
    final l10n = AppLocalizations.of(context)!;
    final word = switch (ForecastLikelihood.of(probability)) {
      ForecastLikelihood.high => l10n.aiConfidenceHigh,
      ForecastLikelihood.moderate => l10n.aiConfidenceModerate,
      ForecastLikelihood.low => l10n.aiConfidenceLow,
    };
    final percent = Formatters.percent(probability);
    return AppCard(
      child: Semantics(
        container: true,
        label: '${l10n.aiConfidenceTitle}, $percent, $word. ${l10n.probabilityCaption}. ${l10n.aiConfidenceNote}',
        excludeSemantics: true,
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Eyebrow(l10n.aiConfidenceTitle),
            const SizedBox(height: AppSpacing.xs),
            Wrap(
              spacing: AppSpacing.sm,
              crossAxisAlignment: WrapCrossAlignment.center,
              children: [
                Text(percent, style: context.type.numLarge.copyWith(color: c.forecast), textDirection: TextDirection.ltr),
                Text(word, style: context.textTheme.titleSmall),
              ],
            ),
            Text(l10n.probabilityCaption, style: context.textTheme.bodySmall),
            const SizedBox(height: AppSpacing.xxs),
            Text(l10n.aiConfidenceNote, style: context.textTheme.labelSmall!.copyWith(color: c.fg3)),
          ],
        ),
      ),
    );
  }
}

class _GradeCard extends StatelessWidget {
  const _GradeCard({required this.grade});

  final String grade;

  @override
  Widget build(BuildContext context) {
    final c = context.colors;
    final l10n = AppLocalizations.of(context)!;
    return AppCard(
      child: Semantics(
        container: true,
        label: '${l10n.aiGrade(grade)}. ${l10n.aiGradeNote}',
        excludeSemantics: true,
        child: Row(
          children: [
            ExcludeSemantics(child: Icon(Icons.workspace_premium_outlined, size: AppSizes.iconMd, color: c.forecast)),
            const SizedBox(width: AppSpacing.sm),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(l10n.aiGrade(grade), style: context.textTheme.titleSmall),
                  Text(l10n.aiGradeNote, style: context.textTheme.bodySmall),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }
}

/// "Reasons": كما بعتها الخادم؛ أول [kTopReasons] والباقي ورا "More reasons"
class _ReasonsCard extends StatefulWidget {
  const _ReasonsCard({required this.reasons});

  final List<String> reasons;

  @override
  State<_ReasonsCard> createState() => _ReasonsCardState();
}

class _ReasonsCardState extends State<_ReasonsCard> {
  bool _expanded = false;

  @override
  Widget build(BuildContext context) {
    final c = context.colors;
    final l10n = AppLocalizations.of(context)!;
    final all = widget.reasons;
    final hidden = all.length - kTopReasons;
    final shown = _expanded || hidden <= 0 ? all : all.take(kTopReasons);
    return AppCard(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Semantics(header: true, child: Eyebrow(l10n.aiReasonsTitle)),
          const SizedBox(height: AppSpacing.xs),
          for (final reason in shown)
            Padding(
              padding: const EdgeInsets.symmetric(vertical: AppSpacing.xxs),
              child: Row(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  ExcludeSemantics(child: Icon(Icons.chevron_right_rounded, size: AppSizes.iconMd, color: c.forecast)),
                  const SizedBox(width: AppSpacing.xs),
                  Expanded(child: Text(reason, style: context.textTheme.bodyMedium)),
                ],
              ),
            ),
          if (hidden > 0)
            Align(
              alignment: AlignmentDirectional.centerStart,
              child: AppButton.ghost(
                label: _expanded ? l10n.reasonsShowLess : l10n.reasonsShowMore('$hidden'),
                trailingIcon: _expanded ? Icons.expand_less_rounded : Icons.expand_more_rounded,
                compact: true,
                onPressed: () => setState(() => _expanded = !_expanded),
              ),
            ),
        ],
      ),
    );
  }
}

class _ExplanationLoading extends StatelessWidget {
  const _ExplanationLoading();

  @override
  Widget build(BuildContext context) {
    final c = context.colors;
    final l10n = AppLocalizations.of(context)!;
    return Row(
      children: [
        const SizedBox.square(dimension: 16, child: CircularProgressIndicator(strokeWidth: 2)),
        const SizedBox(width: AppSpacing.xs),
        Expanded(child: Text(l10n.aiExplanationLoading, style: context.textTheme.bodySmall!.copyWith(color: c.fg2))),
      ],
    );
  }
}

class _ExplanationCard extends StatelessWidget {
  const _ExplanationCard({required this.text});

  final String text;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    return AppCard(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Semantics(header: true, child: Eyebrow(l10n.aiExplanationTitle)),
          const SizedBox(height: AppSpacing.xs),
          Text(text, style: context.textTheme.bodyMedium),
        ],
      ),
    );
  }
}

/// "Size this trade" من الخادم بس (ولا مرة computeTradeSize المحلي لـ setup حقيقي)
class _SizeCard extends ConsumerWidget {
  const _SizeCard({required this.setupId});

  final String setupId;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final c = context.colors;
    final l10n = AppLocalizations.of(context)!;
    final size = ref.watch(aiSetupSizeProvider(setupId));

    Widget line(IconData icon, String text, {Color? color}) => Row(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            ExcludeSemantics(child: Icon(icon, size: AppSizes.iconSm, color: color ?? c.fg2)),
            const SizedBox(width: AppSpacing.xs),
            Expanded(child: Text(text, style: context.textTheme.bodySmall!.copyWith(color: c.fg2))),
          ],
        );

    final Widget content = size.when(
      skipLoadingOnRefresh: true,
      loading: () => line(Icons.calculate_outlined, l10n.aiSizeLoading),
      error: (error, _) => Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          line(
            Icons.error_outline_rounded,
            error is ApiException && error.isOffline ? l10n.apiErrOffline : l10n.aiSizeError,
          ),
          AppButton.ghost(
            label: l10n.tryAgain,
            compact: true,
            onPressed: () => ref.invalidate(aiSetupSizeProvider(setupId)),
          ),
        ],
      ),
      data: (result) => switch (result) {
        AiSizeReady(:final size) => Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              AiLevelLine(label: l10n.aiSizeLots, value: Formatters.trimZeros(size.lots.toStringAsFixed(2))),
              AiLevelLine(
                label: l10n.aiSizeRisk,
                value: size.currency == null
                    ? Formatters.trimZeros(size.riskAmount.toStringAsFixed(2))
                    : Formatters.money(size.riskAmount, size.currency!),
              ),
              if (size.marginRequired case final m?)
                AiLevelLine(
                  label: l10n.aiSizeMargin,
                  value: size.currency == null
                      ? Formatters.trimZeros(m.toStringAsFixed(2))
                      : Formatters.money(m, size.currency!),
                ),
              if (!size.feasible) ...[
                const SizedBox(height: AppSpacing.xxs),
                line(Icons.warning_amber_rounded, l10n.aiSizeNotFeasible, color: c.warning),
              ],
              for (final w in size.warnings) ...[
                const SizedBox(height: AppSpacing.xxs),
                line(Icons.info_outline_rounded, w),
              ],
            ],
          ),
        AiSizeUnavailable(:final message, :final needsRiskProfile) => Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              line(Icons.info_outline_rounded, message ?? l10n.aiSizeUnavailable),
              if (needsRiskProfile) ...[
                const SizedBox(height: AppSpacing.xxs),
                line(Icons.settings_outlined, l10n.aiSizeNeedsProfile),
              ],
            ],
          ),
      },
    );

    return AppCard(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Semantics(header: true, child: Eyebrow(l10n.sizeTrade)),
          const SizedBox(height: AppSpacing.xs),
          content,
        ],
      ),
    );
  }
}

class _MadeByNote extends StatelessWidget {
  const _MadeByNote();

  @override
  Widget build(BuildContext context) {
    final c = context.colors;
    final l10n = AppLocalizations.of(context)!;
    return Row(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        ExcludeSemantics(child: Icon(Icons.auto_awesome_outlined, size: AppSizes.iconSm, color: c.forecast)),
        const SizedBox(width: AppSpacing.xs),
        Expanded(child: Text(l10n.aiSetupMadeBy, style: context.textTheme.bodySmall!.copyWith(color: c.fg2))),
      ],
    );
  }
}
