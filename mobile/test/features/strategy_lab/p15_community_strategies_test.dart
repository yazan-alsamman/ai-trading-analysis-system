// Prompt 15: «استراتيجيات المجتمع» + التحقق على الخادم: العقد (الطلبات
// والقراءة)، صفحات المعرض، النسخ + خطأ الحد، ربط مسارات `/validate` بالشرط /
// الحقل، الحفظ المعطّل لحد التعديل، الخادم ما بيرد = الفحص المحلي، مفتاح
// المشاركة حسب الدور. ولا خادم حقيقي.

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';

import 'package:trading_app/app/router/app_routes.dart';
import 'package:trading_app/core/data/network_status.dart';
import 'package:trading_app/core/network/api_exception.dart';
import 'package:trading_app/core/theme/theme_mode_provider.dart';
import 'package:trading_app/core/widgets/app_button.dart';
import 'package:trading_app/features/strategy_lab/data/custom_strategies_repository.dart';
import 'package:trading_app/features/strategy_lab/models/custom_strategy_models.dart';
import 'package:trading_app/features/strategy_lab/view_models/strategy_lab_providers.dart';
import 'package:trading_app/features/strategy_lab/views/community_strategies_screen.dart';
import 'package:trading_app/features/strategy_lab/views/custom_strategy_editor_screen.dart';
import 'package:trading_app/l10n/app_localizations.dart';
import 'package:trading_app/models/user_model.dart';

import '../../helpers/fake_ai_setups.dart';
import '../../helpers/fake_api.dart';
import '../../helpers/fake_custom_strategies.dart';
import '../../helpers/fake_strategy_lab.dart';
import '../../helpers/test_app.dart';

final _en = AppLocalizations(const Locale('en'));
final _lastBar = DateTime.utc(2026, 10, 21, 13);

Future<FakeCustomStrategiesRepository> _pump(
  WidgetTester tester, {
  FakeCustomStrategiesRepository? custom,
  FakeConnectivitySource? net,
  String route = AppRoutes.communityStrategies,
  String locale = 'en',
  String theme = 'light',
  UserRole role = UserRole.trader,
  List<Override> extra = const [],
}) async {
  final c = custom ?? FakeCustomStrategiesRepository(public: [publicJson()]);
  final lab = FakeStrategyLabRepository(previewReply: previewJson(lastBar: _lastBar, signals: [(_lastBar, 'buy', 'rule')]));
  usePhoneSize(tester, height: 3000);
  await tester.pumpWidget(await testScope(
    TestApp(initialRoute: route),
    locale: locale,
    role: role,
    prefs: {themeModeStorageKey: theme},
    overrides: [
      ...aiSetupsOverrides(FakeAiSetupsServer(), real: const {'XAU/USD': kTestGoldId}),
      ...strategyLabOverrides(lab, custom: c),
      if (net != null) connectivityOverride(net),
      ...extra,
    ],
  ));
  await tester.pumpAndSettle();
  return c;
}

int _count(FakeCustomStrategiesRepository repo, String call) => repo.calls.where((c) => c == call).length;

Finder _save() => find.widgetWithText(AppButton, 'Save strategy');

Future<void> _tapSave(WidgetTester tester) async {
  await scrollTo(tester, _save());
  await tester.tap(_save());
  await tester.pumpAndSettle();
}

/// محرّر جديد: اسم + نوع + شرط افتراضي (RSI 14 < 30)
Future<void> _fillNew(WidgetTester tester) async {
  await tester.enterText(find.widgetWithText(TextField, 'Name'), 'My dip');
  await tester.tap(find.widgetWithText(ChoiceChip, 'Mean reversion'));
  await scrollTo(tester, find.widgetWithText(AppButton, 'Add condition').first);
  await tester.tap(find.widgetWithText(AppButton, 'Add condition').first);
  await tester.pumpAndSettle();
  await scrollTo(tester, find.widgetWithText(AppButton, 'Done'));
  await tester.tap(find.widgetWithText(AppButton, 'Done'));
  await tester.pumpAndSettle();
}

