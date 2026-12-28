import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/data/network_status.dart';
import '../data/calendar_repository.dart';
import '../models/calendar_filter.dart';
import '../models/calendar_models.dart';

/// ساعة التقويم (الاختبارات: وقت ثابت)
final calendarClockProvider = Provider<DateTime Function()>((ref) => DateTime.now);

/// التصفية الحالية: بالذاكرة طول الجلسة (ما بتنحفظ عالهاتف)
final calendarFilterProvider = StateProvider<CalendarFilter>((ref) => const CalendarFilter());

/// بلا اتصال → رجع الاتصال: تحميل من جديد (نسخة حيّة بدل المحفوظة / حالة الـ offline)
void _reloadWhenBackOnline(Ref ref) {
  ref.listen<NetworkStatus>(networkStatusProvider, (previous, next) {
    if (previous == NetworkStatus.offline && next == NetworkStatus.online) ref.invalidateSelf();
  });
}

/// أحداث الفترة المختارة، بالمستويات المختارة بالضبط
final calendarEventsProvider = FutureProvider.autoDispose<CalendarWeek>((ref) async {
  final filter = ref.watch(calendarFilterProvider);
  _reloadWhenBackOnline(ref);
  final query = filter.query(ref.read(calendarClockProvider)());
  final week = await ref.watch(calendarRepositoryProvider).events(query);
  return week.onlyImpacts(filter.impacts);
});

/// كل نسخ حدث (الأقدم أول)
final calendarHistoryProvider = FutureProvider.autoDispose.family<EventHistory, String>((ref, eventKey) async {
  _reloadWhenBackOnline(ref);
  return ref.watch(calendarRepositoryProvider).history(eventKey);
});

/// كرت الـ Home: أقرب حدث دولار أثره مرتفع خلال 7 أيام (من منتصف ليل اليوم).
/// null = ما في شي. مستقل عن تصفية الشاشة.
final calendarNextEventProvider = FutureProvider.autoDispose<EconomicEvent?>((ref) async {
  _reloadWhenBackOnline(ref);
  final now = ref.read(calendarClockProvider)();
  final local = now.toLocal();
  final today = DateTime(local.year, local.month, local.day);
  final query = CalendarQuery(
    start: today.toUtc(),
    end: DateTime(today.year, today.month, today.day + 7).toUtc(),
    currencies: CalendarFilter.defaultCurrency,
    minImpact: EventImpact.high,
  );
  final week = await ref.watch(calendarRepositoryProvider).events(query);
  return nextEvent(week.events, now);
});

/// أول حدث مرتفع الأثر لسّا ما صار: وقته بعد [now]، أو بلا وقت ويومه اليوم أو بعده
EconomicEvent? nextEvent(List<EconomicEvent> events, DateTime now, {DateTime Function(DateTime utc)? toLocal}) {
  final local = toLocal == null ? now.toLocal() : toLocal(now.toUtc());
  final today = DateTime(local.year, local.month, local.day);
  final upcoming = [
    for (final e in events)
      if (e.impact == EventImpact.high &&
          (e.scheduledAt == null ? !e.displayDay(toLocal).isBefore(today) : e.scheduledAt!.isAfter(now)))
        e,
  ];
  if (upcoming.isEmpty) return null;
  // أول يوم فيه شي: الحدث المحدد الوقت أول، وإلا يلي بلا وقت
  final first = groupByDay(upcoming, toLocal: toLocal).first.events;
  return first.firstWhere((e) => e.scheduledAt != null, orElse: () => first.first);
}
