// "إعادة كتابة التقرير" (`POST /me/sim/sessions/{id}/report`): الطلب، الزر بس
// لما `report.source == "template"`، حالة التحميل، التقرير الجديد، لسّا قالب،
// حد الطلبات (429) برسالة هادية، عربي والخط الكبير.

import 'dart:async';
import 'dart:convert';
import 'dart:io';

import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

import 'package:trading_app/core/data/json.dart';
import 'package:trading_app/core/network/api_exception.dart';
import 'package:trading_app/core/widgets/app_button.dart';
import 'package:trading_app/features/coach/data/coach_models.dart';
import 'package:trading_app/features/coach/data/coach_repository.dart';
import 'package:trading_app/features/coach/views/coach_session_screen.dart';
import 'package:trading_app/l10n/app_localizations.dart';

import '../../helpers/fake_api.dart';
import '../../helpers/fake_coach.dart';
import '../../helpers/test_app.dart';

final _en = AppLocalizations(const Locale('en'));
final _ar = AppLocalizations(const Locale('ar'));

Map<String, Object?> _fixture() =>
    jsonDecode(File('test/features/coach/coach_session_finished.json').readAsStringSync()) as Map<String, Object?>;

/// الجلسة المنتهية بتقرير من [source] (`template` / `model`)
Map<String, Object?> _json(String source) {
  final json = _fixture();
  json['report'] = {...(json['report']! as Map<String, Object?>), 'source': source, 'summary': 'Report from $source'};
  return json;
}

CoachSession _session(String source) => CoachSession.fromJson(Json(_json(source)))!;

Future<FakeCoachServer> _pump(WidgetTester tester, FakeCoachServer server, {String locale = 'en'}) async {
  usePhoneSize(tester, height: 3200);
  await tester.pumpWidget(await testScope(
    TestApp(home: CoachSessionScreen(sessionId: server.current!.id)),
    locale: locale,
    overrides: [coachRepositoryProvider.overrideWithValue(server)],
  ));
  await tester.pumpAndSettle();
  return server;
}

Finder _button(AppLocalizations l10n) =>
    find.byWidgetPredicate((w) => w is AppButton && w.label == l10n.coachReportRewrite);

void main() {
  test('l10n parity: the new strings of this change in en and ar', () {
    const keys = {
      'alertRestoreInexact',
      'chartMore',
      'chartDelete',
      'chartDeleteTitle',
      'chartDeleteBody',
      'chartDeleted',
      'coachReportRewrite',
      'coachReportStillTemplate',
      'coachReportLimited',
    };
    expect(AppLocalizations.keysFor('en'), containsAll(keys));
    expect(AppLocalizations.keysFor('ar'), containsAll(keys));
    expect(_ar.alertRestoreInexact, 'تعذّرت استعادة التنبيه كما كان.');
  });

  group('API repository', () {
    test('POST /me/sim/sessions/{id}/report → the session with the new report', () async {
      final adapter = FakeApiAdapter((_) => FakeReply(200, _json('model')));
      final repo = ApiCoachRepository(fakeApiClient(adapter));
      final session = await repo.regenerateReport('s-1');
      final request = adapter.requests.single;
      expect(request.method, 'POST');
      expect(request.uri.path, endsWith('/me/sim/sessions/s-1/report'));
      expect(session.report!.fromModel, isTrue);
    });

    for (final (status, kind, code) in [
      (409, ApiErrorKind.conflict, 'not_finished'),
      (429, ApiErrorKind.rateLimited, null),
      (503, ApiErrorKind.server, 'not_configured'),
    ]) {
      test('$status → $kind', () async {
        final detail = code == null ? 'x' : {'code': code, 'message': 'x'};
        final repo = ApiCoachRepository(fakeApiClient(FakeApiAdapter((_) => FakeReply(status, {'detail': detail}))));
        await expectLater(
          repo.regenerateReport('s-1'),
          throwsA(isA<ApiException>().having((e) => e.kind, 'kind', kind).having((e) => e.code, 'code', code)),
        );
      });
    }
  });

  group('screen', () {
    testWidgets('template report: the button; a model report: none', (tester) async {
      await _pump(tester, FakeCoachServer(current: _session('template')));
      expect(_button(_en), findsOneWidget);
      await tester.pumpWidget(const SizedBox());
      await _pump(tester, FakeCoachServer(current: _session('model')));
      expect(_button(_en), findsNothing);
    });

    testWidgets('tap: loading, then the new model report and the button goes', (tester) async {
      final server = FakeCoachServer(current: _session('template'))
        ..rewritten = _session('model')
        ..reportHold = Completer<void>();
      await _pump(tester, server);
      await tester.ensureVisible(_button(_en));
      await tester.tap(_button(_en));
      await tester.pump();
      expect(tester.widget<AppButton>(_button(_en)).loading, isTrue);
      server.reportHold!.complete();
      await tester.pumpAndSettle();
      expect(server.reportCalls, 1);
      expect(_button(_en), findsNothing);
      expect(find.textContaining(_en.coachReportByModel), findsOneWidget);
    });

    testWidgets('the model did not answer: still the template, a calm note, the button stays', (tester) async {
      final server = FakeCoachServer(current: _session('template'))..rewritten = _session('template');
      await _pump(tester, server);
      await tester.ensureVisible(_button(_en));
      await tester.tap(_button(_en));
      await tester.pumpAndSettle();
      expect(find.text(_en.coachReportStillTemplate), findsOneWidget);
      expect(_button(_en), findsOneWidget);
    });

    testWidgets('429: the calm limit message, the report stays', (tester) async {
      final server = FakeCoachServer(current: _session('template'))
        ..actionError = const ApiException(ApiErrorKind.rateLimited, statusCode: 429);
      await _pump(tester, server);
      await tester.ensureVisible(_button(_en));
      await tester.tap(_button(_en));
      await tester.pumpAndSettle();
      expect(find.text(_en.coachReportLimited), findsOneWidget);
      expect(_button(_en), findsOneWidget);
    });

    testWidgets('Arabic: «إعادة كتابة التقرير», RTL', (tester) async {
      await _pump(tester, FakeCoachServer(current: _session('template')), locale: 'ar');
      expect(find.text('إعادة كتابة التقرير'), findsOneWidget);
      expect(Directionality.of(tester.element(_button(_ar))), TextDirection.rtl);
    });

    testWidgets('text scale 2.0: the button fits', (tester) async {
      useLargeText(tester);
      await _pump(tester, FakeCoachServer(current: _session('template')), locale: 'ar');
      expect(tester.takeException(), isNull);
      expect(_button(_ar), findsOneWidget);
    });
  });
}
