import 'dart:async';

import 'package:dio/dio.dart' show CancelToken;
import 'package:flutter/foundation.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/data/network_status.dart';
import '../../../core/data/sha256.dart';
import '../../../core/database/user_cache_guard.dart';
import '../../../core/platform/single_pick.dart';
import '../../../providers/locale_provider.dart';
import '../../markets/data/instrument_resolver.dart';
import '../data/assistant_repository.dart';
import '../data/chart_analysis_dto.dart';
import '../data/chart_analysis_repository.dart';
import '../data/chart_image_picker.dart';
import '../models/assistant_models.dart';
import '../models/chart_analysis.dart';
import '../../markets/models/instrument_catalog.dart';
import 'chart_quota_view_model.dart';

/// Y2: بعد هالمدة من الانتظار بينضاف "Still analysing, this can take up to 2 minutes"
const Duration kChartSlowAfter = Duration(seconds: 20);

/// Y2: "Check result" بيدوّر بالسجل على تحليلات من وقت المحاولة ناقص هالهامش
/// (ساعة الخادم وساعة الجهاز مش دايمًا متطابقين؛ البصمة هي الأساس)
const Duration kChartCheckSkew = Duration(minutes: 2);

/// حالة تحليل الصورة المختارة
enum ChartStatus {
  idle,
  analyzing,

  /// فشل ([AssistantState.chartFailure] بيقول ليش) - Try again
  failed,
}

@immutable
final class AssistantState {
  const AssistantState({
    this.messages = const [],
    this.contextSymbol = defaultSymbol,
    this.replying = false,
    this.draft,
    this.chartStatus = ChartStatus.idle,
    this.chartFailure,
    this.chartSlow = false,
  });

  /// السياق الافتراضي: الذهب (الأداة الحقيقية، ونفس افتراض الخادم)
  static const String defaultSymbol = kGoldSymbol;

  /// الأقدم أول
  final List<ChatMessage> messages;

  /// null = بلا أداة (أسئلة عامة)
  final String? contextSymbol;

  /// سؤال عم يستنّى جواب (واحد بس بنفس الوقت)
  final bool replying;

  /// صورة الشارت المختارة (المعاينة)، null = ما في
  final ChartDraft? draft;
  final ChartStatus chartStatus;
  final ChartAnalysisFailure? chartFailure;

  /// Y2: التحليل صار أطول من [kChartSlowAfter] → "Still analysing, this can
  /// take up to 2 minutes" (الـ Cancel بيضل)
  final bool chartSlow;

  bool get analyzing => chartStatus == ChartStatus.analyzing;

  AssistantState copyWith({
    List<ChatMessage>? messages,
    String? Function()? contextSymbol,
    bool? replying,
    ChartDraft? Function()? draft,
    ChartStatus? chartStatus,
    ChartAnalysisFailure? Function()? chartFailure,
    bool? chartSlow,
  }) =>
      AssistantState(
        messages: messages ?? this.messages,
        contextSymbol: contextSymbol == null ? this.contextSymbol : contextSymbol(),
        replying: replying ?? this.replying,
        draft: draft == null ? this.draft : draft(),
        chartStatus: chartStatus ?? this.chartStatus,
        chartFailure: chartFailure == null ? this.chartFailure : chartFailure(),
        chartSlow: chartSlow ?? this.chartSlow,
      );
}

/// ViewModel المساعد (R7b، حقيقي دايمًا). المحادثة بتعيش طول جلسة التطبيق بس
/// ولكل حساب (الخادم ما بيحفظ شي وما في endpoint للمحادثات السابقة).
///
/// - الشات: سؤال واحد بنفس الوقت؛ المحادثة كلها (آخر 20 دور ناجح) بتنبعت
///   مع كل سؤال. فشل = السؤال بيضل مع السبب و"Try again" (بيبعته من جديد
///   بآخر المحادثة). "Stop" = الجواب المتأخر ما بيوصل (عدّاد أجيال).
/// - تحليل الصورة: اختيار → معاينة (الحجم + سبب الرفض قبل الإرسال) → Send →
///   كرت مختصر بالمحادثة + شاشة النتيجة. ضغطتين = طلب واحد؛ Cancel بيتجاهل
///   النتيجة المتأخرة (الطلب بينحسب بالخادم إذا وصل). ولا مرة بينبعت للشات.
class AssistantViewModel extends Notifier<AssistantState> {
  var _generation = 0;
  var _chartGeneration = 0;
  var _seq = 0;
  /// FINAL-PICKER: اختيار واحد بنفس الوقت، وما بيعلق لو المنتقي ضاع
  final _pick = SinglePick();

