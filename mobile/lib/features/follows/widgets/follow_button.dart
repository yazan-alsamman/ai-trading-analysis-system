import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/theme/theme_context.dart';
import '../../../core/widgets/app_button.dart';
import '../../../l10n/app_localizations.dart';
import '../models/follow_models.dart';
import '../view_models/follows_view_models.dart';
import 'follows_failure_view.dart';

/// "إلغاء المتابعة؟" (نفس شكل حوار تسجيل الخروج). true = ألغِ.
Future<bool> confirmUnfollow(BuildContext context, String name) async {
  final l10n = AppLocalizations.of(context)!;
  final c = context.colors;
  final confirmed = await showDialog<bool>(
    context: context,
    animationStyle: context.reduceMotion ? AnimationStyle.noAnimation : null,
    builder: (dialogContext) => AlertDialog(
      title: Text(l10n.followUnfollowTitle),
      content: Text(l10n.followUnfollowBody(name)),
      actions: [
        TextButton(onPressed: () => Navigator.of(dialogContext).pop(false), child: Text(l10n.followKeep)),
        TextButton(
          style: TextButton.styleFrom(foregroundColor: c.danger),
          onPressed: () => Navigator.of(dialogContext).pop(true),
          child: Text(l10n.followUnfollowConfirm),
        ),
      ],
    ),
  );
  return confirmed ?? false;
}

/// زر المتابعة (مجانية، مش اشتراك): "متابعة" / "تتم المتابعة" (ضغطة = تأكيد
/// "إلغاء المتابعة؟"). متفائل: الزر والعدد بيتغيّروا فورًا، والفشل بيرجّعهم
/// مع رسالة. [prominent] = الزر الرئيسي بالشاشة (الملف العام)؛ بملف الخبير
/// ثانوي دايمًا (زر الاشتراك هو الرئيسي هناك).
///
/// المنادي بيخفيه لملفك ولغير المحلل / الخبير (`followable`، الخادم بيرجع 400).
class FollowButton extends ConsumerWidget {
  const FollowButton({
    super.key,
    required this.userId,
    required this.name,
    required this.base,
    this.prominent = true,
    this.expand = false,
  });

  final String userId;
  final String name;

  /// الحالة من الملف (قبل أي تغيير بهالجلسة)
  final FollowStatus base;
  final bool prominent;
  final bool expand;

  Future<void> _toggle(BuildContext context, WidgetRef ref, FollowStatus current) async {
    final messenger = ScaffoldMessenger.of(context);
    final l10n = AppLocalizations.of(context)!;
    if (current.following && !await confirmUnfollow(context, name)) return;
    try {
      await ref.read(followStatesProvider.notifier).toggle(userId, current);
    } catch (error) {
      messenger
        ..hideCurrentSnackBar()
        ..showSnackBar(SnackBar(content: Text(followsFailureText(l10n, error))));
    }
  }

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = AppLocalizations.of(context)!;
    final status = watchFollowStatus(ref, userId, base) ?? base;
    final following = status.following;
    void onPressed() => _toggle(context, ref, status);
    final label = following ? l10n.followFollowing : l10n.followFollow;
    final icon = following ? Icons.check_rounded : Icons.person_add_alt_1_outlined;
    return Semantics(
      container: true,
      button: true,
      label: following ? l10n.followFollowingSpoken(name) : l10n.followFollowSpoken(name),
      excludeSemantics: true,
      onTap: onPressed,
      child: following || !prominent
          ? AppButton.secondary(label: label, icon: icon, compact: !prominent, expand: expand, onPressed: onPressed)
          : AppButton(label: label, icon: icon, expand: expand, onPressed: onPressed),
    );
  }
}
