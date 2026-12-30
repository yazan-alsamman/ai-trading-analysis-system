import 'package:flutter/foundation.dart';

import '../../../core/data/json.dart';
import '../../markets/models/market_models.dart';

// ═══════════════════════════════════════════════════════════
// المدرّب التدريبي (Coach simulator) - docs/coach-simulator.md، `/me/sim`
// ═══════════════════════════════════════════════════════════
//
// مواقف تاريخية صعبة على الذهب بتنعاد شمعة شمعة على حساب افتراضي. الخادم
// بيملك المؤشّر (ما بيبعت ولا شمعة بعده)، وبيحسب الدرجة من 100 بقواعد ثابتة،
// والتقرير بالعربي من النموذج أو من قالب. هون بس قراءة الـ JSON.

/// خطوة الإعادة (كل "التالي" بيكشف شمعة من هالإطار)
const kCoachSteps = ['1m', '5m', '15m', '1h'];

/// أطر الرسم بالموبايل (الخادم بيقبل كمان 1m و5m)
const kCoachChartTimeframes = [Timeframe.m15, Timeframe.h1, Timeframe.h4];

/// سبب الثقة: tags بتنحفظ مع الأمر (نفس الويب)
const kCoachTags = ['trend', 'level', 'news', 'pattern', 'gut'];

@immutable
final class CoachScenario {
  const CoachScenario({
    required this.key,
    required this.symbol,
    required this.titleAr,
    required this.titleEn,
    required this.briefingAr,
    required this.briefingEn,
    required this.difficulty,
    required this.skillsAr,
    required this.start,
    required this.end,
    required this.days,
    required this.initialBalance,
    required this.leverage,
    required this.contractSize,
    required this.costPerLot,
    required this.minLot,
    required this.lotStep,
    required this.maxLot,
    required this.precision,
    required this.available,
    required this.coveragePct,
  });

  final String key;
  final String symbol;
  final String titleAr;
  final String titleEn;
  final String briefingAr;
  final String briefingEn;

  /// beginner / intermediate / advanced
  final String difficulty;
  final List<String> skillsAr;
  final DateTime start;
  final DateTime end;
  final double days;
  final double initialBalance;
  final int leverage;
  final double contractSize;
  final double costPerLot;
  final double minLot;
  final double lotStep;
  final double maxLot;
  final int precision;

  /// شموعه مستوردة عالخادم؟ (لأ = مخفي من القائمة، C1)
  final bool available;
  final double coveragePct;

  String title(bool arabic) => arabic ? titleAr : titleEn;
  String briefing(bool arabic) => arabic ? briefingAr : briefingEn;

  /// الأداة للرسم (نفس [Instrument] تبع الأسواق)
  Instrument get instrument => Instrument(symbol: symbol.contains('/') ? symbol : 'XAU/USD', kind: MarketKind.commodity, precision: precision);

  static CoachScenario? fromJson(Json json) {
    final key = json.string('key');
    final start = json.dateTime('start');
    final end = json.dateTime('end');
    if (key == null || start == null || end == null) return null;
    return CoachScenario(
      key: key,
      symbol: json.string('symbol') ?? 'XAUUSD',
      titleAr: json.string('title_ar') ?? key,
      titleEn: json.string('title_en') ?? key,
      briefingAr: json.string('briefing_ar') ?? '',
      briefingEn: json.string('briefing_en') ?? '',
      difficulty: json.string('difficulty') ?? 'intermediate',
      skillsAr: [
        for (final s in (json.raw['skills_ar'] as List?) ?? const [])
          if (s is String) s
      ],
      start: start,
      end: end,
      days: json.number('days') ?? 0,
      initialBalance: json.number('initial_balance') ?? 10000,
      leverage: json.integer('leverage') ?? 100,
      contractSize: json.number('contract_size') ?? 100,
      costPerLot: json.number('cost_per_lot') ?? 0,
      minLot: json.number('min_lot') ?? 0.01,
      lotStep: json.number('lot_step') ?? 0.01,
      maxLot: json.number('max_lot') ?? 20,
      precision: json.integer('price_precision') ?? 2,
      available: json.boolean('available') ?? false,
      coveragePct: json.number('coverage_pct') ?? 0,
    );
  }

  /// الخسارة عند الوقف لأمر مخطّط، مع التكلفة (نفس قاعدة الدرجة)
  double? plannedRisk(double entry, double? stop, double lots) => stop == null ? null : (entry - stop).abs() * lots * contractSize + lots * costPerLot;
}

