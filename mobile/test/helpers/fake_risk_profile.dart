// R9: an in-memory `/me/risk-profile` (the server's shapes, docs/risk-management.md).
// Never the network. Default = the profile the server creates on first read
// (balanced, 10,000 USDT, leverage 100) = "not set" in the app.

import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:trading_app/core/data/json.dart';
import 'package:trading_app/core/network/api_exception.dart';
import 'package:trading_app/features/risk/data/risk_profile_repository.dart';
import 'package:trading_app/features/risk/data/risk_schema_repository.dart';
import 'package:trading_app/features/risk/models/position_size.dart';
import 'package:trading_app/features/risk/models/risk_profile.dart';
import 'package:trading_app/features/risk/models/risk_templates.dart';

/// The normalised `balanced` config (as `trading_backtest.validate_risk_config` returns it)
Map<String, Object?> balancedConfig({double riskPct = 1, double? daily, double? drawdown}) => {
      'stop': {'type': 'atr', 'length': 14, 'multiplier': 2.0},
      'trailing': null,
      'take_profit': {
        'type': 'r_multiple',
        'levels': [
          {'r': 1.0, 'close_pct': 50.0},
          {'r': 2.0, 'close_pct': 50.0},
        ],
      },
      'sizing': {'mode': 'risk', 'risk_pct': riskPct, 'max_position_pct': 100.0, 'min_notional': 10.0},
      'guards': {
        'max_daily_loss_pct': daily,
        'max_drawdown_pct': drawdown,
        'cooldown_bars': 0,
        'max_consecutive_losses': null,
      },
      'fee_bps': 10.0,
    };

/// `RiskProfileRead`
Map<String, Object?> riskProfileJson({
  double accountSize = 10000,
  String currency = 'USDT',
  double leverage = 100,
  String? template = 'balanced',
  Map<String, Object?>? config,
  String updatedAt = '2026-12-13T09:00:00Z',
  String? aiError,
}) {
  final cfg = config ?? balancedConfig();
  final sizing = cfg['sizing'] as Map?;
  final guards = cfg['guards'] as Map?;
  return {
    'account_size': accountSize,
    'quote_currency': currency,
    'leverage': leverage,
    'config': cfg,
    'template': template,
    'updated_at': updatedAt,
    'ai_risk': aiError != null
        ? {'error': aiError}
        : {
            'balance': accountSize,
            'currency': currency,
            'leverage': leverage,
            'risk_per_trade_pct': sizing?['mode'] == 'risk' ? sizing!['risk_pct'] : 1.0,
            'daily_loss_limit_pct': guards?['max_daily_loss_pct'] ?? 3.0,
            'max_drawdown_pct': guards?['max_drawdown_pct'] ?? 10.0,
            'sources': {
              'balance': 'profile',
              'currency': 'profile',
              'leverage': 'profile',
              'risk_per_trade_pct': 'config',
              'daily_loss_limit_pct': guards?['max_daily_loss_pct'] == null ? 'default' : 'config',
              'max_drawdown_pct': guards?['max_drawdown_pct'] == null ? 'default' : 'config',
            },
            'warnings': const <String>[],
          },
  };
}

/// A profile saved in the app (USD, 1 %, 3 % a day, 10 % drawdown)
Map<String, Object?> setRiskProfileJson({
  double accountSize = 10000,
  double riskPct = 1,
  double daily = 3,
  double drawdown = 10,
  double leverage = 100,
  String updatedAt = '2026-12-13T10:00:00Z',
}) =>
    riskProfileJson(
      accountSize: accountSize,
      currency: 'USD',
      leverage: leverage,
      template: null,
      config: balancedConfig(riskPct: riskPct, daily: daily, drawdown: drawdown),
      updatedAt: updatedAt,
    );

