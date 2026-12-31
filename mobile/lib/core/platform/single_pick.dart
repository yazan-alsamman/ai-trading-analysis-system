import 'dart:async';

import 'package:flutter/services.dart';
import 'package:flutter/widgets.dart';

/// file_picker / image_picker: اختيار سابق لسا معلّق بالـ plugin (مثلًا قفل
/// التطبيقات عند Huawei قطع المنتقي وما رجّع نتيجة).
bool isPickerAlreadyActive(Object error) => error is PlatformException && error.code == 'already_active';

/// FINAL-PICKER: المنتقي رد `already_active`؛ الحالة انمسحت ومسموح محاولة جديدة.
class PickerAlreadyActive implements Exception {
  const PickerAlreadyActive();
}

/// FINAL-PICKER: اختيار واحد بنفس الوقت، وما في زر بيضل يلفّ:
/// - [run] تاني وهو شغّال = مهمل (null) بلا ما ينفتح منتقي تاني.
/// - `already_active` = [PickerAlreadyActive] والحالة بترجع جاهزة.
/// - التطبيق راح ورجع (المنتقي انسكّر) وما وصلت نتيجة خلال [grace] = الاختيار
///   ضايع: [run] بيرجع null والزر بيرجع عادي. نتيجة متأخرة بتروح لـ `onLate`
///   (إذا ما في محاولة جديدة شغّالة)، وإلا بتنهمل.
class SinglePick with WidgetsBindingObserver {
  SinglePick({this.grace = const Duration(seconds: 4)});

  final Duration grace;

  Completer<Object?>? _active;
  Timer? _timer;
  bool _wentAway = false;
  bool _observing = false;

  bool get busy => _active != null;

  Future<T?> run<T extends Object>(Future<T?> Function() pick, {void Function(T value)? onLate}) async {
    if (_active != null) return null;
    final done = Completer<Object?>();
    _active = done;
    _wentAway = false;
    _observe(true);
    Future<T?> started;
    try {
      started = pick();
    } catch (error, stack) {
      started = Future.error(error, stack);
    }
    started.then(
      (value) {
        if (!done.isCompleted) {
          done.complete(value);
        } else if (value != null && _active == null) {
          onLate?.call(value);
        }
      },
      onError: (Object error, StackTrace stack) {
        if (!done.isCompleted) done.completeError(isPickerAlreadyActive(error) ? const PickerAlreadyActive() : error, stack);
      },
    );
    try {
      return await done.future as T?;
    } finally {
      if (identical(_active, done)) _release();
    }
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    final active = _active;
    if (active == null) return;
    if (state == AppLifecycleState.resumed) {
      if (!_wentAway) return;
      _timer?.cancel();
      _timer = Timer(grace, () {
        if (!active.isCompleted) active.complete(null);
      });
    } else {
      _wentAway = true;
      _timer?.cancel();
    }
  }

  void _release() {
    _timer?.cancel();
    _timer = null;
    _active = null;
    _observe(false);
  }

  void _observe(bool on) {
    if (on == _observing) return;
    _observing = on;
    try {
      if (on) {
        WidgetsBinding.instance.addObserver(this);
      } else {
        WidgetsBinding.instance.removeObserver(this);
      }
    } on Object {
      // اختبار وحدة بلا binding: ما في دورة حياة للتطبيق نراقبها
    }
  }

  /// الشاشة انسكّرت: ولا مؤقّت ولا observer بيضلّوا
  void dispose() {
    final active = _active;
    _release();
    if (active != null && !active.isCompleted) active.complete(null);
  }
}
