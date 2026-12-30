import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../app/router/app_navigator.dart';
import '../../../core/data/clock.dart';
import '../../../core/format/formatters.dart';
import '../../../core/theme/theme_context.dart';
import '../../../core/network/api_exception.dart';
import '../../../core/widgets/app_button.dart';
import '../../../core/widgets/feedback_states.dart';
import '../../../l10n/app_localizations.dart';
import '../comment_error_text.dart';
import '../models/comment.dart';
import '../view_models/comments_view_model.dart';

/// تعليقات خبر أو منشور بـ bottom sheet: القائمة بتسكرول، وحقل الكتابة ثابت
/// تحت (بيطلع فوق الكيبورد). حذف تعليقك بيعطي Undo.
Future<void> showCommentsSheet(BuildContext context, {required CommentThread thread}) {
  AppHaptics.light();
  return showModalBottomSheet<void>(
    useRootNavigator: true,
    context: context,
    sheetAnimationStyle: context.reduceMotion ? AnimationStyle.noAnimation : null,
    isScrollControlled: true,
    useSafeArea: true,
    showDragHandle: true,
    builder: (context) => Padding(
      padding: EdgeInsets.only(bottom: MediaQuery.viewInsetsOf(context).bottom),
      child: DraggableScrollableSheet(
        expand: false,
        initialChildSize: 0.75,
        minChildSize: 0.4,
        maxChildSize: 1,
        builder: (context, controller) => _CommentsSheet(thread: thread, controller: controller),
      ),
    ),
  );
}

/// R6a-news: الـ composer يا تعليق جديد، يا رد على تعليق، يا تعديل تعليقك
sealed class _ComposeMode {
  const _ComposeMode();
}

final class _NewComment extends _ComposeMode {
  const _NewComment();
}

final class _ReplyTo extends _ComposeMode {
  const _ReplyTo(this.comment);
  final Comment comment;
}

final class _Editing extends _ComposeMode {
  const _Editing(this.comment);
  final Comment comment;
}

class _CommentsSheet extends ConsumerStatefulWidget {
  const _CommentsSheet({required this.thread, required this.controller});

  final CommentThread thread;
  final ScrollController controller;

  @override
  ConsumerState<_CommentsSheet> createState() => _CommentsSheetState();
}

class _CommentsSheetState extends ConsumerState<_CommentsSheet> {
  _ComposeMode _mode = const _NewComment();
  final _composerKey = GlobalKey<_ComposerState>();

  CommentThread get thread => widget.thread;

  void _setMode(_ComposeMode mode) {
    setState(() => _mode = mode);
    _composerKey.currentState?.onModeChanged(mode);
  }

  Future<void> _delete(BuildContext context, Comment comment) async {
    final messenger = ScaffoldMessenger.of(context);
    final l10n = AppLocalizations.of(context)!;
    final vm = ref.read(commentsViewModelProvider(thread).notifier);
    if (_mode case _Editing(comment: final target) || _ReplyTo(comment: final target) when target.id == comment.id) {
      _setMode(const _NewComment());
    }
    try {
      final removed = await vm.remove(comment.id);
      if (removed == null) return;
      messenger.hideCurrentSnackBar();
      final snack = messenger.showSnackBar(SnackBar(
        content: Text(l10n.commentDeleted),
        action: SnackBarAction(label: l10n.undo, onPressed: () => vm.undoRemove(removed)),
      ));
      // R6a-news / R6b: بدون Undo → الـ DELETE هلق (الخادم ما عندو استرجاع)
      snack.closed.then((reason) async {
        if (reason == SnackBarClosedReason.action) return;
        try {
          await vm.commitRemove(removed.id);
        } catch (error) {
          messenger
            ..hideCurrentSnackBar()
            ..showSnackBar(SnackBar(content: Text(commentErrorTextFor(l10n, error, thread.target))));
        }
      });
    } catch (error) {
      messenger.showSnackBar(SnackBar(content: Text(commentErrorTextFor(l10n, error, thread.target))));
    }
  }

  /// AUD1a: التعليقات يلي عم تتحمّل ردودها (الزر بيبيّن التحميل)
  final Set<String> _loadingReplies = {};

