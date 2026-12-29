import 'package:flutter/material.dart';

import '../theme/theme_context.dart';

/// زر عائم دائري بأيقونة بس (بلا نص)، بنفس شكل أدوات الرسم المختارة: سطح
/// داكن + حد وأيقونة ذهبية (حد الـ chip المختار من الثيم). الظل من ثيم الـ FAB.
/// النص بيطلع tooltip بالضغط المطوّل، وهو نفسه اسم الزر لقارئ الشاشة.
class RoundIconFab extends StatelessWidget {
  const RoundIconFab({
    super.key,
    required this.icon,
    required this.label,
    required this.onPressed,
    required this.heroTag,
  });

  /// قطر الزر (أكبر من أصغر منطقة لمس 48dp)
  static const double size = AppSizes.minTap + AppSpacing.xs;

  final IconData icon;
  final String label;
  final VoidCallback onPressed;
  final Object heroTag;

  @override
  Widget build(BuildContext context) {
    final c = context.colors;
    // نفس حد الـ chip المختار (سماكته من الثيم)، باللون الذهبي
    final side = WidgetStateProperty.resolveAs<BorderSide?>(Theme.of(context).chipTheme.side, {WidgetState.selected}) ??
        BorderSide(color: c.accent);
    // الاسم على الأيقونة (بيندمج بعقدة الزر: قارئ الشاشة بيقوله مرة وحدة)،
    // والـ tooltip للعين بس بالضغط المطوّل
    return Tooltip(
      message: label,
      excludeFromSemantics: true,
      child: SizedBox.square(
        dimension: size,
        child: FloatingActionButton(
          heroTag: heroTag,
          onPressed: onPressed,
          backgroundColor: c.raised,
          foregroundColor: c.accent,
          shape: CircleBorder(side: side.copyWith(color: c.accent)),
          child: Icon(icon, size: AppSizes.iconLg, semanticLabel: label),
        ),
      ),
    );
  }
}
