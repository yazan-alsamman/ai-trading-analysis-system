import 'package:trading_app/core/data/json.dart';
import 'package:trading_app/core/network/api_exception.dart';
import 'package:trading_app/core/network/api_page.dart';
import 'package:trading_app/features/triad/data/triad_repository.dart';
import 'package:trading_app/features/triad/models/triad_models.dart';

// MOBILE-TRIAD: أجسام بشكل `/triad/*` وخادم بالذاكرة (للاختبارات بس)

/// `TriadStatus`: [stale] = خدمة متأخرة (آخر نبضة 13:55 UTC)
Map<String, Object?> triadStatusJson({bool enabled = true, bool stale = false, int openSetups = 2, bool noServices = false}) => {
      'enabled': enabled,
      'advisory': 'TRIAD forward test on a demo account.',
      'stale_after_seconds': 180,
      'services': noServices
          ? <Object?>[]
          : [
              {
                'brain': 'TREND',
                'service': 'run_intra5',
                'last_heartbeat': '2026-10-21T14:04:00Z',
                'age_seconds': 60,
                'stale': false,
                'data': <String, Object?>{},
              },
              {
                'brain': 'LEVELS',
                'service': 'run_live',
                'last_heartbeat': stale ? '2026-10-21T13:55:00Z' : '2026-10-21T14:04:30Z',
                'age_seconds': stale ? 600 : 30,
                'stale': stale,
                'data': <String, Object?>{},
              },
            ],
      'models': <Object?>[],
      'alerts': <Object?>[],
      'last_event_at': '2026-10-21T14:04:30Z',
      'open_setups': openSetups,
    };

/// `TriadSetupRead`: [state] signalled / open / closed؛ [source] لما مغلقة
Map<String, Object?> triadSetupJson({
  String id = 'triad-trend-20261021T1342-buy',
  String brain = 'TREND',
  String state = 'signalled',
  String side = 'buy',
  bool expired = false,
  double refPrice = 2650.5,
  double slDist = 6.2,
  String exitUtc = '2026-10-21T16:20:00Z',
  double? tp,
  double? r = 1.3,
  String exitReason = 'time',
  String? source = 'demo_account',
  bool withPaper = false,
  String closedTs = '2026-10-21T13:30:00Z',
}) {
  final opened = state == 'signalled'
      ? null
      : {'ticket': 1001, 'side': side, 'lots': 0.1, 'entry_price': refPrice + 0.2, 'sl': side == 'buy' ? 2644.5 : 2656.9, 'tp': tp};
  final closed = state == 'closed'
      ? {
          'ticket': 1001,
          'exit_price': 2659.0,
          'exit_reason': exitReason,
          'r': r,
          if (source == 'demo_account') 'profit_usd': 83.0,
          if (source == 'demo_account') 'costs_usd': 2.1,
        }
      : null;
  return {
    'advisory': 'TRIAD forward test on a demo account.',
    'setup_id': id,
    'brain': brain,
    'symbol': 'XAUUSD',
    'magic': 550005,
    'state': state,
    'expired': expired,
    'signal_ts': '2026-10-21T12:20:00Z',
    'signal': {'side': side, 'ref_price': refPrice, 'sl_dist': slDist, 'exit_utc': exitUtc, 'score': 0.7},
    'skipped': null,
    'opened_ts': opened == null ? null : '2026-10-21T12:21:00Z',
    'opened': opened,
    'closed_ts': closed == null ? null : closedTs,
    'closed': closed,
    'first_ts': '2026-10-21T12:20:00Z',
    'last_ts': closed == null ? '2026-10-21T12:21:00Z' : closedTs,
    'events': closed == null ? 2 : 3,
    'result_source': closed == null ? null : source,
    'paper': withPaper ? {'book': 'V12', 'entry_price': 2650.7, 'exit_price': 2658.0, 'exit_reason': 'time', 'r': 1.2} : null,
  };
}

Map<String, Object?> triadSummaryJson({int trades = 3, int wins = 2, int losses = 1, double totalR = 1.6, double? meanR = 0.53, double profitUsd = 101.5}) =>
    {'trades': trades, 'wins': wins, 'losses': losses, 'total_r': totalR, 'mean_r': meanR, 'profit_usd': profitUsd};

/// خادم بالذاكرة. [statusError] / [openError] / [closedError] / [setupError] = بيرمي.
/// [closedSources] / [openOffsets] بيسجّلوا الطلبات.
class FakeTriadRepository implements TriadRepository {
  FakeTriadRepository({
    Map<String, Object?>? status,
    List<Map<String, Object?>>? open,
    Map<String, List<Map<String, Object?>>>? closed,
    this.summary,
  })  : statusJson = status ?? triadStatusJson(),
        open = open ?? [],
        closed = closed ?? {};

  /// الافتراضي بـ testScope: القراءات للأدمن بس (403) → القسم مخفي
  factory FakeTriadRepository.forbidden() =>
      FakeTriadRepository()..statusError = const ApiException(ApiErrorKind.forbidden, statusCode: 403);

  Map<String, Object?> statusJson;
  final List<Map<String, Object?>> open;

  /// المصدر (`demo_account` / `paper` / `all`) → العناصر
  final Map<String, List<Map<String, Object?>>> closed;
  Map<String, Object?>? summary;
  Object? statusError;
  Object? openError;
  Object? closedError;
  Object? setupError;

  /// لصفحة بعد الأولى بس
  Object? moreError;
  int statusCalls = 0;
  final List<int> openOffsets = [];
  final List<String> closedSources = [];
  final List<String> setupIds = [];

  Iterable<Map<String, Object?>> get _all => [...open, for (final l in closed.values) ...l];

  @override
  Future<TriadStatus> status() async {
    statusCalls++;
    if (statusError != null) throw statusError!;
    return TriadStatus.fromJson(statusJson)!;
  }

  @override
  Future<ApiPage<TriadSetup>> openSetups({int offset = 0, int limit = triadPageSize}) async {
    openOffsets.add(offset);
    if (openError != null) throw openError!;
    if (offset > 0 && moreError != null) throw moreError!;
    return ApiPage.fromJson<TriadSetup>(
      {'items': open.skip(offset).take(limit).toList(), 'total': open.length, 'limit': limit, 'offset': offset},
      TriadSetup.fromJson,
    )!;
  }

  @override
  Future<TriadClosedPage> closedSetups({required String source, int offset = 0, int limit = triadPageSize}) async {
    closedSources.add(source);
    if (closedError != null) throw closedError!;
    final items = closed[source] ?? const [];
    return TriadClosedPage.fromJson({
      'items': items.skip(offset).take(limit).toList(),
      'total': items.length,
      'limit': limit,
      'offset': offset,
      'summary': summary ?? triadSummaryJson(trades: items.length),
    })!;
  }

  @override
  Future<TriadSetup> setup(String setupId) async {
    setupIds.add(setupId);
    if (setupError != null) throw setupError!;
    for (final json in _all) {
      if (json['setup_id'] == setupId) return TriadSetup.fromJson(Json(json))!;
    }
    throw const ApiException(ApiErrorKind.notFound, statusCode: 404);
  }
}
