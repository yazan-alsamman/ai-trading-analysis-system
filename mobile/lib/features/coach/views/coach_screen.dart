import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../app/router/app_navigator.dart';
import '../../../core/network/api_exception.dart';
import '../../../core/theme/theme_context.dart';
import '../../../core/widgets/app_button.dart';
import '../../../core/widgets/app_card.dart';
import '../../../core/widgets/feedback_states.dart';
import '../../../core/widgets/page_header.dart';
import '../../../l10n/app_localizations.dart';
import '../data/coach_models.dart';
import '../data/coach_repository.dart';
import '../widgets/coach_format.dart';

/// المدرّب التدريبي: السيناريوهات التاريخية + جلساتك. الضغط على "ابدأ" بيسأل عن
/// خطوة الإعادة وبيفتح الجلسة.
class CoachScreen extends ConsumerWidget {
  const CoachScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = AppLocalizations.of(context)!;
    final gutter = AppSpacing.gutter(context);
    final scenarios = ref.watch(coachScenariosProvider);
    final sessions = ref.watch(coachSessionsProvider);

    Future<void> refresh() async {
      ref.invalidate(coachScenariosProvider);
      ref.invalidate(coachSessionsProvider);
    }

    return Scaffold(
      body: SafeArea(
        bottom: false,
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            PageHeader(title: l10n.coachTitle, back: const PageBackButton(), icon: Icons.school_outlined),
            Expanded(
              child: RefreshIndicator(
                onRefresh: refresh,
                color: context.colors.accent,
                child: ListView(
                  physics: const AlwaysScrollableScrollPhysics(),
                  padding: EdgeInsets.fromLTRB(gutter, 0, gutter, AppSpacing.xxl),
                  children: [
                    Text(l10n.coachIntro, style: context.textTheme.bodyMedium),
                    const SizedBox(height: AppSpacing.md),
                    ...scenarios.when(
                      skipLoadingOnRefresh: false,
                      loading: () => [
                        for (var i = 0; i < 3; i++) ...[
                          Semantics(label: l10n.loading, child: const Skeleton(height: AppSpacing.huge * 3)),
                          const SizedBox(height: AppSpacing.md),
                        ],
                      ],
                      error: (error, _) => [
                        if (error is ApiException && error.kind == ApiErrorKind.notFound)
                          EmptyState(icon: Icons.school_outlined, title: l10n.coachOffTitle, message: l10n.coachOffBody)
                        else
                          ErrorState(message: coachErrorText(l10n, error), onRetry: () => ref.invalidate(coachScenariosProvider)),
                      ],
                      data: (list) => [
                        for (final s in list) ...[
                          _ScenarioCard(scenario: s),
                          const SizedBox(height: AppSpacing.md),
                        ],
                      ],
                    ),
                    if (sessions.valueOrNull?.isNotEmpty ?? false) ...[
                      const SizedBox(height: AppSpacing.sm),
                      Semantics(header: true, child: Text(l10n.coachYourSessions, style: context.textTheme.titleMedium)),
                      const SizedBox(height: AppSpacing.xs),
                      AppCard(
                        padding: const EdgeInsets.symmetric(horizontal: AppSpacing.md, vertical: AppSpacing.xs),
                        child: Column(children: [for (final s in sessions.value!) _SessionTile(item: s)]),
                      ),
                    ],
                  ],
                ),
              ),
            ),
          ],
        ),
      ),
    );
  }
}

class _ScenarioCard extends ConsumerStatefulWidget {
  const _ScenarioCard({required this.scenario});

  final CoachScenario scenario;

  @override
  ConsumerState<_ScenarioCard> createState() => _ScenarioCardState();
}

class _ScenarioCardState extends ConsumerState<_ScenarioCard> {
  bool _starting = false;

