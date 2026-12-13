import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../app/router/app_navigator.dart';
import '../../../l10n/app_localizations.dart';
import '../data/push_platform.dart';
import '../view_models/push_messages.dart';
import '../view_models/push_permission_view_model.dart';
import 'notification_routing.dart';
import 'push_channel_tile.dart';

/// R10a: Push طول ما الـ shell موجود (المستخدم داخل):
/// - قناة Android `signals` بصوت، باسم بلغة التطبيق (بتتحدّث لما تتغيّر اللغة)
/// - تسجيل الجهاز ([pushRegistrationProvider])
/// - بعد الدخول، مرة وحدة عالجهاز: "Why we ask" ثم سؤال النظام (Android 13+)
/// - ضغطة إشعار (من الخلفية أو التطبيق المسكّر) → نفس شاشة ضغطة الصف بالصندوق
/// - رسالة والتطبيق بالواجهة: بس يلي ما بيوصل عالـ WebSocket (SnackBar مرة وحدة)
class PushRegistrationScope extends ConsumerStatefulWidget {
  const PushRegistrationScope({super.key, required this.child});

  final Widget child;

  @override
  ConsumerState<PushRegistrationScope> createState() => _PushRegistrationScopeState();
}

class _PushRegistrationScopeState extends ConsumerState<PushRegistrationScope> {
  String? _channelName;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (!mounted) return;
      _openPendingTap();
      _askOnce();
    });
  }

  Future<void> _askOnce() async {
    await ref.read(pushPermissionProvider.notifier).askAfterSignIn(
          explain: () async => mounted && await showPushExplanationSheet(context),
        );
  }

  /// ضغطة بانتظار: من جذر الـ navigator (فوق أي تبويب أو sheet)
  void _openPendingTap() {
    final tap = ref.read(pushTapProvider.notifier).take();
    if (tap == null) return;
    final controller = ref.read(pushTapProvider.notifier);
    if (tap.notificationId case final id?) controller.markRead(id);
    final navigatorContext = appNavigatorKey.currentContext;
    openNotificationTarget(
      navigatorContext != null && navigatorContext.mounted ? navigatorContext : context,
      ref,
      tap.target,
      fromPush: true,
    ).ignore();
  }

  void _show(PushInAppMessage message) {
    final l10n = AppLocalizations.of(context)!;
    final messenger = ScaffoldMessenger.of(context);
    ref.read(pushForegroundProvider.notifier).shown();
    messenger.hideCurrentSnackBar();
    switch (message) {
      case PushTestArrived():
        messenger.showSnackBar(SnackBar(content: Text(l10n.pushTestArrived)));
      case PushNotice(:final title, :final body, :final target):
        messenger.showSnackBar(SnackBar(
          content: Text(body == null || body.trim().isEmpty ? title : '$title\n${body.trim()}', maxLines: 4),
          action: SnackBarAction(
            label: l10n.pushNoticeOpen,
            onPressed: () {
              final navigatorContext = appNavigatorKey.currentContext;
              if (navigatorContext == null || !navigatorContext.mounted) return;
              openNotificationTarget(navigatorContext, ref, target, fromPush: true).ignore();
            },
          ),
        ));
    }
  }

  /// القناة باسم بلغة التطبيق (إعادة الإنشاء بتبدّل الاسم بس، الصوت ما بيتغيّر)
  void _ensureChannel(AppLocalizations l10n) {
    final name = l10n.pushChannelName;
    if (name == _channelName) return;
    _channelName = name;
    ref.read(pushPlatformProvider).ensureChannel(name: name, description: l10n.pushChannelDescription).ignore();
  }

  @override
  Widget build(BuildContext context) {
    ref.watch(pushRegistrationProvider);
    ref.watch(pushForegroundProvider);
    ref.listen<PendingPushTap?>(pushTapProvider, (_, next) {
      if (next != null) _openPendingTap();
    });
    ref.listen<PushInAppMessage?>(pushForegroundProvider, (_, next) {
      if (next != null) _show(next);
    });
    if (AppLocalizations.of(context) case final l10n?) _ensureChannel(l10n);
    return widget.child;
  }
}

