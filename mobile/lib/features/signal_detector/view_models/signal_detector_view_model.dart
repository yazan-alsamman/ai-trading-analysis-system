import 'package:flutter/foundation.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/data/clock.dart';
import '../../../core/data/uuid.dart';
import '../../../core/database/user_cache_guard.dart';
import '../../assistant/view_models/chart_quota_view_model.dart';
import '../data/signal_detector_repository.dart';
import '../models/signal_check.dart';

/// حالة شاشة الفحص + آخر الفحوص (بالذاكرة بس، لكل حساب، بتروح لما التطبيق يتسكّر)
@immutable
final class SignalDetectorState {
  const SignalDetectorState({this.checking = false, this.failure, this.recent = const []});

  final bool checking;
  final SignalCheckFailure? failure;

  /// الأحدث أول، [SignalDetectorViewModel.maxRecent] بالأكتر
  final List<SignalCheckEntry> recent;

  SignalCheckEntry? byId(String id) {
    for (final e in recent) {
      if (e.id == id) return e;
    }
    return null;
  }
}

class SignalDetectorViewModel extends Notifier<SignalDetectorState> {
  /// كم فحص منحتفظ فيه بالجلسة
  static const int maxRecent = 5;

  /// طول سطر المعاينة بقائمة الفحوص
  static const int previewChars = 60;

  /// كل build جديد (تبديل حساب) بيلغي الطلبات القديمة
  int _generation = 0;

  @override
  SignalDetectorState build() {
    ref.watch(cacheOwnerProvider);
    _generation++;
    return const SignalDetectorState();
  }

  /// النص كما رح ينبعت (بلا فراغات بالأطراف)
  static String prepared(String text) => text.trim();

  /// النص صالح للإرسال؟ (1–800 حرف بعد القص) - نفس شرط الخادم
  static bool canSend(String text) {
    final t = prepared(text);
    return t.isNotEmpty && t.length <= ApiSignalDetectorRepository.maxChars;
  }

  static String previewOf(String text) {
    final line = prepared(text).split('\n').firstWhere((l) => l.trim().isNotEmpty, orElse: () => '').trim();
    return line.length <= previewChars ? line : '${line.substring(0, previewChars)}…';
  }

  /// بيفحص [text]؛ نجح = معرّف الفحص (لشاشة النتيجة)، فشل = null و[SignalDetectorState.failure]
  Future<String?> check(String text) async {
    if (state.checking || !canSend(text)) return null;
    final generation = _generation;
    final message = prepared(text);
    state = SignalDetectorState(checking: true, recent: state.recent);
    try {
      final result = await ref.read(signalDetectorRepositoryProvider).check(message);
      if (generation != _generation) return null;
      final entry = SignalCheckEntry(
        id: uuidV4(),
        at: ref.read(clockProvider).valueOrNull ?? DateTime.now().toUtc(),
        preview: previewOf(message),
        result: result,
      );
      state = SignalDetectorState(recent: [entry, ...state.recent].take(maxRecent).toList());
      return entry.id;
    } on SignalCheckFailure catch (failure) {
      if (generation != _generation) return null;
      state = SignalDetectorState(failure: failure, recent: state.recent);
      return null;
    } finally {
      // كل فحص بالنموذج بياخد وحدة من حصة المساعد: قراءة جديدة من الخادم
      if (generation == _generation) ref.read(chatQuotaProvider.notifier).refresh();
    }
  }

  /// النص تغيّر: الخطأ القديم ما عاد إله معنى
  void clearFailure() {
    if (state.failure != null) state = SignalDetectorState(checking: state.checking, recent: state.recent);
  }
}

final signalDetectorViewModelProvider =
    NotifierProvider<SignalDetectorViewModel, SignalDetectorState>(SignalDetectorViewModel.new);
