import 'package:flutter/material.dart';
import 'package:flutter/semantics.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/data/network_status.dart';
import '../../../core/format/formatters.dart';
import '../../../core/theme/theme_context.dart';
import '../../../core/widgets/app_button.dart';
import '../../../core/widgets/feedback_states.dart';
import '../../../core/widgets/page_header.dart';
import '../../../l10n/app_localizations.dart';
import '../../profile/widgets/profile_identity_card.dart';
import '../data/experts_repository.dart';
import '../models/chat_message.dart';
import '../models/expert.dart';
import '../view_models/expert_chat_view_model.dart';
import '../widgets/chat_bubble.dart';

/// محادثة خبير (R6c، الخادم دايمًا).
///
/// - المشترك: من زر "Chat" بملف الخبير / بطاقة الاشتراك ([ChatTarget.expert]).
///   الخبير: من لوحته، وأي حدا من إشعار `chat_message` ([ChatTarget.conversation]).
/// - فوق: رجوع + الطرف التاني + "يكتب…"، وتحته سطر ثابت "Experts share opinions,
///   not financial advice. Not a broker.". بالنص الرسائل (الأحدث تحت، الأقدم
///   بالسكرول لفوق)، وتحت حقل الكتابة (مفتوحة) أو ملاحظة "للقراءة بس".
/// - مقفولة: "Chat is included in <plans>" (أو ما في خطة فيها محادثة).
/// - بدون اتصال: ما في إرسال، السبب مكتوب، والمسودة بتضل.
/// - حظر: قائمة "خيارات" بالرأس (Block chat بتأكيد / Unblock). محظورة = بانر بدل
///   حقل الكتابة ("You blocked this chat · Unblock" أو "blocked by the other side").
///   الحظر غير الاشتراك: ما بيلمس الاشتراكات ولا الدفع.
class ExpertChatScreen extends ConsumerStatefulWidget {
  const ExpertChatScreen({super.key, required this.target});

  final ChatTarget target;

  @override
  ConsumerState<ExpertChatScreen> createState() => _ExpertChatScreenState();
}

class _ExpertChatScreenState extends ConsumerState<ExpertChatScreen> {
  final _draft = TextEditingController();
  final _scroll = ScrollController();
  bool _showLatest = false;

  @override
  void initState() {
    super.initState();
    _scroll.addListener(() {
      final show = _scroll.hasClients && _scroll.offset > 240;
      if (show != _showLatest) setState(() => _showLatest = show);
    });
  }

  @override
  void dispose() {
    _draft.dispose();
    _scroll.dispose();
    super.dispose();
  }

  AutoDisposeFamilyAsyncNotifierProvider<ExpertChatViewModel, ExpertChatState, ChatTarget> get _provider =>
      expertChatViewModelProvider(widget.target);

  ExpertChatViewModel get _vm => ref.read(_provider.notifier);

  void _toLatest() {
    if (!_scroll.hasClients) return;
    if (context.reduceMotion) {
      _scroll.jumpTo(0);
    } else {
      _scroll.animateTo(0, duration: AppMotion.medium, curve: AppMotion.out);
    }
  }

  // مهذّب (polite): ما بيقطع القارئ
  void _announce(String message) =>
      SemanticsService.sendAnnouncement(View.of(context), message, Directionality.of(context));

  void _snack(String message) => ScaffoldMessenger.of(context)
    ..hideCurrentSnackBar()
    ..showSnackBar(SnackBar(content: Text(message)));

  void _send() {
    switch (_vm.send(_draft.text)) {
      case ChatSendResult.accepted:
        AppHaptics.selection();
        _draft.clear();
        setState(() {});
        WidgetsBinding.instance.addPostFrameCallback((_) {
          if (mounted) _toLatest();
        });
      case ChatSendResult.offline:
        // السطر تحت ظاهر أصلًا؛ المسودة بتضل
        _announce(AppLocalizations.of(context)!.chatOffline);
      case ChatSendResult.ignored || ChatSendResult.locked:
        break;
    }
  }

