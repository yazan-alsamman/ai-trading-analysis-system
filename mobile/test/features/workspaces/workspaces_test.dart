import 'dart:convert';

import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:trading_app/core/database/user_cache_guard.dart';
import 'package:trading_app/core/network/api_exception.dart';
import 'package:trading_app/features/markets/models/market_models.dart';
import 'package:trading_app/features/markets/view_models/market_view_model.dart';
import 'package:trading_app/features/workspaces/data/workspaces_repository.dart';
import 'package:trading_app/features/workspaces/models/chart_setup.dart';
import 'package:trading_app/features/workspaces/view_models/workspace_sync_view_model.dart';
import 'package:trading_app/l10n/app_localizations.dart';

import '../../helpers/fake_api.dart';
import '../../helpers/fake_workspaces.dart';

const _gold = 'XAU/USD';

Map<String, Object?> _panel(Map<String, Object?> state, [int i = 0]) =>
    (state['panels']! as List)[i] as Map<String, Object?>;

List<Map<String, Object?>> _indicators(Map<String, Object?> state) =>
    [for (final i in _panel(state)['indicators']! as List) i as Map<String, Object?>];

void main() {
  test('l10n: workspace strings in en and ar (same keys, Western digits)', () {
    const keys = ['workspaceLabel', 'workspacePickerTitle', 'workspacePickerNote', 'workspaceDefault'];
    expect(AppLocalizations.keysFor('en'), containsAll(keys));
    expect(AppLocalizations.keysFor('ar'), containsAll(keys));
    expect(AppLocalizations.keysFor('en'), AppLocalizations.keysFor('ar'));
  });

  group('mapping (first panel → Home chart)', () {
    test('reads timeframe, chart type and the indicators the app can show', () {
      final setup = readChartSetup(webState(timeframe: '4h', chartType: 'area'));
      expect(setup.timeframe, Timeframe.h4);
      expect(setup.chartType, ChartType.area);
      // ema + rsi known; stoch (web only) ignored
      expect(setup.indicators, {ChartIndicator.ema, ChartIndicator.rsi});
    });

    test('unsupported values are ignored (5m, heikin_ashi, hidden indicators)', () {
      final setup = readChartSetup(webState(timeframe: '5m', chartType: 'heikin_ashi', indicators: [
        {'id': 'a', 'name': 'macd', 'params': {}, 'visible': false},
        {'id': 'b', 'name': 'bollinger', 'params': {}},
        {'id': 'c', 'name': 'supertrend', 'params': {}},
      ]));
      expect(setup.timeframe, isNull);
      expect(setup.chartType, isNull);
      expect(setup.indicators, {ChartIndicator.bollinger});
    });

    test('no panels → nothing to apply', () {
      expect(readChartSetup({'panels': []}), const ChartSetup());
      expect(readChartSetup({}), const ChartSetup());
    });

    test('maps every app indicator to the server name and the params the app draws', () {
      expect({for (final i in ChartIndicator.values) workspaceIndicatorName(i)},
          {'sma', 'ema', 'bollinger', 'rsi', 'macd'});
      expect(workspaceIndicatorParams(ChartIndicator.ema), {'length': 50});
      expect(workspaceIndicatorParams(ChartIndicator.macd), {'fast': 12, 'slow': 26, 'signal': 9});
    });
  });

  group('applyChartChange (round trip keeps everything else)', () {
    test('only the changed fields of the first panel change; unknown fields stay', () {
      final before = webState();
      final snapshot = jsonEncode(before);
      final after = applyChartChange(
        before,
        const ChartChange(timeframe: Timeframe.d1, indicators: {ChartIndicator.sma: true, ChartIndicator.rsi: false}),
      );
      // the input is never touched
      expect(jsonEncode(before), snapshot);
      expect(_panel(after)['timeframe'], '1d');
      expect(_panel(after)['chart_type'], 'candles');
      final names = [for (final i in _indicators(after)) i['name']];
      expect(names, ['ema', 'stoch', 'sma']);
      // ema kept with the web's params and colour
      expect(_indicators(after).first, {'id': 'i1', 'name': 'ema', 'params': {'length': 20}, 'visible': true, 'color': '#2962FF'});
      // everything else is byte-for-byte the same
      String strip(Map<String, Object?> s) {
        final copy = jsonDecode(jsonEncode(s)) as Map<String, Object?>;
        final p = (copy['panels']! as List).first as Map;
        p.remove('timeframe');
        p.remove('indicators');
        return jsonEncode(copy);
      }
      expect(strip(after), strip(before));
      expect(after['future_field'], {'kept': true});
      expect(_panel(after, 1), _panel(before, 1));
      expect(_panel(after)['drawings'], _panel(before)['drawings']);
    });

    test('new indicator gets an id unused anywhere in the workspace', () {
      final state = webState(indicators: [
        {'id': 'm-macd-1', 'name': 'stoch', 'params': {}},
      ]);
      final after = applyChartChange(state, const ChartChange(indicators: {ChartIndicator.macd: true}));
      final added = _indicators(after).last;
      expect(added['name'], 'macd');
      expect(added['id'], 'm-macd-2');
      expect(added['visible'], true);
    });

    test('turning on a hidden web indicator makes it visible instead of adding one', () {
      final state = webState(indicators: [
        {'id': 'x', 'name': 'rsi', 'params': {'length': 21}, 'visible': false},
      ]);
      final after = applyChartChange(state, const ChartChange(indicators: {ChartIndicator.rsi: true}));
      expect(_indicators(after), [
        {'id': 'x', 'name': 'rsi', 'params': {'length': 21}, 'visible': true},
      ]);
    });

    test('turning off removes every entry of that indicator (two EMAs)', () {
      final state = webState(indicators: [
        {'id': 'a', 'name': 'ema', 'params': {'length': 20}},
        {'id': 'b', 'name': 'ema', 'params': {'length': 50}},
        {'id': 'c', 'name': 'stoch', 'params': {}},
      ]);
      final after = applyChartChange(state, const ChartChange(indicators: {ChartIndicator.ema: false}));
      expect([for (final i in _indicators(after)) i['id']], ['c']);
    });

    test('at the 10-indicator limit nothing is added', () {
      final state = webState(indicators: [
        for (var i = 0; i < kWorkspaceMaxIndicators; i++) {'id': 'k$i', 'name': 'stoch', 'params': {}},
      ]);
      final after = applyChartChange(state, const ChartChange(indicators: {ChartIndicator.sma: true}));
      expect(_indicators(after), hasLength(kWorkspaceMaxIndicators));
    });

    test('ChartChange.between / then keep only what changed, latest wins', () {
      const a = MarketViewState();
      final b = a.copyWith(timeframe: Timeframe.m15, indicators: {ChartIndicator.sma});
      final change = ChartChange.between(a, b);
      expect(change, const ChartChange(timeframe: Timeframe.m15, indicators: {ChartIndicator.sma: true}));
      expect(ChartChange.between(a, a).isEmpty, isTrue);
      final merged = change.then(const ChartChange(timeframe: Timeframe.h4, indicators: {ChartIndicator.sma: false}));
      expect(merged, const ChartChange(timeframe: Timeframe.h4, indicators: {ChartIndicator.sma: false}));
    });
  });

  group('ApiWorkspacesRepository', () {
    test('list, get (state kept raw) and put body', () async {
      final adapter = FakeApiAdapter((o) {
        if (o.method == 'GET' && o.uri.path.endsWith('/me/workspaces')) {
          return const FakeReply(200, [
            {'id': 'w1', 'name': 'Main', 'position': 0, 'is_default': true, 'version': 7, 'panel_count': 2, 'is_shared': false, 'updated_at': '2026-10-16T09:12:03Z'},
            {'id': 'w2', 'name': 'Scalping', 'position': 1, 'is_default': false, 'version': 1},
            {'name': 'broken'},
          ]);
        }
        if (o.method == 'GET') {
          return FakeReply(200, {'id': 'w1', 'name': 'Main', 'is_default': true, 'version': 7, 'schema_version': 1, 'state': webState(), 'unavailable_instrument_ids': []});
        }
        final body = o.data as Map;
        return FakeReply(200, {'id': 'w1', 'name': 'Main', 'is_default': true, 'version': (body['version'] as int) + 1, 'state': body['state']});
      });
      final repo = ApiWorkspacesRepository(fakeApiClient(adapter));

      final list = await repo.list();
      expect([for (final w in list) (w.id, w.name, w.isDefault, w.version)], [('w1', 'Main', true, 7), ('w2', 'Scalping', false, 1)]);

      final ws = await repo.get('w1');
      expect(ws.version, 7);
      expect(jsonEncode(ws.state), jsonEncode(webState()));

      final saved = await repo.put('w1', state: ws.state, version: 7);
      expect(saved.version, 8);
      final sent = adapter.to('/me/workspaces/w1').last;
      expect(sent.method, 'PUT');
      expect((sent.data as Map)['version'], 7);
      expect(jsonEncode((sent.data as Map)['state']), jsonEncode(webState()));
    });

    test('409 → conflict, 503 → server, 404 → notFound, bad body → server', () async {
      var reply = const FakeReply(409, {'detail': 'Workspace was changed by another client; reload it and apply your change again', 'current_version': 8});
      final repo = ApiWorkspacesRepository(fakeApiClient(FakeApiAdapter((_) => reply)));
      await expectLater(repo.put('w1', state: const {}, version: 7), throwsA(isA<ApiException>().having((e) => e.kind, 'kind', ApiErrorKind.conflict)));
      reply = const FakeReply(503, {'detail': 'unavailable'});
      await expectLater(repo.list(), throwsA(isA<ApiException>().having((e) => e.kind, 'kind', ApiErrorKind.server)));
      reply = const FakeReply(404, {'detail': 'Not found'});
      await expectLater(repo.get('x'), throwsA(isA<ApiException>().having((e) => e.kind, 'kind', ApiErrorKind.notFound)));
      reply = const FakeReply(200, {'id': 'w1'});
      await expectLater(repo.get('w1'), throwsA(isA<ApiException>().having((e) => e.kind, 'kind', ApiErrorKind.server)));
    });
  });

  group('WorkspaceSyncViewModel', () {
    late FakeWorkspacesServer server;
    late ProviderContainer container;

    ProviderContainer make({String owner = 'u1'}) {
      final c = ProviderContainer(overrides: [
        cacheOwnerProvider.overrideWithValue(owner),
        workspacesRepositoryProvider.overrideWithValue(server),
        workspaceSaveDelayProvider.overrideWithValue(const Duration(milliseconds: 5)),
      ]);
      addTearDown(c.dispose);
      c.listen(workspaceSyncProvider(_gold), (_, __) {});
      return c;
    }

    MarketViewModel market() => container.read(marketViewModelProvider(_gold).notifier);
    WorkspaceSyncState sync() => container.read(workspaceSyncProvider(_gold));
    Future<void> settle() => Future<void>.delayed(const Duration(milliseconds: 30));

    setUp(() {
      server = FakeWorkspacesServer([
        fakeWorkspace(state: webState(timeframe: '4h', chartType: 'line')),
        fakeWorkspace(id: 'w2', name: 'Scalping', isDefault: false, version: 1, state: webState(timeframe: '1m', indicators: [])),
      ]);
    });

    test('opens the default workspace and applies its first panel to the chart', () async {
      container = make();
      await settle();
      expect(sync().available, isTrue);
      expect(sync().activeName, 'Main');
      final view = container.read(marketViewModelProvider(_gold));
      expect(view.timeframe, Timeframe.h4);
      expect(view.chartType, ChartType.line);
      expect(view.indicators, {ChartIndicator.ema, ChartIndicator.rsi});
      // applying is not a user change: no PUT
      expect(server.puts, isEmpty);
    });

    test('user changes are debounced into one PUT that keeps everything else', () async {
      container = make();
      await settle();
      market().setTimeframe(Timeframe.m15);
      market().toggleIndicator(ChartIndicator.macd);
      await settle();
      expect(server.puts, hasLength(1));
      final put = server.puts.single;
      expect(put.version, 3);
      expect(_panel(put.state)['timeframe'], '15m');
      expect(_panel(put.state)['chart_type'], 'line');
      expect([for (final i in _indicators(put.state)) i['name']], ['ema', 'rsi', 'stoch', 'macd']);
      expect(put.state['future_field'], {'kept': true});
      expect(_panel(put.state)['drawings'], _panel(webState())['drawings']);
      expect(server.byId('w1').version, 4);

      // the next save uses the new version
      market().setChartType(ChartType.candles);
      await settle();
      expect(server.puts.last.version, 4);
    });

    test('409: reloads and re-applies the change on top of the other device\'s state', () async {
      container = make();
      await settle();
      server
        ..conflictsAhead = 1
        ..onConflict = (s, id) {
          // the web added a drawing and changed panel 2 meanwhile
          final next = webState(timeframe: '4h', chartType: 'line');
          ((next['panels']! as List)[1] as Map)['timeframe'] = '1d';
          s.serverEdit(id, next);
        };
      market().setTimeframe(Timeframe.d1);
      await settle();
      expect(server.puts, hasLength(2));
      expect(server.puts.last.version, 4);
      final saved = server.byId('w1');
      expect(saved.version, 5);
      expect(_panel(saved.state)['timeframe'], '1d');
      expect((((saved.state['panels']! as List)[1]) as Map)['timeframe'], '1d');
    });

    test('409 twice: keeps the local choice quietly, no third try', () async {
      container = make();
      await settle();
      server.conflictsAhead = 2;
      market().setTimeframe(Timeframe.m1);
      await settle();
      expect(server.puts, hasLength(2));
      expect(container.read(marketViewModelProvider(_gold)).timeframe, Timeframe.m1);
      expect(sync().available, isTrue);
    });

    test('offline save keeps the change pending and sends it with the next one', () async {
      container = make();
      await settle();
      server.failWith = const ApiException(ApiErrorKind.network);
      market().setTimeframe(Timeframe.m1);
      await settle();
      server.failWith = null;
      market().toggleIndicator(ChartIndicator.sma);
      await settle();
      final put = server.puts.last;
      expect(_panel(put.state)['timeframe'], '1m');
      expect([for (final i in _indicators(put.state)) i['name']], contains('sma'));
    });

    test('503 / feature off: not available, chart keeps its local settings, no PUT', () async {
      server.failWith = const ApiException(ApiErrorKind.server, statusCode: 503);
      container = make();
      await settle();
      expect(sync().available, isFalse);
      market().setTimeframe(Timeframe.m15);
      await settle();
      expect(container.read(marketViewModelProvider(_gold)).timeframe, Timeframe.m15);
      expect(server.puts, isEmpty);
    });

    test('signed out: nothing is requested', () async {
      container = make(owner: '');
      await settle();
      expect(sync().available, isFalse);
      expect(server.gets, 0);
    });

    test('select switches workspace and applies its panel', () async {
      container = make();
      await settle();
      await container.read(workspaceSyncProvider(_gold).notifier).select('w2');
      expect(sync().activeId, 'w2');
      expect(container.read(marketViewModelProvider(_gold)).timeframe, Timeframe.m1);
      expect(container.read(marketViewModelProvider(_gold)).indicators, isEmpty);
      expect(server.puts, isEmpty);
    });
  });
}
