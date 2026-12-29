import 'package:flutter/foundation.dart';

import '../../markets/models/instrument_catalog.dart';

// ═══════════════════════════════════════════════════════════
// GOLD APEX v5.06 — Mobile Domain Models (100% aligned with backend/app/schemas/apex.py)
// ═══════════════════════════════════════════════════════════

Map<String, Object?> _asMap(Object? raw) {
  if (raw is Map<String, Object?>) return raw;
  if (raw is Map) {
    return {for (final e in raw.entries) '${e.key}': e.value};
  }
  return const {};
}

List<Object?> _asList(Object? raw) => raw is List ? raw : const [];

String _asString(Object? raw, [String fallback = '']) =>
    raw is String ? raw : (raw == null ? fallback : '$raw');

String? _asNullableString(Object? raw) =>
    raw is String && raw.trim().isNotEmpty ? raw : null;

double _asDouble(Object? raw, [double fallback = 0]) {
  if (raw is num) return raw.toDouble();
  if (raw is String) return double.tryParse(raw) ?? fallback;
  return fallback;
}

double? _asNullableDouble(Object? raw) {
  if (raw is num) return raw.toDouble();
  if (raw is String) return double.tryParse(raw);
  return null;
}

int _asInt(Object? raw, [int fallback = 0]) {
  if (raw is int) return raw;
  if (raw is num) return raw.round();
  if (raw is String) return int.tryParse(raw) ?? fallback;
  return fallback;
}

int? _asNullableInt(Object? raw) {
  if (raw is int) return raw;
  if (raw is num) return raw.round();
  if (raw is String) return int.tryParse(raw);
  return null;
}

bool _asBool(Object? raw, [bool fallback = false]) {
  if (raw is bool) return raw;
  if (raw is num) return raw != 0;
  return fallback;
}

List<String> _asStringList(Object? raw) => [
      for (final item in _asList(raw))
        if (item is String && item.trim().isNotEmpty) item,
    ];

@immutable
final class ApexShapFactor {
  const ApexShapFactor({
    required this.feature,
    required this.labelEn,
    required this.labelAr,
    required this.contribution,
    this.value,
  });

  factory ApexShapFactor.fromJson(Object? raw) {
    final j = _asMap(raw);
    final feature = _asString(j['feature']);
    final en = _asString(j['label_en'], feature);
    return ApexShapFactor(
      feature: feature,
      labelEn: en,
      labelAr: _asString(j['label_ar'], en),
      value: _asNullableDouble(j['value']),
      contribution: _asDouble(j['contribution'], _asDouble(j['shap_value'])),
    );
  }

  final String feature;
  final String labelEn;
  final String labelAr;
  final double? value;
  final double contribution;

  bool get isPositive => contribution >= 0;
  String label({required bool arabic}) => arabic ? labelAr : labelEn;
}

@immutable
final class ApexMultiTpOption {
  const ApexMultiTpOption({
    required this.choice,
    required this.labelEn,
    required this.labelAr,
    required this.tp1Price,
    required this.tp1R,
    this.tp2Price,
    this.tp2R,
    this.partialClosePct,
    this.moveToBeAtR,
    this.summaryEn,
    this.summaryAr,
  });

  factory ApexMultiTpOption.fromJson(Object? raw, {String fallbackChoice = 'balanced'}) {
    final j = _asMap(raw);
    final choice = _asString(j['choice'], fallbackChoice);
    final en = _asString(j['label_en'], choice);
    return ApexMultiTpOption(
      choice: choice,
      labelEn: en,
      labelAr: _asString(j['label_ar'], en),
      tp1Price: _asDouble(j['tp1_price']),
      tp1R: _asDouble(j['tp1_r']),
      tp2Price: _asNullableDouble(j['tp2_price']),
      tp2R: _asNullableDouble(j['tp2_r']),
      partialClosePct: _asNullableDouble(j['partial_close_pct']),
      moveToBeAtR: _asNullableDouble(j['move_to_be_at_r']),
      summaryEn: _asNullableString(j['summary_en']),
      summaryAr: _asNullableString(j['summary_ar']),
    );
  }

