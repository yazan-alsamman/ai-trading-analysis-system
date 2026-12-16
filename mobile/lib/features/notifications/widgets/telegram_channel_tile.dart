import 'package:flutter/material.dart';
import 'package:flutter/semantics.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../app/router/app_navigator.dart';
import '../../../core/theme/theme_context.dart';
import '../../../core/widgets/app_button.dart';
import '../../../core/widgets/feedback_states.dart';
import '../../../core/widgets/settings_group.dart';
import '../../../l10n/app_localizations.dart';
import '../models/notification_preferences.dart';
import '../models/telegram_link.dart';
import '../view_models/notification_preferences_view_model.dart';
import '../view_models/telegram_link_view_model.dart';
import 'send_test_button.dart';
import 'telegram_connect_sheet.dart';

/// صف Telegram بتفضيلات الإشعارات (R6d): حالة الربط من الخادم + "Connect
/// Telegram" أو "Disconnect" (تأكيد، بعدين DELETE؛ ما في Undo). الخادم ما عندو
/// بوت = الصف مخفي (بلا خطأ).
class TelegramChannelTile extends ConsumerStatefulWidget {
  const TelegramChannelTile({super.key});

  @override
  ConsumerState<TelegramChannelTile> createState() => _TelegramChannelTileState();
}

class _TelegramChannelTileState extends ConsumerState<TelegramChannelTile> {
  var _opening = false;

  Future<void> _connect() async {
    if (_opening) return;
    _opening = true;
    try {
      await showTelegramConnectSheet(context);
    } finally {
      _opening = false;
    }
  }

  Future<void> _disconnect() async {
    if (!context.isTopmostRoute || ref.read(telegramDisconnectProvider)) return;
    final l10n = AppLocalizations.of(context)!;
    final messenger = ScaffoldMessenger.of(context);
    final vm = ref.read(telegramDisconnectProvider.notifier);
    void show(String message) => messenger
      ..hideCurrentSnackBar()
      ..showSnackBar(SnackBar(content: Text(message)));
    final confirmed = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        title: Text(l10n.telegramDisconnectTitle),
        content: Text(l10n.telegramDisconnectBody),
        actions: [
          TextButton(onPressed: () => Navigator.of(context).pop(false), child: Text(l10n.cancel)),
          TextButton(onPressed: () => Navigator.of(context).pop(true), child: Text(l10n.telegramDisconnect)),
        ],
      ),
    );
    if (confirmed != true || !mounted) return;
    try {
      if (await vm.disconnect()) show(l10n.telegramDisconnectedSnack);
    } on TelegramOfflineException {
      show(l10n.telegramOffline);
    } catch (_) {
      show(l10n.telegramFailed);
    }
  }

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final c = context.colors;
    final text = context.textTheme;
    final link = ref.watch(telegramLinkProvider);
    final busy = ref.watch(telegramDisconnectProvider);
    final status = link.valueOrNull;

    // انقطع الربط → إعلان للقارئ
    ref.listen<AsyncValue<TelegramLinkStatus?>>(telegramLinkProvider, (previous, next) {
      final was = previous?.valueOrNull?.isLinked;
      final now = next.valueOrNull?.isLinked;
      if (was == true && now == false && mounted) {
        SemanticsService.sendAnnouncement(View.of(context), l10n.telegramNotConnected, Directionality.of(context));
      }
    });

    // الخادم ما عندو بوت: ولا صف
    if (link.hasValue && status == null) return const SizedBox.shrink();

    final subtitle = switch (status) {
      TelegramLinked(:final handle?) => l10n.telegramConnectedAs(handle),
      TelegramLinked() => l10n.telegramConnected,
      TelegramNotLinked() => l10n.telegramConnectFirst,
      null => null,
    };

    final Widget footer;
    if (link.isLoading && !link.hasValue) {
      footer = LoadingRegion(
        child: Semantics(label: l10n.telegramStatusLoading, child: const Skeleton(width: 160, height: AppSpacing.xl)),
      );
    } else if (link.hasError && !link.hasValue) {
      footer = Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Semantics(
            liveRegion: true,
            child: Text(l10n.telegramStatusError, style: text.bodySmall!.copyWith(color: c.fg)),
          ),
          AppButton.ghost(
            label: l10n.tryAgain,
            icon: Icons.refresh_rounded,
            compact: true,
            onPressed: () => ref.invalidate(notificationChannelsProvider),
          ),
        ],
      );
    } else if (status is TelegramLinked) {
      // R6e: Unlink + "Send test" (Telegram مربوط بس)
      footer = Wrap(
        spacing: AppSpacing.xs,
        runSpacing: AppSpacing.xxs,
        children: [
          Semantics(
            label: l10n.telegramDisconnectLabel,
            button: true,
            excludeSemantics: true,
            onTap: busy ? null : _disconnect,
            child: AppButton.ghost(
              label: l10n.telegramDisconnect,
              icon: Icons.link_off_rounded,
              compact: true,
              loading: busy,
              onPressed: busy ? null : _disconnect,
            ),
          ),
          const SendTestButton(channel: NotificationChannel.telegram),
        ],
      );
    } else {
      footer = AppButton.secondary(
        label: l10n.telegramConnect,
        icon: Icons.link_rounded,
        compact: true,
        onPressed: _connect,
      );
    }

    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        SettingsTile(icon: Icons.send_rounded, title: l10n.channelTelegram, subtitle: subtitle),
        Padding(
          padding: const EdgeInsetsDirectional.fromSTEB(SettingsGroup.textIndent, 0, AppSpacing.md, AppSpacing.sm),
          child: Align(alignment: AlignmentDirectional.centerStart, child: footer),
        ),
      ],
    );
  }
}
