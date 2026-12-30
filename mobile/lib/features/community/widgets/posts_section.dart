import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../app/router/app_navigator.dart';
import '../../../core/theme/theme_context.dart';
import '../../../core/widgets/app_button.dart';
import '../../../core/widgets/feedback_states.dart';
import '../../../core/widgets/motion.dart';
import '../../../core/widgets/segment_label.dart';
import '../../../l10n/app_localizations.dart';
import '../../comments/models/comment.dart';
import '../../comments/widgets/comments_sheet.dart';
import '../models/post.dart';
import '../post_error_text.dart';
import '../view_models/posts_view_model.dart';
import 'new_post_sheet.dart';
import 'post_card.dart';
import 'report_sheet.dart';

/// يفتح "New post"، وبعد النشر snackbar تأكيد (من زر Community أو حالة الفراغ)
Future<void> composePost(BuildContext context) async {
  final messenger = ScaffoldMessenger.of(context);
  final l10n = AppLocalizations.of(context)!;
  final posted = await showNewPostSheet(context);
  if (posted ?? false) {
    messenger
      ..hideCurrentSnackBar()
      ..showSnackBar(SnackBar(content: Text(l10n.postShared)));
  }
}

/// شو بيحتاج القسم من الـ feed (record = مساواة بالقيمة): إعجاب أو عدد تعليقات
/// ما بيغيّروه، فالقسم ما بينبنى من جديد (البطاقة المتغيّرة بس، [postByIdProvider]).
typedef _SectionView = ({
  bool hasData,
  Object? error,
  int version,
  int count,
  bool hasMore,
  bool loadingMore,
  bool loadMoreFailed,
});

_SectionView _viewOf(AsyncValue<PostsFeed> value) {
  // تبديل النطاق / حساب تاني = تحميل من جديد: القائمة القديمة ما بتنعرض
  final feed = value.hasError || value.isReloading ? null : value.valueOrNull;
  return (
    hasData: feed != null,
    error: value.hasError ? value.error : null,
    version: feed?.version ?? -1,
    count: feed?.items.length ?? 0,
    hasMore: feed?.hasMore ?? false,
    loadingMore: feed?.loadingMore ?? false,
    loadMoreFailed: feed?.loadMoreFailed ?? false,
  );
}

/// قسم Posts بتبويب Community (R6b: من الخادم): منشورات الكل (الأحدث أول)،
/// صفحات تلقائية قرب آخر القائمة (طلب واحد بالمرة)، إعجاب، تعليقات بـ sheet
/// (نفس تعليقات الأخبار)، وحذف منشورك مع Undo (مأجّل). سحب للتحديث، وتحميل /
/// فاضي / خطأ / بدون اتصال (المنشورات مش محفوظة، H5b).
class PostsSection extends ConsumerWidget {
  const PostsSection({super.key});

  /// مسافة تحت القائمة حتى آخر بطاقة ما تنغطّى بزر "New post"
  static const double fabClearance = AppSpacing.huge * 2;

  /// أقرب من هيك لآخر القائمة → الصفحة الجاية
  static const int loadMoreThreshold = 3;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final gutter = AppSpacing.gutter(context);
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Padding(
          padding: EdgeInsets.fromLTRB(gutter, 0, gutter, AppSpacing.xs),
          child: const PostsScopeSelector(),
        ),
        const Expanded(child: _PostsFeedList()),
      ],
    );
  }
}

/// Prompt 11: "الكل" / "من أتابعهم" فوق الـ feed (`scope=all|following`). الاختيار
/// بالذاكرة بس لهالجلسة ([postsScopeProvider]).
class PostsScopeSelector extends ConsumerWidget {
  const PostsScopeSelector({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = AppLocalizations.of(context)!;
    final scope = ref.watch(postsScopeProvider);
    return SegmentedButton<PostsScope>(
      showSelectedIcon: false,
      segments: [
        ButtonSegment(value: PostsScope.all, label: SegmentLabel(l10n.postsScopeAll)),
        ButtonSegment(value: PostsScope.following, label: SegmentLabel(l10n.postsScopeFollowing)),
      ],
      selected: {scope},
      onSelectionChanged: (selection) {
        AppHaptics.selection();
        ref.read(postsScopeProvider.notifier).state = selection.first;
      },
    );
  }
}

class _PostsFeedList extends ConsumerWidget {
  const _PostsFeedList();

  static const double fabClearance = PostsSection.fabClearance;
  static const int loadMoreThreshold = PostsSection.loadMoreThreshold;

