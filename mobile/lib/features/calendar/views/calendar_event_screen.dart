import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/data/network_status.dart';
import '../../../core/format/unit_text.dart';
import '../../../core/theme/theme_context.dart';
import '../../../core/widgets/app_card.dart';
import '../../../core/widgets/feedback_states.dart';
import '../../../core/widgets/page_header.dart';
import '../../../core/widgets/stat_tiles.dart';
import '../../../l10n/app_localizations.dart';
import '../../markets/widgets/saved_data_status.dart';
import '../models/calendar_models.dart';
import '../view_models/calendar_view_models.dart';
import '../widgets/calendar_failure_view.dart';
import '../widgets/calendar_labels.dart';
import '../widgets/release_chart.dart';

/// تفاصيل حدث: آخر نسخة (العنوان، الأثر، الموعد، الفعلي / المتوقع / السابق، فوق /
/// تحت المتوقع)، رسم القيم الفعلية (3 أرقام أو أكتر)، وسجل التحديثات من
/// `/history` (الأحدث أول). السحب للتحديث.
class CalendarEventScreen extends ConsumerWidget {
  const CalendarEventScreen({super.key, required this.eventKey});

  final String eventKey;

  Future<void> _refresh(BuildContext context, WidgetRef ref) async {
    final l10n = AppLocalizations.of(context)!;
    final messenger = ScaffoldMessenger.of(context);
    if (ref.read(networkStatusProvider) == NetworkStatus.offline) {
      messenger
        ..hideCurrentSnackBar()
        ..showSnackBar(SnackBar(content: Text(l10n.calRefreshOffline)));
      return;
    }
    try {
      final fresh = ref.refresh(calendarHistoryProvider(eventKey).future);
      await fresh;
    } catch (_) {
      if (!context.mounted || !ref.read(calendarHistoryProvider(eventKey)).hasValue) return;
      messenger
        ..hideCurrentSnackBar()
        ..showSnackBar(SnackBar(content: Text(l10n.calRefreshFailed)));
    }
  }

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = AppLocalizations.of(context)!;
    final gutter = AppSpacing.gutter(context);
    final history = ref.watch(calendarHistoryProvider(eventKey));

    final List<Widget> children = history.when(
      skipLoadingOnRefresh: true,
      loading: () => [
        const LoadingRegion(
          child: Column(
            children: [
              Skeleton(height: AppSpacing.huge * 3, radius: AppRadii.card),
              SizedBox(height: AppSpacing.lg),
              Skeleton(height: AppSpacing.huge * 2, radius: AppRadii.card),
            ],
          ),
        ),
      ],
      error: (error, _) => [
        const SizedBox(height: AppSpacing.lg),
        CalendarFailureView(error: error, onRetry: () => ref.invalidate(calendarHistoryProvider(eventKey))),
      ],
      data: (history) {
        final latest = history.latest;
        if (latest == null) {
          return [
            const SizedBox(height: AppSpacing.lg),
            EmptyState(icon: Icons.event_busy_outlined, title: l10n.calNotFoundTitle, message: l10n.calNotFoundBody),
          ];
        }
        final points = history.actualPoints;
        return [
          SavedDataStatus(updatedAt: history.savedAt),
          _LatestCard(event: latest),
          if (releaseChartVisible(points)) ...[
            const SizedBox(height: AppSpacing.lg),
            AppCard(child: ReleaseChart(points: points)),
          ],
          const SizedBox(height: AppSpacing.lg),
          Semantics(header: true, child: Text(l10n.calHistoryTitle, style: context.textTheme.titleMedium)),
          const SizedBox(height: AppSpacing.xxs),
          Text(l10n.calHistoryHint, style: context.textTheme.bodySmall!.copyWith(color: context.colors.fg2)),
          const SizedBox(height: AppSpacing.sm),
          AppCard(
            padding: EdgeInsets.zero,
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                for (final (i, version) in history.versions.reversed.indexed) ...[
                  if (i > 0)
                    Divider(height: AppSizes.hairline, thickness: AppSizes.hairline, color: context.colors.hairline),
                  _VersionRow(version: version, latest: i == 0),
                ],
              ],
            ),
          ),
        ];
      },
    );

    return Scaffold(
      body: SafeArea(
        bottom: false,
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            PageHeader(title: l10n.calEventTitle, back: const PageBackButton(), icon: Icons.event_note_outlined),
            Expanded(
              child: RefreshIndicator(
                onRefresh: () => _refresh(context, ref),
                color: context.colors.accent,
                child: ListView(
                  physics: const AlwaysScrollableScrollPhysics(),
                  padding: EdgeInsets.fromLTRB(gutter, AppSpacing.xs, gutter, AppSpacing.xxl),
                  children: children,
                ),
              ),
            ),
          ],
        ),
      ),
    );
  }
}

