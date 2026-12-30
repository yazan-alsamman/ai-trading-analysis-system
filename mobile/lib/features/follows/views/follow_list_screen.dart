import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../app/router/app_navigator.dart';
import '../../../core/theme/theme_context.dart';
import '../../../core/widgets/app_button.dart';
import '../../../core/widgets/app_card.dart';
import '../../../core/widgets/feedback_states.dart';
import '../../../core/widgets/page_header.dart';
import '../../../l10n/app_localizations.dart';
import '../../calendar/widgets/calendar_labels.dart';
import '../../community/widgets/author_role_badge.dart';
import '../../profile/widgets/profile_identity_card.dart';
import '../models/follow_models.dart';
import '../view_models/follows_view_models.dart';
import '../widgets/follows_failure_view.dart';

/// عنوان القائمة: "أتابعهم" / "يتابعونني"
String followListTitle(AppLocalizations l10n, FollowListKind kind) => switch (kind) {
      FollowListKind.following => l10n.followListFollowing,
      FollowListKind.followers => l10n.followListFollowers,
    };

/// Prompt 11: "أتابعهم" (`GET /me/following`) / "يتابعونني" (`GET /me/followers`):
/// الأحدث أول، صفحات تلقائية قرب الآخر، سحب للتحديث. الصف بيفتح الملف العام.
class FollowListScreen extends ConsumerWidget {
  const FollowListScreen({super.key, required this.kind});

  final FollowListKind kind;

  static const int loadMoreThreshold = 5;

  Future<void> _refresh(BuildContext context, WidgetRef ref) async {
    try {
      await ref.read(followListProvider(kind).notifier).refresh();
    } catch (error) {
      if (!context.mounted) return;
      final l10n = AppLocalizations.of(context)!;
      ScaffoldMessenger.of(context)
        ..hideCurrentSnackBar()
        ..showSnackBar(SnackBar(content: Text(followsFailureText(l10n, error))));
    }
  }

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = AppLocalizations.of(context)!;
    final gutter = AppSpacing.gutter(context);
    final list = ref.watch(followListProvider(kind));
    final value = list.hasError ? null : list.valueOrNull;
    final vm = ref.read(followListProvider(kind).notifier);
    final padding = EdgeInsets.fromLTRB(gutter, AppSpacing.xs, gutter, AppSpacing.xxl);

    Widget scroll(List<Widget> children) => ListView(
          physics: const AlwaysScrollableScrollPhysics(),
          padding: padding,
          children: children,
        );

    final Widget body;
    if (list.hasError) {
      body = scroll([
        FollowsFailureView(
          error: list.error!,
          loadError: l10n.followListLoadError,
          onRetry: () => ref.invalidate(followListProvider(kind)),
        ),
      ]);
    } else if (value == null) {
      body = scroll([
        LoadingRegion(
          child: Column(children: [
            for (var i = 0; i < 4; i++) ...[
              if (i > 0) const SizedBox(height: AppSpacing.sm),
              const Skeleton(height: AppSpacing.huge + AppSpacing.md, radius: AppRadii.card),
            ],
          ]),
        ),
      ]);
    } else if (value.items.isEmpty) {
      final following = kind == FollowListKind.following;
      body = scroll([
        EmptyState(
          illustrated: true,
          icon: following ? Icons.group_add_outlined : Icons.groups_outlined,
          title: following ? l10n.followFollowingEmptyTitle : l10n.followFollowersEmptyTitle,
          message: following ? l10n.followFollowingEmptyBody : l10n.followFollowersEmptyBody,
        ),
      ]);
    } else {
      final footer = value.hasMore || value.loadingMore || value.loadMoreFailed;
      final canAutoLoad = value.hasMore && !value.loadingMore && !value.loadMoreFailed;
      var requested = false;
      body = ListView.builder(
        physics: const AlwaysScrollableScrollPhysics(),
        padding: padding,
        itemCount: value.items.length + (footer ? 1 : 0),
        itemBuilder: (context, i) {
          if (i < value.items.length) {
            if (canAutoLoad && !requested && i >= value.items.length - loadMoreThreshold) {
              requested = true;
              WidgetsBinding.instance.addPostFrameCallback((_) => vm.loadMore());
            }
            final entry = value.items[i];
            return Padding(
              key: ValueKey<String>(entry.userId),
              padding: EdgeInsets.only(top: i == 0 ? 0 : AppSpacing.sm),
              child: _FollowTile(entry: entry),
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
                        child: Text(l10n.followLoadMoreError,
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
            PageHeader(title: followListTitle(l10n, kind), back: const PageBackButton()),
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

/// صف شخص: الصورة، الاسم + شارة (محلل / خبير)، "منذ <تاريخ>"، سهم
class _FollowTile extends StatelessWidget {
  const _FollowTile({required this.entry});

  final FollowEntry entry;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final c = context.colors;
    final text = context.textTheme;
    final since = l10n.followSince(
      westernDigits(MaterialLocalizations.of(context).formatShortDate(entry.since.toLocal())),
    );
    return AppCard(
      padding: const EdgeInsets.symmetric(horizontal: AppSpacing.md, vertical: AppSpacing.sm),
      onTap: () => context.pushUserProfile(entry.userId),
      semanticLabel: '${authorSemanticsLabel(l10n, entry.displayName, entry.role)}. $since',
      child: ExcludeSemantics(
        child: Row(
          children: [
            ProfileAvatar(name: entry.displayName, path: null, size: AppSizes.minTap),
            const SizedBox(width: AppSpacing.sm),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Wrap(
                    spacing: AppSpacing.xs,
                    runSpacing: AppSpacing.xxs,
                    crossAxisAlignment: WrapCrossAlignment.center,
                    children: [
                      Text(entry.displayName, style: text.titleSmall),
                      if (AuthorRoleBadge.shows(entry.role)) AuthorRoleBadge(role: entry.role),
                    ],
                  ),
                  const SizedBox(height: AppSpacing.xxs),
                  Text(since, style: text.bodySmall!.copyWith(color: c.fg2)),
                ],
              ),
            ),
            Icon(Icons.chevron_right_rounded, color: c.fg3, size: AppSizes.iconLg),
          ],
        ),
      ),
    );
  }
}
