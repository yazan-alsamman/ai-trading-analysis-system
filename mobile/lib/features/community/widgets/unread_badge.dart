import 'package:flutter/material.dart';

import '../../../core/theme/theme_context.dart';

/// R6c: عدد الرسائل غير المقروءة (ذهبي = اختيار/هوية، والرقم مكتوب دايمًا).
/// للقارئ: [semanticLabel] ("3 new messages") بينضم لعقدة الصف؛ null = زخرفي
/// (الجملة الكاملة بـ semantics الصف نفسه).
class UnreadBadge extends StatelessWidget {
  const UnreadBadge({super.key, required this.count, this.semanticLabel});

  final int count;
  final String? semanticLabel;

  @override
  Widget build(BuildContext context) {
    if (count <= 0) return const SizedBox.shrink();
    final c = context.colors;
    final label = semanticLabel;
    return Semantics(
      label: label,
      excludeSemantics: true,
      child: DecoratedBox(
        decoration: BoxDecoration(color: c.accent, borderRadius: AppRadii.pillAll),
        child: ConstrainedBox(
          constraints: const BoxConstraints(minWidth: 24),
          child: Padding(
            padding: const EdgeInsets.symmetric(horizontal: AppSpacing.xs, vertical: AppSpacing.xxs / 2),
            child: Text(
              count > 99 ? '99+' : '$count',
              textAlign: TextAlign.center,
              style: context.textTheme.labelMedium!.copyWith(color: c.onAccent, fontWeight: FontWeight.w700),
            ),
          ),
        ),
      ),
    );
  }
}
