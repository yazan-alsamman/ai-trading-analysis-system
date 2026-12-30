import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../app/router/app_navigator.dart';
import '../../../core/data/clock.dart';
import '../../../core/data/low_data_mode.dart';
import '../../../core/format/formatters.dart';
import '../../../core/format/unit_text.dart';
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
import '../../ai_trades/widgets/ai_take_section.dart';
import '../../markets/data/caching_market_data_repository.dart';
import '../../markets/data/market_providers.dart';
import '../../markets/models/market_models.dart';
import '../../markets/view_models/market_view_model.dart';
import '../../markets/widgets/price_chart.dart';
import '../../risk/models/risk_profile.dart';
import '../models/ai_setup.dart';
import '../view_models/ai_setup_size_view_model.dart';
import '../view_models/ai_setups_view_model.dart';
import '../widgets/ai_setup_widgets.dart';

/// R7a: تفاصيل AI setup حقيقي. كل قسم ما عنده بيانات من الخادم **مخفي** (قرار
/// المستخدم 2026-12-11، بدل D0 4): الثقة بس مع `probability`، الدرجة بس مع `grade`،
/// الأسباب بس مع سبب واحد عالأقل، الشرح بس لما الـ endpoint يرجّع نص.
/// setup خلص (أو من التاريخ) = قراءة بس: النتيجة + R + التواريخ، بلا "Size this trade".
/// R9: قسم الحجم للحالي بس، ومخفي بلا دخول أو وقف (بلا فراغ).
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
    // R9: الحجم بيُحسب بس للحالي؛ مخفي = ما في قسم ولا فراغ
    final SetupSizeView sizeView = current
        ? ref.watch(setupSizeViewProvider((
            setupId: setup.setupId,
            entry: setup.entry,
            stop: setup.sl,
            buy: setup.direction == SignalDirection.long,
          )))
        : const SetupSizeHidden();

    final sections = <Widget>[
      // R7a2: الرأس (الاتجاه + الحالة) والخطة بتلات أعمدة بكرت واحد
      _SetupCard(setup: setup, current: current, ended: ended, now: now),
      if (current && setup.hasLevels && setup.symbol != null) _LevelsChart(setup: setup),
      if (setup.probability != null) _ConfidenceCard(probability: setup.probability!),
      if (setup.grade != null) _GradeCard(grade: setup.grade!),
      if (setup.reasons.isNotEmpty) _ReasonsCard(reasons: setup.reasons),
      // الشرح: سطر تحميل صغير، وبعدين النص أو ولا شي (غير متاح / خطأ = مخفي)
      if (explanation.isLoading) const _ExplanationLoading(),
      if (explanation.valueOrNull case final text?) _ExplanationCard(text: text),
      if (sizeView is! SetupSizeHidden) _SizeCard(setupId: setup.setupId, view: sizeView),
      // MOBILE-AI-TRADES: "I took this trade" (حالي) / "In your journal" (مأخود)
      if (AiTakeSection.isShown(ref, setup, live: current)) AiTakeSection(setup: setup, live: current),
      if (!current && (setup.outcome != null || setup.realizedR != null || setup.resolvedAt != null))
        _OutcomeCard(setup: setup),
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

/// الكرت البطل: الاتجاه (سهم + كلمة) + الحالة + الإطار، وقت النشر، "Late" /
/// "انتهت"، وتحتهم الخطة بتلات أعمدة + R:R + الوقت الباقي (للحالي بس)
class _SetupCard extends StatelessWidget {
  const _SetupCard({required this.setup, required this.current, required this.ended, required this.now});

  final AiSetup setup;
  final bool current;
  final bool ended;
  final DateTime now;

  @override
  Widget build(BuildContext context) {
    final c = context.colors;
    final l10n = AppLocalizations.of(context)!;
    final showState = setup.state != AiSetupState.unknown || setup.stateRaw != null;
    final validity = current && setup.validUntil != null ? aiValidForText(l10n, setup.validUntil!, now) : null;
    final rr = setup.riskReward;
    final hasPlan = setup.entry != null || setup.sl != null || setup.tp != null || rr != null || validity != null;

    return AppCard(
      highlight: current,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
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
                Text(setup.timeframe, style: context.type.numSmall, textDirection: TextDirection.ltr),
              ],
            ),
          ),
          if (setup.generatedAt case final t?) ...[
            const SizedBox(height: AppSpacing.xs),
            Text(
              l10n.aiSetupPublished(aiTime(context, t, now: now)),
              style: context.textTheme.labelMedium!.copyWith(color: c.fg3),
            ),
          ],
          if (current && setup.late) ...[
            const SizedBox(height: AppSpacing.xs),
            AiNoteLine(icon: Icons.history_toggle_off_rounded, text: l10n.aiLate, iconColor: c.warning),
          ],
          if (ended) ...[
            const SizedBox(height: AppSpacing.xs),
            AiNoteLine(icon: Icons.history_rounded, text: l10n.aiSetupEndedNote),
          ],
          if (hasPlan) ...[
            const SizedBox(height: AppSpacing.md),
            Divider(height: 1, thickness: 1, color: c.hairline),
            const SizedBox(height: AppSpacing.md),
            Semantics(header: true, child: Eyebrow(l10n.signalPlanTitle)),
            const SizedBox(height: AppSpacing.sm),
            AiPlanRow(setup: setup, symbol: setup.symbol ?? ''),
            if (rr != null || validity != null) ...[
              const SizedBox(height: AppSpacing.sm),
              Wrap(
                spacing: AppSpacing.md,
                runSpacing: AppSpacing.xs,
                crossAxisAlignment: WrapCrossAlignment.center,
                children: [
                  if (rr != null)
                    Semantics(
                      container: true,
                      label: '${l10n.riskRewardLabel}, ${aiRiskReward(rr)}',
                      excludeSemantics: true,
                      child: AiRiskRewardText(rr),
                    ),
                  if (validity != null)
                    Row(
                      mainAxisSize: MainAxisSize.min,
                      children: [
                        ExcludeSemantics(child: Icon(Icons.schedule_rounded, size: AppSizes.iconSm, color: c.fg2)),
                        const SizedBox(width: AppSpacing.xxs),
                        Flexible(
                          child: Text(validity, style: context.textTheme.labelMedium!.copyWith(color: c.fg2)),
                        ),
                      ],
                    ),
                ],
              ),
            ],
          ],
        ],
      ),
    );
  }
}

