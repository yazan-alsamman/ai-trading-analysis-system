import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../app/router/app_navigator.dart';
import '../../../core/data/network_status.dart';
import '../../../core/format/unit_text.dart';
import '../../../core/network/api_error_text.dart';
import '../../../core/network/api_exception.dart';
import '../../../core/theme/theme_context.dart';
import '../../../core/widgets/app_button.dart';
import '../../../core/widgets/app_card.dart';
import '../../../core/widgets/app_illustration.dart';
import '../../../core/widgets/direction_text.dart';
import '../../../core/widgets/feedback_states.dart';
import '../../../core/widgets/headings.dart';
import '../../../core/widgets/motion.dart';
import '../../../core/widgets/price_flash.dart';
import '../../../core/widgets/segment_label.dart';
import '../../../core/widgets/stat_tiles.dart';
import '../../../l10n/app_localizations.dart';
import '../../ai_trades/widgets/ai_trades_link.dart';
import '../../markets/data/instrument_resolver.dart';
import '../../markets/data/market_providers.dart';
import '../../markets/data/market_status.dart';
import '../../markets/widgets/gold_price_status.dart';
import '../../markets/widgets/market_status_pill.dart';
import '../models/ai_setup_stats.dart';
import '../view_models/ai_setups_view_model.dart';
import 'ai_hit_rate_help_sheet.dart';
import 'ai_setup_widgets.dart';

// ═══════════════════════════════════════════════════════════
// R7a2: تبويب Signals = بيانات حقيقية بس (قرار المستخدم 2026-12-12). لكل أداة
// حقيقية (الذهب اليوم): كرت الرأس (السعر الحي + الشارة + المتابعة)، الـ setup
// الحالي، "AI performance" من إحصاءات الخادم (MOBILE-AI-STATS)، و"Past setups" (كروت lazy +
// "Show more"). كل قسم بيتحمّل ويفشل لحاله.
// ═══════════════════════════════════════════════════════════

/// الأقسام كـ sliver (جوّا CustomScrollView تبع التبويب). `aiSetups` مطفي أو
/// ولا أداة حقيقية = حالة فاضية هادية (ولا setup محاكى أبدًا).
///
/// [afterPerformance]: slivers التبويب اللي بتيجي مباشرة بعد "AI performance" وقبل
/// "Past setups" (بالـ Signals: «مقترحات لك» ثم Strategy lab). بالحالات الفاضية /
/// التحميل / الخطأ بتطلع تحت الحالة، حتى ما تختفي.
///
/// [afterHeader]: slivers مباشرة تحت كرت الذهب (أول أداة)، قبل الـ setup الحالي
/// (بالـ Signals: كرت GOLD APEX). بلا أدوات بتطلع فوق الحالة.
class AiSetupsSection extends ConsumerWidget {
  const AiSetupsSection({super.key, this.afterHeader = const [], this.afterPerformance = const []});

  final List<Widget> afterHeader;
  final List<Widget> afterPerformance;