/// آخر نسخة: العنوان، العملة + الأثر، الموعد، والأرقام التلاتة
class _LatestCard extends ConsumerWidget {
  const _LatestCard({required this.event});

  final EconomicEvent event;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final c = context.colors;
    final l10n = AppLocalizations.of(context)!;
    final unit = UnitText(l10n);
    final outcome = event.outcome;
    // الفعلي فاضي والحدث لسّا جاي: "لم يصدر بعد" بدل "—"
    final pending = !event.isReleased && event.isUpcoming(ref.read(calendarClockProvider)());

    StatTileData tile(IconData icon, String label, String? value, {bool upcoming = false}) => StatTileData(
          icon: icon,
          label: label,
          value: value != null
              ? unit.iso(value)
              : upcoming
                  ? l10n.calNotReleasedYet
                  : l10n.calNoValue,
          valueColor: value == null && upcoming ? c.fg2 : null,
          spoken: '$label: ${value ?? (upcoming ? l10n.calNotReleasedYet : l10n.calNotPublished)}',
        );

    return AppCard(
      highlight: true,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Text(event.title, style: context.textTheme.titleLarge),
          const SizedBox(height: AppSpacing.xs),
          Wrap(
            spacing: AppSpacing.xs,
            runSpacing: AppSpacing.xxs,
            crossAxisAlignment: WrapCrossAlignment.center,
            children: [
              Text(event.currency, style: context.textTheme.labelLarge!.copyWith(color: c.fg2)),
              ImpactChip(event.impact),
            ],
          ),
          const SizedBox(height: AppSpacing.xs),
          Text(eventDateTime(context, event), style: context.textTheme.bodyMedium),
          const SizedBox(height: AppSpacing.md),
          // خطابات ومحاضر: ولا رقم أبدًا → سطر هادي بدل تلات "—"
          if (!event.hasFigures)
            Text(l10n.calNoFigures, style: context.textTheme.bodyMedium!.copyWith(color: c.fg2))
          else
            StatTiles(tiles: [
              tile(Icons.flag_outlined, l10n.calActual, event.actual, upcoming: pending),
              tile(Icons.insights_outlined, l10n.calForecast, event.forecast),
              tile(Icons.history_rounded, l10n.calPrevious, event.previous),
            ]),
          if (outcome != null) ...[
            const SizedBox(height: AppSpacing.sm),
            OutcomeTag(outcome),
            const SizedBox(height: AppSpacing.xxs),
            Text(l10n.calOutcomeNote, style: context.textTheme.bodySmall!.copyWith(color: c.fg2)),
          ],
        ],
      ),
    );
  }
}

/// نسخة بالسجل: وقتها (توقيت الهاتف) + أرقامها + "الأحدث"
class _VersionRow extends ConsumerWidget {
  const _VersionRow({required this.version, required this.latest});

  final EconomicEvent version;
  final bool latest;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final c = context.colors;
    final l10n = AppLocalizations.of(context)!;
    final now = ref.read(calendarClockProvider)();
    final when = l10n.calUpdatedAt(calendarUpdatedAt(context, version.fetchedAt, now));
    final figures = figureTexts(l10n, version);
    final schedule = eventDateTime(context, version);
    return Semantics(
      container: true,
      label: stripBidiIsolates([when, if (latest) l10n.calLatest, schedule, ...figures].join(', ')),
      excludeSemantics: true,
      child: Padding(
        padding: const EdgeInsets.symmetric(horizontal: AppSpacing.md, vertical: AppSpacing.sm),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Wrap(
              spacing: AppSpacing.xs,
              runSpacing: AppSpacing.xxs,
              crossAxisAlignment: WrapCrossAlignment.center,
              children: [
                Text(when, style: context.textTheme.labelLarge),
                if (latest) Text(l10n.calLatest, style: context.textTheme.labelMedium!.copyWith(color: c.accent)),
              ],
            ),
            const SizedBox(height: AppSpacing.xxs),
            Text(schedule, style: context.textTheme.bodySmall!.copyWith(color: c.fg2)),
            if (figures.isNotEmpty) ...[
              const SizedBox(height: AppSpacing.xxs),
              Text(UnitText.join(figures), style: context.textTheme.bodySmall),
            ],
          ],
        ),
      ),
    );
  }
}