  Future<void> _refresh(BuildContext context, WidgetRef ref) async {
    try {
      await ref.read(postsViewModelProvider.notifier).refresh();
    } catch (error) {
      if (!context.mounted) return;
      final l10n = AppLocalizations.of(context)!;
      ScaffoldMessenger.of(context)
        ..hideCurrentSnackBar()
        ..showSnackBar(SnackBar(
          content: Text(error is PostsOfflineException ? l10n.postsOfflineAction : l10n.postsLoadError),
        ));
    }
  }

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = AppLocalizations.of(context)!;
    final gutter = AppSpacing.gutter(context);
    final view = ref.watch(postsViewModelProvider.select(_viewOf));
    final padding = EdgeInsets.fromLTRB(gutter, AppSpacing.xs, gutter, fabClearance);

    Widget refreshable(Widget child) => RefreshIndicator(
          color: context.colors.accent,
          onRefresh: () => _refresh(context, ref),
          child: child,
        );

    Widget scroll(List<Widget> children) => refreshable(ListView(
          physics: const AlwaysScrollableScrollPhysics(),
          padding: padding,
          children: children,
        ));

    final intro = Text(l10n.postsIntro, style: context.textTheme.bodySmall);

    if (view.error case final error?) {
      return scroll([
        if (error is PostsOfflineException)
          EmptyState(
            illustrated: true,
            icon: Icons.cloud_off_outlined,
            title: l10n.postsOfflineTitle,
            message: l10n.postsOfflineBody,
            actionLabel: l10n.tryAgain,
            onAction: () => ref.invalidate(postsViewModelProvider),
          )
        else
          ErrorState(message: l10n.postsLoadError, onRetry: () => ref.invalidate(postsViewModelProvider)),
      ]);
    }
    if (!view.hasData) {
      return scroll([
        intro,
        const SizedBox(height: AppSpacing.md),
        LoadingRegion(
          child: Column(children: [
            for (var i = 0; i < 3; i++) ...[
              if (i > 0) const SizedBox(height: AppSpacing.md),
              const Skeleton(height: AppSpacing.huge * 3, radius: AppRadii.card),
            ],
          ]),
        ),
      ]);
    }
    if (view.count == 0 && ref.read(postsScopeProvider) == PostsScope.following) {
      return scroll([
        EmptyState(
          illustrated: true,
          icon: Icons.group_add_outlined,
          title: l10n.postsFollowingEmptyTitle,
          message: l10n.postsFollowingEmptyBody,
          actionLabel: l10n.postsShowAll,
          onAction: () => ref.read(postsScopeProvider.notifier).state = PostsScope.all,
        ),
      ]);
    }
    if (view.count == 0) {
      return scroll([
        intro,
        EmptyState(
          illustrated: true,
          icon: Icons.forum_outlined,
          title: l10n.postsEmptyTitle,
          message: l10n.postsEmptyBody,
          actionLabel: l10n.newPost,
          onAction: () => composePost(context),
        ),
      ]);
    }

    // المعرّفات بترتيبها (القسم بينبنى من جديد بس لما القائمة نفسها تتغيّر)
    final ids = [for (final p in ref.read(postsViewModelProvider).valueOrNull?.items ?? const <Post>[]) p.id];
    final vm = ref.read(postsViewModelProvider.notifier);
    final footer = view.hasMore || view.loadingMore || view.loadMoreFailed;
    final canAutoLoad = view.hasMore && !view.loadingMore && !view.loadMoreFailed;
    var requested = false;

    return refreshable(ListView.builder(
      physics: const AlwaysScrollableScrollPhysics(),
      padding: padding,
      itemCount: 1 + ids.length + (footer ? 1 : 0),
      // البطاقة بتنعرف بمعرّفها (صفحة جديدة ما بتبني الباقي من جديد)
      findChildIndexCallback: (key) {
        if (key is! ValueKey<String>) return null;
        final index = ids.indexOf(key.value);
        return index < 0 ? null : index + 1;
      },
      itemBuilder: (context, index) {
        if (index == 0) return intro;
        final i = index - 1;
        if (i < ids.length) {
          // قرب الآخر → الصفحة الجاية مرة وحدة (الـ ViewModel كمان بيرفض طلب تاني)
          if (canAutoLoad && !requested && i >= ids.length - loadMoreThreshold) {
            requested = true;
            WidgetsBinding.instance.addPostFrameCallback((_) => vm.loadMore());
          }
          return Padding(
            key: ValueKey<String>(ids[i]),
            padding: const EdgeInsets.only(top: AppSpacing.md),
            child: i < 6 ? FadeRise(index: i, child: _PostItem(id: ids[i])) : _PostItem(id: ids[i]),
          );
        }
        return Padding(
          padding: const EdgeInsets.only(top: AppSpacing.md),
          child: view.loadMoreFailed
              ? Column(
                  crossAxisAlignment: CrossAxisAlignment.stretch,
                  children: [
                    Semantics(
                      liveRegion: true,
                      child: Text(l10n.postsLoadMoreError,
                          style: context.textTheme.bodyMedium, textAlign: TextAlign.center),
                    ),
                    AppButton.ghost(label: l10n.tryAgain, icon: Icons.refresh_rounded, expand: true, onPressed: vm.loadMore),
                  ],
                )
              : const Center(
                  child: Padding(
                    padding: EdgeInsets.all(AppSpacing.sm),
                    child: LoadingRegion(child: SizedBox.square(dimension: 24, child: CircularProgressIndicator(strokeWidth: 2))),
                  ),
                ),
        );
      },
    ));
  }
}