@immutable
final class CoachAccount {
  const CoachAccount({
    required this.balance,
    required this.equity,
    required this.openPnl,
    required this.marginUsed,
    required this.freeMargin,
    required this.returnPct,
    required this.maxDrawdownPct,
    this.lastPrice,
  });

  final double balance;
  final double equity;
  final double openPnl;
  final double marginUsed;
  final double freeMargin;
  final double returnPct;
  final double maxDrawdownPct;
  final double? lastPrice;

  static CoachAccount fromJson(Json? json) => CoachAccount(
        balance: json?.number('balance') ?? 0,
        equity: json?.number('equity') ?? 0,
        openPnl: json?.number('open_pnl') ?? 0,
        marginUsed: json?.number('margin_used') ?? 0,
        freeMargin: json?.number('free_margin') ?? 0,
        returnPct: json?.number('return_pct') ?? 0,
        maxDrawdownPct: json?.number('max_drawdown_pct') ?? 0,
        lastPrice: json?.number('last_price'),
      );
}

@immutable
final class CoachPosition {
  const CoachPosition({
    required this.id,
    required this.side,
    required this.lots,
    required this.entryPrice,
    required this.entryTime,
    required this.openPnl,
    this.stopLoss,
    this.takeProfit,
    this.riskUsd,
  });

  final int id;
  final String side;
  final double lots;
  final double entryPrice;
  final DateTime entryTime;
  final double openPnl;
  final double? stopLoss;
  final double? takeProfit;
  final double? riskUsd;

  bool get isBuy => side == 'buy';

  static CoachPosition? fromJson(Json json) {
    final id = json.integer('id');
    final entry = json.number('entry_price');
    final at = json.dateTime('entry_time');
    if (id == null || entry == null || at == null) return null;
    return CoachPosition(
      id: id,
      side: json.string('side') ?? 'buy',
      lots: json.number('lots') ?? 0,
      entryPrice: entry,
      entryTime: at,
      openPnl: json.number('open_pnl') ?? 0,
      stopLoss: json.number('stop_loss'),
      takeProfit: json.number('take_profit'),
      riskUsd: json.number('risk_usd'),
    );
  }
}

@immutable
final class CoachOrder {
  const CoachOrder({required this.id, required this.side, required this.type, required this.lots, this.price, this.stopLoss, this.takeProfit});

  final int id;
  final String side;

  /// market / limit / stop
  final String type;
  final double lots;
  final double? price;
  final double? stopLoss;
  final double? takeProfit;

  static CoachOrder? fromJson(Json json) {
    final id = json.integer('id');
    if (id == null) return null;
    return CoachOrder(
      id: id,
      side: json.string('side') ?? 'buy',
      type: json.string('type') ?? 'limit',
      lots: json.number('lots') ?? 0,
      price: json.number('price'),
      stopLoss: json.number('stop_loss'),
      takeProfit: json.number('take_profit'),
    );
  }
}

@immutable
final class CoachTrade {
  const CoachTrade({
    required this.id,
    required this.side,
    required this.lots,
    required this.entryPrice,
    required this.exitPrice,
    required this.exitTime,
    required this.reason,
    required this.pnl,
    this.positionId,
    this.partial = false,
  });

  final int id;
  final String side;
  final double lots;
  final double entryPrice;
  final double exitPrice;
  final DateTime exitTime;

  /// على إغلاق جزئي: الصفقة اللي ضلّ باقيها مفتوح
  final int? positionId;
  final bool partial;

  /// manual / stop_loss / take_profit / stop_out / scenario_end
  final String reason;
  final double pnl;

  static CoachTrade? fromJson(Json json) {
    final id = json.integer('id');
    final at = json.dateTime('exit_time');
    if (id == null || at == null) return null;
    return CoachTrade(
      id: id,
      side: json.string('side') ?? 'buy',
      lots: json.number('lots') ?? 0,
      entryPrice: json.number('entry_price') ?? 0,
      exitPrice: json.number('exit_price') ?? 0,
      exitTime: at,
      reason: json.string('reason') ?? 'manual',
      pnl: json.number('pnl') ?? 0,
      positionId: json.integer('position_id'),
      partial: json.boolean('partial') ?? false,
    );
  }
}

@immutable
final class CoachEvent {
  const CoachEvent({required this.title, required this.scheduledAt, required this.released, this.forecast, this.previous, this.actual});

  final String title;
  final DateTime scheduledAt;
  final bool released;
  final String? forecast;
  final String? previous;

  /// مخفي لحد ما المؤشّر يتجاوز وقت الخبر
  final String? actual;

