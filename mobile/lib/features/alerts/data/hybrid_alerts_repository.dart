import '../../markets/data/instrument_resolver.dart';
import '../models/price_alert.dart';
import 'alerts_repository.dart';

// ═══════════════════════════════════════════════════════════
// R6a: تنبيهات هجينة لكل أداة (§6e D0 1، 10)
// ═══════════════════════════════════════════════════════════
//
// نفس الحلّ يلي الواجهة والسوق بيقروه (I1/R4 resolver):
// - أداة حقيقية (XAU/USD اليوم) → الخادم ([real]، `/me/price-alerts`)؛
// - أداة محاكاة → المحلي ([local]، "Simulated")، متل قبل.
// ما في خلط: كل تنبيه من مصدر واحد. تنبيهات محلية قديمة على أداة صارت حقيقية
// (انعملت لما كانت محاكاة) ما بتبيّن، وتنبيهات خادم على أداة مش حقيقية هلق
// (مثلًا من الويب على BTC) ما بتبيّن كمان. ولا UUID مكتوب بالكود.

class HybridAlertsRepository implements AlertsRepository {
  HybridAlertsRepository({required this.real, required this.local, required InstrumentResolver resolver})
      : _resolver = resolver;

  final AlertsRepository real;
  final AlertsRepository local;
  final InstrumentResolver _resolver;

  /// معرّفات تنبيهات الخادم (من آخر قراءة / إنشاء)
  final Set<String> _remoteIds = {};

  /// آخر قائمة خادم نجحت (الخادم فشل بعدين → هي، وإلا الخطأ)
  List<PriceAlert>? _lastRemote;

  Future<Set<String>> _realSymbols() async => {
        for (final r in await _resolver.resolve())
          if (r.isReal) r.symbol,
      };

  bool _isRemote(String id) => _remoteIds.contains(id);

  @override
  bool restorable(String id) => !_isRemote(id) && local.restorable(id);

  @override
  Future<List<PriceAlert>> list() async {
    final realSymbols = await _realSymbols();
    final locals = [
      for (final a in await local.list())
        if (!realSymbols.contains(a.symbol)) a,
    ];
    // ولا أداة حقيقية = ولا طلب
    if (realSymbols.isEmpty) return locals;
    List<PriceAlert> remote;
    try {
      remote = [
        for (final a in await real.list())
          if (realSymbols.contains(a.symbol)) a,
      ];
      _lastRemote = remote;
    } catch (_) {
      final last = _lastRemote;
      if (last == null) rethrow;
      remote = last;
    }
    _remoteIds
      ..clear()
      ..addAll(remote.map((a) => a.id));
    return [...remote, ...locals];
  }

  @override
  Future<PriceAlert> create(AlertDraft draft) async {
    if (!(await _realSymbols()).contains(draft.symbol)) return local.create(draft);
    final created = await real.create(draft);
    _remoteIds.add(created.id);
    return created;
  }

  @override
  Future<PriceAlert> setActive(String id, {required bool active}) =>
      _isRemote(id) ? real.setActive(id, active: active) : local.setActive(id, active: active);

  @override
  Future<PriceAlert?> delete(String id) async {
    if (!_isRemote(id)) return local.delete(id);
    final removed = await real.delete(id);
    _remoteIds.remove(id);
    _lastRemote = _lastRemote?.where((a) => a.id != id).toList();
    return removed;
  }

  /// تنبيه خادم ما بيرجع (ما في route): الحذف بيتأجّل بالـ ViewModel
  @override
  Future<PriceAlert> restore(PriceAlert alert) =>
      alert.remote ? throw UnsupportedError('The server has no restore route') : local.restore(alert);

  @override
  Future<PriceAlert?> applyPrice(String id, {required double price, required DateTime at}) async =>
      _isRemote(id) ? null : local.applyPrice(id, price: price, at: at);

  @override
  Future<List<PriceAlert>> expireDue(DateTime now) => local.expireDue(now);
}
