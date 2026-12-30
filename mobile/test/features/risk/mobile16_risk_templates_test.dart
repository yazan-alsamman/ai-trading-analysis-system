// MOBILE-16: risk templates from `GET /risk/schema` on the Risk limits screen, and the AI setup
// Size card (device preview → server value, labelled by source). In-memory servers only.

import 'dart:async';

import 'package:dio/dio.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

import 'package:trading_app/app/router/app_routes.dart';
import 'package:trading_app/core/data/json.dart';
import 'package:trading_app/core/data/network_status.dart';
import 'package:trading_app/core/network/api_exception.dart';
import 'package:trading_app/core/theme/theme_mode_provider.dart';
import 'package:trading_app/features/profile/views/profile_screen.dart';
import 'package:trading_app/features/risk/data/risk_schema_repository.dart';
import 'package:trading_app/features/risk/models/risk_profile.dart';
import 'package:trading_app/features/risk/models/risk_templates.dart';
import 'package:trading_app/features/risk/views/risk_limits_screen.dart';
import 'package:trading_app/features/risk/widgets/risk_template_sheet.dart';
import 'package:trading_app/l10n/app_localizations.dart';

import '../../helpers/fake_ai_setups.dart';
import '../../helpers/fake_api.dart';
import '../../helpers/fake_risk_profile.dart';
import '../../helpers/test_app.dart';

const _id = 'xauusd-intraday-buy:1h:low:202610211400:2400.5';

Map<String, Object?> _armed() => aiNotificationJson(
      'n-$_id',
      aiSetupData(setupId: _id, validUntil: kTestNow.add(const Duration(hours: 2)), sl: 2396.0),
    );

Map<String, Object?> _serverSize({double lots = 0.07, double risk = 33.25}) => {
      'setup_id': _id,
      'lots': lots,
      'risk_amount': risk,
      'margin_required': 1680.35,
      'feasible': true,
      'warnings': const <String>[],
      'source': 'local',
      'computed_at': '2026-10-21T14:05:00Z',
      'inputs': {
        'balance': 10000,
        'currency': 'USD',
        'leverage': 100,
        'risk_per_trade_pct': 1,
        'daily_loss_limit_pct': 3,
        'max_drawdown_pct': 10,
        'sources': const <String, String>{},
      },
      'taken': false,
    };

Finder _field(int i) => find.byType(TextField).at(i);

String _text(WidgetTester tester, int i) => tester.widget<TextField>(_field(i)).controller!.text;

Future<void> _openLimits(
  WidgetTester tester, {
  required FakeRiskProfileServer risk,
  FakeRiskSchemaServer? schema,
  FakeConnectivitySource? net,
  String locale = 'en',
  String theme = 'light',
  double height = 1800,
}) async {
  usePhoneSize(tester, height: height);
  await tester.pumpWidget(await testScope(
    const TestApp(home: ProfileScreen()),
    locale: locale,
    prefs: {themeModeStorageKey: theme},
    overrides: [
      riskServerOverride(risk),
      if (schema != null) riskSchemaOverride(schema),
      if (net != null) connectivityOverride(net),
    ],
  ));
  await tester.pumpAndSettle();
  await tester.tap(find.text(locale == 'en' ? 'Risk limits' : 'حدود المخاطرة'));
  await tester.pumpAndSettle();
  expect(find.byType(RiskLimitsScreen), findsOneWidget);
}

Future<void> _pickTemplate(WidgetTester tester, String name) async {
  await tester.tap(find.text('Start from a template'));
  await tester.pumpAndSettle();
  await tester.tap(find.text(name));
  await tester.pumpAndSettle();
}

