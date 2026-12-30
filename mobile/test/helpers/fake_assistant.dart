import 'dart:async';
import 'dart:typed_data';

import 'package:dio/dio.dart' show CancelToken;
import 'package:flutter/widgets.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:trading_app/core/network/api_exception.dart';
import 'package:trading_app/features/assistant/data/assistant_repository.dart';
import 'package:trading_app/features/assistant/data/chart_analysis_dto.dart';
import 'package:trading_app/features/assistant/data/chart_analysis_repository.dart';
import 'package:trading_app/features/assistant/data/chart_image_picker.dart';
import 'package:trading_app/features/assistant/models/assistant_models.dart';
import 'package:trading_app/features/assistant/models/chart_analysis.dart';
import 'package:trading_app/features/assistant/models/usage_quota.dart';

import 'package:trading_app/core/data/json.dart';

import 'test_app.dart';

// ═══════════════════════════════════════════════════════════
// R7b: خوادم وهمية للشات وتحليل الصور (بالذاكرة، ولا مرة الشبكة) + picker
// وهمي + أجسام JSON على شكل openapi.
// ═══════════════════════════════════════════════════════════

/// 00:00 UTC بعد [kTestNow] (وقت رجوع الحصة اليومية)
DateTime nextUtcMidnight(DateTime now) => DateTime.utc(now.year, now.month, now.day + 1);

/// PNG صغير صالح (أول 8 بايتات = توقيع PNG)
Uint8List pngBytes([int length = 64]) =>
    Uint8List.fromList([0x89, 0x50, 0x4E, 0x47, 0x0D, 0x0A, 0x1A, 0x0A, ...List.filled(length - 8, 1)]);

Uint8List jpegBytes([int length = 64]) => Uint8List.fromList([0xFF, 0xD8, 0xFF, ...List.filled(length - 3, 2)]);

Uint8List webpBytes([int length = 64]) =>
    Uint8List.fromList([...'RIFF'.codeUnits, 0, 0, 0, 0, ...'WEBP'.codeUnits, ...List.filled(length - 12, 3)]);

/// GIF (مش مقبول عالخادم)
Uint8List gifBytes([int length = 64]) => Uint8List.fromList([...'GIF89a'.codeUnits, ...List.filled(length - 6, 4)]);

/// `UsageQuota` JSON
Map<String, Object?> quotaJson({int limit = 5, int used = 2, int? remaining, DateTime? resetsAt, DateTime? now}) => {
      'limit': limit,
      'used': used,
      'remaining': remaining ?? (limit - used),
      'resets_at': (resetsAt ?? nextUtcMidnight(now ?? DateTime.utc(2026, 10, 21, 14, 5))).toUtc().toIso8601String(),
    };

/// `ChartAnalysisRead` كامل (status ok). [result] بيغلب حقول `result`؛ مفتاح
/// قيمته null بينشال (حقل ناقص).
Map<String, Object?> chartAnalysisJson({
  String id = 'ca-1',
  DateTime? createdAt,
  String status = 'ok',
  bool cached = false,
  Map<String, Object?> result = const {},
  bool withReader = true,
  String sha256 = 'abc',
  String language = 'en',
}) {
  final base = <String, Object?>{
    'is_chart': true,
    'symbol_guess': 'XAUUSD',
    'timeframe_guess': '15m',
    'trend': 'up',
    'trend_strength': 0.7,
    'patterns': [
      {'name': 'Ascending triangle', 'confidence': 0.65, 'description': 'Higher lows into flat resistance.'},
    ],
    'support_levels': [2650.5, 2640.0],
    'resistance_levels': [2680.25],
    'indicators_seen': [
      {'name': 'RSI', 'reading': '58, rising'},
    ],
    'idea': {
      'action': 'buy',
      'confidence': 0.62,
      'entry': 2662.4,
      'entry_low': 2660.0,
      'entry_high': 2664.0,
      'stop_loss': 2648.0,
      'take_profit': 2690.0,
      'risk_reward': 1.9,
    },
    'summary': 'Price holds above support and presses resistance.',
    'reasoning': ['Higher lows since the open.', 'RSI above 50.'],
    'warnings': ['News at 15:30 can move gold.'],
    'disclaimer': 'Educational analysis, not financial advice.',
    'levels_source': 'engine',
    'engine': {
      'instrument_id': 'gold',
      'symbol': 'XAU/USD',
      'source': 'fxpro',
      'timeframe': '15m',
      'bars': 300,
      'as_of': '2026-10-21T14:00:00Z',
      'alignment': 'matched',
    },
    if (withReader) 'reader': {'version': 'r1', 'candles': 84, 'last_close': 2661.8},
    if (!withReader) 'reader_skipped': 'no_axis',
  };
  final merged = {...base, ...result}..removeWhere((_, v) => v == null);
  return {
    'id': id,
    'created_at': (createdAt ?? DateTime.utc(2026, 10, 21, 14)).toIso8601String(),
    'status': status,
    'language': language,
    'symbol_hint': null,
    'timeframe_hint': null,
    'model': 'test-model',
    'prompt_version': 'v1',
    'image': {'sha256': sha256, 'bytes': 64, 'width': 800, 'height': 600, 'mime': 'image/png'},
    'result': merged,
    'error': null,
    'usage': null,
    'cached': cached,
  };
}

