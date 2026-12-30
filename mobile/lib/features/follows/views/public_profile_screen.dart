import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../app/router/app_navigator.dart';
import '../../../core/theme/theme_context.dart';
import '../../../core/widgets/app_button.dart';
import '../../../core/widgets/app_card.dart';
import '../../../core/widgets/feedback_states.dart';
import '../../../core/widgets/page_header.dart';
import '../../../l10n/app_localizations.dart';
import '../../../models/user_model.dart';
import '../../calendar/widgets/calendar_labels.dart';
import '../../comments/models/comment.dart';
import '../../comments/widgets/comments_sheet.dart';
import '../../community/post_error_text.dart';
import '../../community/widgets/post_card.dart';
import '../../profile/widgets/profile_identity_card.dart';
import '../models/follow_models.dart';
import '../view_models/follows_view_models.dart';
import '../widgets/follow_button.dart';
import '../widgets/follow_counts.dart';
import '../widgets/follows_failure_view.dart';

/// Prompt 11: الملف العام لأي شخص (`GET /users/{id}/profile`): الصورة، الاسم،
/// شارة الدور، تاريخ الانضمام، زر المتابعة (مجانية، مش اشتراك؛ بس لمحلل /
/// خبير مش إنت: `followable`)، العدّادات (المنشورات · المتابعون)، ومنشوراته
/// (`GET /posts?author_id=`، صفحات). الخبير: زر خفيف "عرض خطط الخبير" بيفتح
/// ملف الخبير (الاشتراك هناك بس). ملفك إنت: ملاحظة بلا زر متابعة.
class PublicProfileScreen extends ConsumerWidget {
  const PublicProfileScreen({super.key, required this.userId});

  final String userId;

  /// أقرب من هيك لآخر المنشورات → الصفحة الجاية
  static const int loadMoreThreshold = 3;

  Future<void> _refresh(WidgetRef ref) async {
    ref
      ..invalidate(publicProfileProvider(userId))
      ..invalidate(authorPostsProvider(userId));
    try {
      await ref.read(publicProfileProvider(userId).future);
    } catch (_) {
      // الخطأ بيبيّن بالشاشة
    }
  }

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = AppLocalizations.of(context)!;
    final gutter = AppSpacing.gutter(context);
    final profile = ref.watch(publicProfileProvider(userId));
    final value = profile.valueOrNull;

    final List<Widget> header;
    if (value == null && profile.hasError) {
      header = [
        FollowsFailureView(
          error: profile.error!,
          loadError: l10n.followProfileLoadError,
          onRetry: () => ref.invalidate(publicProfileProvider(userId)),
        ),
      ];
    } else if (value == null) {
      header = const [
        LoadingRegion(
          child: Column(children: [
            Skeleton(height: AppSpacing.huge * 2, radius: AppRadii.card),
            SizedBox(height: AppSpacing.md),
            Skeleton(height: AppSpacing.huge, radius: AppRadii.card),
          ]),
        ),
      ];
    } else {
      header = _header(context, ref, value);
    }

    return Scaffold(
      body: SafeArea(
        bottom: false,
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            // سهم رجوع بس: الاسم ببطاقة الملف (ما في عنوان مكرّر)
            Padding(
              padding: EdgeInsetsDirectional.fromSTEB(gutter - AppSpacing.sm, AppSpacing.xs, gutter, 0),
              child: const Align(alignment: AlignmentDirectional.centerStart, child: PageBackButton()),
            ),
            Expanded(
              child: RefreshIndicator(
                color: context.colors.accent,
                onRefresh: () => _refresh(ref),
                child: value == null
                    ? ListView(
                        physics: const AlwaysScrollableScrollPhysics(),
                        padding: EdgeInsets.fromLTRB(gutter, AppSpacing.xs, gutter, AppSpacing.xxl),
                        children: header,
                      )
                    : _ProfileBody(userId: userId, header: header, locked: _postsMayBeLocked(ref, value)),
              ),
            ),
          ],
        ),
      ),
    );
  }

  /// محلل / خبير مش متابَع: منشوراته للمتابعين بس ما بتطلع لسّا
  bool _postsMayBeLocked(WidgetRef ref, PublicProfile profile) {
    if (!profile.followable) return false;
    final status = watchFollowStatus(ref, profile.id, profile.followStatus) ?? profile.followStatus;
    return !status.following;
  }

  List<Widget> _header(BuildContext context, WidgetRef ref, PublicProfile profile) {
    final l10n = AppLocalizations.of(context)!;
    final c = context.colors;
    final text = context.textTheme;
    final own = ref.watch(isMeProvider(userId));
    final status = watchFollowStatus(ref, profile.id, profile.followStatus) ?? profile.followStatus;
    final joined = profile.memberSince == null
        ? null
        : westernDigits(MaterialLocalizations.of(context).formatShortDate(profile.memberSince!.toLocal()));

    return [
      if (own) ...[
        _OwnNote(text: l10n.followOwnNote),
        const SizedBox(height: AppSpacing.sm),
      ],
      AppCard(
        child: Semantics(
          container: true,
          header: true,
          label: [profile.displayName, roleLabel(l10n, profile.role), if (joined != null) l10n.followJoined(joined)]
              .join(', '),
          excludeSemantics: true,
          child: Row(
            children: [
              ProfileAvatar(name: profile.displayName, path: null),
              const SizedBox(width: AppSpacing.md),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(profile.displayName, style: text.titleMedium),
                    const SizedBox(height: AppSpacing.xs),
                    RoleBadge(role: profile.role),
                    if (joined != null) ...[
                      const SizedBox(height: AppSpacing.xs),
                      Text(l10n.followJoined(joined), style: text.bodySmall!.copyWith(color: c.fg2)),
                    ],
                  ],
                ),
              ),
            ],
          ),
        ),
      ),
      if (profile.followable && !own) ...[
        const SizedBox(height: AppSpacing.md),
        FollowButton(userId: profile.id, name: profile.displayName, base: profile.followStatus, expand: true),
      ],
      if (profile.role == UserRole.expert && !own) ...[
        const SizedBox(height: AppSpacing.xs),
        AppButton.ghost(
          label: l10n.followViewPlans,
          icon: Icons.workspace_premium_outlined,
          expand: true,
          onPressed: () => context.pushExpertDetail(profile.id),
        ),
      ],
      const SizedBox(height: AppSpacing.md),
      FollowCounts(items: [
        FollowCountData(label: l10n.followProfilePosts, count: profile.postsCount),
        FollowCountData(label: l10n.followProfileFollowers, count: status.followersCount),
      ]),
      const SizedBox(height: AppSpacing.lg),
      Semantics(header: true, child: Text(l10n.followProfilePosts, style: text.titleMedium)),
    ];
  }
}

