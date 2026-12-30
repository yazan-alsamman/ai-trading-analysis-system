import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/data/json.dart';
import '../../../core/network/api_client.dart';
import '../../../core/network/api_exception.dart';
import '../../../core/network/api_providers.dart';
import '../models/risk_templates.dart';

// MOBILE-16: `GET /risk/schema` (docs/risk-management.md "Endpoints"): الـ JSON Schema
// للقواعد + القوالب المطبّعة (conservative, balanced, aggressive). التطبيق بيستعمل
// القوالب بس.

abstract interface class RiskSchemaRepository {
  Future<RiskTemplates> templates();
}

final class ApiRiskSchemaRepository implements RiskSchemaRepository {
  const ApiRiskSchemaRepository(this._client);

  final ApiClient _client;

  static const String path = '/risk/schema';

  static RiskTemplates _decode(Object? raw) =>
      RiskTemplates.fromJson(Json.from(raw)) ??
      (throw const ApiException(ApiErrorKind.server, message: 'Risk templates not readable'));

  @override
  Future<RiskTemplates> templates() => _client.get(path, decode: _decode);
}

final riskSchemaRepositoryProvider = Provider<RiskSchemaRepository>(
  (ref) => ApiRiskSchemaRepository(ref.watch(apiClientProvider)),
);
