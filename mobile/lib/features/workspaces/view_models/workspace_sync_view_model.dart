import 'dart:async';

import 'package:flutter/foundation.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/database/user_cache_guard.dart';
import '../../../core/network/api_exception.dart';
import '../../markets/view_models/market_view_model.dart';
import '../data/workspaces_repository.dart';
import '../models/chart_setup.dart';
import '../models/workspace.dart';

// ═══════════════════════════════════════════════════════════
// MOBILE-WORKSPACES: مزامنة رسم الذهب على الـ Home مع مساحة العمل
// ═══════════════════════════════════════════════════════════
//
// - بالفتح: القائمة → الافتراضية → إعداد أول لوحة على الرسم ([readChartSetup]).
// - المستخدم غيّر الإطار / النوع / المؤشرات: بعد [kWorkspaceSaveDelay] بلا تغيير
//   تاني → `PUT` بنسخة من آخر state من الخادم فيها التغيير بس
//   ([applyChartChange])، فكل شي تاني بالمساحة بيرجع متل ما هو.
// - 409 (جهاز تاني غيّر): قراءة من جديد وإعادة نفس التغيير مرة وحدة؛ فشل تاني
//   = الاختيار المحلي بيضل وما منعرض شي.
// - ما في حساب / بلا اتصال / 503 / أي خطأ بالفتح: [WorkspaceSyncState.available]
//   = false والرسم بيشتغل متل قبل بالإعدادات المحلية (ولا رسالة).

/// المدة بعد آخر تغيير قبل الحفظ (docs: ~1 ث)
const Duration kWorkspaceSaveDelay = Duration(seconds: 1);

/// مدة الانتظار قبل الحفظ (الاختبارات بتقصّرها)
final workspaceSaveDelayProvider = Provider<Duration>((ref) => kWorkspaceSaveDelay);

@immutable
final class WorkspaceSyncState {
  const WorkspaceSyncState({this.workspaces = const [], this.activeId, this.activeName});

  /// مساحات المستخدم بترتيب التبويبات (فاضية = المزامنة مش شغّالة)
  final List<WorkspaceSummary> workspaces;
  final String? activeId;
  final String? activeName;

  bool get available => activeId != null && workspaces.isNotEmpty;

  @override
  bool operator ==(Object other) =>
      other is WorkspaceSyncState &&
      listEquals(other.workspaces, workspaces) &&
      other.activeId == activeId &&
      other.activeName == activeName;

  @override
  int get hashCode => Object.hash(Object.hashAll(workspaces), activeId, activeName);
}

/// لكل رمز (الذهب بس اليوم)
class WorkspaceSyncViewModel extends AutoDisposeFamilyNotifier<WorkspaceSyncState, String> {
  Workspace? _active;

  /// آخر إعداد للرسم منعرفه (طبّقناه أو انحفظ بالتغيير المعلّق)
  MarketViewState? _synced;
  ChartChange? _pending;
  Timer? _timer;
  bool _saving = false;
  int _generation = 0;
  bool _disposed = false;

  /// تطبيق إعداد المساحة على الرسم (مش تغيير من المستخدم)
  bool _applying = false;

  WorkspacesRepository get _repo => ref.read(workspacesRepositoryProvider);

  @override
  WorkspaceSyncState build(String symbol) {
    ref.onDispose(() {
      _disposed = true;
      _timer?.cancel();
    });
    final owner = ref.watch(cacheOwnerProvider);
    ref.listen<MarketViewState>(marketViewModelProvider(symbol), (_, next) => _onChartChanged(next));
    if (owner.isEmpty) return const WorkspaceSyncState();
    Future.microtask(() => _open());
    return const WorkspaceSyncState();
  }

  /// يفتح مساحة ([id] = null: الافتراضية) ويطبّقها على الرسم
  Future<void> _open([String? id]) async {
    final generation = ++_generation;
    try {
      final list = await _repo.list();
      if (_disposed || generation != _generation) return;
      if (list.isEmpty) return;
      final target = list.firstWhere(
        (w) => w.id == id,
        orElse: () => list.firstWhere((w) => w.isDefault, orElse: () => list.first),
      );
      final workspace = await _repo.get(target.id);
      if (_disposed || generation != _generation) return;
      _active = workspace;
      _pending = null;
      _timer?.cancel();
      final setup = readChartSetup(workspace.state);
      final market = ref.read(marketViewModelProvider(arg).notifier);
      _applying = true;
      try {
        market.applySetup(timeframe: setup.timeframe, chartType: setup.chartType, indicators: setup.indicators);
      } finally {
        _applying = false;
      }
      _synced = ref.read(marketViewModelProvider(arg));
      state = WorkspaceSyncState(workspaces: list, activeId: workspace.id, activeName: workspace.name);
    } on Object catch (e) {
      // بلا اتصال / 503 / ميزة مطفية / رد مش مفهوم: الرسم المحلي متل قبل، بهدوء
      if (e is! ApiException && e is! FormatException) rethrow;
    }
  }

  void _onChartChanged(MarketViewState next) {
    final before = _synced;
    if (_applying || _active == null || before == null) return;
    final change = ChartChange.between(before, next);
    _synced = next;
    if (change.isEmpty) return;
    _pending = (_pending ?? const ChartChange()).then(change);
    _timer?.cancel();
    _timer = Timer(ref.read(workspaceSaveDelayProvider), () => unawaited(_flush()));
  }

  /// يحفظ التغيير المعلّق (للاختبارات كمان: بلا انتظار المؤقّت)
  @visibleForTesting
  Future<void> flushNow() {
    _timer?.cancel();
    return _flush();
  }

  Future<void> _flush() async {
    final active = _active;
    final change = _pending;
    if (_disposed || _saving || active == null || change == null || change.isEmpty) return;
    _saving = true;
    _pending = null;
    final generation = _generation;
    try {
      final saved = await _save(active, change);
      if (_disposed || generation != _generation) return;
      if (saved != null) _active = saved;
    } finally {
      _saving = false;
    }
    // تغيير وصل وقت الحفظ → دوره
    if (!_disposed && _pending != null && (_timer == null || !_timer!.isActive)) {
      _timer = Timer(ref.read(workspaceSaveDelayProvider), () => unawaited(_flush()));
    }
  }

  /// PUT؛ 409 → قراءة + إعادة نفس التغيير مرة. null = ما انحفظ (المحلي بيضل)
  Future<Workspace?> _save(Workspace active, ChartChange change) async {
    try {
      return await _repo.put(active.id, state: applyChartChange(active.state, change), version: active.version);
    } on ApiException catch (e) {
      if (e.kind != ApiErrorKind.conflict) {
        // بلا اتصال / 5xx: التغيير بيرجع معلّق وبيروح مع التغيير الجاي
        if (e.isOffline || e.kind == ApiErrorKind.server || e.kind == ApiErrorKind.rateLimited) {
          _pending = change.then(_pending ?? const ChartChange());
        }
        return null;
      }
    }
    try {
      final fresh = await _repo.get(active.id);
      _active = fresh;
      return await _repo.put(fresh.id, state: applyChartChange(fresh.state, change), version: fresh.version);
    } on ApiException {
      return null;
    }
  }

  /// المستخدم اختار مساحة تانية: التغيير المعلّق بينحفظ بالحالية أول
  Future<void> select(String id) async {
    if (id == state.activeId) return;
    await flushNow();
    if (_disposed) return;
    await _open(id);
  }
}

final workspaceSyncProvider =
    NotifierProvider.autoDispose.family<WorkspaceSyncViewModel, WorkspaceSyncState, String>(WorkspaceSyncViewModel.new);