  Future<void> _loadMoreReplies(BuildContext context, String parentId) async {
    final messenger = ScaffoldMessenger.of(context);
    final l10n = AppLocalizations.of(context)!;
    setState(() => _loadingReplies.add(parentId));
    try {
      await ref.read(commentsViewModelProvider(thread).notifier).loadMoreReplies(parentId);
    } catch (error) {
      messenger
        ..hideCurrentSnackBar()
        ..showSnackBar(SnackBar(content: Text(commentErrorTextFor(l10n, error, thread.target))));
    } finally {
      if (mounted) setState(() => _loadingReplies.remove(parentId));
    }
  }

  Future<void> _loadMore(BuildContext context) async {
    final messenger = ScaffoldMessenger.of(context);
    final l10n = AppLocalizations.of(context)!;
    try {
      await ref.read(commentsViewModelProvider(thread).notifier).loadMore();
    } catch (error) {
      messenger
        ..hideCurrentSnackBar()
        ..showSnackBar(SnackBar(content: Text(commentErrorTextFor(l10n, error, thread.target))));
    }
  }

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final gutter = AppSpacing.gutter(context);
    final comments = ref.watch(commentsViewModelProvider(thread));
    final vm = ref.read(commentsViewModelProvider(thread).notifier);
    final list = comments.valueOrNull;
    final threads = vm.supportsThreads;
    final hasMore = threads && vm.hasMore;
    // العدد (متل `comments_count`): المخفي ما بينحسب؛ صفحات كمان → بدون رقم
    final count = list == null || hasMore || vm.hasAnyMoreReplies ? null : list.where((c) => !c.hidden).length;

    // عناصر القائمة تحت العنوان (كل وحدة بتنبنى بس لما توصل للشاشة)
    final List<WidgetBuilder> body = comments.when(
      loading: () => [
        (_) => LoadingRegion(
              child: Column(children: [for (var i = 0; i < 3; i++) const _SkeletonComment()]),
            ),
      ],
      // H5b: بدون اتصال → السبب (بيتحمّل لحالو لما يرجع الاتصال)
      error: (error, __) => [
        (_) => error is CommentsOfflineException
            ? EmptyState(
                icon: Icons.cloud_off_outlined,
                title: l10n.offlineBannerTitle,
                message: l10n.commentsOffline,
              )
            : thread.target == CommentTarget.post && isCommentsLockedError(error)
                // R6b: منشور للمشتركين (403): ما في تعليقات ولا كتابة
                ? EmptyState(icon: Icons.lock_outline_rounded, title: l10n.postCommentsLocked)
            : ErrorState(
                message: error is ApiException ? commentErrorTextFor(l10n, error, thread.target) : null,
                onRetry: () => ref.invalidate(commentsViewModelProvider(thread)),
              ),
      ],
      data: (list) {
        if (list.isEmpty) {
          return [
            (_) => EmptyState(icon: Icons.forum_outlined, title: l10n.commentsEmpty, message: l10n.commentsEmptyBody),
          ];
        }
        final rows = threadComments(list, complete: !hasMore);
        // AUD1a: آخر صف بكل مجموعة (رئيسي + ردوده) → "Show more replies" إذا في ردود كمان
        String groupOf(CommentRow row) => row.depth == 0 ? row.comment.id : row.comment.parentId ?? row.comment.id;
        return [
          for (final (i, row) in rows.indexed) ...[
            (context) => _CommentTile(
                  key: ValueKey(row.comment.id),
                  comment: row.comment,
                  depth: row.depth,
                  onDelete: row.comment.canDelete ? () => _delete(context, row.comment) : null,
                  onReply: threads && !row.comment.hidden ? () => _setMode(_ReplyTo(row.comment)) : null,
                  onEdit: threads && row.comment.canEdit ? () => _setMode(_Editing(row.comment)) : null,
                ),
            if ((i == rows.length - 1 || groupOf(rows[i + 1]) != groupOf(row)) && vm.hasMoreReplies(groupOf(row)))
              (context) => Padding(
                    key: ValueKey('more-replies-${groupOf(row)}'),
                    // نفس إزاحة الردود
                    padding: const EdgeInsetsDirectional.only(start: AppSpacing.xxl, bottom: AppSpacing.md),
                    child: Align(
                      alignment: AlignmentDirectional.centerStart,
                      child: AppButton.ghost(
                        label: l10n.commentsShowMoreReplies,
                        icon: Icons.expand_more_rounded,
                        compact: true,
                        loading: _loadingReplies.contains(groupOf(row)),
                        onPressed: () => _loadMoreReplies(context, groupOf(row)),
                      ),
                    ),
                  ),
          ],
          if (hasMore)
            (context) => Padding(
                  padding: const EdgeInsets.only(top: AppSpacing.xs),
                  child: AppButton.ghost(
                    label: l10n.commentsShowMore,
                    icon: Icons.expand_more_rounded,
                    expand: true,
                    onPressed: () => _loadMore(context),
                  ),
                ),
        ];
      },
    );

