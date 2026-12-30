import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../app/router/app_navigator.dart';
import '../../../core/format/simple_markdown.dart';
import '../../../core/format/text_direction.dart';
import '../../../core/theme/theme_context.dart';
import '../../../core/widgets/app_button.dart';
import '../../../core/widgets/app_card.dart';
import '../../../core/widgets/markdown_text.dart';
import '../../../l10n/app_localizations.dart';
import '../data/coach_models.dart';
import '../data/coach_repository.dart';
import '../data/coach_session_controller.dart';
import 'coach_format.dart';

/// نتيجة جلسة منتهية: الدرجة من 100 والتقدير، المحاور الأربعة، تقرير المدرّب
/// (ملخّص، نقاط قوة، أخطاء، تمارين)، وتفاصيل كل قاعدة. الدرجة من قواعد ثابتة،
/// والتقرير بيشرحها بس. C1: التقرير عربي من الخادم (ما في حقل لغة) فبيضل متل
/// ما إجا باتجاه كل فقرة (+ MarkdownText إذا فيه Markdown)؛ عناوين القواعد من
/// مفتاحها الثابت بلغة التطبيق؛ ولا لون up / down إلا للربح والخسارة.
class CoachReportView extends ConsumerStatefulWidget {
  const CoachReportView({super.key, required this.session});

  final CoachSession session;

  @override
  ConsumerState<CoachReportView> createState() => _CoachReportViewState();
}

/// Markdown من الخادم باتجاه كل فقرة؛ النص المنطوق بلا رموز وبيندمج بعقدة القسم
Widget _markdown(String text, TextStyle? style) {
  final plain = plainMarkdown(text);
  return Semantics(
    label: plain,
    textDirection: firstStrongDirection(plain),
    child: MarkdownText(text, style: style, selectable: false, semantics: false),
  );
}

class _CoachReportViewState extends ConsumerState<CoachReportView> {
  bool _restarting = false;
  bool _rewriting = false;

  /// "إعادة كتابة التقرير" (التقرير من القالب بس): الجلسة الجديدة بتوصل من
  /// [CoachSessionController]؛ لسّا قالب = النموذج ما ردّ (سطر هادي).
  Future<void> _rewrite() async {
    final l10n = AppLocalizations.of(context)!;
    final messenger = ScaffoldMessenger.of(context);
    final id = widget.session.id;
    setState(() => _rewriting = true);
    final error = await ref
        .read(coachSessionControllerProvider(id).notifier)
        .run((repo, id) => repo.regenerateReport(id));
    if (!mounted) return;
    setState(() => _rewriting = false);
    final report = ref.read(coachSessionControllerProvider(id)).valueOrNull?.session.report;
    final message = error != null
        ? coachReportErrorText(l10n, error)
        : (report != null && !report.fromModel)
            ? l10n.coachReportStillTemplate
            : null;
    if (message == null) return;
    messenger
      ..hideCurrentSnackBar()
      ..showSnackBar(SnackBar(content: Text(message)));
  }

