import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/theme/theme_context.dart';
import '../../../core/widgets/app_button.dart';
import '../../../l10n/app_localizations.dart';
import '../../../models/user_model.dart';
import '../../auth/auth_state.dart';
import '../../markets/data/instrument_resolver.dart';
import '../../markets/models/market_models.dart';
import '../data/posts_repository.dart';
import '../models/post.dart';
import '../post_error_text.dart';
import '../view_models/posts_view_model.dart';

/// الأدوار يلي بتقدر تبعت `visibility: subscribers` (R6e، العقد: docs/news-posts.md
/// "experts only; 422 for other roles"؛ المحلّل والأدمن لأ). غيرهم ما بيشوفوا
/// "Subscribers only" أبدًا (مش حتى معطّل).
const Set<UserRole> kSubscriberPostRoles = {UserRole.expert};

bool canPostForSubscribers(UserRole? role) => role != null && kSubscriberPostRoles.contains(role);

/// "New post" بـ bottom sheet (لكل حساب مسجّل، D0b): النص (لحد [kPostMaxLength]
/// حرف، العدّاد ظاهر)، أداة اختيارية من الأدوات الحقيقية بس (الـ resolver: الخادم
/// بدو UUID؛ الأزواج المحاكاة ما بتنعرض، ولا أداة حقيقية = ما في قسم)، "Subscribers
/// only" للخبير بس (D6 4)، وزر "Post" معطّل وهو فاضي. الفشل (403 / 429 / 422 /
/// بدون اتصال) بيطلع تحت النص والنص بيضل. بيرجّع true لما ينشر.
Future<bool?> showNewPostSheet(BuildContext context) {
  AppHaptics.light();
  return showModalBottomSheet<bool>(
    useRootNavigator: true,
    context: context,
    sheetAnimationStyle: context.reduceMotion ? AnimationStyle.noAnimation : null,
    isScrollControlled: true,
    useSafeArea: true,
    showDragHandle: true,
    builder: (context) => Padding(
      padding: EdgeInsets.only(bottom: MediaQuery.viewInsetsOf(context).bottom),
      child: const _NewPostSheet(),
    ),
  );
}

/// "Edit post": نفس الـ composer معبّى بالمنشور، بيبعت الحقول المتغيّرة بس
/// ([PostChanges]). بدون سحب للإغلاق (السحب بيتخطّى السؤال): الرجوع / الضغط
/// برّا / زر الإغلاق بيسألوا "Discard changes?" إذا في تعديل ما انحفظ. 403 =
/// "انتهت مدة التعديل" (رسالة هادية) والحفظ بيتعطّل. بيرجّع true لما ينحفظ.
Future<bool?> showEditPostSheet(BuildContext context, Post post) {
  AppHaptics.light();
  return showModalBottomSheet<bool>(
    useRootNavigator: true,
    context: context,
    sheetAnimationStyle: context.reduceMotion ? AnimationStyle.noAnimation : null,
    isScrollControlled: true,
    useSafeArea: true,
    enableDrag: false,
    showDragHandle: false,
    builder: (context) => Padding(
      padding: EdgeInsets.only(bottom: MediaQuery.viewInsetsOf(context).bottom),
      child: _NewPostSheet(editing: post),
    ),
  );
}

class _NewPostSheet extends ConsumerStatefulWidget {
  const _NewPostSheet({this.editing});

  /// null = منشور جديد
  final Post? editing;

  @override
  ConsumerState<_NewPostSheet> createState() => _NewPostSheetState();
}

class _NewPostSheetState extends ConsumerState<_NewPostSheet> {
  final _body = TextEditingController();
  /// الأداة المختارة (حقيقية، من الـ resolver)
  ResolvedInstrument? _instrument;
  bool _subscribersOnly = false;
  bool _posting = false;
  String? _error;

  /// التعديل: كبس على شارة أداة (غير هيك الأداة الأصلية بتضل، حتى لو برّا الكاتالوج)
  bool _instrumentTouched = false;

  /// التعديل: الخادم رجّع 403 (انتهت المدة) - الرسالة هادية والحفظ معطّل
  bool _expired = false;

  Post? get _editing => widget.editing;

  /// منشور من الويب ممكن يكون أطول من حدّ الموبايل: التعديل بيقبل طوله الأصلي
  int get _maxLength => switch (_editing) {
        final post? when post.body.length > kPostMaxLength => post.body.length,
        _ => kPostMaxLength,
      };

  @override
  void initState() {
    super.initState();
    if (_editing case final post?) {
      _body.text = post.body;
      _subscribersOnly = post.visibility == PostVisibility.subscribers;
    }
  }

  @override
  void dispose() {
    _body.dispose();
    super.dispose();
  }

  bool get _canPost =>
      !_posting &&
      !_expired &&
      _body.text.trim().isNotEmpty &&
      _body.text.trim().length <= _maxLength &&
      (_editing == null || !_changes().isEmpty);

