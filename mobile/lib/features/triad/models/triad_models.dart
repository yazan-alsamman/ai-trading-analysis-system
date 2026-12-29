import 'package:flutter/foundation.dart';

import '../../../core/data/json.dart';

// ═══════════════════════════════════════════════════════════
// MOBILE-TRIAD: صفقات محرك TRIAD (docs/triad.md §3، backend/app/schemas/triad.py)
// ═══════════════════════════════════════════════════════════
//
// TRIAD بيتداول على حساب MT5 تجريبي (والـ LEVELS عنده متتبّع ورقي): ولا مرة
// أموال حقيقية. `signal` / `opened` / `closed` / `paper` = `data` آخر حدث من
// نوعه كما بعته المحرك، فكل حقل جوّاهن اختياري ومنقراه بأمان.

/// اتجاه الإشارة (`side`). بالواجهة: صعود / هبوط (مش "اشترِ / بيع")
enum TriadSide {
  buy,
  sell;

  static TriadSide? fromApi(String? raw) => switch (raw?.trim().toLowerCase()) {
        'buy' => buy,
        'sell' => sell,
        _ => null,
      };
}

/// `state` (`closed` > `open` > `skipped` > `signalled`)؛ قيمة جديدة = unknown
enum TriadState {
  signalled,
  open,
  skipped,
  closed,
  unknown;

  static TriadState fromApi(String? raw) => switch (raw?.trim().toLowerCase()) {
        'signalled' => signalled,
        'open' => open,
        'skipped' => skipped,
        'closed' => closed,
        _ => unknown,
      };
}

/// مصدر نتيجة صفقة مسكّرة (`result_source`)
enum TriadResultSource {
  /// تنفيذ MT5 عالحساب التجريبي
  demoAccount,

  /// متتبّع LEVELS الافتراضي (تداول ورقي)
  paper;

  static TriadResultSource? fromApi(String? raw) => switch (raw?.trim().toLowerCase()) {
        'demo_account' => demoAccount,
        'paper' => paper,
        _ => null,
      };
}

/// القوائم يلي بتعرضها الشاشة: المفتوحة، والمسكّرة حسب `source`
enum TriadList {
  open,
  demoAccount,
  paper,
  all;

  /// قيمة `source` بـ `/triad/setups/closed` (null = القائمة المفتوحة)
  String? get sourceParam => switch (this) {
        TriadList.open => null,
        TriadList.demoAccount => 'demo_account',
        TriadList.paper => 'paper',
        TriadList.all => 'all',
      };

  static const List<TriadList> closedSources = [demoAccount, paper, all];
}

/// سبب الإغلاق (`exit_reason`)
enum TriadExitReason {
  stop,
  target,
  time,
  ea,
  manual,
  stopOut,
  unknown;

  static TriadExitReason? fromApi(String? raw) => switch (raw?.trim().toLowerCase()) {
        null || '' => null,
        'sl' => stop,
        'tp' => target,
        'time' => time,
        'ea' => ea,
        'manual' => manual,
        'stop_out' => stopOut,
        _ => unknown,
      };
}

/// نتيجة إغلاق (MT5 `trade_closed` أو الورقي `paper_closed`)
@immutable
final class TriadResult {
  const TriadResult({this.exitPrice, this.exitReason, this.rawExitReason, this.r, this.profitUsd, this.costsUsd});

  final double? exitPrice;
  final TriadExitReason? exitReason;
  final String? rawExitReason;

  /// null = الوقف مش معروف
  final double? r;

  /// الحساب التجريبي بس (الورقي ما إلو مبلغ)
  final double? profitUsd;
  final double? costsUsd;

  static TriadResult? fromJson(Json? json) {
    if (json == null) return null;
    final raw = json.string('exit_reason');
    return TriadResult(
      exitPrice: _positive(json.number('exit_price')),
      exitReason: TriadExitReason.fromApi(raw),
      rawExitReason: raw,
      r: json.number('r'),
      profitUsd: json.number('profit_usd'),
      costsUsd: json.number('costs_usd'),
    );
  }
}

double? _positive(double? v) => v != null && v > 0 ? v : null;