/// FxPro XAU/USD specs (docs/instruments.md: 100 oz, tick 0.01, lots 0.01 / 0.01 / 100, cost 0.25)
const ContractSpec kTestGoldSpec = ContractSpec(
  contractSize: 100,
  lotStep: 0.01,
  tickSize: 0.01,
  minLot: 0.01,
  maxLot: 100,
  quoteCurrency: 'USD',
  costPerUnit: 0.25,
);

/// The fake server `testScope` uses (a new "not set" one per scope)
final testRiskServerProvider = Provider<FakeRiskProfileServer>((ref) => FakeRiskProfileServer());

/// A test's own server through `testScope(overrides: [riskServerOverride(server)])`
Override riskServerOverride(FakeRiskProfileServer server) => testRiskServerProvider.overrideWithValue(server);

/// In-memory server: GET returns [profile]; PUT stores the body (or fails once with [nextSaveError]).
class FakeRiskProfileServer implements RiskProfileRepository {
  FakeRiskProfileServer({Map<String, Object?>? profile}) : profile = profile ?? riskProfileJson();

  Map<String, Object?> profile;
  int reads = 0;
  final List<Map<String, Object?>> writes = [];
  ApiException? readError;
  ApiException? nextSaveError;

  @override
  Future<RiskProfile> read() async {
    reads++;
    if (readError case final e?) throw e;
    return RiskProfile.fromJson(Json(profile))!;
  }

  @override
  Future<RiskProfile> save(Map<String, Object?> body) async {
    writes.add(body);
    if (nextSaveError case final e?) {
      nextSaveError = null;
      throw e;
    }
    // MOBILE-16: `{template}` = قواعد القالب كاملة (الخادم بيحفظ اسمه)
    final template = body['template'] as String?;
    final config = template != null
        ? Map<String, Object?>.from(riskTemplatesJson()['templates']![template]!)
        : body['config'] as Map<String, Object?>;
    final guards = config['guards'] as Map?;
    profile = riskProfileJson(
      accountSize: (body['account_size'] as num).toDouble(),
      currency: body['quote_currency'] as String,
      leverage: (body['leverage'] as num).toDouble(),
      template: template,
      config: {
        ...config,
        'guards': {...?guards},
      },
      updatedAt: '2026-12-13T11:${(writes.length).toString().padLeft(2, '0')}:00Z',
    );
    return RiskProfile.fromJson(Json(profile))!;
  }
}

// ── MOBILE-16: `GET /risk/schema` ───────────────────────────────

/// The normalised templates (`trading_backtest.TEMPLATES` through `validate_risk_config`)
Map<String, Map<String, Map<String, Object?>>> riskTemplatesJson() => {
      'templates': {
        'aggressive': {
          ...balancedConfig(riskPct: 2),
          'stop': {'type': 'atr', 'length': 14, 'multiplier': 1.5},
          'trailing': {'type': 'atr', 'length': 14, 'multiplier': 3.0},
          'take_profit': null,
        },
        'conservative': {
          ...balancedConfig(riskPct: 0.5, drawdown: 10),
          'take_profit': {
            'type': 'r_multiple',
            'levels': [
              {'r': 2.0, 'close_pct': 100.0},
            ],
          },
        },
        'balanced': balancedConfig(),
      },
    };

Map<String, Object?> riskSchemaJson() => {
      'json_schema': const {'type': 'object'},
      ...riskTemplatesJson(),
      'default_template': 'balanced',
    };

/// The fake `testScope` uses
final testRiskSchemaServerProvider = Provider<FakeRiskSchemaServer>((ref) => FakeRiskSchemaServer());

Override riskSchemaOverride(FakeRiskSchemaServer server) => testRiskSchemaServerProvider.overrideWithValue(server);

class FakeRiskSchemaServer implements RiskSchemaRepository {
  FakeRiskSchemaServer({Map<String, Object?>? schema}) : schema = schema ?? riskSchemaJson();

  Map<String, Object?> schema;
  int reads = 0;
  ApiException? error;

  @override
  Future<RiskTemplates> templates() async {
    reads++;
    if (error case final e?) throw e;
    return RiskTemplates.fromJson(Json(schema))!;
  }
}
