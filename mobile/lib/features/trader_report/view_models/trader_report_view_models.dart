import 'dart:async';

import 'package:dio/dio.dart';
import 'package:flutter/foundation.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/database/database_providers.dart';
import '../../../core/database/user_cache_guard.dart';
import '../data/report_file.dart';
import '../data/saved_reports_repository.dart';
import '../data/trader_report_repository.dart';
import '../data/trader_reports_database.dart';
import '../models/trader_report_failure.dart';

// ═══════════════════════════════════════════════════════════
// قائمة "صفقاتي"
// ═══════════════════════════════════════════════════════════

/// تقارير الحساب الداخل، الأحدث أول
final savedReportsProvider = AsyncNotifierProvider.autoDispose<SavedReportsViewModel, List<SavedReportSummary>>(
  SavedReportsViewModel.new,
);

class SavedReportsViewModel extends AutoDisposeAsyncNotifier<List<SavedReportSummary>> {
  String get _owner => ref.read(cacheOwnerProvider);

  @override
  Future<List<SavedReportSummary>> build() {
    final owner = ref.watch(cacheOwnerProvider);
    if (owner.isEmpty) return Future.value(const []);
    return ref.watch(savedReportsRepositoryProvider).list(owner);
  }

  /// بيشيله من القائمة فورًا وبيمسحه؛ بيرجّع السطر لـ [restore] (Undo)
  Future<SavedTraderReportRow?> delete(String id) async {
    final current = state.valueOrNull ?? const [];
    state = AsyncData([
      for (final r in current)
        if (r.id != id) r
    ]);
    final row = await ref.read(savedReportsRepositoryProvider).delete(_owner, id);
    return row;
  }

  Future<void> restore(SavedTraderReportRow row) async {
    await ref.read(savedReportsRepositoryProvider).restore(_owner, row);
    ref.invalidateSelf();
  }
}

/// تقرير محفوظ واحد (null = مش موجود)
final savedReportProvider = FutureProvider.autoDispose.family<SavedReport?, String>((ref, id) {
  final owner = ref.watch(cacheOwnerProvider);
  if (owner.isEmpty) return Future.value();
  return ref.watch(savedReportsRepositoryProvider).get(owner, id);
});

// ═══════════════════════════════════════════════════════════
// التحليل: رفع → تحليل → حفظ
// ═══════════════════════════════════════════════════════════

/// الملف المختار ينتظر شاشة التحليل (بالذاكرة بس؛ بينمسح لما يخلص التحليل)
final pendingReportUploadProvider = StateProvider<ReportUpload?>((ref) => null);

sealed class AnalysisState {
  const AnalysisState();
}

/// ما في ملف (فُتحت الشاشة بلا اختيار)
final class AnalysisIdle extends AnalysisState {
  const AnalysisIdle();
}

final class AnalysisUploading extends AnalysisState {
  const AnalysisUploading();
}

final class AnalysisRunning extends AnalysisState {
  const AnalysisRunning();
}

/// انحفظ التقرير ([savedId])
final class AnalysisDone extends AnalysisState {
  const AnalysisDone(this.savedId);

  final String savedId;
}

final class AnalysisFailed extends AnalysisState {
  const AnalysisFailed(this.failure);

  final TraderReportFailure failure;
}

/// خطأ بالحفظ عالجهاز (التحليل نجح)
final class AnalysisSaveFailed extends AnalysisState {
  const AnalysisSaveFailed();
}

final traderAnalysisProvider = NotifierProvider.autoDispose<TraderAnalysisViewModel, AnalysisState>(
  TraderAnalysisViewModel.new,
);

/// كل [start] = جيل جديد + CancelToken جديد؛ جواب جيل أقدم أو بعد التسكير بينرمى.
/// البايتات بتنمسح من الذاكرة أول ما ينحفظ التقرير أو تتسكّر الشاشة.
class TraderAnalysisViewModel extends AutoDisposeNotifier<AnalysisState> {
  ReportUpload? _upload;
  CancelToken? _cancel;
  int _generation = 0;
  bool _disposed = false;

  @override
  AnalysisState build() {
    _disposed = false;
    ref.onDispose(() {
      _disposed = true;
      _cancel?.cancel();
      _upload = null;
    });
    return const AnalysisIdle();
  }

  /// بياخد الملف من [pendingReportUploadProvider] وبيبلّش
  void startPending() {
    final upload = ref.read(pendingReportUploadProvider);
    ref.read(pendingReportUploadProvider.notifier).state = null;
    if (upload == null) return;
    _upload = upload;
    unawaited(_run());
  }

  /// "حاول مجددًا" بنفس الملف (بعد فشل)
  void retry() {
    if (_upload == null || state is AnalysisUploading || state is AnalysisRunning) return;
    unawaited(_run());
  }

  /// Cancel: الطلب بينقطع، ولا شي بينحفظ
  void cancel() {
    _generation++;
    _cancel?.cancel();
    _upload = null;
  }

  @visibleForTesting
  bool get holdsBytes => _upload != null;

  Future<void> _run() async {
    final upload = _upload;
    if (upload == null) return;
    final generation = ++_generation;
    _cancel?.cancel();
    final cancel = _cancel = CancelToken();
    bool current() => !_disposed && generation == _generation;
    state = const AnalysisUploading();
    try {
      final report = await ref.read(traderReportRepositoryProvider).evaluate(
        upload.bytes,
        upload.fileName,
        cancel,
        onUploaded: () {
          if (current() && state is AnalysisUploading) state = const AnalysisRunning();
        },
      );
      if (!current()) return;
      // الأصل ما بينحفظ: البايتات بتروح من الذاكرة هلق
      _upload = null;
      final owner = ref.read(cacheOwnerProvider);
      try {
        final saved = await ref.read(savedReportsRepositoryProvider).save(owner, report);
        if (!current()) return;
        state = AnalysisDone(saved.id);
      } catch (_) {
        if (current()) state = const AnalysisSaveFailed();
      }
    } on TraderReportFailure catch (failure) {
      if (!current() || failure.kind == TraderFailureKind.cancelled) return;
      state = AnalysisFailed(failure);
    } catch (error) {
      if (!current()) return;
      state = AnalysisFailed(traderFailureFrom(error));
    }
  }
}
