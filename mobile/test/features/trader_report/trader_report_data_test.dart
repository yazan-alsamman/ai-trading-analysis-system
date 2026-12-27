import 'dart:async';
import 'dart:convert';
import 'dart:io';

import 'package:dio/dio.dart';
import 'package:drift/drift.dart' show driftRuntimeOptions;
import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:trading_app/core/database/app_database_holder.dart';
import 'package:trading_app/core/debug_tools.dart';
import 'package:trading_app/core/database/database_providers.dart';
import 'package:trading_app/core/database/user_cache_guard.dart';
import 'package:trading_app/core/storage/preferences_provider.dart';
import 'package:trading_app/features/auth/auth_state.dart';
import 'package:trading_app/features/trader_report/data/report_file.dart';
import 'package:trading_app/features/trader_report/data/saved_reports_repository.dart';
import 'package:trading_app/features/trader_report/data/trader_report_repository.dart';
import 'package:trading_app/features/trader_report/data/trader_reports_database.dart';
import 'package:trading_app/features/trader_report/models/trader_report.dart';
import 'package:trading_app/features/trader_report/models/trader_report_failure.dart';
import 'package:trading_app/features/trader_report/view_models/trader_report_view_models.dart';
import 'package:trading_app/models/user_model.dart';

import '../../helpers/fake_api.dart';

// MOBILE-TRADER-REPORT: الطلب للخادم (multipart، المهل، كل رموز الخطأ، الإلغاء)،
// التحليل الوهمي، والحفظ عالجهاز (Drift، لكل حساب، والمسح عند الخروج)

Map<String, Object?> _asset(String name) => jsonDecode(File('assets/mock/$name').readAsStringSync()) as Map<String, Object?>;

final _html = Uint8List.fromList(utf8.encode('<html><body>report</body></html>'));

Future<TraderReportFailure> _failureOf(Future<Object?> future) async {
  try {
    await future;
  } on TraderReportFailure catch (f) {
    return f;
  }
  fail('expected a TraderReportFailure');
}

/// الأصول من القرص (بدل حزمة التطبيق)
final class _DiskBundle extends CachingAssetBundle {
  @override
  Future<ByteData> load(String key) async => ByteData.sublistView(File(key).readAsBytesSync());
}