  /// Y2: مؤقّت "Still analysing" + قطع طلب التحليل + وقت / بايتات المحاولة
  /// (لـ "Check result")
  Timer? _slowTimer;
  CancelToken? _chartCancel;
  DateTime? _attemptStart;
  Uint8List? _attemptBytes;

  @override
  AssistantState build() {
    // المحادثة لكل حساب: حساب تاني / خروج = محادثة فاضية
    ref.watch(cacheOwnerProvider);
    ref.onDispose(() {
      _slowTimer?.cancel();
      _chartCancel?.cancel();
      _pick.dispose();
    });
    return const AssistantState();
  }

  String _id() => 'm${++_seq}';

  String get _language => ref.read(localeProvider).languageCode == 'ar' ? 'ar' : 'en';

  void setContext(String? symbol) {
    if (symbol == state.contextSymbol) return;
    state = state.copyWith(contextSymbol: () => symbol);
  }

  // ── الشات ────────────────────────────────────────────────

  Future<void> send(String text) async {
    final trimmed = text.trim();
    if (trimmed.isEmpty || state.replying) return;
    final message = UserText(id: _id(), createdAt: DateTime.now(), text: trimmed);
    state = state.copyWith(messages: [...state.messages, message], replying: true);
    await _ask(message);
  }

  /// "Try again" على سؤال فشل: بيشيله وبيبعته من جديد بآخر المحادثة
  Future<void> retry(String messageId) async {
    if (state.replying) return;
    final failed = state.messages.whereType<UserText>().where((m) => m.id == messageId).firstOrNull;
    if (failed == null || failed.status != ChatSendStatus.failed) return;
    state = state.copyWith(messages: [for (final m in state.messages) if (m.id != messageId) m]);
    await send(failed.text);
  }

  /// "Stop": الجواب الجاري ما بيوصل؛ السؤال بيضل مع "Try again"
  void stop() {
    if (!state.replying) return;
    _generation++;
    state = state.copyWith(
      replying: false,
      messages: [
        for (final m in state.messages)
          if (m is UserText && m.status == ChatSendStatus.sending)
            m.withStatus(ChatSendStatus.failed, failure: const ChatFailure(ChatFailureKind.stopped))
          else
            m,
      ],
    );
  }

  /// محادثة جديدة - بيرجّع القديمة (لزر Undo). تحليل جاري بينلغى؛ الصورة
  /// المختارة بتضل بالمعاينة.
  List<ChatMessage> clear() {
    final previous = state.messages;
    _generation++;
    cancelChart();
    state = state.copyWith(messages: const [], replying: false);
    return previous;
  }

  /// R7b2: آخر الـ snackbar تبع "New conversation": بتنمسح الرسائل يلي كانت
  /// وقت الضغط ([ids]) وأجوبتها. إذا المستخدم بلّش شي جديد بعدها (سؤال أو صورة)
  /// = بيضل من أول هالشي الجديد؛ ما في شي جديد = محادثة فاضية ([clear]: الجواب
  /// أو التحليل الجاري بينلغى). الحصة ما بتتغيّر.
  void clearMessages(Set<String> ids) {
    final messages = state.messages;
    final start = messages.indexWhere((m) => !ids.contains(m.id) && (m is UserText || m is UserImage));
    if (start < 0) {
      clear();
    } else {
      state = state.copyWith(messages: messages.sublist(start));
    }
  }

  /// "حذف" على كرت نتيجة تحليل: `DELETE` بالخادم، وبعدين الكرت (والصورة يلي
  /// قبله) بيروحوا من المحادثة. الفشل بيوصل للمنادي والكرت بيضل.
  Future<void> deleteChartAnalysis(String messageId) async {
    final message = state.messages.whereType<ChartResultMessage>().where((m) => m.id == messageId).firstOrNull;
    if (message == null) return;
    await ref.read(chartAnalysisRepositoryProvider).delete(message.result.id);
    final messages = state.messages;
    final index = messages.indexWhere((m) => m.id == messageId);
    if (index < 0) return;
    final drop = {messageId, if (index > 0 && messages[index - 1] is UserImage) messages[index - 1].id};
    state = state.copyWith(messages: [for (final m in messages) if (!drop.contains(m.id)) m]);
  }

  void restore(List<ChatMessage> messages) {
    if (state.messages.isNotEmpty || state.replying) return;
    state = state.copyWith(messages: messages);
  }

