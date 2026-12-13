import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/theme/theme_mode_provider.dart';
import '../../../providers/locale_provider.dart';

/// كل يلي بتحتاجه شاشة Settings لترسم نفسها
@immutable
final class SettingsState {
  const SettingsState({
    required this.themeMode,
    required this.languageCode,
  });

  final ThemeMode themeMode;
  final String languageCode;
}

/// ViewModel شاشة Settings: المظهر واللغة. الشاشة بترسم بس، وكل فعل بيمر من هون.
class SettingsViewModel extends AutoDisposeNotifier<SettingsState> {
  @override
  SettingsState build() => SettingsState(
        themeMode: ref.watch(themeModeProvider),
        languageCode: ref.watch(localeProvider).languageCode,
      );

  Future<void> setThemeMode(ThemeMode mode) => ref.read(themeModeProvider.notifier).setThemeMode(mode);

  /// تغيير اللغة - الأخبار والإشعارات بتنحمّل لحالها باللغة الجديدة
  Future<void> setLanguage(String languageCode) async {
    if (languageCode == state.languageCode) return;
    await ref.read(localeProvider.notifier).setLocale(Locale(languageCode));
  }
}

final settingsViewModelProvider = AutoDisposeNotifierProvider<SettingsViewModel, SettingsState>(SettingsViewModel.new);
