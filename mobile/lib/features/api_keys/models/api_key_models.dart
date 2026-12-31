import 'package:flutter/foundation.dart';

import '../../../core/data/json.dart';
import '../../../core/network/api_exception.dart';
import '../../../core/network/api_time.dart';

// ═══════════════════════════════════════════════════════════
// Prompt 22: مفاتيح API (`backend/app/schemas/api_keys.py`). [ApiKeyInfo] =
// `ApiKeyRead` (ولا مرة المفتاح نفسه). المفتاح الكامل (`ApiKeyCreated.key`)
// بيوصل بـ [ApiKeyCreated] بس: من الطلب لنافذة العرض مرة وحدة، ولا provider ولا
// تخزين ولا log. `toString` ما بيكتبه أبدًا.
// ═══════════════════════════════════════════════════════════

/// `ApiKeyRead`
@immutable
final class ApiKeyInfo {
  const ApiKeyInfo({
    required this.id,
    required this.name,
    required this.prefix,
    required this.scopes,
    required this.createdAt,
    this.rateLimitPerMinute,
    this.expiresAt,
    this.lastUsedAt,
    this.revokedAt,
  });

  final String id;
  final String name;

  /// أول 8 أحرف بعد `tk_` (مش سرّي، للتمييز بس)
  final String prefix;
  final List<String> scopes;
  final int? rateLimitPerMinute;
  final DateTime? expiresAt;
  final DateTime? lastUsedAt;
  final DateTime? revokedAt;
  final DateTime createdAt;

  bool get revoked => revokedAt != null;

  bool isExpired(DateTime now) => expiresAt != null && !expiresAt!.isAfter(now);

  /// شغّال (مش ملغى ولا منتهي): الوحيد يلي بيتعدّل / بينلغى
  bool isActive(DateTime now) => !revoked && !isExpired(now);

  ApiKeyInfo copyWith({String? name, DateTime? revokedAt}) => ApiKeyInfo(
        id: id,
        name: name ?? this.name,
        prefix: prefix,
        scopes: scopes,
        createdAt: createdAt,
        rateLimitPerMinute: rateLimitPerMinute,
        expiresAt: expiresAt,
        lastUsedAt: lastUsedAt,
        revokedAt: revokedAt ?? this.revokedAt,
      );

  static ApiKeyInfo? fromJson(Object? raw) {
    final j = Json.from(raw);
    if (j == null) return null;
    final id = j.string('id'), name = j.string('name'), prefix = j.string('prefix');
    final createdAt = fromIsoUtc(j.raw['created_at']);
    if (id == null || id.isEmpty || name == null || prefix == null || createdAt == null) return null;
    final scopes = j.raw['scopes'];
    final revokedAt = fromIsoUtc(j.raw['revoked_at']);
    return ApiKeyInfo(
      id: id,
      name: name,
      prefix: prefix,
      scopes: scopes is List ? [for (final s in scopes) if (s is String) s] : const [],
      rateLimitPerMinute: j.integer('rate_limit_per_minute'),
      expiresAt: fromIsoUtc(j.raw['expires_at']),
      lastUsedAt: fromIsoUtc(j.raw['last_used_at']),
      // `revoked` محسوب من `revoked_at`؛ true بلا وقت = ملغى كمان
      revokedAt: revokedAt ?? (j.boolean('revoked') == true ? createdAt : null),
      createdAt: createdAt,
    );
  }

  @override
  bool operator ==(Object other) =>
      other is ApiKeyInfo &&
      other.id == id &&
      other.name == name &&
      other.prefix == prefix &&
      listEquals(other.scopes, scopes) &&
      other.rateLimitPerMinute == rateLimitPerMinute &&
      other.expiresAt == expiresAt &&
      other.lastUsedAt == lastUsedAt &&
      other.revokedAt == revokedAt &&
      other.createdAt == createdAt;

  @override
  int get hashCode => Object.hash(id, name, prefix, Object.hashAll(scopes), rateLimitPerMinute, expiresAt, lastUsedAt, revokedAt, createdAt);
}

/// `ApiKeyCreated`: المفتاح المحفوظ + المفتاح الكامل (مرة وحدة). ما بينحط بأي
/// provider: المنادي بيعطيه لنافذة العرض وبيتركه.
final class ApiKeyCreated {
  const ApiKeyCreated({required this.info, required this.secret});

  final ApiKeyInfo info;

  /// `key` (`tk_<prefix>_…`)
  final String secret;

  static ApiKeyCreated fromJson(Object? raw) {
    final info = ApiKeyInfo.fromJson(raw);
    final secret = Json.from(raw)?.string('key');
    if (info == null || secret == null || secret.isEmpty) {
      throw const ApiException(ApiErrorKind.server, message: 'bad api key');
    }
    return ApiKeyCreated(info: info, secret: secret);
  }

  /// ولا مرة المفتاح (log / رسالة خطأ)
  @override
  String toString() => 'ApiKeyCreated(${info.id}, ${info.prefix})';
}

/// `ScopeInfo`
@immutable
final class ApiKeyScope {
  const ApiKeyScope({required this.scope, this.description = '', this.adminOnly = false, this.grantable = true});

  final String scope;

  /// نص الخادم (إنجليزي): بيبيّن إذا ما في ترجمة للنطاق
  final String description;
  final bool adminOnly;
  final bool grantable;

  static ApiKeyScope? fromJson(Object? raw) {
    final j = Json.from(raw);
    final scope = j?.string('scope');
    if (j == null || scope == null || scope.isEmpty) return null;
    return ApiKeyScope(
      scope: scope,
      description: j.string('description') ?? '',
      adminOnly: j.boolean('admin_only') ?? false,
      grantable: j.boolean('grantable') ?? true,
    );
  }
}

/// `ApiKeyUsageDay`: يوم UTC (الأقدم أولًا)
@immutable
final class ApiKeyUsageDay {
  const ApiKeyUsageDay({required this.date, required this.requests, required this.rejected});

  /// اليوم (UTC، بلا وقت)
  final DateTime date;

  /// الطلبات المقبولة
  final int requests;

  /// المرفوضة بـ 429
  final int rejected;

  static ApiKeyUsageDay? fromJson(Object? raw) {
    final j = Json.from(raw);
    final text = j?.string('date');
    final parts = text?.split('-');
    if (j == null || parts == null || parts.length != 3) return null;
    final y = int.tryParse(parts[0]), m = int.tryParse(parts[1]), d = int.tryParse(parts[2]);
    if (y == null || m == null || d == null) return null;
    return ApiKeyUsageDay(date: DateTime.utc(y, m, d), requests: j.integer('requests') ?? 0, rejected: j.integer('rejected') ?? 0);
  }
}

/// مدد الانتهاء بنافذة الإنشاء (`expires_in_days`؛ null = ما بينتهي)
const List<int?> kApiKeyExpiryChoices = [30, 90, 365, null];

/// اسم المفتاح: 1–100 حرف (`Name`)
const int kApiKeyNameMax = 100;

/// 400 "At most N active API keys for your role" → N
int? apiKeyLimitFrom(Object error) {
  if (error is! ApiException || error.statusCode != 400) return null;
  final m = RegExp(r'At most (\d+) active API keys', caseSensitive: false).firstMatch(error.message ?? '');
  return int.tryParse(m?.group(1) ?? '');
}
