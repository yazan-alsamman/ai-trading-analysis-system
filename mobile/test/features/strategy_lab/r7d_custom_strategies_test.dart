// R7d: استراتيجيات المستخدم (باني القواعد): الطلبات والقراءة حسب العقد، القواعد
// ↔ JSON الخادم، الجمل EN + AR، تحقّق العميل وأخطاء 422 بالحقل، الحد، القائمة
// بالمختبر، الإنشاء / التعديل، الاستخدام (الإشارة + الاختبار)، الحذف مع Undo،
// حماية التغييرات، قاعدة "بلا اتصال". ولا خادم حقيقي.

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';

import 'package:trading_app/app/router/app_routes.dart';
import 'package:trading_app/core/data/app_lifecycle.dart';
import 'package:trading_app/core/data/network_status.dart';
import 'package:trading_app/core/network/api_exception.dart';
import 'package:trading_app/core/theme/theme_mode_provider.dart';
import 'package:trading_app/core/widgets/app_button.dart';
import 'package:trading_app/features/strategy_lab/data/custom_strategies_repository.dart';
import 'package:trading_app/features/strategy_lab/models/custom_strategy_models.dart';
import 'package:trading_app/features/strategy_lab/models/strategy_lab_models.dart';
import 'package:trading_app/features/strategy_lab/view_models/custom_strategies_providers.dart';
import 'package:trading_app/features/strategy_lab/view_models/strategy_lab_providers.dart';
import 'package:trading_app/features/strategy_lab/views/custom_strategy_editor_screen.dart';
import 'package:trading_app/features/strategy_lab/widgets/custom_strategy_text.dart';
import 'package:trading_app/features/strategy_lab/widgets/my_strategies_section.dart';
import 'package:trading_app/l10n/app_localizations.dart';
import 'package:trading_app/models/user_model.dart';

import '../../helpers/fake_ai_setups.dart';
import '../../helpers/fake_api.dart';
import '../../helpers/fake_custom_strategies.dart';
import '../../helpers/fake_strategy_lab.dart';
import '../../helpers/test_app.dart';

final _en = AppLocalizations(const Locale('en'));
final _ar = AppLocalizations(const Locale('ar'));
final _catalog = BuilderCatalog.fromJson(schemaJson())!;
final _lastBar = DateTime.utc(2026, 10, 21, 13);

RuleOperand _rsi([int length = 14]) => RuleOperand.indicator('rsi', params: {'length': length});
RuleOperand _ema([int length = 200]) => RuleOperand.indicator('ema', params: {'length': length});
const _close = RuleOperand.price('close');
RuleOperand _n(double v) => RuleOperand.constant(v);

ApiException _unprocessable(List<Object> loc, String msg) =>
    ApiException.fromResponse(422, body: {
      'detail': [
        {'loc': loc, 'msg': msg, 'type': 'value_error'},
      ],
    });

/// الحالة (التطبيق بالواجهة / بالخلفية)
final class _Active extends AppActiveNotifier {
  @override
  bool build() => true;

  void set(bool value) => state = value;
}

Future<(FakeCustomStrategiesRepository, FakeStrategyLabRepository)> _pump(
  WidgetTester tester, {
  FakeCustomStrategiesRepository? custom,
  FakeStrategyLabRepository? lab,
  FakeConnectivitySource? net,
  String route = AppRoutes.strategyLab,
  String locale = 'en',
  String theme = 'light',
  UserRole role = UserRole.trader,
}) async {
  final c = custom ?? FakeCustomStrategiesRepository(strategies: [readJson()]);
  final l = lab ?? FakeStrategyLabRepository(previewReply: previewJson(lastBar: _lastBar, signals: [(_lastBar, 'buy', 'rule')]));
  usePhoneSize(tester, height: 3000);
  await tester.pumpWidget(await testScope(
    TestApp(initialRoute: route),
    locale: locale,
    role: role,
    prefs: {themeModeStorageKey: theme},
    overrides: [
      ...aiSetupsOverrides(FakeAiSetupsServer(), real: const {'XAU/USD': kTestGoldId}),
      ...strategyLabOverrides(l, custom: c),
      if (net != null) connectivityOverride(net),
      appActiveProvider.overrideWith(_Active.new),
    ],
  ));
  await tester.pumpAndSettle();
  return (c, l);
}

ProviderContainer _container(WidgetTester tester) => ProviderScope.containerOf(tester.element(find.byType(Scaffold).first));

Finder _card(String name) => find.ancestor(of: find.text(name), matching: find.byType(MyStrategyCard));

Future<void> _menu(WidgetTester tester, String strategy, String action) async {
  final more = find.descendant(of: _card(strategy), matching: find.byTooltip('More actions'));
  await scrollTo(tester, more);
  await tester.tap(more);
  await tester.pumpAndSettle();
  await tester.tap(find.text(action).last);
  await tester.pumpAndSettle();
}

Future<void> _go(WidgetTester tester, FakeConnectivitySource net, NetworkStatus status) async {
  net.emit(status);
  await tester.pump();
  await tester.pump();
}

int _count(FakeCustomStrategiesRepository repo, String call) => repo.calls.where((c) => c == call).length;