  /// السحب للتحديث: الحالي + التاريخ + المتابعة (فشل قسم بيضل بقسمه)
  static Future<void> refresh(WidgetRef ref) async {
    if (ref.read(resolvedInstrumentsProvider).hasError) ref.invalidate(resolvedInstrumentsProvider);
    final symbols = ref.read(aiSetupSymbolsProvider);
    if (symbols.isEmpty) return;
    await Future.wait([
      ref.read(aiSetupsStoreProvider.notifier).refresh().catchError((Object _) {}),
      for (final s in symbols) ...[
        if (ref.exists(aiSetupHistoryViewModelProvider(s)))
          ref.read(aiSetupHistoryViewModelProvider(s).notifier).refresh().catchError((Object _) {}),
        if (ref.exists(aiSetupStatsProvider(s)))
          ref.refresh(aiSetupStatsProvider(s).future).then((_) {}).catchError((Object _) {}),
      ],
    ]);
    for (final s in symbols) {
      // المتابعة: بس إذا فشلت قبل (ما منبدّل switch شغّال تحت إيد المستخدم)
      if (ref.read(aiFollowViewModelProvider(s)).hasError) ref.invalidate(aiFollowViewModelProvider(s));
    }
  }

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = AppLocalizations.of(context)!;
    final symbols = ref.watch(aiSetupSymbolsProvider);
    // الاشتراك الحي طول ما التبويب مبني (مش بس لما الكرت ظاهر)
    for (final s in symbols) {
      ref.watch(aiSetupsLiveProvider(s));
    }
    if (symbols.isEmpty) {
      final resolved = ref.watch(resolvedInstrumentsProvider);
      final Widget state;
      if (resolved.isLoading && !resolved.hasValue) {
        state = const SliverToBoxAdapter(
          child: LoadingRegion(child: Skeleton(height: AppSpacing.huge * 3, radius: AppRadii.heroCard)),
        );
      } else if (resolved.hasError && !resolved.hasValue) {
        state = SliverToBoxAdapter(
          child: _InlineError(
            message: l10n.aiSetupsLoadError,
            onRetry: () => ref.invalidate(resolvedInstrumentsProvider),
          ),
        );
      } else {
        state = const SliverToBoxAdapter(child: _Unavailable());
      }
      if (afterHeader.isEmpty && afterPerformance.isEmpty) return state;
      return SliverMainAxisGroup(slivers: [...afterHeader, state, ...afterPerformance]);
    }
    return SliverMainAxisGroup(
      slivers: [
        for (final (i, symbol) in symbols.indexed) ...[
          if (i > 0) const SliverToBoxAdapter(child: SizedBox(height: AppSpacing.xl)),
          SliverToBoxAdapter(child: AiInstrumentHeaderCard(key: ValueKey('ai-header-$symbol'), symbol: symbol)),
          // FINAL-APEX: اللي بيمرّقه التبويب تحت كرت الذهب مباشرة (مرة وحدة، مع أول أداة)
          if (i == 0) ...afterHeader,
          const SliverToBoxAdapter(child: SizedBox(height: AppSpacing.lg)),
          SliverToBoxAdapter(child: _CurrentSetup(key: ValueKey('ai-current-$symbol'), symbol: symbol)),
          // MOBILE-AI-TRADES: رابط صغير لسجل الصفقات المأخوذة (مش كرت جديد)
          if (i == 0)
            const SliverToBoxAdapter(
              child: Padding(padding: EdgeInsets.only(top: AppSpacing.xxs), child: AiTradesLink()),
            ),
          SliverToBoxAdapter(child: _Performance(key: ValueKey('ai-performance-$symbol'), symbol: symbol)),
          // بعد "AI performance" مباشرة: اللي بيمرّقه التبويب (مرة وحدة، مع أول أداة)
          if (i == 0) ...afterPerformance,
          const SliverToBoxAdapter(child: SizedBox(height: AppSpacing.lg)),
          SliverToBoxAdapter(child: _SectionTitle(l10n.aiPastTitle)),
          _PastSetups(key: ValueKey('ai-past-$symbol'), symbol: symbol),
        ],
      ],
    );
  }
}

class _SectionTitle extends StatelessWidget {
  const _SectionTitle(this.text);

  final String text;

  @override
  Widget build(BuildContext context) => Padding(
        padding: const EdgeInsets.only(bottom: AppSpacing.xs),
        child: Semantics(header: true, child: Eyebrow(text)),
      );
}

// ── كرت الرأس ────────────────────────────────────────────────

/// كرت الذهب: الاسم + شارة التدفّق، "AI setups · 15m"، السعر الحي (وميض متل
/// Home) + تغيّر 24س (سهم + كلمة) يفتح شاشة الأداة، وزر "Notify me of new gold
/// setups" مع سطر الشرح.
class AiInstrumentHeaderCard extends ConsumerWidget {
  const AiInstrumentHeaderCard({super.key, required this.symbol});

