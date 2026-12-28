import 'package:flutter/material.dart';

import '../../../app/router/app_navigator.dart';
import '../../../core/widgets/app_button.dart';
import '../../../l10n/app_localizations.dart';

/// رابط صغير تحت الفرصة الحالية بقسم الـ AI setups ("صفقات الذكاء الاصطناعي التي
/// أخذتها ›"): نفس الزر الخفيف يلي بالقسم ("Show more"، "Try again")، مش كرت جديد.
class AiTradesLink extends StatelessWidget {
  const AiTradesLink({super.key});

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    return Align(
      alignment: AlignmentDirectional.centerStart,
      child: Semantics(
        hint: l10n.aiTrOpenHint,
        child: AppButton.ghost(
          key: const ValueKey('ai-trades-link'),
          label: l10n.aiTrTitle,
          icon: Icons.menu_book_outlined,
          trailingIcon: Icons.chevron_right_rounded,
          compact: true,
          onPressed: context.pushAiTrades,
        ),
      ),
    );
  }
}