  final String choice;
  final String labelEn;
  final String labelAr;
  final double tp1Price;
  final double tp1R;
  final double? tp2Price;
  final double? tp2R;
  final double? partialClosePct;
  final double? moveToBeAtR;
  final String? summaryEn;
  final String? summaryAr;

  String label({required bool arabic}) => arabic ? labelAr : labelEn;
  String summary({required bool arabic}) => (arabic ? summaryAr : summaryEn) ?? summaryEn ?? '';
}

@immutable
final class ApexMultiTpPlan {
  const ApexMultiTpPlan({
    required this.officialChoice,
    required this.options,
  });

  factory ApexMultiTpPlan.fromJson(Object? raw) {
    final j = _asMap(raw);
    final rawOpts = j['options'];
    final parsed = <ApexMultiTpOption>[];
    if (rawOpts is Map) {
      for (final key in const ['conservative', 'balanced', 'runner']) {
        if (rawOpts[key] != null) {
          parsed.add(ApexMultiTpOption.fromJson(rawOpts[key], fallbackChoice: key));
        }
      }
    } else if (rawOpts is List) {
      for (final item in rawOpts) {
        parsed.add(ApexMultiTpOption.fromJson(item));
      }
    }
    return ApexMultiTpPlan(
      officialChoice: _asString(j['official_choice'], 'balanced'),
      options: parsed,
    );
  }

  final String officialChoice;
  final List<ApexMultiTpOption> options;
}

@immutable
final class ApexPersonalPlan {
  const ApexPersonalPlan({
    required this.fitScore,
    required this.fitGrade,
    required this.recommendedLots,
    required this.effectiveRiskUsd,
    required this.effectiveRiskPct,
    required this.slDist,
    required this.slPctPrice,
    required this.isMicroAccount,
    required this.microGraduationPct,
    required this.slTaperApplied,
    required this.marginRequiredUsd,
    required this.marginOk,
    required this.recommendedTpChoice,
    required this.warningsAr,
    required this.warningsEn,
    required this.reasonsAr,
    required this.reasonsEn,
  });

  factory ApexPersonalPlan.fromJson(Object? raw) {
    final j = _asMap(raw);
    return ApexPersonalPlan(
      fitScore: _asInt(j['fit_score']),
      fitGrade: _asString(j['fit_grade'], 'good'),
      recommendedLots: _asDouble(j['recommended_lots']),
      effectiveRiskUsd: _asDouble(j['effective_risk_usd']),
      effectiveRiskPct: _asDouble(j['effective_risk_pct']),
      slDist: _asDouble(j['sl_dist']),
      slPctPrice: _asDouble(j['sl_pct_price']),
      isMicroAccount: _asBool(j['is_micro_account']),
      microGraduationPct: _asDouble(j['micro_graduation_pct']),
      slTaperApplied: _asBool(j['sl_taper_applied']),
      marginRequiredUsd: _asDouble(j['margin_required_usd']),
      marginOk: _asBool(j['margin_ok'], true),
      recommendedTpChoice: _asString(j['recommended_tp_choice'], 'balanced'),
      warningsAr: _asStringList(j['warnings_ar']),
      warningsEn: _asStringList(j['warnings_en']),
      reasonsAr: _asStringList(j['reasons_ar']),
      reasonsEn: _asStringList(j['reasons_en']),
    );
  }

  final int fitScore;
  final String fitGrade;
  final double recommendedLots;
  final double effectiveRiskUsd;
  final double effectiveRiskPct;
  final double slDist;
  final double slPctPrice;
  final bool isMicroAccount;
  final double microGraduationPct;
  final bool slTaperApplied;
  final double marginRequiredUsd;
  final bool marginOk;
  final String recommendedTpChoice;
  final List<String> warningsAr;
  final List<String> warningsEn;
  final List<String> reasonsAr;
  final List<String> reasonsEn;

