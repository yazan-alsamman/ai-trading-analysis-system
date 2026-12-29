import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../app/router/app_navigator.dart';
import '../../../core/data/network_status.dart';
import '../../../core/theme/theme_context.dart';
import '../../../core/widgets/app_card.dart';
import '../../../core/widgets/feedback_states.dart';
import '../../../core/widgets/page_header.dart';
import '../../../l10n/app_localizations.dart';
import '../../markets/widgets/saved_data_status.dart';
import '../../pre_release/data/pre_release_repository.dart';
import '../../pre_release/models/pre_release_models.dart';
import '../../pre_release/view_models/pre_release_view_model.dart';
import '../../pre_release/widgets/pre_release_calendar_line.dart';
import '../models/calendar_models.dart';
import '../view_models/calendar_view_models.dart';
import '../widgets/calendar_event_row.dart';
import '../widgets/calendar_failure_view.dart';
import '../widgets/calendar_filter_sheet.dart';
import '../widgets/calendar_labels.dart';

/// التقويم الاقتصادي: ملخّص التصفية (الفترة، الأثر، العملة → الـ sheet)، بعدين
/// الأيام (مجمّعة بتوقيت الهاتف) وكل يوم بكرت. أول ما تتحمّل الفترة وفيها
/// اليوم، القائمة بتوقف عند "اليوم" (وزر "انتقل إلى اليوم" بالرأس). السحب للتحديث.
class CalendarScreen extends ConsumerStatefulWidget {
  const CalendarScreen({super.key});

  @override
  ConsumerState<CalendarScreen> createState() => _CalendarScreenState();
}

class _CalendarScreenState extends ConsumerState<CalendarScreen> {
  final GlobalKey _todayKey = GlobalKey();

  /// آخر بيانات وقفنا فيها عند "اليوم" (مرة وحدة لكل تحميل)
  Object? _anchoredFor;

  DateTime _today() {
    final now = ref.read(calendarClockProvider)().toLocal();
    return DateTime(now.year, now.month, now.day);
  }

  void _jumpToToday({bool animate = true}) {
    final target = _todayKey.currentContext;
    if (target == null) return;
    Scrollable.ensureVisible(
      target,
      duration: animate && !context.reduceMotion ? AppMotion.base : Duration.zero,
      curve: AppMotion.out,
    );
  }

  Future<void> _refresh() async {
    final l10n = AppLocalizations.of(context)!;
    final messenger = ScaffoldMessenger.of(context);
    if (ref.read(networkStatusProvider) == NetworkStatus.offline) {
      messenger
        ..hideCurrentSnackBar()
        ..showSnackBar(SnackBar(content: Text(l10n.calRefreshOffline)));
      return;
    }
    refreshPreRelease(ref);
    try {
      final fresh = ref.refresh(calendarEventsProvider.future);
      await fresh;
    } catch (_) {
      // الخطأ نفسه بيبيّن بالشاشة إذا ما في بيانات؛ مع بيانات: سطر صغير
      if (!mounted || !ref.read(calendarEventsProvider).hasValue) return;
      messenger
        ..hideCurrentSnackBar()
        ..showSnackBar(SnackBar(content: Text(l10n.calRefreshFailed)));
    }
  }

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final gutter = AppSpacing.gutter(context);
    final filter = ref.watch(calendarFilterProvider);
    final events = ref.watch(calendarEventsProvider);
    final today = _today();
    final window = filter.window(ref.read(calendarClockProvider)());
    final showsToday = !today.isBefore(window.start) && today.isBefore(window.end);

    // MOBILE-PRE-RELEASE: مدى الذهب على سطر الخبر (نفس الدقيقة والعنوان)؛ مطفي = ولا شي
    final ranges = watchPreRelease(context, ref);
    final rangesNow = ref.watch(preReleaseClockProvider)().toUtc();
    PreReleaseCluster? rangeOf(EconomicEvent e) =>
        ranges?.matching(scheduledAt: e.scheduledAt, title: e.title, now: rangesNow);

    final week = events.valueOrNull;
    if (week != null && showsToday && !identical(_anchoredFor, week)) {
      _anchoredFor = week;
      WidgetsBinding.instance.addPostFrameCallback((_) {
        if (mounted) _jumpToToday(animate: false);
      });
    }

    Widget sliverPadded(Widget child, {double top = 0}) => SliverPadding(
          padding: EdgeInsets.fromLTRB(gutter, top, gutter, 0),
          sliver: SliverToBoxAdapter(child: child),
        );

    final List<Widget> body = events.when(
      skipLoadingOnRefresh: true,
      loading: () => [
        sliverPadded(
          LoadingRegion(
            child: Column(
              children: [
                for (var i = 0; i < 3; i++) ...[
                  const Skeleton(height: AppSpacing.md, width: AppSpacing.huge * 3),
                  const SizedBox(height: AppSpacing.xs),
                  const Skeleton(height: AppSpacing.huge * 2, radius: AppRadii.card),
                  const SizedBox(height: AppSpacing.lg),
                ],
              ],
            ),
          ),
          top: AppSpacing.sm,
        ),
      ],
      error: (error, _) => [
        sliverPadded(
          CalendarFailureView(
            error: error,
            onRetry: () => ref.invalidate(calendarEventsProvider),
            onChangeFilters: () => showCalendarFilterSheet(context),
          ),
          top: AppSpacing.xl,
        ),
      ],
      data: (week) {
        final days = groupByDay(week.events);
        if (days.isEmpty) {
          return [
            sliverPadded(SavedDataStatus(updatedAt: week.savedAt), top: AppSpacing.xs),
            sliverPadded(
              EmptyState(
                illustrated: true,
                icon: Icons.event_available_outlined,
                title: l10n.calEmptyTitle,
                message: l10n.calEmptyBody,
                actionLabel: l10n.calChangeFilters,
                onAction: () => showCalendarFilterSheet(context),
              ),
              top: AppSpacing.lg,
            ),
          ];
        }
        // "اليوم" دايمًا موجود إذا الفترة فيها اليوم (حتى بلا أحداث): المرساة
        final withToday = [
          ...days,
          if (showsToday && !days.any((d) => d.day == today)) CalendarDay(today, const []),
        ]..sort((a, b) => a.day.compareTo(b.day));
        return [
          sliverPadded(SavedDataStatus(updatedAt: week.savedAt), top: AppSpacing.xs),
          for (final day in withToday)
            sliverPadded(
              _DaySection(
                key: day.day == today ? _todayKey : null,
                day: day,
                today: today,
                rangeOf: rangeOf,
              ),
              top: AppSpacing.sm,
            ),
          if (week.events.any((e) => rangeOf(e) != null))
            sliverPadded(const PreReleaseCalendarNote(), top: AppSpacing.lg),
          const SliverToBoxAdapter(child: SizedBox(height: AppSpacing.xxl)),
        ];
      },
    );