  final String symbol;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final c = context.colors;
    final l10n = AppLocalizations.of(context)!;
    // R7a3: نفس حالة السوق تبع شاشة الأداة (الجلسة + socket + عمر السعر)
    final status = ref.watch(marketStatusProvider(symbol));
    return AppCard(
      highlight: true,
      padding: const EdgeInsets.fromLTRB(AppSpacing.md, AppSpacing.md, AppSpacing.md, AppSpacing.xxs),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Expanded(
                child: Semantics(
                  header: true,
                  label: '$symbol, ${l10n.instrumentName(symbol)}',
                  excludeSemantics: true,
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(symbol, style: context.textTheme.titleLarge),
                      Text(l10n.instrumentName(symbol), style: context.textTheme.bodySmall),
                    ],
                  ),
                ),
              ),
              const SizedBox(width: AppSpacing.sm),
              // ولا مرة شارة الاتصال هون: لحد ما تنعرف الحالة ما في شارة
              if (status != null)
                Flexible(child: MarketStatusPill(status: status, crossAxisAlignment: CrossAxisAlignment.end)),
            ],
          ),
          const SizedBox(height: AppSpacing.xs),
          Row(
            children: [
              ExcludeSemantics(child: Icon(Icons.auto_awesome_outlined, size: AppSizes.iconSm, color: c.forecast)),
              const SizedBox(width: AppSpacing.xxs),
              Expanded(
                child: Text(
                  l10n.aiHeaderSubtitle('15m'),
                  style: context.textTheme.labelMedium!.copyWith(color: c.forecast),
                ),
              ),
            ],
          ),
          const SizedBox(height: AppSpacing.xs),
          _PriceArea(symbol: symbol),
          // G2: قاعدة البيانات القديمة: "Last updated" بلا اتصال بس، ولا "Old data"
          _OfflineLastUpdated(symbol: symbol),
          const SizedBox(height: AppSpacing.xs),
          Divider(height: 1, thickness: 1, color: c.hairline),
          _FollowSwitch(symbol: symbol),
        ],
      ),
    );
  }
}

/// السعر الكبير + تغيّر 24س. الضغط = تبويب Home (G2: شاشة الذهب). مع تقليل الحركة: بلا وميض.
class _PriceArea extends ConsumerWidget {
  const _PriceArea({required this.symbol});

  final String symbol;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final c = context.colors;
    final l10n = AppLocalizations.of(context)!;
    // التبويب مخفي (IndexedStack) أو شاشة فوقه: ما في إعادة بناء مع كل نبضة
    final visible = TickerMode.valuesOf(context).enabled;
    final quote = visible ? ref.watch(quoteProvider(symbol)) : ref.read(quoteProvider(symbol));
    // Y2: تغيّر الـ 24 ساعة من الخادم (نفس رقم الـ Home)، قراءة جديدة كل 5 دقايق وبالـ resume
    if (visible) ref.watch(quoteAutoRefreshProvider(symbol));
    final instrument = ref.watch(instrumentProvider(symbol));
    final price = quote == null
        ? null
        : instrument?.format(quote.price) ?? aiPrice(quote.price, aiPrecision(ref, symbol));
    // الكلمة جنب السهم (Up / Down / Unchanged)، بنفس تدوير DirectionText
    final rounded = quote == null ? 0.0 : double.parse(quote.changePercent.abs().toStringAsFixed(2));
    final word = quote == null
        ? null
        : rounded == 0
            ? l10n.directionFlat
            : quote.changePercent > 0
                ? l10n.directionUp
                : l10n.directionDown;
    // G2: الـ Home هو شاشة الذهب (شاشة الأداة انحذفت)
    void open() => context.goToGold();