  List<String> warnings({required bool arabic}) => arabic ? warningsAr : warningsEn;
  List<String> reasons({required bool arabic}) => arabic ? reasonsAr : reasonsEn;
}

@immutable
final class ApexTimelineUpdate {
  const ApexTimelineUpdate({
    required this.kind,
    required this.ts,
    this.note,
  });

  factory ApexTimelineUpdate.fromJson(Object? raw) {
    final j = _asMap(raw);
    final note = _asNullableString(j['note']) ??
        _asNullableString(j['reason']) ??
        _asNullableString(j['exit_reason']) ??
        (j['new_sl'] != null ? 'SL -> ${j['new_sl']}' : null);
    return ApexTimelineUpdate(
      kind: _asString(j['kind'], 'update'),
      ts: _asString(j['ts']),
      note: note,
    );
  }

  final String kind;
  final String ts;
  final String? note;
}

@immutable
final class ApexSetup {
  const ApexSetup({
    required this.setupId,
    required this.symbol,
    required this.pillar,
    required this.direction,
    required this.state,
    required this.locked,
    required this.shapFactors,
    required this.updates,
    this.pillarTitleEn,
    this.pillarTitleAr,
    this.entryPrice,
    this.initialSl,
    this.currentSl,
    this.slDist,
    this.tpPrice,
    this.partialTp1Price,
    this.percentileScore,
    this.threshold,
    this.realizedR,
    this.netPnlUsd,
    this.exitPrice,
    this.exitReason,
    this.explanationAr,
    this.explanationEn,
    this.multiTp,
    this.personalPlan,
    this.openedAt,
    this.closedAt,
  });

  factory ApexSetup.fromJson(Object? raw) {
    final j = _asMap(raw);
    final shapMap = _asMap(j['shap_why']);
    final factors = <ApexShapFactor>[
      for (final f in _asList(shapMap['top_positive'])) ApexShapFactor.fromJson(f),
      for (final f in _asList(shapMap['top_negative'])) ApexShapFactor.fromJson(f),
    ];
    return ApexSetup(
      setupId: _asString(j['setup_id']),
      symbol: _asString(j['symbol'], 'XAUUSD'),
      pillar: _asString(j['pillar']),
      pillarTitleEn: _asNullableString(j['pillar_title_en']),
      pillarTitleAr: _asNullableString(j['pillar_title_ar']),
      direction: _asString(j['direction'], 'buy'),
      state: _asString(j['state'], 'open'),
      locked: _asBool(j['locked']),
      entryPrice: _asNullableDouble(j['entry_price']),
      initialSl: _asNullableDouble(j['initial_sl']),
      currentSl: _asNullableDouble(j['current_sl']),
      slDist: _asNullableDouble(j['sl_dist']),
      tpPrice: _asNullableDouble(j['tp_price']),
      partialTp1Price: _asNullableDouble(j['partial_tp1_price']),
      percentileScore: _asNullableDouble(j['percentile_score']),
      threshold: _asNullableDouble(j['threshold']),
      realizedR: _asNullableDouble(j['realized_r']),
      netPnlUsd: _asNullableDouble(j['net_pnl_usd']),
      exitPrice: _asNullableDouble(j['exit_price']),
      exitReason: _asNullableString(j['exit_reason']),
      explanationAr: _asNullableString(j['explanation_ar']),
      explanationEn: _asNullableString(j['explanation_en']),
      shapFactors: factors,
      multiTp: j['multi_tp'] != null ? ApexMultiTpPlan.fromJson(j['multi_tp']) : null,
      personalPlan: j['personal_plan'] != null ? ApexPersonalPlan.fromJson(j['personal_plan']) : null,
      updates: [for (final u in _asList(j['updates'])) ApexTimelineUpdate.fromJson(u)],
      openedAt: _asNullableString(j['opened_at']),
      closedAt: _asNullableString(j['closed_at']),
    );
  }

