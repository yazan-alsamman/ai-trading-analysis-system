import 'dart:math' as math;

import 'package:flutter/foundation.dart';

import '../../../core/data/json.dart';
import 'risk_profile.dart';

// ═══════════════════════════════════════════════════════════
// R9: تقدير حجم الصفقة على AI setup - **نفس معادلة الخادم** (`app/ai/sizing.py
// local_size` + `libs/backtest sizing.lots_for_risk / round_lots`، و`round_levels`):
//   المخاطرة = الرصيد × النسبة / 100
//   الدخول لأقرب tick، الوقف **بعيد** عن الدخول (شراء لتحت، بيع لفوق)
//   مخاطرة اللوت = (|الدخول − الوقف| + cost_per_unit) × contract_size × التحويل
//   اللوتات = المخاطرة / مخاطرة اللوت، لتحت على lot_step، سقف max_lot، تحت min_lot = 0
// بينستعمل بس لما الخادم ما بيقدر يجاوب (بلا اتصال، 409 / 5xx)؛ رقم الخادم بيغلب.
// ═══════════════════════════════════════════════════════════

/// مواصفات العقد من `GET /market/instruments` (`InstrumentRead`)
@immutable
final class ContractSpec {
  const ContractSpec({
    required this.contractSize,
    required this.lotStep,
    this.tickSize,
    this.minLot,
    this.maxLot,
    this.quoteCurrency,
    this.marginRate,
    this.costPerUnit,
  });

  /// وحدات الأصل باللوت الواحد (الذهب 100 أونصة)
  final double contractSize;
  final double lotStep;
  final double? tickSize;
  final double? minLot;
  final double? maxLot;

  /// عملة التسعير / الربح (الذهب USD)
  final String? quoteCurrency;
  final double? marginRate;

  /// كلفة ثابتة ذهاب وإياب لكل وحدة (الذهب 0.25)
  final double? costPerUnit;

  /// null = ناقص `contract_size` أو `lot_step` (الخادم كمان ما بيحسب بلاهن)
  static ContractSpec? fromJson(Json json) {
    final contract = _positive(json.number('contract_size'));
    final step = _positive(json.number('lot_step'));
    if (contract == null || step == null) return null;
    final cost = json.number('cost_per_unit');
    return ContractSpec(
      contractSize: contract,
      lotStep: step,
      tickSize: _positive(json.number('tick_size')),
      minLot: _positive(json.number('min_lot')),
      maxLot: _positive(json.number('max_lot')),
      quoteCurrency: json.string('quote_currency') ?? json.string('quote_asset'),
      marginRate: _positive(json.number('margin_rate')),
      costPerUnit: cost != null && cost >= 0 && cost.isFinite ? cost : null,
    );
  }

  Map<String, Object?> toJson() => {
        'contract_size': contractSize,
        'lot_step': lotStep,
        'tick_size': tickSize,
        'min_lot': minLot,
        'max_lot': maxLot,
        'quote_currency': quoteCurrency,
        'margin_rate': marginRate,
        'cost_per_unit': costPerUnit,
      };

  static double? _positive(double? v) => v != null && v.isFinite && v > 0 ? v : null;

  @override
  bool operator ==(Object other) =>
      other is ContractSpec &&
      other.contractSize == contractSize &&
      other.lotStep == lotStep &&
      other.tickSize == tickSize &&
      other.minLot == minLot &&
      other.maxLot == maxLot &&
      other.quoteCurrency == quoteCurrency &&
      other.marginRate == marginRate &&
      other.costPerUnit == costPerUnit;

  @override
  int get hashCode =>
      Object.hash(contractSize, lotStep, tickSize, minLot, maxLot, quoteCurrency, marginRate, costPerUnit);
}

/// نتيجة الحساب على الجهاز
@immutable
final class PositionSizeEstimate {
  const PositionSizeEstimate({
    required this.lots,
    required this.riskAmount,
    required this.feasible,
    required this.belowMinimum,
    required this.cappedAtMax,
    required this.budget,
  });

  /// 0 لما مش ممكن
  final double lots;

  /// مخاطرة اللوتات عند الوقف (عملة الحساب)
  final double riskAmount;
  final bool feasible;

  /// أصغر لوت بيخاطر أكتر من المسموح
  final bool belowMinimum;
  final bool cappedAtMax;

  /// الرصيد × النسبة (المسموح)
  final double budget;
}

const double _stepEpsilon = 1e-9;

