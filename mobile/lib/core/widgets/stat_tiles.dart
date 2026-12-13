import 'package:flutter/material.dart';

import '../theme/theme_context.dart';
import 'app_card.dart';

/// مربع رقم واحد: أيقونة + القيمة + العنوان. [spoken] = يلي بيسمعه القارئ الصوتي
/// (المربع كله عقدة وحدة، مثلًا "12 subscribers").
@immutable
final class StatTileData {
  const StatTileData({
    required this.icon,
    required this.value,
    required this.label,
    required this.spoken,
    this.valueColor,
    this.onTap,
    this.hint,
  });

  final IconData icon;
  final String value;
  final String label;
  final String spoken;

  /// لون القيمة (مثلًا R بالإشارة)؛ null = لون النص العادي
  final Color? valueColor;

  /// R6e: المربع بيفتح شاشة (زر + سهم)؛ null = رقم بس (مش قابل للضغط)
  final VoidCallback? onTap;

  /// للقارئ الصوتي لما في [onTap] (مثلًا "Opens the list")
  final String? hint;
}

/// صف مربعات أرقام (R6c dashboard + R7a2 "AI performance"): [perRow] بالصف،
/// وواحد بالصف فوق خط 1.3. كل صف بنفس الطول (عنوان التفّ لسطرين = كل مربعات
/// الصف أطول معه).
class StatTiles extends StatelessWidget {
  const StatTiles({super.key, required this.tiles, this.perRow = 3});

  /// فوق هالحجم للخط: مربع واحد بالصف
  static const double largeTextScale = 1.3;

  final List<StatTileData> tiles;
  final int perRow;

  @override
  Widget build(BuildContext context) {
    if (tiles.isEmpty) return const SizedBox.shrink();
    return LayoutBuilder(builder: (context, constraints) {
      const gap = AppSpacing.sm;
      final large = MediaQuery.textScalerOf(context).scale(1) > largeTextScale;
      final columns = large ? 1 : perRow;
      final width = (constraints.maxWidth - gap * (columns - 1)) / columns;

      Widget tile(StatTileData data) => SizedBox(
            width: width,
            child: Semantics(
              container: true,
              label: data.spoken,
              hint: data.onTap == null ? null : data.hint,
              button: data.onTap != null,
              onTap: data.onTap,
              excludeSemantics: true,
              child: AppCard(
                padding: const EdgeInsets.all(AppSpacing.sm),
                onTap: data.onTap,
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Row(
                      children: [
                        Icon(data.icon, size: AppSizes.iconMd, color: context.colors.fg2),
                        if (data.onTap != null) ...[
                          const Spacer(),
                          // السهم بينقلب بالـ RTL (متل Profile)
                          Icon(Icons.chevron_right_rounded, size: AppSizes.iconMd, color: context.colors.fg3),
                        ],
                      ],
                    ),
                    const SizedBox(height: AppSpacing.xxs),
                    Text(
                      data.value,
                      style: context.textTheme.titleLarge!.copyWith(color: data.valueColor),
                      textDirection: TextDirection.ltr,
                    ),
                    Text(data.label, style: context.textTheme.bodySmall),
                  ],
                ),
              ),
            ),
          );

      return Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          for (var start = 0; start < tiles.length; start += columns) ...[
            if (start > 0) const SizedBox(height: gap),
            IntrinsicHeight(
              child: Row(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  for (final (i, data) in tiles.skip(start).take(columns).indexed) ...[
                    if (i > 0) const SizedBox(width: gap),
                    tile(data),
                  ],
                ],
              ),
            ),
          ],
        ],
      );
    });
  }
}