/// نتيجة جاهزة (نفس [chartAnalysisJson])
ChartAnalysisResult chartResult({
  String id = 'ca-1',
  bool cached = false,
  Map<String, Object?> result = const {},
  bool withReader = true,
}) =>
    chartAnalysisFromJson(Json.from(chartAnalysisJson(id: id, cached: cached, result: result, withReader: withReader)))!;

/// جواب الشات (`AIChatResponse`)
Map<String, Object?> chatReplyJson({
  String reply = 'Gold is up 0.4% today.',
  Map<String, Object?>? quota,
  String? disclaimer = 'Not financial advice.',
}) =>
    {
      'reply': reply,
      'language': 'en',
      'model': 'test-model',
      'usage': {'input_tokens': 10, 'output_tokens': 20},
      if (quota != null) 'quota': quota,
      if (disclaimer != null) 'disclaimer': disclaimer,
    };

/// خطأ API بشكل `{detail: {code, message}}` بعد التحويل (متل ApiClient)
ApiException apiError(int status, String? code, {Duration? retryAfter, DateTime? resetAt}) => ApiException(
      switch (status) {
        404 => ApiErrorKind.notFound,
        422 || 400 => ApiErrorKind.validation,
        429 => ApiErrorKind.rateLimited,
        _ => ApiErrorKind.server,
      },
      statusCode: status,
      code: code,
      retryAfter: retryAfter,
      resetAt: resetAt,
    );

/// خادم الشات بالذاكرة: الأسئلة يلي وصلت، الحصة، والرد الجاي (أو خطأ / بوابة)
final class FakeAssistantRepository implements AssistantRepository {
  FakeAssistantRepository({
    this.quotaValue,
    this.reply = 'Gold is up 0.4% today.',
    this.withQuota = true,
    this.disclaimer = 'Not financial advice.',
  });

  /// null = الجواب بلا `disclaimer` (الشاشة بتعرض NotAdviceNotice)
  String? disclaimer;

  /// null = `GET /ai/chat/quota` فشل (ما في سطر حصة)
  UsageQuota? quotaValue;
  String reply;

  /// الجواب فيه `quota`؟
  bool withQuota;

  /// الطلب الجاي بيفشل بهاد (وبعدين بيرجع طبيعي)
  Object? nextError;

  /// الطلب بيستنى هالبوابة (مؤشّر الكتابة / Stop)
  Completer<void>? gate;

  final List<({List<ChatTurn> turns, String language, String? instrumentId})> asked = [];
  int quotaCalls = 0;

  @override
  Future<UsageQuota> quota() async {
    quotaCalls++;
    final q = quotaValue;
    if (q == null) throw const ApiException(ApiErrorKind.network);
    return q;
  }

  @override
  Future<ChatAnswer> ask({required List<ChatTurn> turns, required String language, String? instrumentId}) async {
    asked.add((turns: turns, language: language, instrumentId: instrumentId));
    if (gate case final g?) await g.future;
    if (nextError case final e?) {
      nextError = null;
      throw chatFailureFrom(e);
    }
    final q = quotaValue;
    UsageQuota? next;
    if (q != null) {
      final used = q.used + 1;
      next = UsageQuota(limit: q.limit, used: used, remaining: (q.limit - used).clamp(0, q.limit), resetsAt: q.resetsAt);
      quotaValue = next;
    }
    return ChatAnswer(reply: reply, disclaimer: disclaimer, quota: withQuota ? next : null);
  }
}