  Future<void> _again() async {
    final l10n = AppLocalizations.of(context)!;
    setState(() => _restarting = true);
    try {
      final s = widget.session;
      final next = await ref.read(coachRepositoryProvider).start(s.scenario.key, s.step);
      ref.invalidate(coachSessionsProvider);
      if (mounted) context.replaceCoachSession(next.id);
    } catch (error) {
      if (mounted) ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(coachErrorText(l10n, error))));
    } finally {
      if (mounted) setState(() => _restarting = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final c = context.colors;
    final gutter = AppSpacing.gutter(context);
    final s = widget.session;
    final score = s.score;
    final report = s.report;

    // كل قسم عقدة وحدة لقارئ الشاشة
    Widget section(String title, List<Widget> children) => MergeSemantics(
          child: AppCard(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                Semantics(header: true, child: Text(title, style: context.textTheme.titleSmall)),
                const SizedBox(height: AppSpacing.xs),
                ...children,
              ],
            ),
          ),
        );
    // نص حر من الخادم: Markdown إذا فيه علامات، وإلا نص باتجاهه
    Widget free(String text, TextStyle? style) => plainMarkdown(text) != text ? _markdown(text, style) : CoachServerText(text, style: style);
    Widget bullet(String text, {Color? color}) => Padding(
          padding: const EdgeInsets.only(bottom: AppSpacing.xxs),
          child: Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Padding(
                padding: const EdgeInsets.only(top: 7),
                child: Icon(Icons.circle, size: 6, color: color ?? c.fg3),
              ),
              const SizedBox(width: AppSpacing.xs),
              Expanded(child: free(text, context.textTheme.bodyMedium)),
            ],
          ),
        );

    return ListView(
      padding: EdgeInsets.fromLTRB(gutter, 0, gutter, AppSpacing.xxl),
      children: [
        MergeSemantics(
          child: AppCard(
            highlight: true,
            // Wrap = نفس الصف بالحجم العادي، وبالخط الكبير العمود التاني بينزل تحت
            child: Wrap(
              alignment: WrapAlignment.spaceBetween,
              crossAxisAlignment: WrapCrossAlignment.center,
              spacing: AppSpacing.md,
              runSpacing: AppSpacing.xs,
              children: [
                Column(
                  mainAxisSize: MainAxisSize.min,
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(l10n.coachScore, style: context.textTheme.labelMedium!.copyWith(color: c.fg2)),
                    Semantics(
                      label: score?.total == null ? l10n.coachNoScore : l10n.coachScoreSpoken(coachScoreText(score!.total!)),
                      child: ExcludeSemantics(
                        child: Text(
                          score?.total == null ? '—' : coachScoreText(score!.total!),
                          style: context.textTheme.displaySmall!.copyWith(fontFamily: 'JetBrainsMono', color: c.accent),
                        ),
                      ),
                    ),
                    Text(l10n.coachOutOf100, style: context.textTheme.bodySmall),
                  ],
                ),
                Column(
                  mainAxisSize: MainAxisSize.min,
                  crossAxisAlignment: CrossAxisAlignment.end,
                  children: [
                    if (score?.grade != null) Text(score!.grade!, style: context.textTheme.headlineMedium!.copyWith(color: c.accent)),
                    Text(coachSignedPct(score?.returnPct ?? s.account.returnPct),
                        style: context.textTheme.titleSmall!.copyWith(color: coachPnlColor(c, score?.returnPct ?? s.account.returnPct))),
                    if (score?.totalR != null) Text(ltr('${score!.totalR! >= 0 ? '+' : '−'}${score.totalR!.abs().toStringAsFixed(1)}R'), style: context.textTheme.bodySmall),
                  ],
                ),
              ],
            ),
          ),
        ),
        if (score != null && score.total != null && score.cap != null && score.total! >= score.cap!) ...[
          const SizedBox(height: AppSpacing.sm),
          AppCard(color: c.dangerSoft, child: Text(l10n.coachCapped(coachScoreText(score.cap!)), style: context.textTheme.bodyMedium)),
        ],
        if (score != null && score.axes.isNotEmpty) ...[
          const SizedBox(height: AppSpacing.md),
          section(l10n.coachAxes, [
            for (final MapEntry(key: axis, value: (points, max)) in score.axes.entries)
              Padding(
                padding: const EdgeInsets.only(bottom: AppSpacing.sm),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.stretch,
                  children: [
                    Row(
                      children: [
                        Expanded(child: Text(coachAxis(l10n, axis), style: context.textTheme.bodyMedium)),
                        Text(ltr('${coachScoreText(points)} / ${coachScoreText(max)}'), style: context.textTheme.labelLarge),
                      ],
                    ),
                    const SizedBox(height: AppSpacing.xxs),
                    LinearProgressIndicator(
                      value: max <= 0 ? 0 : (points / max).clamp(0.0, 1.0),
                      minHeight: 6,
                      borderRadius: AppRadii.pillAll,
                      // مقياس نقاط مش اتجاه: لون العلامة (ولا up / down)
                      color: c.accent,
                      backgroundColor: c.inset,
                    ),
                  ],
                ),
              ),
          ]),
        ],
        if (report != null) ...[
          const SizedBox(height: AppSpacing.md),
          section(l10n.coachReport, [
            _markdown(report.summary, context.textTheme.bodyMedium),
            const SizedBox(height: AppSpacing.xxs),
            Text(
              [
                report.fromModel ? l10n.coachReportByModel : l10n.coachReportByTemplate,
                // وقت حقيقي من الخادم = توقيت الجهاز
                if (s.finishedAt != null) l10n.coachFinishedAt(coachLocalDateTime(context, s.finishedAt!)),
              ].join(' · '),
              style: context.textTheme.labelSmall!.copyWith(color: c.fg3),
            ),
            if (!report.fromModel) ...[
              const SizedBox(height: AppSpacing.sm),
              AppButton.secondary(
                label: l10n.coachReportRewrite,
                icon: Icons.auto_awesome_outlined,
                expand: true,
                loading: _rewriting,
                onPressed: _rewriting ? null : _rewrite,
              ),
            ],
          ]),
          if (report.strengths.isNotEmpty) ...[
            const SizedBox(height: AppSpacing.md),
            section(l10n.coachStrengths, [for (final t in report.strengths) bullet(t, color: c.accent)]),
          ],
          if (report.mistakes.isNotEmpty) ...[
            const SizedBox(height: AppSpacing.md),
            section(l10n.coachMistakes, [
              for (final (title, detail) in report.mistakes)
                Padding(
                  padding: const EdgeInsets.only(bottom: AppSpacing.sm),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      free(title, context.textTheme.titleSmall!.copyWith(color: c.fg)),
                      free(detail, context.textTheme.bodyMedium),
                    ],
                  ),
                ),
            ]),
          ],
          if (report.drills.isNotEmpty) ...[
            const SizedBox(height: AppSpacing.md),
            section(l10n.coachDrills, [for (final t in report.drills) bullet(t, color: c.accent)]),
          ],
        ],
        if (score != null && score.findings.isNotEmpty) ...[
          const SizedBox(height: AppSpacing.md),
          ExpansionTile(
            tilePadding: EdgeInsets.zero,
            title: Text(l10n.coachRules, style: context.textTheme.titleSmall),
            children: [
              for (final f in score.findings)
                ListTile(
                  contentPadding: EdgeInsets.zero,
                  dense: true,
                  title: CoachServerText(coachRuleTitle(l10n, f.key, f.titleAr)),
                  subtitle: CoachServerText(f.detailAr),
                  trailing: Text(ltr('${coachScoreText(f.points)}/${coachScoreText(f.max)}'), style: context.textTheme.labelLarge),
                ),
              for (final m in score.mistakes)
                ListTile(
                  contentPadding: EdgeInsets.zero,
                  dense: true,
                  leading: Icon(Icons.error_outline_rounded, color: c.warning, size: AppSizes.iconMd),
                  title: CoachServerText(m.detailAr),
                  subtitle: Text(coachScenarioTime(context, m.at)),
                ),
            ],
          ),
        ],
        const SizedBox(height: AppSpacing.md),
        Text(l10n.coachHindsight, style: context.textTheme.bodySmall),
        const SizedBox(height: AppSpacing.md),
        AppButton(label: l10n.coachTryAgain, icon: Icons.replay_rounded, loading: _restarting, onPressed: _again, expand: true),
      ],
    );
  }
}
