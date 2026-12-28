import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/theme/theme_context.dart';
import '../../../core/widgets/app_button.dart';
import '../../../l10n/app_localizations.dart';
import '../models/calendar_filter.dart';
import '../models/calendar_models.dart';
import '../view_models/calendar_view_models.dart';
import 'calendar_labels.dart';

/// "التصفية": الفترة، الأثر، العملة. "تطبيق" بيحطها بـ [calendarFilterProvider]
/// (بالذاكرة طول الجلسة)؛ إغلاق الـ sheet بلا تطبيق = ولا تغيير.
Future<void> showCalendarFilterSheet(BuildContext context) {
  AppHaptics.light();
  return showModalBottomSheet<void>(
    useRootNavigator: true,
    context: context,
    sheetAnimationStyle: context.reduceMotion ? AnimationStyle.noAnimation : null,
    isScrollControlled: true,
    useSafeArea: true,
    showDragHandle: true,
    builder: (_) => const CalendarFilterSheet(),
  );
}

/// تسمية الفترة الحالية ("هذا الأسبوع"، أو "1 كانون الأول – 15 كانون الأول")
String rangeLabel(BuildContext context, CalendarFilter filter) {
  final l10n = AppLocalizations.of(context)!;
  final ml = MaterialLocalizations.of(context);
  return switch (filter.range) {
    CalendarRange.thisWeek => l10n.calThisWeek,
    CalendarRange.nextWeek => l10n.calNextWeek,
    CalendarRange.custom when filter.customStart != null && filter.customEnd != null =>
      l10n.calRange(start: ml.formatShortMonthDay(filter.customStart!), end: ml.formatShortMonthDay(filter.customEnd!)),
    CalendarRange.custom => l10n.calCustomRange,
  };
}

/// تسمية الأثر ("مرتفع، متوسط" أو "كل مستويات الأثر")
String impactsLabel(AppLocalizations l10n, Set<EventImpact> impacts) {
  if (impacts.length == EventImpact.values.length) return l10n.calImpactAll;
  final ordered = EventImpact.values.reversed.where(impacts.contains);
  return ordered.map((i) => impactLabel(l10n, i)).join(l10n.isArabic ? '، ' : ', ');
}

class CalendarFilterSheet extends ConsumerStatefulWidget {
  const CalendarFilterSheet({super.key});

  @override
  ConsumerState<CalendarFilterSheet> createState() => _CalendarFilterSheetState();
}

class _CalendarFilterSheetState extends ConsumerState<CalendarFilterSheet> {
  late CalendarFilter _draft = ref.read(calendarFilterProvider);
  bool _tooLong = false;
  bool _needsImpact = false;

  Future<void> _pickCustom() async {
    final now = ref.read(calendarClockProvider)().toLocal();
    final today = DateTime(now.year, now.month, now.day);
    final current = _draft.window(now);
    final picked = await showDateRangePicker(
      context: context,
      firstDate: DateTime(today.year - 1, today.month, today.day),
      lastDate: DateTime(today.year + 1, today.month, today.day),
      initialDateRange: DateTimeRange(start: current.start, end: DateTime(current.end.year, current.end.month, current.end.day - 1)),
      currentDate: today,
    );
    if (picked == null || !mounted) return;
    final ok = CalendarFilter.validCustom(picked.start, picked.end);
    setState(() {
      _tooLong = !ok;
      if (ok) _draft = _draft.copyWith(range: CalendarRange.custom, customStart: picked.start, customEnd: picked.end);
    });
  }

  void _toggleImpact(EventImpact impact, bool on) {
    final next = {..._draft.impacts};
    on ? next.add(impact) : next.remove(impact);
    setState(() {
      _needsImpact = next.isEmpty;
      if (next.isNotEmpty) _draft = _draft.copyWith(impacts: next);
    });
  }

  void _apply() {
    AppHaptics.selection();
    ref.read(calendarFilterProvider.notifier).state = _draft;
    Navigator.of(context).pop();
  }

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final c = context.colors;
    final gutter = AppSpacing.gutter(context);
    Widget heading(String text) => Padding(
          padding: const EdgeInsets.only(top: AppSpacing.md, bottom: AppSpacing.xs),
          child: Semantics(header: true, child: Text(text, style: context.textTheme.labelLarge)),
        );
    Widget note(String text) => Padding(
          padding: const EdgeInsets.only(top: AppSpacing.xs),
          child: Text(text, style: context.textTheme.bodySmall!.copyWith(color: c.danger)),
        );

    return SingleChildScrollView(
      padding: EdgeInsets.fromLTRB(gutter, 0, gutter, AppSpacing.lg),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Semantics(header: true, child: Text(l10n.calFilters, style: context.textTheme.titleLarge)),
          heading(l10n.calDates),
          Wrap(
            spacing: AppSpacing.xs,
            runSpacing: AppSpacing.xs,
            children: [
              ChoiceChip(
                label: Text(l10n.calThisWeek),
                selected: _draft.range == CalendarRange.thisWeek,
                onSelected: (_) => setState(() {
                  _tooLong = false;
                  _draft = _draft.copyWith(range: CalendarRange.thisWeek);
                }),
              ),
              ChoiceChip(
                label: Text(l10n.calNextWeek),
                selected: _draft.range == CalendarRange.nextWeek,
                onSelected: (_) => setState(() {
                  _tooLong = false;
                  _draft = _draft.copyWith(range: CalendarRange.nextWeek);
                }),
              ),
              ChoiceChip(
                avatar: const Icon(Icons.date_range_rounded, size: AppSizes.iconSm),
                label: Text(_draft.range == CalendarRange.custom ? rangeLabel(context, _draft) : l10n.calCustomRange),
                selected: _draft.range == CalendarRange.custom,
                onSelected: (_) => _pickCustom(),
              ),
            ],
          ),
          if (_tooLong) note(l10n.calRangeTooLong),
          heading(l10n.calImpact),
          Wrap(
            spacing: AppSpacing.xs,
            runSpacing: AppSpacing.xs,
            children: [
              for (final impact in EventImpact.values.reversed)
                FilterChip(
                  label: Text(impactLabel(l10n, impact)),
                  selected: _draft.impacts.contains(impact),
                  onSelected: (on) => _toggleImpact(impact, on),
                ),
            ],
          ),
          if (_needsImpact) note(l10n.calImpactPickOne),
          heading(l10n.calCurrency),
          Wrap(
            spacing: AppSpacing.xs,
            runSpacing: AppSpacing.xs,
            children: [
              ChoiceChip(
                label: Text(l10n.calCurrencyUsd),
                selected: !_draft.allCurrencies,
                onSelected: (_) => setState(() => _draft = _draft.copyWith(allCurrencies: false)),
              ),
              ChoiceChip(
                label: Text(l10n.calCurrencyAll),
                selected: _draft.allCurrencies,
                onSelected: (_) => setState(() => _draft = _draft.copyWith(allCurrencies: true)),
              ),
            ],
          ),
          const SizedBox(height: AppSpacing.xl),
          AppButton(label: l10n.calApply, expand: true, onPressed: _apply),
          const SizedBox(height: AppSpacing.xs),
          AppButton.ghost(
            label: l10n.calReset,
            expand: true,
            onPressed: _draft == const CalendarFilter()
                ? null
                : () => setState(() {
                      _tooLong = false;
                      _needsImpact = false;
                      _draft = const CalendarFilter();
                    }),
          ),
        ],
      ),
    );
  }
}
