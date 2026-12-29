import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/theme/theme_context.dart';
import '../../../core/widgets/app_card.dart';
import '../../../core/widgets/feedback_states.dart';
import '../../../core/widgets/page_header.dart';
import '../../../l10n/app_localizations.dart';
import '../view_models/trader_report_view_models.dart';
import '../widgets/trader_report_view.dart';

/// تقرير محفوظ (من "صفقاتي"، أو مباشرة بعد التحليل: [fresh] = سطر "انحفظ")
class TraderReportScreen extends ConsumerWidget {
  const TraderReportScreen({super.key, required this.reportId, this.fresh = false});

  final String reportId;
  final bool fresh;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = AppLocalizations.of(context)!;
    final saved = ref.watch(savedReportProvider(reportId));
    return Scaffold(
      body: SafeArea(
        bottom: false,
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            PageHeader(title: l10n.trReportTitle, back: const PageBackButton(), icon: Icons.fact_check_outlined),
            Expanded(
              child: saved.when(
                loading: () => Padding(
                  padding: EdgeInsets.symmetric(horizontal: AppSpacing.gutter(context)),
                  child: const LoadingRegion(
                    child: Column(children: [
                      Skeleton(height: AppSpacing.huge * 3),
                      SizedBox(height: AppSpacing.md),
                      Skeleton(height: AppSpacing.huge * 2),
                    ]),
                  ),
                ),
                error: (_, __) => ErrorState(message: l10n.trListError, onRetry: () => ref.invalidate(savedReportProvider(reportId))),
                data: (value) => value == null
                    ? EmptyState(icon: Icons.search_off_rounded, title: l10n.trReportMissingTitle, message: l10n.trReportMissingBody)
                    : TraderReportView(
                        report: value.report,
                        header: fresh
                            ? Semantics(
                                liveRegion: true,
                                child: AppCard(
                                  color: context.colors.accentSoft,
                                  child: Row(
                                    children: [
                                      ExcludeSemantics(child: Icon(Icons.check_circle_outline_rounded, size: AppSizes.iconMd, color: context.colors.accent)),
                                      const SizedBox(width: AppSpacing.sm),
                                      Expanded(child: Text(l10n.trSavedNotice, style: context.textTheme.bodyMedium)),
                                    ],
                                  ),
                                ),
                              )
                            : null,
                      ),
              ),
            ),
          ],
        ),
      ),
    );
  }
}
