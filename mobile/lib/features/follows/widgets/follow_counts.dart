import 'package:flutter/material.dart';

import '../../../core/format/formatters.dart';
import '../../../core/theme/theme_context.dart';
import '../../../core/widgets/app_card.dart';
import '../../../l10n/app_localizations.dart';

/// عدّاد واحد: [label] بخط النص العادي و[count] بخط الأرقام (أرقام لاتينية
/// بفواصل الآلاف، [Formatters.grouped]). null = ما انعرف ("—"). [onTap] =
/// بيفتح قائمة (منطقة لمس ≥ 48).
@immutable
final class FollowCountData {
  const FollowCountData({required this.label, required this.count, this.onTap});

  final String label;
  final int? count;
  final VoidCallback? onTap;
}

/// صف عدّادات ببطاقة وحدة (حسابي: "أتابعهم N" · "يتابعونني N"؛ الملف العام:
/// المنشورات · المتابعون). كل عدّاد عقدة وحدة للقارئ ("أتابعهم: 12").
class FollowCounts extends StatelessWidget {
  const FollowCounts({super.key, required this.items});

  final List<FollowCountData> items;

  @override
  Widget build(BuildContext context) {
    final c = context.colors;
    return AppCard(
      padding: EdgeInsets.zero,
      child: IntrinsicHeight(
        child: Row(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            for (final (i, item) in items.indexed) ...[
              if (i > 0) VerticalDivider(width: AppSizes.hairline, thickness: AppSizes.hairline, color: c.hairline),
              Expanded(child: _CountItem(data: item, first: i == 0, last: i == items.length - 1)),
            ],
          ],
        ),
      ),
    );
  }
}

class _CountItem extends StatelessWidget {
  const _CountItem({required this.data, required this.first, required this.last});

  final FollowCountData data;
  final bool first;
  final bool last;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final c = context.colors;
    final value = data.count == null ? l10n.followCountUnknown : Formatters.grouped(data.count!.toDouble());
    final radius = BorderRadiusDirectional.horizontal(
      start: first ? AppRadii.card.topLeft : Radius.zero,
      end: last ? AppRadii.card.topLeft : Radius.zero,
    );
    final content = ConstrainedBox(
      constraints: const BoxConstraints(minHeight: AppSizes.minTap),
      child: Padding(
        padding: const EdgeInsets.symmetric(horizontal: AppSpacing.sm, vertical: AppSpacing.xs),
        // سطر واحد: الكلمة بخط النص والرقم بخط الأرقام (بيلتفّوا بالخط الكبير)
        child: Row(
          children: [
            Expanded(
              child: Wrap(
                spacing: AppSpacing.xs,
                crossAxisAlignment: WrapCrossAlignment.center,
                children: [
                  Text(data.label, style: context.textTheme.bodyMedium!.copyWith(color: c.fg2)),
                  Text(value, style: context.type.num, textDirection: TextDirection.ltr),
                ],
              ),
            ),
            if (data.onTap != null)
              Icon(Icons.chevron_right_rounded, size: AppSizes.iconMd, color: c.fg3),
          ],
        ),
      ),
    );
    return Semantics(
      container: true,
      button: data.onTap != null,
      label: l10n.followCountSpoken(data.label, value),
      hint: data.onTap == null ? null : l10n.followOpensList,
      onTap: data.onTap,
      excludeSemantics: true,
      child: data.onTap == null
          ? content
          : InkWell(borderRadius: radius.resolve(Directionality.of(context)), onTap: data.onTap, child: content),
    );
  }
}
