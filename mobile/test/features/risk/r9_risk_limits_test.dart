// R9: حدود المخاطرة من الخادم (`GET / PUT /me/risk-profile`) بدل النسخة المحلية،
// مجموعة "Trading" بـ Profile، تقدير الحجم على AI setup (رقم الخادم أولًا، ونفس
// معادلته على الجهاز)، سطر الدعوة، الرجوع لنفس الـ setup بعد الحفظ، وقاعدة
// بلا اتصال (R7c3). خوادم بالذاكرة بس؛ ولا مرة الشبكة.

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:shared_preferences/shared_preferences.dart';

import 'package:trading_app/app/router/app_routes.dart';
import 'package:trading_app/core/data/app_lifecycle.dart';
import 'package:trading_app/core/data/json.dart';
import 'package:trading_app/core/data/network_status.dart';
import 'package:trading_app/core/database/user_cache_guard.dart';
import 'package:trading_app/core/network/api_exception.dart';
import 'package:trading_app/core/storage/preferences_provider.dart';
import 'package:trading_app/core/theme/theme_mode_provider.dart';
import 'package:trading_app/core/widgets/page_header.dart';
import 'package:trading_app/core/widgets/settings_group.dart';
import 'package:trading_app/features/markets/data/instrument_resolver.dart';
import 'package:trading_app/features/markets/data/market_dtos.dart';
import 'package:trading_app/features/markets/models/market_models.dart';
import 'package:trading_app/features/profile/views/profile_screen.dart';
import 'package:trading_app/features/risk/data/risk_profile_repository.dart';
import 'package:trading_app/features/risk/models/position_size.dart';
import 'package:trading_app/features/risk/models/risk_profile.dart';
import 'package:trading_app/features/risk/views/risk_limits_screen.dart';
import 'package:trading_app/features/signals/views/ai_setup_detail_screen.dart';
import 'package:trading_app/features/strategy_lab/models/strategy_lab_models.dart';

import '../../helpers/fake_ai_setups.dart';
import '../../helpers/fake_api.dart';
import '../../helpers/fake_risk_profile.dart';
import '../../helpers/test_app.dart';

const _id = 'xauusd-intraday-buy:1h:low:202610211400:2400.5';

Finder _eyebrow(String text) => find.text(text.toUpperCase());

RiskProfile _profile(Map<String, Object?> json) => RiskProfile.fromJson(Json(json))!;

Map<String, Object?> _armed({double? sl = 2396.0, String direction = 'buy'}) => aiNotificationJson(
      'n-$_id',
      aiSetupData(setupId: _id, validUntil: kTestNow.add(const Duration(hours: 2)), sl: sl, direction: direction),
    );

Map<String, Object?> _serverSize({
  double lots = 0.07,
  double risk = 33.25,
  bool feasible = true,
  List<String> warnings = const [],
  double balance = 10000,
  double pct = 1,
}) =>
    {
      'setup_id': _id,
      'lots': lots,
      'risk_amount': risk,
      'margin_required': 1680.35,
      'feasible': feasible,
      'warnings': warnings,
      'source': 'local',
      'computed_at': '2026-10-21T14:05:00Z',
      'inputs': {
        'balance': balance,
        'currency': 'USD',
        'leverage': 100,
        'risk_per_trade_pct': pct,
        'daily_loss_limit_pct': 3,
        'max_drawdown_pct': 10,
        'sources': const <String, String>{},
      },
      'taken': false,
    };

/// التطبيق بالواجهة / بالخلفية
final class _Active extends AppActiveNotifier {
  @override
  bool build() => true;

  void set(bool value) => state = value;
}

Future<FakeAiSetupsServer> _openSetup(
  WidgetTester tester, {
  required FakeRiskProfileServer risk,
  FakeAiSetupsServer? server,
  FakeConnectivitySource? net,
  String locale = 'en',
  String theme = 'light',
  double height = 3200,
}) async {
  usePhoneSize(tester, height: height);
  final s = server ?? FakeAiSetupsServer(notifications: [_armed()]);
  await tester.pumpWidget(await testScope(
    TestApp(initialRoute: AppRoutes.aiSetup(_id)),
    locale: locale,
    prefs: {themeModeStorageKey: theme},
    overrides: [
      ...aiSetupsOverrides(s, real: const {'XAU/USD': kTestGoldId}),
      riskServerOverride(risk),
      if (net != null) connectivityOverride(net),
    ],
  ));
  await tester.pumpAndSettle();
  return s;
}

Future<void> _openProfile(
  WidgetTester tester, {
  required FakeRiskProfileServer risk,
  FakeConnectivitySource? net,
  String locale = 'en',
  String theme = 'light',
  double height = 1600,
  List<Override> extra = const [],
}) async {
  usePhoneSize(tester, height: height);
  await tester.pumpWidget(await testScope(
    const TestApp(home: ProfileScreen()),
    locale: locale,
    prefs: {themeModeStorageKey: theme},
    overrides: [riskServerOverride(risk), if (net != null) connectivityOverride(net), ...extra],
  ));
  await tester.pumpAndSettle();
}

Future<void> _openLimitsFromProfile(WidgetTester tester) async {
  await tester.tap(find.text('Risk limits'));
  await tester.pumpAndSettle();
  expect(find.byType(RiskLimitsScreen), findsOneWidget);
}

Finder _field(int i) => find.byType(TextField).at(i);

