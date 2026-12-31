import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../app/router/app_navigator.dart';
import '../../../core/links/external_link_launcher.dart';
import '../../../core/theme/theme_context.dart';
import '../../../core/widgets/page_header.dart';
import '../../../core/widgets/settings_group.dart';
import '../../../l10n/app_localizations.dart';
import '../../community/data/expert_studio_repository.dart';
import '../widgets/studio_widgets.dart';

// ═══════════════════════════════════════════════════════════
// MOBILE-EXPERT-STUDIO: استوديو الخبير (للخبير بس، حارس المسار)
// ═══════════════════════════════════════════════════════════
//
// تلات صفوف: «الملف التعريفي»، «خطط الاشتراك»، «الأرباح»، وتحتهن ملاحظة
// المدفوعات التجريبية ورابط صغير «فتح على الويب» (احتياطي).

class ExpertStudioScreen extends ConsumerWidget {
  const ExpertStudioScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = AppLocalizations.of(context)!;
    final c = context.colors;
    final gutter = AppSpacing.gutter(context);
    final link = ref.watch(expertStudioWebUriProvider);
    Widget chevron() => ExcludeSemantics(child: Icon(Icons.chevron_right_rounded, color: c.fg3, size: AppSizes.iconLg));

    return Scaffold(
      body: SafeArea(
        bottom: false,
        child: ListView(
          padding: const EdgeInsets.only(bottom: AppSpacing.xxl),
          children: [
            PageHeader(title: l10n.studioTitle, back: const PageBackButton()),
            Padding(
              padding: EdgeInsets.fromLTRB(gutter, AppSpacing.xs, gutter, 0),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  SettingsGroup(
                    children: [
                      SettingsTile(
                        icon: Icons.badge_outlined,
                        title: l10n.studioProfile,
                        subtitle: l10n.studioProfileHint,
                        onTap: context.pushStudioProfile,
                        trailing: chevron(),
                      ),
                      SettingsTile(
                        icon: Icons.workspace_premium_outlined,
                        title: l10n.studioPlans,
                        subtitle: l10n.studioPlansHint,
                        onTap: context.pushStudioPlans,
                        trailing: chevron(),
                      ),
                      SettingsTile(
                        icon: Icons.account_balance_wallet_outlined,
                        title: l10n.studioEarnings,
                        subtitle: l10n.studioEarningsHint,
                        onTap: context.pushStudioEarnings,
                        trailing: chevron(),
                      ),
                    ],
                  ),
                  const SizedBox(height: AppSpacing.md),
                  const StudioDemoNotice(),
                  if (link != null) ...[
                    const SizedBox(height: AppSpacing.xs),
                    Align(
                      alignment: AlignmentDirectional.centerStart,
                      child: Semantics(
                        hint: l10n.studioOpenWebHint,
                        child: TextButton.icon(
                          style: TextButton.styleFrom(
                            minimumSize: const Size(AppSizes.minTap, AppSizes.minTap),
                            padding: const EdgeInsets.symmetric(horizontal: AppSpacing.xs),
                          ),
                          onPressed: () async {
                            final opened = await ref.read(externalLinkLauncherProvider).openExternal(link);
                            if (!opened && context.mounted) showStudioSnack(context, l10n.dashLinkFailed);
                          },
                          icon: const Icon(Icons.open_in_new_rounded),
                          label: Text(l10n.studioOpenWeb),
                        ),
                      ),
                    ),
                  ],
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }
}