/// الرأس + المنشورات (صفحات تلقائية قرب الآخر، طلب واحد بالمرة)
class _ProfileBody extends ConsumerWidget {
  const _ProfileBody({required this.userId, required this.header, required this.locked});

  final String userId;
  final List<Widget> header;

  /// منشورات للمتابعين بس ممكن تكون مخفية (ملاحظة تحت القائمة)
  final bool locked;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = AppLocalizations.of(context)!;
    final gutter = AppSpacing.gutter(context);
    final posts = ref.watch(authorPostsProvider(userId));
    final feed = posts.hasError ? null : posts.valueOrNull;
    final vm = ref.read(authorPostsProvider(userId).notifier);

    final List<Widget> tail;
    if (posts.hasError && feed == null) {
      tail = [
        FollowsFailureView(
          error: posts.error!,
          loadError: l10n.followPostsLoadError,
          onRetry: () => ref.invalidate(authorPostsProvider(userId)),
        ),
      ];
    } else if (feed == null) {
      tail = const [
        LoadingRegion(child: Skeleton(height: AppSpacing.huge * 3, radius: AppRadii.card)),
      ];
    } else if (feed.items.isEmpty) {
      tail = [
        EmptyState(
          icon: Icons.forum_outlined,
          title: l10n.postsEmptyTitle,
          message: locked ? l10n.followPostsLocked : null,
        ),
      ];
    } else {
      tail = const [];
    }

    final items = feed?.items ?? const [];
    final footer = feed != null && (feed.hasMore || feed.loadingMore || feed.loadMoreFailed);
    final canAutoLoad = feed != null && feed.hasMore && !feed.loadingMore && !feed.loadMoreFailed;
    var requested = false;
    final count = header.length + tail.length + items.length + (footer ? 1 : 0) + (locked && items.isNotEmpty ? 1 : 0);

    return ListView.builder(
      physics: const AlwaysScrollableScrollPhysics(),
      padding: EdgeInsets.fromLTRB(gutter, AppSpacing.xs, gutter, AppSpacing.xxl),
      itemCount: count,
      itemBuilder: (context, index) {
        if (index < header.length) return header[index];
        var i = index - header.length;
        if (i < tail.length) {
          return Padding(padding: const EdgeInsets.only(top: AppSpacing.md), child: tail[i]);
        }
        i -= tail.length;
        if (i < items.length) {
          if (canAutoLoad && !requested && i >= items.length - PublicProfileScreen.loadMoreThreshold) {
            requested = true;
            WidgetsBinding.instance.addPostFrameCallback((_) => vm.loadMore());
          }
          final post = items[i];
          return Padding(
            key: ValueKey<String>(post.id),
            padding: const EdgeInsets.only(top: AppSpacing.md),
            child: PostCard(
              post: post,
              onLike: () => _like(context, ref, post.id),
              onComments: () => showCommentsSheet(context, thread: (target: CommentTarget.post, id: post.id)),
              onSymbol: (_) => context.goToGold(),
            ),
          );
        }
        i -= items.length;
        if (footer && i == 0) {
          return Padding(
            padding: const EdgeInsets.only(top: AppSpacing.md),
            child: feed.loadMoreFailed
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
        }
        // منشورات للمتابعين بس ما بتطلع قبل المتابعة
        return Padding(
          padding: const EdgeInsets.only(top: AppSpacing.md),
          child: Text(l10n.followPostsLocked, style: context.textTheme.bodySmall, textAlign: TextAlign.center),
        );
      },
    );
  }

  Future<void> _like(BuildContext context, WidgetRef ref, String postId) async {
    final messenger = ScaffoldMessenger.of(context);
    final l10n = AppLocalizations.of(context)!;
    try {
      await ref.read(authorPostsProvider(userId).notifier).toggleLike(postId);
    } catch (error) {
      messenger
        ..hideCurrentSnackBar()
        ..showSnackBar(SnackBar(content: Text(postErrorText(l10n, error))));
    }
  }
}

/// ملاحظة صغيرة فوق ملفك إنت (نفس ملاحظة ملف الخبير)
class _OwnNote extends StatelessWidget {
  const _OwnNote({required this.text});

  final String text;

  @override
  Widget build(BuildContext context) {
    final c = context.colors;
    return DecoratedBox(
      decoration: BoxDecoration(color: c.infoSoft, borderRadius: AppRadii.card),
      child: Padding(
        padding: const EdgeInsets.all(AppSpacing.sm),
        child: Row(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Icon(Icons.visibility_outlined, size: AppSizes.iconMd, color: c.fg2),
            const SizedBox(width: AppSpacing.xs),
            Expanded(child: Text(text, style: context.textTheme.bodyMedium!.copyWith(color: c.fg))),
          ],
        ),
      ),
    );
  }
}
