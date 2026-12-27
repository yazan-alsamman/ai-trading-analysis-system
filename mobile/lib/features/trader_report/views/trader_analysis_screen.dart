import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../app/router/app_navigator.dart';
import '../../../core/theme/theme_context.dart';
import '../../../core/widgets/app_button.dart';
import '../../../core/widgets/app_card.dart';
import '../../../core/widgets/feedback_states.dart';
import '../../../core/widgets/not_advice_notice.dart';
import '../../../core/widgets/page_header.dart';
import '../../../l10n/app_localizations.dart';
import '../models/trader_report_failure.dart';
import '../view_models/trader_report_view_models.dart';
import '../widgets/trader_labels.dart';

/// رفع → تحليل (حتى دقيقة) → حفظ → التقرير (بدل هالشاشة). Cancel / رجوع =
/// الطلب بينقطع ولا شي بينحفظ. خطأ = رسالته + "حاول مجددًا" لما في معنى،
/// أو "اختر ملفًا آخر" (بيرجع لـ "صفقاتي" وبيفتح الاختيار).
class TraderAnalysisScreen extends ConsumerStatefulWidget {
  const TraderAnalysisScreen({super.key});

  @override
  ConsumerState<TraderAnalysisScreen> createState() => _TraderAnalysisScreenState();
}

class _TraderAnalysisScreenState extends ConsumerState<TraderAnalysisScreen> {
  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (mounted) ref.read(traderAnalysisProvider.notifier).startPending();
    });
  }

  void _cancel() {
    ref.read(traderAnalysisProvider.notifier).cancel();
    Navigator.of(context).maybePop();
  }

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final gutter = AppSpacing.gutter(context);
    final state = ref.watch(traderAnalysisProvider);
    ref.listen<AnalysisState>(traderAnalysisProvider, (_, next) {
      if (next is AnalysisDone) {
        ref.invalidate(savedReportsProvider);
        context.replaceTraderReport(next.savedId, fresh: true);
      }
    });
    final busy = state is AnalysisUploading || state is AnalysisRunning || state is AnalysisDone;

    return PopScope(
      // رجوع وهو شغّال = نفس Cancel
      onPopInvokedWithResult: (didPop, _) {
        if (didPop && busy) ref.read(traderAnalysisProvider.notifier).cancel();
      },
      child: Scaffold(
        body: SafeArea(
          bottom: false,
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              PageHeader(title: l10n.trAnalysingTitle, back: const PageBackButton(), icon: Icons.fact_check_outlined),
              Expanded(
                child: ListView(
                  padding: EdgeInsets.fromLTRB(gutter, AppSpacing.md, gutter, AppSpacing.xxl),
                  children: [
                    switch (state) {
                      AnalysisIdle() => EmptyState(
                          icon: Icons.upload_file_rounded,
                          title: l10n.trNoFileTitle,
                          actionLabel: l10n.trPickAnother,
                          onAction: () => Navigator.of(context).pop(true),
                        ),
                      AnalysisUploading() || AnalysisRunning() || AnalysisDone() => _Progress(
                          analysing: state is! AnalysisUploading,
                          onCancel: state is AnalysisDone ? null : _cancel,
                        ),
                      AnalysisFailed(:final failure) => _Failure(failure: failure),
                      AnalysisSaveFailed() => ErrorState(title: l10n.trErrTitle, message: l10n.trSaveFailed),
                    },
                    const SizedBox(height: AppSpacing.xl),
                    const NotAdviceNotice(),
                  ],
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

class _Progress extends StatelessWidget {
  const _Progress({required this.analysing, required this.onCancel});

  final bool analysing;
  final VoidCallback? onCancel;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final c = context.colors;
    Widget step(String text, {required bool done, required bool active}) => Padding(
          padding: const EdgeInsets.only(bottom: AppSpacing.sm),
          child: Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              ExcludeSemantics(
                child: Icon(
                  done ? Icons.check_circle_rounded : (active ? Icons.radio_button_checked_rounded : Icons.radio_button_unchecked_rounded),
                  size: AppSizes.iconMd,
                  color: done || active ? c.accent : c.fg3,
                ),
              ),
              const SizedBox(width: AppSpacing.sm),
              Expanded(
                child: Text(
                  text,
                  style: context.textTheme.bodyMedium!.copyWith(color: active ? c.fg : c.fg2),
                ),
              ),
            ],
          ),
        );
    return AppCard(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          // live region: الخطوة الحالية بتنقرأ لما تتغيّر
          Semantics(
            liveRegion: true,
            container: true,
            label: analysing ? l10n.trStepAnalysing : l10n.trStepUploading,
            excludeSemantics: true,
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                step(l10n.trStepUploading, done: analysing, active: !analysing),
                step(l10n.trStepAnalysing, done: false, active: analysing),
              ],
            ),
          ),
          const SizedBox(height: AppSpacing.xs),
          ExcludeSemantics(
            child: context.reduceMotion
                ? LinearProgressIndicator(value: analysing ? 0.66 : 0.33, color: c.accent, backgroundColor: c.inset, borderRadius: AppRadii.pillAll)
                : LinearProgressIndicator(color: c.accent, backgroundColor: c.inset, borderRadius: AppRadii.pillAll),
          ),
          const SizedBox(height: AppSpacing.md),
          Text(l10n.trAnalysingNote, style: context.textTheme.bodySmall),
          const SizedBox(height: AppSpacing.md),
          AppButton.secondary(label: l10n.cancel, icon: Icons.close_rounded, expand: true, onPressed: onCancel),
        ],
      ),
    );
  }
}

class _Failure extends ConsumerWidget {
  const _Failure({required this.failure});

  final TraderReportFailure failure;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = AppLocalizations.of(context)!;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        ErrorState(
          title: failureTitle(l10n, failure),
          message: failureMessage(l10n, failure),
          onRetry: failure.canRetry ? () => ref.read(traderAnalysisProvider.notifier).retry() : null,
        ),
        if (failure.needsAnotherFile)
          AppButton.secondary(
            label: l10n.trPickAnother,
            icon: Icons.upload_file_rounded,
            expand: true,
            onPressed: () => Navigator.of(context).pop(true),
          ),
        const SizedBox(height: AppSpacing.xs),
        AppButton.ghost(label: l10n.trBackToList, expand: true, onPressed: () => Navigator.of(context).pop()),
      ],
    );
  }
}