  void _retry(String clientId) {
    if (_vm.retry(clientId) == ChatSendResult.offline) _announce(AppLocalizations.of(context)!.chatOffline);
  }

  void _result(ChatActionResult result) {
    if (!mounted) return;
    final l10n = AppLocalizations.of(context)!;
    switch (result) {
      case ChatActionResult.done:
        break;
      case ChatActionResult.offline:
        _snack(l10n.chatActionOffline);
      case ChatActionResult.notAllowed:
        _snack(l10n.chatEditExpired);
      case ChatActionResult.failed:
        _snack(l10n.chatActionFailed);
    }
  }

  /// "Block chat" بعد التأكيد (ولا طرف بيبعت لحد ما يلي حظر يلغي)
  Future<void> _block() async {
    final l10n = AppLocalizations.of(context)!;
    final c = context.colors;
    final confirmed = await showDialog<bool>(
      context: context,
      animationStyle: context.reduceMotion ? AnimationStyle.noAnimation : null,
      builder: (dialog) => AlertDialog(
        title: Text(l10n.chatBlockTitle),
        content: Text(l10n.chatBlockBody),
        actions: [
          TextButton(onPressed: () => Navigator.of(dialog).pop(false), child: Text(l10n.cancel)),
          TextButton(
            style: TextButton.styleFrom(foregroundColor: c.danger),
            onPressed: () => Navigator.of(dialog).pop(true),
            child: Text(l10n.chatBlockConfirm),
          ),
        ],
      ),
    );
    if (confirmed != true || !mounted) return;
    _blockResult(await _vm.block(), done: l10n.chatBlockedDone);
  }

  Future<void> _unblock() async {
    final l10n = AppLocalizations.of(context)!;
    _blockResult(await _vm.unblock(), done: l10n.chatUnblockedDone);
  }

  void _blockResult(ChatActionResult result, {required String done}) {
    if (!mounted) return;
    final l10n = AppLocalizations.of(context)!;
    switch (result) {
      case ChatActionResult.done:
        // البانر نفسه بيبيّن التغيير (snackbar كانت رح تغطّي زر "Unblock")؛ للقارئ إعلان
        AppHaptics.confirm();
        _announce(done);
      case ChatActionResult.offline:
        _snack(l10n.chatActionOffline);
      case ChatActionResult.notAllowed:
        _snack(l10n.chatUnblockNotAllowed);
      case ChatActionResult.failed:
        _snack(l10n.chatActionFailed);
    }
  }

  /// قائمة الرأس: Block (مش محظورة) / Unblock (إنت حظرت). الطرف التاني حظر،
  /// أدمن، أو مقفولة = ما في قائمة.
  Widget? _menu(ExpertChatState? state) {
    final conversation = state?.conversation;
    if (state == null || conversation == null || state.access == ChatAccess.locked) return null;
    if (conversation.myRole == ChatRole.admin || conversation.blockedByOther) return null;
    final l10n = AppLocalizations.of(context)!;
    final c = context.colors;
    final blocked = conversation.blockedByMe;
    return PopupMenuButton<VoidCallback>(
      tooltip: l10n.chatOptions,
      icon: Icon(Icons.more_vert_rounded, color: c.fg3),
      onSelected: (action) => action(),
      itemBuilder: (context) => [
        PopupMenuItem(
          value: blocked ? _unblock : _block,
          child: Row(
            children: [
              Icon(
                blocked ? Icons.lock_open_rounded : Icons.block_rounded,
                size: AppSizes.iconMd,
                color: blocked ? c.fg2 : c.danger,
              ),
              const SizedBox(width: AppSpacing.sm),
              Flexible(child: Text(blocked ? l10n.chatUnblock : l10n.chatBlock)),
            ],
          ),
        ),
      ],
    );
  }

