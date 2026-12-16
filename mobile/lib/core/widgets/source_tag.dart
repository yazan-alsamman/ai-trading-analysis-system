import 'package:flutter/material.dart';

import '../../l10n/app_localizations.dart';
import '../theme/theme_context.dart';

/// مصدر القيمة - كل رقم بالتطبيق لازم يكون واضح من وين جاي
enum SourceKind { live, historical, model, user, unavailable }

/// شارة المصدر (نفس web SourceTag): أيقونة + كلمة، دايمًا. G1: ما عاد في
/// "محاكاة" (التطبيق بيانات حقيقية بس).
class SourceTag extends StatelessWidget {
  const SourceTag(this.kind, {super.key});

  final SourceKind kind;

  @override
  Widget build(BuildContext context) {
    final c = context.colors;
    final l10n = AppLocalizations.of(context)!;

    final (IconData icon, String label, Color fg, Color bg) = switch (kind) {
      SourceKind.live => (Icons.sensors_rounded, l10n.sourceLive, c.up, c.upSoft),
      SourceKind.historical =>
        (Icons.history_rounded, l10n.sourceHistorical, c.fg2, c.selected),
      SourceKind.model =>
        (Icons.auto_awesome_rounded, l10n.sourceModel, c.forecast, c.forecastSoft),
      SourceKind.user =>
        (Icons.edit_note_rounded, l10n.sourceUser, c.fg2, c.selected),
      SourceKind.unavailable =>
        (Icons.cloud_off_rounded, l10n.sourceUnavailable, c.warning, c.warningSoft),
    };

    final chip = Padding(
      padding: const EdgeInsets.symmetric(
        horizontal: AppSpacing.xs,
        vertical: AppSpacing.xxs / 2,
      ),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          Icon(icon, size: AppSizes.iconSm - 2, color: fg),
          const SizedBox(width: AppSpacing.xxs),
          // بالخط الكبير بمكان ضيق الكلمة بتلف جوّا الشارة بدل ما تطلع برّا
          Flexible(child: Text(label, style: context.textTheme.labelSmall!.copyWith(color: fg))),
        ],
      ),
    );

    return Semantics(
      label: label,
      excludeSemantics: true,
      child: DecoratedBox(
        decoration: BoxDecoration(color: bg, borderRadius: AppRadii.badge),
        child: chip,
      ),
    );
  }
}