    return Semantics(
      container: true,
      button: true,
      label: [
        symbol,
        if (price != null) price,
        if (quote != null) '${DirectionText.semanticLabel(l10n, quote.changePercent)} ${l10n.change24h}',
      ].join(', '),
      hint: l10n.openChartHint,
      onTap: open,
      excludeSemantics: true,
      child: InkWell(
        onTap: open,
        borderRadius: AppRadii.card,
        child: ConstrainedBox(
          constraints: const BoxConstraints(minHeight: AppSizes.minTap),
          child: Padding(
            padding: const EdgeInsets.symmetric(vertical: AppSpacing.xxs),
            child: Row(
              children: [
                Expanded(
                  child: quote == null || price == null
                      ? const Align(
                          alignment: AlignmentDirectional.centerStart,
                          child: LoadingRegion(child: Skeleton(width: AppSpacing.huge * 3, height: AppSpacing.xxl)),
                        )
                      : Wrap(
                          spacing: AppSpacing.sm,
                          runSpacing: AppSpacing.xxs,
                          crossAxisAlignment: WrapCrossAlignment.end,
                          children: [
                            PriceFlash(
                              price: quote.price,
                              text: price,
                              style: context.type.numHero,
                              // R7a3: سوق مسكّر = بلا وميض
                              flash: !(ref.watch(marketStatusProvider(symbol))?.isClosed ?? false),
                            ),
                            Padding(
                              padding: const EdgeInsets.only(bottom: AppSpacing.xxs),
                              child: Row(
                                mainAxisSize: MainAxisSize.min,
                                children: [
                                  DirectionText(value: quote.changePercent, style: context.type.numSmall),
                                  const SizedBox(width: AppSpacing.xxs),
                                  Flexible(
                                    child: Text(
                                      '$word · ${l10n.change24h}',
                                      style: context.textTheme.labelSmall!.copyWith(color: c.fg2),
                                    ),
                                  ),
                                ],
                              ),
                            ),
                          ],
                        ),
                ),
                const SizedBox(width: AppSpacing.xs),
                Icon(Icons.chevron_right_rounded, size: AppSizes.iconMd, color: c.fg3),
              ],
            ),
          ),
        ),
      ),
    );
  }
}

/// G2: بلا اتصال: "Last updated <الوقت>" تحت السعر (gold_price_status.dart)
class _OfflineLastUpdated extends ConsumerWidget {
  const _OfflineLastUpdated({required this.symbol});

  final String symbol;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    if (!goldShowsLastUpdated(ref)) return const SizedBox.shrink();
    final at = ref.watch(quoteProvider(symbol).select((q) => q?.time));
    if (at == null) return const SizedBox.shrink();
    return Padding(
      padding: const EdgeInsets.only(top: AppSpacing.xxs),
      child: GoldLastUpdated(updatedAt: at),
    );
  }
}

/// "Notify me of new gold setups" + سطر الشرح (متفائل، بيرجع لو فشل)
class _FollowSwitch extends ConsumerWidget {
  const _FollowSwitch({required this.symbol});

  final String symbol;

  Future<void> _toggle(BuildContext context, WidgetRef ref, bool on) async {
    final l10n = AppLocalizations.of(context)!;
    final messenger = ScaffoldMessenger.of(context);
    try {
      await ref.read(aiFollowViewModelProvider(symbol).notifier).setFollowing(on);
    } on AiSetupsOfflineException {
      messenger
        ..hideCurrentSnackBar()
        ..showSnackBar(SnackBar(content: Text(l10n.aiFollowOffline)));
    } on Object {
      messenger
        ..hideCurrentSnackBar()
        ..showSnackBar(SnackBar(content: Text(l10n.aiFollowFailed)));
    }
  }

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final c = context.colors;
    final l10n = AppLocalizations.of(context)!;
    final follow = ref.watch(aiFollowViewModelProvider(symbol));
    final offline = ref.watch(networkStatusProvider) == NetworkStatus.offline;
    final following = follow.valueOrNull ?? false;
    // G1: الأداة الوحيدة هي الذهب
    final title = l10n.aiFollowGold;
    final String? subtitle = offline
        ? l10n.aiFollowOffline
        : follow.hasError && !follow.hasValue
            ? l10n.aiFollowError
            : !following && follow.hasValue
                ? l10n.aiFollowHint
                : null;

    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        SwitchListTile(
          contentPadding: EdgeInsets.zero,
          value: following,
          onChanged: offline || !follow.hasValue ? null : (on) => _toggle(context, ref, on),
          title: Text(title, style: context.textTheme.bodyLarge),
          subtitle: subtitle == null ? null : Text(subtitle, style: context.textTheme.bodySmall!.copyWith(color: c.fg2)),
          secondary: ExcludeSemantics(
            child: Icon(
              following ? Icons.notifications_active_outlined : Icons.notifications_none_rounded,
              color: following ? c.accent : c.fg2,
            ),
          ),
        ),
        if (follow.hasError && !follow.hasValue && !offline)
          Align(
            alignment: AlignmentDirectional.centerStart,
            child: AppButton.ghost(
              label: l10n.tryAgain,
              compact: true,
              onPressed: () => ref.invalidate(aiFollowViewModelProvider(symbol)),
            ),
          ),
      ],
    );
  }
}

