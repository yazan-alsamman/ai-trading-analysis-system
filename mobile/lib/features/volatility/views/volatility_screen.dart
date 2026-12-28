import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/data/network_status.dart';
import '../../../core/format/unit_text.dart';
import '../../../core/theme/theme_context.dart';
import '../../../core/widgets/app_button.dart';
import '../../../core/widgets/app_card.dart';
import '../../../core/widgets/feedback_states.dart';
import '../../../core/widgets/not_advice_notice.dart';
import '../../../core/widgets/page_header.dart';
import '../../../l10n/app_localizations.dart';
import '../../calendar/widgets/calendar_labels.dart';
import '../../coach/widgets/coach_format.dart' show CoachPill;
import '../../markets/widgets/saved_data_status.dart';
import '../models/volatility_models.dart';
import '../view_models/volatility_view_models.dart';
import '../widgets/volatility_history_chart.dart';
import '../widgets/volatility_parts.dart';

/// MOBILE-VOLATILITY: تفاصيل حركة اليوم (من كرت الـ Home). نفس لغة تقرير المدرّب
/// وتقرير المتداول: كرت بطل (المستوى، "≈ X اليوم" بأكبر رقم، الشريط مع الأدنى /
/// المعتاد / الأعلى، نسبة السعر بهدوء، "كيف أقرأ هذا؟")، بعدين أقسام بكروت: نافذة
/// اليوم بتوقيت الهاتف، تكاليف التداول، أخبار اليوم، السجل (رسم + صفوف بصفحات)،
/// وبالآخر كتلة وحدة "تقدير إحصائي، مش نصيحة". الشرح كله بالـ sheet. السحب للتحديث.
class VolatilityScreen extends ConsumerWidget {
  const VolatilityScreen({super.key});

  /// الصفحة الجاية بتنطلب لما يبقى هالعدد من الأيام تحت
  static const int _prefetch = 5;

  Future<void> _refresh(BuildContext context, WidgetRef ref) async {
    final l10n = AppLocalizations.of(context)!;
    final messenger = ScaffoldMessenger.of(context);
    if (ref.read(networkStatusProvider) == NetworkStatus.offline) {
      messenger
        ..hideCurrentSnackBar()
        ..showSnackBar(SnackBar(content: Text(l10n.volRefreshOffline)));
      return;
    }
    final results = await Future.wait<bool>([
      ref.read(volatilityTodayProvider.notifier).refresh().then((_) => true, onError: (_) => false),
      ref.read(volatilityHistoryProvider.notifier).refresh().then((_) => true, onError: (_) => false),
    ]);
    if (results.every((ok) => ok) || !context.mounted) return;
    // الفشل والقيمة القديمة ظاهرة: سناك بار (بلا قيمة: الشاشة بتعرض الخطأ)
    if (ref.read(volatilityTodayProvider).hasValue) {
      messenger
        ..hideCurrentSnackBar()
        ..showSnackBar(SnackBar(content: Text(l10n.volRefreshFailed)));
    }
  }

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = AppLocalizations.of(context)!;
    final gutter = AppSpacing.gutter(context);
    final today = ref.watch(volatilityTodayProvider);
    final history = ref.watch(volatilityHistoryProvider);
    final historyVm = ref.read(volatilityHistoryProvider.notifier);
    final c = context.colors;
    const sectionGap = SizedBox(height: AppSpacing.section);
    const cardGap = SizedBox(height: AppSpacing.md);