    return Scaffold(
      body: SafeArea(
        bottom: false,
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            PageHeader(
              title: l10n.calTitle,
              back: const PageBackButton(),
              icon: Icons.event_note_outlined,
              actions: [
                if (showsToday && week != null)
                  IconButton(
                    tooltip: l10n.calJumpToday,
                    onPressed: _jumpToToday,
                    style: IconButton.styleFrom(minimumSize: const Size.square(AppSizes.minTap)),
                    icon: const Icon(Icons.today_outlined),
                  ),
                IconButton(
                  tooltip: l10n.calFilters,
                  onPressed: () => showCalendarFilterSheet(context),
                  style: IconButton.styleFrom(minimumSize: const Size.square(AppSizes.minTap)),
                  icon: Badge(
                    isLabelVisible: !filter.isDefault,
                    smallSize: AppSpacing.xs,
                    backgroundColor: context.colors.accent,
                    child: const Icon(Icons.tune_rounded),
                  ),
                ),
              ],
            ),
            Padding(
              padding: EdgeInsets.symmetric(horizontal: gutter),
              child: _FilterSummary(),
            ),
            Expanded(
              child: RefreshIndicator(
                onRefresh: _refresh,
                color: context.colors.accent,
                child: CustomScrollView(
                  physics: const AlwaysScrollableScrollPhysics(),
                  slivers: body,
                ),
              ),
            ),
          ],
        ),
      ),
    );
  }
}

/// سطر التصفية الحالية: 3 شرائح (الفترة، الأثر، العملة)، كل وحدة بتفتح الـ sheet
class _FilterSummary extends ConsumerWidget {
  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = AppLocalizations.of(context)!;
    final c = context.colors;
    final filter = ref.watch(calendarFilterProvider);
    void open() => showCalendarFilterSheet(context);
    Widget chip(IconData icon, String label, String spoken) => Semantics(
          button: true,
          label: '$spoken: $label',
          hint: l10n.calFilters,
          excludeSemantics: true,
          child: ActionChip(
            avatar: Icon(icon, size: AppSizes.iconSm, color: c.fg2),
            label: Text(label),
            onPressed: open,
          ),
        );

    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Wrap(
          spacing: AppSpacing.xs,
          runSpacing: AppSpacing.xs,
          children: [
            chip(Icons.date_range_rounded, rangeLabel(context, filter), l10n.calDates),
            chip(Icons.bolt_rounded, impactsLabel(l10n, filter.impacts), l10n.calImpact),
            chip(Icons.payments_outlined, filter.allCurrencies ? l10n.calCurrencyAll : l10n.calCurrencyUsd, l10n.calCurrency),
          ],
        ),
        const SizedBox(height: AppSpacing.xxs),
        Text(l10n.calTimesLocal, style: context.textTheme.bodySmall!.copyWith(color: c.fg2)),
        const SizedBox(height: AppSpacing.xs),
      ],
    );
  }
}

/// يوم: العنوان (اليوم / غدًا / الاثنين، 28 ك1) + كرت فيه أحداثه
class _DaySection extends StatelessWidget {
  const _DaySection({super.key, required this.day, required this.today, required this.rangeOf});

  final CalendarDay day;
  final DateTime today;
  final PreReleaseCluster? Function(EconomicEvent event) rangeOf;

  @override
  Widget build(BuildContext context) {
    final c = context.colors;
    final l10n = AppLocalizations.of(context)!;
    final isToday = day.day == today;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Padding(
          padding: const EdgeInsets.only(top: AppSpacing.xs, bottom: AppSpacing.xs),
          child: Semantics(
            header: true,
            child: Text(
              dayTitle(context, day.day, today),
              style: context.textTheme.titleSmall!.copyWith(color: isToday ? c.accent : c.fg),
            ),
          ),
        ),
        AppCard(
          padding: EdgeInsets.zero,
          highlight: false,
          child: day.events.isEmpty
              ? Padding(
                  padding: const EdgeInsets.all(AppSpacing.md),
                  child: Text(l10n.calNothingToday, style: context.textTheme.bodyMedium!.copyWith(color: c.fg2)),
                )
              : Column(
                  crossAxisAlignment: CrossAxisAlignment.stretch,
                  children: [
                    for (final (i, event) in day.events.indexed) ...[
                      if (i > 0) Divider(height: AppSizes.hairline, thickness: AppSizes.hairline, color: c.hairline),
                      CalendarEventRow(
                        event: event,
                        preRelease: rangeOf(event),
                        onTap: () => context.pushCalendarEvent(event.eventKey),
                      ),
                    ],
                  ],
                ),
        ),
      ],
    );
  }
}