  /// شو تغيّر عن المنشور الأصلي. العنوان بيتبع أول سطر بس إذا المنشور من التطبيق
  /// (عنوانه = أول سطر)؛ عنوان منفصل (من الويب) ما بيتغيّر.
  PostChanges _changes() {
    final post = _editing!;
    final body = _body.text.trim();
    final bodyChanged = body != post.body.trim();
    final derivedTitle = !post.showsTitle && postTitleFrom(body) != post.title.trim();
    final expert = canPostForSubscribers(ref.read(currentUserRoleProvider));
    final visibility = expert && _subscribersOnly ? PostVisibility.subscribers : PostVisibility.public;
    final instrumentChanged = _instrumentTouched && _instrument?.id != post.instrumentId;
    return PostChanges(
      body: bodyChanged ? body : null,
      title: bodyChanged && derivedTitle ? postTitleFrom(body) : null,
      instrumentChanged: instrumentChanged,
      instrumentId: instrumentChanged ? _instrument?.id : null,
      visibility: expert && visibility != post.visibility ? visibility : null,
    );
  }

  bool get _dirty => _editing != null && !_changes().isEmpty;

  Future<bool> _confirmDiscard() async {
    final l10n = AppLocalizations.of(context)!;
    final discard = await showDialog<bool>(
      context: context,
      animationStyle: context.reduceMotion ? AnimationStyle.noAnimation : null,
      builder: (dialogContext) => AlertDialog(
        title: Text(l10n.postDiscardEditsTitle),
        content: Text(l10n.postDiscardEditsBody),
        actions: [
          TextButton(onPressed: () => Navigator.of(dialogContext).pop(false), child: Text(l10n.keepEditing)),
          TextButton(onPressed: () => Navigator.of(dialogContext).pop(true), child: Text(l10n.discard)),
        ],
      ),
    );
    return discard ?? false;
  }

  Future<void> _save() async {
    final post = _editing!;
    if (!_canPost) return;
    final l10n = AppLocalizations.of(context)!;
    setState(() {
      _posting = true;
      _error = null;
    });
    try {
      final saved = await ref.read(postsViewModelProvider.notifier).edit(post.id, _changes());
      if (!mounted) return;
      if (saved != null) {
        AppHaptics.confirm();
        // pop مش maybePop: الـ PopScope لسّا شايف تعديل ما انحفظ وكان رح يسأل "تجاهل؟"
        Navigator.of(context).pop(true);
        return;
      }
    } catch (error) {
      if (mounted) {
        setState(() {
          _expired = isPostEditExpired(error);
          _error = postErrorText(l10n, error, editing: true);
        });
      }
    }
    if (mounted) setState(() => _posting = false);
  }

  Future<void> _submit() async {
    if (_editing != null) return _save();
    if (!_canPost) return;
    final l10n = AppLocalizations.of(context)!;
    setState(() {
      _posting = true;
      _error = null;
    });
    final expert = canPostForSubscribers(ref.read(currentUserRoleProvider));
    try {
      final ok = await ref.read(postsViewModelProvider.notifier).create(
            _body.text,
            instrumentId: _instrument?.id,
            visibility: expert && _subscribersOnly ? PostVisibility.subscribers : PostVisibility.public,
          );
      if (!mounted) return;
      if (ok) {
        AppHaptics.confirm();
        Navigator.of(context).pop(true);
        return;
      }
    } catch (error) {
      if (mounted) setState(() => _error = postErrorText(l10n, error, creating: true));
    }
    if (mounted) setState(() => _posting = false);
  }

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final c = context.colors;
    final text = context.textTheme;
    final gutter = AppSpacing.gutter(context);
    final me = ref.watch(postAuthorProvider);
    final expert = canPostForSubscribers(ref.watch(currentUserRoleProvider));
    // أدوات الخادم بس (الذهب، G1)
    final resolved = ref.watch(resolvedInstrumentsProvider).valueOrNull ?? const <String, ResolvedInstrument>{};
    final instruments = [
      for (final symbol in kProductSymbols)
        if (resolved[symbol] case final r?) r,
    ];
    final editing = _editing;
    // التعديل: الأداة الأصلية مختارة لحد ما ينكبس على شارة
    final selectedSymbol = editing != null && !_instrumentTouched
        ? instruments.where((i) => i.id == editing.instrumentId).firstOrNull?.symbol
        : _instrument?.symbol;

