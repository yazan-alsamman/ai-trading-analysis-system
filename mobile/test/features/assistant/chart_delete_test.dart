// حذف تحليل صورة (`DELETE /analysis/chart-image/{id}` → 204): الطلب وأخطاؤه،
// "حذف" من قائمة كرت النتيجة بالمحادثة، التأكيد ("لا يمكن التراجع")، الكرت
// (والصورة يلي قبله) بيروحوا، الفشل بيخلّيه، عربي والخط الكبير.

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';

import 'package:trading_app/core/network/api_exception.dart';
import 'package:trading_app/core/theme/theme_mode_provider.dart';
import 'package:trading_app/features/assistant/data/chart_analysis_repository.dart';
import 'package:trading_app/features/assistant/models/assistant_models.dart';
import 'package:trading_app/features/assistant/view_models/assistant_view_model.dart';
import 'package:trading_app/features/assistant/views/assistant_screen.dart';
import 'package:trading_app/features/assistant/widgets/chat_messages.dart';
import 'package:trading_app/features/markets/data/instrument_resolver.dart';
import 'package:trading_app/l10n/app_localizations.dart';

import '../../helpers/fake_ai_setups.dart' show kTestGoldId;
import '../../helpers/fake_api.dart';
import '../../helpers/fake_assistant.dart';
import '../../helpers/fake_instrument_resolver.dart';
import '../../helpers/test_app.dart';

final _en = AppLocalizations(const Locale('en'));
final _ar = AppLocalizations(const Locale('ar'));

ChartResultMessage _card(String id) => ChartResultMessage(id: 'm-$id', createdAt: kTestNow, result: chartResult(id: id));

Future<ProviderContainer> _pump(
  WidgetTester tester,
  FakeChartAnalysisRepository chart, {
  String locale = 'en',
  String theme = 'light',
}) async {
  usePhoneSize(tester, height: 1400);
  await tester.pumpWidget(await testScope(
    const TestApp(home: AssistantScreen()),
    locale: locale,
    prefs: {themeModeStorageKey: theme},
    overrides: [
      instrumentResolverProvider.overrideWithValue(FakeInstrumentResolver(real: {'XAU/USD': kTestGoldId})),
      ...assistantOverrides(chart: chart),
    ],
  ));
  await tester.pumpAndSettle();
  final c = ProviderScope.containerOf(tester.element(find.byType(AssistantScreen)));
  c.read(assistantViewModelProvider.notifier).restore([_card('ca-1'), _card('ca-2')]);
  await tester.pumpAndSettle();
  return c;
}

Future<void> _openDelete(WidgetTester tester, AppLocalizations l10n) async {
  await tester.tap(find.byTooltip(l10n.chartMore).first);
  await tester.pumpAndSettle();
  await tester.tap(find.text(l10n.chartDelete));
  await tester.pumpAndSettle();
}

void main() {
  group('API repository', () {
    test('DELETE /analysis/chart-image/{id}; 404 counts as deleted', () async {
      var status = 204;
      final adapter = FakeApiAdapter((_) => FakeReply(status, status == 204 ? null : {'detail': 'x'}));
      final repo = ApiChartAnalysisRepository(fakeApiClient(adapter));
      await repo.delete('ca-1');
      final request = adapter.requests.single;
      expect(request.method, 'DELETE');
      expect(request.uri.path, endsWith('/analysis/chart-image/ca-1'));
      status = 404;
      await repo.delete('gone');
    });

    for (final (status, kind) in [
      (401, ApiErrorKind.unauthorized),
      (403, ApiErrorKind.forbidden),
      (429, ApiErrorKind.rateLimited),
      (503, ApiErrorKind.server),
    ]) {
      test('$status → $kind', () async {
        final repo = ApiChartAnalysisRepository(fakeApiClient(FakeApiAdapter((_) => FakeReply(status, {'detail': 'x'}))));
        await expectLater(repo.delete('ca-1'), throwsA(isA<ApiException>().having((e) => e.kind, 'kind', kind)));
      });
    }
  });

  group('view model', () {
    test('the result card and the image right before it leave the conversation', () async {
      final chart = FakeChartAnalysisRepository();
      final c = await vmContainer(assistantOverrides(chart: chart));
      final vm = c.read(assistantViewModelProvider.notifier);
      vm.restore([
        UserText(id: 'q', createdAt: kTestNow, text: 'hi', status: ChatSendStatus.sent),
        UserImage(id: 'img', createdAt: kTestNow, path: 'x.png'),
        _card('ca-1'),
      ]);
      await vm.deleteChartAnalysis('m-ca-1');
      expect(chart.deleted, ['ca-1']);
      expect(c.read(assistantViewModelProvider).messages.map((m) => m.id), ['q']);
    });
  });

  group('screen', () {
    testWidgets('Delete from the menu → confirm → the card is gone', (tester) async {
      final chart = FakeChartAnalysisRepository();
      await _pump(tester, chart);
      expect(find.byType(ChartResultCard), findsNWidgets(2));
      await _openDelete(tester, _en);
      expect(find.text(_en.chartDeleteTitle), findsOneWidget);
      expect(find.text(_en.chartDeleteBody), findsOneWidget);
      await tester.tap(find.widgetWithText(TextButton, _en.chartDelete));
      await tester.pumpAndSettle();
      // the list shows the newest first: the first menu belongs to ca-2
      expect(chart.deleted, ['ca-2']);
      expect(find.byType(ChartResultCard), findsOneWidget);
      expect(find.text(_en.chartDeleted), findsOneWidget);
    });

    testWidgets('Cancel keeps it and sends nothing', (tester) async {
      final chart = FakeChartAnalysisRepository();
      await _pump(tester, chart);
      await _openDelete(tester, _en);
      await tester.tap(find.text(_en.cancel));
      await tester.pumpAndSettle();
      expect(chart.deleted, isEmpty);
      expect(find.byType(ChartResultCard), findsNWidgets(2));
    });

    testWidgets('a failure (429) keeps the card and says why', (tester) async {
      final chart = FakeChartAnalysisRepository()
        ..deleteError = const ApiException(ApiErrorKind.rateLimited, statusCode: 429, retryAfter: Duration(seconds: 9));
      await _pump(tester, chart);
      await _openDelete(tester, _en);
      await tester.tap(find.widgetWithText(TextButton, _en.chartDelete));
      await tester.pumpAndSettle();
      expect(find.byType(ChartResultCard), findsNWidgets(2));
      expect(find.text(_en.apiErrRateLimitedIn(9)), findsOneWidget);
    });

    for (final theme in ['light', 'dark']) {
      testWidgets('Arabic ($theme): «حذف هذا التحليل؟ لا يمكن التراجع.»', (tester) async {
        await _pump(tester, FakeChartAnalysisRepository(), locale: 'ar', theme: theme);
        await _openDelete(tester, _ar);
        expect(find.text('حذف هذا التحليل؟'), findsOneWidget);
        expect(find.text('لا يمكن التراجع.'), findsOneWidget);
        expect(Directionality.of(tester.element(find.text('حذف هذا التحليل؟'))), TextDirection.rtl);
      });
    }

    testWidgets('text scale 2.0: card with its menu, dialog fit', (tester) async {
      useLargeText(tester);
      await _pump(tester, FakeChartAnalysisRepository(), locale: 'ar');
      await _openDelete(tester, _ar);
      expect(tester.takeException(), isNull);
    });
  });
}
