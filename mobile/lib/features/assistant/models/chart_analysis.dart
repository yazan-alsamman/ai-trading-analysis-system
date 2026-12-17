import 'package:flutter/foundation.dart';

// ═══════════════════════════════════════════════════════════
// R7b: تحليل صورة الشارت - حقيقي دايمًا (`POST /analysis/chart-image`،
// docs/chart-analysis.md + openapi `ChartAnalysisRead`). كل شي هون من الخادم:
// ما في قراءة محاكاة، وما في دمج مع استراتيجية التطبيق، وما في كاش على الجهاز.
// ═══════════════════════════════════════════════════════════

/// أقصى حجم للصورة (`CHART_IMAGE_MAX_BYTES` = 5242880، openapi: "at most 5 MB")
const int kChartImageMaxBytes = 5 * 1024 * 1024;

/// أنواع الصور يلي بيقبلها الخادم (من البايتات، مش من الاسم): PNG، JPEG، WebP
enum ChartImageType {
  png('PNG', 'image/png'),
  jpeg('JPEG', 'image/jpeg'),
  webp('WebP', 'image/webp');

  const ChartImageType(this.label, this.mime);

  final String label;
  final String mime;
}

/// النوع من أول بايتات الملف (نفس قاعدة الخادم: magic bytes)، null = مش مقبول
ChartImageType? chartImageTypeOf(List<int> b) {
  if (b.length >= 8 &&
      b[0] == 0x89 &&
      b[1] == 0x50 &&
      b[2] == 0x4E &&
      b[3] == 0x47 &&
      b[4] == 0x0D &&
      b[5] == 0x0A &&
      b[6] == 0x1A &&
      b[7] == 0x0A) {
    return ChartImageType.png;
  }
  if (b.length >= 3 && b[0] == 0xFF && b[1] == 0xD8 && b[2] == 0xFF) return ChartImageType.jpeg;
  if (b.length >= 12 &&
      String.fromCharCodes(b.sublist(0, 4)) == 'RIFF' &&
      String.fromCharCodes(b.sublist(8, 12)) == 'WEBP') {
    return ChartImageType.webp;
  }
  return null;
}

/// ليش ما بتنبعت الصورة (قبل الرفع)
enum ChartImageProblem {
  /// أكبر من 5 MB
  tooLarge,

  /// مش PNG / JPEG / WebP
  wrongType,

  /// ما انقرت أبدًا (ملف فاضي أو الاختيار فشل)
  unreadable,
}

/// الفحص قبل الإرسال: الحجم أول، بعدين النوع. null = بتنبعت.
ChartImageProblem? validateChartImage({required int sizeBytes, required Uint8List? bytes}) {
  if (sizeBytes > kChartImageMaxBytes) return ChartImageProblem.tooLarge;
  if (bytes == null || bytes.isEmpty) return ChartImageProblem.unreadable;
  if (chartImageTypeOf(bytes) == null) return ChartImageProblem.wrongType;
  return null;
}

/// الصورة المختارة (المعاينة قبل Send): الصورة، حجمها، وسبب الرفض إذا في.
/// [bytes] null = الملف أكبر من إنه ينقرا للذاكرة (بس حجمه معروف).
@immutable
final class ChartDraft {
  const ChartDraft({required this.path, required this.bytes, required this.sizeBytes, this.problem});

  final String path;
  final Uint8List? bytes;
  final int sizeBytes;

  /// null = جاهزة للإرسال
  final ChartImageProblem? problem;

  ChartImageType? get type => bytes == null ? null : chartImageTypeOf(bytes!);

  String get fileName {
    final slash = path.replaceAll(r'\', '/').lastIndexOf('/');
    return slash < 0 ? path : path.substring(slash + 1);
  }
}

/// الصورة يلي رح تنبعت (بعد الفحص)
@immutable
final class ChartImageUpload {
  const ChartImageUpload({required this.bytes, required this.fileName, required this.type});

  final Uint8List bytes;
  final String fileName;
  final ChartImageType type;
}

// ── النتيجة (ChartAnalysisRead) ─────────────────────────────

/// `result.trend`
enum ChartTrend { up, down, sideways }

/// `result.idea.action`
enum ChartAction { buy, sell, wait }

/// `result.levels_source`: engine = من شموع المنصة الحقيقية؛ reader = قارئ
/// الشارت من بكسلات الصورة (بلا LLM)؛ model = نموذج الرؤية من الصورة
enum ChartLevelsSource { engine, reader, model }

/// `result.idea`: كل سعر ممكن يكون null (الخادم بيشيل الأسعار الغلط)
@immutable
final class ChartIdea {
  const ChartIdea({
    required this.action,
    this.confidence,
    this.entry,
    this.entryLow,
    this.entryHigh,
    this.stopLoss,
    this.takeProfit,
    this.riskReward,
  });

  final ChartAction action;

  /// تقدير النموذج نفسه 0..1 (null من المحرّك)
  final double? confidence;
  final double? entry;
  final double? entryLow;
  final double? entryHigh;
  final double? stopLoss;
  final double? takeProfit;

  /// محسوب بالخادم من الدخول / الوقف / الهدف (null بدون التلاتة)
  final double? riskReward;

  bool get hasPlan => entry != null || stopLoss != null || takeProfit != null;

  bool get hasZone => entryLow != null && entryHigh != null;
}

@immutable
final class ChartPatternRead {
  const ChartPatternRead({required this.name, this.confidence, this.description});

  final String name;
  final double? confidence;
  final String? description;
}

@immutable
final class ChartIndicatorRead {
  const ChartIndicatorRead({required this.name, this.reading});