  final String setupId;
  final String symbol;
  final String pillar;
  final String? pillarTitleEn;
  final String? pillarTitleAr;
  final String direction;
  final String state;
  final bool locked;
  final double? entryPrice;
  final double? initialSl;
  final double? currentSl;
  final double? slDist;
  final double? tpPrice;
  final double? partialTp1Price;
  final double? percentileScore;
  final double? threshold;
  final double? realizedR;
  final double? netPnlUsd;
  final double? exitPrice;
  final String? exitReason;
  final String? explanationAr;
  final String? explanationEn;
  final List<ApexShapFactor> shapFactors;
  final ApexMultiTpPlan? multiTp;
  final ApexPersonalPlan? personalPlan;
  final List<ApexTimelineUpdate> updates;
  final String? openedAt;
  final String? closedAt;

  bool get isBuy => direction.toLowerCase() == 'buy';
  double? get activeSl => currentSl ?? initialSl;
  String pillarTitle({required bool arabic}) =>
      (arabic ? pillarTitleAr : pillarTitleEn) ?? pillarTitleEn ?? pillar;
  String? explanation({required bool arabic}) =>
      arabic ? (explanationAr ?? explanationEn) : (explanationEn ?? explanationAr);
}

@immutable
final class ApexClosedSummary {
  const ApexClosedSummary({
    required this.trades,
    required this.wins,
    required this.losses,
    required this.winRatePct,
    required this.totalR,
    required this.netPnlUsd,
    this.profitFactor,
    this.meanR,
  });

  factory ApexClosedSummary.fromJson(Object? raw) {
    final j = _asMap(raw);
    return ApexClosedSummary(
      trades: _asInt(j['trades']),
      wins: _asInt(j['wins']),
      losses: _asInt(j['losses']),
      winRatePct: _asDouble(j['win_rate_pct']),
      profitFactor: _asNullableDouble(j['profit_factor']),
      totalR: _asDouble(j['total_r']),
      meanR: _asNullableDouble(j['mean_r']),
      netPnlUsd: _asDouble(j['net_pnl_usd']),
    );
  }

  final int trades;
  final int wins;
  final int losses;
  final double winRatePct;
  final double? profitFactor;
  final double totalR;
  final double? meanR;
  final double netPnlUsd;
}

@immutable
final class ApexOverview {
  const ApexOverview({
    required this.enabled,
    required this.engineVersion,
    required this.activeSymbols,
    required this.entitled,
    required this.subscriptionRequired,
    required this.heartbeatStale,
    required this.openSetupsCount,
    required this.closedSummary,
    required this.onboardingCompleted,
    this.lastHeartbeatAt,
    this.heartbeatAgeSeconds,
  });

  factory ApexOverview.fromJson(Object? raw) {
    final j = _asMap(raw);
    return ApexOverview(
      enabled: _asBool(j['enabled']),
      engineVersion: _asString(j['engine_version'], '5.06.0'),
      activeSymbols: _asStringList(j['active_symbols']),
      entitled: _asBool(j['entitled']),
      subscriptionRequired: _asBool(j['subscription_required']),
      heartbeatStale: _asBool(j['heartbeat_stale'], true),
      lastHeartbeatAt: _asNullableString(j['last_heartbeat_at']),
      heartbeatAgeSeconds: _asNullableInt(j['heartbeat_age_seconds']),
      openSetupsCount: _asInt(j['open_setups_count']),
      closedSummary: ApexClosedSummary.fromJson(j['closed_summary']),
      onboardingCompleted: _asBool(j['onboarding_completed']),
    );
  }

  final bool enabled;
  final String engineVersion;
  final List<String> activeSymbols;
  final bool entitled;
  final bool subscriptionRequired;
  final bool heartbeatStale;
  final String? lastHeartbeatAt;
  final int? heartbeatAgeSeconds;
  final int openSetupsCount;
  final ApexClosedSummary closedSummary;
  final bool onboardingCompleted;

  bool get vpsOnline => !heartbeatStale && lastHeartbeatAt != null;
}

