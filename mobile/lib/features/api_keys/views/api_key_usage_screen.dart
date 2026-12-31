import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/network/api_exception.dart';
import '../../../core/theme/theme_context.dart';
import '../../../core/widgets/app_card.dart';
import '../../../core/widgets/feedback_states.dart';
import '../../../core/widgets/page_header.dart';
import '../../../l10n/app_localizations.dart';
import '../../calendar/widgets/calendar_labels.dart';
import '../models/api_key_models.dart';
import '../view_models/api_keys_view_models.dart';
import '../widgets/api_key_text.dart';

/// Prompt 22: استخدام مفتاح (`GET /me/api-keys/{id}/usage`): المجموع، ثم يوم
/// بيوم (UTC، الأحدث فوق): الطلبات المقبولة والمرفوضة بـ 429.
class ApiKeyUsageScreen extends ConsumerWidget {
  const ApiKeyUsageScreen({super.key, required this.keyId});

  final String keyId;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = AppLocalizations.of(context)!;
    final gutter = AppSpacing.gutter(context);
    final usage = ref.watch(apiKeyUsageProvider(keyId));
    final name = ref.watch(apiKeyByIdProvider(keyId))?.name;

    final Widget content;
    if (usage.hasError && !usage.isLoading) {
      final e = usage.error!;
      content = (e is ApiException && e.isOffline)
          ? EmptyState(
              icon: Icons.cloud_off_outlined,
              title: l10n.offlineBannerTitle,
              message: l10n.apiKeyNeedsConnection,
              actionLabel: l10n.tryAgain,
              onAction: () => ref.invalidate(apiKeyUsageProvider(keyId)),
            )
          : ErrorState(
              message: (e is ApiException && e.kind != ApiErrorKind.server && e.kind != ApiErrorKind.unknown)
                  ? apiKeyErrorText(l10n, e)
                  : l10n.apiKeyUsageError,
              onRetry: e is ApiException && e.kind == ApiErrorKind.notFound ? null : () => ref.invalidate(apiKeyUsageProvider(keyId)),
            );
    } else if (usage.valueOrNull case final days?) {
      content = _UsageBody(days: days);
    } else {
      content = const LoadingRegion(child: Skeleton(height: AppSpacing.huge * 4, radius: AppRadii.card));
    }

    return Scaffold(
      body: SafeArea(
        bottom: false,
        child: ListView(
          padding: const EdgeInsets.only(bottom: AppSpacing.xxl),
          children: [
            PageHeader(title: name ?? l10n.apiKeyUsageTitle, back: const PageBackButton(), icon: Icons.bar_chart_rounded),
            Padding(
              padding: EdgeInsets.symmetric(horizontal: gutter),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  Text(l10n.apiKeyUsageIntro, style: context.textTheme.bodyMedium),
                  const SizedBox(height: AppSpacing.md),
                  content,
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }
}

class _UsageBody extends StatelessWidget {
  const _UsageBody({required this.days});

  final List<ApiKeyUsageDay> days;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final c = context.colors;
    final text = context.textTheme;
    final requests = days.fold<int>(0, (sum, d) => sum + d.requests);
    final rejected = days.fold<int>(0, (sum, d) => sum + d.rejected);
    final loc = MaterialLocalizations.of(context);
    // يوم UTC = تاريخ بلا وقت (ما بيتحوّل لتوقيت الجهاز، وإلا بيزيح يوم)
    String day(DateTime d) => westernDigits(loc.formatMediumDate(d));

    Widget total(String label, int value, Color color) => Expanded(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(label, style: text.bodySmall),
              const SizedBox(height: AppSpacing.xxs),
              Text('$value', style: context.type.numLarge.copyWith(color: color)),
            ],
          ),
        );

    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        AppCard(
          child: Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              total(l10n.apiKeyUsageRequests, requests, c.fg),
              const SizedBox(width: AppSpacing.md),
              total(l10n.apiKeyUsageRejected, rejected, rejected > 0 ? c.danger : c.fg),
            ],
          ),
        ),
        const SizedBox(height: AppSpacing.md),
        if (requests == 0 && rejected == 0)
          Text(l10n.apiKeyUsageEmpty, style: text.bodyMedium!.copyWith(color: c.fg2))
        else
          AppCard(
            padding: const EdgeInsets.symmetric(horizontal: AppSpacing.md, vertical: AppSpacing.xs),
            child: Column(
              children: [
                // رؤوس الأعمدة (القارئ الصوتي بيسمع كل يوم بجملة كاملة)
                ExcludeSemantics(
                  child: Padding(
                    padding: const EdgeInsets.only(top: AppSpacing.xs),
                    child: Row(
                      children: [
                        const Spacer(flex: 2),
                        Expanded(child: Text(l10n.apiKeyUsageRequests, style: text.labelSmall, textAlign: TextAlign.end)),
                        const SizedBox(width: AppSpacing.sm),
                        Expanded(child: Text(l10n.apiKeyUsageRejectedShort, style: text.labelSmall, textAlign: TextAlign.end)),
                      ],
                    ),
                  ),
                ),
                for (final (i, d) in days.reversed.indexed) ...[
                  if (i > 0) Divider(height: AppSpacing.md, color: c.hairline),
                  Semantics(
                    container: true,
                    label: l10n.apiKeyUsageDay(day(d.date), '${d.requests}', '${d.rejected}'),
                    excludeSemantics: true,
                    child: ConstrainedBox(
                      constraints: const BoxConstraints(minHeight: AppSizes.minTap),
                      child: Row(
                        children: [
                          Expanded(flex: 2, child: Text(day(d.date), style: text.bodyMedium)),
                          Expanded(child: Text('${d.requests}', style: context.type.num, textAlign: TextAlign.end)),
                          const SizedBox(width: AppSpacing.sm),
                          Expanded(
                            child: Text(
                              '${d.rejected}',
                              style: context.type.num.copyWith(color: d.rejected > 0 ? c.danger : c.fg3),
                              textAlign: TextAlign.end,
                            ),
                          ),
                        ],
                      ),
                    ),
                  ),
                ],
              ],
            ),
          ),
      ],
    );
  }
}