// ── الـ setup الحالي ─────────────────────────────────────────

class _CurrentSetup extends ConsumerWidget {
  const _CurrentSetup({super.key, required this.symbol});

  final String symbol;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = AppLocalizations.of(context)!;
    final store = ref.watch(aiSetupsStoreProvider);
    final current = ref.watch(currentAiSetupProvider(symbol));
    final follow = ref.watch(aiFollowViewModelProvider(symbol));
    final notFollowing = follow.hasValue && follow.value == false;

    final Widget body;
    if (current != null) {
      body = AiSetupCard(setup: current, symbol: symbol, onTap: () => context.pushAiSetup(current.setupId));
    } else if (store.isLoading && !store.hasValue) {
      body = const LoadingRegion(child: Skeleton(height: AppSpacing.huge * 3, radius: AppRadii.card));
    } else if (store.hasError && !store.hasValue) {
      body = _InlineError(message: l10n.aiSetupsLoadError, onRetry: () => ref.invalidate(aiSetupsStoreProvider));
    } else {
      // R7a3: السوق مسكّر → النص بيقول هيك ووقت الفتح (بدل "كل 15 دقيقة")
      final status = ref.watch(marketStatusProvider(symbol));
      final name = aiInstrumentName(l10n, symbol);
      final opensAt = status?.isClosed ?? false ? status!.opensAt : null;
      final opens = opensAt == null ? null : marketOpensParts(l10n, opensAt);
      body = _EmptyCurrent(
        text: notFollowing
            ? l10n.aiCurrentEmptyNotFollowing(name)
            : status?.isClosed ?? false
                ? opens != null
                    ? l10n.aiSetupsEmptyClosed(name, opens.$1, opens.$2)
                    : l10n.aiSetupsEmptyClosedUnknown(name)
                : l10n.aiSetupsEmpty(name),
      );
    }
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [_SectionTitle(l10n.aiSetupsCurrentTitle), body],
    );
  }
}

/// ولا setup حالي: قرص AppIllustration + نص هادي (غير لما ما في متابعة)
class _EmptyCurrent extends StatelessWidget {
  const _EmptyCurrent({required this.text});

  final String text;

  @override
  Widget build(BuildContext context) {
    return AppCard(
      padding: const EdgeInsets.fromLTRB(AppSpacing.md, AppSpacing.xs, AppSpacing.md, AppSpacing.lg),
      child: Column(
        children: [
          const AppIllustration(icon: Icons.radar_rounded, size: AppSpacing.huge * 2),
          Text(text, style: context.textTheme.bodyMedium, textAlign: TextAlign.center),
        ],
      ),
    );
  }
}

// ── الأداء ───────────────────────────────────────────────────

/// "AI performance" من إحصاءات الخادم (`/predictions/stats`، كل النتائج المحلولة):
/// اختيار الفترة، 4 مربعات بنفس الطول، نسبة الإصابة مع حدّ الثقة 95% (وشرحه)،
/// و"Small sample" بعدد الخادم. كل حالة بقسمها (تحميل، فاضي، خطأ + إعادة، 503 هادي).
class _Performance extends ConsumerWidget {
  const _Performance({super.key, required this.symbol});

  final String symbol;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = AppLocalizations.of(context)!;
    final stats = ref.watch(aiSetupStatsProvider(symbol));
    final period = ref.watch(aiStatsPeriodProvider(symbol));
    // الأداة مش محلولة، أو ولا setup بكل التاريخ: ولا قسم (متل قبل). فترة أقصر
    // فاضية = ملاحظة هادية تحت الاختيار.
    if (stats.hasValue && !stats.isLoading) {
      final value = stats.value;
      if (value == null || (value.isEmpty && period == AiStatsPeriod.all)) return const SizedBox.shrink();
    }
    void retry() => ref.invalidate(aiSetupStatsProvider(symbol));