@immutable
final class ApexNearMiss {
  const ApexNearMiss({
    required this.pillar,
    required this.direction,
    this.triggerPrice,
    this.distanceUsd,
    this.conditionAr,
    this.conditionEn,
  });

  factory ApexNearMiss.fromJson(Object? raw) {
    final j = _asMap(raw);
    return ApexNearMiss(
      pillar: _asString(j['pillar']),
      direction: _asString(j['direction'], 'buy'),
      triggerPrice: _asNullableDouble(j['trigger_price']),
      distanceUsd: _asNullableDouble(j['distance_usd']),
      conditionAr: _asNullableString(j['condition_ar']),
      conditionEn: _asNullableString(j['condition_en']),
    );
  }

  final String pillar;
  final String direction;
  final double? triggerPrice;
  final double? distanceUsd;
  final String? conditionAr;
  final String? conditionEn;

  String condition({required bool arabic}) => (arabic ? conditionAr : conditionEn) ?? conditionEn ?? '';
}

@immutable
final class ApexRadar {
  const ApexRadar({
    required this.symbol,
    required this.ts,
    required this.closePrice,
    required this.nearMisses,
  });

  factory ApexRadar.fromJson(Object? raw) {
    final j = _asMap(raw);
    final data = _asMap(j['data']);
    return ApexRadar(
      symbol: _asString(j['symbol'], 'XAUUSD'),
      ts: _asString(j['ts']),
      closePrice: _asDouble(j['close_price']),
      nearMisses: [for (final item in _asList(data['near_misses'])) ApexNearMiss.fromJson(item)],
    );
  }

  final String symbol;
  final String ts;
  final double closePrice;
  final List<ApexNearMiss> nearMisses;
}

@immutable
final class ApexWhatIfScenario {
  const ApexWhatIfScenario({
    required this.pillar,
    required this.direction,
    required this.wouldTrigger,
    this.triggerPrice,
    this.distanceUsd,
    this.noteAr,
    this.noteEn,
  });

  factory ApexWhatIfScenario.fromJson(Object? raw) {
    final j = _asMap(raw);
    return ApexWhatIfScenario(
      pillar: _asString(j['pillar']),
      direction: _asString(j['direction']),
      wouldTrigger: _asBool(j['would_trigger']),
      triggerPrice: _asNullableDouble(j['trigger_price']),
      distanceUsd: _asNullableDouble(j['distance_usd']),
      noteAr: _asNullableString(j['note_ar']),
      noteEn: _asNullableString(j['note_en']),
    );
  }

  final String pillar;
  final String direction;
  final bool wouldTrigger;
  final double? triggerPrice;
  final double? distanceUsd;
  final String? noteAr;
  final String? noteEn;

  String note({required bool arabic}) => (arabic ? noteAr : noteEn) ?? noteEn ?? '';
}

@immutable
final class ApexWhatIfResult {
  const ApexWhatIfResult({
    required this.symbol,
    required this.hypotheticalClose,
    required this.deltaUsd,
    required this.scenarios,
    required this.summaryAr,
    required this.summaryEn,
    this.referenceClose,
  });

  factory ApexWhatIfResult.fromJson(Object? raw) {
    final j = _asMap(raw);
    return ApexWhatIfResult(
      symbol: _asString(j['symbol'], 'XAUUSD'),
      hypotheticalClose: _asDouble(j['hypothetical_close']),
      referenceClose: _asNullableDouble(j['reference_close']),
      deltaUsd: _asDouble(j['delta_usd']),
      scenarios: [for (final item in _asList(j['scenarios'])) ApexWhatIfScenario.fromJson(item)],
      summaryAr: _asString(j['summary_ar']),
      summaryEn: _asString(j['summary_en']),
    );
  }

  final String symbol;
  final double hypotheticalClose;
  final double? referenceClose;
  final double deltaUsd;
  final List<ApexWhatIfScenario> scenarios;
  final String summaryAr;
  final String summaryEn;

  String summary({required bool arabic}) => arabic ? summaryAr : summaryEn;
}

