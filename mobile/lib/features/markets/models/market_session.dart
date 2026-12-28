import 'package:flutter/foundation.dart';


import 'instrument_catalog.dart';
import '../../../core/data/json.dart';

// ═══════════════════════════════════════════════════════════
// R7a3: Market session = "is the market open right now?" (pure, no clock).
//
// Source of truth: the server's `session_calendar` on `InstrumentRead`
// (`GET /market/instruments`, docs/instruments.md "Session calendar"): wall
// times in an IANA `tz`, opens inclusive, closes exclusive, optional daily
// breaks and holidays. Missing / invalid / an unsupported zone → the local
// rule ([localSessionCalendar], New York time).
// ═══════════════════════════════════════════════════════════

/// A weekly point: [day] = `DateTime.monday` … `DateTime.sunday`,
/// [minute] = minutes after local midnight.
@immutable
final class SessionWeekPoint {
  const SessionWeekPoint(this.day, this.minute);

  final int day;
  final int minute;

  int get _weekMinute => (day - 1) * Duration.minutesPerDay + minute;

  @override
  bool operator ==(Object other) => other is SessionWeekPoint && other.day == day && other.minute == minute;

  @override
  int get hashCode => Object.hash(day, minute);
}

/// Closed every day from [start] to [end] (minutes; `end < start` crosses midnight).
@immutable
final class SessionBreak {
  const SessionBreak(this.start, this.end);

  final int start;
  final int end;

  bool _covers(int minute) => start <= end ? minute >= start && minute < end : minute >= start || minute < end;

  @override
  bool operator ==(Object other) => other is SessionBreak && other.start == start && other.end == end;

  @override
  int get hashCode => Object.hash(start, end);
}

/// Closed for a whole local [date], or from [start] to [end] (local wall
/// times). All three are stored as UTC `DateTime`s holding the WALL fields.
@immutable
final class SessionHoliday {
  const SessionHoliday({this.date, this.start, this.end});

  final DateTime? date;
  final DateTime? start;
  final DateTime? end;

  bool _covers(DateTime wall) {
    final d = date;
    if (d != null && d.year == wall.year && d.month == wall.month && d.day == wall.day) return true;
    final (s, e) = (start, end);
    return s != null && e != null && !wall.isBefore(s) && wall.isBefore(e);
  }

  @override
  bool operator ==(Object other) =>
      other is SessionHoliday && other.date == date && other.start == start && other.end == end;

  @override
  int get hashCode => Object.hash(date, start, end);
}

/// When an instrument trades. Without [weekOpen] / [weekClose] it trades
/// all week (breaks and holidays still apply).
@immutable
final class SessionCalendar {
  const SessionCalendar({
    required this.tz,
    this.weekOpen,
    this.weekClose,
    this.dailyBreaks = const [],
    this.holidays = const [],
  });

  final String tz;
  final SessionWeekPoint? weekOpen;
  final SessionWeekPoint? weekClose;
  final List<SessionBreak> dailyBreaks;
  final List<SessionHoliday> holidays;

  /// The server's `session_calendar`. null = missing, malformed or a zone
  /// the app cannot convert (the caller then uses the local rule).
  static SessionCalendar? tryParse(Object? raw) {
    final json = Json.from(raw);
    if (json == null) return null;
    final tz = json.string('tz')?.trim();
    if (tz == null || !_supportedZones.contains(tz)) return null;
    final openRaw = json.raw['week_open'];
    final closeRaw = json.raw['week_close'];
    final open = _weekPoint(openRaw);
    final close = _weekPoint(closeRaw);
    // both or neither; a present but malformed point = unusable calendar
    if ((openRaw != null && open == null) || (closeRaw != null && close == null)) return null;
    if ((open == null) != (close == null)) return null;
    final breaks = <SessionBreak>[];
    final rawBreaks = json.raw['daily_breaks'];
    if (rawBreaks != null && rawBreaks is! List) return null;
    for (final item in (rawBreaks as List?) ?? const []) {
      final b = Json.from(item);
      final start = _hm(b?.string('start'));
      final end = _hm(b?.string('end'));
      if (start == null || end == null) return null;
      breaks.add(SessionBreak(start, end));
    }
    final holidays = <SessionHoliday>[];
    final rawHolidays = json.raw['holidays'];
    if (rawHolidays != null && rawHolidays is! List) return null;
    for (final item in (rawHolidays as List?) ?? const []) {
      final h = Json.from(item);
      if (h == null) return null;
      final dateText = h.string('date');
      final startText = h.string('start');
      final endText = h.string('end');
      final date = dateText == null ? null : _wall(dateText, dateOnly: true);
      final start = startText == null ? null : _wall(startText);
      final end = endText == null ? null : _wall(endText);
      if ((dateText != null && date == null) || (startText != null && start == null) || (endText != null && end == null)) {
        return null;
      }
      if (date == null && (start == null || end == null)) return null;
      holidays.add(SessionHoliday(date: date, start: start, end: end));
    }
    return SessionCalendar(tz: tz, weekOpen: open, weekClose: close, dailyBreaks: breaks, holidays: holidays);
  }

