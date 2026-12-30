import '../../../core/data/json.dart';
import '../../../core/network/api_client.dart';
import '../../../core/network/api_exception.dart';
import '../models/price_alert.dart';
import 'alerts_repository.dart';

// ═══════════════════════════════════════════════════════════
// R6a: تنبيهات الأسعار على الخادم - للأدوات الحقيقية بس (XAU/USD اليوم)
// (docs/api/openapi.json + docs/price-alerts.md)
// ═══════════════════════════════════════════════════════════
//
//   GET    /me/price-alerts?limit=&offset=     → Page[PriceAlertRead]، الأحدث أول
//   POST   /me/price-alerts                    → 201 PriceAlertCreated (400 = الحد، 422، 404 أداة)
//   PATCH  /me/price-alerts/{id} {is_active}   → PriceAlertRead (التفعيل بيفحص الحد من جديد)
//   DELETE /me/price-alerts/{id}               → 204
//   GET    /me/price-alerts/history?limit=     → Page[PriceAlertTrigger] (السعر يلي اشتغل عليه)
// الخادم بيفحص الأسعار (شموع 1m مسكّرة) وبينهي المدة وبيعمل إشعار `price_alert`؛
// التطبيق ما بيشغّل ولا بينهي تنبيه خادم أبدًا. الحد: trader 20 نشط. ما في
// restore route: الحذف بينبعت فورًا، والـ Undo بيعمل التنبيه من جديد
// (`POST` بنفس الحقول + `PATCH is_active=false` إذا كان موقوف). يلي اشتغل أو
// انتهى ما بيرجع ([alertRecreatable]).


/// `PriceAlertRead` / `PriceAlertCreated` → domain ([PriceAlert.remote] = true).
///
/// الحالة من حقول الخادم: `is_active` → Active؛ مطفي:
/// - `repeat: once` واشتغل (`trigger_count` > 0) → Triggered (سعره من `/history`)؛
/// - `expires_at` مرق → Expired؛
/// - غير هيك → Paused (المستخدم وقّفه).
/// عنصر ناقص / شرط مش معروف → بينرمى.
PriceAlert? remoteAlertFromJson(Json json, {required DateTime now, Map<String, double> triggerPrices = const {}}) {
  final id = json.string('id')?.trim();
  final symbol = json.object('instrument')?.string('symbol')?.trim().toUpperCase();
  final condition = AlertCondition.fromApi(json.string('condition'));
  final value = json.number('value');
  final createdAt = json.dateTime('created_at');
  if (id == null || id.isEmpty || symbol == null || symbol.isEmpty || condition == null) return null;
  if (value == null || value <= 0 || createdAt == null) return null;
  final active = json.boolean('is_active') ?? false;
  final expiresAt = json.dateTime('expires_at');
  final triggeredAt = json.dateTime('last_triggered_at');
  final fired = (json.integer('trigger_count') ?? 0) > 0 || triggeredAt != null;
  final repeatsEvery = json.string('repeat') == 'every';
  final expired = expiresAt != null && !now.isBefore(expiresAt);
  final status = active
      ? AlertStatus.active
      : (!repeatsEvery && fired)
          ? AlertStatus.triggered
          : expired
              ? AlertStatus.expired
              : AlertStatus.paused;
  final note = json.string('note')?.trim();
  return PriceAlert(
    id: id,
    symbol: symbol,
    condition: condition,
    value: value,
    status: status,
    createdAt: createdAt,
    note: note == null || note.isEmpty ? null : note,
    expiresAt: expiresAt,
    lastTriggeredAt: triggeredAt,
    triggeredPrice: status == AlertStatus.triggered ? triggerPrices[id] : null,
    remote: true,
    windowMinutes: condition == AlertCondition.changePct ? json.integer('window_minutes') : null,
    cooldownMinutes: repeatsEvery ? json.integer('cooldown_minutes') : null,
  );
}

/// `Page[PriceAlertTrigger]` → alert_id → آخر سعر اشتغل عليه (الأحدث أول)
Map<String, double> latestTriggerPrices(Object? raw) {
  final result = <String, double>{};
  for (final item in Json.from(raw)?.objects('items') ?? const <Json>[]) {
    final alertId = item.string('alert_id');
    final price = item.number('price');
    if (alertId == null || price == null || price <= 0) continue;
    result.putIfAbsent(alertId, () => price);
  }
  return result;
}

class ApiAlertsRepository implements AlertsRepository {
  ApiAlertsRepository(
    this._client, {
    required Future<String?> Function(String symbol) instrumentId,
    DateTime Function()? clock,
    this.pageSize = 100,
    this.maxPages = 5,
  })  : _instrumentId = instrumentId,
        _clock = clock ?? DateTime.now;