@immutable
final class ApexTraderProfile {
  const ApexTraderProfile({
    required this.style,
    required this.tpPreference,
    required this.riskTolerance,
    required this.riskPct,
    required this.dailyLossLimitPct,
    required this.maxNetDirRiskPct,
    required this.maxSlPctAccept,
    required this.notifyMode,
    required this.notifyOpenUpdates,
    required this.minFitScore,
    required this.preferredPillars,
    required this.onboardingCompleted,
    required this.accountSize,
    required this.leverage,
    required this.isMicroAccount,
    required this.microGraduationPct,
  });

  factory ApexTraderProfile.fromJson(Object? raw) {
    final j = _asMap(raw);
    return ApexTraderProfile(
      style: _asString(j['style'], 'intraday_balanced'),
      tpPreference: _asString(j['tp_preference'], 'balanced'),
      riskTolerance: _asString(j['risk_tolerance'], 'medium'),
      riskPct: _asDouble(j['risk_pct'], 0.50),
      dailyLossLimitPct: _asDouble(j['daily_loss_limit_pct'], 3.0),
      maxNetDirRiskPct: _asDouble(j['max_net_dir_risk_pct'], 4.5),
      maxSlPctAccept: _asDouble(j['max_sl_pct_accept'], 1.60),
      notifyMode: _asString(j['notify_mode'], 'all'),
      notifyOpenUpdates: _asBool(j['notify_open_updates'], true),
      minFitScore: _asInt(j['min_fit_score'], 65),
      preferredPillars: _asStringList(j['preferred_pillars']),
      onboardingCompleted: _asBool(j['onboarding_completed']),
      accountSize: _asDouble(j['account_size'], 10000),
      leverage: _asDouble(j['leverage'], 100),
      isMicroAccount: _asBool(j['is_micro_account']),
      microGraduationPct: _asDouble(j['micro_graduation_pct']),
    );
  }

  final String style;
  final String tpPreference;
  final String riskTolerance;
  final double riskPct;
  final double dailyLossLimitPct;
  final double maxNetDirRiskPct;
  final double maxSlPctAccept;
  final String notifyMode;
  final bool notifyOpenUpdates;
  final int minFitScore;
  final List<String> preferredPillars;
  final bool onboardingCompleted;
  final double accountSize;
  final double leverage;
  final bool isMicroAccount;
  final double microGraduationPct;

  Map<String, Object?> toUpdateJson() => {
        'style': style,
        'tp_preference': tpPreference,
        'risk_tolerance': riskTolerance,
        'risk_pct': riskPct,
        'daily_loss_limit_pct': dailyLossLimitPct,
        'max_net_dir_risk_pct': maxNetDirRiskPct,
        'max_sl_pct_accept': maxSlPctAccept,
        'notify_mode': notifyMode,
        'notify_open_updates': notifyOpenUpdates,
        'min_fit_score': minFitScore,
        'preferred_pillars': preferredPillars,
        'onboarding_completed': true,
        'account_size': accountSize,
        'leverage': leverage,
      };
}

@immutable
final class ApexRiskPreview {
  const ApexRiskPreview({
    required this.personalPlan,
    required this.multiTp,
  });

  factory ApexRiskPreview.fromJson(Object? raw) {
    final j = _asMap(raw);
    return ApexRiskPreview(
      personalPlan: ApexPersonalPlan.fromJson(j['personal_plan']),
      multiTp: ApexMultiTpPlan.fromJson(j['multi_tp']),
    );
  }

  final ApexPersonalPlan personalPlan;
  final ApexMultiTpPlan multiTp;
}

@immutable
final class BacktestAuditResult {
  const BacktestAuditResult({
    required this.backtestId,
    required this.symbol,
    required this.verdict,
    required this.overfittingRiskScore,
    required this.tStat,
    required this.pValue,
    required this.top3ProfitSharePct,
    required this.stressProfitFactor,
    required this.costErosionPct,
    required this.survivesStress,
    required this.benchmarkApexPf,
    required this.benchmarkApexSharpe,
    required this.summaryAr,
    required this.summaryEn,
    required this.flagsAr,
    required this.flagsEn,
  });

