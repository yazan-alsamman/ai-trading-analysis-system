import 'package:flutter/material.dart';

import '../../../core/format/western_digits.dart';
import '../../../core/format/formatters.dart';
import '../../../core/format/unit_text.dart';
import '../../../core/network/api_error_text.dart';
import '../../../core/network/api_exception.dart';
import '../../../l10n/app_localizations.dart';
import '../models/strategy_lab_models.dart';

// R7c: نصوص المختبر EN + AR. نص الخادم إنجليزي بس ((f) 30)، فالمفاتيح المعروفة
// إلها ترجمتنا، وغير المعروفة بتنعرض بنص الخادم متل ما هو.

String _v(StrategyInfo s, Map<String, double> values, String name) {
  final spec = s.param(name);
  final v = values[name] ?? spec?.defaultValue;
  if (v == null) return '?';
  return spec?.format(v) ?? Formatters.trimZeros(v.toStringAsFixed(2));
}

/// الاسم مع الإعدادات: "Moving average crossover (EMA 9 / 21)"
String strategyDisplayName(AppLocalizations l10n, StrategyInfo s, Map<String, double> values) {
  String v(String name) => _v(s, values, name);
  return switch (s.key) {
    StrategyKeys.maCrossover => l10n.stratMaCrossover(v('fast'), v('slow')),
    StrategyKeys.rsiReversal => l10n.stratRsiReversal(v('length'), v('oversold'), v('overbought')),
    StrategyKeys.macdCross => l10n.stratMacdCross(v('fast'), v('slow'), v('signal')),
    StrategyKeys.bollingerReversion => l10n.stratBollinger(v('length'), v('std')),
    StrategyKeys.supertrendFlip => l10n.stratSupertrend(v('length'), v('multiplier')),
    StrategyKeys.donchianBreakout => l10n.stratDonchian(v('length')),
    _ => s.title.isEmpty ? s.key : s.title,
  };
}

/// الاسم بلا إعدادات (قائمة الاختيار، الاختبارات السابقة)
String strategyPlainName(AppLocalizations l10n, String key, {String? serverTitle}) => switch (key) {
      StrategyKeys.maCrossover => l10n.stratMaCrossoverName,
      StrategyKeys.rsiReversal => l10n.stratRsiReversalName,
      StrategyKeys.macdCross => l10n.stratMacdCrossName,
      StrategyKeys.bollingerReversion => l10n.stratBollingerName,
      StrategyKeys.supertrendFlip => l10n.stratSupertrendName,
      StrategyKeys.donchianBreakout => l10n.stratDonchianName,
      _ => serverTitle == null || serverTitle.isEmpty ? key : serverTitle,
    };

/// جملة وحدة بتشرح القاعدة
String strategyDescription(AppLocalizations l10n, StrategyInfo s) => switch (s.key) {
      StrategyKeys.maCrossover => l10n.stratMaCrossoverDesc,
      StrategyKeys.rsiReversal => l10n.stratRsiReversalDesc,
      StrategyKeys.macdCross => l10n.stratMacdCrossDesc,
      StrategyKeys.bollingerReversion => l10n.stratBollingerDesc,
      StrategyKeys.supertrendFlip => l10n.stratSupertrendDesc,
      StrategyKeys.donchianBreakout => l10n.stratDonchianDesc,
      _ => s.description,
    };

/// R7c2: نوع الاستراتيجية (`category`)؛ مفتاح مش معروف = نص الخادم متل ما هو
String strategyCategory(AppLocalizations l10n, StrategyInfo s) => switch (s.key) {
      StrategyKeys.maCrossover || StrategyKeys.supertrendFlip => l10n.stratCatTrend,
      StrategyKeys.rsiReversal || StrategyKeys.bollingerReversion => l10n.stratCatMeanReversion,
      StrategyKeys.macdCross => l10n.stratCatMomentum,
      StrategyKeys.donchianBreakout => l10n.stratCatBreakout,
      _ => s.category,
    };

