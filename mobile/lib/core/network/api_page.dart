import 'package:flutter/foundation.dart';

import '../data/json.dart';

// ═══════════════════════════════════════════════════════════
// ApiPage<T> - صفحة من قائمة (`Page_*` تبع الـ backend، R2)
// ═══════════════════════════════════════════════════════════
//
// `{"items": [...], "total": N, "limit": L, "offset": O}`. الصفحة الجاية:
// `offset += items.length` طالما `offset < total` (أقصى limit غالبًا 100).
//
// استثناءات (BACKEND_GUIDE §2.2) - ما بتمرّ من هون بنفس الشكل:
// - `/predictions` → `{items, total}` بس: [ApiPage.fromJson] بيقبلها (limit = عدد
//   العناصر، offset = 0 إذا ناقصين).
// - `/me/recommendations` و `/me/ai/follows` → قائمة عادية: [ApiPage.fromList].
// - `/calendar/events` → `{..., events: [...]}`: `itemsKey: 'events'`.
//
// الاسم ApiPage (مش Page) حتى ما يتضارب مع Page تبع Flutter (Navigator).

@immutable
final class ApiPage<T> {
  const ApiPage({required this.items, required this.total, required this.limit, required this.offset});

  final List<T> items;
  final int total;
  final int limit;
  final int offset;

  /// في صفحة بعدها؟
  bool get hasMore => offset + items.length < total;

  /// offset الصفحة الجاية
  int get nextOffset => offset + items.length;

  /// [item] بيرجّع null لعنصر ما بينقرا (بينتشال بهدوء، متل باقي الـ DTOs).
  /// null = الجسم مش صفحة.
  static ApiPage<E>? fromJson<E extends Object>(Object? raw, E? Function(Json item) item, {String itemsKey = 'items'}) {
    final json = Json.from(raw);
    if (json == null || json.raw[itemsKey] is! List) return null;
    final rawCount = (json.raw[itemsKey] as List).length;
    final items = [
      for (final entry in json.objects(itemsKey))
        if (item(entry) case final E value) value,
    ];
    return ApiPage<E>(
      items: items,
      total: json.integer('total') ?? rawCount,
      limit: json.integer('limit') ?? rawCount,
      offset: json.integer('offset') ?? 0,
    );
  }

  /// قائمة عادية (بدون total) = صفحة وحدة كاملة
  static ApiPage<E>? fromList<E extends Object>(Object? raw, E? Function(Json item) item) {
    if (raw is! List) return null;
    final items = [
      for (final entry in raw)
        if (Json.from(entry) case final json?)
          if (item(json) case final E value) value,
    ];
    return ApiPage<E>(items: items, total: raw.length, limit: raw.length, offset: 0);
  }
}
