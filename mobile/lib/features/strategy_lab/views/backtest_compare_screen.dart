import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/network/api_exception.dart';
import '../../../core/theme/theme_context.dart';
import '../../../core/widgets/feedback_states.dart';
import '../../../core/widgets/not_advice_notice.dart';
import '../../../core/widgets/page_header.dart';
import '../../../l10n/app_localizations.dart';
import '../view_models/strategy_lab_providers.dart';
import '../widgets/backtest_compare_widgets.dart';

/// MOBILE-14: «مقارنة الاختبارات» (من وضع المقارنة بالمختبر): رسم رأس المال
/// المطبّع (100 بالبداية) + جدول الأرقام بالأحسن بكل صف. القيم من الخادم بس.
class BacktestCompareScreen extends ConsumerWidget {
  const BacktestCompareScreen({super.key, required this.ids});

  /// بترتيب الاختيار (2–6)
  final List<String> ids;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = AppLocalizations.of(context)!;
    final c = context.colors;
    final gutter = AppSpacing.gutter(context);
    final key = ids.join(',');
    final state = ref.watch(backtestCompareProvider(key));

    final List<Widget> body = state.when(
      skipLoadingOnRefresh: false,
      loading: () => [
        const LoadingRegion(
          child: Column(
            children: [
              Skeleton(height: AppSpacing.huge * 5, radius: AppRadii.card),
              SizedBox(height: AppSpacing.md),
              Skeleton(height: AppSpacing.huge * 4, radius: AppRadii.card),
            ],
          ),
        ),
      ],
      error: (error, _) => [
        if (error is ApiException && error.isOffline)
          EmptyState(
            icon: Icons.cloud_off_rounded,
            title: l10n.subsOfflineTitle,
            message: l10n.labOffline,
            actionLabel: l10n.tryAgain,
            onAction: () => ref.invalidate(backtestCompareProvider(key)),
          )
        else
          ErrorState(
            message: compareErrorText(l10n, error),
            // 403 / 404 / 422 = إعادة نفس الطلب ما بتفيد
            onRetry: switch (error) {
              ApiException(statusCode: 403 || 404 || 409 || 422) => null,
              _ => () => ref.invalidate(backtestCompareProvider(key)),
            },
          ),
      ],
      data: (runs) => [
        CompareEquityChart(runs: runs),
        const SizedBox(height: AppSpacing.md),
        CompareMetricsTable(runs: runs),
        const SizedBox(height: AppSpacing.xs),
        Text(l10n.labCompareBestNote, style: context.textTheme.bodySmall!.copyWith(color: c.fg2)),
      ],
    );

    return Scaffold(
      body: SafeArea(
        bottom: false,
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            PageHeader(title: l10n.labCompareTitle, back: const PageBackButton(), icon: Icons.compare_arrows_rounded),
            Expanded(
              child: ListView(
                padding: EdgeInsetsDirectional.only(start: gutter, end: gutter, top: AppSpacing.md, bottom: AppSpacing.xxl),
                children: [
                  ...body,
                  const SizedBox(height: AppSpacing.lg),
                  const NotAdviceNotice(),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }
}