/// بطاقة منشور وحدة: بتسمع لمنشورها بس ([postByIdProvider])
class _PostItem extends ConsumerWidget {
  const _PostItem({required this.id});

  final String id;

  void _snack(BuildContext context, String text) {
    ScaffoldMessenger.of(context)
      ..hideCurrentSnackBar()
      ..showSnackBar(SnackBar(content: Text(text)));
  }

  Future<void> _like(BuildContext context, WidgetRef ref) async {
    final messenger = ScaffoldMessenger.of(context);
    final l10n = AppLocalizations.of(context)!;
    try {
      await ref.read(postsViewModelProvider.notifier).toggleLike(id);
    } catch (error) {
      messenger
        ..hideCurrentSnackBar()
        ..showSnackBar(SnackBar(content: Text(postErrorText(l10n, error))));
    }
  }

  /// "Edit post" → الـ composer معبّى؛ انحفظ → snackbar (الـ feed اتحدّث بالـ ViewModel)
  Future<void> _edit(BuildContext context, Post post) async {
    final messenger = ScaffoldMessenger.of(context);
    final l10n = AppLocalizations.of(context)!;
    final saved = await showEditPostSheet(context, post);
    if (saved != true) return;
    messenger
      ..hideCurrentSnackBar()
      ..showSnackBar(SnackBar(content: Text(l10n.postEditSaved)));
  }

  /// حذف مأجّل: بيختفي هلق؛ Undo = ما بينبعت شي؛ الـ snackbar تسكّرت → DELETE
  void _delete(BuildContext context, WidgetRef ref) {
    final messenger = ScaffoldMessenger.of(context);
    final l10n = AppLocalizations.of(context)!;
    final vm = ref.read(postsViewModelProvider.notifier);
    final Post? removed;
    try {
      removed = vm.remove(id);
    } catch (error) {
      _snack(context, postErrorText(l10n, error));
      return;
    }
    if (removed == null) return;
    messenger.hideCurrentSnackBar();
    final snack = messenger.showSnackBar(SnackBar(
      content: Text(l10n.postDeleted),
      action: SnackBarAction(label: l10n.undo, onPressed: () => vm.undoRemove(removed!)),
    ));
    snack.closed.then((reason) async {
      if (reason == SnackBarClosedReason.action) return;
      try {
        await vm.commitRemove(removed!.id);
      } catch (error) {
        messenger
          ..hideCurrentSnackBar()
          ..showSnackBar(SnackBar(content: Text(postErrorText(l10n, error))));
      }
    });
  }

  Future<void> _report(BuildContext context, WidgetRef ref) async {
    final messenger = ScaffoldMessenger.of(context);
    final l10n = AppLocalizations.of(context)!;
    final reason = await showReportSheet(context);
    if (reason == null) return;
    try {
      final sent = await ref.read(postsViewModelProvider.notifier).report(id, reason);
      if (!sent) return;
      messenger
        ..hideCurrentSnackBar()
        ..showSnackBar(SnackBar(content: Text(l10n.reportSent)));
    } catch (error) {
      messenger
        ..hideCurrentSnackBar()
        ..showSnackBar(SnackBar(content: Text(postErrorText(l10n, error))));
    }
  }

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final post = ref.watch(postByIdProvider(id));
    if (post == null) return const SizedBox.shrink();
    return PostCard(
      post: post,
      onLike: () => _like(context, ref),
      onComments: () => showCommentsSheet(context, thread: (target: CommentTarget.post, id: post.id)),
      // G2: وسم الذهب → تبويب Home (شاشة الذهب)
      onSymbol: (_) => context.goToGold(),
      onEdit: post.isOwn ? () => _edit(context, post) : null,
      onDelete: post.isOwn ? () => _delete(context, ref) : null,
      onReport: post.isOwn ? null : () => _report(context, ref),
      // Prompt 11: الكاتب → ملفه العام (منشورك → ملفك بلا زر متابعة)
      onAuthor: switch (post.authorId) {
        final id? when id.isNotEmpty => () => context.pushUserProfile(id),
        _ => null,
      },
    );
  }
}
