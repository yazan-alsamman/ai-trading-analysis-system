import 'dart:math';

final Random _secure = Random.secure();

/// UUID v4 عشوائي (R6c: `client_id` تبع رسالة المحادثة، الخادم بيطلب UUID).
/// بلا باكج: 16 بايت من [Random.secure] + بتات النسخة (4) والـ variant (10).
String uuidV4([Random? random]) {
  final r = random ?? _secure;
  final b = List<int>.generate(16, (_) => r.nextInt(256));
  b[6] = (b[6] & 0x0f) | 0x40;
  b[8] = (b[8] & 0x3f) | 0x80;
  final h = b.map((x) => x.toRadixString(16).padLeft(2, '0')).join();
  return '${h.substring(0, 8)}-${h.substring(8, 12)}-${h.substring(12, 16)}-${h.substring(16, 20)}-${h.substring(20)}';
}