  /// ضغطة طويلة على رسالتك: Edit (بالمدة بس) و Delete
  Future<void> _options(ChatMessage message) async {
    final l10n = AppLocalizations.of(context)!;
    final c = context.colors;
    final canEdit = _vm.canEdit(message);
    final choice = await showModalBottomSheet<String>(
      context: context,
      showDragHandle: true,
      sheetAnimationStyle: context.reduceMotion ? AnimationStyle.noAnimation : null,
      builder: (sheet) => SafeArea(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            if (canEdit)
              ListTile(
                minTileHeight: AppSizes.minTap,
                leading: const Icon(Icons.edit_outlined),
                title: Text(l10n.chatEdit),
                onTap: () => Navigator.of(sheet).pop('edit'),
              ),
            ListTile(
              minTileHeight: AppSizes.minTap,
              leading: Icon(Icons.delete_outline_rounded, color: c.danger),
              title: Text(l10n.chatDelete, style: TextStyle(color: c.danger)),
              onTap: () => Navigator.of(sheet).pop('delete'),
            ),
            const SizedBox(height: AppSpacing.sm),
          ],
        ),
      ),
    );
    if (!mounted) return;
    if (choice == 'edit') await _edit(message);
    if (choice == 'delete') await _delete(message);
  }

  Future<void> _edit(ChatMessage message) async {
    // الـ controller تبع الـ dialog نفسه (بينحذف بعد ما يخلص خروجه، مش قبل)
    final text = await showDialog<String>(
      context: context,
      animationStyle: context.reduceMotion ? AnimationStyle.noAnimation : null,
      builder: (_) => _EditDialog(initial: message.body, counter: _counter),
    );
    if (text == null || !mounted) return;
    _result(await _vm.edit(message.id, text));
  }

  /// تأكيد بـ dialog، بلا Undo (الحذف عالخادم نهائي)
  Future<void> _delete(ChatMessage message) async {
    final l10n = AppLocalizations.of(context)!;
    final c = context.colors;
    final confirmed = await showDialog<bool>(
      context: context,
      animationStyle: context.reduceMotion ? AnimationStyle.noAnimation : null,
      builder: (dialog) => AlertDialog(
        title: Text(l10n.chatDeleteTitle),
        content: Text(l10n.chatDeleteBody),
        actions: [
          TextButton(onPressed: () => Navigator.of(dialog).pop(false), child: Text(l10n.cancel)),
          TextButton(
            style: TextButton.styleFrom(foregroundColor: c.danger),
            onPressed: () => Navigator.of(dialog).pop(true),
            child: Text(l10n.chatDelete),
          ),
        ],
      ),
    );
    if (confirmed != true || !mounted) return;
    final result = await _vm.delete(message.id);
    _result(result == ChatActionResult.notAllowed ? ChatActionResult.failed : result);
  }

  // العدّاد بيطلع بس قرب الحد
  static Widget? _counter(BuildContext context, {required int currentLength, required bool isFocused, int? maxLength}) =>
      maxLength != null && currentLength >= maxLength - 100
          ? Text(
              AppLocalizations.of(context)!.chatCount('$currentLength', '$maxLength'),
              style: context.textTheme.bodySmall,
            )
          : null;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final expertId = widget.target.expertId;
    final expertAsync = expertId == null ? null : ref.watch(expertByIdProvider(expertId));
    final expert = expertAsync?.valueOrNull;
    final chat = ref.watch(_provider);
    final state = chat.valueOrNull;
    final conversation = state?.conversation;
    final otherName = switch (conversation) {
      final c? when c.otherName.isNotEmpty => c.otherName,
      final c? when c.myRole == ChatRole.expert => l10n.chatSubscriberFallback,
      _ => expert?.name ?? '',
    };

    // رسالة جديدة من الطرف التاني بتنقرا للقارئ (مهذّب)
    ref.listen(_provider.select((s) => s.valueOrNull?.messages), (previous, next) {
      if (previous == null || next == null || next.isEmpty) return;
      final known = {for (final m in previous) m.id};
      final last = next.last;
      if (last.fromMe || last.deleted || known.contains(last.id)) return;
      _announce(l10n.chatMessageTheirs(otherName, Formatters.clock(last.createdAt.toLocal()), last.body));
    });

    final Widget body;
    if (expertAsync != null && expertAsync.hasError && expert == null) {
      body = _centered(ErrorState(onRetry: () => ref.invalidate(expertDetailProvider(expertId!))));
    } else if (expertAsync != null && expertAsync.hasValue && expert == null) {
      body = _centered(EmptyState(icon: Icons.person_off_outlined, title: l10n.chatNotFound));
    } else if (expertAsync != null && expert == null) {
      body = const _ChatSkeleton();
    } else {
      body = chat.when(
        skipLoadingOnRefresh: false,
        loading: () => const _ChatSkeleton(),
        error: (error, _) => _centered(error is ChatOfflineException
            ? EmptyState(
                icon: Icons.cloud_off_outlined,
                title: l10n.offlineBannerTitle,
                message: l10n.chatOfflineBody,
                actionLabel: l10n.tryAgain,
                onAction: () => ref.invalidate(_provider),
              )
            : ErrorState(message: l10n.chatLoadError, onRetry: () => ref.invalidate(_provider))),
        data: (state) => state.access == ChatAccess.locked
            ? _centered(_locked(l10n, expert))
            : _messages(state, otherName),
      );
    }

    return Scaffold(
      body: SafeArea(
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            _Header(
              name: otherName,
              typing: state?.otherTyping ?? false,
              loading: otherName.isEmpty && (chat.isLoading || (expertAsync?.isLoading ?? false)),
              menu: _menu(state),
            ),
            const _Disclaimer(),
            Expanded(child: body),
            if (state?.access != ChatAccess.locked && conversation != null && conversation.blocked)
              // محظورة: بانر بدل حقل الكتابة (إلغاء الحظر ليلي حظر بس)
              _ReadOnlyNote(
                icon: Icons.block_rounded,
                text: conversation.blockedByMe ? l10n.chatBlockedByMe : l10n.chatBlockedByOther,
                actionLabel: conversation.blockedByMe ? l10n.chatUnblock : null,
                onAction: conversation.blockedByMe ? _unblock : null,
              )
            else if (state?.access == ChatAccess.open && conversation != null)
              _composer(otherName)
            else if (state?.access == ChatAccess.readOnly && conversation != null)
              _ReadOnlyNote(text: conversation.myRole == ChatRole.subscriber ? l10n.chatReadOnly : l10n.chatReadOnlyGeneric),
          ],
        ),
      ),
    );
  }

  /// مقفولة: الخطط يلي فيها محادثة (أو إنو ما في)؛ من إشعار / لوحة: ما في وصول
  Widget _locked(AppLocalizations l10n, Expert? expert) {
    if (expert == null) {
      return EmptyState(icon: Icons.lock_outline_rounded, title: l10n.chatNoAccess);
    }
    final plans = expert.plansWith('chat');
    return EmptyState(
      icon: Icons.lock_outline_rounded,
      title: l10n.chatLockedTitle(expert.name),
      message: expert.chatEnabled && plans.isNotEmpty
          ? l10n.chatIncludedIn(plans.map((p) => p.name).join(', '))
          : l10n.chatNotOffered(expert.name),
    );
  }

  Widget _centered(Widget child) => LayoutBuilder(
        builder: (context, constraints) => SingleChildScrollView(
          child: ConstrainedBox(
            constraints: BoxConstraints(minHeight: constraints.maxHeight),
            child: Center(child: child),
          ),
        ),
      );

  Widget _messages(ExpertChatState state, String otherName) {
    final l10n = AppLocalizations.of(context)!;
    final gutter = AppSpacing.gutter(context);
    final messages = state.messages;
    if (messages.isEmpty && !state.hasOlder) {
      return _centered(EmptyState(
        illustrated: true,
        icon: Icons.chat_bubble_outline_rounded,
        title: l10n.chatEmptyTitle,
        message: state.conversation?.myRole == ChatRole.subscriber ? l10n.chatEmptyBody(otherName) : null,
      ));
    }
    final lastMine = state.lastSentByMe;
    final top = state.hasOlder || state.olderFailed;
    return Stack(
      children: [
        ListView.separated(
          controller: _scroll,
          reverse: true,
          keyboardDismissBehavior: ScrollViewKeyboardDismissBehavior.onDrag,
          padding: EdgeInsets.fromLTRB(gutter, AppSpacing.md, gutter, AppSpacing.md),
          itemCount: messages.length + (top ? 1 : 0),
          separatorBuilder: (_, __) => const SizedBox(height: AppSpacing.sm),
          itemBuilder: (_, i) {
            if (i == messages.length) return _OlderRow(state: state, onLoad: _vm.loadOlder, onRetry: _vm.retryOlder);
            final m = messages[messages.length - 1 - i];
            final options = m.canDelete && state.access != ChatAccess.locked ? () => _options(m) : null;
            return ChatBubble(
              key: ValueKey(m.clientId ?? m.id),
              message: m,
              otherName: otherName,
              read: identical(m, lastMine) && state.isReadByOther(m),
              onRetry: m.clientId == null || state.access != ChatAccess.open ? null : () => _retry(m.clientId!),
              onOptions: options,
            );
          },
        ),
        if (_showLatest)
          PositionedDirectional(
            end: gutter,
            bottom: AppSpacing.sm,
            child: IconButton.filledTonal(
              tooltip: l10n.chatLatest,
              constraints: const BoxConstraints(minWidth: AppSizes.minTap, minHeight: AppSizes.minTap),
              icon: const Icon(Icons.arrow_downward_rounded),
              onPressed: _toLatest,
            ),
          ),
      ],
    );
  }

  Widget _composer(String otherName) {
    final c = context.colors;
    final l10n = AppLocalizations.of(context)!;
    final gutter = AppSpacing.gutter(context);
    final offline = ref.watch(networkStatusProvider) == NetworkStatus.offline;
    final canSend = !offline && _draft.text.trim().isNotEmpty;

    return DecoratedBox(
      decoration: BoxDecoration(color: c.canvas, border: Border(top: BorderSide(color: c.hairline))),
      child: Padding(
        padding: EdgeInsetsDirectional.fromSTEB(gutter, AppSpacing.xs, gutter - AppSpacing.sm, AppSpacing.xs),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            if (offline)
              Semantics(
                liveRegion: true,
                child: Padding(
                  padding: const EdgeInsetsDirectional.only(end: AppSpacing.sm, bottom: AppSpacing.xs),
                  child: Row(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Icon(Icons.cloud_off_outlined, size: AppSizes.iconSm, color: c.warning),
                      const SizedBox(width: AppSpacing.xs),
                      Expanded(child: Text(l10n.chatOffline, style: context.textTheme.bodySmall!.copyWith(color: c.fg))),
                    ],
                  ),
                ),
              ),
            Row(
              crossAxisAlignment: CrossAxisAlignment.end,
              children: [
                Expanded(
                  child: TextField(
                    controller: _draft,
                    minLines: 1,
                    maxLines: 5,
                    maxLength: kChatMessageMaxLength,
                    keyboardType: TextInputType.multiline,
                    textCapitalization: TextCapitalization.sentences,
                    decoration: InputDecoration(hintText: l10n.chatHint(otherName), hintMaxLines: 4),
                    buildCounter: _counter,
                    onChanged: (_) {
                      setState(() {});
                      if (_draft.text.trim().isNotEmpty) _vm.typing();
                    },
                  ),
                ),
                const SizedBox(width: AppSpacing.xxs),
                IconButton.filled(
                  tooltip: l10n.chatSend,
                  constraints: const BoxConstraints(minWidth: AppSizes.minTap, minHeight: AppSizes.minTap),
                  style: IconButton.styleFrom(
                    backgroundColor: c.primaryAction,
                    foregroundColor: c.onPrimaryAction,
                    disabledBackgroundColor: c.pressed,
                    disabledForegroundColor: c.fgDisabled,
                  ),
                  // السهم بيأشّر للأمام (بينعكس بالعربي)
                  icon: const Icon(Icons.send_rounded),
                  onPressed: canSend ? _send : null,
                ),
              ],
            ),
          ],
        ),
      ),
    );
  }
}

