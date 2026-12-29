import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/theme/theme_context.dart';
import '../../../core/widgets/app_button.dart';
import '../../../core/widgets/app_card.dart';
import '../data/apex_repository.dart';
import '../models/apex_models.dart';

/// Strategy Audit & GOLD APEX v5.06 Benchmark card rendered on completed backtests.
class BacktestAuditCard extends ConsumerStatefulWidget {
  const BacktestAuditCard({super.key, required this.backtestId});

  final String backtestId;

  @override
  ConsumerState<BacktestAuditCard> createState() => _BacktestAuditCardState();
}

class _BacktestAuditCardState extends ConsumerState<BacktestAuditCard> {
  BacktestAuditResult? _audit;
  bool _loading = false;
  String? _error;

  Future<void> _runAudit() async {
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final result = await ref.read(apexRepositoryProvider).auditBacktest(widget.backtestId);
      if (mounted) setState(() => _audit = result);
    } catch (e) {
      if (mounted) setState(() => _error = '$e');
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final ar = Localizations.localeOf(context).languageCode == 'ar';
    final c = context.colors;
    final text = context.textTheme;
    final audit = _audit;

    return AppCard(
      highlight: audit != null,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Icon(Icons.verified_outlined, size: AppSizes.iconMd, color: c.accent),
              const SizedBox(width: AppSpacing.xs),
              Expanded(
                child: Text(
                  ar ? 'تدقيق مؤسسي ومقارنة مع GOLD APEX' : 'Institutional Audit vs GOLD APEX',
                  style: text.titleSmall,
                ),
              ),
              if (audit != null) _VerdictBadge(verdict: audit.verdict, arabic: ar),
            ],
          ),
          const SizedBox(height: AppSpacing.xs),
          Text(
            ar
                ? 'فحص خطر فرط التخصيص (Overfitting)، اختبار إجهاد سبريد FxPro 40 نقطة، ومقارنة الأداء مع GOLD APEX v5.06.'
                : 'Checks overfitting risk, FxPro 40pt stress erosion, and benchmarks against GOLD APEX v5.06.',
            style: text.bodySmall,
          ),
          if (_error != null) ...[
            const SizedBox(height: AppSpacing.xs),
            Text(_error!, style: text.bodySmall!.copyWith(color: c.danger)),
          ],
          if (audit == null) ...[
            const SizedBox(height: AppSpacing.sm),
            AppButton(
              label: ar ? 'تشغيل التدقيق المؤسسي' : 'Run Institutional Audit',
              icon: Icons.analytics_outlined,
              loading: _loading,
              compact: true,
              onPressed: _runAudit,
            ),
          ] else ...[
            const SizedBox(height: AppSpacing.sm),
            Wrap(
              spacing: AppSpacing.sm,
              runSpacing: AppSpacing.xs,
              children: [
                _MetricPill(
                  label: ar ? 'خطر Overfitting' : 'Overfit Risk',
                  value: '${audit.overfittingRiskScore}/100',
                  color: audit.overfittingRiskScore >= 65
                      ? c.danger
                      : (audit.overfittingRiskScore >= 40 ? c.warning : c.up),
                ),
                _MetricPill(
                  label: 'Stress PF (40pt)',
                  value: audit.stressProfitFactor.toStringAsFixed(2),
                  color: audit.survivesStress ? c.up : c.danger,
                ),
                _MetricPill(
                  label: ar ? 'تآكل التكلفة' : 'Cost Erosion',
                  value: '${audit.costErosionPct.toStringAsFixed(1)}%',
                  color: audit.costErosionPct <= 25 ? c.up : c.warning,
                ),
                _MetricPill(
                  label: 'APEX v5.06 Ref',
                  value: 'PF ${audit.benchmarkApexPf.toStringAsFixed(2)} · SR ${audit.benchmarkApexSharpe.toStringAsFixed(2)}',
                  color: c.accent,
                ),
              ],
            ),
            const SizedBox(height: AppSpacing.sm),
            Text(audit.summary(arabic: ar), style: text.bodyMedium),
            if (audit.flags(arabic: ar).isNotEmpty) ...[
              const SizedBox(height: AppSpacing.xs),
              for (final flag in audit.flags(arabic: ar))
                Padding(
                  padding: const EdgeInsets.only(top: AppSpacing.xxs),
                  child: Row(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text('• ', style: text.bodySmall!.copyWith(color: c.accent)),
                      Expanded(child: Text(flag, style: text.bodySmall)),
                    ],
                  ),
                ),
            ],
            const SizedBox(height: AppSpacing.sm),
            AppButton.ghost(
              label: ar ? 'إعادة التدقيق' : 'Re-run Audit',
              compact: true,
              loading: _loading,
              onPressed: _runAudit,
            ),
          ],
        ],
      ),
    );
  }
}

class _VerdictBadge extends StatelessWidget {
  const _VerdictBadge({required this.verdict, required this.arabic});

  final String verdict;
  final bool arabic;

  @override
  Widget build(BuildContext context) {
    final c = context.colors;
    final (bg, fg, label) = switch (verdict.toLowerCase()) {
      'robust' => (c.upSoft, c.up, arabic ? 'متين' : 'Robust'),
      'high_risk' => (c.dangerSoft, c.danger, arabic ? 'خطر مرتفع' : 'High Risk'),
      _ => (c.warningSoft, c.warning, arabic ? 'متوسط' : 'Moderate'),
    };
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: AppSpacing.xs, vertical: AppSpacing.xxs),
      decoration: BoxDecoration(color: bg, borderRadius: AppRadii.badge),
      child: Text(label, style: context.textTheme.labelSmall!.copyWith(color: fg)),
    );
  }
}

class _MetricPill extends StatelessWidget {
  const _MetricPill({required this.label, required this.value, required this.color});

  final String label;
  final String value;
  final Color color;

  @override
  Widget build(BuildContext context) {
    final c = context.colors;
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: AppSpacing.xs, vertical: AppSpacing.xxs),
      decoration: BoxDecoration(
        color: c.inset,
        borderRadius: AppRadii.badge,
        border: Border.all(color: c.hairline),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        mainAxisSize: MainAxisSize.min,
        children: [
          Text(label, style: context.textTheme.labelSmall),
          Text(value, style: context.type.numSmall.copyWith(color: color)),
        ],
      ),
    );
  }
}
