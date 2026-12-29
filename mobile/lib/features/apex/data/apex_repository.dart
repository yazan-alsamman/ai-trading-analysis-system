import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/network/api_client.dart';
import '../../../core/network/api_providers.dart';
import '../models/apex_models.dart';

// ═══════════════════════════════════════════════════════════
// GOLD APEX v5.06 — Mobile Repository (aligned with /api/v1/apex/*)
// ═══════════════════════════════════════════════════════════

abstract interface class ApexRepository {
  Future<ApexOverview> overview();
  Future<List<ApexSetup>> openSetups({String? symbol});
  Future<List<ApexSetup>> closedSetups({String? symbol, int limit = 25});
  Future<ApexRadar> radar({String symbol = 'XAUUSD'});
  Future<ApexWhatIfResult> whatIf({required String symbol, required double hypotheticalClose});
  Future<ApexTraderProfile> getTraderProfile();
  Future<ApexTraderProfile> updateTraderProfile(ApexTraderProfile profile);
  Future<ApexRiskPreview> riskPreview({
    required String symbol,
    required String direction,
    required double entryPrice,
    required double slPrice,
    String pillar = 'P03_Round50_AI',
    double? accountSize,
    double? riskPct,
  });
  Future<BacktestAuditResult> auditBacktest(String backtestId);
  Future<StrategyFromTextResult> buildStrategyFromText({
    required String prompt,
    String? name,
    bool save = false,
  });
  Future<List<ApexChatSuggestion>> chatSuggestions({String language = 'ar', String symbol = 'XAUUSD'});
}

final class ApiApexRepository implements ApexRepository {
  ApiApexRepository(this._client);

  final ApiClient _client;

  static List<ApexSetup> _decodeSetups(Object? raw) {
    final items = raw is Map ? raw['items'] : raw;
    if (items is! List) return const [];
    return [for (final item in items) ApexSetup.fromJson(item)];
  }

  @override
  Future<ApexOverview> overview() => _client.get('/apex/overview', decode: ApexOverview.fromJson);

  @override
  Future<List<ApexSetup>> openSetups({String? symbol}) => _client.get(
        '/apex/setups/open',
        query: symbol == null ? null : {'symbol': symbol},
        decode: _decodeSetups,
      );

  @override
  Future<List<ApexSetup>> closedSetups({String? symbol, int limit = 25}) => _client.get(
        '/apex/setups/closed',
        query: {
          if (symbol != null) 'symbol': symbol,
          'limit': limit,
        },
        decode: _decodeSetups,
      );

  @override
  Future<ApexRadar> radar({String symbol = 'XAUUSD'}) => _client.get(
        '/apex/radar',
        query: {'symbol': symbol},
        decode: ApexRadar.fromJson,
      );

  @override
  Future<ApexWhatIfResult> whatIf({required String symbol, required double hypotheticalClose}) => _client.post(
        '/apex/what-if',
        body: {'symbol': symbol, 'hypothetical_close': hypotheticalClose},
        decode: ApexWhatIfResult.fromJson,
      );

  @override
  Future<ApexTraderProfile> getTraderProfile() => _client.get(
        '/apex/trader-profile',
        decode: ApexTraderProfile.fromJson,
      );

  @override
  Future<ApexTraderProfile> updateTraderProfile(ApexTraderProfile profile) => _client.put(
        '/apex/trader-profile',
        body: profile.toUpdateJson(),
        decode: ApexTraderProfile.fromJson,
      );

  @override
  Future<ApexRiskPreview> riskPreview({
    required String symbol,
    required String direction,
    required double entryPrice,
    required double slPrice,
    String pillar = 'P03_Round50_AI',
    double? accountSize,
    double? riskPct,
  }) =>
      _client.post(
        '/apex/risk-preview',
        body: {
          'symbol': symbol,
          'pillar': pillar,
          'direction': direction.toLowerCase(),
          'entry_price': entryPrice,
          'sl_price': slPrice,
          if (accountSize != null) 'account_size': accountSize,
          if (riskPct != null) 'risk_pct': riskPct,
        },
        decode: ApexRiskPreview.fromJson,
      );

  @override
  Future<BacktestAuditResult> auditBacktest(String backtestId) => _client.post(
        '/backtests/${Uri.encodeComponent(backtestId)}/audit',
        decode: BacktestAuditResult.fromJson,
      );

  @override
  Future<StrategyFromTextResult> buildStrategyFromText({
    required String prompt,
    String? name,
    bool save = false,
  }) =>
      _client.post(
        '/custom-strategies/from-text',
        body: {
          'prompt': prompt,
          if (name != null && name.trim().isNotEmpty) 'name': name.trim(),
          'save': save,
        },
        decode: StrategyFromTextResult.fromJson,
      );

  @override
  Future<List<ApexChatSuggestion>> chatSuggestions({String language = 'ar', String symbol = 'XAUUSD'}) => _client.get(
        '/ai/chat/suggestions',
        query: {'language': language, 'symbol': symbol},
        decode: (raw) {
          final items = raw is Map ? raw['suggestions'] : raw;
          if (items is! List) return const [];
          return [for (final item in items) ApexChatSuggestion.fromJson(item)];
        },
      );
}

final apexRepositoryProvider = Provider<ApexRepository>((ref) => ApiApexRepository(ref.watch(apiClientProvider)));