/// أعلى القائمة: تحميل الأقدم (مرة وحدة لما يبيّن هالسطر)، أو "Try again" بعد فشل
/// تعديل رسالة: نص + Save / Cancel
class _EditDialog extends StatefulWidget {
  const _EditDialog({required this.initial, required this.counter});

  final String initial;
  final InputCounterWidgetBuilder counter;

  @override
  State<_EditDialog> createState() => _EditDialogState();
}

class _EditDialogState extends State<_EditDialog> {
  late final TextEditingController _controller = TextEditingController(text: widget.initial);

  @override
  void dispose() {
    _controller.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    return AlertDialog(
      title: Text(l10n.chatEditTitle),
      content: TextField(
        controller: _controller,
        autofocus: true,
        minLines: 1,
        maxLines: 6,
        maxLength: kChatMessageMaxLength,
        keyboardType: TextInputType.multiline,
        buildCounter: widget.counter,
      ),
      actions: [
        TextButton(onPressed: () => Navigator.of(context).pop(), child: Text(l10n.cancel)),
        TextButton(onPressed: () => Navigator.of(context).pop(_controller.text), child: Text(l10n.save)),
      ],
    );
  }
}

class _OlderRow extends StatelessWidget {
  const _OlderRow({required this.state, required this.onLoad, required this.onRetry});

