import '../../../core/data/json.dart';
import '../../../core/network/api_exception.dart';
import '../models/chart_analysis.dart';

/// R7b: `ChartAnalysisRead` (openapi) → [ChartAnalysisResult]. القيم الناقصة أو
/// بنوع غلط بتصير null / فاضية (القسم بينخفى)، وما في قيمة مخترعة. null = بلا
/// `id` أو `created_at` (ما منعرض شي ما منقدر نفتحه).
ChartAnalysisResult? chartAnalysisFromJson(Json? json) {
  final id = json?.string('id');
  final createdAt = json?.dateTime('created_at');
  if (json == null || id == null || id.isEmpty || createdAt == null) return null;
  final result = json.object('result');

  String? text(Json? j, String key) {
    final v = j?.string(key)?.trim();
    return v == null || v.isEmpty ? null : v;
  }

  List<double> prices(String key) {
    final raw = result?.raw[key];
    if (raw is! List) return const [];
    return [
      for (final v in raw)
        if (v is num && v.isFinite && v > 0) v.toDouble(),
    ];
  }

  List<String> lines(String key) {
    final raw = result?.raw[key];
    if (raw is! List) return const [];
    return [
      for (final v in raw)
        if (v is String && v.trim().isNotEmpty) v.trim(),
    ];
  }

  double? ratio(Json? j, String key) {
    final v = j?.number(key);
    return v?.clamp(0.0, 1.0).toDouble();
  }

  double? price(Json? j, String key) {
    final v = j?.number(key);
    return v == null || v <= 0 ? null : v;
  }

  ChartIdea? idea;
  final ideaJson = result?.object('idea');
  final action = switch (ideaJson?.string('action')) {
    'buy' => ChartAction.buy,
    'sell' => ChartAction.sell,
    'wait' => ChartAction.wait,
    _ => null,
  };
  if (action != null) {
    final rr = ideaJson!.number('risk_reward');
    idea = ChartIdea(
      action: action,
      confidence: ratio(ideaJson, 'confidence'),
      entry: price(ideaJson, 'entry'),
      entryLow: price(ideaJson, 'entry_low'),
      entryHigh: price(ideaJson, 'entry_high'),
      stopLoss: price(ideaJson, 'stop_loss'),
      takeProfit: price(ideaJson, 'take_profit'),
      riskReward: rr == null || rr <= 0 ? null : rr,
    );
  }

  final engineJson = result?.object('engine');
  final readerJson = result?.object('reader');
  final triadJson = result?.object('triad');
  final verdict = text(triadJson, 'verdict');

  return ChartAnalysisResult(
    id: id,
    createdAt: createdAt,
    status: text(json, 'status') ?? 'ok',
    isChart: result?.boolean('is_chart') ?? true,
    cached: json.boolean('cached') ?? false,
    symbol: text(result, 'symbol_guess') ?? text(json, 'symbol_hint'),
    timeframe: text(result, 'timeframe_guess') ?? text(json, 'timeframe_hint'),
    trend: switch (result?.string('trend')) {
      'up' => ChartTrend.up,
      'down' => ChartTrend.down,
      'sideways' => ChartTrend.sideways,
      _ => null,
    },
    trendStrength: ratio(result, 'trend_strength'),
    patterns: [
      for (final p in result?.objects('patterns') ?? const <Json>[])
        if (text(p, 'name') case final name?)
          ChartPatternRead(name: name, confidence: ratio(p, 'confidence'), description: text(p, 'description')),
    ],
    supportLevels: prices('support_levels'),
    resistanceLevels: prices('resistance_levels'),
    indicators: [
      for (final i in result?.objects('indicators_seen') ?? const <Json>[])
        if (text(i, 'name') case final name?) ChartIndicatorRead(name: name, reading: text(i, 'reading')),
    ],
    idea: idea,
    summary: text(result, 'summary'),
    reasoning: lines('reasoning'),
    warnings: lines('warnings'),
    disclaimer: text(result, 'disclaimer'),
    levelsSource: switch (result?.string('levels_source')) {
      'engine' => ChartLevelsSource.engine,
      'reader' => ChartLevelsSource.reader,
      _ => ChartLevelsSource.model,
    },
    engine: engineJson == null
        ? null
        : ChartEngineRead(
            symbol: text(engineJson, 'symbol'),
            timeframe: text(engineJson, 'timeframe'),
            asOf: engineJson.dateTime('as_of'),
            latest: engineJson.string('alignment') == 'latest',
          ),
    // reader / reader_skipped اختياريين: الموجود بينعرض، الناقص بينخفى
    reader: readerJson == null
        ? null
        : ChartReaderRead(candles: readerJson.integer('candles'), lastClose: price(readerJson, 'last_close')),
    readerSkipped: text(result, 'reader_skipped'),
    triad: verdict == null
        ? null
        : ChartTriadRead(verdict: verdict, text: text(triadJson, 'text'), label: text(triadJson, 'label')),
    imageSha256: text(json.object('image'), 'sha256')?.toLowerCase(),
    language: text(json, 'language'),
  );
}

/// خطأ الـ API → خطأ الميزة (docs/chart-analysis.md §3). وقت رجوع الحصة من
/// `Retry-After` (ثواني لـ 00:00 UTC).
ChartAnalysisFailure chartFailureFrom(Object error) {
  if (error is ChartAnalysisFailure) return error;
  if (error is! ApiException) return const ChartAnalysisFailure(ChartFailureKind.generic);
  if (error.kind == ApiErrorKind.network) return const ChartAnalysisFailure(ChartFailureKind.offline);
  if (error.kind == ApiErrorKind.timeout) return const ChartAnalysisFailure(ChartFailureKind.timeout);
  final kind = switch (error.code) {
    'quota_exceeded' => ChartFailureKind.quota,
    'image_too_large' => ChartFailureKind.tooLarge,
    'unsupported_image' => ChartFailureKind.wrongType,
    'image_too_small' => ChartFailureKind.tooSmall,
    'image_too_many_pixels' => ChartFailureKind.tooManyPixels,
    'invalid_image' => ChartFailureKind.invalidImage,
    'not_a_chart' => ChartFailureKind.notChart,
    'blocked' || 'empty_answer' || 'invalid_answer' || 'could_not_analyse' => ChartFailureKind.couldNotAnalyse,
    'busy' || 'model_busy' || 'model_unavailable' || 'timeout' => ChartFailureKind.busy,
    'not_configured' => ChartFailureKind.unavailable,
    _ => switch (error.statusCode) {
        // Nginx بيرفض فوق 6 MB قبل الخادم (بلا جسم JSON)
        413 => ChartFailureKind.tooLarge,
        415 => ChartFailureKind.wrongType,
        429 => ChartFailureKind.rateLimited,
        503 => ChartFailureKind.busy,
        // Y2: Nginx قطع الانتظار (150 ث) والخادم ممكن يكمّل ويحفظ → "Check result"
        504 => ChartFailureKind.takingLong,
        _ => ChartFailureKind.generic,
      },
  };
  return ChartAnalysisFailure(kind, resetAt: error.resetAt?.toUtc(), retryAfter: error.retryAfter);
}