/// عنوان الإعداد: ترجمتنا بس لـ (استراتيجية معروفة، إعداد معروف)؛ غير هيك
/// عنوان الخادم متل ما انبعت (إنجليزي، (f) 30)
String paramLabel(AppLocalizations l10n, String strategyKey, StrategyParamSpec p) =>
    _localParamLabel(l10n, strategyKey, p.name) ?? (p.title.isEmpty ? p.name : p.title);

String? _localParamLabel(AppLocalizations l10n, String strategyKey, String name) => switch ((strategyKey, name)) {
      (StrategyKeys.maCrossover || StrategyKeys.macdCross, 'fast') => l10n.paramFast,
      (StrategyKeys.maCrossover || StrategyKeys.macdCross, 'slow') => l10n.paramSlow,
      (StrategyKeys.maCrossover, 'adx_min') => l10n.paramAdxMin,
      (StrategyKeys.rsiReversal, 'length') => l10n.paramRsiLength,
      (StrategyKeys.rsiReversal, 'oversold') => l10n.paramOversold,
      (StrategyKeys.rsiReversal, 'overbought') => l10n.paramOverbought,
      (StrategyKeys.macdCross, 'signal') => l10n.paramSignal,
      (StrategyKeys.macdCross, 'zero_filter') => l10n.paramZeroFilter,
      (StrategyKeys.bollingerReversion, 'length') => l10n.paramLength,
      (StrategyKeys.bollingerReversion, 'std') => l10n.paramStd,
      (StrategyKeys.supertrendFlip, 'length') => l10n.paramAtrLength,
      (StrategyKeys.supertrendFlip, 'multiplier') => l10n.paramMultiplier,
      (StrategyKeys.donchianBreakout, 'length') => l10n.paramChannelLength,
      (StrategyKeys.donchianBreakout, 'volume_factor') => l10n.paramVolumeFactor,
      _ => null,
    };

/// R7c2: شرح سطر واحد لمفتاح تشغيل (معروف بس؛ غير المعروف بلا شرح)
String? paramToggleHelp(AppLocalizations l10n, String strategyKey, StrategyParamSpec p) => switch ((strategyKey, p.name)) {
      (StrategyKeys.macdCross, 'zero_filter') => l10n.paramZeroFilterHelp,
      _ => null,
    };

String paramErrorText(AppLocalizations l10n, StrategyParamSpec spec, ParamErrorKind error) => switch (error) {
      ParamErrorKind.notNumber => l10n.labParamErrNumber,
      ParamErrorKind.notInteger => l10n.labParamErrInteger,
      ParamErrorKind.outOfRange => l10n.labParamErrRange(spec.format(spec.min), spec.format(spec.max)),
      ParamErrorKind.fastNotBelowSlow => l10n.labParamErrFastSlow,
      ParamErrorKind.oversoldNotBelowOverbought => l10n.labParamErrOversold,
    };

/// سبب الإشارة (`reason` من الخادم)؛ غير المعروف = null (ما بينعرض كود خام)
String? signalReasonText(AppLocalizations l10n, String? reason) => switch (reason) {
      'ema_cross_up' => l10n.reasonEmaCrossUp,
      'ema_cross_down' => l10n.reasonEmaCrossDown,
      'rsi_cross_up_oversold' => l10n.reasonRsiUp,
      'rsi_cross_down_overbought' => l10n.reasonRsiDown,
      'macd_cross_up' => l10n.reasonMacdUp,
      'macd_cross_down' => l10n.reasonMacdDown,
      'close_back_above_lower_band' => l10n.reasonBbUp,
      'close_back_below_upper_band' => l10n.reasonBbDown,
      'supertrend_flip_up' => l10n.reasonStUp,
      'supertrend_flip_down' => l10n.reasonStDown,
      'close_above_channel_high' => l10n.reasonDcUp,
      'close_below_channel_low' => l10n.reasonDcDown,
      _ => null,
    };

String sideWord(AppLocalizations l10n, StrategySide? side) => switch (side) {
      StrategySide.buy => l10n.labSignalBuy,
      StrategySide.sell => l10n.labSignalSell,
      null => l10n.labSignalNone,
    };

