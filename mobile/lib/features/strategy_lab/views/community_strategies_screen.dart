import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../app/router/app_navigator.dart';
import '../../../core/network/api_error_text.dart';
import '../../../core/network/api_exception.dart';
import '../../../core/theme/theme_context.dart';
import '../../../core/widgets/app_button.dart';
import '../../../core/widgets/app_card.dart';
import '../../../core/widgets/feedback_states.dart';
import '../../../core/widgets/page_header.dart';
import '../../../l10n/app_localizations.dart';
import '../../../models/user_model.dart';
import '../../calendar/widgets/calendar_labels.dart';
import '../../community/widgets/author_role_badge.dart';
import '../models/custom_strategy_models.dart';
import '../view_models/community_strategies_providers.dart';
import '../view_models/custom_strategies_providers.dart';
import '../view_models/strategy_lab_providers.dart';
import '../widgets/custom_strategy_text.dart';
import '../widgets/strategy_lab_text.dart';

/// ملخّص قواعد استراتيجية عامة: جمل الباني، أو «مركّبة (N)»، أو null
String? publicStrategySummary(AppLocalizations l10n, PublicStrategy s, BuilderCatalog? catalog) {
  if (!s.isBuilder) return l10n.communityComposite('${s.memberCount}');
  final def = s.definition;
  if (def == null) return null;
  final sentences = definitionSentences(l10n, def, catalog: catalog);
  return sentences.isEmpty ? null : sentences.join(' · ');
}

/// نص فشل النسخ: الحد أولًا (400)، ثم بلا اتصال، 404، والباقي نص الخطأ العام
String communityCopyErrorText(AppLocalizations l10n, Object error) {
  if (customLimitFrom(error) != null || (error is ApiException && error.statusCode == 400)) {
    return l10n.communityLimitReached;
  }
  if (error is ApiException && error.isOffline) return l10n.communityCopyNeedsConnection;
  if (error is ApiException && error.kind == ApiErrorKind.notFound) return l10n.communityGone;
  return apiErrorText(l10n, error);
}

/// Prompt 15: «استراتيجيات المجتمع» (`GET /custom-strategies/public`): الأحدث
/// تعديلًا أولًا، صفحات تلقائية قرب الآخر، سحب للتحديث. كل صف: الاسم، الكاتب
/// + شارة الدور، ملخّص القواعد، «نسخ إلى استراتيجياتي».
class CommunityStrategiesScreen extends ConsumerWidget {
  const CommunityStrategiesScreen({super.key});

  static const int loadMoreThreshold = 5;

  Future<void> _refresh(BuildContext context, WidgetRef ref) async {
    try {
      await ref.read(communityStrategiesProvider.notifier).refresh();
    } catch (error) {
      if (!context.mounted) return;
      final l10n = AppLocalizations.of(context)!;
      ScaffoldMessenger.of(context)
        ..hideCurrentSnackBar()
        ..showSnackBar(SnackBar(content: Text(apiErrorText(l10n, error))));
    }
  }

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = AppLocalizations.of(context)!;
    final gutter = AppSpacing.gutter(context);
    final list = ref.watch(communityStrategiesProvider);
    final value = list.hasError ? null : list.valueOrNull;
    final vm = ref.read(communityStrategiesProvider.notifier);
    final padding = EdgeInsets.fromLTRB(gutter, AppSpacing.xs, gutter, AppSpacing.xxl);
    final intro = Padding(
      padding: const EdgeInsets.only(bottom: AppSpacing.md),
      child: Text(l10n.communityIntro, style: context.textTheme.bodyMedium),
    );

    Widget scroll(List<Widget> children) => ListView(
          physics: const AlwaysScrollableScrollPhysics(),
          padding: padding,
          children: children,
        );