  Future<void> _start() async {
    final l10n = AppLocalizations.of(context)!;
    final step = await showModalBottomSheet<String>(
      context: context,
      showDragHandle: true,
      builder: (context) => _StepSheet(scenario: widget.scenario),
    );
    if (step == null || !mounted) return;
    setState(() => _starting = true);
    try {
      final session = await ref.read(coachRepositoryProvider).start(widget.scenario.key, step);
      ref.invalidate(coachSessionsProvider);
      if (mounted) await context.pushCoachSession(session.id);
    } catch (error) {
      if (mounted) ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(coachErrorText(l10n, error))));
    } finally {
      if (mounted) setState(() => _starting = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final c = context.colors;
    final s = widget.scenario;
    final ar = l10n.isArabic;
    return AppCard(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Row(
            children: [
              Expanded(child: Semantics(header: true, child: Text(s.title(ar), style: context.textTheme.titleMedium))),
              const SizedBox(width: AppSpacing.xs),
              CoachPill(text: coachDifficulty(l10n, s.difficulty), color: coachDifficultyColor(c, s.difficulty)),
            ],
          ),
          const SizedBox(height: AppSpacing.xxs),
          Text(
            '${ltr('${coachDate(s.start)} → ${coachDate(s.end)}')} · ${l10n.coachDays('${s.days.round()}')}',
            style: context.textTheme.bodySmall,
          ),
          const SizedBox(height: AppSpacing.sm),
          Text(s.briefing(ar), style: context.textTheme.bodyMedium, maxLines: 4, overflow: TextOverflow.ellipsis),
          if (s.skillsAr.isNotEmpty) ...[
            const SizedBox(height: AppSpacing.sm),
            Wrap(
              spacing: AppSpacing.xs,
              runSpacing: AppSpacing.xs,
              children: [for (final skill in s.skillsAr) CoachPill(text: skill, color: c.fg2)],
            ),
          ],
          const SizedBox(height: AppSpacing.md),
          AppButton(
            label: s.available ? l10n.coachStart : l10n.coachSoon,
            icon: s.available ? Icons.play_arrow_rounded : Icons.hourglass_empty_rounded,
            loading: _starting,
            onPressed: s.available ? _start : null,
            expand: true,
          ),
        ],
      ),
    );
  }
}

/// خطوة الإعادة: كل "التالي" بيكشف شمعة من هالإطار
class _StepSheet extends StatefulWidget {
  const _StepSheet({required this.scenario});

  final CoachScenario scenario;

  @override
  State<_StepSheet> createState() => _StepSheetState();
}

class _StepSheetState extends State<_StepSheet> {
  String _step = '15m';

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final s = widget.scenario;
    return SafeArea(
      child: Padding(
        padding: const EdgeInsets.fromLTRB(AppSpacing.lg, 0, AppSpacing.lg, AppSpacing.lg),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Text(s.title(l10n.isArabic), style: context.textTheme.titleMedium),
            const SizedBox(height: AppSpacing.xs),
            Text(
              l10n.coachAccountLine(coachMoney(s.initialBalance), '${s.leverage}'),
              style: context.textTheme.bodySmall,
            ),
            const SizedBox(height: AppSpacing.md),
            Text(l10n.coachStepTitle, style: context.textTheme.labelLarge),
            const SizedBox(height: AppSpacing.xs),
            SegmentedButton<String>(
              segments: [for (final step in kCoachSteps) ButtonSegment(value: step, label: Text(step))],
              selected: {_step},
              showSelectedIcon: false,
              onSelectionChanged: (v) => setState(() => _step = v.first),
            ),
            const SizedBox(height: AppSpacing.xs),
            Text(l10n.coachStepHint, style: context.textTheme.bodySmall),
            const SizedBox(height: AppSpacing.lg),
            AppButton(label: l10n.coachStart, icon: Icons.play_arrow_rounded, onPressed: () => Navigator.of(context).pop(_step), expand: true),
          ],
        ),
      ),
    );
  }
}

class _SessionTile extends StatelessWidget {
  const _SessionTile({required this.item});

  final CoachSessionSummary item;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final c = context.colors;
    final trailing = switch (item.status) {
      'active' => CoachPill(text: l10n.coachStatusActive, color: c.accent),
      'abandoned' => CoachPill(text: l10n.coachStatusAbandoned, color: c.fg3),
      _ => item.total == null
          ? CoachPill(text: l10n.coachNoScore, color: c.fg3)
          : Text('${coachScoreText(item.total!)} · ${item.grade ?? ''}', style: context.textTheme.titleSmall),
    };
    return ListTile(
      contentPadding: EdgeInsets.zero,
      dense: true,
      onTap: () => context.pushCoachSession(item.id),
      title: Text(item.titleAr, style: context.textTheme.bodyMedium),
      subtitle: Text(
        [
          coachDateTime(item.createdAt.toLocal()),
          if (item.returnPct != null) coachSignedPct(item.returnPct!),
        ].join(' · '),
        style: context.textTheme.bodySmall,
      ),
      trailing: trailing,
    );
  }
}