  static CoachEvent? fromJson(Json? json) {
    final title = json?.string('title');
    final at = json?.dateTime('scheduled_at');
    if (json == null || title == null || at == null) return null;
    return CoachEvent(
      title: title,
      scheduledAt: at,
      released: json.boolean('released') ?? false,
      forecast: json.string('forecast'),
      previous: json.string('previous'),
      actual: json.string('actual'),
    );
  }
}

@immutable
final class CoachFinding {
  const CoachFinding({required this.key, required this.axis, required this.points, required this.max, required this.titleAr, required this.detailAr});

  final String key;

  /// risk / execution / discipline / outcome
  final String axis;
  final double points;
  final double max;
  final String titleAr;
  final String detailAr;

  static CoachFinding? fromJson(Json json) {
    final key = json.string('key');
    if (key == null) return null;
    return CoachFinding(
      key: key,
      axis: json.string('axis') ?? 'risk',
      points: json.number('points') ?? 0,
      max: json.number('max') ?? 0,
      titleAr: json.string('title_ar') ?? key,
      detailAr: json.string('detail_ar') ?? '',
    );
  }
}

@immutable
final class CoachMistake {
  const CoachMistake({required this.kind, required this.at, required this.detailAr, this.tradeId});

  final String kind;
  final DateTime at;
  final String detailAr;
  final int? tradeId;

  static CoachMistake? fromJson(Json json) {
    final at = json.dateTime('at');
    if (at == null) return null;
    return CoachMistake(kind: json.string('kind') ?? '', at: at, detailAr: json.string('detail_ar') ?? '', tradeId: json.integer('trade_id'));
  }
}

@immutable
final class CoachScore {
  const CoachScore({
    required this.scored,
    required this.axes,
    required this.findings,
    required this.mistakes,
    required this.trades,
    required this.returnPct,
    required this.maxDrawdownPct,
    this.total,
    this.grade,
    this.winRatePct,
    this.netPnl,
    this.totalR,
    this.cap,
  });

  /// false = ما في صفقات (ما في درجة، ومش عقوبة)
  final bool scored;
  final double? total;
  final String? grade;

  /// المحور → (النقاط، الحد)
  final Map<String, (double, double)> axes;
  final List<CoachFinding> findings;
  final List<CoachMistake> mistakes;
  final int trades;
  final double returnPct;
  final double maxDrawdownPct;
  final double? winRatePct;
  final double? netPnl;
  final double? totalR;

  /// سقف الدرجة إذا في صفقة بلا وقف أو بمخاطرة فوق 2%
  final double? cap;

  static CoachScore? fromJson(Json? json) {
    if (json == null) return null;
    final axes = <String, (double, double)>{};
    final rawAxes = json.object('axes');
    for (final axis in const ['risk', 'execution', 'discipline', 'outcome']) {
      final a = rawAxes?.object(axis);
      if (a != null) axes[axis] = (a.number('points') ?? 0, a.number('max') ?? 0);
    }
    return CoachScore(
      scored: json.string('status') == 'scored',
      total: json.number('total'),
      grade: json.string('grade'),
      axes: axes,
      findings: mapValid(json.objects('findings'), CoachFinding.fromJson),
      mistakes: mapValid(json.objects('mistakes'), CoachMistake.fromJson),
      trades: json.integer('trades') ?? 0,
      returnPct: json.number('return_pct') ?? 0,
      maxDrawdownPct: json.number('max_drawdown_pct') ?? 0,
      winRatePct: json.number('win_rate_pct'),
      netPnl: json.number('net_pnl'),
      totalR: json.number('total_r'),
      cap: json.number('cap'),
    );
  }
}

@immutable
final class CoachReport {
  const CoachReport({required this.summary, required this.strengths, required this.mistakes, required this.drills, required this.fromModel});

  final String summary;
  final List<String> strengths;

  /// (العنوان، التفصيل)
  final List<(String, String)> mistakes;
  final List<String> drills;

  /// true = من النموذج (`source: model`)، false = من القالب (`source: template`):
  /// بس هون بيبيّن "إعادة كتابة التقرير"
  final bool fromModel;

  static List<String> _strings(Object? v) => [
        for (final s in (v is List ? v : const []))
          if (s is String) s
      ];

  static CoachReport? fromJson(Json? json) {
    final summary = json?.string('summary');
    if (json == null || summary == null) return null;
    return CoachReport(
      summary: summary,
      strengths: _strings(json.raw['strengths']),
      mistakes: [for (final m in json.objects('mistakes')) (m.string('title') ?? '', m.string('detail') ?? '')],
      drills: _strings(json.raw['drills']),
      fromModel: json.string('source') == 'model',
    );
  }
}