    final Widget body;
    if (list.hasError) {
      body = scroll([
        _CommunityFailureView(error: list.error!, onRetry: () => ref.invalidate(communityStrategiesProvider)),
      ]);
    } else if (value == null) {
      body = scroll([
        intro,
        LoadingRegion(
          child: Column(children: [
            for (var i = 0; i < 3; i++) ...[
              if (i > 0) const SizedBox(height: AppSpacing.sm),
              const Skeleton(height: AppSpacing.huge * 2, radius: AppRadii.card),
            ],
          ]),
        ),
      ]);
    } else if (value.items.isEmpty) {
      body = scroll([
        EmptyState(
          illustrated: true,
          icon: Icons.groups_outlined,
          title: l10n.communityEmptyTitle,
          message: l10n.communityEmptyBody,
        ),
      ]);
    } else {
      final footer = value.hasMore || value.loadingMore || value.loadMoreFailed;
      final canAutoLoad = value.hasMore && !value.loadingMore && !value.loadMoreFailed;
      var requested = false;
      body = ListView.builder(
        physics: const AlwaysScrollableScrollPhysics(),
        padding: padding,
        itemCount: value.items.length + 1 + (footer ? 1 : 0),
        itemBuilder: (context, index) {
          if (index == 0) return intro;
          final i = index - 1;
          if (i < value.items.length) {
            if (canAutoLoad && !requested && i >= value.items.length - loadMoreThreshold) {
              requested = true;
              WidgetsBinding.instance.addPostFrameCallback((_) => vm.loadMore());
            }
            final s = value.items[i];
            return Padding(
              key: ValueKey<String>(s.id),
              padding: EdgeInsets.only(top: i == 0 ? 0 : AppSpacing.sm),
              child: CommunityStrategyCard(strategy: s),
            );
          }
          return Padding(
            padding: const EdgeInsets.only(top: AppSpacing.md),
            child: value.loadMoreFailed
                ? Column(
                    crossAxisAlignment: CrossAxisAlignment.stretch,
                    children: [
                      Semantics(
                        liveRegion: true,
                        child: Text(l10n.communityLoadMoreError,
                            style: context.textTheme.bodyMedium, textAlign: TextAlign.center),
                      ),
                      AppButton.ghost(
                          label: l10n.tryAgain, icon: Icons.refresh_rounded, expand: true, onPressed: vm.loadMore),
                    ],
                  )
                : const Center(
                    child: Padding(
                      padding: EdgeInsets.all(AppSpacing.sm),
                      child: LoadingRegion(
                        child: SizedBox.square(
                          dimension: AppSizes.iconLg,
                          child: CircularProgressIndicator(strokeWidth: AppSizes.hairline * 2),
                        ),
                      ),
                    ),
                  ),
          );
        },
      );
    }

    return Scaffold(
      body: SafeArea(
        bottom: false,
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            PageHeader(title: l10n.communityStrategies, back: const PageBackButton(), icon: Icons.groups_outlined),
            Expanded(
              child: RefreshIndicator(
                color: context.colors.accent,
                onRefresh: () => _refresh(context, ref),
                child: body,
              ),
            ),
          ],
        ),
      ),
    );
  }
}

/// حالة فشل التحميل: بلا اتصال و503 هادية، الباقي نص الخطأ مع «حاول مجددًا»
class _CommunityFailureView extends StatelessWidget {
  const _CommunityFailureView({required this.error, required this.onRetry});

  final Object error;
  final VoidCallback onRetry;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final e = error;
    if (e is ApiException && e.isOffline) {
      return EmptyState(
        illustrated: true,
        icon: Icons.cloud_off_outlined,
        title: l10n.offlineBannerTitle,
        message: l10n.communityOffline,
        actionLabel: l10n.tryAgain,
        onAction: onRetry,
      );
    }
    if (e is ApiException && e.statusCode == 503) {
      return EmptyState(
        icon: Icons.pause_circle_outline_rounded,
        title: l10n.communityUnavailableTitle,
        message: l10n.communityUnavailableBody,
        actionLabel: l10n.tryAgain,
        onAction: onRetry,
      );
    }
    final coded = e is ApiException && (e.code != null || e.kind == ApiErrorKind.rateLimited || e.kind == ApiErrorKind.forbidden);
    return ErrorState(message: coded ? apiErrorText(l10n, e) : l10n.communityLoadError, onRetry: onRetry);
  }
}

