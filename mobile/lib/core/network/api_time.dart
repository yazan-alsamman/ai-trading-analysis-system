// ═══════════════════════════════════════════════════════════
// أوقات الـ API (R2، BACKEND_GUIDE §2.2)
// ═══════════════════════════════════════════════════════════
//
// - أغلب الحقول: ISO-8601 UTC (`2026-11-16T22:30:00Z`).
// - الشموع والـ WebSocket (`time`): unix **ثواني** UTC.
// كل شي بيضل UTC جوّا التطبيق؛ التحويل للوقت المحلي بس وقت العرض.
// (قراءة حقل من Map: `Json.dateTime(key)` بـ core/data/json.dart بيقبل الاتنين.)

/// unix ثواني → UTC (null إذا القيمة مش رقم صالح)
DateTime? fromUnixSeconds(Object? value) {
  final seconds = switch (value) {
    num() when value.isFinite => value,
    String() => num.tryParse(value),
    _ => null,
  };
  if (seconds == null || !seconds.isFinite) return null;
  return DateTime.fromMillisecondsSinceEpoch((seconds * 1000).round(), isUtc: true);
}

/// UTC → unix ثواني (للطلبات: `start` / `end` تبع الشموع)
int toUnixSeconds(DateTime time) => time.toUtc().millisecondsSinceEpoch ~/ 1000;

/// ISO-8601 → UTC. نص بدون منطقة زمنية بيتعامل كـ UTC (مش وقت الجهاز).
DateTime? fromIsoUtc(Object? value) {
  if (value is! String || value.trim().isEmpty) return null;
  final text = value.trim();
  final hasZone = RegExp(r'(Z|[+-]\d{2}:?\d{2})$', caseSensitive: false).hasMatch(text);
  return DateTime.tryParse(hasZone ? text : '${text}Z')?.toUtc();
}

/// UTC → ISO-8601 بـ `Z` (للطلبات: `expires_at`، `from`، `to`...)
String toIsoUtc(DateTime time) => time.toUtc().toIso8601String();