void main() {
  group('contract: requests and parsing (R7d)', () {
    test('ApiCustomStrategiesRepository sends the contract paths and bodies', () async {
      final adapter = FakeApiAdapter((o) {
        final p = o.uri.path;
        if (p.endsWith('/custom-strategies/schema')) return FakeReply(200, schemaJson());
        if (o.method == 'DELETE') return const FakeReply(204);
        if (p.endsWith('/clone')) return FakeReply(201, readJson(id: 'cs-2', name: 'RSI dip (copy)'));
        if (o.method == 'POST') return FakeReply(201, readJson(id: 'cs-9'));
        if (o.method == 'PUT') return FakeReply(200, readJson(version: 2));
        if (o.method == 'PATCH') return FakeReply(200, readJson(name: 'New name'));
        if (p.endsWith('/me/custom-strategies')) {
          return FakeReply(200, {'items': [summaryJson()], 'total': 1, 'limit': 50, 'offset': 0});
        }
        return FakeReply(200, readJson());
      });
      final repo = ApiCustomStrategiesRepository(fakeApiClient(adapter));
      final def = BuilderDefinition.fromJson(rsiEmaDefinition())!;

      final schema = await repo.schema();
      expect(schema.indicators.map((i) => i.name), contains('rsi'));
      expect(adapter.requests.last.method, 'GET');

      final page = await repo.list();
      expect(adapter.requests.last.uri.queryParameters, {'limit': '50', 'offset': '0'});
      expect(page.items.single.key, 'custom:cs-1');
      expect(page.total, 1);

      await repo.get('cs-1');
      expect(adapter.requests.last.uri.path, endsWith('/me/custom-strategies/cs-1'));

      await repo.create(name: 'Dip', definition: def);
      final post = adapter.requests.last;
      expect(post.method, 'POST');
      expect(post.uri.path, endsWith('/me/custom-strategies'));
      expect((post.data as Map).keys, ['name', 'kind', 'definition']);
      expect((post.data as Map)['kind'], 'builder');
      expect(((post.data as Map)['definition'] as Map)['schema_version'], 1);

      await repo.replace('cs-1', version: 3, name: 'Dip', definition: def);
      final put = adapter.requests.last;
      expect(put.method, 'PUT');
      expect((put.data as Map)['version'], 3);
      expect((put.data as Map).keys.toSet(), {'version', 'definition', 'name'});

      await repo.rename('cs-1', 'New name');
      expect(adapter.requests.last.method, 'PATCH');
      expect(adapter.requests.last.data, {'name': 'New name'});

      await repo.duplicate('cs-1');
      expect(adapter.requests.last.uri.path, endsWith('/me/custom-strategies/cs-1/clone'));

      await repo.delete('cs-1');
      expect(adapter.requests.last.method, 'DELETE');
      expect(adapter.requests.last.uri.path, endsWith('/me/custom-strategies/cs-1'));
      expect(adapter.requests.where((r) => r.uri.path.endsWith('/validate')), isEmpty, reason: '/validate costs quota; never called');
    });

    test('summary / detail parsing: key, kind, version, times, definition, valid', () {
      final d = CustomStrategyDetail.fromJson(readJson(version: 4, valid: false))!;
      expect(d.summary.key, 'custom:cs-1');
      expect(d.summary.isBuilder, isTrue);
      expect(d.summary.version, 4);
      expect(d.summary.updatedAt, DateTime.utc(2026, 12, 13, 10, 5));
      expect(d.valid, isFalse);
      expect(d.definition!.sides, RuleSides.both);
      expect(d.definition!.category, 'mean_reversion');
      final composite = CustomStrategyDetail.fromJson(readJson(kind: 'composite', definition: {'schema_version': 1, 'mode': 'all', 'members': []}))!;
      expect(composite.summary.isBuilder, isFalse);
      expect(isCustomStrategyKey('custom:cs-1'), isTrue);
      expect(isCustomStrategyKey('ma_crossover'), isFalse);
    });

    test('schema: indicators, ops, price fields, categories and limits from the catalog', () {
      expect(_catalog.ops, RuleOp.values);
      expect(_catalog.priceFields, contains('hlc3'));
      expect(_catalog.categories, ['trend', 'mean_reversion', 'breakout', 'momentum']);
      expect(_catalog.maxConditions, 50);
      expect(_catalog.shiftMax, 100);
      expect(_catalog.barsMin, 1);
      expect(_catalog.barsMax, 50);
      final macd = _catalog.indicator('macd')!;
      expect(macd.outputRequired, isTrue);
      expect(macd.outputs, ['macd', 'signal', 'histogram']);
      expect(macd.param('fast')!.isInteger, isTrue);
      expect(_catalog.indicator('bollinger')!.param('std')!.isInteger, isFalse);
    });

    test('backtest run keeps the user strategy name from config.strategy.name', () {
      final run = BacktestRun.fromJson(backtestJson(
        strategyKey: 'custom:cs-1',
        config: const {'initial_capital': 10000.0, 'strategy': {'name': 'RSI dip', 'kind': 'builder', 'version': 1}},
      ))!;
      expect(run.strategyName, 'RSI dip');
      expect(BacktestRun.fromJson(backtestJson())!.strategyName, isNull);
    });
  });

  group('rule rows <-> server JSON (R7d)', () {
    test('stored definition round trips; defaults (shift 0, multiplier 1) are left out on save', () {
      final def = BuilderDefinition.fromJson(rsiEmaDefinition())!;
      expect(def.editable, isTrue);
      expect(def.buy!.join, RuleJoin.all);
      expect(def.sell!.join, RuleJoin.any);
      expect(def.buy!.conditions.first, RuleCondition(op: RuleOp.lt, a: const RuleOperand.indicator('rsi', params: {'length': 14}, output: 'rsi'), b: _n(30)));
      final json = def.toJson();
      expect(json['schema_version'], 1);
      expect(json['strength'], 'fixed');
      expect(json['category'], 'mean_reversion');
      expect((json['buy'] as Map)['all'], [
        {
          'left': {'type': 'indicator', 'name': 'rsi', 'params': {'length': 14}, 'output': 'rsi'},
          'op': '<',
          'right': {'type': 'constant', 'value': 30.0},
        },
        {
          'left': {'type': 'price', 'field': 'close'},
          'op': '>',
          'right': {'type': 'indicator', 'name': 'ema', 'params': {'length': 200}, 'output': 'ema'},
        },
      ]);
      expect(BuilderDefinition.fromJson(json), def);
    });

    test('every operator has the right JSON shape', () {
      for (final op in [RuleOp.gt, RuleOp.lt, RuleOp.gte, RuleOp.lte, RuleOp.crossesAbove, RuleOp.crossesBelow]) {
        final c = RuleCondition(op: op, a: _rsi(), b: _n(50));
        expect(c.toJson().keys, ['left', 'op', 'right']);
        expect(c.toJson()['op'], op.api);
        expect(RuleCondition.fromJson(c.toJson()), c);
      }
      final between = RuleCondition(op: RuleOp.between, a: _rsi(), lower: _n(40), upper: _n(60));
      expect(between.toJson().keys, ['op', 'value', 'lower', 'upper']);
      expect(RuleCondition.fromJson(between.toJson()), between);
      final rising = RuleCondition(op: RuleOp.rising, a: _ema(50), bars: 5);
      expect(rising.toJson(), {'op': 'rising', 'value': _ema(50).toJson(), 'bars': 5});
      expect(RuleCondition.fromJson(rising.toJson()), rising);
      expect(RuleCondition.fromJson({'op': 'falling', 'value': _rsi().toJson(), 'bars': 2})!.op, RuleOp.falling);
      expect(RuleCondition.fromJson({'op': 'equals', 'left': _rsi().toJson(), 'right': _n(1).toJson()}), isNull, reason: 'unknown op');
    });

    test('AND / OR groups; compare with a number or with another indicator; shift and multiplier', () {
      final group = RuleGroup(join: RuleJoin.any, children: [
        RuleCondition(op: RuleOp.crossesAbove, a: _close, b: _ema()),
        RuleCondition(op: RuleOp.gt, a: _rsi(), b: _n(70)),
      ]);
      expect(group.toJson().keys, ['any']);
      expect(RuleGroup.fromJson(group.toJson()), group);
      final withNumber = RuleCondition(op: RuleOp.gt, a: _rsi(), b: _n(70));
      final withIndicator = RuleCondition(op: RuleOp.gt, a: _rsi(7), b: _rsi(21));
      expect((withNumber.toJson()['right'] as Map)['type'], 'constant');
      expect((withIndicator.toJson()['right'] as Map)['type'], 'indicator');
      const shifted = RuleOperand.price('close', shift: 1, multiplier: 1.02);
      expect(shifted.toJson(), {'type': 'price', 'field': 'close', 'shift': 1, 'multiplier': 1.02});
      expect(RuleOperand.fromJson(shifted.toJson()), shifted);
    });

    test('nested groups load but are not editable in the app', () {
      final nested = BuilderDefinition.fromJson({
        'schema_version': 1,
        'buy': {
          'all': [
            RuleCondition(op: RuleOp.lt, a: _rsi(), b: _n(30)).toJson(),
            {
              'any': [
                RuleCondition(op: RuleOp.gt, a: _close, b: _ema()).toJson(),
                RuleCondition(op: RuleOp.rising, a: _ema(), bars: 3).toJson(),
              ],
            },
          ],
        },
        'category': 'trend',
      })!;
      expect(nested.editable, isFalse);
      expect(nested.conditionCount, 3);
      expect(plainRuleText(definitionSentences(_en, nested).single),
          'Buy when RSI 14 is below 30 and (Close is above EMA 200 or EMA 200 is rising over 3 candles)');
    });
  });

  group('sentences EN + AR (R7d)', () {
    test('English: readable rows, groups and sides', () {
      final def = BuilderDefinition.fromJson(rsiEmaDefinition())!;
      expect(definitionSentences(_en, def, catalog: _catalog), [
        'Buy when RSI 14 is below 30 and Close is above EMA 200',
        'Sell when RSI 14 is above 70',
      ]);
      expect(conditionSentence(_en, RuleCondition(op: RuleOp.crossesAbove, a: _rsi(), b: _n(30))), 'RSI 14 crosses above 30');
      expect(conditionSentence(_en, RuleCondition(op: RuleOp.between, a: _rsi(), lower: _n(40), upper: _n(60))), 'RSI 14 is between 40 and 60');
      expect(conditionSentence(_en, RuleCondition(op: RuleOp.falling, a: _ema(50), bars: 1)), 'EMA 50 is falling over 1 candle');
      expect(
        conditionSentence(_en, const RuleCondition(op: RuleOp.lt, a: _close, b: RuleOperand.indicator('bollinger', params: {'length': 20, 'std': 2}, output: 'lower')), catalog: _catalog),
        contains('Bollinger 20, 2'),
      );
      expect(operandText(_en, const RuleOperand.price('close', shift: 1)), 'Close, 1 candle ago');
      expect(operandText(_en, const RuleOperand.price('close', multiplier: 1.5)), '1.5 × Close');
      expect(operandText(_en, const RuleOperand.indicator('future_thing')), startsWith('future_thing'), reason: 'unknown names shown as sent');
    });

    test('Arabic: translated names, Arabic joiners, isolated operands for RTL', () {
      final def = BuilderDefinition.fromJson(rsiEmaDefinition())!;
      final lines = definitionSentences(_ar, def, catalog: _catalog);
      expect(lines.first, startsWith('شراء عندما'));
      expect(lines.first, contains(' و '));
      expect(lines.first, contains('\u2068'), reason: 'operands isolated so numbers keep their place in RTL');
      expect(plainRuleText(lines.last), startsWith('بيع عندما'));
      expect(plainRuleText(conditionSentence(_ar, RuleCondition(op: RuleOp.lt, a: _rsi(), b: _n(30)))), 'RSI 14 أدنى من 30');
      expect(plainRuleText(conditionSentence(_ar, RuleCondition(op: RuleOp.rising, a: _ema(), bars: 2))), contains('شمعتين'));
      expect(groupSentence(_ar, RuleGroup(join: RuleJoin.any, children: [
        RuleCondition(op: RuleOp.gt, a: _rsi(), b: _n(70)),
        RuleCondition(op: RuleOp.lt, a: _rsi(), b: _n(30)),
      ])), contains(' أو '));
      expect(ruleCategoryLabel(_ar, 'mean_reversion'), isNot('mean_reversion'));
      expect(plainRuleText(conditionSentence(_en, RuleCondition(op: RuleOp.lt, a: _rsi(), b: _n(30)))), conditionSentence(_en, RuleCondition(op: RuleOp.lt, a: _rsi(), b: _n(30))),
          reason: 'no isolates in English');
    });
  });

  group('client validation and server errors (R7d)', () {
    BuilderDefinition def({List<RuleCondition>? buy, String? category = 'trend'}) =>
        BuilderDefinition(buy: RuleGroup(join: RuleJoin.all, children: buy ?? [RuleCondition(op: RuleOp.lt, a: _rsi(), b: _n(30))]), category: category);

    test('name, type and empty sides', () {
      expect(validateCustomStrategy(name: 'Dip', definition: def(), catalog: _catalog), isEmpty);
      expect(validateCustomStrategy(name: '  ', definition: def(), catalog: _catalog)['name']!.kind, RuleErrorKind.required);
      expect(validateCustomStrategy(name: 'x' * 61, definition: def(), catalog: _catalog)['name']!.kind, RuleErrorKind.tooLong);
      expect(validateCustomStrategy(name: 'rsi DIP', definition: def(), catalog: _catalog, takenNames: ['RSI dip'])['name']!.kind, RuleErrorKind.nameTaken);
      expect(validateCustomStrategy(name: 'Dip', definition: def(category: null), catalog: _catalog)['category']!.kind, RuleErrorKind.required);
      expect(validateCustomStrategy(name: 'Dip', definition: def(buy: []), catalog: _catalog)['buy']!.kind, RuleErrorKind.noConditions);
      expect(validateCustomStrategy(name: 'Dip', definition: const BuilderDefinition(category: 'trend'), catalog: _catalog)['buy']!.kind, RuleErrorKind.noConditions);
    });

    test('schema limits on each row: params, output, macd fast < slow, shift, bars, between, max conditions', () {
      Map<String, RuleFieldError> errs(RuleCondition c) => validateCustomStrategy(name: 'Dip', definition: def(buy: [c]), catalog: _catalog);
      expect(errs(RuleCondition(op: RuleOp.lt, a: _rsi(0), b: _n(30)))['buy.all[0].left.params.length']!.kind, RuleErrorKind.outOfRange);
      expect(errs(RuleCondition(op: RuleOp.gt, a: const RuleOperand.indicator('macd'), b: _n(0)))['buy.all[0].left.output']!.kind, RuleErrorKind.outputRequired);
      expect(
        errs(RuleCondition(op: RuleOp.gt, a: const RuleOperand.indicator('macd', params: {'fast': 30, 'slow': 26}, output: 'macd'), b: _n(0)))['buy.all[0].left.params.fast']!.kind,
        RuleErrorKind.fastNotBelowSlow,
      );
      expect(errs(RuleCondition(op: RuleOp.gt, a: const RuleOperand.price('close', shift: 101), b: _n(0)))['buy.all[0].left.shift']!.kind, RuleErrorKind.outOfRange);
      expect(errs(RuleCondition(op: RuleOp.gt, a: const RuleOperand.price('close', multiplier: 0), b: _n(0)))['buy.all[0].left.multiplier']!.kind, RuleErrorKind.outOfRange);
      expect(errs(RuleCondition(op: RuleOp.rising, a: _ema(), bars: 51))['buy.all[0].bars']!.kind, RuleErrorKind.outOfRange);
      expect(errs(RuleCondition(op: RuleOp.between, a: _rsi(), lower: _n(60), upper: _n(40)))['buy.all[0].lower']!.kind, RuleErrorKind.lowerAboveUpper);
      expect(errs(RuleCondition(op: RuleOp.gt, a: const RuleOperand.indicator('nope'), b: _n(0)))['buy.all[0].left.name']!.kind, RuleErrorKind.unknownIndicator);
      final many = [for (var i = 0; i < 51; i++) RuleCondition(op: RuleOp.lt, a: _rsi(), b: _n(30))];
      expect(validateCustomStrategy(name: 'Dip', definition: def(buy: many), catalog: _catalog)['']!.kind, RuleErrorKind.tooManyConditions);
    });

    test('422 maps to the exact field path; 400 limit, 409 name / version / composite', () {
      final e = _unprocessable(['body', 'definition', 'buy', 'all', 1, 'right', 'params', 'length'], 'Input should be less than or equal to 1000');
      expect(e.fieldPaths, {'definition.buy.all[1].right.params.length': 'Input should be less than or equal to 1000'});
      final mapped = serverFieldErrors(e);
      expect(mapped.keys, ['buy.all[1].right.params.length']);
      expect(mapped.values.single.kind, RuleErrorKind.server);
      expect(errorsUnder(mapped, 'buy.all[1]'), hasLength(1));
      expect(errorsUnder(mapped, 'buy.all[0]'), isEmpty);
      expect(serverFieldErrors(_unprocessable(['body', 'name'], 'String should have at most 60 characters')).keys, ['name']);
      expect(serverFieldErrors(const ApiException(ApiErrorKind.conflict, statusCode: 409)), isEmpty);

      expect(customLimitFrom(ApiException.fromResponse(400, body: const {'detail': 'At most 5 custom strategies for your role'})), 5);
      expect(customLimitFrom(ApiException.fromResponse(400, body: const {'detail': 'Something else'})), isNull);
      expect(isNameTakenError(ApiException.fromResponse(409, body: const {'detail': 'You already have a custom strategy with this name'})), isTrue);
      expect(isVersionConflict(ApiException.fromResponse(409, body: const {'detail': 'The strategy was changed by another client; reload and retry'})), isTrue);
      expect(isUsedByCompositeError(ApiException.fromResponse(409, body: const {'detail': 'Strategy is used by composite strategy X'})), isTrue);
    });

    test('limit per role: trader 5, others 50', () {
      expect(customStrategyLimitForRole(UserRole.trader), 5);
      expect(customStrategyLimitForRole(UserRole.analyst), 50);
      expect(customStrategyLimitForRole(UserRole.admin), 50);
    });
  });

  group('My strategies in the lab (R7d)', () {
    testWidgets('list: name, rule summary, edited time, count of the limit; the 6 built-ins stay in the picker', (tester) async {
      final (custom, lab) = await _pump(tester);
      await scrollTo(tester, find.text('RSI dip'));
      expect(find.text('1 of 5 strategies'), findsOneWidget);
      final card = _card('RSI dip');
      expect(find.descendant(of: card, matching: find.textContaining('Buy when RSI 14 is below 30 and Close is above EMA 200')), findsOneWidget);
      expect(find.descendant(of: card, matching: find.textContaining('Edited ')), findsOneWidget);
      expect(custom.calls, containsAll(['list', 'get:cs-1']));
      // الجاهزة بحالها: المختارة جاهزة والإشارة بإعداداتها
      expect(lab.previews.first.key, isNot(startsWith('custom:')));
      final sem = tester.getSemantics(card);
      expect(sem.label, contains('RSI dip'));
      expect(sem.label, contains('Buy when RSI 14 is below 30'));
      expect(sem.getSemanticsData().customSemanticsActionIds, isNotEmpty);
    });

    testWidgets('empty: calm card + Create strategy; a trader with 5 sees the limit and Create disabled', (tester) async {
      await _pump(tester, custom: FakeCustomStrategiesRepository());
      await scrollTo(tester, find.text('No strategies of your own yet'));
      expect(find.text('0 of 5 strategies'), findsOneWidget);
      expect(tester.widget<AppButton>(find.widgetWithText(AppButton, 'Create strategy')).onPressed, isNotNull);
    });

    testWidgets('limit reached: message and Create disabled', (tester) async {
      await _pump(tester, custom: FakeCustomStrategiesRepository(strategies: [for (var i = 0; i < 5; i++) readJson(id: 'cs-$i', name: 'S$i')]));
      await scrollTo(tester, find.widgetWithText(AppButton, 'Create strategy'));
      expect(find.text('5 of 5 strategies'), findsOneWidget);
      expect(find.text('You’ve reached the limit of 5 strategies. Delete one to create another.'), findsOneWidget);
      expect(tester.widget<AppButton>(find.widgetWithText(AppButton, 'Create strategy')).onPressed, isNull);
    });

    testWidgets('error with Try again', (tester) async {
      final custom = FakeCustomStrategiesRepository(listError: const ApiException(ApiErrorKind.server, statusCode: 500));
      await _pump(tester, custom: custom);
      await scrollTo(tester, find.text('Couldn’t load your strategies.'));
      custom.listError = null;
      custom.strategies.add(readJson());
      await tester.tap(find.widgetWithText(AppButton, 'Try again'));
      await tester.pumpAndSettle();
      expect(find.text('RSI dip'), findsWidgets);
    });

    testWidgets('use: the card selects it; preview and Run backtest send custom:<id> with params {}; past backtest shows its name', (tester) async {
      final lab = FakeStrategyLabRepository(previewReply: previewJson(lastBar: _lastBar, signals: [(_lastBar, 'buy', 'rule')]))
        ..list.add(backtestJson(id: 'bt-old', strategyKey: 'custom:cs-1', headline: const {'total_return_pct': 1.0, 'trades': 2}));
      final (_, l) = await _pump(tester, lab: lab);
      await scrollTo(tester, find.text('RSI dip').last);
      await tester.tap(find.descendant(of: _card('RSI dip'), matching: find.text('RSI dip')));
      await tester.pumpAndSettle();
      expect(l.previews.last.key, 'custom:cs-1');
      expect(l.previews.last.params, isEmpty);
      expect(find.text('My strategy'), findsWidgets);
      expect(find.text('In use'), findsOneWidget);
      // القواعد مكان الإعدادات
      expect(find.text('RULES'), findsOneWidget);

      await scrollTo(tester, find.widgetWithText(AppButton, 'Run backtest'));
      await tester.tap(find.widgetWithText(AppButton, 'Run backtest'));
      await tester.pump();
      await tester.pump();
      expect(l.created.last.strategyKey, 'custom:cs-1');
      expect(l.created.last.params, isEmpty);
      await tester.pumpAndSettle();
      expect(find.textContaining('RSI dip'), findsWidgets);
    });

    testWidgets('a past backtest of a deleted strategy shows the stored name, else "Custom strategy"', (tester) async {
      final lab = FakeStrategyLabRepository(previewReply: previewJson(lastBar: _lastBar))
        ..list.add(backtestJson(id: 'bt-x', strategyKey: 'custom:gone', headline: const {'total_return_pct': 1.0, 'trades': 2}));
      await _pump(tester, lab: lab, custom: FakeCustomStrategiesRepository());
      expect(find.text('Custom strategy'), findsOneWidget);
    });

    testWidgets('delete with Undo: hidden at once, no DELETE until the snackbar ends, Undo never re-creates', (tester) async {
      final (custom, _) = await _pump(tester);
      await _menu(tester, 'RSI dip', 'Delete');
      expect(_card('RSI dip'), findsNothing);
      expect(find.text('Strategy deleted'), findsOneWidget);
      expect(custom.deleted, isEmpty);
      await tester.tap(find.text('Undo'));
      await tester.pumpAndSettle();
      expect(_card('RSI dip'), findsOneWidget);
      expect(custom.deleted, isEmpty);
      expect(_count(custom, 'create'), 0, reason: 'Undo restores the row, never re-creates');

      await _menu(tester, 'RSI dip', 'Delete');
      expect(custom.deleted, isEmpty);
      await tester.pump(const Duration(seconds: 10));
      await tester.pumpAndSettle();
      expect(custom.deleted, ['cs-1']);
      expect(_count(custom, 'create'), 0);
      expect(_card('RSI dip'), findsNothing);
    });

    testWidgets('delete: going to the background sends the pending DELETE now', (tester) async {
      final (custom, _) = await _pump(tester);
      await _menu(tester, 'RSI dip', 'Delete');
      final active = _container(tester).read(appActiveProvider.notifier) as _Active;
      active.set(false);
      await tester.pump();
      expect(custom.deleted, ['cs-1']);
      active.set(true);
      await tester.pump(const Duration(seconds: 10));
      await tester.pumpAndSettle();
      expect(custom.deleted, ['cs-1'], reason: 'sent once');
    });

    testWidgets('rename and duplicate', (tester) async {
      final (custom, _) = await _pump(tester);
      await _menu(tester, 'RSI dip', 'Rename');
      await tester.enterText(find.byType(TextField).last, 'Gold dip');
      await tester.tap(find.widgetWithText(TextButton, 'Save'));
      await tester.pumpAndSettle();
      expect(custom.calls, contains('rename:cs-1'));
      expect(find.text('Gold dip'), findsWidgets);
      await _menu(tester, 'Gold dip', 'Duplicate');
      expect(custom.calls, contains('clone:cs-1'));
      expect(find.text('2 of 5 strategies'), findsOneWidget);
    });

    testWidgets('offline: list stays, actions disabled with a clear line, no requests; reconnect = one refresh', (tester) async {
      final net = FakeConnectivitySource();
      final (custom, _) = await _pump(tester, net: net);
      final lists = _count(custom, 'list');
      await _go(tester, net, NetworkStatus.offline);
      await scrollTo(tester, find.text('You’re offline. Creating, editing and deleting strategies needs a connection.'));
      expect(_card('RSI dip'), findsOneWidget);
      expect(tester.widget<AppButton>(find.widgetWithText(AppButton, 'Create strategy')).onPressed, isNull);
      final more = find.descendant(of: _card('RSI dip'), matching: find.byTooltip('More actions'));
      await tester.tap(more);
      await tester.pumpAndSettle();
      expect(tester.widget<PopupMenuItem<int>>(find.ancestor(of: find.text('Delete'), matching: find.byType(PopupMenuItem<int>))).enabled, isFalse);
      await tester.tapAt(Offset.zero);
      await tester.pumpAndSettle();
      await tester.pump(const Duration(minutes: 2));
      expect(_count(custom, 'list'), lists);

      await _go(tester, net, NetworkStatus.online);
      await tester.pump(kLabRefreshDebounce);
      await tester.pumpAndSettle();
      expect(_count(custom, 'list'), lists + 1);
      await tester.pump(const Duration(seconds: 30));
      expect(_count(custom, 'list'), lists + 1, reason: 'no loop');
    });

    testWidgets('offline from the start: calm line, no request', (tester) async {
      final net = FakeConnectivitySource(NetworkStatus.offline);
      final (custom, _) = await _pump(tester, net: net);
      await scrollTo(tester, find.text('You’re offline. Your strategies will load when you’re back online.'));
      expect(_count(custom, 'list'), 0);
    });
  });

  group('create / edit (R7d)', () {
    Future<void> openNew(WidgetTester tester) async {
      await scrollTo(tester, find.widgetWithText(AppButton, 'Create strategy'));
      await tester.tap(find.widgetWithText(AppButton, 'Create strategy'));
      await tester.pumpAndSettle();
      expect(find.text('New strategy'), findsOneWidget);
    }

    Future<void> addDefaultCondition(WidgetTester tester) async {
      await scrollTo(tester, find.widgetWithText(AppButton, 'Add condition').first);
      await tester.tap(find.widgetWithText(AppButton, 'Add condition').first);
      await tester.pumpAndSettle();
      expect(find.text('RSI 14 is below 30'), findsWidgets);
      await scrollTo(tester, find.widgetWithText(AppButton, 'Done'));
      await tester.tap(find.widgetWithText(AppButton, 'Done'));
      await tester.pumpAndSettle();
    }

    testWidgets('create: client checks first, then POST with the exact body; it becomes the lab selection', (tester) async {
      final (custom, lab) = await _pump(tester, custom: FakeCustomStrategiesRepository());
      await openNew(tester);
      await scrollTo(tester, find.widgetWithText(AppButton, 'Save strategy'));
      await tester.tap(find.widgetWithText(AppButton, 'Save strategy'));
      await tester.pumpAndSettle();
      expect(find.text('Check the highlighted fields.'), findsOneWidget);
      expect(find.text('Required'), findsWidgets);
      expect(find.text('Choose a type.'), findsOneWidget);
      expect(_count(custom, 'create'), 0, reason: 'nothing sent while the form has errors');

      await scrollTo(tester, find.widgetWithText(TextField, 'Name'));
      await tester.enterText(find.widgetWithText(TextField, 'Name'), 'My dip');
      await tester.tap(find.widgetWithText(ChoiceChip, 'Mean reversion'));
      await addDefaultCondition(tester);
      // صف الشرط بيقرأ جملته
      expect(tester.getSemantics(find.byType(ConditionRow)).label, contains('RSI 14 is below 30'));
      expect(find.text('Buy when RSI 14 is below 30'), findsOneWidget, reason: 'summary at the top');
      await scrollTo(tester, find.widgetWithText(AppButton, 'Save strategy'));
      await tester.tap(find.widgetWithText(AppButton, 'Save strategy'));
      await tester.pumpAndSettle();

      expect(custom.created.single, {
        'name': 'My dip',
        'kind': 'builder',
        'definition': {
          'schema_version': 1,
          'buy': {
            'all': [
              {'left': {'type': 'indicator', 'name': 'rsi', 'params': {'length': 14}}, 'op': '<', 'right': {'type': 'constant', 'value': 30.0}},
            ],
          },
          'strength': 'fixed',
          'category': 'mean_reversion',
        },
      });
      expect(find.text('New strategy'), findsNothing);
      expect(find.text('Strategy saved'), findsOneWidget);
      expect(lab.previews.last.key, startsWith('custom:'));
    });

    testWidgets('both sides, OR, reorder and remove rows', (tester) async {
      final (custom, _) = await _pump(tester, custom: FakeCustomStrategiesRepository());
      await openNew(tester);
      await tester.enterText(find.widgetWithText(TextField, 'Name'), 'Both');
      await tester.tap(find.widgetWithText(ChoiceChip, 'Trend following'));
      await tester.tap(find.widgetWithText(ChoiceChip, 'Both'));
      await tester.pumpAndSettle();
      expect(find.text('Sell when'), findsOneWidget);
      await addDefaultCondition(tester);
      await addDefaultCondition(tester);
      // تعديل الصف التاني لـ RSI > 70
      await tester.tap(find.byType(ConditionRow).at(1));
      await tester.pumpAndSettle();
      await tester.enterText(find.widgetWithText(TextFormField, 'Number'), '70');
      await tester.pumpAndSettle();
      expect(find.text('RSI 14 is below 70'), findsOneWidget);
      await scrollTo(tester, find.widgetWithText(AppButton, 'Done'));
      await tester.tap(find.widgetWithText(AppButton, 'Done'));
      await tester.pumpAndSettle();
      await tester.tap(find.widgetWithText(ChoiceChip, 'Any is true (OR)').first);
      await tester.pumpAndSettle();
      expect(find.text('OR'), findsOneWidget);
      // نقل الصف التاني لفوق
      final row2 = find.byType(ConditionRow).at(1);
      await tester.tap(find.descendant(of: row2, matching: find.byTooltip('More actions')));
      await tester.pumpAndSettle();
      await tester.tap(find.text('Move up').last);
      await tester.pumpAndSettle();
      // البيع: شرط واحد
      await scrollTo(tester, find.widgetWithText(AppButton, 'Add condition').last);
      await tester.tap(find.widgetWithText(AppButton, 'Add condition').last);
      await tester.pumpAndSettle();
      await scrollTo(tester, find.widgetWithText(AppButton, 'Done'));
      await tester.tap(find.widgetWithText(AppButton, 'Done'));
      await tester.pumpAndSettle();
      await scrollTo(tester, find.widgetWithText(AppButton, 'Save strategy'));
      await tester.tap(find.widgetWithText(AppButton, 'Save strategy'));
      await tester.pumpAndSettle();
      final def = custom.created.single['definition'] as Map;
      final buy = (def['buy'] as Map)['any'] as List;
      expect((buy.first as Map)['right'], {'type': 'constant', 'value': 70.0});
      expect(buy, hasLength(2));
      expect((def['sell'] as Map)['all'], hasLength(1));
    });

    testWidgets('condition sheet: number vs indicator, ops with their fields, range errors under the field', (tester) async {
      await _pump(tester, custom: FakeCustomStrategiesRepository());
      await openNew(tester);
      await scrollTo(tester, find.widgetWithText(AppButton, 'Add condition').first);
      await tester.tap(find.widgetWithText(AppButton, 'Add condition').first);
      await tester.pumpAndSettle();
      // الطرف التاني مؤشر
      await tester.tap(find.widgetWithText(ChoiceChip, 'Indicator').last);
      await tester.pumpAndSettle();
      expect(find.text('RSI 14 is below RSI 14'), findsOneWidget);
      // طول برّا الحد
      await tester.enterText(find.widgetWithText(TextFormField, 'Length').first, '0');
      await scrollTo(tester, find.widgetWithText(AppButton, 'Done'));
      await tester.tap(find.widgetWithText(AppButton, 'Done'));
      await tester.pumpAndSettle();
      expect(find.text(_en.labParamErrRange('1', '1000')), findsOneWidget, reason: 'error under the Length field');
      expect(find.byType(ConditionRow), findsNothing, reason: 'sheet stays open with the error');
      expect(find.widgetWithText(AppButton, 'Done'), findsOneWidget);
    });

    testWidgets('server 422 lands on the exact row; 409 name lands on the name field', (tester) async {
      final custom = FakeCustomStrategiesRepository()
        ..saveError = _unprocessable(['body', 'definition', 'buy', 'all', 0, 'left', 'params', 'length'], 'Input should be less than or equal to 500');
      await _pump(tester, custom: custom);
      await openNew(tester);
      await tester.enterText(find.widgetWithText(TextField, 'Name'), 'Dip');
      await tester.tap(find.widgetWithText(ChoiceChip, 'Trend following'));
      await addDefaultCondition(tester);
      await scrollTo(tester, find.widgetWithText(AppButton, 'Save strategy'));
      await tester.tap(find.widgetWithText(AppButton, 'Save strategy'));
      await tester.pumpAndSettle();
      expect(find.text('Input should be less than or equal to 500'), findsOneWidget);
      expect(tester.getSemantics(find.byType(ConditionRow)).label, contains('Input should be less than or equal to 500'));

      custom.saveError = ApiException.fromResponse(409, body: const {'detail': 'You already have a custom strategy with this name'});
      await tester.tap(find.widgetWithText(AppButton, 'Save strategy'));
      await tester.pumpAndSettle();
      expect(find.text('You already have a strategy with this name.'), findsOneWidget);
    });

    testWidgets('server 400 limit shows the limit message', (tester) async {
      final custom = FakeCustomStrategiesRepository()..saveError = ApiException.fromResponse(400, body: const {'detail': 'At most 5 custom strategies for your role'});
      await _pump(tester, custom: custom);
      await openNew(tester);
      await tester.enterText(find.widgetWithText(TextField, 'Name'), 'Dip');
      await tester.tap(find.widgetWithText(ChoiceChip, 'Trend following'));
      await addDefaultCondition(tester);
      await scrollTo(tester, find.widgetWithText(AppButton, 'Save strategy'));
      await tester.tap(find.widgetWithText(AppButton, 'Save strategy'));
      await tester.pumpAndSettle();
      expect(find.text('You’ve reached the limit of 5 strategies. Delete one to create another.'), findsOneWidget);
    });

    testWidgets('unsaved-changes guard on back: Keep editing stays, Discard leaves; nothing sent', (tester) async {
      final (custom, _) = await _pump(tester, custom: FakeCustomStrategiesRepository());
      await openNew(tester);
      // بلا تغيير = رجوع عادي
      await tester.tap(find.byType(BackButton));
      await tester.pumpAndSettle();
      expect(find.text('New strategy'), findsNothing);
      await openNew(tester);
      await tester.enterText(find.widgetWithText(TextField, 'Name'), 'Half done');
      await tester.pump();
      await tester.tap(find.byType(BackButton));
      await tester.pumpAndSettle();
      expect(find.text('Your changes to this strategy will be lost.'), findsOneWidget);
      await tester.tap(find.text('Keep editing'));
      await tester.pumpAndSettle();
      expect(find.text('New strategy'), findsOneWidget);
      await tester.tap(find.byType(BackButton));
      await tester.pumpAndSettle();
      await tester.tap(find.text('Discard'));
      await tester.pumpAndSettle();
      expect(find.text('New strategy'), findsNothing);
      expect(_count(custom, 'create'), 0);
    });

    testWidgets('edit: loads the rules, PUT with the version; 409 version = reload banner', (tester) async {
      final (custom, _) = await _pump(tester);
      await _menu(tester, 'RSI dip', 'Edit rules');
      expect(find.text('Edit strategy'), findsOneWidget);
      expect(find.byType(ConditionRow), findsNWidgets(3));
      expect(find.text('RSI 14 is below 30'), findsOneWidget);
      await tester.enterText(find.widgetWithText(TextField, 'Name'), 'RSI dip 2');
      custom.saveError = ApiException.fromResponse(409, body: const {'detail': 'The strategy was changed by another client; reload and retry'});
      await scrollTo(tester, find.widgetWithText(AppButton, 'Save strategy'));
      await tester.tap(find.widgetWithText(AppButton, 'Save strategy'));
      await tester.pumpAndSettle();
      expect(find.widgetWithText(AppButton, 'Reload'), findsOneWidget);
      custom.saveError = null;
      await tester.tap(find.widgetWithText(AppButton, 'Save strategy'));
      await tester.pumpAndSettle();
      expect(custom.replaced.single.version, 1);
      expect(custom.replaced.single.name, 'RSI dip 2');
      expect((custom.replaced.single.definition['sell'] as Map).keys, ['any']);
      expect(find.text('Edit strategy'), findsNothing);
    });

    testWidgets('editor offline: Save disabled with a clear line; no request', (tester) async {
      final net = FakeConnectivitySource();
      final (custom, _) = await _pump(tester, net: net, custom: FakeCustomStrategiesRepository());
      await openNew(tester);
      await _go(tester, net, NetworkStatus.offline);
      await scrollTo(tester, find.widgetWithText(AppButton, 'Save strategy'));
      expect(tester.widget<AppButton>(find.widgetWithText(AppButton, 'Save strategy')).onPressed, isNull);
      expect(find.text('You’re offline. Saving needs a connection; your changes stay here.'), findsOneWidget);
      expect(_count(custom, 'create'), 0);
    });

    testWidgets('a nested rule is listed and usable but not editable here', (tester) async {
      final nested = readJson(definition: {
        'schema_version': 1,
        'buy': {
          'all': [
            RuleCondition(op: RuleOp.lt, a: _rsi(), b: _n(30)).toJson(),
            {'any': [RuleCondition(op: RuleOp.gt, a: _close, b: _ema()).toJson(), RuleCondition(op: RuleOp.lt, a: _close, b: _ema(50)).toJson()]},
          ],
        },
        'category': 'trend',
      });
      await _pump(tester, custom: FakeCustomStrategiesRepository(strategies: [nested]));
      final more = find.descendant(of: _card('RSI dip'), matching: find.byTooltip('More actions'));
      await scrollTo(tester, more);
      await tester.tap(more);
      await tester.pumpAndSettle();
      expect(tester.widget<PopupMenuItem<int>>(find.ancestor(of: find.text('Edit rules'), matching: find.byType(PopupMenuItem<int>))).enabled, isFalse);
      expect(tester.widget<PopupMenuItem<int>>(find.ancestor(of: find.text('Use in lab'), matching: find.byType(PopupMenuItem<int>))).enabled, isTrue);
    });
  });

  group('Arabic, dark, large text (R7d)', () {
    testWidgets('lab list + editor in Arabic RTL, dark, text scale 2.0: no overflow', (tester) async {
      useLargeText(tester);
      await _pump(tester, locale: 'ar', theme: 'dark');
      await scrollTo(tester, find.text('RSI dip'));
      expect(find.text('استراتيجياتي'.toUpperCase()), findsWidgets);
      expect(find.text('1 من 5 استراتيجيات'), findsOneWidget);
      expect(Directionality.of(tester.element(find.text('RSI dip').first)), TextDirection.rtl);
      await scrollTo(tester, find.widgetWithText(AppButton, 'إنشاء استراتيجية'));
      await tester.tap(find.widgetWithText(AppButton, 'إنشاء استراتيجية'));
      await tester.pumpAndSettle();
      expect(find.text('استراتيجية جديدة'), findsOneWidget);
      await scrollTo(tester, find.widgetWithText(AppButton, 'إضافة شرط').first);
      await tester.tap(find.widgetWithText(AppButton, 'إضافة شرط').first);
      await tester.pumpAndSettle();
      await scrollTo(tester, find.widgetWithText(AppButton, 'تم'));
      await tester.tap(find.widgetWithText(AppButton, 'تم'));
      await tester.pumpAndSettle();
      expect(find.byType(ConditionRow), findsOneWidget);
      expect(tester.takeException(), isNull);
    });

    testWidgets('English light, text scale 2.0: list and editor fit', (tester) async {
      useLargeText(tester);
      await _pump(tester);
      await scrollTo(tester, find.text('RSI dip'));
      await _menu(tester, 'RSI dip', 'Edit rules');
      expect(find.byType(ConditionRow), findsNWidgets(3));
      expect(tester.takeException(), isNull);
      expect(find.byType(CustomStrategyEditorScreen), findsOneWidget);
    });
  });
}
