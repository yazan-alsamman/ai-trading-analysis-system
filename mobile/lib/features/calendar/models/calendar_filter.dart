import 'package:flutter/foundation.dart';

import '../../../core/network/api_time.dart';
import 'calendar_models.dart';

/// الفترة: هالأسبوع / الأسبوع الجاي (من الاثنين، أسبوع سوق الفوركس) / تواريخ مخصّصة
enum CalendarRange { thisWeek, nextWeek, custom }

/// طلب `GET /calendar/events` جاهز (أوقات UTC)
@immutable
final class CalendarQuery {
  const CalendarQuery({required this.start, required this.end, required this.currencies, required this.minImpact});

  final DateTime start;
  final DateTime end;

  /// `USD` أو `ALL`
  final String currencies;
  final EventImpact minImpact;

  Map<String, Object?> toQuery() => {
        'start': toIsoUtc(start),
        'end': toIsoUtc(end),
        'currencies': currencies,
        'min_impact': minImpact.api,
      };

  /// مفتاح الكاش (نفس الطلب = نفس النسخة المحفوظة)
  String get cacheKey => '${toIsoUtc(start)}|${toIsoUtc(end)}|$currencies|${minImpact.api}';

  @override
  bool operator ==(Object other) => other is CalendarQuery && other.cacheKey == cacheKey;

  @override
  int get hashCode => cacheKey.hashCode;
}

/// تصفية التقويم (بالذاكرة طول الجلسة). الافتراضي: هالأسبوع، أثر مرتفع + متوسط، الدولار.
@immutable
final class CalendarFilter {
  const CalendarFilter({
    this.range = CalendarRange.thisWeek,
    this.customStart,
    this.customEnd,
    this.impacts = defaultImpacts,
    this.allCurrencies = false,
  });

  /// حد الخادم لطلب واحد
  static const int maxDays = 31;

  static const Set<EventImpact> defaultImpacts = {EventImpact.high, EventImpact.medium};

  /// العملة الافتراضية (أخبار الدولار بتحرّك الذهب)
  static const String defaultCurrency = 'USD';
  static const String allCurrenciesCode = 'ALL';

  final CalendarRange range;

  /// [CalendarRange.custom]: أول وآخر يوم (محلي، الاتنين ضمن الفترة)
  final DateTime? customStart;
  final DateTime? customEnd;

  /// المستويات المعروضة (مش فاضية أبدًا)
  final Set<EventImpact> impacts;
  final bool allCurrencies;

  bool get isDefault =>
      range == CalendarRange.thisWeek && !allCurrencies && setEquals(impacts, defaultImpacts);

  /// عدد أيام فترة مخصّصة (الطرفين ضمن الفترة)
  static int daysIn(DateTime first, DateTime last) =>
      DateTime.utc(last.year, last.month, last.day).difference(DateTime.utc(first.year, first.month, first.day)).inDays + 1;

  /// الفترة المخصّصة مقبولة؟ (آخر يوم مش قبل الأول، و ≤ [maxDays])
  static bool validCustom(DateTime first, DateTime last) {
    final days = daysIn(first, last);
    return days >= 1 && days <= maxDays;
  }

  /// بداية (منتصف ليل محلي) ونهاية (مستثناة) الفترة بالنسبة لـ [now] المحلي
  ({DateTime start, DateTime end}) window(DateTime now) {
    final local = now.toLocal();
    final monday = DateTime(local.year, local.month, local.day - (local.weekday - DateTime.monday));
    switch (range) {
      case CalendarRange.thisWeek:
        return (start: monday, end: DateTime(monday.year, monday.month, monday.day + 7));
      case CalendarRange.nextWeek:
        return (
          start: DateTime(monday.year, monday.month, monday.day + 7),
          end: DateTime(monday.year, monday.month, monday.day + 14),
        );
      case CalendarRange.custom:
        final first = customStart ?? monday;
        final last = customEnd ?? first;
        return (
          start: DateTime(first.year, first.month, first.day),
          end: DateTime(last.year, last.month, last.day + 1),
        );
    }
  }

  CalendarQuery query(DateTime now) {
    final w = window(now);
    return CalendarQuery(
      start: w.start.toUtc(),
      end: w.end.toUtc(),
      currencies: allCurrencies ? allCurrenciesCode : defaultCurrency,
      minImpact: EventImpact.lowest(impacts),
    );
  }

  CalendarFilter copyWith({
    CalendarRange? range,
    DateTime? customStart,
    DateTime? customEnd,
    Set<EventImpact>? impacts,
    bool? allCurrencies,
  }) =>
      CalendarFilter(
        range: range ?? this.range,
        customStart: customStart ?? this.customStart,
        customEnd: customEnd ?? this.customEnd,
        impacts: impacts ?? this.impacts,
        allCurrencies: allCurrencies ?? this.allCurrencies,
      );

  @override
  bool operator ==(Object other) =>
      other is CalendarFilter &&
      other.range == range &&
      other.customStart == customStart &&
      other.customEnd == customEnd &&
      setEquals(other.impacts, impacts) &&
      other.allCurrencies == allCurrencies;

  @override
  int get hashCode => Object.hash(range, customStart, customEnd, Object.hashAllUnordered(impacts), allCurrencies);
}
