import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/data/network_status.dart';
import '../../../core/network/api_error_text.dart';
import '../../../core/network/api_exception.dart';
import '../../../l10n/app_localizations.dart';
import '../../../core/widgets/app_button.dart';
import '../models/notification_preferences.dart';
import '../view_models/notification_test_view_model.dart';

/// رسالة نتيجة "Send test" (EN + AR)
String notificationTestMessage(AppLocalizations l10n, NotificationTestOutcome outcome) => switch (outcome) {
      NotificationTestSent(channel: NotificationChannel.telegram) => l10n.notifTestSentTelegram,
      NotificationTestSent(channel: NotificationChannel.push) => l10n.notifTestSentPush,
      NotificationTestSent() => l10n.notifTestSentEmail,
      NotificationTestNotLinked() => l10n.notifTestLinkFirst,
      NotificationTestUnavailable() => l10n.notifTestUnavailable,
      NotificationTestOffline() => l10n.telegramOffline,
      NotificationTestFailed(error: final ApiException e) when e.kind == ApiErrorKind.rateLimited => apiErrorText(l10n, e),
      NotificationTestFailed() => l10n.notifTestFailed,
    };

/// "Send test" لقناة (R6e): `POST /me/notifications/test`. بعد أي إرسال كل
/// الأزرار معطّلة 30 ثانية؛ بدون اتصال معطّل. النتيجة بـ SnackBar وحدة.
class SendTestButton extends ConsumerWidget {
  const SendTestButton({super.key, required this.channel});

  final NotificationChannel channel;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = AppLocalizations.of(context)!;
    final state = ref.watch(notificationTestProvider);
    final offline = ref.watch(networkStatusProvider) == NetworkStatus.offline;
    final enabled = state.canSend && !offline;

    Future<void> send() async {
      final messenger = ScaffoldMessenger.of(context);
      final outcome = await ref.read(notificationTestProvider.notifier).send(channel);
      if (outcome == null) return;
      messenger
        ..hideCurrentSnackBar()
        ..showSnackBar(SnackBar(content: Text(notificationTestMessage(l10n, outcome))));
    }

    final label = switch (channel) {
      NotificationChannel.telegram => l10n.notifSendTestTelegram,
      NotificationChannel.push => l10n.notifSendTestPush,
      NotificationChannel.email => l10n.notifSendTestEmail,
    };
    return Semantics(
      label: label,
      hint: state.coolingDown ? l10n.notifTestWait : null,
      button: true,
      enabled: enabled,
      onTap: enabled ? send : null,
      excludeSemantics: true,
      child: AppButton.ghost(
        label: l10n.notifSendTest,
        icon: Icons.send_outlined,
        compact: true,
        loading: state.sending == channel,
        onPressed: enabled ? send : null,
      ),
    );
  }
}