  /// الأدوار يلي بتنبعت: الأسئلة يلي انجاوبت وأجوبتها (بالترتيب) + [question].
  /// الصور والتحليلات والأسئلة الفاشلة ما بتنبعت.
  @visibleForTesting
  static List<ChatTurn> turnsFor(List<ChatMessage> history, String question) => [
        for (final m in history)
          if (m is UserText && m.status == ChatSendStatus.sent)
            ChatTurn.user(m.text)
          else if (m is AssistantReply)
            ChatTurn.assistant(m.text),
        ChatTurn.user(question),
      ];

  /// `instrument_id` للسياق: بس لأداة حقيقية بمعرّف الخادم، وإلا ولا شي
  Future<String?> _instrumentId(String? symbol) async {
    if (symbol == null) return null;
    try {
      final resolved = await ref.read(resolvedInstrumentsProvider.future);
      return resolved[symbol]?.id;
    } catch (_) {
      return null;
    }
  }

  void _replace(UserText message) => state = state.copyWith(
        messages: [for (final m in state.messages) m.id == message.id ? message : m],
      );

  Future<void> _ask(UserText message) async {
    final generation = ++_generation;
    final history = [for (final m in state.messages) if (m.id != message.id) m];
    final symbol = state.contextSymbol;
    try {
      final instrumentId = await _instrumentId(symbol);
      final answer = await ref.read(assistantRepositoryProvider).ask(
            turns: turnsFor(history, message.text),
            language: _language,
            instrumentId: instrumentId,
          );
      if (generation != _generation) return;
      state = state.copyWith(
        replying: false,
        messages: [
          for (final m in state.messages) m.id == message.id ? message.withStatus(ChatSendStatus.sent) : m,
          AssistantReply(
            id: _id(),
            createdAt: DateTime.now(),
            text: answer.reply,
            disclaimer: answer.disclaimer,
            symbol: symbol,
          ),
        ],
      );
      final quota = answer.quota;
      if (quota != null) {
        ref.read(chatQuotaProvider.notifier).set(quota);
      } else {
        ref.read(chatQuotaProvider.notifier).refresh();
      }
    } catch (error) {
      if (generation != _generation) return;
      final failure = chatFailureFrom(error);
      state = state.copyWith(replying: false);
      _replace(message.withStatus(ChatSendStatus.failed, failure: failure));
      if (failure.kind == ChatFailureKind.quota) ref.read(chatQuotaProvider.notifier).exhausted(failure.resetAt);
    }
  }

  // ── تحليل صورة الشارت ────────────────────────────────────

  /// اختيار صورة → معاينة (مع سبب الرفض إذا في، قبل أي إرسال).
  /// false = الاختيار فشل (الشاشة بتقول "ما انفتحت الصورة").
  Future<bool> pickChart(ChartImageSource source) async {
    if (state.analyzing || _pick.busy) return true;
    final ChartPick? pick;
    try {
      pick = await _pick.run(() => ref.read(chartImagePickerProvider).pick(source));
    } on PickerAlreadyActive {
      return false;
    }
    switch (pick) {
      // null = المنتقي ضاع بعد رجوع التطبيق (الحالة رجعت جاهزة)
      case null || ChartPickCancelled():
        return true;
      case ChartPickFailed():
        return false;
      case ChartPicked(:final path, :final bytes, :final sizeBytes):
        if (state.analyzing) return true;
        state = state.copyWith(
          draft: () => ChartDraft(
            path: path,
            bytes: bytes,
            sizeBytes: sizeBytes,
            problem: validateChartImage(sizeBytes: sizeBytes, bytes: bytes),
          ),
          chartStatus: ChartStatus.idle,
          chartFailure: () => null,
        );
        return true;
    }
  }

  /// شيل الصورة المختارة (وقطع تحليلها إذا شغّال)
  void removeChart() {
    if (state.draft == null) return;
    _stopChartRequest();
    state = state.copyWith(
      draft: () => null,
      chartStatus: ChartStatus.idle,
      chartFailure: () => null,
      chartSlow: false,
    );
  }

  /// إلغاء التحليل الجاري - الصورة بتضل بالمعاينة. Y2: الطلب بينقطع فعلًا؛
  /// قبل ما تنحفظ النتيجة المحاولة بترجع للحصة (سطر الحصة بيتحدّث بعدها).
  void cancelChart() {
    if (!state.analyzing) return;
    _stopChartRequest();
    state = state.copyWith(chartStatus: ChartStatus.idle, chartSlow: false);
  }

  /// النتيجة المتأخرة بتنتجاهل (عدّاد الأجيال) والطلب بينقطع
  void _stopChartRequest() {
    _chartGeneration++;
    _slowTimer?.cancel();
    _chartCancel?.cancel();
    _chartCancel = null;
  }