/// خادم تحليل الصور بالذاكرة
final class FakeChartAnalysisRepository implements ChartAnalysisRepository {
  FakeChartAnalysisRepository({this.quotaValue, ChartAnalysisResult? result}) : result = result ?? chartResult();

  UsageQuota? quotaValue;
  ChartAnalysisResult result;
  Object? nextError;
  Completer<void>? gate;

  /// `GET /{id}` (بعد ما الجلسة نسيت)
  final Map<String, ChartAnalysisResult> stored = {};
  Object? byIdError;

  final List<({ChartImageUpload image, String language})> uploads = [];
  int quotaCalls = 0;

  @override
  Future<UsageQuota> quota() async {
    quotaCalls++;
    final q = quotaValue;
    if (q == null) throw const ApiException(ApiErrorKind.network);
    return q;
  }

  /// `DELETE /{id}`: المعرّفات يلي انحذفت؛ [deleteError] مش null = بيفشل
  final List<String> deleted = [];
  Object? deleteError;

  @override
  Future<void> delete(String id) async {
    if (deleteError case final error?) throw error;
    deleted.add(id);
    stored.remove(id);
  }

  /// Y2: `GET /analysis/chart-image` (الأحدث أول)؛ null = السجل بيفشل
  List<ChartAnalysisResult>? history = const [];
  int historyCalls = 0;

  /// آخر [CancelToken] وصل (Cancel بيقطعه)
  CancelToken? lastCancelToken;

  @override
  Future<ChartAnalysisResult> analyze(ChartImageUpload image, {required String language, CancelToken? cancelToken}) async {
    uploads.add((image: image, language: language));
    lastCancelToken = cancelToken;
    if (gate case final g?) await g.future;
    if (cancelToken?.isCancelled ?? false) {
      throw chartFailureFrom(const ApiException(ApiErrorKind.unknown, message: 'cancelled'));
    }
    if (nextError case final e?) {
      nextError = null;
      throw chartFailureFrom(e);
    }
    final q = quotaValue;
    if (q != null && !result.cached) {
      final used = q.used + 1;
      quotaValue = UsageQuota(limit: q.limit, used: used, remaining: (q.limit - used).clamp(0, q.limit), resetsAt: q.resetsAt);
    }
    stored[result.id] = result;
    return result;
  }

  @override
  Future<ChartAnalysisResult?> byId(String id) async {
    if (byIdError case final e?) throw chartFailureFrom(e);
    return stored[id];
  }

  @override
  Future<ChartAnalysisResult?> recentFor({
    required String sha256,
    required String language,
    required DateTime since,
  }) async {
    historyCalls++;
    final items = history;
    if (items == null) return null;
    return matchRecent(items, sha256: sha256, language: language, since: since);
  }
}

/// picker وهمي: الاختيار الجاي ([next])، الافتراضي PNG صغير
final class FakeChartImagePicker extends ChartImagePicker {
  FakeChartImagePicker([ChartPick? next]) : next = next ?? ChartPicked('/tmp/picked/chart.png', pngBytes());

  ChartPick next;
  int calls = 0;

  @override
  Future<ChartPick> pick(ChartImageSource source) async {
    calls++;
    return next;
  }
}

/// overrides الشات والتحليل والـ picker (testScope عنده افتراضيين بلا حصة)
List<Override> assistantOverrides({
  FakeAssistantRepository? chat,
  FakeChartAnalysisRepository? chart,
  FakeChartImagePicker? picker,
}) =>
    [
      if (chat != null) assistantRepositoryProvider.overrideWithValue(chat),
      if (chart != null) chartAnalysisRepositoryProvider.overrideWithValue(chart),
      if (picker != null) chartImagePickerProvider.overrideWithValue(picker),
    ];

/// ProviderContainer بنفس إعداد testScope (تخزين وهمي، اتصال، ساعة) + [overrides]،
/// والـ ViewModel والحصص عم ينسمعوا (متل الشاشة)
Future<ProviderContainer> vmContainer(List<Override> overrides, {String locale = 'en'}) async {
  TestWidgetsFlutterBinding.ensureInitialized();
  final scope = await testScope(const SizedBox(), locale: locale, overrides: overrides);
  final c = ProviderContainer(overrides: scope.overrides);
  addTearDown(c.dispose);
  return c;
}