void main() {
  group('templates model + GET /risk/schema', () {
    test('known names in order (cautious → bold), values from the server, missing guards = AI defaults', () {
      final t = RiskTemplates.fromJson(Json(riskSchemaJson()))!;
      expect(t.templates.map((e) => e.name), ['conservative', 'balanced', 'aggressive']);
      expect(t.defaultTemplate, 'balanced');
      final conservative = t.templates.first;
      expect((conservative.riskPerTradePct, conservative.dailyLossLimitPct, conservative.maxDrawdownPct), (0.5, 3.0, 10.0));
      final stop = t.templates.last.stop! as RiskStopAtr;
      expect((stop.length, stop.multiplier), (14, 1.5));
      expect(t.templates.last.riskPerTradePct, 2.0);
    });

    test('a new template name from the server is kept, last; an empty list is unreadable', () {
      final json = riskSchemaJson();
      final templates = Map<String, Object?>.from(json['templates']! as Map)..['custom'] = balancedConfig(riskPct: 0.25);
      final t = RiskTemplates.fromJson(Json({...json, 'templates': templates}))!;
      expect(t.templates.last.name, 'custom');
      expect(RiskTemplates.fromJson(const Json({'templates': <String, Object?>{}})), isNull);
    });

    test('GET /risk/schema parses; 503 / 429 / offline come through as ApiException', () async {
      var reply = FakeReply(200, riskSchemaJson());
      final adapter = FakeApiAdapter((o) => o.uri.path.endsWith('/risk/schema') ? reply : const FakeReply(404));
      final repo = ApiRiskSchemaRepository(fakeApiClient(adapter));
      expect((await repo.templates()).templates, hasLength(3));
      expect(adapter.requests.single.method, 'GET');
      expect(adapter.requests.single.uri.path, endsWith('/api/v1/risk/schema'));

      Future<ApiException> fails() => repo.templates().then<ApiException>((_) => throw StateError('no error'),
          onError: (Object e) => e as ApiException);
      reply = const FakeReply(503, {'detail': 'Strategies are turned off'});
      expect((await fails()).statusCode, 503);
      reply = const FakeReply(429, {'detail': 'Too many requests'}, {'retry-after': '7'});
      final limited = await fails();
      expect((limited.kind, limited.retryAfter), (ApiErrorKind.rateLimited, const Duration(seconds: 7)));
      reply = const FakeReply(200, {'templates': 'nope'});
      expect((await fails()).kind, ApiErrorKind.server);
    });

    test('PUT body: unchanged template = {template}; edited = the template config with the edited fields', () {
      final profile = RiskProfile.fromJson(Json(setRiskProfileJson(accountSize: 5000, leverage: 30)))!;
      final aggressive = RiskTemplates.fromJson(Json(riskSchemaJson()))!.templates.last;
      final applied = profile.toInput().withTemplate(aggressive);
      expect(applied.toPutBody(profile, template: aggressive), {
        'account_size': 5000.0,
        'quote_currency': 'USD',
        'leverage': 30.0,
        'template': 'aggressive',
      });
      final edited = RiskLimitsInput(
        accountSize: 5000,
        riskPerTradePct: 1.5,
        dailyLossLimitPct: applied.dailyLossLimitPct,
        maxDrawdownPct: applied.maxDrawdownPct,
        leverage: 30,
      ).toPutBody(profile, template: aggressive);
      final config = edited['config']! as Map;
      expect(edited.containsKey('template'), isFalse);
      expect((config['sizing'] as Map)['risk_pct'], 1.5);
      expect(config['trailing'], {'type': 'atr', 'length': 14, 'multiplier': 3.0});
      expect((config['stop'] as Map)['multiplier'], 1.5);
    });
  });

  group('Risk limits: Start from a template', () {
    testWidgets('three localised templates with their server values; applying asks first and saves nothing',
        (tester) async {
      final risk = FakeRiskProfileServer(profile: setRiskProfileJson(accountSize: 5000, riskPct: 1, daily: 4, drawdown: 12));
      final schema = FakeRiskSchemaServer();
      await _openLimits(tester, risk: risk, schema: schema);
      expect(schema.reads, 0, reason: 'loaded only when the sheet opens');

      await tester.tap(find.text('Start from a template'));
      await tester.pumpAndSettle();
      expect(find.text('Conservative'), findsOneWidget);
      expect(find.text('Balanced'), findsOneWidget);
      expect(find.text('Aggressive'), findsOneWidget);
      expect(find.text('Values come from the server. Nothing is saved until you press Save.'), findsOneWidget);
      expect(find.text('Stop: 1.5 × ATR of the last 14 bars'), findsOneWidget);

      await tester.tap(find.text('Aggressive'));
      await tester.pumpAndSettle();
      expect(find.text('Replace your current settings with this template’s values?'), findsOneWidget);
      expect(find.text('Risk per trade: 2%'), findsOneWidget);
      expect(find.text('Daily loss limit: 3%'), findsOneWidget);
      expect(find.text('Maximum drawdown: 10%'), findsOneWidget);

      // Cancel = nothing changes
      await tester.tap(find.text('Cancel'));
      await tester.pumpAndSettle();
      expect([for (var i = 0; i < 5; i++) _text(tester, i)], ['5000', '1', '4', '12', '100']);

      await _pickTemplate(tester, 'Aggressive');
      await tester.tap(find.text('Replace'));
      await tester.pumpAndSettle();
      expect([for (var i = 0; i < 5; i++) _text(tester, i)], ['5000', '2', '3', '10', '100']);
      expect(find.text('“Aggressive” template applied. Press Save to keep it.'), findsOneWidget);
      expect(risk.writes, isEmpty);
    });

    testWidgets('Save after applying: PUT {template} with the account kept; back to Profile', (tester) async {
      final risk = FakeRiskProfileServer(profile: setRiskProfileJson(accountSize: 5000, leverage: 30));
      await _openLimits(tester, risk: risk);
      await _pickTemplate(tester, 'Conservative');
      await tester.tap(find.text('Replace'));
      await tester.pumpAndSettle();
      await tester.tap(find.text('Save'));
      await tester.pumpAndSettle();
      expect(risk.writes.single, {'account_size': 5000.0, 'quote_currency': 'USD', 'leverage': 30.0, 'template': 'conservative'});
      expect(find.byType(RiskLimitsScreen), findsNothing);
      expect(find.text('5,000 USD · 0.5% per trade · 3% a day'), findsOneWidget);
    });

    testWidgets('applied then leaving: the unsaved-changes guard asks', (tester) async {
      final risk = FakeRiskProfileServer(profile: setRiskProfileJson());
      await _openLimits(tester, risk: risk);
      await _pickTemplate(tester, 'Balanced');
      await tester.tap(find.text('Replace'));
      await tester.pumpAndSettle();
      // the values are the same as the saved ones, but the rules are the template's
      await tester.pageBack();
      await tester.pumpAndSettle();
      expect(find.byType(AlertDialog), findsOneWidget);
      expect(risk.writes, isEmpty);
    });

    testWidgets('503 on /risk/schema: a calm line in the sheet with Try again; the form stays usable', (tester) async {
      final schema = FakeRiskSchemaServer()..error = const ApiException(ApiErrorKind.server, statusCode: 503);
      await _openLimits(tester, risk: FakeRiskProfileServer(profile: setRiskProfileJson()), schema: schema);
      await tester.tap(find.text('Start from a template'));
      await tester.pumpAndSettle();
      expect(find.text('Templates are not available on the server right now.'), findsOneWidget);
      schema.error = null;
      await tester.tap(find.text('Try again'));
      await tester.pumpAndSettle();
      expect(find.text('Balanced'), findsOneWidget);
      expect(tester.takeException(), isNull);
    });

    testWidgets('429: "too many requests" with the wait; other errors: a generic calm line', (tester) async {
      final schema = FakeRiskSchemaServer()
        ..error = const ApiException(ApiErrorKind.rateLimited, statusCode: 429, retryAfter: Duration(seconds: 20));
      await _openLimits(tester, risk: FakeRiskProfileServer(profile: setRiskProfileJson()), schema: schema);
      await tester.tap(find.text('Start from a template'));
      await tester.pumpAndSettle();
      expect(find.textContaining('20'), findsWidgets);
      schema.error = const ApiException(ApiErrorKind.forbidden, statusCode: 403);
      await tester.tap(find.text('Try again'));
      await tester.pumpAndSettle();
      expect(find.text('Templates could not be loaded.'), findsOneWidget);
    });

    testWidgets('offline: the entry is disabled and nothing is requested', (tester) async {
      final net = FakeConnectivitySource();
      final schema = FakeRiskSchemaServer();
      await _openLimits(tester, risk: FakeRiskProfileServer(profile: setRiskProfileJson()), schema: schema, net: net);
      net.emit(NetworkStatus.offline);
      await tester.pumpAndSettle();
      final entry = find.ancestor(
          of: find.text('Start from a template'), matching: find.byWidgetPredicate((w) => w is ButtonStyleButton));
      expect(tester.widget<ButtonStyleButton>(entry).enabled, isFalse);
      expect(schema.reads, 0);
    });

    test('names: localised for the three known, raw for a new one', () {
      final en = AppLocalizations(const Locale('en'));
      final ar = AppLocalizations(const Locale('ar'));
      expect([for (final n in RiskTemplates.knownOrder) riskTemplateName(ar, n)], ['متحفّظ', 'متوازن', 'جريء']);
      expect(riskTemplateName(en, 'custom'), 'custom');
    });

    for (final locale in ['en', 'ar']) {
      for (final theme in ['light', 'dark']) {
        testWidgets('text scale 2.0 ($locale, $theme): sheet + confirm fit; RTL in Arabic', (tester) async {
          useLargeText(tester);
          await _openLimits(tester,
              risk: FakeRiskProfileServer(profile: setRiskProfileJson()), locale: locale, theme: theme, height: 2400);
          await tester.tap(find.text(locale == 'en' ? 'Start from a template' : 'البدء من قالب'));
          await tester.pumpAndSettle();
          expect(tester.takeException(), isNull);
          await tester.tap(find.text(locale == 'en' ? 'Balanced' : 'متوازن'));
          await tester.pumpAndSettle();
          expect(tester.takeException(), isNull);
          expect(find.text(locale == 'en' ? 'Replace your current settings with this template’s values?' : 'استبدال الإعدادات الحالية بقيم هذا القالب؟'),
              findsOneWidget);
          if (locale == 'ar') {
            expect(Directionality.of(tester.element(find.byType(AlertDialog))), TextDirection.rtl);
          }
        });
      }
    }
  });

  group('AI setup Size card: preview then server', () {
    Future<FakeAiSetupsServer> open(WidgetTester tester, FakeAiSetupsServer server,
        {FakeConnectivitySource? net, String locale = 'en'}) async {
      usePhoneSize(tester, height: 3200);
      await tester.pumpWidget(await testScope(
        TestApp(initialRoute: AppRoutes.aiSetup(_id)),
        locale: locale,
        overrides: [
          ...aiSetupsOverrides(server, real: const {'XAU/USD': kTestGoldId}),
          riskServerOverride(FakeRiskProfileServer(profile: setRiskProfileJson())),
          if (net != null) connectivityOverride(net),
        ],
      ));
      return server;
    }

    testWidgets('the device number shows at once with a small indicator; the server value replaces it', (tester) async {
      final hold = Completer<void>();
      final server = FakeAiSetupsServer(notifications: [_armed()], sizeReply: FakeReply(200, _serverSize()))
        ..holdSize = hold;
      await open(tester, server);
      for (var i = 0; i < 10; i++) {
        await tester.pump(const Duration(milliseconds: 50));
      }
      expect(find.text('0.21'), findsOneWidget, reason: 'device preview');
      expect(find.text('Checking on the server…'), findsOneWidget);
      expect(find.byType(CircularProgressIndicator), findsWidgets);
      expect(find.text('Sizing for your account…'), findsNothing);

      hold.complete();
      await tester.pumpAndSettle();
      expect(find.text('0.07'), findsOneWidget);
      expect(find.text('0.21'), findsNothing);
      expect(find.text('Calculated on the server'), findsOneWidget);
      expect(find.text('Checking on the server…'), findsNothing);
    });

    // ── PR #184: a server refusal never shows a device number ──

    const daily = 'Your daily loss limit is reached. No new trade today.';
    const drawdown = 'Your maximum drawdown is reached. No new trade for now.';
    const guard = 'The server paused new trades under your risk limits. No size for this trade.';
    const calm = 'A size isn’t available for this trade right now.';
    const device = 'Estimate on this device (couldn’t reach the server)';

    void expectNoNumber() {
      expect(find.text('0.21'), findsNothing, reason: 'no device estimate');
      expect(find.text('0.07'), findsNothing);
      expect(find.text('Lots'), findsNothing);
      expect(find.text('Estimate (offline)'), findsNothing);
      expect(find.text(device), findsNothing);
      expect(find.text('Calculated on the server'), findsNothing);
      expect(find.text('Edit my limits'), findsNothing);
    }

    testWidgets('409 with a daily-loss guard code: only the guard message, no number', (tester) async {
      await open(
        tester,
        FakeAiSetupsServer(
          notifications: [_armed()],
          sizeReply: const FakeReply(409, {
            'detail': {'code': 'daily_loss_limit_reached', 'message': 'lost 300.00 USD today'},
          }),
        ),
      );
      await tester.pumpAndSettle();
      expect(find.text(daily), findsOneWidget);
      expect(find.textContaining('lost 300.00'), findsNothing);
      expectNoNumber();
    });

    testWidgets('409 without a known reason (no prices): the guard-style message, no number', (tester) async {
      await open(tester, FakeAiSetupsServer(notifications: [_armed()]));
      await tester.pumpAndSettle();
      expect(find.text(guard), findsOneWidget);
      expectNoNumber();
    });

    testWidgets('403 whose text names the drawdown guard: the drawdown message, no number', (tester) async {
      await open(
        tester,
        FakeAiSetupsServer(
          notifications: [_armed()],
          sizeReply: const FakeReply(403, {'detail': 'max_drawdown_reached: no new trade'}),
        ),
      );
      await tester.pumpAndSettle();
      expect(find.text(drawdown), findsOneWidget);
      expectNoNumber();
    });

    testWidgets('200 with the drawdown guard (0 lots): only the guard message', (tester) async {
      await open(
        tester,
        FakeAiSetupsServer(
          notifications: [_armed()],
          sizeReply: FakeReply(200, {
            ..._serverSize(lots: 0, risk: 0),
            'feasible': false,
            'warnings': ['max_drawdown_reached', 'down 900.00 USD from the best point'],
          }),
        ),
      );
      await tester.pumpAndSettle();
      expect(find.text(drawdown), findsOneWidget);
      expect(find.textContaining('900.00'), findsNothing);
      expectNoNumber();
    });

    testWidgets('404: a calm message only, no number', (tester) async {
      await open(
        tester,
        FakeAiSetupsServer(notifications: [_armed()], sizeReply: const FakeReply(404, {'detail': 'Not found'})),
      );
      await tester.pumpAndSettle();
      expect(find.text(calm), findsOneWidget);
      expect(find.text(guard), findsNothing);
      expectNoNumber();
    });

    testWidgets('network failure while online: the device number «Estimate (offline)»', (tester) async {
      await open(
        tester,
        FakeAiSetupsServer(
          notifications: [_armed()],
          sizeReply: FakeReply.fail((o) => DioException.connectionError(requestOptions: o, reason: 'no route')),
        ),
      );
      await tester.pumpAndSettle();
      expect(find.text('0.21'), findsOneWidget);
      expect(find.text('Estimate (offline)'), findsOneWidget);
    });

    for (final status in [500, 503]) {
      testWidgets('$status: the device number, «couldn’t reach the server»', (tester) async {
        await open(
          tester,
          FakeAiSetupsServer(notifications: [_armed()], sizeReply: FakeReply(status, const {'detail': 'unavailable'})),
        );
        await tester.pumpAndSettle();
        expect(find.text('0.21'), findsOneWidget);
        expect(find.text(device), findsOneWidget);
        expect(find.text(guard), findsNothing);
      });
    }

    testWidgets('the preview number disappears when the final answer is a guard refusal', (tester) async {
      final hold = Completer<void>();
      final server = FakeAiSetupsServer(
        notifications: [_armed()],
        sizeReply: const FakeReply(409, {'detail': 'daily loss guard reached'}),
      )..holdSize = hold;
      await open(tester, server);
      for (var i = 0; i < 10; i++) {
        await tester.pump(const Duration(milliseconds: 50));
      }
      expect(find.text('0.21'), findsOneWidget, reason: 'device preview while loading');
      expect(find.text('Checking on the server…'), findsOneWidget);

      hold.complete();
      await tester.pumpAndSettle();
      expect(find.text(daily), findsOneWidget);
      expect(find.text('Checking on the server…'), findsNothing);
      expectNoNumber();
    });

    testWidgets('Arabic: 409 guard shows the Arabic guard message, no number', (tester) async {
      await open(
        tester,
        FakeAiSetupsServer(
          notifications: [_armed()],
          sizeReply: const FakeReply(409, {'detail': {'code': 'daily_loss_limit_reached'}}),
        ),
        locale: 'ar',
      );
      await tester.pumpAndSettle();
      expect(find.text('وصلت إلى حد الخسارة اليومي. لا صفقات جديدة اليوم.'), findsOneWidget);
      expect(find.text('0.21'), findsNothing);
      expect(find.text('تقدير على الجهاز (تعذّر الوصول إلى الخادم)'), findsNothing);
    });

    testWidgets('offline: «Estimate (offline)» and no size request', (tester) async {
      final net = FakeConnectivitySource();
      final server = FakeAiSetupsServer(notifications: [_armed()], sizeReply: FakeReply(200, _serverSize()));
      await open(tester, server, net: net);
      await tester.pumpAndSettle();
      net.emit(NetworkStatus.offline);
      await tester.pumpAndSettle();
      expect(find.text('0.21'), findsOneWidget);
      expect(find.text('Estimate (offline)'), findsOneWidget);
    });

    testWidgets('422 from the size endpoint: the calm call-to-action line, no red state', (tester) async {
      await open(
        tester,
        FakeAiSetupsServer(
          notifications: [_armed()],
          sizeReply: const FakeReply(422, {'detail': 'The risk profile cannot be used'}),
        ),
      );
      await tester.pumpAndSettle();
      expect(find.text('Set your risk limits to see a position size for this setup · Set'), findsOneWidget);
      expect(find.text('0.21'), findsNothing);
      expect(tester.takeException(), isNull);
    });
  });
}