void main() {
  driftRuntimeOptions.dontWarnAboutMultipleDatabases = true;

  group('ApiTraderReportRepository', () {
    test('one multipart field "file", 150 s timeouts, reads the report', () async {
      final adapter = FakeApiAdapter((_) => FakeReply(200, _asset('trader_report.json')));
      final repo = ApiTraderReportRepository(fakeApiClient(adapter));
      final report = await repo.evaluate(_html, 'History.html', CancelToken());
      expect(report.scores.finalScore!.value, 68.8);
      final request = adapter.to('/me/trader/evaluate').single;
      expect(request.method, 'POST');
      expect(request.sendTimeout, const Duration(seconds: 150));
      expect(request.receiveTimeout, const Duration(seconds: 150));
      final form = request.data as FormData;
      expect(form.fields, isEmpty);
      expect(form.files.map((f) => f.key), ['file']);
      expect(form.files.single.value.filename, 'History.html');
      expect(form.files.single.value.length, _html.length);
      expect(form.files.single.value.contentType.toString(), startsWith('text/html'));
    });

    test('xlsx content type', () async {
      final adapter = FakeApiAdapter((_) => FakeReply(200, _asset('trader_report.json')));
      await ApiTraderReportRepository(fakeApiClient(adapter)).evaluate(Uint8List.fromList([0x50, 0x4B]), 'r.xlsx', CancelToken());
      final form = adapter.requests.single.data as FormData;
      expect(form.files.single.value.contentType.toString(), contains('spreadsheetml'));
    });

    test('unreadable body → failure, not a crash', () async {
      final adapter = FakeApiAdapter((_) => const FakeReply(200, {'unrelated': true}));
      final f = await _failureOf(ApiTraderReportRepository(fakeApiClient(adapter)).evaluate(_html, 'a.html', CancelToken()));
      expect(f.kind, isNot(TraderFailureKind.cancelled));
    });

    final codes = <(int, String?, TraderFailureKind)>[
      (503, 'not_configured', TraderFailureKind.notConfigured),
      (400, 'invalid_request', TraderFailureKind.invalidRequest),
      (413, 'file_too_large', TraderFailureKind.fileTooLarge),
      (422, 'unsupported_file', TraderFailureKind.unsupportedFile),
      (429, 'busy', TraderFailureKind.busy),
      (503, 'analysis_timeout', TraderFailureKind.analysisTimeout),
      (502, 'analysis_failed', TraderFailureKind.analysisFailed),
      (503, 'trader_unavailable', TraderFailureKind.traderUnavailable),
      (401, null, TraderFailureKind.unauthorized),
      (403, null, TraderFailureKind.forbidden),
      (429, null, TraderFailureKind.busy),
    ];
    for (final (status, code, kind) in codes) {
      test('$status ${code ?? '(no code)'} → ${kind.name}', () async {
        final adapter = FakeApiAdapter((_) => FakeReply(
              status,
              code == null
                  ? {'detail': 'x'}
                  : {
                      'detail': {'code': code, 'message': 'm'}
                    },
              status == 429 ? {'Retry-After': '12'} : const {},
            ));
        final f = await _failureOf(ApiTraderReportRepository(fakeApiClient(adapter)).evaluate(_html, 'a.html', CancelToken()));
        expect(f.kind, kind);
        if (status == 429) expect(f.retryAfter, const Duration(seconds: 12));
      });
    }

    test('network failure → offline', () async {
      final adapter = FakeApiAdapter((_) => FakeReply.fail((o) => DioException.connectionError(requestOptions: o, reason: 'down')));
      final f = await _failureOf(ApiTraderReportRepository(fakeApiClient(adapter)).evaluate(_html, 'a.html', CancelToken()));
      expect(f.kind, TraderFailureKind.offline);
    });

    test('timeout → timeout', () async {
      final adapter = FakeApiAdapter((_) => FakeReply.fail((o) => DioException.receiveTimeout(timeout: const Duration(seconds: 150), requestOptions: o)));
      final f = await _failureOf(ApiTraderReportRepository(fakeApiClient(adapter)).evaluate(_html, 'a.html', CancelToken()));
      expect(f.kind, TraderFailureKind.timeout);
    });

    test('cancel → cancelled', () async {
      final gate = Completer<FakeReply>();
      final adapter = FakeApiAdapter((_) => gate.future);
      final token = CancelToken();
      final future = _failureOf(ApiTraderReportRepository(fakeApiClient(adapter)).evaluate(_html, 'a.html', token));
      await pumpEventQueue();
      token.cancel();
      gate.complete(FakeReply(200, _asset('trader_report.json')));
      expect((await future).kind, TraderFailureKind.cancelled);
    });
  });

  group('MockTraderReportRepository', () {
    test('scored / withheld / error, upload step first', () async {
      final bundle = _DiskBundle();
      var uploaded = 0;
      final scored = await MockTraderReportRepository(TraderMockMode.scored, bundle: bundle, delay: Duration.zero)
          .evaluate(_html, 'a.html', CancelToken(), onUploaded: () => uploaded++);
      expect(uploaded, 1);
      expect(scored.scores.finalScore!.isScored, isTrue);
      final withheld = await MockTraderReportRepository(TraderMockMode.withheld, bundle: bundle, delay: Duration.zero).evaluate(_html, 'a.html', CancelToken());
      expect(withheld.isWithheld, isTrue);
      final f =
          await _failureOf(MockTraderReportRepository(TraderMockMode.error, bundle: bundle, delay: Duration.zero).evaluate(_html, 'a.html', CancelToken()));
      expect(f.kind, TraderFailureKind.analysisFailed);
    });

    test('cancel stops it', () async {
      final token = CancelToken();
      final future = _failureOf(
          MockTraderReportRepository(TraderMockMode.scored, bundle: _DiskBundle(), delay: const Duration(seconds: 5)).evaluate(_html, 'a.html', token));
      token.cancel();
      expect((await future).kind, TraderFailureKind.cancelled);
    });

    test('provider: mock only in debug builds and when chosen', () {
      ProviderContainer make({required bool debug, TraderMockMode mode = TraderMockMode.scored}) {
        final c = ProviderContainer(overrides: [
          debugToolsEnabledProvider.overrideWithValue(debug),
          traderMockModeProvider.overrideWith((ref) => mode),
        ]);
        addTearDown(c.dispose);
        return c;
      }

      expect(make(debug: true).read(traderReportRepositoryProvider), isA<MockTraderReportRepository>());
      expect(make(debug: true, mode: TraderMockMode.off).read(traderReportRepositoryProvider), isA<ApiTraderReportRepository>());
      expect(make(debug: false).read(traderReportRepositoryProvider), isA<ApiTraderReportRepository>());
      expect(make(debug: false).read(traderReportEnabledProvider), kTraderReportFlag);
      expect(make(debug: true).read(traderReportEnabledProvider), isTrue);
    });
  });

  group('SavedReportsRepository (Drift)', () {
    late TraderReportsDatabase db;
    late SavedReportsRepository repo;
    var now = DateTime.utc(2026, 12, 1, 9);
    var n = 0;

    setUp(() {
      db = TraderReportsDatabase.memory();
      repo = SavedReportsRepository(db, clock: () => now, newId: () => 'id${n++}');
    });
    tearDown(() => db.close());

    TraderReport scored() => TraderReport.fromJson(_asset('trader_report.json'))!;
    TraderReport withheld() => TraderReport.fromJson(_asset('trader_report_withheld.json'))!;

    test('save stores a trimmed copy and the summary columns', () async {
      final s = await repo.save('u1', scored());
      expect(s.finalScore, 68.8);
      expect(s.grade, 'B');
      expect(s.traderType, 'disciplined');
      expect(s.withheld, isFalse);
      expect(s.periodFrom, DateTime.utc(2026, 3, 2));
      final row = await db.select(db.savedTraderReports).getSingle();
      for (final key in kTrimmedReportKeys) {
        expect((jsonDecode(row.json) as Map).containsKey(key), isFalse, reason: key);
      }
      expect(row.json, isNot(contains('trade_ids')));
      expect(row.engineVersion, startsWith('trader-eval/'));
      final full = await repo.get('u1', s.id);
      expect(full!.report.scores.finalScore!.value, 68.8);
      expect(full.report.weakPoints.items, hasLength(4));
    });

    test('list is newest first; withheld flagged', () async {
      final a = await repo.save('u1', scored());
      now = now.add(const Duration(hours: 1));
      final b = await repo.save('u1', withheld());
      final list = await repo.list('u1');
      expect(list.map((s) => s.id), [b.id, a.id]);
      expect(list.first.withheld, isTrue);
      expect(list.first.finalScore, isNull);
    });

    test('owners never see each other', () async {
      final mine = await repo.save('u1', scored());
      await repo.save('u2', scored());
      expect(await repo.list('u1'), hasLength(1));
      expect(await repo.get('u2', mine.id), isNull);
      expect(await repo.delete('u2', mine.id), isNull);
      expect(await repo.list('u1'), hasLength(1));
    });

    test('delete then restore (Undo)', () async {
      final s = await repo.save('u1', scored());
      final row = await repo.delete('u1', s.id);
      expect(row, isNotNull);
      expect(await repo.list('u1'), isEmpty);
      await repo.restore('u1', row!);
      expect((await repo.list('u1')).single.id, s.id);
    });

    test('deleteAllForOwner', () async {
      await repo.save('u1', scored());
      await repo.save('u1', withheld());
      await repo.save('u2', scored());
      expect(await repo.deleteAllForOwner('u1'), 2);
      expect(await repo.list('u1'), isEmpty);
      expect(await repo.list('u2'), hasLength(1));
    });

    test('schema version 1', () {
      expect(db.schemaVersion, 1);
    });
  });

  test('sign-out and account switch clear the previous account\'s reports', () async {
    SharedPreferences.setMockInitialValues({});
    final prefs = await SharedPreferences.getInstance();
    final db = TraderReportsDatabase.memory();
    addTearDown(db.close);
    final auth = StateProvider<AuthState>((ref) => const SignedOut());
    final c = ProviderContainer(overrides: [
      sharedPreferencesProvider.overrideWithValue(prefs),
      authStateProvider.overrideWith((ref) => ref.watch(auth)),
      appDatabaseProvider.overrideWith((ref) => AppDatabaseHolder.memory()),
      traderReportsDatabaseProvider.overrideWithValue(db),
    ]);
    addTearDown(c.dispose);
    c.listen(userCacheGuardProvider, (_, __) {});
    final repo = SavedReportsRepository(db);
    final report = TraderReport.fromJson(_asset('trader_report.json'))!;

    c.read(auth.notifier).state = const SignedIn(UserModel(id: 'uid_a', email: 'a@x.com'));
    await pumpEventQueue();
    await repo.save('uid_a', report);
    await repo.save('uid_b', report);

    // حساب تاني بلا خروج نظيف: تقارير الأول بتنمسح
    c.read(auth.notifier).state = const SignedIn(UserModel(id: 'uid_b', email: 'b@x.com'));
    await pumpEventQueue();
    expect(await repo.list('uid_a'), isEmpty);
    expect(await repo.list('uid_b'), hasLength(1));

    // خروج: تقارير الحساب يلي طلع بتنمسح
    c.read(auth.notifier).state = const SignedOut();
    await pumpEventQueue();
    expect(await repo.list('uid_b'), isEmpty);
  });

  group('TraderAnalysisViewModel', () {
    ProviderContainer make(TraderReportRepository repo, TraderReportsDatabase db) {
      final c = ProviderContainer(overrides: [
        traderReportRepositoryProvider.overrideWithValue(repo),
        traderReportsDatabaseProvider.overrideWithValue(db),
        authStateProvider.overrideWithValue(const SignedIn(UserModel(id: 'u1', email: 'u@x.com'))),
      ]);
      addTearDown(c.dispose);
      c.listen(traderAnalysisProvider, (_, __) {});
      return c;
    }

    test('success saves and drops the bytes', () async {
      final db = TraderReportsDatabase.memory();
      addTearDown(db.close);
      final c = make(MockTraderReportRepository(TraderMockMode.scored, bundle: _DiskBundle(), delay: Duration.zero), db);
      c.read(pendingReportUploadProvider.notifier).state = ReportUpload(bytes: _html, fileName: 'a.html');
      final vm = c.read(traderAnalysisProvider.notifier)..startPending();
      expect(c.read(pendingReportUploadProvider), isNull);
      expect(c.read(traderAnalysisProvider), isA<AnalysisUploading>());
      await pumpEventQueue(times: 50);
      final state = c.read(traderAnalysisProvider);
      expect(state, isA<AnalysisDone>());
      expect(vm.holdsBytes, isFalse);
      expect(await SavedReportsRepository(db).get('u1', (state as AnalysisDone).savedId), isNotNull);
    });

    test('failure keeps the file for retry; cancel saves nothing', () async {
      final db = TraderReportsDatabase.memory();
      addTearDown(db.close);
      final c = make(MockTraderReportRepository(TraderMockMode.error, bundle: _DiskBundle(), delay: Duration.zero), db);
      c.read(pendingReportUploadProvider.notifier).state = ReportUpload(bytes: _html, fileName: 'a.html');
      final vm = c.read(traderAnalysisProvider.notifier)..startPending();
      await pumpEventQueue(times: 50);
      expect(c.read(traderAnalysisProvider), isA<AnalysisFailed>());
      expect(vm.holdsBytes, isTrue);
      vm.cancel();
      expect(vm.holdsBytes, isFalse);
      expect(await SavedReportsRepository(db).list('u1'), isEmpty);
    });
  });
}
