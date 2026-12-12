import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/data/network_status.dart';
import '../../../core/network/api_error_text.dart';
import '../../../core/theme/theme_context.dart';
import '../../../core/widgets/app_button.dart';
import '../../../core/widgets/feedback_states.dart';
import '../../../core/widgets/page_header.dart';
import '../../../core/widgets/settings_group.dart';
import '../../../l10n/app_localizations.dart';
import '../models/app_notification.dart';
import '../models/notification_preferences.dart';
import '../view_models/notification_preferences_view_model.dart';
import '../widgets/telegram_channel_tile.dart';

/// تفضيلات الإشعارات (R6d، من Settings) - الخادم هو المرجع:
/// - Channels: البريد (العنوان، أو "Email is not available") و Telegram (ربط /
///   فك؛ مخفي إذا الخادم ما عندو بوت).
/// - لكل نوع (Price alerts / Opportunities / System، نفس فلاتر الصندوق) مفتاح
///   لكل قناة متاحة (Email، Telegram). قناة ما بتنفع = مفاتيحها معطّلة (السبب
///   بسطر واحد بـ Channels).
/// - ما في "داخل التطبيق" (الصندوق بيستلم كل شي دايمًا)، و Push مخفي لحد R10.
/// - كل مفتاح بينحفظ لحالو (بعد ~600ms)؛ فشل = بيرجع + رسالة وحدة؛ بدون اتصال =
///   المفاتيح معطّلة مع سطر الـ offline.
class NotificationPreferencesScreen extends ConsumerWidget {
  const NotificationPreferencesScreen({super.key});

  /// القنوات يلي بتنعرض (TODO(R10): Push لما يجي FCM)
  static const shownChannels = [NotificationChannel.email, NotificationChannel.telegram];

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = AppLocalizations.of(context)!;
    final text = context.textTheme;
    final gutter = AppSpacing.gutter(context);
    final prefs = ref.watch(notificationPreferencesProvider);
    final channels = ref.watch(notificationChannelsProvider);
    final offline = ref.watch(networkStatusProvider) == NetworkStatus.offline;

    // الحفظ فشل: المفتاح رجع + رسالة وحدة (EN + AR من المحلّل)
    ref.listen<NotificationPrefsSaveFailure?>(notificationPrefsSaveFailureProvider, (previous, next) {
      if (next == null || identical(previous, next)) return;
      ScaffoldMessenger.of(context)
        ..hideCurrentSnackBar()
        ..showSnackBar(SnackBar(content: Text(apiErrorText(l10n, next.error))));
    });

    final Widget body;
    final doc = prefs.valueOrNull;
    if (doc == null && prefs.isLoading) {
      body = LoadingRegion(
        child: Semantics(
          label: l10n.notificationPreferences,
          child: const Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [Skeleton(height: 64), SizedBox(height: AppSpacing.md), Skeleton(height: 160)],
          ),
        ),
      );
    } else if (doc == null) {
      body = _Problem(
        message: offline ? l10n.apiErrOffline : l10n.notifPrefsLoadError,
        icon: offline ? Icons.cloud_off_rounded : Icons.error_outline_rounded,
        onRetry: () => ref.invalidate(notificationPreferencesProvider),
      );
    } else {
      final info = channels.valueOrNull;
      // القنوات لسّا ما انقرت أو فشلت: المفاتيح معطّلة (ما منعرف إذا بتنفع)
      final visible = [
        for (final channel in shownChannels)
          if (channel != NotificationChannel.telegram || info == null || info.telegramConfigured) channel,
      ];
      bool usable(NotificationChannel channel) => !offline && info != null && info.usable(channel);
      final vm = ref.read(notificationPreferencesProvider.notifier);

      body = Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          if (offline) ...[
            _Line(icon: Icons.cloud_off_rounded, message: l10n.apiErrOffline),
            const SizedBox(height: AppSpacing.md),
          ],
          SettingsGroup(
            title: l10n.notifChannels,
            children: [
              _EmailTile(info: info, loading: channels.isLoading && info == null),
              const TelegramChannelTile(),
            ],
          ),
          // القنوات فشلت: صف Telegram بيعرض الخطأ + Try again (مرة وحدة)
          for (final kind in NotificationKind.values) ...[
            const SizedBox(height: AppSpacing.xl),
            SettingsGroup(
              title: kind.label(l10n),
              children: [
                for (final channel in visible)
                  SettingsSwitchTile(
                    icon: _channelIcon(channel),
                    title: _channelLabel(l10n, channel),
                    value: doc.isOn(kind, channel),
                    onChanged: usable(channel) ? (on) => vm.setKind(kind, channel, on) : null,
                  ),
              ],
            ),
          ],
          const SizedBox(height: AppSpacing.md),
          Text(l10n.notifPrefsInboxNote, style: text.bodySmall),
        ],
      );
    }

    return Scaffold(
      body: SafeArea(
        bottom: false,
        child: ListView(
          padding: const EdgeInsets.only(bottom: AppSpacing.xxl),
          children: [
            PageHeader(title: l10n.notificationPreferences, back: const PageBackButton()),
            Padding(padding: EdgeInsets.fromLTRB(gutter, AppSpacing.md, gutter, 0), child: body),
          ],
        ),
      ),
    );
  }

  static IconData _channelIcon(NotificationChannel channel) => switch (channel) {
        NotificationChannel.email => Icons.mail_outline_rounded,
        NotificationChannel.telegram => Icons.send_rounded,
        NotificationChannel.push => Icons.phone_iphone_rounded,
      };

  static String _channelLabel(AppLocalizations l10n, NotificationChannel channel) => switch (channel) {
        NotificationChannel.email => l10n.channelEmail,
        NotificationChannel.telegram => l10n.channelTelegram,
        NotificationChannel.push => l10n.channelPush,
      };
}

/// البريد: العنوان، أو "Email is not available" (الخادم ما عندو بريد)
class _EmailTile extends StatelessWidget {
  const _EmailTile({required this.info, required this.loading});

  final NotificationChannels? info;
  final bool loading;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final email = info?.email;
    final subtitle = switch (email) {
      null => loading ? l10n.telegramStatusLoading : null,
      ChannelInfo(enabledOnServer: false) => l10n.emailNotAvailable,
      ChannelInfo(:final address?) => address,
      _ => l10n.channelEmailHint,
    };
    return SettingsTile(icon: Icons.mail_outline_rounded, title: l10n.channelEmail, subtitle: subtitle);
  }
}

class _Line extends StatelessWidget {
  const _Line({required this.icon, required this.message});

  final IconData icon;
  final String message;

  @override
  Widget build(BuildContext context) {
    final c = context.colors;
    return Semantics(
      liveRegion: true,
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Icon(icon, size: AppSizes.iconMd, color: c.warning),
          const SizedBox(width: AppSpacing.xs),
          Expanded(child: Text(message, style: context.textTheme.bodyMedium!.copyWith(color: c.fg))),
        ],
      ),
    );
  }
}

class _Problem extends StatelessWidget {
  const _Problem({required this.message, required this.icon, required this.onRetry});

  final String message;
  final IconData icon;
  final VoidCallback onRetry;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        _Line(icon: icon, message: message),
        const SizedBox(height: AppSpacing.xs),
        AppButton.secondary(
          label: l10n.tryAgain,
          icon: Icons.refresh_rounded,
          onPressed: onRetry,
        ),
      ],
    );
  }
}