/// كرت استراتيجية عامة: عقدة وحدة للقارئ الصوتي (الاسم، الكاتب ودوره، الملخّص،
/// آخر تحديث) + زر النسخ منفصل
class CommunityStrategyCard extends ConsumerWidget {
  const CommunityStrategyCard({super.key, required this.strategy});

  final PublicStrategy strategy;

  Future<void> _copy(BuildContext context, WidgetRef ref) async {
    final l10n = AppLocalizations.of(context)!;
    final messenger = ScaffoldMessenger.of(context);
    final cloning = ref.read(cloningPublicProvider.notifier);
    if (cloning.state.contains(strategy.id)) return;
    cloning.state = {...cloning.state, strategy.id};
    try {
      final copy = await ref.read(myStrategiesProvider.notifier).clonePublic(strategy.id);
      messenger
        ..hideCurrentSnackBar()
        ..showSnackBar(SnackBar(
          content: Text(l10n.communityCopied),
          action: copy.isBuilder
              ? SnackBarAction(
                  label: l10n.communityOpen,
                  onPressed: () {
                    if (context.mounted) context.pushCustomStrategyEditor(strategyId: copy.id);
                  },
                )
              : null,
        ));
    } catch (error) {
      messenger
        ..hideCurrentSnackBar()
        ..showSnackBar(SnackBar(content: Text(communityCopyErrorText(l10n, error))));
    } finally {
      if (context.mounted) cloning.state = {...cloning.state}..remove(strategy.id);
    }
  }

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = AppLocalizations.of(context)!;
    final c = context.colors;
    final text = context.textTheme;
    final offline = ref.watch(labConnectionProvider.select((c) => !c.online));
    final busy = ref.watch(cloningPublicProvider.select((s) => s.contains(strategy.id)));
    final catalog = ref.watch(builderCatalogProvider).valueOrNull;
    final summary = publicStrategySummary(l10n, strategy, catalog) ?? l10n.communityRulesUnavailable;
    final role = userRoleFromApi(strategy.author.role);
    final author = strategy.author.displayName;
    final updated =
        strategy.updatedAt == null ? null : l10n.communityUpdated(westernDigits(labDateTime(context, strategy.updatedAt!)));

    return AppCard(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Semantics(
            container: true,
            label: [
              strategy.name,
              if (author.isNotEmpty) l10n.communityAuthor(authorSemanticsLabel(l10n, author, role)),
              plainRuleText(summary),
              if (updated != null) updated,
            ].join('. '),
            excludeSemantics: true,
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(strategy.name, style: text.titleSmall),
                if (author.isNotEmpty) ...[
                  const SizedBox(height: AppSpacing.xxs),
                  Wrap(
                    spacing: AppSpacing.xs,
                    runSpacing: AppSpacing.xxs,
                    crossAxisAlignment: WrapCrossAlignment.center,
                    children: [
                      Text(l10n.communityAuthor(author), style: text.bodySmall!.copyWith(color: c.fg2)),
                      if (AuthorRoleBadge.shows(role)) AuthorRoleBadge(role: role),
                    ],
                  ),
                ],
                const SizedBox(height: AppSpacing.xs),
                Text(summary, style: text.bodyMedium, maxLines: 4, overflow: TextOverflow.ellipsis),
                if (updated != null) ...[
                  const SizedBox(height: AppSpacing.xxs),
                  Text(updated, style: text.labelSmall!.copyWith(color: c.fg3)),
                ],
              ],
            ),
          ),
          const SizedBox(height: AppSpacing.sm),
          AppButton.secondary(
            label: busy ? l10n.communityCopying : l10n.communityCopy,
            icon: Icons.content_copy_rounded,
            expand: true,
            loading: busy,
            onPressed: offline || busy ? null : () => _copy(context, ref),
          ),
          if (offline) ...[
            const SizedBox(height: AppSpacing.xxs),
            Text(l10n.communityCopyNeedsConnection, style: text.bodySmall),
          ],
        ],
      ),
    );
  }
}
