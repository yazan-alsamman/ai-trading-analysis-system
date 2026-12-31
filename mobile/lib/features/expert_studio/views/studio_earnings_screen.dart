import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/format/formatters.dart';
import '../../../core/format/unit_text.dart';
import '../../../core/theme/theme_context.dart';
import '../../../core/widgets/app_card.dart';
import '../../../core/widgets/feedback_states.dart';
import '../../../core/widgets/page_header.dart';
import '../../../core/widgets/stat_tiles.dart';
import '../../../l10n/app_localizations.dart';
import '../../calendar/widgets/calendar_labels.dart';
import '../../community/widgets/plan_card.dart';
import '../models/studio_models.dart';
import '../view_models/studio_view_models.dart';
import '../widgets/studio_widgets.dart';

// ═══════════════════════════════════════════════════════════
// MOBILE-EXPERT-STUDIO: «الأرباح» (`GET /me/earnings`، §7) - ملخّص بس
// ═══════════════════════════════════════════════════════════
//
// فوق: «مدفوعات تجريبية» دايمًا (ولا مرة مال حقيقي). 3 أرقام (الإيراد الشهري
// المتكرر، المشتركون الفعّالون، انتهت خلال 30 يوم)، رسوم المنصة، حسب الشهر،
// أحدث الفواتير (اسم المشترك المعروض بس).

String _money(AppLocalizations l10n, double amount, String currency) =>
    UnitText(l10n).moneyFormatted(planNumber(amount), currency);

/// "2026-10" → "Oct 2026" / "أكتوبر 2026" بأرقام غربية
String _monthLabel(BuildContext context, String month) {
  final parts = month.split('-');
  final year = int.tryParse(parts.first);
  final m = parts.length > 1 ? int.tryParse(parts[1]) : null;
  if (year == null || m == null || m < 1 || m > 12) return month;
  return westernDigits(MaterialLocalizations.of(context).formatMonthYear(DateTime(year, m)));
}

String _invoiceStatus(AppLocalizations l10n, String status) => switch (status) {
      'paid' => l10n.studioInvoicePaid,
      'refunded' => l10n.studioInvoiceRefunded,
      'failed' || 'uncollectible' => l10n.studioInvoiceFailed,
      'open' || 'pending' || 'draft' => l10n.studioInvoicePending,
      _ => status,
    };

class StudioEarningsScreen extends ConsumerWidget {
  const StudioEarningsScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = AppLocalizations.of(context)!;
    final gutter = AppSpacing.gutter(context);
    final earnings = ref.watch(studioEarningsProvider);

    final List<Widget> body = earnings.when(
      skipLoadingOnRefresh: true,
      loading: () => const [LoadingRegion(child: Skeleton(height: AppSizes.buttonHeight * 3, radius: AppRadii.card))],
      error: (e, _) => [StudioLoadProblem(error: e, onRetry: () => ref.invalidate(studioEarningsProvider))],
      data: (data) => _content(context, data),
    );

