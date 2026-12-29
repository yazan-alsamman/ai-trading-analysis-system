import 'package:flutter/foundation.dart';

import '../../../core/data/json.dart';
import '../../../core/network/api_time.dart';

// ═══════════════════════════════════════════════════════════
// التقويم الاقتصادي - models (عقد `GET /calendar/events` و`/history`)
// ═══════════════════════════════════════════════════════════
//
// كل الأوقات UTC جوّا التطبيق؛ اليوم المحلي بس وقت العرض والتجميع.
// حدث بلا وقت دقيق (`scheduled_at` null، "All Day" / "Tentative") بيتجمّع
// بيومه بنيويورك (`scheduled_date`) متل الخادم.

/// أثر الحدث (ترتيب الخادم: holiday < low < medium < high)
enum EventImpact {
  holiday('holiday'),
  low('low'),
  medium('medium'),
  high('high');

  const EventImpact(this.api);

  /// القيمة بالـ API (`min_impact`، `impact`)
  final String api;

  static EventImpact? fromApi(String? value) {
    for (final impact in values) {
      if (impact.api == value) return impact;
    }
    return null;
  }

  /// الأقل بين مجموعة (للـ `min_impact`)
  static EventImpact lowest(Iterable<EventImpact> impacts) =>
      impacts.reduce((a, b) => a.index <= b.index ? a : b);
}

/// القيمة الفعلية مقابل المتوقعة - مقارنة الأرقام المحلّلة بس، بلا حكم
/// "أحسن / أسوأ" (هالشي بيعتمد عالمؤشر، وما منخمّن)
enum ReleaseOutcome { above, inLine, below }

/// نسخة وحدة من حدث (الأحدث المعروفة بالقائمة)
@immutable
final class EconomicEvent {
  const EconomicEvent({
    required this.eventKey,
    required this.scheduledAt,
    required this.scheduledDate,
    required this.timeLabel,
    required this.currency,
    required this.impact,
    required this.title,
    required this.actual,
    required this.forecast,
    required this.previous,
    required this.actualValue,
    required this.forecastValue,
    required this.previousValue,
    required this.fetchedAt,
    required this.source,
  });

  final String eventKey;

  /// UTC؛ null = بلا وقت دقيق ([timeLabel])
  final DateTime? scheduledAt;

  /// يوم الحدث بنيويورك (سنة / شهر / يوم بس)
  final DateTime scheduledDate;

  /// "All Day"، "Tentative"... (نص المصدر)
  final String? timeLabel;
  final String currency;
  final EventImpact impact;
  final String title;

  /// النص متل ما انتشر ("0.3%")
  final String? actual;
  final String? forecast;
  final String? previous;

  /// الأرقام المحلّلة بالخادم (% مشالة، K/M/B مضروبة)
  final double? actualValue;
  final double? forecastValue;
  final double? previousValue;

  /// إيمتى صارت هالنسخة معروفة
  final DateTime fetchedAt;
  final String source;

  /// انتشر الرقم الفعلي؟
  bool get isReleased => actual != null && actual!.trim().isNotEmpty;

  bool get hasExactTime => scheduledAt != null;

  /// في شي من الفعلي / المتوقع / السابق؟
  bool get hasFigures => [actual, forecast, previous].any((v) => v != null && v.trim().isNotEmpty);

  /// لسّا ما صدر؟ وقته بعد [now]، أو بلا وقت ويومه اليوم أو بعده ([toLocal] للاختبارات)
  bool isUpcoming(DateTime now, [DateTime Function(DateTime utc)? toLocal]) {
    final at = scheduledAt;
    if (at != null) return at.isAfter(now);
    final local = toLocal == null ? now.toLocal() : toLocal(now.toUtc());
    return !displayDay(toLocal).isBefore(DateTime(local.year, local.month, local.day));
  }

