import 'package:flutter/material.dart';
import 'package:flutter/semantics.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../app/router/app_navigator.dart';
import '../../../core/theme/theme_context.dart';
import '../../../core/widgets/app_button.dart';
import '../../../core/widgets/settings_group.dart';
import '../../../l10n/app_localizations.dart';
import '../data/notification_permission_service.dart';
import '../models/notification_preferences.dart';
import '../view_models/push_permission_view_model.dart';
import 'send_test_button.dart';

/// R10a: صف Push بقناة التفضيلات (بيطلع لحالو لما `push.enabled_on_server`،
/// متل البريد و Telegram). حالة هالهاتف:
/// - مسموح: "On this phone" + "Send test" (`POST /me/notifications/test {"channel": "push"}`)
/// - لسّا ما انسأل: سطر + "Allow" ("Why we ask" أول، بعدين النظام)
/// - مرفوض / مطفي من الهاتف: سطر واحد + "Open settings"، ولا سؤال تاني (ما منلحّ)
/// - Push مش شغّال على هالبناء (ما في Firebase): الصف مخفي
class PushChannelTile extends ConsumerWidget {
  const PushChannelTile({super.key});

  Future<void> _allow(BuildContext context, WidgetRef ref) async {
    final l10n = AppLocalizations.of(context)!;
    final view = View.of(context);
    final direction = Directionality.of(context);
    final result = await ref.read(pushPermissionProvider.notifier).allow(
          explain: () async => context.mounted && await showPushExplanationSheet(context),
        );
    if (result == PushPermission.granted) {
      SemanticsService.sendAnnouncement(view, l10n.pushTurnedOn, direction);
    } else if (result == PushPermission.denied) {
      SemanticsService.sendAnnouncement(view, l10n.pushDeniedHint, direction);
    }
  }

  Future<void> _openSettings(BuildContext context, WidgetRef ref) async {
    final messenger = ScaffoldMessenger.of(context);
    final l10n = AppLocalizations.of(context)!;
    if (await ref.read(pushPermissionProvider.notifier).openSettings()) return;
    messenger
      ..hideCurrentSnackBar()
      ..showSnackBar(SnackBar(content: Text(l10n.pushOpenSettingsFailed)));
  }

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = AppLocalizations.of(context)!;
    final permission = ref.watch(pushPermissionProvider).valueOrNull;
    if (permission == null || permission == PushPermission.unavailable) return const SizedBox.shrink();

    final (subtitle, action) = switch (permission) {
      PushPermission.granted => (l10n.channelPushHint, const SendTestButton(channel: NotificationChannel.push)),
      PushPermission.notAsked => (
          l10n.pushAllowHint,
          AppButton.ghost(
            label: l10n.pushAllow,
            icon: Icons.notifications_active_outlined,
            compact: true,
            onPressed: () => _allow(context, ref),
          ),
        ),
      _ => (
          l10n.pushDeniedHint,
          AppButton.ghost(
            label: l10n.pushOpenSettings,
            icon: Icons.settings_outlined,
            compact: true,
            onPressed: () => _openSettings(context, ref),
          ),
        ),
    };

    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        SettingsTile(icon: Icons.phone_iphone_rounded, title: l10n.channelPush, subtitle: subtitle),
        Padding(
          padding: const EdgeInsetsDirectional.fromSTEB(SettingsGroup.textIndent, 0, AppSpacing.md, AppSpacing.sm),
          child: Align(alignment: AlignmentDirectional.centerStart, child: action),
        ),
      ],
    );
  }
}

/// "Why we ask": قبل أول سؤال من النظام. true = Continue (بعدها النظام بيسأل).
Future<bool> showPushExplanationSheet(BuildContext context) async {
  if (!context.isTopmostRoute) return false;
  final ok = await showModalBottomSheet<bool>(
    useRootNavigator: true,
    context: context,
    sheetAnimationStyle: context.reduceMotion ? AnimationStyle.noAnimation : null,
    isScrollControlled: true,
    useSafeArea: true,
    showDragHandle: true,
    builder: (_) => const PushExplanationSheet(),
  );
  return ok ?? false;
}

class PushExplanationSheet extends StatelessWidget {
  const PushExplanationSheet({super.key});

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final c = context.colors;
    final text = context.textTheme;
    final gutter = AppSpacing.gutter(context);

    Widget point(IconData icon, String label) => Padding(
          padding: const EdgeInsets.only(top: AppSpacing.sm),
          child: Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Icon(icon, size: AppSizes.iconMd, color: c.accent),
              const SizedBox(width: AppSpacing.sm),
              Expanded(child: Text(label, style: text.bodyMedium!.copyWith(color: c.fg))),
            ],
          ),
        );

    return SingleChildScrollView(
      padding: EdgeInsets.fromLTRB(gutter, 0, gutter, AppSpacing.lg),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Semantics(header: true, child: Text(l10n.pushWhyTitle, style: text.titleLarge)),
          const SizedBox(height: AppSpacing.sm),
          Text(l10n.pushWhyBody, style: text.bodyMedium!.copyWith(color: c.fg2)),
          point(Icons.notifications_active_outlined, l10n.pushWhyAlerts),
          point(Icons.auto_awesome_outlined, l10n.pushWhyOpportunities),
          point(Icons.tune_rounded, l10n.pushWhyControl),
          const SizedBox(height: AppSpacing.md),
          Text(l10n.pushWhyNote, style: text.bodySmall),
          const SizedBox(height: AppSpacing.lg),
          AppButton(label: l10n.pushWhyContinue, expand: true, onPressed: () => Navigator.of(context).pop(true)),
          const SizedBox(height: AppSpacing.xs),
          AppButton.ghost(label: l10n.pushWhyNotNow, expand: true, onPressed: () => Navigator.of(context).pop(false)),
        ],
      ),
    );
  }
}