/// [value] على مضاعف [tick] (`tick_round`: nearest = half-even، down = floor، up = ceil)
double _tickRound(double value, double tick, {required _TickMode mode}) {
  final steps = value / tick;
  final rounded = switch (mode) {
    _TickMode.nearest => _halfEven(steps),
    _TickMode.down => (steps + _stepEpsilon).floorToDouble(),
    _TickMode.up => (steps - _stepEpsilon).ceilToDouble(),
  };
  return double.parse((rounded * tick).toStringAsFixed(_decimals(tick)));
}

enum _TickMode { nearest, down, up }

double _halfEven(double x) {
  final floor = x.floorToDouble();
  final diff = x - floor;
  if ((diff - 0.5).abs() < 1e-9) return floor % 2 == 0 ? floor : floor + 1;
  return x.roundToDouble();
}

int _decimals(double step) {
  final text = step.toStringAsFixed(12).replaceFirst(RegExp(r'0+$'), '');
  final dot = text.indexOf('.');
  return dot < 0 ? 0 : text.length - dot - 1;
}

/// الدخول والوقف بعد التقريب على الـ tick (الوقف بعيد عن الدخول: ما بتصغر المخاطرة)
({double entry, double stop}) roundLevels({required bool buy, required double entry, required double stop, double? tick}) {
  if (tick == null) return (entry: entry, stop: stop);
  return (
    entry: _tickRound(entry, tick, mode: _TickMode.nearest),
    stop: _tickRound(stop, tick, mode: buy ? _TickMode.down : _TickMode.up),
  );
}

/// الحجم على الجهاز. null = ما بينحسب (مدخلات ناقصة، عملة حساب غير الدولار
/// على أداة بالدولار: الخادم بيحتاج سعر صرف).
PositionSizeEstimate? estimatePositionSize({
  required ContractSpec spec,
  required double balance,
  required double riskPct,
  required String accountCurrency,
  required bool buy,
  required double entry,
  required double stop,
}) {
  bool positive(double v) => v.isFinite && v > 0;
  if (!positive(balance) || !positive(riskPct) || !positive(entry) || !positive(stop)) return null;
  final budget = balance * riskPct / 100;
  final levels = roundLevels(buy: buy, entry: entry, stop: stop, tick: spec.tickSize);
  var move = (levels.entry - levels.stop).abs();
  if (!(move > 0)) return null;
  // التحويل: نفس العملة = 1؛ الدولار بأسمائه = نفس الشي (الخادم بيحذّر بس)
  final quote = (spec.quoteCurrency ?? kRiskAccountCurrency).toUpperCase();
  final account = accountCurrency.toUpperCase();
  final sameDollar = kUsdAliases.contains(quote) && kUsdAliases.contains(account);
  if (quote != account && !sameDollar) return null;
  move += spec.costPerUnit ?? 0;
  final riskPerLot = move * spec.contractSize;
  final raw = budget / riskPerLot;

  final steps = (raw / spec.lotStep + _stepEpsilon).floorToDouble();
  var lots = double.parse((steps * spec.lotStep).toStringAsFixed(_decimals(spec.lotStep)));
  var capped = false;
  if (spec.maxLot != null && lots > spec.maxLot!) {
    lots = spec.maxLot!;
    capped = true;
  }
  final minimum = spec.minLot ?? spec.lotStep;
  if (lots < minimum - _stepEpsilon) {
    return PositionSizeEstimate(lots: 0, riskAmount: 0, feasible: false, belowMinimum: true, cappedAtMax: capped, budget: budget);
  }
  return PositionSizeEstimate(
    lots: lots,
    riskAmount: double.parse((lots * riskPerLot).toStringAsFixed(4)),
    feasible: true,
    belowMinimum: false,
    cappedAtMax: capped,
    budget: budget,
  );
}

/// للعرض: أقرب رقم بعدد خانات الـ tick (مسافة الوقف)
int tickDecimals(double? tick) => tick == null ? 2 : math.max(0, _decimals(tick));

/// MOBILE-PAPER: اللوتات على أقرب مضاعف لـ [step] (نفس تقريب الحجم فوق: بلا
/// كسور عائمة متل 0.30000000000000004)
double roundLotsToStep(double lots, double step) =>
    double.parse(((lots / step).roundToDouble() * step).toStringAsFixed(_decimals(step)));

/// MOBILE-PAPER: [lots] مضاعف لـ [step]؟ (نفس سماحية الخادم `check_lots`: 1e-6)
bool isLotStepMultiple(double lots, double step) {
  final steps = lots / step;
  return (steps - steps.roundToDouble()).abs() <= 1e-6;
}