/// setup واحد (`TriadSetupRead`)
@immutable
final class TriadSetup {
  const TriadSetup({
    required this.id,
    required this.brain,
    required this.symbol,
    required this.state,
    required this.lastTs,
    this.rawState,
    this.expired = false,
    this.side,
    this.signalTs,
    this.refPrice,
    this.slDist,
    this.exitUtc,
    this.signalTarget,
    this.openedTs,
    this.entryPrice,
    this.lots,
    this.openedStop,
    this.openedTarget,
    this.closedTs,
    this.result,
    this.resultSource,
    this.paper,
    this.skippedReason,
  });

  final String id;
  final String brain;
  final String symbol;
  final TriadState state;
  final String? rawState;

  /// إشارة بلا صفقة ووقتها (`exit_utc`) خلص
  final bool expired;
  final TriadSide? side;
  final DateTime? signalTs;

  /// سعر الإشارة ومسافة الوقف (`signal.ref_price`، `signal.sl_dist`)
  final double? refPrice;
  final double? slDist;

  /// وقف الوقت (`signal.exit_utc`)
  final DateTime? exitUtc;
  final double? signalTarget;
  final DateTime? openedTs;
  final double? entryPrice;
  final double? lots;
  final double? openedStop;
  final double? openedTarget;
  final DateTime? closedTs;

  /// يلي بيعرضه `closed` (MT5 إذا في، وإلا الورقي)
  final TriadResult? result;
  final TriadResultSource? resultSource;

  /// نتيجة الورقي دايمًا (V12 عندو الاتنين)
  final TriadResult? paper;
  final String? skippedReason;
  final DateTime lastTs;

  /// سعر الدخول: التنفيذ إذا في، وإلا سعر الإشارة
  double? get entry => entryPrice ?? refPrice;

  /// الدخول من تنفيذ حقيقي عالحساب التجريبي؟ (وإلا سعر الإشارة)
  bool get hasFill => entryPrice != null;

  /// الوقف: من الصفقة، وإلا سعر الإشارة ∓ مسافة الوقف
  double? get stop {
    if (openedStop case final s?) return s;
    final ref = refPrice, dist = slDist;
    if (ref == null || dist == null || dist <= 0 || side == null) return null;
    return side == TriadSide.buy ? ref - dist : ref + dist;
  }

  /// الهدف إذا المحرك بعته (أغلب إشارات TRIAD بتسكّر بالوقت، بلا هدف ثابت)
  double? get target => openedTarget ?? signalTarget;

  /// R المعروض (الحساب التجريبي إذا في، وإلا الورقي)
  double? get r => result?.r;

  static TriadSetup? fromJson(Json? json) {
    if (json == null) return null;
    final id = json.string('setup_id')?.trim();
    final brain = json.string('brain')?.trim();
    final lastTs = json.dateTime('last_ts') ?? json.dateTime('first_ts');
    if (id == null || id.isEmpty || brain == null || brain.isEmpty || lastTs == null) return null;
    final signal = json.object('signal');
    final opened = json.object('opened');
    final skipped = json.object('skipped');
    final rawState = json.string('state');
    return TriadSetup(
      id: id,
      brain: brain.toUpperCase(),
      symbol: json.string('symbol')?.trim() ?? '',
      state: TriadState.fromApi(rawState),
      rawState: rawState,
      expired: json.boolean('expired') ?? false,
      side: TriadSide.fromApi(signal?.string('side') ?? opened?.string('side') ?? skipped?.string('side')),
      signalTs: json.dateTime('signal_ts'),
      refPrice: _positive(signal?.number('ref_price') ?? skipped?.number('ref_price')),
      slDist: signal?.number('sl_dist'),
      exitUtc: signal?.dateTime('exit_utc'),
      signalTarget: _positive(signal?.number('tp')),
      openedTs: json.dateTime('opened_ts'),
      entryPrice: _positive(opened?.number('entry_price')),
      lots: _positive(opened?.number('lots')),
      openedStop: _positive(opened?.number('sl')),
      openedTarget: _positive(opened?.number('tp')),
      closedTs: json.dateTime('closed_ts'),
      result: TriadResult.fromJson(json.object('closed')),
      resultSource: TriadResultSource.fromApi(json.string('result_source')),
      paper: TriadResult.fromJson(json.object('paper')),
      skippedReason: skipped?.string('reason'),
      lastTs: lastTs,
    );
  }
}

