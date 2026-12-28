import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../app/router/app_navigator.dart';
import '../../../core/theme/theme_context.dart';
import '../../../core/widgets/app_card.dart';
import '../../../l10n/app_localizations.dart';
import '../models/triad_failure.dart';
import '../view_models/triad_view_models.dart';
import 'triad_parts.dart';

/// MOBILE-TRIAD: مدخل صفقات TRIAD بآخر تبويب Signals (فوق NotAdviceNotice)،
/// sliver واحد مستقل بالـ padding تبعه. مخفي لحد ما `/triad/status` يرد، ومخفي
/// كمان لما يرد 403 (القراءات للأدمن بس) / 401 / 404. TRIAD مطفي = الكرت
/// ظاهر بسطر "غير متاح حاليًا" (القوائم فاضية، مش خطأ). أي خطأ تاني (بلا اتصال،
/// 5xx، 429) = الكرت ظاهر بسطر هادي، والشاشة بتعرض الحالة كاملة.
class TriadSection extends ConsumerWidget {
  const TriadSection({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final status = ref.watch(triadStatusProvider);
    final hidden = !status.hasValue &&
        (!status.hasError || triadFailureFrom(status.error!).hidesSection);
    if (hidden) return const SliverToBoxAdapter(child: SizedBox.shrink());
    final gutter = AppSpacing.gutter(context);
    return SliverPadding(
      padding: EdgeInsets.fromLTRB(gutter, AppSpacing.md, gutter, 0),
      sliver: const SliverToBoxAdapter(child: TriadLink()),
    );
  }
}

/// الكرت: أيقونة، "صفقات TRIAD التجريبية"، شرح بسطر، سطر الحالة، سهم
class TriadLink extends StatelessWidget {
  const TriadLink({super.key});

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final c = context.colors;
    return Semantics(
      hint: l10n.triadOpenHint,
      child: AppCard(
        onTap: context.pushTriad,
        padding: const EdgeInsets.symmetric(horizontal: AppSpacing.md, vertical: AppSpacing.sm),
        child: Row(
          children: [
            ExcludeSemantics(child: Icon(Icons.memory_rounded, size: AppSizes.iconMd, color: c.accent)),
            const SizedBox(width: AppSpacing.sm),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(l10n.triadLinkTitle, style: context.textTheme.titleSmall),
                  Text(l10n.triadLinkHint, style: context.textTheme.bodySmall),
                  const SizedBox(height: AppSpacing.xxs),
                  const TriadStatusText(),
                ],
              ),
            ),
            ExcludeSemantics(child: Icon(Icons.chevron_right_rounded, size: AppSizes.iconMd, color: c.fg3)),
          ],
        ),
      ),
    );
  }
}