  factory BacktestAuditResult.fromJson(Object? raw) {
    final j = _asMap(raw);
    final stats = _asMap(j['statistics']);
    final fxpro = _asMap(j['fxpro_cost_audit']);
    final bench = _asMap(j['apex_benchmark']);
    return BacktestAuditResult(
      backtestId: _asString(j['backtest_id']),
      symbol: _asString(j['symbol'], kGoldSymbol),
      verdict: _asString(j['verdict'], 'moderate'),
      overfittingRiskScore: _asInt(j['overfitting_risk_score']),
      tStat: _asDouble(stats['t_stat']),
      pValue: _asDouble(stats['p_value'], 1.0),
      top3ProfitSharePct: _asDouble(stats['top3_profit_share_pct']),
      stressProfitFactor: _asDouble(fxpro['stress_profit_factor']),
      costErosionPct: _asDouble(fxpro['cost_erosion_pct']),
      survivesStress: _asBool(fxpro['survives_stress']),
      benchmarkApexPf: _asDouble(bench['profit_factor'], 1.36),
      benchmarkApexSharpe: _asDouble(bench['sharpe'], 3.82),
      summaryAr: _asString(j['summary_ar']),
      summaryEn: _asString(j['summary_en']),
      flagsAr: _asStringList(j['flags_ar']),
      flagsEn: _asStringList(j['flags_en']),
    );
  }

  final String backtestId;
  final String symbol;
  final String verdict;
  final int overfittingRiskScore;
  final double tStat;
  final double pValue;
  final double top3ProfitSharePct;
  final double stressProfitFactor;
  final double costErosionPct;
  final bool survivesStress;
  final double benchmarkApexPf;
  final double benchmarkApexSharpe;
  final String summaryAr;
  final String summaryEn;
  final List<String> flagsAr;
  final List<String> flagsEn;

  String summary({required bool arabic}) => arabic ? summaryAr : summaryEn;
  List<String> flags({required bool arabic}) => arabic ? flagsAr : flagsEn;
}

@immutable
final class StrategyFromTextResult {
  const StrategyFromTextResult({
    required this.name,
    required this.description,
    required this.compiler,
    required this.explanationAr,
    required this.explanationEn,
    required this.valid,
    this.savedStrategyId,
    this.savedStrategyKey,
  });

  factory StrategyFromTextResult.fromJson(Object? raw) {
    final j = _asMap(raw);
    return StrategyFromTextResult(
      name: _asString(j['name'], 'AI Strategy'),
      description: _asString(j['description']),
      compiler: _asString(j['compiler'], 'deterministic'),
      explanationAr: _asString(j['explanation_ar']),
      explanationEn: _asString(j['explanation_en']),
      valid: _asBool(j['valid'], true),
      savedStrategyId: _asNullableString(j['saved_strategy_id']),
      savedStrategyKey: _asNullableString(j['saved_strategy_key']),
    );
  }

  final String name;
  final String description;
  final String compiler;
  final String explanationAr;
  final String explanationEn;
  final bool valid;
  final String? savedStrategyId;
  final String? savedStrategyKey;

  String explanation({required bool arabic}) => arabic ? explanationAr : explanationEn;
}

@immutable
final class ApexChatSuggestion {
  const ApexChatSuggestion({
    required this.label,
    required this.prompt,
    this.apexSetupId,
    this.whatIfPrice,
  });

  factory ApexChatSuggestion.fromJson(Object? raw) {
    final j = _asMap(raw);
    return ApexChatSuggestion(
      label: _asString(j['label']),
      prompt: _asString(j['prompt']),
      apexSetupId: _asNullableString(j['apex_setup_id']),
      whatIfPrice: _asNullableDouble(j['what_if_price']),
    );
  }

  final String label;
  final String prompt;
  final String? apexSetupId;
  final double? whatIfPrice;
}
