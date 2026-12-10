import 'package:flutter/material.dart';

import '../../../core/theme/theme_context.dart';
import '../../../l10n/app_localizations.dart';
import '../../../models/user_model.dart';
import '../../profile/widgets/profile_identity_card.dart';

/// شارة دور الكاتب (D6 3): المحلل والخبير بس؛ المتداول والمدير بدون شارة.
/// أيقونة + نص + إطار (مش لون بس). القارئ الصوتي بيسمعها مع الاسم
/// ([authorSemanticsLabel]: "Lina, Expert")، فالشارة نفسها مخفية عنه.
class AuthorRoleBadge extends StatelessWidget {
  const AuthorRoleBadge({super.key, required this.role});

  final UserRole role;

  /// في شارة لهالدور؟
  static bool shows(UserRole role) => role == UserRole.analyst || role == UserRole.expert;

  @override
  Widget build(BuildContext context) {
    if (!shows(role)) return const SizedBox.shrink();
    final c = context.colors;
    final expert = role == UserRole.expert;
    final fg = expert ? c.accent : c.fg2;
    return ExcludeSemantics(
      child: DecoratedBox(
        decoration: BoxDecoration(
          color: expert ? c.accentSoft : c.inset,
          borderRadius: AppRadii.badge,
          border: Border.all(color: expert ? c.accent.withValues(alpha: 0.35) : c.lineStrong),
        ),
        child: Padding(
          padding: const EdgeInsets.symmetric(horizontal: AppSpacing.xs, vertical: 2),
          child: Row(
            mainAxisSize: MainAxisSize.min,
            children: [
              Icon(expert ? Icons.verified_rounded : Icons.insights_rounded, size: AppSizes.iconSm, color: fg),
              const SizedBox(width: AppSpacing.xxs),
              Flexible(
                child: Text(
                  roleLabel(AppLocalizations.of(context)!, role),
                  style: context.textTheme.labelSmall!.copyWith(color: fg),
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

/// "<name>, Expert" / "<name>، خبير" للمحلل والخبير؛ غير هيك الاسم بس
String authorSemanticsLabel(AppLocalizations l10n, String name, UserRole role) =>
    AuthorRoleBadge.shows(role) ? l10n.postAuthorWithRole(name, roleLabel(l10n, role)) : name;