void main() {
  // ── models ──────────────────────────────────────────────────────

  group('risk profile model', () {
    test('the server first-read default (balanced, 10,000 USDT, leverage 100) = not set; effective values 1 / 3 / 10', () {
      final p = _profile(riskProfileJson());
      expect(p.isSet, isFalse);
      expect((p.accountSize, p.currency, p.leverage, p.template), (10000.0, 'USDT', 100.0, 'balanced'));
      expect((p.riskPerTradePct, p.dailyLossLimitPct, p.maxDrawdownPct), (1.0, 3.0, 10.0));
      expect(p.displayCurrency, 'USD');
      // "مش محدد" = الرصيد فاضي بالشاشة (ولا رقم مخمَّن)
      expect(p.toInput().accountSize, isNull);
      expect(p.toInput().riskPerTradePct, 1);
    });

    test('saved in the app (USD) = set; a profile the server cannot use (ai_risk.error) = not set', () {
      final set = _profile(setRiskProfileJson(accountSize: 2500, riskPct: 0.5, daily: 2, drawdown: 6, leverage: 50));
      expect(set.isSet, isTrue);
      expect((set.accountSize, set.riskPerTradePct, set.dailyLossLimitPct, set.maxDrawdownPct, set.leverage),
          (2500.0, 0.5, 2.0, 6.0, 50.0));
      expect(set.riskAmountPerTrade, 12.5);
      expect(set.updatedAt, DateTime.utc(2026, 12, 13, 10));
      // نفس الأرقام الافتراضية بس معدّلة (القالب انمسح) = محدد
      expect(_profile(riskProfileJson(template: null)).isSet, isTrue);
      expect(_profile({...setRiskProfileJson(), 'ai_risk': {'error': 'currency: String should match pattern'}}).isSet,
          isFalse);
    });

    test('a body without account_size / currency / config is not a profile', () {
      expect(RiskProfile.fromJson(Json(riskProfileJson()..remove('config'))), isNull);
      expect(RiskProfile.fromJson(Json(riskProfileJson()..remove('account_size'))), isNull);
      expect(RiskProfile.fromJson(Json({...riskProfileJson(), 'quote_currency': ' '})), isNull);
    });

    test('PUT body: account + USD + leverage + the whole config with sizing (risk) and both guards changed only', () {
      final base = _profile(riskProfileJson());
      const input = RiskLimitsInput(
        accountSize: 25000,
        riskPerTradePct: 0.5,
        dailyLossLimitPct: 2,
        maxDrawdownPct: 8,
        leverage: 50,
      );
      final body = input.toPutBody(base);
      expect(body.keys, unorderedEquals(['account_size', 'quote_currency', 'leverage', 'config']));
      expect(body['account_size'], 25000);
      expect(body['quote_currency'], 'USD');
      expect(body['leverage'], 50);
      final config = body['config']! as Map<String, Object?>;
      expect(config['sizing'], {'mode': 'risk', 'risk_pct': 0.5, 'max_position_pct': 100.0, 'min_notional': 10.0});
      expect(config['guards'], {
        'max_daily_loss_pct': 2.0,
        'max_drawdown_pct': 8.0,
        'cooldown_bars': 0,
        'max_consecutive_losses': null,
      });
      // باقي القواعد بترجع متل ما هي
      for (final key in ['stop', 'trailing', 'take_profit', 'fee_bps']) {
        expect(config[key], balancedConfig()[key], reason: key);
      }
      expect(body.containsKey('template'), isFalse);
    });

    test('PUT body from a non-risk sizing (fraction): the mode becomes risk and `value` is dropped', () {
      final base = _profile(riskProfileJson(
        template: null,
        config: {
          ...balancedConfig(),
          'sizing': {'mode': 'fraction', 'value': 0.5, 'max_position_pct': 200.0, 'min_notional': 5.0},
        },
      ));
      expect(base.configRiskPct, isNull);
      final body = const RiskLimitsInput(
        accountSize: 1000,
        riskPerTradePct: 1,
        dailyLossLimitPct: 3,
        maxDrawdownPct: 10,
        leverage: 100,
      ).toPutBody(base);
      expect((body['config']! as Map)['sizing'], {'mode': 'risk', 'risk_pct': 1.0, 'max_position_pct': 200.0, 'min_notional': 5.0});
    });

    test('client checks = the contract bounds: > 0, account ≤ 1e12, % ≤ 100, leverage ≤ 10,000; empty = required', () {
      const ok = RiskLimitsInput(
        accountSize: 1e12,
        riskPerTradePct: 100,
        dailyLossLimitPct: 0.01,
        maxDrawdownPct: 100,
        leverage: 10000,
      );
      expect(validateRiskLimits(ok), isEmpty);
      expect(validateRiskLimits(const RiskLimitsInput()), {for (final f in RiskField.values) f: RiskFieldError.required});
      final bad = validateRiskLimits(const RiskLimitsInput(
        accountSize: 0,
        riskPerTradePct: 100.5,
        dailyLossLimitPct: -1,
        maxDrawdownPct: 101,
        leverage: 10001,
      ));
      expect(bad, {for (final f in RiskField.values) f: RiskFieldError.outOfRange});
      expect(validateRiskLimits(const RiskLimitsInput(
        accountSize: 1e12 + 1,
        riskPerTradePct: 1,
        dailyLossLimitPct: 1,
        maxDrawdownPct: 1,
        leverage: 1,
      )), {RiskField.accountSize: RiskFieldError.outOfRange});
    });

    test('422 field mapping: the last loc part → the field; anything else = none', () {
      expect(riskFieldOfServerKey('account_size'), RiskField.accountSize);
      expect(riskFieldOfServerKey('risk_pct'), RiskField.riskPerTrade);
      expect(riskFieldOfServerKey('max_daily_loss_pct'), RiskField.dailyLoss);
      expect(riskFieldOfServerKey('max_drawdown_pct'), RiskField.maxDrawdown);
      expect(riskFieldOfServerKey('leverage'), RiskField.leverage);
      expect(riskFieldOfServerKey('body'), isNull);
      expect(riskFieldOfServerKey('multiplier'), isNull);
    });

    test('typed numbers: grouping, Arabic digits and separators; text = null', () {
      expect(parseUserNumber('10,000'), 10000);
      expect(parseUserNumber(' 1.5 '), 1.5);
      expect(parseUserNumber('١٠٬٠٠٠'), 10000);
      expect(parseUserNumber('٠٫٥'), 0.5);
      expect(parseUserNumber(''), isNull);
      expect(parseUserNumber('abc'), isNull);
    });
  });

  // ── the server's sizing formula on the device ───────────────────

  group('position size (same formula as the server)', () {
    PositionSizeEstimate? size({
      ContractSpec spec = kTestGoldSpec,
      double balance = 10000,
      double pct = 1,
      String currency = 'USD',
      bool buy = true,
      double entry = 2400,
      double stop = 2395,
    }) =>
        estimatePositionSize(
          spec: spec,
          balance: balance,
          riskPct: pct,
          accountCurrency: currency,
          buy: buy,
          entry: entry,
          stop: stop,
        );

    test('docs/risk-management.md hand example: 10,000 USD, 0.2 %, 2400 / 2395, cost 0.25 → 0.03 lots, 15.75 USD', () {
      final s = size(pct: 0.2)!;
      expect((s.lots, s.riskAmount, s.feasible, s.budget), (0.03, 15.75, true, 20.0));
    });

    test('B4 example without a fixed cost: 2,000 USD, 1 % → 0.04 lots, 20 USD (= the server\'s both paths)', () {
      const noCost = ContractSpec(contractSize: 100, lotStep: 0.01, tickSize: 0.01, minLot: 0.01, maxLot: 100, quoteCurrency: 'USD');
      final s = size(spec: noCost, balance: 2000)!;
      expect((s.lots, s.riskAmount), (0.04, 20.0));
    });

    test('rounds DOWN to lot_step (0.2105 → 0.21), risk = lots × risk per lot', () {
      final s = size(entry: 2400.5, stop: 2396.0)!; // (4.5 + 0.25) × 100 = 475 / lot
      expect((s.lots, s.riskAmount), (0.21, 99.75));
    });

    test('capped at max_lot; below min_lot = 0 lots, not feasible', () {
      final big = size(balance: 1e9)!;
      expect((big.lots, big.cappedAtMax, big.feasible), (100.0, true, true));
      final small = size(balance: 100)!; // 1 USD vs 5.25 USD for 0.01 lot
      expect((small.lots, small.feasible, small.belowMinimum, small.riskAmount), (0.0, false, true, 0.0));
    });

    test('tick rounding: the stop away from the entry (buy down, sell up), the entry to the nearest tick', () {
      expect(roundLevels(buy: true, entry: 2400.004, stop: 2395.005, tick: 0.01), (entry: 2400.0, stop: 2395.0));
      expect(roundLevels(buy: false, entry: 2400.006, stop: 2405.001, tick: 0.01), (entry: 2400.01, stop: 2405.01));
      expect(roundLevels(buy: true, entry: 2400.005, stop: 2395.0, tick: 0.01).entry, 2400.0); // half-even
      final sell = size(buy: false, entry: 2400.0, stop: 2405.001)!; // stop 2405.01 → (5.01 + 0.25) × 100
      expect(sell.lots, 0.19);
    });

    test('USD / USDT / USDC = one dollar; another account currency = no estimate on the device; stop = entry = none', () {
      expect(size(currency: 'USDT')!.lots, size()!.lots);
      expect(size(currency: 'EUR'), isNull);
      expect(size(stop: 2400), isNull);
      expect(size(balance: 0), isNull);
    });

    test('contract specs from InstrumentRead; missing contract_size / lot_step = none; the resolver keeps them', () {
      final json = {
        'id': kTestGoldId,
        'symbol': 'XAU/USD',
        'source': 'fxpro',
        'market': 'commodity',
        'price_precision': 2,
        'is_active': true,
        'contract_size': 100,
        'tick_size': 0.01,
        'lot_step': 0.01,
        'min_lot': 0.01,
        'max_lot': 100,
        'quote_currency': 'USD',
        'margin_rate': null,
        'price_basis': 'bid',
        'cost_per_unit': 0.25,
      };
      final dto = InstrumentDto.fromJson(Json(json));
      expect(dto.spec, kTestGoldSpec);
      expect(ContractSpec.fromJson(Json({...json, 'contract_size': null})), isNull);
      expect(ContractSpec.fromJson(Json({...json, 'lot_step': 0})), isNull);
      expect(resolveCatalog([dto]).single.spec, kTestGoldSpec);
    });
  });

  // ── HTTP shapes ─────────────────────────────────────────────────

  group('/me/risk-profile requests', () {
    test('GET reads the profile; PUT sends the exact body and returns the saved profile', () async {
      Map<String, Object?> stored = riskProfileJson();
      final adapter = FakeApiAdapter((o) {
        if (!o.uri.path.endsWith('/me/risk-profile')) return const FakeReply(404, {'detail': 'Not found'});
        if (o.method == 'PUT') stored = setRiskProfileJson(accountSize: 5000, riskPct: 2);
        return FakeReply(200, stored);
      });
      final repo = ApiRiskProfileRepository(fakeApiClient(adapter));

      final read = await repo.read();
      expect(read.isSet, isFalse);
      expect(adapter.requests.single.method, 'GET');

      final body = const RiskLimitsInput(
        accountSize: 5000,
        riskPerTradePct: 2,
        dailyLossLimitPct: 3,
        maxDrawdownPct: 10,
        leverage: 100,
      ).toPutBody(read);
      final saved = await repo.save(body);
      final put = adapter.requests.last;
      expect(put.method, 'PUT');
      expect(put.uri.path, endsWith('/api/v1/me/risk-profile'));
      expect(put.data, body);
      expect((saved.accountSize, saved.riskPerTradePct, saved.currency, saved.isSet), (5000.0, 2.0, 'USD', true));
    });

    test('422 (config error with path) → field errors by the last loc part', () async {
      final adapter = FakeApiAdapter((o) => const FakeReply(422, {
            'detail': [
              {
                'loc': ['body', 'config', 'sizing', 'risk_pct'],
                'msg': 'Input should be less than or equal to 100',
                'type': 'value_error',
                'path': 'sizing.risk_pct',
              },
              {
                'loc': ['body', 'account_size'],
                'msg': 'Input should be greater than 0',
                'type': 'greater_than',
              },
            ],
          }));
      final repo = ApiRiskProfileRepository(fakeApiClient(adapter));
      final error = await repo.save(const {}).then<ApiException?>((_) => null, onError: (Object e) => e as ApiException);
      expect(error!.kind, ApiErrorKind.validation);
      expect(error.statusCode, 422);
      expect(error.fieldErrors.keys.map(riskFieldOfServerKey), unorderedEquals([RiskField.riskPerTrade, RiskField.accountSize]));
    });
  });

  // ── Profile "Trading" group ─────────────────────────────────────

  group('Profile → Trading', () {
    testWidgets('one "Trading" group with Risk limits + AI trades I took + Notification preferences, after the identity card',
        (tester) async {
      await _openProfile(tester, risk: FakeRiskProfileServer());
      final group = find.byWidgetPredicate((w) => w is SettingsGroup && w.title == 'Trading');
      expect(group, findsOneWidget);
      final rows = find.descendant(of: group, matching: find.byType(SettingsTile));
      expect(rows, findsNWidgets(3));
      expect(tester.widget<SettingsTile>(rows.at(0)).title, 'Risk limits');
      // MOBILE-AI-TRADES: سجل صفقات الذكاء الاصطناعي المأخوذة
      expect(tester.widget<SettingsTile>(rows.at(1)).title, 'AI trades I took');
      expect(tester.widget<SettingsTile>(rows.at(2)).title, 'Notification preferences');
      // ولا نسخة تانية بالتبويب
      expect(find.text('Risk limits'), findsOneWidget);
      expect(find.text('Notification preferences'), findsOneWidget);
      // باقي الصفوف بنفس الترتيب
      double y(String t) => tester.getTopLeft(find.text(t)).dy;
      final order = ['Risk limits', 'AI trades I took', 'Notification preferences', 'Password & security', 'Settings', 'Help & about', 'Log out'];
      for (var i = 1; i < order.length; i++) {
        expect(y(order[i - 1]), lessThan(y(order[i])), reason: order[i]);
      }
    });

    testWidgets('row subtitle: "Not set yet" for the server default; the summary once set', (tester) async {
      await _openProfile(tester, risk: FakeRiskProfileServer());
      expect(find.text('Not set yet'), findsOneWidget);
      await _openProfile(tester, risk: FakeRiskProfileServer(profile: setRiskProfileJson()));
      expect(find.text('10,000 USD · 1% per trade · 3% a day'), findsOneWidget);
    });

    testWidgets('Arabic: "التداول" with both rows (RTL)', (tester) async {
      await _openProfile(tester, risk: FakeRiskProfileServer(), locale: 'ar');
      expect(find.byWidgetPredicate((w) => w is SettingsGroup && w.title == 'التداول'), findsOneWidget);
      expect(find.text('حدود المخاطرة'), findsOneWidget);
      expect(find.text('تفضيلات الإشعارات'), findsOneWidget);
      expect(find.text('غير محددة بعد'), findsOneWidget);
    });
  });

  // ── the Risk limits screen ──────────────────────────────────────

  group('Risk limits screen', () {
    testWidgets('not set: calm explanation + "Set my limits" → the form (account empty, the rest prefilled)',
        (tester) async {
      final risk = FakeRiskProfileServer();
      await _openProfile(tester, risk: risk);
      await _openLimitsFromProfile(tester);
      expect(find.text('Set your risk limits'), findsOneWidget);
      expect(find.byType(TextField), findsNothing);
      await tester.tap(find.text('Set my limits'));
      await tester.pumpAndSettle();
      expect(find.byType(TextField), findsNWidgets(5));
      String text(int i) => tester.widget<TextField>(_field(i)).controller!.text;
      expect([for (var i = 0; i < 5; i++) text(i)], ['', '1', '3', '10', '100']);
      expect(risk.writes, isEmpty);
    });

    testWidgets('units next to every field; the % fields show the USD amount once the account is valid',
        (tester) async {
      await _openProfile(tester, risk: FakeRiskProfileServer(profile: setRiskProfileJson()));
      await _openLimitsFromProfile(tester);
      const units = [
        'The balance you trade with, in USD. We never connect to your broker.',
        '% of account per trade · 100 USD',
        '% of account per day · 300 USD',
        '% of account below its highest point · 1,000 USD',
        'Used for the margin of AI setups. 1:100 = 100.',
      ];
      for (var i = 0; i < units.length; i++) {
        expect(find.text(units[i]), findsOneWidget, reason: units[i]);
        // القارئ بيقرا الوحدة مع الحقل نفسه
        final d = tester.getSemantics(_field(i)).getSemanticsData();
        expect('${d.label} ${d.hint} ${d.value}', contains(units[i]), reason: 'read with its field: ${units[i]}');
      }
      await tester.enterText(_field(1), '2');
      await tester.pump();
      expect(find.text('% of account per trade · 200 USD'), findsOneWidget);
    });

    testWidgets('Save: exact PUT body, "Risk limits saved", back to Profile with the new summary', (tester) async {
      final risk = FakeRiskProfileServer();
      await _openProfile(tester, risk: risk);
      await _openLimitsFromProfile(tester);
      await tester.tap(find.text('Set my limits'));
      await tester.pumpAndSettle();
      await tester.enterText(_field(0), '25,000');
      await tester.enterText(_field(1), '0.5');
      await tester.enterText(_field(2), '2');
      await tester.enterText(_field(3), '8');
      await tester.enterText(_field(4), '50');
      await tester.tap(find.text('Save'));
      await tester.pumpAndSettle();

      expect(risk.writes, hasLength(1));
      final body = risk.writes.single;
      expect((body['account_size'], body['quote_currency'], body['leverage']), (25000.0, 'USD', 50.0));
      final config = body['config']! as Map;
      expect((config['sizing'] as Map)['risk_pct'], 0.5);
      expect((config['guards'] as Map)['max_daily_loss_pct'], 2.0);
      expect((config['guards'] as Map)['max_drawdown_pct'], 8.0);

      expect(find.byType(RiskLimitsScreen), findsNothing);
      expect(find.text('Risk limits saved'), findsOneWidget);
      expect(find.text('25,000 USD · 0.5% per trade · 2% a day'), findsOneWidget);
    });

    testWidgets('client checks: empty / out of range under the field, nothing sent', (tester) async {
      final risk = FakeRiskProfileServer();
      await _openProfile(tester, risk: risk);
      await _openLimitsFromProfile(tester);
      await tester.tap(find.text('Set my limits'));
      await tester.pumpAndSettle();
      await tester.enterText(_field(1), '150');
      await tester.enterText(_field(4), '0');
      await tester.tap(find.text('Save'));
      await tester.pumpAndSettle();
      expect(find.text('Enter a number'), findsOneWidget); // account empty
      expect(find.text('Enter a number above 0, up to 100'), findsOneWidget);
      expect(find.text('Enter a number above 0, up to 10,000'), findsOneWidget);
      expect(risk.writes, isEmpty);
      expect(find.byType(RiskLimitsScreen), findsOneWidget);
    });

    testWidgets('server 422: the error under the exact field; an unknown path = one general line', (tester) async {
      final risk = FakeRiskProfileServer(profile: setRiskProfileJson())
        ..nextSaveError = const ApiException(
          ApiErrorKind.validation,
          statusCode: 422,
          fieldErrors: {'max_drawdown_pct': 'Input should be less than or equal to 100'},
        );
      await _openProfile(tester, risk: risk);
      await _openLimitsFromProfile(tester);
      await tester.enterText(_field(3), '12');
      await tester.tap(find.text('Save'));
      await tester.pumpAndSettle();
      final drawdown = tester.widget<TextField>(_field(3));
      expect(drawdown.decoration!.errorText, 'Enter a number above 0, up to 100');
      for (final i in [0, 1, 2, 4]) {
        expect(tester.widget<TextField>(_field(i)).decoration!.errorText, isNull, reason: 'field $i');
      }
      expect(find.text('Some values were not accepted. Check them and try again.'), findsNothing);
      expect(find.byType(RiskLimitsScreen), findsOneWidget);

      risk.nextSaveError = const ApiException(
        ApiErrorKind.validation,
        statusCode: 422,
        fieldErrors: {'body': 'give either config or template, not both'},
      );
      await tester.tap(find.text('Save'));
      await tester.pumpAndSettle();
      expect(find.text('Some values were not accepted. Check them and try again.'), findsOneWidget);
      expect(find.text('give either config or template, not both'), findsNothing);
    });

    testWidgets('unsaved-changes guard on back: Keep editing stays, Discard leaves (nothing saved)', (tester) async {
      final risk = FakeRiskProfileServer(profile: setRiskProfileJson());
      await _openProfile(tester, risk: risk);
      await _openLimitsFromProfile(tester);
      // بلا تغيير = رجوع بلا سؤال
      await tester.tap(find.byType(PageBackButton));
      await tester.pumpAndSettle();
      expect(find.byType(RiskLimitsScreen), findsNothing);

      await _openLimitsFromProfile(tester);
      await tester.enterText(_field(1), '2');
      await tester.pump();
      await tester.tap(find.byType(PageBackButton));
      await tester.pumpAndSettle();
      expect(find.text('Keep editing'), findsOneWidget);
      await tester.tap(find.text('Keep editing'));
      await tester.pumpAndSettle();
      expect(find.byType(RiskLimitsScreen), findsOneWidget);

      await tester.tap(find.byType(PageBackButton));
      await tester.pumpAndSettle();
      await tester.tap(find.text('Discard'));
      await tester.pumpAndSettle();
      expect(find.byType(RiskLimitsScreen), findsNothing);
      expect(risk.writes, isEmpty);
    });

    testWidgets('no Reset / Clear: the contract has no DELETE', (tester) async {
      await _openProfile(tester, risk: FakeRiskProfileServer(profile: setRiskProfileJson()));
      await _openLimitsFromProfile(tester);
      expect(find.textContaining('Reset'), findsNothing);
      expect(find.textContaining('Clear'), findsNothing);
    });

    testWidgets('offline with limits loaded: read-only, calm line, Save disabled with the reason, no request',
        (tester) async {
      final net = FakeConnectivitySource();
      final risk = FakeRiskProfileServer(profile: setRiskProfileJson());
      await _openProfile(tester, risk: risk, net: net);
      expect(risk.reads, 1);
      net.emit(NetworkStatus.offline);
      await tester.pump();
      await _openLimitsFromProfile(tester);
      expect(find.text('You’re offline. These are your last loaded limits.'), findsOneWidget);
      expect(find.text('Saving your risk limits needs a connection.'), findsOneWidget);
      expect(tester.widget<TextField>(_field(0)).readOnly, isTrue);
      expect(tester.widget<TextField>(_field(0)).controller!.text, '10000');
      final save = find.ancestor(of: find.text('Save'), matching: find.byWidgetPredicate((w) => w is ButtonStyleButton));
      expect(tester.widget<ButtonStyleButton>(save).enabled, isFalse);
      expect(risk.reads, 1);
      expect(risk.writes, isEmpty);
    });

    // أول قراءة فشلت بلا شبكة (فحص الاتصال async، أول إطار ما بيعرف)، بعدين offline
    testWidgets('offline with nothing loaded: offline state, no request; reconnect = one GET; resume = one GET',
        (tester) async {
      final net = FakeConnectivitySource();
      final risk = FakeRiskProfileServer(profile: setRiskProfileJson())
        ..readError = const ApiException(ApiErrorKind.network);
      await _openProfile(tester, risk: risk, net: net, extra: [appActiveProvider.overrideWith(_Active.new)]);
      net.emit(NetworkStatus.offline);
      await tester.pump();
      final before = risk.reads;
      await _openLimitsFromProfile(tester);
      expect(find.text('Your risk limits will load when you’re back online.'), findsOneWidget);
      expect(find.byType(TextField), findsNothing);
      expect(risk.reads, before);

      risk.readError = null;
      net.emit(NetworkStatus.online);
      await tester.pump();
      await tester.pump(const Duration(seconds: 3));
      await tester.pumpAndSettle();
      expect(risk.reads, before + 1);
      expect(find.byType(TextField), findsNWidgets(5));

      final active = ProviderScope.containerOf(tester.element(find.byType(RiskLimitsScreen))).read(appActiveProvider.notifier) as _Active;
      active.set(false);
      await tester.pump();
      active.set(true);
      await tester.pump(const Duration(seconds: 3));
      await tester.pumpAndSettle();
      expect(risk.reads, before + 2);
    });

    testWidgets('load error online: Try again re-asks', (tester) async {
      final risk = FakeRiskProfileServer()..readError = const ApiException(ApiErrorKind.server, statusCode: 500);
      await _openProfile(tester, risk: risk);
      expect(find.text('Account size and risk per trade'), findsOneWidget); // row hint, no number
      await _openLimitsFromProfile(tester);
      expect(find.text('Your risk limits couldn’t be loaded.'), findsOneWidget);
      risk.readError = null;
      await tester.tap(find.text('Try again'));
      await tester.pumpAndSettle();
      expect(find.text('Set your risk limits'), findsOneWidget);
    });

    for (final locale in ['en', 'ar']) {
      for (final theme in ['light', 'dark']) {
        testWidgets('text scale 2.0 ($locale, $theme): not set + form fit; RTL in Arabic', (tester) async {
          useLargeText(tester);
          await _openProfile(tester, risk: FakeRiskProfileServer(), locale: locale, theme: theme, height: 2400);
          await tester.tap(find.text(locale == 'en' ? 'Risk limits' : 'حدود المخاطرة'));
          await tester.pumpAndSettle();
          expect(tester.takeException(), isNull);
          await tester.tap(find.text(locale == 'en' ? 'Set my limits' : 'تحديد حدودي'));
          await tester.pumpAndSettle();
          await tester.drag(find.byType(ListView).last, const Offset(0, -3000));
          await tester.pumpAndSettle();
          expect(tester.takeException(), isNull);
          if (locale == 'ar') {
            expect(Directionality.of(tester.element(find.byType(RiskLimitsScreen))), TextDirection.rtl);
          }
        });
      }
    }
  });

  // ── the Size section on an AI setup ─────────────────────────────

  group('AI setup Size section', () {
    const ctaLabel = 'Set your risk limits to see a position size for this setup. Set';

    testWidgets('limits not set: one calm call-to-action line (one button node), no size request', (tester) async {
      final server = await _openSetup(tester, risk: FakeRiskProfileServer());
      expect(_eyebrow('Size this trade'), findsOneWidget);
      expect(find.text('Set your risk limits to see a position size for this setup · Set'), findsOneWidget);
      expect(tester.getSemantics(find.bySemanticsLabel(ctaLabel)), isSemantics(isButton: true, hasTapAction: true));
      expect(find.text('Lots'), findsNothing);
      expect(server.sent('GET', '/size'), isEmpty);
    });

    testWidgets('open from the setup → Set → save → back on the SAME setup with the size shown', (tester) async {
      final risk = FakeRiskProfileServer();
      final server = await _openSetup(
        tester,
        risk: risk,
        server: FakeAiSetupsServer(notifications: [_armed()], sizeReply: FakeReply(200, _serverSize(lots: 0.21, risk: 99.75))),
      );
      await tester.tap(find.bySemanticsLabel(ctaLabel));
      await tester.pumpAndSettle();
      expect(find.byType(RiskLimitsScreen), findsOneWidget);
      expect(tester.widget<RiskLimitsScreen>(find.byType(RiskLimitsScreen)).fromSetup, isTrue);
      await tester.tap(find.text('Set my limits'));
      await tester.pumpAndSettle();
      await tester.enterText(_field(0), '10000');
      await tester.tap(find.text('Save'));
      await tester.pumpAndSettle();

      expect(risk.writes, hasLength(1));
      expect(find.byType(RiskLimitsScreen), findsNothing);
      expect(find.byType(AiSetupDetailScreen), findsOneWidget);
      expect(find.text('0.21'), findsOneWidget);
      expect(find.text('99.75 USD'), findsOneWidget);
      expect(find.text('1% of 10,000 USD, stop 4.5 USD away'), findsOneWidget);
      expect(server.sent('GET', '/ai/setups/$_id/size'), hasLength(1));
    });

    testWidgets('"Edit my limits" opens the screen over the setup; back returns to it', (tester) async {
      await _openSetup(
        tester,
        risk: FakeRiskProfileServer(profile: setRiskProfileJson()),
        server: FakeAiSetupsServer(notifications: [_armed()], sizeReply: FakeReply(200, _serverSize())),
      );
      await tester.tap(find.text('Edit my limits'));
      await tester.pumpAndSettle();
      expect(find.byType(RiskLimitsScreen), findsOneWidget);
      expect(find.byType(TextField), findsNWidgets(5));
      await tester.tap(find.byType(PageBackButton));
      await tester.pumpAndSettle();
      expect(find.byType(AiSetupDetailScreen), findsOneWidget);
      expect(find.text('Edit my limits'), findsOneWidget);
    });

    testWidgets('the server\'s numbers win over the device formula (server 0.07 vs device 0.21)', (tester) async {
      await _openSetup(
        tester,
        risk: FakeRiskProfileServer(profile: setRiskProfileJson()),
        server: FakeAiSetupsServer(notifications: [_armed()], sizeReply: FakeReply(200, _serverSize())),
      );
      expect(find.text('0.07'), findsOneWidget);
      expect(find.text('0.21'), findsNothing);
      expect(find.text('33.25 USD'), findsOneWidget);
      expect(find.text('Estimate from your risk limits, not advice'), findsOneWidget);
      // جملة وحدة للقارئ
      expect(
        find.bySemanticsLabel(
          'Position size estimate: 0.07 lots, 33.25 USD at risk. Calculated on the server. '
          '1% of 10,000 USD, stop 4.5 USD away. '
          'Estimate from your risk limits, not advice',
        ),
        findsOneWidget,
      );
    });

    testWidgets('the server is unreachable (503): the same formula on the device with the loaded limits', (tester) async {
      await _openSetup(
        tester,
        risk: FakeRiskProfileServer(profile: setRiskProfileJson()),
        server: FakeAiSetupsServer(notifications: [_armed()], sizeReply: const FakeReply(503, {'detail': 'unavailable'})),
      );
      expect(find.text('0.21'), findsOneWidget);
      expect(find.text('99.75 USD'), findsOneWidget);
      expect(find.text('Edit my limits'), findsOneWidget);
    });

    testWidgets('below the minimum lot: the message instead of a number', (tester) async {
      await _openSetup(
        tester,
        risk: FakeRiskProfileServer(profile: setRiskProfileJson(accountSize: 100)),
        server: FakeAiSetupsServer(notifications: [_armed()], sizeReply: const FakeReply(503, {'detail': 'unavailable'})),
      );
      expect(find.text('Below the minimum lot for this risk'), findsOneWidget);
      expect(find.text('Lots'), findsNothing);
      expect(find.text('1% of 100 USD, stop 4.5 USD away'), findsOneWidget);
    });

    testWidgets('server guard reached (daily loss): the guard message, no lots', (tester) async {
      await _openSetup(
        tester,
        risk: FakeRiskProfileServer(profile: setRiskProfileJson()),
        server: FakeAiSetupsServer(
          notifications: [_armed()],
          sizeReply: FakeReply(200, _serverSize(lots: 0, risk: 0, feasible: false, warnings: [
            'daily_loss_limit_reached',
            'lost 300.00 USD today (3.00% of the balance), the limit is 3%',
          ])),
        ),
      );
      expect(find.text('Your daily loss limit is reached. No new trade today.'), findsOneWidget);
      expect(find.text('Lots'), findsNothing);
      expect(find.textContaining('lost 300.00'), findsNothing);
    });

    testWidgets('no stop on the setup: no Size section and no gap', (tester) async {
      final server = await _openSetup(
        tester,
        risk: FakeRiskProfileServer(profile: setRiskProfileJson()),
        server: FakeAiSetupsServer(notifications: [_armed(sl: null)]),
      );
      expect(_eyebrow('Size this trade'), findsNothing);
      expect(find.textContaining('Set your risk limits'), findsNothing);
      expect(server.sent('GET', '/size'), isEmpty);
    });

    testWidgets('offline: the last loaded limits size the setup on the device, no request', (tester) async {
      final net = FakeConnectivitySource();
      final server = await _openSetup(
        tester,
        risk: FakeRiskProfileServer(profile: setRiskProfileJson()),
        server: FakeAiSetupsServer(notifications: [_armed()], sizeReply: FakeReply(200, _serverSize())),
        net: net,
      );
      expect(find.text('0.07'), findsOneWidget);
      final before = server.adapter.requests.length;
      net.emit(NetworkStatus.offline);
      await tester.pump();
      await tester.pump();
      expect(find.text('0.21'), findsOneWidget); // نفس معادلة الخادم على الجهاز
      expect(find.text('Edit my limits'), findsOneWidget);
      expect(server.adapter.requests.length, before);
    });

    testWidgets('offline with no limits loaded: the call-to-action line; Set opens the screen offline', (tester) async {
      final net = FakeConnectivitySource();
      final risk = FakeRiskProfileServer(profile: setRiskProfileJson())
        ..readError = const ApiException(ApiErrorKind.network);
      final server = await _openSetup(tester, risk: risk, net: net);
      net.emit(NetworkStatus.offline);
      await tester.pump();
      await tester.pump();
      final reads = risk.reads;
      final sent = server.adapter.requests.length;
      expect(find.text('Set your risk limits to see a position size for this setup · Set'), findsOneWidget);
      await tester.tap(find.bySemanticsLabel(ctaLabel));
      await tester.pumpAndSettle();
      expect(find.byType(RiskLimitsScreen), findsOneWidget);
      expect(find.text('Your risk limits will load when you’re back online.'), findsOneWidget);
      expect(risk.reads, reads);
      expect(server.adapter.requests.length, sent);
    });

    for (final locale in ['en', 'ar']) {
      for (final theme in ['light', 'dark']) {
        testWidgets('text scale 2.0 ($locale, $theme): estimate and call-to-action fit', (tester) async {
          useLargeText(tester);
          await _openSetup(
            tester,
            risk: FakeRiskProfileServer(profile: setRiskProfileJson()),
            server: FakeAiSetupsServer(notifications: [_armed()], sizeReply: FakeReply(200, _serverSize())),
            locale: locale,
            theme: theme,
            height: 6000,
          );
          expect(tester.takeException(), isNull);
          expect(find.text(locale == 'en' ? 'Edit my limits' : 'تعديل حدودي'), findsOneWidget);
          await _openSetup(tester, risk: FakeRiskProfileServer(), locale: locale, theme: theme, height: 6000);
          expect(tester.takeException(), isNull);
          expect(
            find.text(locale == 'en'
                ? 'Set your risk limits to see a position size for this setup · Set'
                : 'يظهر حجم الصفقة لهذه الفرصة بعد تحديد حدود المخاطرة · تحديد'),
            findsOneWidget,
          );
        });
      }
    }
  });

  // ── cleanup + backtest decision ─────────────────────────────────

  test('one-time cleanup: the old on-device risk limits are removed, device settings stay', () async {
    SharedPreferences.setMockInitialValues({
      kLegacyRiskLimitsKey: '{"capital":1000,"max_risk_per_trade_pct":1,"daily_loss_limit_pct":3}',
      themeModeStorageKey: 'dark',
    });
    final prefs = await SharedPreferences.getInstance();
    final c = ProviderContainer(overrides: [sharedPreferencesProvider.overrideWithValue(prefs)]);
    addTearDown(c.dispose);
    await c.read(legacyRiskLimitsCleanupProvider.future);
    expect(prefs.containsKey(kLegacyRiskLimitsKey), isFalse);
    expect(prefs.getString(themeModeStorageKey), 'dark');
    // تاني مرة = ولا شي
    c.invalidate(legacyRiskLimitsCleanupProvider);
    await c.read(legacyRiskLimitsCleanupProvider.future);
    expect(prefs.containsKey(kLegacyRiskLimitsKey), isFalse);
  });

  test('backtests do NOT use the risk profile: the request has no config / risk_profile (server default false)', () {
    final json = BacktestRequest(
      instrumentId: kTestGoldId,
      timeframe: Timeframe.h1,
      strategyKey: 'ma_crossover',
      params: const {'fast': 10},
      start: DateTime.utc(2026, 1, 1),
      end: DateTime.utc(2026, 6, 1),
    ).toJson();
    expect(json.keys, unorderedEquals(['instrument_id', 'timeframe', 'strategy_key', 'params', 'start', 'end']));
    expect(json.containsKey('config'), isFalse);
  });
}