String exitReasonText(AppLocalizations l10n, String? reason) => switch (reason) {
      'stop_loss' => l10n.labExitStop,
      'take_profit' => l10n.labExitTarget,
      'partial_tp' => l10n.labExitPartial,
      'trailing_stop' => l10n.labExitTrailing,
      'breakeven_stop' => l10n.labExitBreakeven,
      'opposite_signal' => l10n.labExitOpposite,
      'max_bars' => l10n.labExitTime,
      'end_of_data' => l10n.labExitEnd,
      _ => '',
    };

String statusText(AppLocalizations l10n, BacktestRun run) => switch (run.status) {
      BacktestStatus.queued => l10n.labQueued,
      BacktestStatus.running => l10n.labRunning(UnitText(l10n).percentText('${run.progress}%')),
      BacktestStatus.completed => l10n.labStatusCompleted,
      BacktestStatus.failed => l10n.labStatusFailed,
      BacktestStatus.cancelled => l10n.labStatusCancelled,
    };

String rangeLabel(AppLocalizations l10n, BacktestRange r) => switch (r) {
      BacktestRange.m1 => l10n.labRange1m,
      BacktestRange.m3 => l10n.labRange3m,
      BacktestRange.m6 => l10n.labRange6m,
      BacktestRange.y1 => l10n.labRange1y,
    };

/// نسبة بإشارة: "+12.3%" / "−8.1%" (بلا عزل: للقارئ الصوتي؛ للعرض [UnitText.signedPercent])
String signedPercent(double v) => '${v > 0 ? '+' : v < 0 ? '−' : ''}${v.abs().toStringAsFixed(1)}%';

/// تاريخ + ساعة بتوقيت الجهاز ("Dec 7 14:00")
String labDateTime(BuildContext context, DateTime time) {
  final local = time.toLocal();
  return westernDigits('${MaterialLocalizations.of(context).formatShortMonthDay(local)} ${Formatters.clock(local)}');
}

/// تاريخ بتوقيت الجهاز ("Dec 7, 2026")
String labDate(BuildContext context, DateTime time) => westernDigits(MaterialLocalizations.of(context).formatShortDate(time.toLocal()));

/// Y2: "1 year: not available on 1-minute candles" (التلميح تحت الفترات، ونفس
/// الجملة لـ 422 "شموع كتير")
String labYearNotOn1mText(AppLocalizations l10n) => l10n.labRangeNotOn1m(rangeLabel(l10n, BacktestRange.y1));

/// Y2: يوم بداية بيانات الذهب كيوم بالتقويم (مش لحظة UTC: بمنطقة ورا UTC كان
/// بيطلع 25 تشرين الأول)
final DateTime kGoldDataStartLocalDay =
    DateTime(kGoldDataStartUtc.year, kGoldDataStartUtc.month, kGoldDataStartUtc.day);

/// Y2: 422 "The range has N <tf> bars; at most M per backtest" (docs/backtesting.md:
/// "more than 200,000 bars (the message gives the count)"؛ ما في رمز → النص الإنجليزي)
bool isTooManyCandles(Object error) =>
    error is ApiException &&
    error.statusCode == 422 &&
    RegExp(r'\bbars\b.*\bat most\b', caseSensitive: false).hasMatch(error.message ?? '');

/// خطأ إنشاء / قراءة اختبار: الحدّين (429) بجمل واضحة + وقت الرجوع، بلا اتصال،
/// وغير هيك نص الخادم / العام
String backtestErrorText(BuildContext context, AppLocalizations l10n, Object error, DateTime now) {
  if (isTooManyCandles(error)) return labYearNotOn1mText(l10n);
  if (BacktestLimit.of(error) case final limit?) {
    switch (limit.kind) {
      case BacktestLimitKind.running:
        if (limit.count case final count?) return l10n.labLimitRunning('$count');
      case BacktestLimitKind.daily:
        // الخادم: "try again after 00:00 UTC" (بتوقيت الجهاز هون)
        final when = labDateTime(context, nextUtcMidnight(now));
        return limit.count == null ? l10n.labLimitDailyShort(when) : l10n.labLimitDaily('${limit.count}', when);
    }
  }
  if (error is ApiException && error.isOffline) return l10n.labOffline;
  return apiErrorText(l10n, error);
}
