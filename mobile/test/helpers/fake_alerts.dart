import 'package:trading_app/core/data/json.dart';
import 'package:trading_app/features/alerts/data/alerts_repository.dart';
import 'package:trading_app/features/alerts/models/price_alert.dart';

/// G1: مستودع تنبيهات **للاختبارات بس** (كان `InMemoryAlertsRepository` بالتطبيق
/// للأزواج المحاكاة). بالذاكرة، نفس شكل الـ JSON حتى طبقة الـ DTO تنفحص؛ الحذف
/// بيرجع بـ restore (التنفيذ الحقيقي [ApiAlertsRepository] بيأجّل الحذف).
class FakeAlertsRepository implements AlertsRepository {
  FakeAlertsRepository({DateTime Function()? clock, List<Map<String, Object?>>? rows})
      : _clock = clock ?? DateTime.now,
        _rows = rows ?? [];

  final DateTime Function() _clock;
  final List<Map<String, Object?>> _rows;
  var _nextId = 1;

  List<Map<String, Object?>> get rows => _rows;

  @override
  bool restorable(String id) => true;

  /// بعد كل تغيير (اختبار بيقدر يعمل override)
  Future<void> persist() async {}

  int _index(String id) => _rows.indexWhere((r) => r['id'] == id);

  PriceAlert? _at(int i) => i < 0 ? null : PriceAlertDto(Json(_rows[i])).toDomain();

  Future<PriceAlert> _put(int i, PriceAlert alert) async {
    _rows[i] = PriceAlertDto.toJson(alert);
    await persist();
    return alert;
  }

  String _newId() {
    String id;
    do {
      id = 'alert-${_clock().microsecondsSinceEpoch.toRadixString(36)}-${_nextId++}';
    } while (_index(id) >= 0);
    return id;
  }

  @override
  Future<List<PriceAlert>> list() async => mapValid(_rows, (r) => PriceAlertDto(Json(r)).toDomain());

  @override
  Future<PriceAlert> create(AlertDraft draft) async {
    if (draft.note != null && draft.note!.length > 200) {
      throw ArgumentError.value(draft.note, 'note', 'max 200 characters');
    }
    final body = PriceAlertDto.createBody(draft);
    final alert = PriceAlert(
      id: _newId(),
      symbol: draft.symbol,
      condition: draft.condition,
      value: (body['value']! as num).toDouble(),
      status: AlertStatus.active,
      note: body['note'] as String?,
      createdAt: _clock().toUtc(),
      expiresAt: draft.expiresAt?.toUtc(),
      armed: draft.armed,
    );
    _rows.insert(0, PriceAlertDto.toJson(alert));
    await persist();
    return alert;
  }

  @override
  Future<PriceAlert> setActive(String id, {required bool active}) async {
    final i = _index(id);
    final saved = _at(i);
    if (saved == null) throw StateError('alert $id not found');
    final next = saved.moveTo(active ? AlertStatus.active : AlertStatus.paused);
    if (next == null) return saved;
    return _put(i, next);
  }

  @override
  Future<PriceAlert?> delete(String id) async {
    final i = _index(id);
    if (i < 0) return null;
    final saved = _at(i);
    _rows.removeAt(i);
    await persist();
    return saved;
  }

  @override
  Future<PriceAlert> restore(PriceAlert alert) async {
    if (_index(alert.id) >= 0) return alert;
    _rows.add(PriceAlertDto.toJson(alert));
    _rows.sort((a, b) => '${b['created_at']}'.compareTo('${a['created_at']}'));
    await persist();
    return alert;
  }
}
