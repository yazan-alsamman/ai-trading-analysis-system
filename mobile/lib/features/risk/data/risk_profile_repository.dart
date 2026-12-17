import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/data/json.dart';
import '../../../core/network/api_client.dart';
import '../../../core/network/api_exception.dart';
import '../../../core/network/api_providers.dart';
import '../models/risk_profile.dart';

// R9: `GET / PUT /me/risk-profile` (docs/risk-management.md "Profiles"). ما في
// PATCH ولا DELETE بالعقد: ما في "مسح"؛ الحفظ = PUT بالحساب + القواعد كاملة.

abstract interface class RiskProfileRepository {
  /// الخادم بينشئه بأول قراءة (ما في 404)
  Future<RiskProfile> read();

  /// 422 = [ApiException.fieldErrors] (آخر جزء من `loc`)
  Future<RiskProfile> save(Map<String, Object?> body);
}

final class ApiRiskProfileRepository implements RiskProfileRepository {
  const ApiRiskProfileRepository(this._client);

  final ApiClient _client;

  static const String path = '/me/risk-profile';

  static RiskProfile _decode(Object? raw) =>
      RiskProfile.fromJson(Json.from(raw)) ??
      (throw const ApiException(ApiErrorKind.server, message: 'Risk profile not readable'));

  @override
  Future<RiskProfile> read() => _client.get(path, decode: _decode);

  @override
  Future<RiskProfile> save(Map<String, Object?> body) => _client.put(path, body: body, decode: _decode);
}

final riskProfileRepositoryProvider = Provider<RiskProfileRepository>(
  (ref) => ApiRiskProfileRepository(ref.watch(apiClientProvider)),
);