    final Widget body;
    if (stats.valueOrNull case final value?) {
      body = value.isEmpty ? _Note(icon: Icons.history_rounded, text: l10n.aiStatsEmpty) : _PerformanceBody(stats: value);
    } else if (stats.hasError && !stats.isLoading) {
      final error = stats.error;
      body = error is ApiException && error.kind == ApiErrorKind.server && error.statusCode == 503
          ? _Note(icon: Icons.cloud_off_rounded, text: l10n.aiStatsUnavailable)
          : _InlineError(
              message: error is ApiException && error.isOffline
                  ? l10n.apiErrOffline
                  : error is ApiException && (error.kind == ApiErrorKind.rateLimited || error.code != null)
                      ? apiErrorText(l10n, error)
                      : l10n.aiStatsError,
              onRetry: retry,
            );
    } else {
      body = const LoadingRegion(child: Skeleton(height: AppSpacing.huge * 3, radius: AppRadii.card));
    }

    return Padding(
      padding: const EdgeInsets.only(top: AppSpacing.lg),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          _SectionTitle(l10n.aiPerformanceTitle),
          _PeriodSelector(symbol: symbol),
          const SizedBox(height: AppSpacing.sm),
          // فترة جديدة عم تتحمّل فوق القيم القديمة
          if (stats.isLoading && stats.hasValue) ...[
            const LinearProgressIndicator(),
            const SizedBox(height: AppSpacing.xs),
          ],
          body,
        ],
      ),
    );
  }
}

/// 30 يوم / 90 يوم / الكل (بيغيّر `from` بس)
class _PeriodSelector extends ConsumerWidget {
  const _PeriodSelector({required this.symbol});

  final String symbol;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = AppLocalizations.of(context)!;
    final period = ref.watch(aiStatsPeriodProvider(symbol));
    String label(AiStatsPeriod p) => switch (p) {
          AiStatsPeriod.days30 => l10n.aiPeriod30d,
          AiStatsPeriod.days90 => l10n.aiPeriod90d,
          AiStatsPeriod.all => l10n.aiPeriodAll,
        };
    return Semantics(
      container: true,
      label: l10n.aiPeriodLabel,
      child: SizedBox(
        width: double.infinity,
        child: SegmentedButton<AiStatsPeriod>(
          segments: [
            for (final p in AiStatsPeriod.values)
              ButtonSegment(value: p, label: SegmentLabel(label(p))),
          ],
          selected: {period},
          showSelectedIcon: false,
          onSelectionChanged: (v) => ref.read(aiStatsPeriodProvider(symbol).notifier).select(v.first),
        ),
      ),
    );
  }
}

class _PerformanceBody extends StatelessWidget {
  const _PerformanceBody({required this.stats});

  final AiSetupStats stats;

  @override
  Widget build(BuildContext context) {
    final c = context.colors;
    final l10n = AppLocalizations.of(context)!;
    final avg = stats.averageR;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        StatTiles(
          perRow: 2,
          tiles: [
            StatTileData(
              icon: Icons.auto_awesome_outlined,
              value: '${stats.total}',
              label: l10n.aiStatSetups,
              spoken: stats.total == 1 ? l10n.aiSummarySetupOne : l10n.aiSummarySetups('${stats.total}'),
            ),
            StatTileData(
              icon: Icons.check_rounded,
              value: '${stats.targetHits}',
              label: l10n.aiStatTarget,
              spoken: l10n.aiSummaryTarget('${stats.targetHits}'),
            ),
            StatTileData(
              icon: Icons.close_rounded,
              value: '${stats.stopHits}',
              label: l10n.aiStatStop,
              spoken: l10n.aiSummaryStop('${stats.stopHits}'),
            ),
            if (avg != null)
              StatTileData(
                icon: Icons.functions_rounded,
                value: aiSignedR(avg),
                label: l10n.aiStatAvgR,
                spoken: l10n.aiStatAvgRSpoken(aiSignedRLabel(l10n, avg)),
                valueColor: avg > 0 ? c.up : (avg < 0 ? c.down : null),
              ),
          ],
        ),
        const SizedBox(height: AppSpacing.sm),
        _HitRateCard(stats: stats),
        const SizedBox(height: AppSpacing.xs),
        Wrap(
          spacing: AppSpacing.xs,
          runSpacing: AppSpacing.xxs,
          crossAxisAlignment: WrapCrossAlignment.center,
          children: [
            Text(l10n.aiPastNote, style: context.textTheme.labelSmall!.copyWith(color: c.fg3)),
            if (stats.isSmallSample)
              AiTagBadge(
                icon: Icons.info_outline_rounded,
                label: l10n.aiSmallSample,
                fg: c.warning,
                bg: c.warningSoft,
              ),
          ],
        ),
      ],
    );
  }
}