  /// Y2 "Check result" بعد "This is taking longer than expected": أولًا السجل
  /// (`GET /analysis/chart-image`: نفس البصمة واللغة من وقت المحاولة)، وإلا
  /// نفس البايتات من جديد (الخادم بيرجّع المحفوظ بلا حساب إذا خلّص). ولا مرة
  /// صورة جديدة.
  Future<void> checkChartResult() => analyzeChart(check: true);

  /// Send (و Try again): بس صورة نجحت بالفحص؛ بدون اتصال ما بينبعت شي.
  /// [check] = "Check result" (شوف [checkChartResult]).
  Future<void> analyzeChart({bool check = false}) async {
    final draft = state.draft;
    final bytes = draft?.bytes;
    final type = draft?.type;
    if (draft == null || draft.problem != null || bytes == null || type == null || state.analyzing) return;
    if (ref.read(networkStatusProvider) == NetworkStatus.offline) {
      state = state.copyWith(
        chartStatus: ChartStatus.failed,
        chartFailure: () => const ChartAnalysisFailure(ChartFailureKind.offline),
      );
      return;
    }
    final generation = ++_chartGeneration;
    // وقت المحاولة الأولى لهالصورة (الـ Check result بيدوّر من عنده)
    final attemptStart = check && _attemptBytes == bytes ? (_attemptStart ?? DateTime.now()) : DateTime.now();
    _attemptStart = attemptStart;
    _attemptBytes = bytes;
    state = state.copyWith(chartStatus: ChartStatus.analyzing, chartFailure: () => null, chartSlow: false);
    _slowTimer?.cancel();
    _slowTimer = Timer(kChartSlowAfter, () {
      if (generation == _chartGeneration && state.analyzing) state = state.copyWith(chartSlow: true);
    });
    final quota = ref.read(chartQuotaProvider.notifier);
    final repository = ref.read(chartAnalysisRepositoryProvider);
    final cancel = _chartCancel = CancelToken();
    try {
      ChartAnalysisResult? result;
      if (check) {
        result = await repository.recentFor(
          sha256: await sha256HexAsync(bytes),
          language: _language,
          since: attemptStart.subtract(kChartCheckSkew),
        );
        if (generation != _chartGeneration) return;
      }
      result ??= await repository.analyze(
        ChartImageUpload(bytes: bytes, fileName: draft.fileName, type: type),
        language: _language,
        cancelToken: cancel,
      );
      // الطلب انحسب (أو لا إذا `cached`) حتى لو انلغى هون: الخادم بيقول
      _refreshChartQuota();
      ref.read(chartResultsProvider.notifier).put(result);
      if (generation != _chartGeneration) return;
      _slowTimer?.cancel();
      final now = DateTime.now();
      state = state.copyWith(
        draft: () => null,
        chartStatus: ChartStatus.idle,
        chartSlow: false,
        messages: [
          ...state.messages,
          UserImage(id: _id(), createdAt: now, path: draft.path),
          ChartResultMessage(id: _id(), createdAt: now, result: result),
        ],
      );
    } catch (error) {
      var failure = chartFailureFrom(error);
      // Y2: الطلب انبعت وانقطع (مهلة أو الاتصال وقع): الخادم ممكن يكمّل ويحفظ
      if (failure.kind == ChartFailureKind.timeout || failure.kind == ChartFailureKind.offline) {
        failure = const ChartAnalysisFailure(ChartFailureKind.takingLong);
      }
      if (failure.kind == ChartFailureKind.quota) {
        quota.exhausted(failure.resetAt);
      } else {
        // كل نتيجة (حتى الإلغاء والانقطاع): الرقم من الخادم (not_chart و
        // could_not_analyse بينحسبوا؛ الإلغاء قبل الحفظ بيرجّع المحاولة)
        _refreshChartQuota();
      }
      if (generation != _chartGeneration) return;
      _slowTimer?.cancel();
      state = state.copyWith(chartStatus: ChartStatus.failed, chartFailure: () => failure, chartSlow: false);
    } finally {
      if (identical(_chartCancel, cancel)) _chartCancel = null;
    }
  }

  /// R7c3: ولا طلب بلا اتصال (الحصة بتنقرا لما يرجع الاتصال / الشاشة)
  void _refreshChartQuota() {
    if (ref.read(networkStatusProvider) == NetworkStatus.offline) return;
    ref.read(chartQuotaProvider.notifier).refresh();
  }
}

final assistantViewModelProvider = NotifierProvider<AssistantViewModel, AssistantState>(AssistantViewModel.new);
