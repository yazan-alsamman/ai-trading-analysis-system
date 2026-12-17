import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../app/router/app_navigator.dart';
import '../../../core/format/unit_text.dart';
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
/// خطوة الإعادة وبيفتح الجلسة. C1: سيناريو مش متاح مخفي (ولا "قريبًا")، فاضي /
/// مطفي / offline / خطأ + Try again، وسوم المهارات بلغة التطبيق.
class CoachScreen extends ConsumerWidget {
  const CoachScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = AppLocalizations.of(context)!;
    final gutter = AppSpacing.gutter(context);
    final scenarios = ref.watch(coachScenariosProvider);
    final sessions = ref.watch(coachSessionsProvider);
    final byKey = {for (final s in scenarios.valueOrNull ?? const <CoachScenario>[]) s.key: s};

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
                        if (coachIsOff(error))
                          EmptyState(icon: Icons.school_outlined, title: l10n.coachOffTitle, message: l10n.coachOffBody)
                        else if (coachIsOffline(error))
                          EmptyState(
                            icon: Icons.cloud_off_rounded,
                            title: l10n.subsOfflineTitle,
                            message: l10n.dashOfflineSection,
                            actionLabel: l10n.tryAgain,
                            onAction: refresh,
                          )
                        else
                          ErrorState(message: coachErrorText(l10n, error), onRetry: refresh),
                      ],
                      data: (list) {
                        // سيناريو شموعه مش مستوردة = مخفي (§2: ولا "قريبًا")
                        final ready = [for (final s in list) if (s.available) s];
                        if (ready.isEmpty) {
                          return [EmptyState(icon: Icons.school_outlined, title: l10n.coachEmptyTitle, message: l10n.coachEmptyBody, illustrated: true)];
                        }
                        return [
                          for (final s in ready) ...[
                            _ScenarioCard(scenario: s),
                            const SizedBox(height: AppSpacing.md),
                          ],
                        ];
                      },
                    ),
                    if (sessions.valueOrNull?.isNotEmpty ?? false) ...[
                      const SizedBox(height: AppSpacing.sm),
                      Semantics(header: true, child: Text(l10n.coachYourSessions, style: context.textTheme.titleMedium)),
                      const SizedBox(height: AppSpacing.xs),
                      AppCard(
                        padding: const EdgeInsets.symmetric(horizontal: AppSpacing.md, vertical: AppSpacing.xs),
                        child: Column(children: [for (final s in sessions.value!) _SessionTile(item: s, scenario: byKey[s.scenarioKey])]),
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
    // الخادم بيبعت العنوان والملخّص بالعربي والإنجليزي، بس الوسوم بالعربي (جدول C1)
    final skills = [for (final skill in s.skillsAr) coachSkillLabel(l10n, skill)];
    // البطاقة عقدة وحدة (العنوان، المستوى، التاريخ، الملخّص، المهارات، ابدأ)
    return MergeSemantics(
      child: AppCard(
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            // خط كبير: الشارة تحت العنوان (ولا overflow)؛ الحجم العادي متل ما هو
            if (MediaQuery.textScalerOf(context).scale(10) > 13)
              Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  CoachServerText(s.title(ar), style: context.textTheme.titleMedium),
                  const SizedBox(height: AppSpacing.xxs),
                  CoachPill(text: coachDifficulty(l10n, s.difficulty), color: coachDifficultyColor(c, s.difficulty)),
                ],
              )
            else
              Row(
                children: [
                  Expanded(child: CoachServerText(s.title(ar), style: context.textTheme.titleMedium)),
                  const SizedBox(width: AppSpacing.xs),
                  CoachPill(text: coachDifficulty(l10n, s.difficulty), color: coachDifficultyColor(c, s.difficulty)),
                ],
              ),
            const SizedBox(height: AppSpacing.xxs),
            Text(
              '${coachDateRange(context, s.start, s.end)} · ${coachDaysLabel(l10n, s.days)}',
              style: context.textTheme.bodySmall,
            ),
            const SizedBox(height: AppSpacing.sm),
            CoachServerText(s.briefing(ar), style: context.textTheme.bodyMedium, maxLines: 4, overflow: TextOverflow.ellipsis),
            if (skills.isNotEmpty) ...[
              const SizedBox(height: AppSpacing.sm),
              Wrap(
                spacing: AppSpacing.xs,
                runSpacing: AppSpacing.xs,
                children: [for (final skill in skills) CoachPill(text: skill, color: c.fg2)],
              ),
            ],
            const SizedBox(height: AppSpacing.md),
            AppButton(
              label: l10n.coachStart,
              icon: Icons.play_arrow_rounded,
              loading: _starting,
              onPressed: _start,
              expand: true,
            ),
          ],
        ),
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
            CoachServerText(s.title(l10n.isArabic), style: context.textTheme.titleMedium),
            const SizedBox(height: AppSpacing.xs),
            Text(
              l10n.coachAccountLine(coachMoney(s.initialBalance), UnitText(l10n).leverage(s.leverage.toDouble())),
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
  const _SessionTile({required this.item, this.scenario});

  final CoachSessionSummary item;

  /// السيناريو من القائمة (عنوانه الإنجليزي: `SimSessionItem` فيه `title_ar` بس)
  final CoachScenario? scenario;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final c = context.colors;
    final trailing = switch (item.status) {
      'active' => CoachPill(text: l10n.coachStatusActive, color: c.accent),
      'abandoned' => CoachPill(text: l10n.coachStatusAbandoned, color: c.fg3),
      'finished' => item.total == null
          ? CoachPill(text: l10n.coachNoScore, color: c.fg3)
          : Text('${coachScoreText(item.total!)} · ${item.grade ?? ''}', style: context.textTheme.titleSmall),
      _ => CoachPill(text: coachSessionStatus(l10n, item.status), color: c.fg3),
    };
    final title = scenario?.title(l10n.isArabic) ?? (item.titleAr.isEmpty ? item.scenarioKey : item.titleAr);
    return ListTile(
      contentPadding: EdgeInsets.zero,
      dense: true,
      onTap: () => context.pushCoachSession(item.id),
      title: CoachServerText(title, style: context.textTheme.bodyMedium),
      subtitle: Text(
        [
          coachLocalDateTime(context, item.createdAt),
          if (item.returnPct != null) coachSignedPct(item.returnPct!),
        ].join(' · '),
        style: context.textTheme.bodySmall,
      ),
      trailing: trailing,
    );
  }
}
