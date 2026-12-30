import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/data/clock.dart';
import '../../../core/theme/theme_context.dart';
import '../../../core/widgets/feedback_states.dart';
import '../../../core/widgets/not_advice_notice.dart';
import '../../../core/widgets/page_header.dart';
import '../../../l10n/app_localizations.dart';
import '../view_models/signal_detector_view_model.dart';
import '../widgets/signal_detector_labels.dart';
import '../widgets/signal_result_parts.dart';

/// نتيجة فحص توصية (من فحوص الجلسة بالذاكرة؛ ولا طلب). الترتيب متل الويب:
/// الدرجة والحكم ← المخاطرة مقابل العائد ← علامات التحذير ← الشرح ← ما قُرئ من
/// الرسالة ← طريقة القراءة والسعر ← تنبيه الخادم + "مش نصيحة".
class SignalCheckResultScreen extends ConsumerWidget {
  const SignalCheckResultScreen({super.key, required this.checkId});

  final String checkId;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = AppLocalizations.of(context)!;
    final gutter = AppSpacing.gutter(context);
    final entry = ref.watch(signalDetectorViewModelProvider.select((s) => s.byId(checkId)));
    final now = ref.watch(clockProvider).valueOrNull ?? DateTime.now();

    final Widget body;
    if (entry == null) {
      body = Center(
        child: SingleChildScrollView(
          child: EmptyState(
            illustrated: true,
            icon: Icons.search_off_rounded,
            title: l10n.sdNotFoundTitle,
            message: l10n.sdNotFoundBody,
            actionLabel: l10n.sdToolTitle,
            onAction: () => Navigator.of(context).maybePop(),
          ),
        ),
      );
    } else {
      final r = entry.result;
      final sections = <Widget>[
        SignalScoreCard(result: r),
        SignalRiskRewardCard(metrics: r.metrics),
        SignalFlagsCard(result: r),
        SignalExplanationCard(text: r.explanation.of(languageOf(context))),
        SignalLevelsCard(extraction: r.extraction),
        SignalMethodNote(meta: r.meta, now: now),
        SignalDisclaimer(serverText: r.disclaimer),
        const NotAdviceNotice(),
      ];
      body = ListView(
        padding: EdgeInsets.fromLTRB(gutter, AppSpacing.xs, gutter, AppSpacing.xxl),
        children: [
          for (final (i, section) in sections.indexed) ...[
            if (i > 0) SizedBox(height: i >= 5 ? AppSpacing.sm : AppSpacing.md),
            section,
          ],
        ],
      );
    }

    return Scaffold(
      body: SafeArea(
        bottom: false,
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Padding(
              padding: EdgeInsetsDirectional.fromSTEB(gutter - AppSpacing.sm, AppSpacing.xs, gutter, AppSpacing.xs),
              child: Row(
                children: [
                  const PageBackButton(),
                  const SizedBox(width: AppSpacing.xxs),
                  Expanded(
                    child: Semantics(
                      header: true,
                      child: Text(l10n.sdResultTitle, style: context.textTheme.titleLarge),
                    ),
                  ),
                ],
              ),
            ),
            Expanded(child: body),
          ],
        ),
      ),
    );
  }
}