/// ملخص المسكّرة (`TriadClosedSummary`، على كل يلي بيطابق الفلتر)
@immutable
final class TriadSummary {
  const TriadSummary({
    required this.trades,
    required this.wins,
    required this.losses,
    required this.totalR,
    required this.profitUsd,
    this.meanR,
  });

  final int trades;
  final int wins;
  final int losses;
  final double totalR;
  final double? meanR;
  final double profitUsd;

  static const empty = TriadSummary(trades: 0, wins: 0, losses: 0, totalR: 0, profitUsd: 0);

  static TriadSummary? fromJson(Json? json) {
    if (json == null) return null;
    final trades = json.integer('trades');
    if (trades == null || trades < 0) return null;
    return TriadSummary(
      trades: trades,
      wins: json.integer('wins') ?? 0,
      losses: json.integer('losses') ?? 0,
      totalR: json.number('total_r') ?? 0,
      meanR: json.number('mean_r'),
      profitUsd: json.number('profit_usd') ?? 0,
    );
  }
}

/// صفحة المسكّرة (`TriadClosedPage`)
@immutable
final class TriadClosedPage {
  const TriadClosedPage({
    required this.items,
    required this.total,
    required this.offset,
    required this.summary,
  });

  final List<TriadSetup> items;
  final int total;
  final int offset;
  final TriadSummary summary;

  bool get hasMore => offset + items.length < total;
  int get nextOffset => offset + items.length;

  static TriadClosedPage? fromJson(Object? raw) {
    final json = Json.from(raw);
    if (json == null || json.raw['items'] is! List) return null;
    final items = mapValid(json.objects('items'), TriadSetup.fromJson);
    return TriadClosedPage(
      items: items,
      total: json.integer('total') ?? items.length,
      offset: json.integer('offset') ?? 0,
      summary: TriadSummary.fromJson(json.object('summary')) ?? TriadSummary.empty,
    );
  }
}

/// نبضة خدمة (`TriadServiceStatus`)
@immutable
final class TriadService {
  const TriadService({required this.brain, required this.service, required this.lastHeartbeat, required this.stale});

  final String brain;
  final String service;
  final DateTime lastHeartbeat;
  final bool stale;

  static TriadService? fromJson(Json json) {
    final at = json.dateTime('last_heartbeat');
    if (at == null) return null;
    return TriadService(
      brain: json.string('brain') ?? '',
      service: json.string('service') ?? '',
      lastHeartbeat: at,
      stale: json.boolean('stale') ?? false,
    );
  }
}

/// حالة الخدمة بسطر واحد
enum TriadHealth {
  /// `enabled: false` (القراءات فاضية)
  off,

  /// ولا نبضة لسّا
  waiting,
  live,

  /// خدمة أو أكتر ما بعتت نبضة من أكتر من 3 دقايق
  stale,
}

/// `GET /triad/status`
@immutable
final class TriadStatus {
  const TriadStatus({
    required this.enabled,
    required this.services,
    required this.openSetups,
    this.lastEventAt,
  });

  final bool enabled;
  final List<TriadService> services;
  final int openSetups;
  final DateTime? lastEventAt;

  TriadHealth get health {
    if (!enabled) return TriadHealth.off;
    if (services.isEmpty) return TriadHealth.waiting;
    return services.any((s) => s.stale) ? TriadHealth.stale : TriadHealth.live;
  }

  /// متوقّف من إيمتى: أقدم نبضة بين الخدمات المتأخرة
  DateTime? get staleSince {
    final stale = [for (final s in services) if (s.stale) s.lastHeartbeat];
    if (stale.isEmpty) return null;
    return stale.reduce((a, b) => a.isBefore(b) ? a : b);
  }

  static TriadStatus? fromJson(Object? raw) {
    final json = Json.from(raw);
    final enabled = json?.boolean('enabled');
    if (json == null || enabled == null) return null;
    return TriadStatus(
      enabled: enabled,
      services: [
        for (final s in json.objects('services'))
          if (TriadService.fromJson(s) case final service?) service,
      ],
      openSetups: json.integer('open_setups') ?? 0,
      lastEventAt: json.dateTime('last_event_at'),
    );
  }
}