    final value = today.valueOrNull;
    final List<Widget> head = [
      if (value is VolatilityReady) ...[
        SavedDataStatus(updatedAt: value.savedAt),
        _HeroCard(day: value.value),
        cardGap,
        _WindowCard(day: value.value),
        if (value.value.costRegime?.stateLabel case final label?) ...[
          cardGap,
          _CostCard(state: value.value.costRegime!.state, label: label),
        ],
        sectionGap,
        _SectionTitle(l10n.volNewsTitle),
        const SizedBox(height: AppSpacing.sm),
        if (value.value.news.isEmpty)
          const _NewsEmpty()
        else
          AppCard(
            padding: EdgeInsets.zero,
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                for (final (i, news) in value.value.news.indexed) ...[
                  if (i > 0) Divider(height: AppSizes.hairline, thickness: AppSizes.hairline, color: c.hairline),
                  _NewsRow(news: news),
                ],
              ],
            ),
          ),
      ] else if (value is VolatilityPending)
        _PendingCard(pending: value)
      else if (today.hasError && !today.isLoading)
        VolatilityFailureView(error: today.error!, onRetry: () => ref.invalidate(volatilityTodayProvider))
      else
        const LoadingRegion(
          child: Column(
            children: [
              Skeleton(height: AppSpacing.huge * 3, radius: AppRadii.card),
              SizedBox(height: AppSpacing.md),
              Skeleton(height: AppSpacing.huge, radius: AppRadii.card),
            ],
          ),
        ),
      sectionGap,
      _SectionTitle(l10n.volHistoryTitle),
      const SizedBox(height: AppSpacing.sm),
    ];

    final data = history.valueOrNull;
    final items = data?.items ?? const <VolatilityDay>[];
    if (data == null) {
      head.add(history.hasError && !history.isLoading
          ? VolatilityFailureView(error: history.error!, onRetry: () => ref.invalidate(volatilityHistoryProvider))
          : const LoadingRegion(child: Skeleton(height: AppSpacing.huge * 2, radius: AppRadii.card)));
    } else if (items.isEmpty) {
      head.add(_InlineEmpty(icon: Icons.history_rounded, text: l10n.volHistoryEmpty));
    } else {
      final points = volatilityChartPoints(items);
      if (VolatilityHistoryChart.visible(points)) {
        head
          ..add(AppCard(child: VolatilityHistoryChart(points: points)))
          ..add(const SizedBox(height: AppSpacing.sm));
      }
    }
    final footer = data != null && (data.hasMore || data.loadingMore || data.moreFailed);
    final rows = items.length + (footer ? 1 : 0);

    return Scaffold(
      body: SafeArea(
        bottom: false,
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            PageHeader(title: l10n.volTitle, back: const PageBackButton(), icon: Icons.speed_outlined),
            Expanded(
              child: RefreshIndicator(
                onRefresh: () => _refresh(context, ref),
                color: c.accent,
                child: ListView.builder(
                  physics: const AlwaysScrollableScrollPhysics(),
                  padding: EdgeInsets.fromLTRB(gutter, AppSpacing.xs, gutter, AppSpacing.xxl),
                  // + كتلة "تقدير إحصائي / مش نصيحة" بالآخر
                  itemCount: head.length + rows + 1,
                  itemBuilder: (context, i) {
                    if (i < head.length) return head[i];
                    final index = i - head.length;
                    if (index == rows) return const _Disclaimer();
                    if (index >= items.length) {
                      return _MoreFooter(failed: data!.moreFailed, onRetry: historyVm.retryMore);
                    }
                    if (index >= items.length - _prefetch &&
                        data!.hasMore &&
                        !data.loadingMore &&
                        !data.moreFailed) {
                      WidgetsBinding.instance.addPostFrameCallback((_) => historyVm.loadMore());
                    }
                    return Padding(
                      padding: EdgeInsets.only(top: index == 0 ? 0 : AppSpacing.xs),
                      child: _HistoryRow(day: items[index]),
                    );
                  },
                ),
              ),
            ),
          ],
        ),
      ),
    );
  }
}

/// عنوان قسم (نفس باقي الشاشات)
class _SectionTitle extends StatelessWidget {
  const _SectionTitle(this.text);

  final String text;

  @override
  Widget build(BuildContext context) =>
      Semantics(header: true, child: Text(text, style: context.textTheme.titleMedium));
}

/// كرت البطل: اليوم + المستوى، "≈ X دولار اليوم" (أكبر رقم بالشاشة)، الشريط
/// وتسمياته، نسبة السعر بهدوء، "كيف أقرأ هذا؟"
class _HeroCard extends StatelessWidget {
  const _HeroCard({required this.day});

  final VolatilityDay day;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final c = context.colors;
    final unit = UnitText(l10n);
    final headline = volHeadlineParts(context, day);
    final usd = day.rangeUsd;
    final pct = day.medianPct;

    return AppCard(
      highlight: true,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Wrap(
            spacing: AppSpacing.xs,
            runSpacing: AppSpacing.xxs,
            crossAxisAlignment: WrapCrossAlignment.center,
            children: [
              Text(calendarDayWithDate(context, volDisplayDay(day.day)), style: context.textTheme.labelLarge!.copyWith(color: c.fg2)),
              if (day.levelLabel case final level?) VolLevelChip(level),
            ],
          ),
          if (headline != null) ...[
            const SizedBox(height: AppSpacing.sm),
            VolPhraseText(headline, numberStyle: context.type.numHero, textStyle: context.textTheme.titleMedium!),
          ],
          if (usd != null && (usd.hasBand || usd.p50 != null)) ...[
            const SizedBox(height: AppSpacing.md),
            if (usd.hasBand) ...[
              MoveBandBar(range: usd),
              const SizedBox(height: AppSpacing.xs),
            ],
            MoveBandLegend(range: usd),
          ],
          if (pct != null && day.medianUsd != null) ...[
            const SizedBox(height: AppSpacing.sm),
            Text(l10n.volPctOfPrice(unit.percent(pct)), style: context.textTheme.bodySmall!.copyWith(color: c.fg2)),
          ],
          const SizedBox(height: AppSpacing.xs),
          Align(
            alignment: AlignmentDirectional.centerStart,
            child: AppButton.ghost(
              label: l10n.volHowToRead,
              icon: Icons.help_outline_rounded,
              compact: true,
              onPressed: () => showVolatilityHelpSheet(context),
            ),
          ),
        ],
      ),
    );
  }
}