  /// فوق / تحت / مطابق للمتوقع - بس لما الرقمين المحلّلين موجودين
  ReleaseOutcome? get outcome {
    final a = actualValue, f = forecastValue;
    if (a == null || f == null) return null;
    final tolerance = 1e-9 * (a.abs() > f.abs() ? a.abs() : f.abs()).clamp(1, double.infinity);
    if ((a - f).abs() <= tolerance) return ReleaseOutcome.inLine;
    return a > f ? ReleaseOutcome.above : ReleaseOutcome.below;
  }

  /// يوم العرض: يوم [scheduledAt] بتوقيت الهاتف ([toLocal] للاختبارات: منطقة
  /// زمنية ثابتة)، وإلا يوم نيويورك متل ما هو
  DateTime displayDay([DateTime Function(DateTime utc)? toLocal]) {
    final at = scheduledAt;
    if (at == null) return DateTime(scheduledDate.year, scheduledDate.month, scheduledDate.day);
    final local = toLocal == null ? at.toLocal() : toLocal(at);
    return DateTime(local.year, local.month, local.day);
  }

  /// من `EventRead`؛ null = عنصر ناقص (بينشال بهدوء)
  static EconomicEvent? fromJson(Json json) {
    final key = json.string('event_key');
    final title = json.string('title');
    final currency = json.string('currency');
    final day = _date(json.string('scheduled_date'));
    final impact = EventImpact.fromApi(json.string('impact'));
    final fetched = fromIsoUtc(json.raw['fetched_at']);
    if (key == null || key.isEmpty || title == null || currency == null || day == null || impact == null || fetched == null) {
      return null;
    }
    String? text(String field) {
      final v = json.string(field)?.trim();
      return v == null || v.isEmpty ? null : v;
    }

    return EconomicEvent(
      eventKey: key,
      scheduledAt: fromIsoUtc(json.raw['scheduled_at']),
      scheduledDate: day,
      timeLabel: text('time_label'),
      currency: currency,
      impact: impact,
      title: title,
      actual: text('actual'),
      forecast: text('forecast'),
      previous: text('previous'),
      actualValue: json.number('actual_value'),
      forecastValue: json.number('forecast_value'),
      previousValue: json.number('previous_value'),
      fetchedAt: fetched,
      source: json.string('source') ?? '',
    );
  }

  /// نفس شكل `EventRead` (الكاش بيرجع يقراها بـ [fromJson])
  Map<String, Object?> toJson() => {
        'event_key': eventKey,
        'scheduled_at': scheduledAt == null ? null : toIsoUtc(scheduledAt!),
        'scheduled_date': _dateText(scheduledDate),
        'time_label': timeLabel,
        'currency': currency,
        'impact': impact.api,
        'title': title,
        'actual': actual,
        'forecast': forecast,
        'previous': previous,
        'actual_value': actualValue,
        'forecast_value': forecastValue,
        'previous_value': previousValue,
        'fetched_at': toIsoUtc(fetchedAt),
        'source': source,
      };

  /// "2026-12-28" → تاريخ (UTC منتصف الليل، السنة / الشهر / اليوم بس بيهمّوا)
  static DateTime? _date(String? value) {
    final match = RegExp(r'^(\d{4})-(\d{2})-(\d{2})').firstMatch(value ?? '');
    if (match == null) return null;
    return DateTime.utc(int.parse(match[1]!), int.parse(match[2]!), int.parse(match[3]!));
  }

  static String _dateText(DateTime d) =>
      '${d.year.toString().padLeft(4, '0')}-${d.month.toString().padLeft(2, '0')}-${d.day.toString().padLeft(2, '0')}';
}

/// جواب `GET /calendar/events` (`EventList`)
@immutable
final class CalendarWeek {
  const CalendarWeek({required this.start, required this.end, required this.events, this.savedAt});

  final DateTime start;
  final DateTime end;
  final List<EconomicEvent> events;

  /// انخدم من الكاش (وقت الحفظ)؛ null = حيّ من الخادم
  final DateTime? savedAt;

