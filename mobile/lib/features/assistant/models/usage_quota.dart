import 'package:flutter/foundation.dart';

import '../../../core/data/json.dart';

/// R7b: الحصة اليومية من الخادم (تحليل الصور `GET /analysis/chart-image/quota` =
/// `ChartQuota`، والشات `GET /ai/chat/quota` + `quota` بجواب الشات = `AIChatQuota`):
/// `{limit, used, remaining, resets_at}`، يوم UTC. التطبيق ما بيخمّن رقم أبدًا:
/// بدون جواب مقروء = ما في سطر حصة.
@immutable
final class UsageQuota {
  const UsageQuota({required this.limit, required this.used, required this.remaining, required this.resetsAt});

  final int limit;
  final int used;
  final int remaining;

  /// 00:00 UTC الجاي (من الخادم)
  final DateTime resetsAt;

  bool get reached => remaining <= 0;

  /// null = ناقص أو مش مقروء (السطر بينخفى)
  static UsageQuota? fromJson(Json? json) {
    final limit = json?.integer('limit');
    final used = json?.integer('used');
    final remaining = json?.integer('remaining');
    final resetsAt = json?.dateTime('resets_at');
    if (limit == null || limit <= 0 || used == null || used < 0 || remaining == null || remaining < 0 || resetsAt == null) {
      return null;
    }
    return UsageQuota(limit: limit, used: used, remaining: remaining > limit ? limit : remaining, resetsAt: resetsAt);
  }

  /// الحد خلص (429 `quota_exceeded`) لحد [resetAt] (أو نفس وقت الخادم القديم)
  UsageQuota exhausted({DateTime? resetAt}) =>
      UsageQuota(limit: limit, used: limit, remaining: 0, resetsAt: resetAt ?? resetsAt);

  @override
  bool operator ==(Object other) =>
      other is UsageQuota &&
      other.limit == limit &&
      other.used == used &&
      other.remaining == remaining &&
      other.resetsAt == resetsAt;

  @override
  int get hashCode => Object.hash(limit, used, remaining, resetsAt);
}
