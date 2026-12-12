import 'package:flutter/widgets.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../view_models/notification_preferences_view_model.dart';
import '../view_models/notifications_live.dart';

/// R6d: طول ما الـ shell موجود (المستخدم داخل): الإشعارات الحية على topic
/// المستخدم ([notificationsLiveProvider]: الـ socket مفتوح بالواجهة ومع نت)،
/// ولغة نصوص الإشعارات = لغة التطبيق ([notificationLanguageSyncProvider]).
class NotificationsLiveScope extends ConsumerWidget {
  const NotificationsLiveScope({super.key, required this.child});

  final Widget child;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    ref.watch(notificationsLiveProvider);
    ref.watch(notificationLanguageSyncProvider);
    return child;
  }
}