  final ExpertChatState state;
  final Future<void> Function() onLoad;
  final Future<void> Function() onRetry;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    if (state.olderFailed) {
      return Column(
        children: [
          Text(l10n.chatOlderError, style: context.textTheme.bodySmall, textAlign: TextAlign.center),
          AppButton.ghost(label: l10n.tryAgain, icon: Icons.refresh_rounded, compact: true, onPressed: onRetry),
        ],
      );
    }
    // السطر انبنى = وصلت لفوق: الصفحة الأقدم (الـ ViewModel بيمنع التكرار)
    if (!state.loadingOlder) WidgetsBinding.instance.addPostFrameCallback((_) => onLoad());
    return Semantics(
      label: l10n.chatLoadingOlder,
      child: const SizedBox(
        height: AppSizes.minTap,
        child: Center(child: SizedBox.square(dimension: 20, child: CircularProgressIndicator(strokeWidth: 2))),
      ),
    );
  }
}

/// رجوع + صورة الطرف التاني + اسمه + "يكتب…"
class _Header extends StatelessWidget {
  const _Header({required this.name, required this.typing, required this.loading, this.menu});

  final String name;
  final bool typing;
  final bool loading;

  /// قائمة "خيارات المحادثة" (حظر / إلغاء)
  final Widget? menu;