    return ScaffoldMessenger(
      child: Builder(
        builder: (context) => Scaffold(
          backgroundColor: Colors.transparent,
          // الـ padding تبع الكيبورد برا الـ sheet - ما منضاعفه
          resizeToAvoidBottomInset: false,
          body: Column(
            children: [
              Expanded(
                // N1: builder (التعليقات يلي عالشاشة بس بتنبنى، مش كل الصفحات)
                child: ListView.builder(
                  controller: widget.controller,
                  padding: EdgeInsets.fromLTRB(gutter, 0, gutter, AppSpacing.md),
                  itemCount: 1 + body.length,
                  itemBuilder: (context, index) {
                    if (index == 0) {
                      return Padding(
                        padding: const EdgeInsets.only(bottom: AppSpacing.md),
                        child: Semantics(
                          header: true,
                          child: Text(
                            count == null ? l10n.comments : l10n.commentsTitle('$count'),
                            style: context.textTheme.titleLarge,
                          ),
                        ),
                      );
                    }
                    return body[index - 1](context);
                  },
                ),
              ),
              if (!(thread.target == CommentTarget.post && isCommentsLockedError(comments.error)))
              _Composer(
                key: _composerKey,
                thread: thread,
                mode: _mode,
                maxLength: vm.maxLength,
                onDone: () => _setMode(const _NewComment()),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

class _CommentTile extends ConsumerWidget {
  const _CommentTile({
    super.key,
    required this.comment,
    this.depth = 0,
    this.onDelete,
    this.onReply,
    this.onEdit,
  });

  final Comment comment;

  /// 0 = رئيسي، 1 = رد (بمسافة من البداية)
  final int depth;
  final VoidCallback? onDelete;
  final VoidCallback? onReply;
  final VoidCallback? onEdit;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final c = context.colors;
    final text = context.textTheme;
    final l10n = AppLocalizations.of(context)!;
    final now = ref.watch(clockProvider).valueOrNull ?? DateTime.now();
    final author = comment.isOwn ? l10n.commentAuthorYou : comment.author;
    final time = relativeTime(l10n, comment.createdAt, now);
    // مخفي من الإشراف (لصاحبه بس): باهت + ملاحظة
    final muted = comment.hidden;

    // Prompt 11: الصورة والاسم → ملف الكاتب العام (الـ sheet بيتسكّر أول). بلا
    // حد أدنى للارتفاع: شكل الصف ما بيتغيّر
    final authorId = comment.authorId;
    Widget authorTap(Widget child) => authorId == null
        ? child
        : Semantics(
            button: true,
            hint: l10n.followOpenProfile(comment.author),
            child: InkWell(
              borderRadius: AppRadii.card,
              onTap: () => context.openUserProfileFromSheet(authorId),
              child: child,
            ),
          );

    final content = Row(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        authorTap(CircleAvatar(
          radius: depth > 0 ? AppSpacing.sm + 2 : AppSpacing.md,
          backgroundColor: comment.isOwn ? c.accentSoft : c.inset,
          child: ExcludeSemantics(
            child: Text(
              author.characters.first.toUpperCase(),
              style: text.labelLarge!.copyWith(color: comment.isOwn ? c.accent : c.fg2),
            ),
          ),
        )),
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
                  authorTap(Text(author, style: text.titleSmall)),
                  Text(comment.edited ? '$time · ${l10n.commentEdited}' : time, style: text.bodySmall),
                ],
              ),
              const SizedBox(height: 2),
              Text(comment.body, style: text.bodyMedium!.copyWith(color: muted ? c.fg3 : c.fg)),
              if (muted) ...[
                const SizedBox(height: AppSpacing.xxs),
                Row(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Padding(
                      padding: const EdgeInsets.only(top: 2),
                      child: Icon(Icons.visibility_off_outlined, size: AppSizes.iconSm, color: c.fg3),
                    ),
                    const SizedBox(width: AppSpacing.xxs),
                    Expanded(child: Text(l10n.commentHiddenNote, style: text.bodySmall)),
                  ],
                ),
              ],
              if (onReply != null || onEdit != null)
                Wrap(
                  spacing: AppSpacing.xs,
                  children: [
                    if (onReply != null)
                      _TileAction(label: l10n.commentReply, semantics: l10n.commentReplyTo(author), onPressed: onReply!),
                    if (onEdit != null)
                      _TileAction(label: l10n.commentEdit, semantics: l10n.commentEdit, onPressed: onEdit!),
                  ],
                ),
            ],
          ),
        ),
        if (onDelete != null)
          IconButton(
            tooltip: l10n.commentDelete,
            constraints: const BoxConstraints(minWidth: AppSizes.minTap, minHeight: AppSizes.minTap),
            icon: Icon(Icons.delete_outline_rounded, color: c.fg3, size: AppSizes.iconMd),
            onPressed: onDelete,
          ),
      ],
    );