/// نسبة الإصابة (رقم بخط الأرقام) + "لا تقل عن X% بثقة 95%" (نص عادي) + زر الشرح
class _HitRateCard extends StatelessWidget {
  const _HitRateCard({required this.stats});

  final AiSetupStats stats;

  static String _pct(UnitText unit, double ratio) => unit.percent((ratio * 100).roundToDouble());

  @override
  Widget build(BuildContext context) {
    final c = context.colors;
    final l10n = AppLocalizations.of(context)!;
    final unit = UnitText(l10n);
    final rate = stats.hitRate;
    final lower = stats.hitRateLower;
    final lowerText = lower == null ? null : l10n.aiHitRateLower(_pct(unit, lower), unit.percent(95));
    final rateText = rate == null ? null : _pct(unit, rate);

    return AppCard(
      padding: const EdgeInsetsDirectional.fromSTEB(AppSpacing.md, AppSpacing.xs, AppSpacing.xxs, AppSpacing.md),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Expanded(
            child: Semantics(
              container: true,
              label: [
                if (rateText != null) l10n.aiHitRateSpoken(rateText) else l10n.aiStatHitRate,
                lowerText ?? l10n.aiHitRateNone,
              ].map(stripBidiIsolates).join(', '),
              excludeSemantics: true,
              child: Padding(
                padding: const EdgeInsets.only(top: AppSpacing.xs),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(l10n.aiStatHitRate, style: context.textTheme.labelMedium!.copyWith(color: c.fg2)),
                    const SizedBox(height: AppSpacing.xxs),
                    if (rateText != null) ...[
                      Text(rateText, style: context.type.numLarge),
                      const SizedBox(height: AppSpacing.xxs),
                    ],
                    Text(lowerText ?? l10n.aiHitRateNone, style: context.textTheme.bodySmall!.copyWith(color: c.fg2)),
                  ],
                ),
              ),
            ),
          ),
          IconButton(
            tooltip: l10n.aiHitRateHelp,
            onPressed: () => showAiHitRateHelpSheet(context),
            style: IconButton.styleFrom(minimumSize: const Size.square(AppSizes.minTap)),
            icon: Icon(Icons.help_outline_rounded, color: c.fg2),
          ),
        ],
      ),
    );
  }
}

// ── التاريخ ──────────────────────────────────────────────────

/// "Past setups": كروت lazy (SliverList) + "Show more" (طلب واحد بنفس الوقت)
class _PastSetups extends ConsumerWidget {
  const _PastSetups({super.key, required this.symbol});

  final String symbol;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final c = context.colors;
    final l10n = AppLocalizations.of(context)!;
    final history = ref.watch(aiSetupHistoryViewModelProvider(symbol));