  @override
  Widget build(BuildContext context) {
    final gutter = AppSpacing.gutter(context);
    final l10n = AppLocalizations.of(context)!;
    return Padding(
      padding: EdgeInsetsDirectional.fromSTEB(gutter - AppSpacing.sm, AppSpacing.xs, gutter, AppSpacing.xs),
      child: Row(
        children: [
          const PageBackButton(),
          const SizedBox(width: AppSpacing.xxs),
          if (name.isNotEmpty) ...[
            ExcludeSemantics(child: ProfileAvatar(name: name, path: null, size: 40)),
            const SizedBox(width: AppSpacing.sm),
          ],
          Expanded(
            child: loading
                ? const Align(alignment: AlignmentDirectional.centerStart, child: Skeleton(width: 140, height: 20))
                : Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      if (name.isNotEmpty) Semantics(header: true, child: Text(name, style: context.textTheme.titleMedium)),
                      Semantics(
                        liveRegion: true,
                        label: typing ? l10n.chatTypingLabel(name) : '',
                        excludeSemantics: true,
                        child: AnimatedSwitcher(
                          duration: context.reduceMotion ? Duration.zero : AppMotion.fast,
                          child: typing
                              ? Text(
                                  l10n.chatTyping,
                                  key: const ValueKey('typing'),
                                  style: context.textTheme.bodySmall!.copyWith(color: context.colors.fg2),
                                )
                              : const SizedBox.shrink(key: ValueKey('idle')),
                        ),
                      ),
                    ],
                  ),
          ),
          if (menu case final menu?) menu,
        ],
      ),
    );
  }
}

