import 'package:flutter/foundation.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

// ═══════════════════════════════════════════════════════════
// Debug tools - أدوات التطوير (R10b)
// ═══════════════════════════════════════════════════════════
//
// قسم Developer بالـ Settings ومعرض الـ design system بيظهروا بنسخ الـ debug
// بس، ولا مرة بالـ release. الاختبارات بتبدّل القيمة لتجرّب الحالتين.

final debugToolsEnabledProvider = Provider<bool>((ref) => kDebugMode);

/// R10b: برّا الـ debug ولا سطر debugPrint بيطلع عالـ logcat (أخطاء ممكن فيها
/// عنوان أو بيانات شخصية). [debug] للاختبار.
void silenceDebugLogsOutsideDebug({bool debug = kDebugMode}) {
  if (debug) return;
  debugPrint = (String? message, {int? wrapWidth}) {};
}