  final ApiClient _client;
  final Future<String?> Function(String symbol) _instrumentId;
  final DateTime Function() _clock;
  final int pageSize;
  final int maxPages;

  /// آخر سعر اشتغل عليه كل تنبيه (من `/history`) - بيضل مع الـ PATCH
  Map<String, double> _triggerPrices = const {};

  /// آخر نسخة قريناها (الحذف بيرجّعها)
  final Map<String, PriceAlert> _known = {};

  DateTime get _now => _clock().toUtc();

  PriceAlert _decode(Object? raw) {
    final json = Json.from(raw);
    final alert = json == null ? null : remoteAlertFromJson(json, now: _now, triggerPrices: _triggerPrices);
    if (alert == null) throw const FormatException('Not a price alert');
    _known[alert.id] = alert;
    return alert;
  }

  /// الحذف فوري: الـ Undo بيعمل التنبيه من جديد ([restore])
  @override
  bool restorable(String id) => true;

  /// كل الصفحات (الحد 20 نشط للـ trader، بس المطفية كمان بترجع) + السجل
  @override
  Future<List<PriceAlert>> list() async {
    final history = _client
        .get<Map<String, double>>('/me/price-alerts/history', query: {'limit': 100}, decode: latestTriggerPrices)
        .then<Map<String, double>>((v) => v, onError: (Object _) => const <String, double>{});
    final rows = <Json>[];
    var offset = 0;
    for (var page = 0; page < maxPages; page++) {
      final (items, total) = await _client.get<(List<Json>, int?)>(
        '/me/price-alerts',
        query: {'limit': pageSize, 'offset': offset},
        decode: (raw) {
          final json = Json.from(raw);
          if (json == null || json.raw['items'] is! List) throw const FormatException('Not a page');
          return (json.objects('items'), json.integer('total'));
        },
      );
      rows.addAll(items);
      offset += items.length;
      if (items.isEmpty || total == null || offset >= total) break;
    }
    _triggerPrices = await history;
    final now = _now;
    final alerts = mapValid(rows, (r) => remoteAlertFromJson(r, now: now, triggerPrices: _triggerPrices));
    _known
      ..clear()
      ..addEntries(alerts.map((a) => MapEntry(a.id, a)));
    return alerts;
  }

  /// `repeat: once` دايمًا (بعد ما يشتغل بيروح عالسجل؛ "Set again" = واحد جديد)
  @override
  Future<PriceAlert> create(AlertDraft draft) async {
    final id = await _instrumentId(draft.symbol);
    if (id == null) throw StateError('${draft.symbol} is not a real instrument');
    return _client.post('/me/price-alerts', body: PriceAlertDto.createBody(draft, instrumentId: id), decode: _decode);
  }

  @override
  Future<PriceAlert> setActive(String id, {required bool active}) => _client.patch(
        '/me/price-alerts/${Uri.encodeComponent(id)}',
        body: {'is_active': active},
        decode: _decode,
      );

  /// 404 = انحذف أصلًا (جهاز تاني): نفس النتيجة
  @override
  Future<PriceAlert?> delete(String id) async {
    try {
      await _client.delete<void>('/me/price-alerts/${Uri.encodeComponent(id)}', decode: (_) {});
    } on ApiException catch (e) {
      if (e.kind != ApiErrorKind.notFound) rethrow;
    }
    return _known.remove(id);
  }

  /// Undo: ما في restore route، فـ `POST /me/price-alerts` بنفس الحقول (الشرط،
  /// القيمة، النافذة، التكرار، الملاحظة، الانتهاء)، وبعدها `PATCH is_active=false`
  /// إذا كان موقوف. المعرّف ووقت الإنشاء بيكونوا جداد (من الخادم). [AlertNotRecreatable]
  /// = اشتغل أو انتهى (ما بينعمل شي).
  @override
  Future<PriceAlert> restore(PriceAlert alert) async {
    if (!alertRecreatable(alert, _now)) throw const AlertNotRecreatable();
    final id = await _instrumentId(alert.symbol);
    if (id == null) throw StateError('${alert.symbol} is not a real instrument');
    final body = {
      ...PriceAlertDto.createBody(
        AlertDraft(
          symbol: alert.symbol,
          condition: alert.condition,
          value: alert.value,
          note: alert.note,
          expiresAt: alert.expiresAt,
        ),
        instrumentId: id,
      ),
      if (alert.condition == AlertCondition.changePct && alert.windowMinutes != null)
        'window_minutes': alert.windowMinutes,
      if (alert.cooldownMinutes != null) ...{'repeat': 'every', 'cooldown_minutes': alert.cooldownMinutes},
    };
    final created = await _client.post('/me/price-alerts', body: body, decode: _decode);
    if (alert.status != AlertStatus.paused) return created;
    return setActive(created.id, active: false);
  }
}
