import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/debug_tools.dart';
import '../../../core/theme/theme_context.dart';
import '../../../core/widgets/motion.dart';
import '../../../core/widgets/page_header.dart';
import '../../../core/widgets/settings_group.dart';
import '../../../l10n/app_localizations.dart';
import '../../../core/data/low_data_mode.dart';
import '../../markets/data/market_providers.dart';
import '../view_models/settings_view_model.dart';
import '../widgets/appearance_selector.dart';
import '../widgets/language_sheet.dart';

/// Settings (من Profile): المظهر، اللغة، Low data، وقسم Developer بنسخ الـ debug
/// بس (R10b: ولا مرة بالـ release؛ "Simulate offline" انحذف). R9: حدود المخاطرة وتفضيلات الإشعارات صاروا بمجموعة "Trading" بـ Profile.
class SettingsScreen extends ConsumerWidget {
  const SettingsScreen({super.key});

  Future<void> _openLanguage(BuildContext context, WidgetRef ref, String current) async {
    final code = await showLanguageSheet(context, current: current);
    if (code != null) await ref.read(settingsViewModelProvider.notifier).setLanguage(code);
  }

  Future<void> _clearMarketCache(BuildContext context, WidgetRef ref) async {
    final l10n = AppLocalizations.of(context)!;
    final messenger = ScaffoldMessenger.of(context);
    try {
      await clearMarketCache(ref);
      messenger
        ..hideCurrentSnackBar()
        ..showSnackBar(SnackBar(content: Text(l10n.marketCacheCleared)));
    } catch (_) {
      messenger
        ..hideCurrentSnackBar()
        ..showSnackBar(SnackBar(content: Text(l10n.marketCacheClearFailed)));
    }
  }

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final state = ref.watch(settingsViewModelProvider);
    final vm = ref.read(settingsViewModelProvider.notifier);
    final l10n = AppLocalizations.of(context)!;
    final gutter = AppSpacing.gutter(context);

    final sections = <Widget>[
      SettingsGroup(
        title: l10n.preferences,
        children: [
          AppearanceSelector(mode: state.themeMode, onChanged: vm.setThemeMode),
          SettingsTile(
            icon: Icons.translate_rounded,
            title: l10n.language,
            subtitle: state.languageCode == 'ar' ? l10n.arabic : l10n.english,
            onTap: () => _openLanguage(context, ref, state.languageCode),
          ),
          // H5b: مطفي بالافتراضي، بينحفظ، والإطفاء بيرجّع كل شي فورًا
          SettingsSwitchTile(
            icon: Icons.data_saver_on_rounded,
            title: l10n.lowDataMode,
            subtitle: l10n.lowDataModeSubtitle,
            value: ref.watch(lowDataModeProvider),
            onChanged: (on) => ref.read(lowDataModeProvider.notifier).set(on),
          ),
        ],
      ),
      // R10b: قسم Developer بالـ debug بس (debugToolsEnabledProvider)، ولا مرة بالـ release
      if (ref.watch(debugToolsEnabledProvider) && ref.watch(marketCacheEnabledProvider))
        SettingsGroup(
          title: l10n.developer,
          children: [
            // H5a: بيمسح الأسعار والشموع المحفوظة للاستخدام بدون اتصال
            SettingsTile(
              icon: Icons.delete_sweep_outlined,
              title: l10n.clearMarketCache,
              subtitle: l10n.clearMarketCacheSubtitle,
              onTap: () => _clearMarketCache(context, ref),
            ),
          ],
        ),
    ];

    return Scaffold(
      body: SafeArea(
        bottom: false,
        child: CustomScrollView(
          slivers: [
            SliverToBoxAdapter(child: PageHeader(title: l10n.settings, back: const PageBackButton())),
            SliverPadding(
              padding: EdgeInsets.fromLTRB(gutter, AppSpacing.md, gutter, AppSpacing.xxl),
              sliver: SliverList.separated(
                itemCount: sections.length,
                separatorBuilder: (_, __) => const SizedBox(height: AppSpacing.xl),
                itemBuilder: (_, i) => FadeRise(index: i, child: sections[i]),
              ),
            ),
          ],
        ),
      ),
    );
  }
}