    return Padding(
      padding: EdgeInsetsDirectional.only(bottom: AppSpacing.md, start: depth > 0 ? AppSpacing.xxl : 0),
      child: muted ? Opacity(opacity: 0.6, child: content) : content,
    );
  }
}

/// زر نصّي صغير تحت التعليق (Reply / Edit) - هدف لمس 48 dp
class _TileAction extends StatelessWidget {
  const _TileAction({required this.label, required this.semantics, required this.onPressed});

  final String label;
  final String semantics;
  final VoidCallback onPressed;

  @override
  Widget build(BuildContext context) {
    return TextButton(
      style: TextButton.styleFrom(
        minimumSize: const Size(AppSizes.minTap, AppSizes.minTap),
        padding: const EdgeInsets.symmetric(horizontal: AppSpacing.xs),
        foregroundColor: context.colors.fg2,
        textStyle: context.textTheme.labelLarge,
      ),
      onPressed: onPressed,
      // القارئ بيسمع "Reply to Sara" بدل "Reply" بس
      child: Text(label, semanticsLabel: semantics),
    );
  }
}

/// حقل كتابة التعليق + زر الإرسال (معطّل وهو فاضي أو عم يبعت). R6a-news:
/// فوقه سطر "Replying to …" / "Editing your comment" مع زر إلغاء.
class _Composer extends ConsumerStatefulWidget {
  const _Composer({
    super.key,
    required this.thread,
    required this.mode,
    required this.maxLength,
    required this.onDone,
  });

  final CommentThread thread;
  final _ComposeMode mode;
  final int maxLength;

  /// خلص الرد / التعديل (أو انلغى) → رجوع لتعليق جديد
  final VoidCallback onDone;

  @override
  ConsumerState<_Composer> createState() => _ComposerState();
}

class _ComposerState extends ConsumerState<_Composer> {
  final _controller = TextEditingController();
  final _focus = FocusNode();
  bool _sending = false;

  /// المسودة قبل ما يبلّش تعديل (بترجع لما يخلص / يلغي)
  String? _draftBeforeEdit;

  @override
  void dispose() {
    _controller.dispose();
    _focus.dispose();
    super.dispose();
  }

  void onModeChanged(_ComposeMode mode) {
    switch (mode) {
      case _Editing(:final comment):
        _draftBeforeEdit ??= _controller.text;
        _controller.text = comment.body;
        _focus.requestFocus();
      case _ReplyTo():
        _restoreDraft();
        _focus.requestFocus();
      case _NewComment():
        _restoreDraft();
    }
    setState(() {});
  }

  void _restoreDraft() {
    final draft = _draftBeforeEdit;
    if (draft == null) return;
    _draftBeforeEdit = null;
    _controller.text = draft;
  }