  static CalendarWeek? fromJson(Json? json) {
    if (json == null) return null;
    final start = fromIsoUtc(json.raw['start']);
    final end = fromIsoUtc(json.raw['end']);
    if (start == null || end == null || json.raw['events'] is! List) return null;
    return CalendarWeek(start: start, end: end, events: mapValid(json.objects('events'), EconomicEvent.fromJson));
  }

  Map<String, Object?> toJson() => {
        'start': toIsoUtc(start),
        'end': toIsoUtc(end),
        'events': [for (final e in events) e.toJson()],
      };

  CalendarWeek copyWith({List<EconomicEvent>? events, DateTime? savedAt}) =>
      CalendarWeek(start: start, end: end, events: events ?? this.events, savedAt: savedAt ?? this.savedAt);

  /// الخادم بيقبل حد أدنى بس (`min_impact`)؛ هون بنخلّي المستويات المختارة بالضبط
  CalendarWeek onlyImpacts(Set<EventImpact> impacts) =>
      copyWith(events: [for (final e in events) if (impacts.contains(e.impact)) e]);
}

/// جواب `GET /calendar/events/{key}/history` (`EventHistory`): الأقدم أول
@immutable
final class EventHistory {
  const EventHistory({required this.eventKey, required this.versions, this.savedAt});

  final String eventKey;

  /// الأقدم أول (متل الخادم)
  final List<EconomicEvent> versions;
  final DateTime? savedAt;

  /// آخر نسخة (null = ولا نسخة صالحة)
  EconomicEvent? get latest => versions.isEmpty ? null : versions.last;

  /// نقاط الرسم: القيم الفعلية المحلّلة بالترتيب (الأقدم أول)
  List<({DateTime time, double value})> get actualPoints => [
        for (final v in versions)
          if (v.actualValue case final value?) (time: v.fetchedAt, value: value),
      ];

  static EventHistory? fromJson(Json? json) {
    if (json == null) return null;
    final key = json.string('event_key');
    if (key == null || json.raw['versions'] is! List) return null;
    return EventHistory(eventKey: key, versions: mapValid(json.objects('versions'), EconomicEvent.fromJson));
  }

  Map<String, Object?> toJson() => {
        'event_key': eventKey,
        'versions': [for (final v in versions) v.toJson()],
      };

  EventHistory withSavedAt(DateTime at) => EventHistory(eventKey: eventKey, versions: versions, savedAt: at);
}

/// يوم بالقائمة وأحداثه (يلي بلا وقت أول، بعدين حسب الوقت)
@immutable
final class CalendarDay {
  const CalendarDay(this.day, this.events);

  /// منتصف ليل اليوم (محلي)
  final DateTime day;
  final List<EconomicEvent> events;
}

/// تجميع حسب اليوم المحلي ([toLocal] للاختبارات). الأيام مرتّبة؛ جوّا اليوم:
/// بلا وقت أول (متل المصدر)، بعدين حسب الوقت، والتساوي بترتيب الخادم.
List<CalendarDay> groupByDay(List<EconomicEvent> events, {DateTime Function(DateTime utc)? toLocal}) {
  final byDay = <DateTime, List<(int, EconomicEvent)>>{};
  for (final (i, e) in events.indexed) {
    byDay.putIfAbsent(e.displayDay(toLocal), () => []).add((i, e));
  }
  final days = byDay.keys.toList()..sort();
  return [
    for (final day in days)
      CalendarDay(
        day,
        [
          for (final (_, e) in (byDay[day]!
            ..sort((a, b) {
              final at = a.$2.scheduledAt, bt = b.$2.scheduledAt;
              if (at == null && bt != null) return -1;
              if (at != null && bt == null) return 1;
              final byTime = at == null ? 0 : at.compareTo(bt!);
              return byTime != 0 ? byTime : a.$1.compareTo(b.$1);
            })))
            e,
        ],
      ),
  ];
}