  final String name;
  final String? reading;
}

/// `result.engine`: من وين أرقام المحرّك (أداتنا وإطارها وآخر شمعة)
@immutable
final class ChartEngineRead {
  const ChartEngineRead({this.symbol, this.timeframe, this.asOf, this.latest = false});

  final String? symbol;
  final String? timeframe;
  final DateTime? asOf;

  /// `alignment = latest`: آخر شمعة ما انقرت، فانحسبت الصورة حالية
  final bool latest;
}

/// `result.reader` (ReaderInfo): قارئ الشارت من بكسلات الصورة
@immutable
final class ChartReaderRead {
  const ChartReaderRead({this.candles, this.lastClose});

  final int? candles;
  final double? lastClose;
}

/// `result.triad` (TriadExplainView): قراءة TRIAD (تجربة / forward test)
@immutable
final class ChartTriadRead {
  const ChartTriadRead({required this.verdict, this.text, this.label});

  /// `SIGNAL` / `NO_TRADE` (أو قيمة جديدة كما هي)
  final String verdict;
  final String? text;
  final String? label;
}

/// تحليل واحد كما رجع من الخادم. كل قسم بلا بيانات بينخفى بالشاشة.
@immutable
final class ChartAnalysisResult {
  const ChartAnalysisResult({
    required this.id,
    required this.createdAt,
    required this.status,
    this.isChart = true,
    this.cached = false,
    this.symbol,
    this.timeframe,
    this.trend,
    this.trendStrength,
    this.patterns = const [],
    this.supportLevels = const [],
    this.resistanceLevels = const [],
    this.indicators = const [],
    this.idea,
    this.summary,
    this.reasoning = const [],
    this.warnings = const [],
    this.disclaimer,
    this.levelsSource = ChartLevelsSource.model,
    this.engine,
    this.reader,
    this.readerSkipped,
    this.triad,
    this.imageSha256,
    this.language,
  });

  final String id;
  final DateTime createdAt;

  /// Y2: `image.sha256` (بصمة الصورة المرفوعة، الصورة نفسها ما بتنحفظ): "Check
  /// result" بيلاقي فيها نتيجة محاولة انقطعت من `GET /analysis/chart-image`
  final String? imageSha256;

  /// `language` (`ar` / `en`): لغة الطلب
  final String? language;

  /// `ok` / `not_chart` / `refused` / `error` (السجل) - الـ POST الناجح دايمًا `ok`
  final String status;
  final bool isChart;

  /// نفس الصورة واللغة خلال 24 ساعة: النتيجة المحفوظة بالخادم، ما انحسبت
  final bool cached;

  /// `symbol_guess` (أو `symbol_hint`)، null = ما بيّن
  final String? symbol;

  /// `timeframe_guess` (أو `timeframe_hint`)
  final String? timeframe;
  final ChartTrend? trend;
  final double? trendStrength;
  final List<ChartPatternRead> patterns;
  final List<double> supportLevels;
  final List<double> resistanceLevels;
  final List<ChartIndicatorRead> indicators;
  final ChartIdea? idea;
  final String? summary;
  final List<String> reasoning;
  final List<String> warnings;

  /// نص الخادم الثابت بلغة الطلب
  final String? disclaimer;
  final ChartLevelsSource levelsSource;
  final ChartEngineRead? engine;
  final ChartReaderRead? reader;

  /// `unavailable` / `error` / `no_plot_area` / `no_axis` / `no_levels` (أو جديد)
  final String? readerSkipped;
  final ChartTriadRead? triad;

  bool get isOk => status == 'ok' && isChart;

  bool get hasLevels => supportLevels.isNotEmpty || resistanceLevels.isNotEmpty;
}

// ── الأخطاء ────────────────────────────────────────────────

/// كل خطأ موثّق بـ docs/chart-analysis.md §3 + حالات الجهاز
enum ChartFailureKind {
  /// 429 `quota_exceeded`
  quota,

  /// 413 `image_too_large`
  tooLarge,

  /// 415 `unsupported_image`
  wrongType,

  /// 422 `image_too_small`
  tooSmall,

  /// 422 `image_too_many_pixels`
  tooManyPixels,

  /// 422 `invalid_image`
  invalidImage,

  /// 422 `not_a_chart` (انحسب)
  notChart,

  /// 422 `blocked` / `empty_answer` / `invalid_answer` / `could_not_analyse` (انحسب)
  couldNotAnalyse,

  /// 503 `busy` / `model_busy` / `model_unavailable` / `timeout` (+ Retry-After)
  busy,

  /// 503 `not_configured`
  unavailable,

  /// 429 بلا رمز (حد الطلبات بالدقيقة)
  rateLimited,

  /// الطلب طوّل على الجهاز
  timeout,

  /// Y2: انقطع الطلب بعد ما انبعت (مهلة 150 ث أو الاتصال وقع): الخادم ممكن
  /// يكون خلّص وحفظ النتيجة → "This is taking longer than expected" + "Check
  /// result" (نفس البايتات، بلا حساب إذا خلّص)
  takingLong,

  /// ما في اتصال: ما انبعت شي
  offline,
  generic,
}

final class ChartAnalysisFailure implements Exception {
  const ChartAnalysisFailure(this.kind, {this.resetAt, this.retryAfter});

  final ChartFailureKind kind;

  /// [ChartFailureKind.quota]: إيمتى بترجع الحصة (من `Retry-After`)
  final DateTime? resetAt;

  /// [ChartFailureKind.busy] / [ChartFailureKind.rateLimited]
  final Duration? retryAfter;

  @override
  String toString() => 'ChartAnalysisFailure(${kind.name})';
}