/// سطر ثابت تحت الرأس: آراء، مش نصيحة مالية، ومش وسيط
class _Disclaimer extends StatelessWidget {
  const _Disclaimer();

  @override
  Widget build(BuildContext context) {
    final c = context.colors;
    final gutter = AppSpacing.gutter(context);
    return ColoredBox(
      color: c.inset,
      child: Padding(
        padding: EdgeInsets.symmetric(horizontal: gutter, vertical: AppSpacing.xs),
        child: Row(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Icon(Icons.info_outline_rounded, size: AppSizes.iconSm, color: c.fg3),
            const SizedBox(width: AppSpacing.xs),
            Expanded(child: Text(AppLocalizations.of(context)!.chatDisclaimer, style: context.textTheme.bodySmall)),
          ],
        ),
      ),
    );
  }
}

/// بدل حقل الكتابة: المحادثة للقراءة بس (الاشتراك خلص، أو محظورة / مسكّرة).
/// [actionLabel] = زر تحت النص (محظورة من جهتك: "Unblock").
class _ReadOnlyNote extends StatelessWidget {
  const _ReadOnlyNote({required this.text, this.icon = Icons.lock_outline_rounded, this.actionLabel, this.onAction});

  final String text;
  final IconData icon;
  final String? actionLabel;
  final VoidCallback? onAction;

  @override
  Widget build(BuildContext context) {
    final c = context.colors;
    final gutter = AppSpacing.gutter(context);
    return DecoratedBox(
      decoration: BoxDecoration(color: c.canvas, border: Border(top: BorderSide(color: c.hairline))),
      child: Padding(
        padding: EdgeInsets.symmetric(horizontal: gutter, vertical: AppSpacing.md),
        child: Row(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Icon(icon, size: AppSizes.iconMd, color: c.fg2),
            const SizedBox(width: AppSpacing.xs),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Semantics(
                    liveRegion: true,
                    child: Text(text, style: context.textTheme.bodyMedium!.copyWith(color: c.fg)),
                  ),
                  if (actionLabel case final label?)
                    AppButton.ghost(label: label, icon: Icons.lock_open_rounded, compact: true, onPressed: onAction),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }
}

/// تحميل: فقاعات محجوزة (الطرف التاني / إنت بالتناوب)
class _ChatSkeleton extends StatelessWidget {
  const _ChatSkeleton();

  @override
  Widget build(BuildContext context) {
    final gutter = AppSpacing.gutter(context);
    final width = MediaQuery.sizeOf(context).width;
    return LoadingRegion(
      child: ListView(
        reverse: true,
        physics: const NeverScrollableScrollPhysics(),
        padding: EdgeInsets.fromLTRB(gutter, AppSpacing.md, gutter, AppSpacing.md),
        children: [
          for (final (i, factor) in [0.55, 0.7, 0.45].indexed) ...[
            if (i > 0) const SizedBox(height: AppSpacing.sm),
            Align(
              alignment: i.isEven ? AlignmentDirectional.centerEnd : AlignmentDirectional.centerStart,
              child: Skeleton(width: width * factor, height: AppSpacing.huge + AppSpacing.xs, radius: AppRadii.heroCard),
            ),
          ],
        ],
      ),
    );
  }
}