  Future<void> _send() async {
    if (_sending || _controller.text.trim().isEmpty) return;
    setState(() => _sending = true);
    final vm = ref.read(commentsViewModelProvider(widget.thread).notifier);
    final mode = widget.mode;
    try {
      final ok = switch (mode) {
        _Editing(:final comment) => await vm.edit(comment.id, _controller.text),
        _ReplyTo(:final comment) => await vm.add(_controller.text, parentId: comment.parentId ?? comment.id),
        _NewComment() => await vm.add(_controller.text),
      };
      if (ok) {
        AppHaptics.confirm();
        _draftBeforeEdit = null;
        _controller.clear();
        if (mode is _Editing && mounted) {
          final l10n = AppLocalizations.of(context)!;
          ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(l10n.commentUpdated)));
        }
        if (mode is! _NewComment) widget.onDone();
      }
    } catch (error) {
      // المسودة بتضل بالخانة (بتنمسح بس لما ينبعت)
      if (mounted) {
        final l10n = AppLocalizations.of(context)!;
        ScaffoldMessenger.of(context)
          ..hideCurrentSnackBar()
          ..showSnackBar(SnackBar(content: Text(commentErrorTextFor(l10n, error, widget.thread.target))));
      }
    } finally {
      if (mounted) setState(() => _sending = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final c = context.colors;
    final text = context.textTheme;
    final l10n = AppLocalizations.of(context)!;
    final gutter = AppSpacing.gutter(context);
    final canSend = !_sending && _controller.text.trim().isNotEmpty;
    final mode = widget.mode;
    final editing = mode is _Editing;
    final (String? banner, String? cancel) = switch (mode) {
      _ReplyTo(:final comment) => (
          l10n.commentReplyingTo(comment.isOwn ? l10n.commentAuthorYou : comment.author),
          l10n.commentCancelReply,
        ),
      _Editing() => (l10n.commentEditing, l10n.commentCancelEdit),
      _NewComment() => (null, null),
    };

    return DecoratedBox(
      decoration: BoxDecoration(
        color: c.sheet,
        border: Border(top: BorderSide(color: c.hairline)),
      ),
      child: SafeArea(
        top: false,
        child: Padding(
          padding: EdgeInsetsDirectional.fromSTEB(gutter, AppSpacing.xs, gutter - AppSpacing.xs, AppSpacing.xs),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              if (banner != null)
                Row(
                  children: [
                    Icon(editing ? Icons.edit_outlined : Icons.reply_rounded, size: AppSizes.iconSm, color: c.fg3),
                    const SizedBox(width: AppSpacing.xs),
                    Expanded(
                      child: Semantics(
                        liveRegion: true,
                        child: Text(banner, style: text.bodySmall),
                      ),
                    ),
                    IconButton(
                      tooltip: cancel,
                      constraints: const BoxConstraints(minWidth: AppSizes.minTap, minHeight: AppSizes.minTap),
                      icon: Icon(Icons.close_rounded, size: AppSizes.iconMd, color: c.fg3),
                      onPressed: _sending ? null : widget.onDone,
                    ),
                  ],
                ),
              Row(
                crossAxisAlignment: CrossAxisAlignment.end,
                children: [
                  Expanded(
                    child: TextField(
                      controller: _controller,
                      focusNode: _focus,
                      enabled: !_sending,
                      minLines: 1,
                      maxLines: 4,
                      maxLength: widget.maxLength,
                      textCapitalization: TextCapitalization.sentences,
                      decoration: InputDecoration(hintText: l10n.commentHint, hintMaxLines: 3, counterText: ''),
                      onChanged: (_) => setState(() {}),
                    ),
                  ),
                  const SizedBox(width: AppSpacing.xxs),
                  IconButton(
                    tooltip: editing ? l10n.commentSave : l10n.commentSend,
                    constraints: const BoxConstraints(minWidth: AppSizes.minTap, minHeight: AppSizes.minTap),
                    onPressed: canSend ? _send : null,
                    icon: _sending
                        ? SizedBox.square(
                            dimension: AppSizes.iconMd,
                            child: CircularProgressIndicator(strokeWidth: 2, color: c.fg2),
                          )
                        : Icon(
                            editing ? Icons.check_rounded : Icons.send_rounded,
                            color: canSend ? c.accent : c.fgDisabled,
                          ),
                  ),
                ],
              ),
            ],
          ),
        ),
      ),
    );
  }
}

class _SkeletonComment extends StatelessWidget {
  const _SkeletonComment();

  @override
  Widget build(BuildContext context) {
    return const Padding(
      padding: EdgeInsets.only(bottom: AppSpacing.md),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Skeleton(width: AppSpacing.xxl, height: AppSpacing.xxl, radius: AppRadii.pillAll),
          SizedBox(width: AppSpacing.sm),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Skeleton(width: AppSpacing.huge * 2),
                SizedBox(height: AppSpacing.xs),
                Skeleton(height: AppSpacing.sm),
              ],
            ),
          ),
        ],
      ),
    );
  }
}
