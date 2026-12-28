import 'package:flutter/foundation.dart';

import '../../../core/data/json.dart';
import '../../../core/network/api_time.dart';
import '../../markets/models/market_session.dart';

// ═══════════════════════════════════════════════════════════
// حركة الذهب المتوقعة اليوم - models (عقد `/ai/volatility/today` و`/ai/volatility`)
// ═══════════════════════════════════════════════════════════
//
// يوم التداول بنيويورك (17:00 → 17:00، اسمه يوم الإغلاق)؛ القيمة بتنعرف من
// 02:00 نيويورك وبتضل ثابتة لآخر اليوم (16:45). `level` ولا مرة منترجمه:
// منعرض `level_label` بلغة التطبيق متل ما بعته الخادم.

/// ساعة بداية النافذة بنيويورك (القيمة بتطلع من وقتها)
const int kVolatilityWindowOpensHour = 2;

/// آخر النافذة بنيويورك: 16:45
const int kVolatilityWindowClosesHour = 16;
const int kVolatilityWindowClosesMinute = 45;

/// يوم التداول بنيويورك تبع [utc] (17:00 → 17:00، اسمه يوم الإغلاق) - نفس
/// `trading_day` بالخادم. سنة / شهر / يوم بس.
DateTime newYorkTradingDay(DateTime utc) {
  final wall = newYorkWallTime(utc);
  final day = DateTime.utc(wall.year, wall.month, wall.day);
  return wall.hour >= 17 ? DateTime.utc(day.year, day.month, day.day + 1) : day;
}

/// أول يوم تداول (اتنين → جمعة) من [day] وطالع
DateTime nextWeekday(DateTime day) {
  var d = DateTime.utc(day.year, day.month, day.day);
  while (d.weekday > DateTime.friday) {
    d = DateTime.utc(d.year, d.month, d.day + 1);
  }
  return d;
}

/// إيمتى بتبلّش نافذة [day] (02:00 نيويورك، UTC)
DateTime volatilityWindowOpens(DateTime day) => newYorkToUtc(day, kVolatilityWindowOpensHour);

/// إيمتى بتخلص نافذة [day] (16:45 نيويورك، UTC)
DateTime volatilityWindowCloses(DateTime day) =>
    newYorkToUtc(day, kVolatilityWindowClosesHour, kVolatilityWindowClosesMinute);

/// بداية يوم التداول الجاي بعد [day] (17:00 نيويورك من يوم [day]، UTC)
DateTime tradingDayEnds(DateTime day) => newYorkToUtc(day, 17);

/// نص بلغتين من الخادم (`level_label`، `state_label`)
@immutable
final class LocalizedLabel {
  const LocalizedLabel({required this.ar, required this.en});

  final String ar;
  final String en;

  /// بلغة التطبيق (عربي = ar، غير هيك en)
  String of(String languageCode) => languageCode == 'ar' ? ar : en;

  static LocalizedLabel? fromJson(Json? json) {
    final ar = json?.string('ar')?.trim(), en = json?.string('en')?.trim();
    if (ar == null || en == null || ar.isEmpty || en.isEmpty) return null;
    return LocalizedLabel(ar: ar, en: en);
  }

  Map<String, Object?> toJson() => {'ar': ar, 'en': en};

  @override
  bool operator ==(Object other) => other is LocalizedLabel && other.ar == ar && other.en == en;

  @override
  int get hashCode => Object.hash(ar, en);
}

/// p20 / p50 / p80 (أي واحد ممكن يكون null)
@immutable
final class Quantiles {
  const Quantiles({this.p20, this.p50, this.p80});

  final double? p20;
  final double? p50;
  final double? p80;

  /// الحدّين موجودين ومرتّبين (منرسم الشريط بس هيك)
  bool get hasBand => p20 != null && p80 != null && p20! >= 0 && p80! >= p20!;

  bool get isEmpty => p20 == null && p50 == null && p80 == null;

  static Quantiles? fromJson(Json? json) {
    if (json == null) return null;
    final q = Quantiles(p20: json.number('p20'), p50: json.number('p50'), p80: json.number('p80'));
    return q.isEmpty ? null : q;
  }

  Map<String, Object?> toJson() => {'p20': p20, 'p50': p50, 'p80': p80};
}

/// تكاليف التداول (20 يوم، معلومة بس): منعرض `state_label` بس
@immutable
final class CostRegime {
  const CostRegime({required this.status, this.state, this.stateLabel});

  final String status;
  final String? state;
  final LocalizedLabel? stateLabel;

  static CostRegime? fromJson(Json? json) {
    final status = json?.string('status');
    if (json == null || status == null) return null;
    return CostRegime(status: status, state: json.string('state'), stateLabel: LocalizedLabel.fromJson(json.object('state_label')));
  }

  Map<String, Object?> toJson() => {'status': status, 'state': state, 'state_label': stateLabel?.toJson()};
}

/// خبر من أخبار اليوم (`{ts, title, top3}`)
@immutable
final class VolatilityNews {
  const VolatilityNews({required this.at, required this.title, required this.top3});

  /// UTC
  final DateTime at;
  final String title;

  /// من أهم 3 أحداث اليوم
  final bool top3;

  static VolatilityNews? fromJson(Json json) {
    final at = fromIsoUtc(json.raw['ts']);
    final title = json.string('title')?.trim();
    if (at == null || title == null || title.isEmpty) return null;
    return VolatilityNews(at: at, title: title, top3: json.boolean('top3') ?? false);
  }

  Map<String, Object?> toJson() => {'ts': toIsoUtc(at), 'title': title, 'top3': top3};
}