void main() {
  group('contract (Prompt 15)', () {
    test('public list, public clone, validate, create with visibility and PATCH visibility', () async {
      final adapter = FakeApiAdapter((o) {
        final p = o.uri.path;
        if (p.endsWith('/custom-strategies/public')) {
          return FakeReply(200, {'items': [publicJson(), publicJson(id: 'pub-2', kind: 'composite')], 'total': 45, 'limit': 20, 'offset': 20});
        }
        if (p.endsWith('/validate')) return FakeReply(200, validateJson(errors: [('buy.all[0].left.params.length', 'length must be between 1 and 1000, got 0')]));
        if (p.endsWith('/public/pub-1/clone')) return FakeReply(201, readJson(id: 'cs-7', name: 'Gold dip'));
        if (o.method == 'PATCH') return FakeReply(200, readJson(visibility: 'public'));
        return FakeReply(201, readJson(id: 'cs-9', visibility: 'public'));
      });
      final repo = ApiCustomStrategiesRepository(fakeApiClient(adapter));
      final def = BuilderDefinition.fromJson(rsiEmaDefinition())!;

      final page = await repo.publicList(offset: 20);
      expect(adapter.requests.last.method, 'GET');
      expect(adapter.requests.last.uri.queryParameters, {'limit': '20', 'offset': '20'});
      expect(page.items, hasLength(2));
      expect(page.nextOffset, 22);
      expect(page.hasMore, isTrue);
      final first = page.items.first;
      expect(first.key, 'custom:pub-1');
      expect(first.author.displayName, 'Lina Haddad');
      expect(first.author.role, 'expert');
      expect(first.definition!.sides, RuleSides.both);
      expect(first.updatedAt, DateTime.utc(2026, 12, 20, 9, 30));
      expect(page.items.last.isBuilder, isFalse);
      expect(page.items.last.memberCount, 2);

      final v = await repo.validate(def, id: 'cs-1');
      final post = adapter.requests.last;
      expect(post.method, 'POST');
      expect(post.uri.path, endsWith('/custom-strategies/validate'));
      expect((post.data as Map).keys.toSet(), {'kind', 'definition', 'id'});
      expect((post.data as Map)['kind'], 'builder');
      expect(v.valid, isFalse);
      expect(v.errors.keys, ['buy.all[0].left.params.length']);
      await repo.validate(def);
      expect((adapter.requests.last.data as Map).containsKey('id'), isFalse);

      final copy = await repo.clonePublic('pub-1');
      expect(adapter.requests.last.method, 'POST');
      expect(adapter.requests.last.uri.path, endsWith('/custom-strategies/public/pub-1/clone'));
      expect(copy.summary.id, 'cs-7');

      final made = await repo.create(name: 'Dip', definition: def, visibility: kVisibilityPublic);
      expect((adapter.requests.last.data as Map)['visibility'], 'public');
      expect(made.summary.isPublic, isTrue);

      await repo.setVisibility('cs-1', kVisibilityPrivate);
      expect(adapter.requests.last.method, 'PATCH');
      expect(adapter.requests.last.data, {'visibility': 'private'});
    });

    test('validate: valid reply, first error per path, missing body = server error', () {
      final ok = StrategyValidation.fromJson(validateJson());
      expect(ok.valid, isTrue);
      expect(ok.history, 216);
      final bad = StrategyValidation.fromJson({
        'valid': false,
        'errors': [
          {'path': 'sell.any[0].left.output', 'loc': ['sell', 'any', 0, 'left', 'output'], 'message': 'required: macd has several outputs'},
          {'path': 'sell.any[0].left.output', 'loc': [], 'message': 'second'},
        ],
        'history': null,
      });
      expect(bad.valid, isFalse);
      expect(bad.errors['sell.any[0].left.output']!.message, 'required: macd has several outputs');
      expect(() => StrategyValidation.fromJson('nope'), throwsA(isA<ApiException>()));
    });

    test('error paths land on the condition, the side, or the general line', () {
      final def = BuilderDefinition.fromJson(rsiEmaDefinition())!; // buy.all[2 rows], sell.any[1 row]
      RuleFieldError e(String m) => RuleFieldError(RuleErrorKind.server, message: m);
      final placed = placeValidationErrors({
        'buy.all[1].right.params.length': e('length out of range'),
        'sell.any[0].left.output': e('output required'),
        'sell.any[4].left': e('no such row'),
        'buy.all': e('too deep'),
        'category': e('bad category'),
        'strength': e('bad strength'),
        'schema_version': e('bad version'),
      }, def);
      expect(placed['buy.all[1].right.params.length']!.message, 'length out of range');
      expect(placed['sell.any[0].left.output']!.message, 'output required');
      expect(placed.containsKey('sell.any[4].left'), isFalse);
      expect(placed['sell']!.message, 'no such row');
      expect(placed['buy']!.message, 'too deep');
      expect(placed['category']!.message, 'bad category');
      expect(placed['']!.message, 'bad strength\nbad version');
    });

    test('unreachable = offline, timeout, 5xx, 429; a 4xx is not', () {
      expect(isValidationUnreachable(const ApiException(ApiErrorKind.network)), isTrue);
      expect(isValidationUnreachable(const ApiException(ApiErrorKind.timeout)), isTrue);
      expect(isValidationUnreachable(const ApiException(ApiErrorKind.server, statusCode: 503)), isTrue);
      expect(isValidationUnreachable(const ApiException(ApiErrorKind.rateLimited, statusCode: 429)), isTrue);
      expect(isValidationUnreachable(const ApiException(ApiErrorKind.forbidden, statusCode: 403)), isFalse);
    });

    test('copy errors: 400 limit, offline, 404', () {
      expect(communityCopyErrorText(_en, ApiException.fromResponse(400, body: const {'detail': 'At most 5 custom strategies for your role'})),
          'You’ve reached the maximum number of strategies');
      expect(communityCopyErrorText(_en, const ApiException(ApiErrorKind.network)), 'Copying needs a connection.');
      expect(communityCopyErrorText(_en, const ApiException(ApiErrorKind.notFound, statusCode: 404)), 'This strategy is no longer shared.');
    });
  });

  group('gallery (Prompt 15)', () {
    testWidgets('one entry under My strategies opens the gallery', (tester) async {
      await _pump(tester, route: AppRoutes.strategyLab);
      final entry = find.text('Community strategies');
      await scrollTo(tester, entry);
      expect(entry, findsOneWidget);
      await tester.tap(entry);
      await tester.pumpAndSettle();
      expect(find.byType(CommunityStrategiesScreen), findsOneWidget);
    });

    testWidgets('row: name, author, role badge, rule summary, updated time, copy button', (tester) async {
      await _pump(tester, custom: FakeCustomStrategiesRepository(public: [publicJson(), publicJson(id: 'pub-2', name: 'Combo', role: 'trader', author: 'Omar', kind: 'composite')]));
      expect(find.text('Gold dip'), findsOneWidget);
      expect(find.text('By Lina Haddad'), findsOneWidget);
      expect(find.text('Expert'), findsOneWidget, reason: 'the trader row has no badge');
      expect(find.textContaining('Buy when RSI 14 is below 30 and Close is above EMA 200'), findsOneWidget);
      expect(find.text('Combined strategy (2 members)'), findsOneWidget);
      expect(find.textContaining('Updated '), findsNWidgets(2));
      expect(find.widgetWithText(AppButton, 'Copy to my strategies'), findsNWidgets(2));
      final sem = tester.getSemantics(find.text('Gold dip')).label;
      expect(sem, contains('Lina Haddad, Expert'));
    });

    testWidgets('paging: the next page loads near the end; a failed page shows Try again', (tester) async {
      final custom = FakeCustomStrategiesRepository(public: [for (var i = 0; i < 25; i++) publicJson(id: 'p$i', name: 'S$i')])
        ..publicMoreError = const ApiException(ApiErrorKind.server, statusCode: 500);
      await _pump(tester, custom: custom);
      expect(custom.publicPages.first, (limit: 20, offset: 0));
      await scrollTo(tester, find.text('Couldn’t load more strategies.'));
      expect(custom.publicPages.last.offset, 20);
      custom.publicMoreError = null;
      await tester.tap(find.widgetWithText(AppButton, 'Try again'));
      await tester.pumpAndSettle();
      await scrollTo(tester, find.text('S24'));
      expect(find.text('S24'), findsOneWidget);
      expect(find.text('Couldn’t load more strategies.'), findsNothing);
      expect(_count(custom, 'public:20'), 2);
      expect(_count(custom, 'public:40'), 0, reason: 'no request past the total');
    });

    testWidgets('empty, error with retry, offline and 503 states', (tester) async {
      var custom = await _pump(tester, custom: FakeCustomStrategiesRepository());
      expect(find.text('No community strategies yet'), findsOneWidget);

      custom = FakeCustomStrategiesRepository(public: [publicJson()])..publicError = const ApiException(ApiErrorKind.server, statusCode: 500);
      await _pump(tester, custom: custom);
      expect(find.text('Couldn’t load community strategies.'), findsOneWidget);
      custom.publicError = null;
      await tester.tap(find.widgetWithText(AppButton, 'Try again'));
      await tester.pumpAndSettle();
      expect(find.text('Gold dip'), findsOneWidget);

      await _pump(tester, custom: FakeCustomStrategiesRepository()..publicError = ApiException.fromResponse(503, body: const {'detail': 'down'}));
      expect(find.text('Temporarily unavailable'), findsOneWidget);

      await _pump(tester, custom: FakeCustomStrategiesRepository()..publicError = ApiException.fromResponse(429, body: const {'detail': 'slow'}, headers: null));
      expect(find.textContaining('Too many'), findsOneWidget);
    });

    testWidgets('offline from the start: calm state, no request', (tester) async {
      final offline = FakeCustomStrategiesRepository(public: [publicJson()]);
      final device = FakeConnectivitySource(NetworkStatus.offline);
      await _pump(tester, custom: offline, extra: offlineFromStart(device));
      expect(find.text('Community strategies will load when you’re back online.'), findsOneWidget);
      expect(_count(offline, 'public:0'), 0, reason: 'offline = no request');
      device.emit(NetworkStatus.online);
      await tester.pump();
      await tester.pump(kLabRefreshDebounce + const Duration(milliseconds: 50));
      await tester.pumpAndSettle();
      expect(find.text('Gold dip'), findsOneWidget, reason: 'back online = one load');
    });

    testWidgets('copy: private copy in My strategies, snackbar with Open to the editor', (tester) async {
      final custom = await _pump(tester);
      await tester.tap(find.widgetWithText(AppButton, 'Copy to my strategies'));
      await tester.pumpAndSettle();
      expect(custom.calls, contains('clonePublic:pub-1'));
      expect(find.text('Strategy copied to your strategies'), findsOneWidget);
      expect(custom.strategies.single['cloned_from'], 'pub-1');
      await tester.tap(find.widgetWithText(SnackBarAction, 'Open'));
      await tester.pumpAndSettle();
      expect(find.byType(CustomStrategyEditorScreen), findsOneWidget);
      expect(find.text('Edit strategy'), findsOneWidget);
    });

    testWidgets('copy over the limit: the limit message; the role limit updates', (tester) async {
      final custom = FakeCustomStrategiesRepository(public: [publicJson()])
        ..cloneError = ApiException.fromResponse(400, body: const {'detail': 'At most 5 custom strategies for your role'});
      await _pump(tester, custom: custom);
      await tester.tap(find.widgetWithText(AppButton, 'Copy to my strategies'));
      await tester.pumpAndSettle();
      expect(find.text('You’ve reached the maximum number of strategies'), findsOneWidget);
      expect(custom.strategies, isEmpty);
    });

    testWidgets('Arabic RTL, dark, text scale 2.0: rows fit, Western digits', (tester) async {
      useLargeText(tester);
      await _pump(tester, locale: 'ar', theme: 'dark', custom: FakeCustomStrategiesRepository(public: [publicJson(), publicJson(id: 'pub-2', kind: 'composite')]));
      expect(find.text('استراتيجيات المجتمع'), findsOneWidget);
      expect(find.text('من Lina Haddad'), findsNWidgets(2));
      expect(find.text('خبير'), findsNWidgets(2));
      expect(find.text('استراتيجية مركّبة (عدد الأعضاء: 2)'), findsOneWidget);
      expect(find.widgetWithText(AppButton, 'نسخ إلى استراتيجياتي'), findsNWidgets(2));
      expect(Directionality.of(tester.element(find.text('Gold dip').first)), TextDirection.rtl);
      final updated = tester.widgetList<Text>(find.textContaining('آخر تحديث')).map((t) => t.data!).join();
      expect(RegExp('[٠-٩]').hasMatch(updated), isFalse);
      expect(tester.takeException(), isNull);
    });
  });

  group('builder validation (Prompt 15)', () {
    testWidgets('local checks first; then /validate; an error path lands on its row with the message; Save off until edited', (tester) async {
      final custom = FakeCustomStrategiesRepository()
        ..validateReply = validateJson(errors: [('buy.all[0].left.params.length', 'length must be between 1 and 500, got 14')]);
      await _pump(tester, custom: custom, route: AppRoutes.customStrategyNew);
      await _tapSave(tester);
      expect(_count(custom, 'validate'), 0, reason: 'local errors stop before the server');

      await _fillNew(tester);
      await _tapSave(tester);
      expect(_count(custom, 'validate'), 1);
      expect(custom.validated.single['kind'], 'builder');
      expect(custom.validated.single.containsKey('id'), isFalse);
      expect(_count(custom, 'create'), 0);
      expect(find.text('length must be between 1 and 500, got 14'), findsOneWidget);
      expect(tester.getSemantics(find.byType(ConditionRow)).label, contains('length must be between 1 and 500, got 14'));
      expect(find.text('The server check found problems. Fix the highlighted fields to save.'), findsOneWidget);
      expect(tester.widget<AppButton>(_save()).onPressed, isNull);

      // the sheet highlights the field with the server message
      await tester.tap(find.byType(ConditionRow));
      await tester.pumpAndSettle();
      expect(find.text('length must be between 1 and 500, got 14'), findsWidgets);
      await tester.enterText(find.widgetWithText(TextFormField, 'Number'), '25');
      await tester.pumpAndSettle();
      await scrollTo(tester, find.widgetWithText(AppButton, 'Done'));
      await tester.tap(find.widgetWithText(AppButton, 'Done'));
      await tester.pumpAndSettle();
      expect(tester.widget<AppButton>(_save()).onPressed, isNotNull, reason: 'the rejected definition changed');

      custom.validateReply = null;
      await _tapSave(tester);
      expect(_count(custom, 'validate'), 2);
      expect(_count(custom, 'create'), 1);
      expect(find.text('Strategy saved'), findsOneWidget);
    });

    testWidgets('server unreachable: saves on the local check and says so', (tester) async {
      final custom = FakeCustomStrategiesRepository()..validateError = const ApiException(ApiErrorKind.timeout);
      await _pump(tester, custom: custom, route: AppRoutes.customStrategyNew);
      await _fillNew(tester);
      await _tapSave(tester);
      expect(_count(custom, 'create'), 1);
      expect(find.textContaining('Couldn’t check on the server; the local check was used.'), findsOneWidget);
    });

    testWidgets('a 4xx from /validate is shown and nothing is saved', (tester) async {
      final custom = FakeCustomStrategiesRepository()
        ..validateError = ApiException.fromResponse(403, body: const {'detail': 'Not allowed'});
      await _pump(tester, custom: custom, route: AppRoutes.customStrategyNew);
      await _fillNew(tester);
      await _tapSave(tester);
      expect(_count(custom, 'create'), 0);
      expect(find.text('Not allowed'), findsOneWidget);
    });

    testWidgets('edit sends the strategy id to /validate (cycle check)', (tester) async {
      final custom = FakeCustomStrategiesRepository(strategies: [readJson()]);
      await _pump(tester, custom: custom, route: AppRoutes.customStrategyEdit('cs-1'));
      await tester.enterText(find.widgetWithText(TextField, 'Name'), 'RSI dip 2');
      await _tapSave(tester);
      expect(custom.validated.single['id'], 'cs-1');
      expect(custom.replaced.single.name, 'RSI dip 2');
    });
  });

  group('share with the community (Prompt 15)', () {
    testWidgets('a trader sees no toggle; nothing about visibility is sent', (tester) async {
      final custom = FakeCustomStrategiesRepository();
      await _pump(tester, custom: custom, route: AppRoutes.customStrategyNew);
      expect(find.text('Share with the community'), findsNothing);
      await _fillNew(tester);
      await _tapSave(tester);
      expect(custom.created.single.containsKey('visibility'), isFalse);
    });

    testWidgets('an analyst: off by default (server default); on = public on create', (tester) async {
      final custom = FakeCustomStrategiesRepository();
      await _pump(tester, custom: custom, route: AppRoutes.customStrategyNew, role: UserRole.analyst);
      final toggle = find.widgetWithText(SwitchListTile, 'Share with the community');
      await scrollTo(tester, toggle);
      expect(tester.widget<SwitchListTile>(toggle).value, isFalse);
      expect(find.text('Other users can see and copy this strategy.'), findsOneWidget);
      await _fillNew(tester);
      await scrollTo(tester, toggle);
      await tester.tap(toggle);
      await tester.pumpAndSettle();
      await _tapSave(tester);
      expect(custom.created.single['visibility'], 'public');
    });

    testWidgets('edit: loads the flag; turning it off sends PATCH after PUT', (tester) async {
      final custom = FakeCustomStrategiesRepository(strategies: [readJson(visibility: 'public')]);
      await _pump(tester, custom: custom, route: AppRoutes.customStrategyEdit('cs-1'), role: UserRole.expert);
      final toggle = find.widgetWithText(SwitchListTile, 'Share with the community');
      await scrollTo(tester, toggle);
      expect(tester.widget<SwitchListTile>(toggle).value, isTrue);
      await tester.tap(toggle);
      await tester.pumpAndSettle();
      await _tapSave(tester);
      expect(custom.calls, containsAllInOrder(['validate', 'replace:cs-1', 'visibility:cs-1']));
      expect(custom.visibilityChanges.single, (id: 'cs-1', visibility: 'private'));
      expect(find.text('Strategy saved'), findsOneWidget);
    });
  });
}