  /// Trades every minute (no week, no break, no holiday).
  bool get _always => weekOpen == null && dailyBreaks.isEmpty && holidays.isEmpty;

  /// Is the market open at [utc]? (minute resolution: opens inclusive,
  /// closes exclusive, so 16:54:59 is open and 16:55 is closed)
  bool isOpenAt(DateTime utc) {
    if (_always) return true;
    final wall = _wallTime(tz, utc.toUtc());
    for (final h in holidays) {
      if (h._covers(wall)) return false;
    }
    final minute = wall.hour * 60 + wall.minute;
    for (final b in dailyBreaks) {
      if (b._covers(minute)) return false;
    }
    final (o, c) = (weekOpen, weekClose);
    if (o == null || c == null) return true;
    final pos = (wall.weekday - 1) * Duration.minutesPerDay + minute;
    final (op, cp) = (o._weekMinute, c._weekMinute);
    if (op == cp) return true;
    return op < cp ? pos >= op && pos < cp : pos >= op || pos < cp;
  }

  @override
  bool operator ==(Object other) =>
      other is SessionCalendar &&
      other.tz == tz &&
      other.weekOpen == weekOpen &&
      other.weekClose == weekClose &&
      listEquals(other.dailyBreaks, dailyBreaks) &&
      listEquals(other.holidays, holidays);

  @override
  int get hashCode => Object.hash(tz, weekOpen, weekClose, Object.hashAll(dailyBreaks), Object.hashAll(holidays));
}

/// The local rule, in New York wall time (US DST applies): the gold week opens
/// Sunday 18:00 and closes Friday 16:55, with a daily break 16:55 → 18:00.
const SessionCalendar kLocalGoldSession = SessionCalendar(
  tz: 'America/New_York',
  weekOpen: SessionWeekPoint(DateTime.sunday, 18 * 60),
  weekClose: SessionWeekPoint(DateTime.friday, 16 * 60 + 55),
  dailyBreaks: [SessionBreak(16 * 60 + 55, 18 * 60)],
);

/// The local fallback for [symbol]; null = no local rule (treated as open).
SessionCalendar? localSessionCalendar(String symbol) =>
    symbol.trim().toUpperCase() == kGoldSymbol ? kLocalGoldSession : null;

/// The session at one instant.
@immutable
final class MarketSession {
  const MarketSession({required this.open, this.nextChange});

  final bool open;

  /// The next instant (UTC) [open] flips; null = not within [kSessionHorizon].
  final DateTime? nextChange;

  /// When a closed market opens again (null when open or unknown).
  DateTime? get nextOpen => open ? null : nextChange;

  @override
  bool operator ==(Object other) => other is MarketSession && other.open == open && other.nextChange == nextChange;

  @override
  int get hashCode => Object.hash(open, nextChange);

  @override
  String toString() => 'MarketSession(${open ? 'open' : 'closed'}, next: $nextChange)';
}

/// How far [marketSessionAt] looks for the next change.
const Duration kSessionHorizon = Duration(days: 14);