/// setup خلص: النتيجة (أيقونة + كلمة) + R المحقّق كبير بالإشارة + وقت الفتح /
/// الإغلاق (توقيت الجهاز). عقدة صوتية وحدة.
class _OutcomeCard extends StatelessWidget {
  const _OutcomeCard({required this.setup});

  final AiSetup setup;

  @override
  Widget build(BuildContext context) {
    final c = context.colors;
    final l10n = AppLocalizations.of(context)!;
    final r = setup.realizedR;
    final times = [
      if (setup.generatedAt case final t?) l10n.aiSetupOpened(aiDateTime(context, t)),
      if (setup.resolvedAt case final t?) l10n.aiSetupClosed(aiDateTime(context, t)),
    ];
    return AppCard(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Semantics(header: true, child: Eyebrow(l10n.aiOutcomeTitle)),
          const SizedBox(height: AppSpacing.sm),
          Semantics(
            container: true,
            label: [
              if (setup.outcome case final o?) aiOutcomeLabel(l10n, o, setup.outcomeRaw),
              if (r != null) '${l10n.aiResultR} ${aiSignedRLabel(l10n, r)}',
              ...times,
            ].join(', '),
            excludeSemantics: true,
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                if (setup.outcome case final o?) AiOutcomeBadge(outcome: o, raw: setup.outcomeRaw),
                if (r != null) ...[
                  const SizedBox(height: AppSpacing.sm),
                  Text(l10n.aiResultR, style: context.textTheme.labelMedium!.copyWith(color: c.fg2)),
                  FittedBox(
                    fit: BoxFit.scaleDown,
                    alignment: AlignmentDirectional.centerStart,
                    child: AiSignedRText(r, style: context.type.numHero),
                  ),
                ],
                if (times.isNotEmpty) const SizedBox(height: AppSpacing.xs),
                for (final line in times) ...[
                  const SizedBox(height: AppSpacing.xxs / 2),
                  Text(line, style: context.textTheme.labelMedium!.copyWith(color: c.fg3)),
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
    // 0.7+ عالي، 0.6+ متوسط، غير هيك منخفض (نفس عتبات قبل G1)
    final word = probability >= 0.7
        ? l10n.aiConfidenceHigh
        : probability >= 0.6
            ? l10n.aiConfidenceModerate
            : l10n.aiConfidenceLow;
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

/// R9: قسم الحجم (USER DECISION 2026-12-13): التقدير + المدخلات + "Edit my limits"،
/// أو سطر الدعوة لما الحدود مش محددة. المصدر والمنطق: [setupSizeViewProvider].
class _SizeCard extends ConsumerWidget {
  const _SizeCard({required this.setupId, required this.view});

  final String setupId;
  final SetupSizeView view;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final c = context.colors;
    final l10n = AppLocalizations.of(context)!;

    Widget line(IconData icon, String text, {Color? color}) => Row(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            ExcludeSemantics(child: Icon(icon, size: AppSizes.iconSm, color: color ?? c.fg2)),
            const SizedBox(width: AppSpacing.xs),
            Expanded(child: Text(text, style: context.textTheme.bodySmall!.copyWith(color: color ?? c.fg2))),
          ],
        );

    final Widget content = switch (view) {
      SetupSizeHidden() => const SizedBox.shrink(),
      SetupSizeNeedsLimits() => _SetLimitsLine(onTap: () => context.pushSetupRiskLimits(setupId)),
      SetupSizeLoading() => line(Icons.calculate_outlined, l10n.aiSizeLoading),
      SetupSizeFailed(:final offline, :final canRetry) => Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            line(
              offline ? Icons.cloud_off_outlined : Icons.error_outline_rounded,
              offline ? l10n.sizeOfflineNoSpec : l10n.aiSizeError,
            ),
            if (canRetry)
              AppButton.ghost(label: l10n.tryAgain, compact: true, onPressed: () => retrySetupSize(ref, setupId)),
          ],
        ),
      // PR #184: رفض الخادم = رسالته بس، بلا رقم ولا تقدير جهاز
      SetupSizeRefused(:final reason, :final isGuard) => Semantics(
          liveRegion: true,
          child: line(
            isGuard ? Icons.warning_amber_rounded : Icons.info_outline_rounded,
            switch (reason) {
              SetupSizeRefusal.dailyLoss => l10n.sizeDailyReached,
              SetupSizeRefusal.drawdown => l10n.sizeDrawdownReached,
              SetupSizeRefusal.guard => l10n.sizeServerGuard,
              SetupSizeRefusal.unavailable => l10n.sizeUnavailableNow,
            },
            color: isGuard ? c.warning : null,
          ),
        ),
      final SetupSizeShown shown => _SizeEstimate(
          shown: shown,
          onEdit: () => context.pushSetupRiskLimits(setupId),
        ),
    };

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

/// "Set your risk limits to see a position size for this setup · Set": سطر واحد
/// هادي = عقدة وحدة بتنكبس (استثناء مقصود لقاعدة "بلا placeholder": دعوة لفعل)
class _SetLimitsLine extends StatelessWidget {
  const _SetLimitsLine({required this.onTap});

  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final c = context.colors;
    final l10n = AppLocalizations.of(context)!;
    final style = context.textTheme.bodyMedium!.copyWith(color: c.fg2);
    // عقدة وحدة بتنكبس (container + onTap: الـ InkWell جوّا مستبعد من الشجرة)
    return Semantics(
      container: true,
      button: true,
      label: '${l10n.sizeSetLimitsLine}. ${l10n.sizeSetAction}',
      onTap: onTap,
      excludeSemantics: true,
      child: InkWell(
        onTap: onTap,
        borderRadius: AppRadii.field,
        child: ConstrainedBox(
          constraints: const BoxConstraints(minHeight: AppSizes.minTap),
          child: Padding(
            padding: const EdgeInsets.symmetric(vertical: AppSpacing.xs),
            child: Row(
              children: [
                Icon(Icons.shield_outlined, size: AppSizes.iconSm, color: c.fg2),
                const SizedBox(width: AppSpacing.xs),
                Expanded(
                  child: Text.rich(
                    TextSpan(
                      text: '${l10n.sizeSetLimitsLine} · ',
                      children: [
                        TextSpan(
                          text: l10n.sizeSetAction,
                          style: style.copyWith(color: c.fg, fontWeight: FontWeight.w600),
                        ),
                      ],
                    ),
                    style: style,
                  ),
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}

/// اللوتات + المخاطرة + المدخلات + "تقدير مش نصيحة" (جملة وحدة للقارئ) + "Edit my limits"
class _SizeEstimate extends StatelessWidget {
  const _SizeEstimate({required this.shown, required this.onEdit});

  final SetupSizeShown shown;
  final VoidCallback onEdit;

  @override
  Widget build(BuildContext context) {
    final c = context.colors;
    final l10n = AppLocalizations.of(context)!;
    final s = shown;
    // R9b: القيم بالسطرين (LTR) = رقم / رمز "USD" معزول؛ سطر المدخلات = جملة
    // من قالب ("1% من 10,000 دولار، والوقف على بُعد 4.5 دولار")
    final u = UnitText(l10n);
    final lots = u.lotsValue(s.lots);
    final risk = u.moneyCode(s.riskAmount, s.currency);
    final inputs = l10n.sizeInputs(
      u.percent(s.riskPct),
      u.money(s.balance, s.currency),
      u.money(s.stopDistance, kRiskAccountCurrency),
    );
    final String? warning = s.dailyLossReached
        ? l10n.sizeDailyReached
        : s.drawdownReached
            ? l10n.sizeDrawdownReached
            : s.belowMinimum
                ? l10n.sizeBelowMinimum
                : !s.feasible
                    ? l10n.aiSizeNotFeasible
                    : null;
    // MOBILE-16: مصدر الرقم (والخادم لسّا عم يحسب = مؤشّر صغير، ما بيوقف شي)
    final String sourceLabel = s.pending
        ? l10n.sizeCheckingServer
        : switch (s.source) {
            SetupSizeSource.server => l10n.sizeFromServer,
            SetupSizeSource.offline => l10n.sizeOfflineEstimate,
            SetupSizeSource.device => l10n.sizeDeviceEstimate,
          };
    final spoken = stripBidiIsolates([
      if (warning == null) l10n.sizeSpoken(lots, u.money(s.riskAmount, s.currency)) else warning,
      sourceLabel,
      inputs,
      l10n.sizeEstimateNote,
    ].join('. '));

    Widget note(IconData icon, String text, {Color? color}) => Padding(
          padding: const EdgeInsets.only(top: AppSpacing.xxs),
          child: Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Icon(icon, size: AppSizes.iconSm, color: color ?? c.fg2),
              const SizedBox(width: AppSpacing.xs),
              Expanded(child: Text(text, style: context.textTheme.bodySmall!.copyWith(color: color ?? c.fg2))),
            ],
          ),
        );

    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Semantics(
          container: true,
          label: spoken,
          excludeSemantics: true,
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              if (warning == null) ...[
                AiLevelLine(label: l10n.aiSizeLots, value: lots),
                AiLevelLine(label: l10n.aiSizeRisk, value: risk),
              ] else
                note(Icons.warning_amber_rounded, warning, color: c.warning),
              if (s.pending)
                Padding(
                  padding: const EdgeInsets.only(top: AppSpacing.xxs),
                  child: Row(
                    children: [
                      SizedBox.square(
                        dimension: AppSizes.iconSm,
                        child: CircularProgressIndicator(strokeWidth: AppSizes.hairline * 2, color: c.fg2),
                      ),
                      const SizedBox(width: AppSpacing.xs),
                      Expanded(child: Text(sourceLabel, style: context.textTheme.bodySmall!.copyWith(color: c.fg2))),
                    ],
                  ),
                )
              else
                note(
                  switch (s.source) {
                    SetupSizeSource.server => Icons.cloud_done_outlined,
                    SetupSizeSource.offline => Icons.cloud_off_outlined,
                    SetupSizeSource.device => Icons.phone_android_outlined,
                  },
                  sourceLabel,
                ),
              note(Icons.tune_rounded, inputs),
              note(Icons.info_outline_rounded, l10n.sizeEstimateNote),
            ],
          ),
        ),
        Align(
          alignment: AlignmentDirectional.centerStart,
          child: AppButton.ghost(label: l10n.sizeEditLimits, compact: true, onPressed: onEdit),
        ),
      ],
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