/// نافذة يوم التداول بتوقيت الهاتف ("… بعد منتصف الليل" لما تعبر نص الليل) +
/// "حُسب الساعة …" صغير
class _WindowCard extends StatelessWidget {
  const _WindowCard({required this.day});

  final VolatilityDay day;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final c = context.colors;
    return MergeSemantics(
      child: AppCard(
        child: Row(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            ExcludeSemantics(child: Icon(Icons.schedule_rounded, size: AppSizes.iconMd, color: c.fg2)),
            const SizedBox(width: AppSpacing.sm),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  Text(volWindowText(context, day.day), style: context.textTheme.bodyMedium),
                  if (day.createdAt case final at?)
                    Text(l10n.volCalculatedAt(calendarClock(context, at)), style: context.textTheme.bodySmall!.copyWith(color: c.fg2)),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }
}

/// تكاليف التداول: العنوان فوق، `state_label` تحته شارة بلون دلالي
class _CostCard extends StatelessWidget {
  const _CostCard({required this.state, required this.label});

  final String? state;
  final LocalizedLabel label;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final c = context.colors;
    final color = switch (state) {
      'low_cost' => c.info,
      'high_cost' => c.warning,
      _ => c.fg2,
    };
    return MergeSemantics(
      child: AppCard(
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              children: [
                ExcludeSemantics(child: Icon(Icons.receipt_long_outlined, size: AppSizes.iconMd, color: c.fg2)),
                const SizedBox(width: AppSpacing.sm),
                Expanded(child: Text(l10n.volCostRegime, style: context.textTheme.titleSmall)),
              ],
            ),
            const SizedBox(height: AppSpacing.xs),
            CoachPill(text: label.of(Localizations.localeOf(context).languageCode), color: color),
          ],
        ),
      ),
    );
  }
}

/// حالة فاضية صغيرة بقسم (أيقونة صغيرة + سطر)
class _InlineEmpty extends StatelessWidget {
  const _InlineEmpty({required this.icon, required this.text});

  final IconData icon;
  final String text;

  @override
  Widget build(BuildContext context) {
    final c = context.colors;
    return MergeSemantics(
      child: AppCard(
        child: Row(
          children: [
            ExcludeSemantics(child: Icon(icon, size: AppSizes.iconMd, color: c.fg3)),
            const SizedBox(width: AppSpacing.sm),
            Expanded(child: Text(text, style: context.textTheme.bodyMedium!.copyWith(color: c.fg2))),
          ],
        ),
      ),
    );
  }
}

class _NewsEmpty extends StatelessWidget {
  const _NewsEmpty();

  @override
  Widget build(BuildContext context) =>
      _InlineEmpty(icon: Icons.event_available_outlined, text: AppLocalizations.of(context)!.volNewsEmpty);
}

/// كتلة وحدة بالآخر: جملة "تقدير إحصائي" فوق `NotAdviceNotice`
class _Disclaimer extends StatelessWidget {
  const _Disclaimer();

  @override
  Widget build(BuildContext context) {
    final c = context.colors;
    return Padding(
      padding: const EdgeInsets.only(top: AppSpacing.section),
      child: MergeSemantics(
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Text(AppLocalizations.of(context)!.volEstimateNote, style: context.textTheme.bodySmall!.copyWith(color: c.fg2)),
            const SizedBox(height: AppSpacing.xs),
            const NotAdviceNotice(),
          ],
        ),
      ),
    );
  }
}

/// اليوم لسّا ما إلو قيمة: سطر هادي حسب السبب
class _PendingCard extends StatelessWidget {
  const _PendingCard({required this.pending});

  final VolatilityPending pending;