    final content = SingleChildScrollView(
      padding: EdgeInsets.fromLTRB(gutter, editing == null ? 0 : AppSpacing.xs, gutter, AppSpacing.lg),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          if (editing == null)
            Semantics(header: true, child: Text(l10n.newPostTitle, style: text.titleLarge))
          else
            Row(
              children: [
                Expanded(child: Semantics(header: true, child: Text(l10n.editPostTitle, style: text.titleLarge))),
                IconButton(
                  tooltip: MaterialLocalizations.of(context).closeButtonTooltip,
                  icon: Icon(Icons.close_rounded, color: c.fg2),
                  onPressed: _posting ? null : () => Navigator.of(context).maybePop(),
                ),
              ],
            ),
          const SizedBox(height: AppSpacing.xxs),
          Text(l10n.newPostAs(me), style: text.bodyMedium),
          const SizedBox(height: AppSpacing.md),
          TextField(
            controller: _body,
            enabled: !_posting,
            autofocus: editing == null,
            minLines: 4,
            maxLines: 8,
            maxLength: _maxLength,
            textCapitalization: TextCapitalization.sentences,
            keyboardType: TextInputType.multiline,
            decoration: InputDecoration(
              labelText: l10n.newPostLabel,
              hintText: l10n.newPostHint,
              hintMaxLines: 3,
              alignLabelWithHint: true,
              floatingLabelBehavior: FloatingLabelBehavior.never,
            ),
            onChanged: (_) => setState(() => _error = null),
          ),
          if (_error case final error?) ...[
            const SizedBox(height: AppSpacing.xs),
            Semantics(
              liveRegion: true,
              child: Row(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  // انتهت مدة التعديل: هادية (مش خطأ أحمر)
                  _expired
                      ? Icon(Icons.schedule_rounded, size: AppSizes.iconMd, color: c.fg2)
                      : Icon(Icons.error_outline_rounded, size: AppSizes.iconMd, color: c.danger),
                  const SizedBox(width: AppSpacing.xs),
                  Expanded(child: Text(error, style: text.bodyMedium!.copyWith(color: c.fg))),
                ],
              ),
            ),
          ],
          if (instruments.isNotEmpty) ...[
            const SizedBox(height: AppSpacing.md),
            Text(l10n.newPostInstrument, style: text.labelLarge),
            const SizedBox(height: AppSpacing.xs),
            Wrap(
              spacing: AppSpacing.xs,
              runSpacing: AppSpacing.xs,
              children: [
                for (final instrument in instruments)
                  ChoiceChip(
                    label: Text(instrument.symbol, textDirection: TextDirection.ltr),
                    selected: selectedSymbol == instrument.symbol,
                    showCheckmark: false,
                    materialTapTargetSize: MaterialTapTargetSize.padded,
                    onSelected: _posting
                        ? null
                        : (selected) {
                            AppHaptics.selection();
                            // ضغطة تانية عالمختار بتشيله (الأداة اختيارية)
                            setState(() {
                              _instrumentTouched = true;
                              _instrument = selected ? instrument : null;
                              _error = null;
                            });
                          },
                  ),
              ],
            ),
          ],
          if (expert) ...[
            const SizedBox(height: AppSpacing.sm),
            SwitchListTile(
              contentPadding: EdgeInsets.zero,
              secondary: Icon(Icons.lock_outline_rounded, color: c.fg2),
              title: Text(l10n.newPostSubscribersOnly),
              subtitle: Text(l10n.newPostSubscribersOnlyHint),
              value: _subscribersOnly,
              onChanged: _posting
                  ? null
                  : (value) {
                      AppHaptics.selection();
                      setState(() {
                        _subscribersOnly = value;
                        _error = null;
                      });
                    },
            ),
          ],
          const SizedBox(height: AppSpacing.md),
          if (!(expert && _subscribersOnly))
            Row(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Padding(
                  padding: const EdgeInsets.only(top: 1),
                  child: Icon(Icons.public_rounded, size: AppSizes.iconSm, color: c.fg3),
                ),
                const SizedBox(width: AppSpacing.xs),
                Expanded(child: Text(l10n.newPostNote, style: text.bodySmall)),
              ],
            ),
          const SizedBox(height: AppSpacing.xs),
          Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Padding(
                padding: const EdgeInsets.only(top: 1),
                child: Icon(Icons.info_outline_rounded, size: AppSizes.iconSm, color: c.fg3),
              ),
              const SizedBox(width: AppSpacing.xs),
              Expanded(child: Text(l10n.newPostNotAdvice, style: text.bodySmall)),
            ],
          ),
          const SizedBox(height: AppSpacing.lg),
          AppButton(
            label: editing == null ? l10n.postAction : l10n.postSaveChanges,
            icon: editing == null ? Icons.send_rounded : Icons.check_rounded,
            expand: true,
            loading: _posting,
            onPressed: _canPost ? _submit : null,
          ),
        ],
      ),
    );
    if (editing == null) return content;
    // تعديل ما انحفظ → "Discard changes?" قبل ما يتسكّر (رجوع / ضغط برّا / زر الإغلاق)
    return PopScope(
      canPop: !_dirty && !_posting,
      onPopInvokedWithResult: (didPop, _) async {
        if (didPop || _posting) return;
        if (await _confirmDiscard() && context.mounted) Navigator.of(context).pop(false);
      },
      child: content,
    );
  }
}