/// The session of [calendar] at [now] (pure: the caller passes the clock).
MarketSession marketSessionAt(SessionCalendar calendar, DateTime now) {
  final utc = now.toUtc();
  final open = calendar.isOpenAt(utc);
  if (calendar._always) return const MarketSession(open: true);
  // boundaries sit on whole minutes (HH:MM wall times, whole-hour offsets)
  var t = DateTime.utc(utc.year, utc.month, utc.day, utc.hour, utc.minute).add(const Duration(minutes: 1));
  final end = utc.add(kSessionHorizon);
  while (t.isBefore(end)) {
    if (calendar.isOpenAt(t) != open) return MarketSession(open: open, nextChange: t);
    t = t.add(const Duration(minutes: 1));
  }
  return MarketSession(open: open);
}

// ── time zones (no package: the zones the backend uses) ──────────────

const Set<String> _supportedZones = {'UTC', 'Etc/UTC', 'GMT', 'Etc/GMT', 'America/New_York'};

/// [utc] as wall time in [tz] (a UTC `DateTime` holding the wall fields).
DateTime _wallTime(String tz, DateTime utc) => switch (tz) {
      'America/New_York' => utc.add(Duration(hours: _usEasternDst(utc) ? -4 : -5)),
      _ => utc,
    };

/// MOBILE-VOLATILITY: [utc] as New York wall time (a UTC `DateTime` holding the wall fields).
DateTime newYorkWallTime(DateTime utc) => _wallTime('America/New_York', utc.toUtc());

/// MOBILE-VOLATILITY: the UTC instant of [hour]:[minute] New York wall time on
/// [day] (year / month / day only).
DateTime newYorkToUtc(DateTime day, int hour, [int minute = 0]) {
  final wall = DateTime.utc(day.year, day.month, day.day, hour, minute);
  final standard = wall.add(const Duration(hours: 5));
  return _usEasternDst(standard) ? wall.add(const Duration(hours: 4)) : standard;
}

/// US Eastern daylight time (since 2007): second Sunday of March 02:00 EST
/// (07:00 UTC) to the first Sunday of November 02:00 EDT (06:00 UTC).
bool _usEasternDst(DateTime utc) {
  final start = _nthSunday(utc.year, DateTime.march, 2).add(const Duration(hours: 7));
  final end = _nthSunday(utc.year, DateTime.november, 1).add(const Duration(hours: 6));
  return !utc.isBefore(start) && utc.isBefore(end);
}

DateTime _nthSunday(int year, int month, int n) {
  final first = DateTime.utc(year, month);
  final offset = (DateTime.sunday - first.weekday) % 7;
  return DateTime.utc(year, month, 1 + offset + 7 * (n - 1));
}

// ── parsing ──────────────────────────────────────────────────────────

const Map<String, int> _days = {
  'mon': DateTime.monday,
  'tue': DateTime.tuesday,
  'wed': DateTime.wednesday,
  'thu': DateTime.thursday,
  'fri': DateTime.friday,
  'sat': DateTime.saturday,
  'sun': DateTime.sunday,
};

SessionWeekPoint? _weekPoint(Object? raw) {
  final json = Json.from(raw);
  final day = _days[json?.string('day')?.trim().toLowerCase()];
  final minute = _hm(json?.string('time'));
  if (day == null || minute == null) return null;
  return SessionWeekPoint(day, minute);
}

final RegExp _hmPattern = RegExp(r'^(\d{2}):(\d{2})$');

int? _hm(String? text) {
  final m = _hmPattern.firstMatch(text?.trim() ?? '');
  if (m == null) return null;
  final (h, min) = (int.parse(m[1]!), int.parse(m[2]!));
  if (h > 23 || min > 59) return null;
  return h * 60 + min;
}

final RegExp _datePattern = RegExp(r'^\d{4}-\d{2}-\d{2}$');
final RegExp _wallPattern = RegExp(r'^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(:\d{2})?$');

/// A local date / date-time WITHOUT an offset, kept as wall fields.
DateTime? _wall(String text, {bool dateOnly = false}) {
  final t = text.trim();
  if (!(dateOnly ? _datePattern : _wallPattern).hasMatch(t)) return null;
  return DateTime.tryParse(dateOnly ? '${t}T00:00Z' : '${t}Z');
}