  @override
  Widget build(BuildContext context) {
    final c = context.colors;
    final icon = switch (pending.reason) {
      PendingReason.weekend => Icons.weekend_outlined,
      PendingReason.beforeWindow => Icons.schedule_rounded,
      PendingReason.notReceived => Icons.hourglass_empty_rounded,
    };
    return AppCard(
      highlight: true,
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          ExcludeSemantics(child: Icon(icon, size: AppSizes.iconMd, color: c.fg2)),
          const SizedBox(width: AppSpacing.sm),
          Expanded(child: Text(volPendingText(context, pending), style: context.textTheme.bodyMedium)),
        ],
      ),
    );
  }
}

/// خبر من أخبار اليوم: الوقت (توقيت الهاتف) + "رئيسي" بسطر، العنوان تحته
class _NewsRow extends StatelessWidget {
  const _NewsRow({required this.news});

  final VolatilityNews news;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final c = context.colors;
    final time = calendarClock(context, news.at);
    return Semantics(
      container: true,
      label: [time, news.title, if (news.top3) l10n.volNewsTop].join(', '),
      excludeSemantics: true,
      child: Padding(
        padding: const EdgeInsets.symmetric(horizontal: AppSpacing.md, vertical: AppSpacing.sm),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Wrap(
              spacing: AppSpacing.xs,
              runSpacing: AppSpacing.xxs,
              crossAxisAlignment: WrapCrossAlignment.center,
              children: [
                Text(time, style: context.textTheme.labelLarge!.copyWith(color: c.fg2)),
                if (news.top3) CoachPill(text: l10n.volNewsTop, color: c.accent),
              ],
            ),
            const SizedBox(height: AppSpacing.xxs),
            Text(news.title, style: context.textTheme.bodyMedium),
          ],
        ),
      ),
    );
  }
}

/// يوم بالسجل: التاريخ بطرف، والمستوى + "≈ X" (نفس رقم البطل) بالطرف التاني
class _HistoryRow extends StatelessWidget {
  const _HistoryRow({required this.day});

  final VolatilityDay day;

  @override
  Widget build(BuildContext context) {
    final date = calendarDayWithDate(context, volDisplayDay(day.day));
    final level = volLevelText(context, day.levelLabel);
    final headline = volHeadlineFor(context, day);
    final band = volBandText(context, day.rangeUsd);
    final c = context.colors;
    return AppCard(
      semanticLabel: stripBidiIsolates([
        date,
        if (level != null) level,
        if (headline != null) headline.text,
        if (band != null) band,
      ].join(', ')),
      padding: const EdgeInsets.symmetric(horizontal: AppSpacing.md, vertical: AppSpacing.sm),
      child: ExcludeSemantics(
        child: Wrap(
          alignment: WrapAlignment.spaceBetween,
          crossAxisAlignment: WrapCrossAlignment.center,
          spacing: AppSpacing.sm,
          runSpacing: AppSpacing.xxs,
          children: [
            Text(date, style: context.textTheme.labelLarge),
            Wrap(
              spacing: AppSpacing.xs,
              runSpacing: AppSpacing.xxs,
              crossAxisAlignment: WrapCrossAlignment.center,
              children: [
                if (day.levelLabel case final label?) VolLevelChip(label),
                if (headline != null)
                  VolPhraseText(headline, numberStyle: context.type.num, textStyle: context.textTheme.bodySmall!.copyWith(color: c.fg)),
              ],
            ),
          ],
        ),
      ),
    );
  }
}

/// "≈ X" بلا "اليوم" للسجل (الوسيط بالدولار، وإلا بالنسبة)
VolPhrase? volHeadlineFor(BuildContext context, VolatilityDay day) {
  final unit = UnitText(AppLocalizations.of(context)!);
  if (day.medianUsd case final usd?) return volApproxAmount(unit, usd);
  if (day.medianPct case final pct?) return (text: '≈ ${unit.percent(pct)}', number: unit.percent(pct));
  return null;
}

class _MoreFooter extends StatelessWidget {
  const _MoreFooter({required this.failed, required this.onRetry});

  final bool failed;
  final VoidCallback onRetry;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    if (!failed) {
      return Padding(
        padding: const EdgeInsets.only(top: AppSpacing.xs),
        child: LoadingRegion(
          child: Semantics(
            label: l10n.volLoadingMore,
            child: const Skeleton(height: AppSpacing.huge, radius: AppRadii.card),
          ),
        ),
      );
    }
    return Padding(
      padding: const EdgeInsets.only(top: AppSpacing.md),
      child: Column(
        children: [
          Text(l10n.volMoreFailed, style: context.textTheme.bodyMedium, textAlign: TextAlign.center),
          AppButton.ghost(label: l10n.tryAgain, icon: Icons.refresh_rounded, compact: true, onPressed: onRetry),
        ],
      ),
    );
  }
}