    return Scaffold(
      body: SafeArea(
        bottom: false,
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            PageHeader(title: l10n.studioEarnings, back: const PageBackButton()),
            Expanded(
              child: RefreshIndicator(
                color: context.colors.accent,
                onRefresh: () => ref.refresh(studioEarningsProvider.future).then<void>((_) {}, onError: (Object _) {}),
                child: ListView(
                  physics: const AlwaysScrollableScrollPhysics(),
                  padding: EdgeInsets.fromLTRB(gutter, AppSpacing.xs, gutter, AppSpacing.xxl),
                  children: [
                    const StudioDemoNotice(),
                    const SizedBox(height: AppSpacing.md),
                    ...body,
                  ],
                ),
              ),
            ),
          ],
        ),
      ),
    );
  }

  List<Widget> _content(BuildContext context, ExpertEarnings data) {
    final l10n = AppLocalizations.of(context)!;
    final text = context.textTheme;
    final c = context.colors;
    final churn = data.churn30dPct == null ? '—' : Formatters.plainPercent(data.churn30dPct!);
    final mrr = _money(l10n, data.mrr, data.currency);
    final nothing = data.months.isEmpty && data.recentInvoices.isEmpty && data.activeSubscribers == 0;

    return [
      StatTiles(
        tiles: [
          StatTileData(
            icon: Icons.autorenew_rounded,
            value: mrr,
            label: l10n.studioMrr,
            spoken: '${l10n.studioMrr}: $mrr. ${l10n.studioDemoBadge}',
          ),
          StatTileData(
            icon: Icons.group_outlined,
            value: '${data.activeSubscribers}',
            label: l10n.studioActiveSubscribers,
            spoken: '${l10n.studioActiveSubscribers}: ${data.activeSubscribers}',
          ),
          StatTileData(
            icon: Icons.trending_down_rounded,
            value: l10n.studioChurnValue(churn, '${data.ended30d}'),
            label: l10n.studioChurn,
            spoken: '${l10n.studioChurn}: ${l10n.studioChurnValue(churn, '${data.ended30d}')}',
          ),
        ],
      ),
      const SizedBox(height: AppSpacing.sm),
      Text(l10n.studioPlatformFee(Formatters.plainPercent(data.platformFeePct)), style: text.bodySmall),
      if (nothing) ...[
        const SizedBox(height: AppSpacing.lg),
        EmptyState(icon: Icons.receipt_long_outlined, title: l10n.studioNoEarnings, message: l10n.studioNoEarningsBody),
      ],
      if (data.months.isNotEmpty) ...[
        const SizedBox(height: AppSpacing.xl),
        Semantics(header: true, child: Text(l10n.studioMonths, style: text.titleMedium)),
        const SizedBox(height: AppSpacing.xs),
        for (final (i, m) in data.months.reversed.indexed) ...[
          if (i > 0) const SizedBox(height: AppSpacing.xs),
          AppCard(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(_monthLabel(context, m.month), style: text.titleSmall!.copyWith(color: c.fg)),
                const SizedBox(height: AppSpacing.xxs),
                Text(
                  l10n.studioMonthLine(_money(l10n, m.gross, data.currency), _money(l10n, m.net, data.currency), '${m.invoices}'),
                  style: text.bodyMedium,
                ),
                if (m.refunded > 0)
                  Text('${l10n.studioInvoiceRefunded}: ${_money(l10n, m.refunded, data.currency)}', style: text.bodySmall),
              ],
            ),
          ),
        ],
      ],
      if (data.recentInvoices.isNotEmpty) ...[
        const SizedBox(height: AppSpacing.xl),
        Semantics(header: true, child: Text(l10n.studioRecentInvoices, style: text.titleMedium)),
        const SizedBox(height: AppSpacing.xs),
        for (final (i, inv) in data.recentInvoices.indexed) ...[
          if (i > 0) const SizedBox(height: AppSpacing.xs),
          AppCard(
            child: Row(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(inv.subscriber.isEmpty ? inv.number : inv.subscriber, style: text.titleSmall!.copyWith(color: c.fg)),
                      if (inv.plan.isNotEmpty) Text(inv.plan, style: text.bodySmall),
                      Text(
                        westernDigits(MaterialLocalizations.of(context).formatShortDate((inv.paidAt ?? inv.createdAt).toLocal())),
                        style: context.type.numSmall,
                      ),
                    ],
                  ),
                ),
                const SizedBox(width: AppSpacing.xs),
                Column(
                  crossAxisAlignment: CrossAxisAlignment.end,
                  children: [
                    Text(_money(l10n, inv.amount, inv.currency), style: text.bodyMedium!.copyWith(color: c.fg)),
                    Text(_invoiceStatus(l10n, inv.status), style: text.labelMedium),
                  ],
                ),
              ],
            ),
          ),
        ],
      ],
    ];
  }
}
