import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:trading_app/features/home/views/home_screen.dart';
import 'package:trading_app/features/markets/models/market_models.dart';
import 'package:trading_app/features/workspaces/data/workspaces_repository.dart';
import 'package:trading_app/features/workspaces/view_models/workspace_sync_view_model.dart';

import '../../helpers/fake_workspaces.dart';
import '../../helpers/test_app.dart';

FakeWorkspacesServer _server() => FakeWorkspacesServer([
      fakeWorkspace(state: webState(timeframe: '4h')),
      fakeWorkspace(id: 'w2', name: 'Scalping', isDefault: false, version: 1, state: webState(timeframe: '1m', indicators: [])),
    ]);

List<Override> _on(FakeWorkspacesServer server) => [
      workspacesRepositoryProvider.overrideWith((ref) => server),
      workspaceSaveDelayProvider.overrideWithValue(const Duration(milliseconds: 10)),
    ];

bool _selected(WidgetTester tester, Timeframe tf) =>
    tester.widget<ChoiceChip>(find.ancestor(of: find.text(tf.label), matching: find.byType(ChoiceChip))).selected;

Future<void> _openIndicators(WidgetTester tester, String label) async {
  await scrollTo(tester, find.text(label).first);
  await tester.tap(find.text(label).first);
  await tester.pumpAndSettle();
}

void main() {
  for (final locale in ['en', 'ar']) {
    final rtl = locale == 'ar';
    final indicators = rtl ? 'المؤشرات' : 'Indicators';
    final label = rtl ? 'مساحة العمل: Main' : 'Workspace: Main';

    testWidgets('Home applies the default workspace; picker in the indicators sheet switches ($locale)', (tester) async {
      usePhoneSize(tester, height: 2400);
      final server = _server();
      await tester.pumpWidget(await testScope(const TestApp(home: HomeScreen()), locale: locale, overrides: _on(server)));
      await settleMocks(tester);
      expect(_selected(tester, Timeframe.h4), isTrue);

      await _openIndicators(tester, indicators);
      expect(find.text(label), findsOneWidget);
      await tester.tap(find.text(label));
      await tester.pumpAndSettle();
      expect(find.text(rtl ? 'مساحات العمل' : 'Workspaces'), findsOneWidget);
      expect(find.text(rtl ? 'الافتراضية' : 'Default'), findsOneWidget);
      await tester.tap(find.text('Scalping'));
      await settleMocks(tester);
      expect(find.text(rtl ? 'مساحة العمل: Scalping' : 'Workspace: Scalping'), findsOneWidget);
      // close the indicators sheet: the chart now shows the other workspace's timeframe
      await tester.tap(find.text(rtl ? 'تم' : 'Done'));
      await tester.pumpAndSettle();
      expect(_selected(tester, Timeframe.m1), isTrue);
      expect(server.puts, isEmpty);
    });
  }

  testWidgets('a timeframe tap on Home is saved to the workspace (debounced)', (tester) async {
    usePhoneSize(tester, height: 2400);
    final server = _server();
    await tester.pumpWidget(await testScope(const TestApp(home: HomeScreen()), overrides: _on(server)));
    await settleMocks(tester);
    await tester.tap(find.text(Timeframe.m15.label));
    await tester.pump();
    await tester.pump(const Duration(milliseconds: 50));
    await tester.pumpAndSettle();
    expect(server.puts, hasLength(1));
    final panel = (server.puts.single.state['panels']! as List).first as Map;
    expect(panel['timeframe'], '15m');
    expect(server.puts.single.state['future_field'], {'kept': true});
  });

  testWidgets('feature off (503): no picker row, the chart works as before', (tester) async {
    usePhoneSize(tester, height: 2400);
    await tester.pumpWidget(await testScope(const TestApp(home: HomeScreen())));
    await settleMocks(tester);
    expect(_selected(tester, Timeframe.h1), isTrue);
    await _openIndicators(tester, 'Indicators');
    expect(find.textContaining('Workspace'), findsNothing);
  });

  testWidgets('text scale 2.0: the picker row fits (en + ar)', (tester) async {
    for (final locale in ['en', 'ar']) {
      usePhoneSize(tester, height: 2400);
      useLargeText(tester);
      await tester.pumpWidget(await testScope(const TestApp(home: HomeScreen()), locale: locale, overrides: _on(_server())));
      await settleMocks(tester);
      await _openIndicators(tester, locale == 'ar' ? 'المؤشرات' : 'Indicators');
      expect(tester.takeException(), isNull);
      await tester.tap(find.text(locale == 'ar' ? 'مساحة العمل: Main' : 'Workspace: Main'));
      await tester.pumpAndSettle();
      expect(tester.takeException(), isNull);
      await tester.pumpWidget(const SizedBox());
    }
  });
}
