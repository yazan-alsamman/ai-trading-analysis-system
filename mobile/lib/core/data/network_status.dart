import 'dart:async';

import 'package:flutter/foundation.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../network/connectivity_source.dart';

// ═══════════════════════════════════════════════════════════
// Network Status - حالة الاتصال
// ═══════════════════════════════════════════════════════════
//
// المصدر الوحيد لحالة الاتصال بالتطبيق - شريط "غير متصل" وأي شاشة بدها
// تعرف إذا البيانات حيّة أو آخر نسخة محفوظة بتقرأ من هون.
//
// E1: الحالة من مصدر الاتصال الحقيقي ([connectivitySourceProvider]،
// connectivity_plus). قبل أول قراءة = online (ما منحبس الشاشات بلحظة
// الإقلاع). R10b: "Simulate offline" (debug) انحذف بالكامل: الحالة من الجهاز بس.

enum NetworkStatus { online, offline }

class NetworkStatusViewModel extends Notifier<NetworkStatus> {
  /// [initial] = الحالة قبل أول قراءة من الجهاز (online بالتطبيق؛ الاختبارات
  /// بتبلّش offline من أول فريم)
  NetworkStatusViewModel({this.initial = NetworkStatus.online});

  final NetworkStatus initial;

  /// آخر حالة من الجهاز
  late NetworkStatus _device = initial;

  /// وصل تغيير قبل القراءة الأولى (أحدث منها)
  bool _changed = false;

  @override
  NetworkStatus build() {
    final source = ref.watch(connectivitySourceProvider);
    final sub = source.changes().listen(
      (status) {
        _changed = true;
        _device = status;
        _publish();
      },
      // مصدر ما بيشتغل (منصة بدون plugin) = منضل على آخر حالة
      onError: (Object error) => debugPrint('NetworkStatus: connectivity stream failed: $error'),
    );
    ref.onDispose(sub.cancel);
    unawaited(source.current().then((status) {
      // تغيير وصل قبل القراءة الأولى أحدث منها
      if (_changed) return;
      _device = status;
      _publish();
    }, onError: (Object error) => debugPrint('NetworkStatus: connectivity check failed: $error')));
    return _device;
  }

  void _publish() {
    if (_device != state) state = _device;
  }

  /// للاختبارات بس: متل تغيير وصل من الجهاز (ما في أي واجهة بتستعمله)
  @visibleForTesting
  void set(NetworkStatus status) {
    _changed = true;
    _device = status;
    _publish();
  }
}

final networkStatusProvider =
    NotifierProvider<NetworkStatusViewModel, NetworkStatus>(NetworkStatusViewModel.new);