/// يوم محفوظ (`VolatilityRead`، أو `VolatilityToday` لما مش pending)
@immutable
final class VolatilityDay {
  const VolatilityDay({
    required this.instrumentId,
    required this.day,
    required this.status,
    this.expectedMovePct,
    this.rangePct,
    this.rangeUsd,
    this.level,
    this.levelLabel,
    this.costRegime,
    this.news = const [],
    this.createdAt,
  });

  final String instrumentId;

  /// يوم التداول بنيويورك (UTC منتصف الليل، السنة / الشهر / اليوم بس)
  final DateTime day;
  final String status;
  final double? expectedMovePct;
  final Quantiles? rangePct;
  final Quantiles? rangeUsd;

  /// متل ما وصل (ما منترجمه)
  final String? level;
  final LocalizedLabel? levelLabel;
  final CostRegime? costRegime;
  final List<VolatilityNews> news;
  final DateTime? createdAt;

  /// المدى الوسيط بالدولار (رقم العنوان)
  double? get medianUsd => rangeUsd?.p50;

  /// المدى الوسيط بالنسبة (احتياط لما ما في دولار)
  double? get medianPct => rangePct?.p50 ?? expectedMovePct;

  static VolatilityDay? fromJson(Json? json) {
    if (json == null) return null;
    final id = json.string('instrument_id');
    final day = parseDay(json.string('day'));
    final status = json.string('status');
    if (id == null || day == null || status == null) return null;
    return VolatilityDay(
      instrumentId: id,
      day: day,
      status: status,
      expectedMovePct: json.number('expected_move_pct'),
      rangePct: Quantiles.fromJson(json.object('range_pct')),
      rangeUsd: Quantiles.fromJson(json.object('range_usd')),
      level: json.string('level'),
      levelLabel: LocalizedLabel.fromJson(json.object('level_label')),
      costRegime: CostRegime.fromJson(json.object('cost_regime')),
      news: mapValid(json.objects('news'), VolatilityNews.fromJson)..sort((a, b) => a.at.compareTo(b.at)),
      createdAt: fromIsoUtc(json.raw['created_at']),
    );
  }

  /// نفس شكل الـ API (الكاش بيرجع يقراها بـ [fromJson])
  Map<String, Object?> toJson() => {
        'instrument_id': instrumentId,
        'day': dayText(day),
        'status': status,
        'expected_move_pct': expectedMovePct,
        'range_pct': rangePct?.toJson(),
        'range_usd': rangeUsd?.toJson(),
        'level': level,
        'level_label': levelLabel?.toJson(),
        'cost_regime': costRegime?.toJson(),
        'news': [for (final n in news) n.toJson()],
        'created_at': createdAt == null ? null : toIsoUtc(createdAt!),
      };

  /// "2026-11-13" → تاريخ UTC
  static DateTime? parseDay(String? value) {
    final match = RegExp(r'^(\d{4})-(\d{2})-(\d{2})').firstMatch(value ?? '');
    if (match == null) return null;
    return DateTime.utc(int.parse(match[1]!), int.parse(match[2]!), int.parse(match[3]!));
  }

  static String dayText(DateTime d) =>
      '${d.year.toString().padLeft(4, '0')}-${d.month.toString().padLeft(2, '0')}-${d.day.toString().padLeft(2, '0')}';
}

/// ليش قيمة اليوم مش موجودة لسّا
enum PendingReason {
  /// قبل 02:00 نيويورك
  beforeWindow('before_window'),

  /// سبت أو أحد
  weekend('weekend'),

  /// ما وصل جواب `ok` لسّا (وأي سبب جديد ما منعرفه)
  notReceived('not_received');

  const PendingReason(this.api);

  final String api;

  static PendingReason fromApi(String? value) =>
      values.firstWhere((r) => r.api == value, orElse: () => PendingReason.notReceived);
}

/// جواب `GET /ai/volatility/today`: يوم جاهز، أو pending مع السبب
@immutable
sealed class VolatilityToday {
  const VolatilityToday();

  /// يوم التداول بنيويورك يلي الجواب عنه
  DateTime get day;

  static VolatilityToday? fromJson(Json? json) {
    if (json == null) return null;
    if (json.string('status') == 'pending') {
      final day = VolatilityDay.parseDay(json.string('day'));
      if (day == null) return null;
      return VolatilityPending(day: day, reason: PendingReason.fromApi(json.string('reason')));
    }
    final ready = VolatilityDay.fromJson(json);
    return ready == null ? null : VolatilityReady(ready);
  }
}

final class VolatilityReady extends VolatilityToday {
  const VolatilityReady(this.value, {this.savedAt});

  final VolatilityDay value;

  /// انخدم من النسخة المحفوظة عالهاتف (وقت حفظها)؛ null = حيّ
  final DateTime? savedAt;

  @override
  DateTime get day => value.day;
}

final class VolatilityPending extends VolatilityToday {
  const VolatilityPending({required this.day, required this.reason});

  @override
  final DateTime day;
  final PendingReason reason;

  /// إيمتى رح تطلع القيمة (UTC): before_window = 02:00 نيويورك من [day]؛
  /// weekend = 02:00 نيويورك من أول يوم اتنين → جمعة بعد [day]؛ not_received = null
  DateTime? get expectedAt => switch (reason) {
        PendingReason.beforeWindow => volatilityWindowOpens(nextWeekday(day)),
        PendingReason.weekend => volatilityWindowOpens(nextWeekday(day)),
        PendingReason.notReceived => null,
      };
}
