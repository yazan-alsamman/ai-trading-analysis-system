
import '../../../core/database/user_cache_guard.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/data/json.dart';
import '../../markets/data/instrument_resolver.dart';
import '../models/price_alert.dart';
import 'api_alerts_repository.dart';
import '../../../core/network/api_providers.dart';

/// `PriceAlertRead` (backend/app/schemas/price_alerts.py) → domain.
///
/// H4a بيقترح حقول جديدة: `status` (active | paused | triggered | expired)،
/// `expires_at`، `triggered_price`، `armed`. بدون `status` (الشكل الحالي
/// بالـ backend) الحالة بتنحسب من `is_active` و `last_triggered_at`.
final class PriceAlertDto {
  const PriceAlertDto(this.json);

  final Json json;

  PriceAlert? toDomain() {
    final id = json.string('id');
    final symbol = json.object('instrument')?.string('symbol')?.trim().toUpperCase();
    final condition = AlertCondition.fromApi(json.string('condition'));
    final value = json.number('value');
    final createdAt = json.dateTime('created_at');
    if (id == null || symbol == null || condition == null || value == null || value <= 0 || createdAt == null) {
      return null;
    }
    final triggeredAt = json.dateTime('last_triggered_at');
    final rawStatus = json.string('status');
    final status = rawStatus == null
        ? (json.boolean('is_active') ?? true)
            ? AlertStatus.active
            : triggeredAt != null
                ? AlertStatus.triggered
                : AlertStatus.paused
        : AlertStatus.fromApi(rawStatus);
    // حالة مش معروفة → التنبيه بينرمى (ما منخمّن)
    if (status == null) return null;
    final price = json.number('triggered_price');
    return PriceAlert(
      id: id,
      symbol: symbol,
      condition: condition,
      value: value,
      status: status,
      note: json.string('note'),
      createdAt: createdAt,
      expiresAt: json.dateTime('expires_at'),
      lastTriggeredAt: triggeredAt,
      triggeredPrice: price != null && price > 0 ? price : null,
      armed: json.boolean('armed') ?? true,
    );
  }

  /// نفس شكل `PriceAlertRead` (+ حقول H4a) - للتخزين المحلي وللـ restore
  static Map<String, Object?> toJson(PriceAlert a) => {
        'id': a.id,
        'instrument': {'id': null, 'symbol': a.symbol},
        'condition': a.condition.apiValue,
        'value': a.value,
        'repeat': 'once',
        'note': a.note,
        'is_active': a.isActive,
        'status': a.status.apiValue,
        'expires_at': a.expiresAt?.toUtc().toIso8601String(),
        'last_triggered_at': a.lastTriggeredAt?.toUtc().toIso8601String(),
        'triggered_price': a.triggeredPrice,
        'armed': a.armed,
        'created_at': a.createdAt.toUtc().toIso8601String(),
      };

  /// جسم `PriceAlertCreate` (+ `expires_at` المقترح). دايمًا `repeat: once`:
  /// بعد ما يشتغل بيروح عالسجل، و"Set again" بينشئ واحد جديد.
  static Map<String, Object?> createBody(AlertDraft draft, {String? instrumentId}) => {
        'instrument_id': instrumentId,
        'condition': draft.condition.apiValue,
        'value': draft.value,
        'repeat': 'once',
        if (draft.note case final note? when note.trim().isNotEmpty) 'note': note.trim(),
        if (draft.expiresAt case final at?) 'expires_at': at.toUtc().toIso8601String(),
      };
}

/// مصدر التنبيهات: الخادم ([ApiAlertsRepository]، `/me/price-alerts`). G1: ما
/// عاد في تنبيهات محلية (كانت للأزواج المحاكاة بس).
abstract interface class AlertsRepository {
  /// الحذف بيرجع بـ [restore]؟ false = حذف مأجّل بالـ ViewModel لحد ما تتسكّر
  /// الـ snackbar (DeferredCommits). الخادم: true (Undo = إنشاء من جديد).
  bool restorable(String id);

  /// `GET /me/price-alerts` (+ `/history` للي اشتغلت/انتهت)
  Future<List<PriceAlert>> list();

  /// `POST /me/price-alerts` (`PriceAlertCreate` + `expires_at`)
  Future<PriceAlert> create(AlertDraft draft);

  /// `PATCH /me/price-alerts/{id}` (`is_active`). إيقاف/استئناف بس بين
  /// Active و Paused؛ بأي حالة تانية بيرجّع النسخة المحفوظة بدون تغيير.
  Future<PriceAlert> setActive(String id, {required bool active});

  /// `DELETE /me/price-alerts/{id}` (204، بلا جسم). بيرجّع آخر نسخة انقرت من
  /// الخادم (حتى Undo يعرف حالتها الحقيقية)، null = ما انقرت.
  Future<PriceAlert?> delete(String id);

  /// يرجّع تنبيه انحذف (Undo) بنفس بياناته وحالته. الخادم ما عندو restore
  /// route: `POST /me/price-alerts` بنفس الحقول (+ `PATCH` إذا موقوف).
  /// [AlertNotRecreatable] لما ما بيرجع متل ما كان (اشتغل / انتهى).
  Future<PriceAlert> restore(PriceAlert alert);
}

/// Undo لتنبيه اشتغل أو انتهت مدته: إنشاؤه من جديد ما بيرجّعه متل ما كان
final class AlertNotRecreatable implements Exception {
  const AlertNotRecreatable();
}

/// ساعة التنبيهات (الانتهاء والإنشاء). الاختبارات بتثبّتها.
final alertsClockProvider = Provider<DateTime Function()>((ref) => DateTime.now);

/// R6a / G1: التنبيهات على الخادم دايمًا. الـ UUID من حلّ الأدوات بس، ولا مرة
/// مكتوب. نسخة جديدة لكل حساب (H5d).
final alertsRepositoryProvider = Provider<AlertsRepository>(createAlertsRepository);

AlertsRepository createAlertsRepository(Ref ref) {
  ref.watch(cacheOwnerProvider);
  return ApiAlertsRepository(
    ref.watch(apiClientProvider),
    instrumentId: (symbol) async => (await ref.read(resolvedInstrumentsProvider.future))[symbol.trim().toUpperCase()]?.id,
    clock: ref.watch(alertsClockProvider),
  );
}