    return history.when(
      skipLoadingOnRefresh: true,
      loading: () => SliverToBoxAdapter(
        child: LoadingRegion(
          child: Column(
            children: [
              for (var i = 0; i < 3; i++) ...[
                if (i > 0) const SizedBox(height: AppSpacing.sm),
                const Skeleton(height: AppSpacing.huge + AppSpacing.md, radius: AppRadii.card),
              ],
            ],
          ),
        ),
      ),
      error: (error, _) => SliverToBoxAdapter(
        child: _InlineError(
          message: error is ApiException && error.isOffline ? l10n.apiErrOffline : l10n.aiPastError,
          onRetry: () => ref.invalidate(aiSetupHistoryViewModelProvider(symbol)),
        ),
      ),
      data: (state) {
        if (state.items.isEmpty) {
          return SliverToBoxAdapter(child: _Note(icon: Icons.history_rounded, text: l10n.aiPastEmpty));
        }
        return SliverMainAxisGroup(
          slivers: [
            SliverList.builder(
              itemCount: state.items.length,
              itemBuilder: (context, i) {
                final setup = state.items[i];
                return Padding(
                  key: ValueKey(setup.setupId),
                  padding: EdgeInsets.only(top: i == 0 ? 0 : AppSpacing.sm),
                  // دخول متدرّج لأول كم كرت بس، وبلا حركة مع تقليل الحركة
                  child: FadeRise(
                    index: i,
                    child: AiPastSetupCard(setup: setup, onTap: () => context.pushAiSetup(setup.setupId)),
                  ),
                );
              },
            ),
            SliverToBoxAdapter(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  if (state.loadMoreFailed) ...[
                    const SizedBox(height: AppSpacing.xs),
                    Text(l10n.aiPastMoreError, style: context.textTheme.bodySmall!.copyWith(color: c.fg2)),
                  ],
                  if (state.hasMore)
                    Padding(
                      padding: const EdgeInsets.only(top: AppSpacing.xs),
                      child: Align(
                        alignment: AlignmentDirectional.centerStart,
                        child: state.loadingMore
                            ? const Padding(
                                padding: EdgeInsets.all(AppSpacing.sm),
                                child: SizedBox.square(
                                  dimension: 24,
                                  child: CircularProgressIndicator(strokeWidth: 2),
                                ),
                              )
                            : AppButton.ghost(
                                label: state.loadMoreFailed ? l10n.tryAgain : l10n.aiPastMore,
                                trailingIcon: Icons.expand_more_rounded,
                                compact: true,
                                onPressed: () =>
                                    ref.read(aiSetupHistoryViewModelProvider(symbol).notifier).loadMore(),
                              ),
                      ),
                    ),
                ],
              ),
            ),
          ],
        );
      },
    );
  }
}

// ── حالات ────────────────────────────────────────────────────

/// `aiSetups` مطفي / ولا أداة حقيقية
class _Unavailable extends StatelessWidget {
  const _Unavailable();

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    return Padding(
      padding: const EdgeInsets.only(top: AppSpacing.xl),
      child: EmptyState(
        illustrated: true,
        icon: Icons.auto_awesome_outlined,
        title: l10n.aiUnavailableTitle,
        message: l10n.aiUnavailableBody,
      ),
    );
  }
}

class _Note extends StatelessWidget {
  const _Note({required this.icon, required this.text});

  final IconData icon;
  final String text;

  @override
  Widget build(BuildContext context) {
    final c = context.colors;
    return AppCard(
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          ExcludeSemantics(child: Icon(icon, size: AppSizes.iconMd, color: c.fg2)),
          const SizedBox(width: AppSpacing.sm),
          Expanded(child: Text(text, style: context.textTheme.bodyMedium)),
        ],
      ),
    );
  }
}

class _InlineError extends StatelessWidget {
  const _InlineError({required this.message, required this.onRetry});

  final String message;
  final VoidCallback onRetry;

  @override
  Widget build(BuildContext context) {
    final c = context.colors;
    final l10n = AppLocalizations.of(context)!;
    return AppCard(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              ExcludeSemantics(child: Icon(Icons.error_outline_rounded, size: AppSizes.iconMd, color: c.danger)),
              const SizedBox(width: AppSpacing.sm),
              Expanded(child: Text(message, style: context.textTheme.bodyMedium)),
            ],
          ),
          AppButton.ghost(label: l10n.tryAgain, compact: true, onPressed: onRetry),
        ],
      ),
    );
  }
}