@immutable
final class CoachSession {
  const CoachSession({
    required this.id,
    required this.scenario,
    required this.step,
    required this.status,
    required this.cursor,
    required this.progressPct,
    required this.account,
    required this.positions,
    required this.orders,
    required this.trades,
    required this.events,
    this.nextEvent,
    this.score,
    this.report,
    this.createdAt,
    this.finishedAt,
  });

  final String id;
  final CoachScenario scenario;
  final String step;

  /// active / finished / abandoned
  final String status;
  final DateTime cursor;
  final double progressPct;
  final CoachAccount account;
  final List<CoachPosition> positions;
  final List<CoachOrder> orders;
  final List<CoachTrade> trades;
  final List<CoachEvent> events;
  final CoachEvent? nextEvent;
  final CoachScore? score;
  final CoachReport? report;

  /// أوقات حقيقية من الخادم (بتنعرض بتوقيت الجهاز)
  final DateTime? createdAt;
  final DateTime? finishedAt;

  bool get active => status == 'active';

  static CoachSession? fromJson(Object? raw) {
    final json = Json.from(raw);
    final id = json?.string('id');
    final scenario = json?.object('scenario');
    final cursor = json?.dateTime('cursor');
    if (json == null || id == null || scenario == null || cursor == null) return null;
    final sc = CoachScenario.fromJson(scenario);
    if (sc == null) return null;
    return CoachSession(
      id: id,
      scenario: sc,
      step: json.string('step') ?? '15m',
      status: json.string('status') ?? 'active',
      cursor: cursor,
      progressPct: json.number('progress_pct') ?? 0,
      account: CoachAccount.fromJson(json.object('account')),
      positions: mapValid(json.objects('positions'), CoachPosition.fromJson),
      orders: mapValid(json.objects('orders'), CoachOrder.fromJson),
      trades: mapValid(json.objects('trades'), CoachTrade.fromJson),
      events: mapValid(json.objects('events'), CoachEvent.fromJson),
      nextEvent: CoachEvent.fromJson(json.object('next_event')),
      score: CoachScore.fromJson(json.object('score')),
      report: CoachReport.fromJson(json.object('report')),
      createdAt: json.dateTime('created_at'),
      finishedAt: json.dateTime('finished_at'),
    );
  }
}

/// سطر بقائمة جلساتك
@immutable
final class CoachSessionSummary {
  const CoachSessionSummary({required this.id, required this.scenarioKey, required this.titleAr, required this.status, required this.createdAt, this.total, this.grade, this.returnPct});

  final String id;
  final String scenarioKey;
  final String titleAr;
  final String status;
  final DateTime createdAt;
  final double? total;
  final String? grade;
  final double? returnPct;

  static CoachSessionSummary? fromJson(Json json) {
    final id = json.string('id');
    final at = json.dateTime('created_at');
    if (id == null || at == null) return null;
    return CoachSessionSummary(
      id: id,
      scenarioKey: json.string('scenario_key') ?? '',
      titleAr: json.string('title_ar') ?? '',
      status: json.string('status') ?? 'active',
      createdAt: at,
      total: json.number('total'),
      grade: json.string('grade'),
      returnPct: json.number('return_pct'),
    );
  }
}

/// شمعة من `/bars` → [Candle] تبع الرسم
Candle? coachCandle(Json json) {
  final t = json.dateTime('ts');
  final o = json.number('open');
  final h = json.number('high');
  final l = json.number('low');
  final c = json.number('close');
  if (t == null || o == null || h == null || l == null || c == null) return null;
  return Candle(time: t, open: o, high: h, low: l, close: c, volume: 0);
}

/// أمر جديد من التذكرة
@immutable
final class CoachOrderInput {
  const CoachOrderInput({required this.side, required this.type, required this.lots, this.price, this.stopLoss, this.takeProfit, this.note, this.tags = const []});

  final String side;
  final String type;
  final double lots;
  final double? price;
  final double? stopLoss;
  final double? takeProfit;
  final String? note;
  final List<String> tags;

  Map<String, Object?> toJson() => {
        'side': side,
        'type': type,
        'lots': lots,
        'price': type == 'market' ? null : price,
        'stop_loss': stopLoss,
        'take_profit': takeProfit,
        'note': (note?.trim().isEmpty ?? true) ? null : note!.trim(),
        'tags': tags,
      };
}

/// نص الصفقة على خطوة اللوت (null = ما بينفع: أحد الجزأين أصغر من الحد الأدنى)
double? coachHalfLots(double lots, double step, double min) {
  final half = (lots / 2 / step).round() * step;
  if (half < min - 1e-9 || lots - half < min - 1e-9) return null;
  return double.parse(half.toStringAsFixed(8));
}
