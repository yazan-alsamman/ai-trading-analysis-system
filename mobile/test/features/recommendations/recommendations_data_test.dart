// MOBILE-08: the recommendations repository (JSON parsing of both sources,
// not_sized_yet, the strategies ranking, every error code) and the text helpers
// (score reasons in EN + AR, the track record line). In-memory server only.

import 'package:dio/dio.dart';
import 'package:flutter/widgets.dart';
import 'package:flutter_test/flutter_test.dart';

import 'package:trading_app/core/format/unit_text.dart';
import 'package:trading_app/features/recommendations/models/recommendation_models.dart';
import 'package:trading_app/features/recommendations/models/recommendations_failure.dart';
import 'package:trading_app/features/recommendations/widgets/recommendations_text.dart';
import 'package:trading_app/features/strategy_signals/models/strategy_signals_models.dart';
import 'package:trading_app/l10n/app_localizations.dart';

import '../../helpers/fake_ai_setups.dart';
import '../../helpers/fake_api.dart';
import '../../helpers/fake_recommendations.dart';

final _en = AppLocalizations(const Locale('en'));
final _ar = AppLocalizations(const Locale('ar'));

Future<RecommendationsFailure> _failureOf(Future<Object?> call) async {
  try {
    await call;
  } catch (error) {
    return recommendationsFailureFrom(error);
  }
  fail('expected a failure');
}

void main() {
  group('GET /me/recommendations', () {
    test('both sources parse: plan, sizes, track record, score and reasons; limit is sent', () async {
      final server = FakeRecommendationsServer(items: [
        strategyRecoJson(),
        aiRecoJson(size: {'lots': 0.12, 'risk_amount': 50, 'currency': 'USD', 'feasible': true, 'warnings': [], 'source': 'remote'}),
        aiRecoJson(setupId: 'setup-2'),
        strategyRecoJson(signalId: 'sig-2', plan: null),
      ]);
      final list = await server.repository.mine();
      expect(server.sent('/me/recommendations').single.uri.queryParameters['limit'], '20');
      expect(list, hasLength(4));

      final s = list[0];
      expect((s.source, s.targetId, s.side, s.ageBars, s.timeframe?.apiValue, s.userStrategyId),
          (RecommendationSource.strategy, 'sig-1', LiveSignalSide.buy, 1, '15m', 'act-1'));
      expect((s.signalPlan?.entryRef, s.signalPlan?.stop, s.signalPlan?.targets.first.price, s.signalPlan?.lots),
          (2412.35, 2398.10, 2426.60, 0.07));
      expect(s.aiSize, isNull);
      expect((s.trackRecord.decided, s.trackRecord.won, s.trackRecord.hitRateLower), (120, 70, 0.4939));
      expect(s.score, 0.4698);
      expect(s.scoreReasons, hasLength(3));

      final sized = list[1];
      expect((sized.source, sized.targetId, sized.side), (RecommendationSource.ai, 'setup-1', LiveSignalSide.sell));
      expect((sized.aiSize?.lots, sized.aiSize?.riskAmount, sized.aiSize?.currency), (0.12, 50.0, 'USD'));
      expect(sized.planMissingReason, isNull);
      expect(sized.signalPlan, isNull);

      expect(list[2].aiSize, isNull);
      expect(list[2].planMissingReason, PlanMissingReason.notSizedYet);
      expect(list[3].signalPlan, isNull);
      expect(list[3].planMissingReason, PlanMissingReason.noPlanStored);
    });

    test('unreadable items are dropped; an empty list is fine; a non-list body is a server error', () async {
      final server = FakeRecommendationsServer(items: [
        {...strategyRecoJson(), 'direction': 'hold'},
        {...aiRecoJson(), 'source': 'robot'},
        {...aiRecoJson(), 'generated_at': null},
        aiRecoJson(setupId: 'ok'),
      ]);
      expect((await server.repository.mine()).map((r) => r.targetId), ['ok']);
      expect(await FakeRecommendationsServer().repository.mine(), isEmpty);

      final odd = FakeRecommendationsServer()..fail = (_) => const FakeReply(200, {'items': []});
      expect((await _failureOf(odd.repository.mine())).kind, RecommendationsFailureKind.generic);
    });

    test('a track record with nothing decided has no line numbers', () async {
      final server = FakeRecommendationsServer(items: [strategyRecoJson(trackRecord: trackRecordJson(decided: 0, won: 0))]);
      final r = (await server.repository.mine()).single;
      expect(r.trackRecord.hasHistory, isFalse);
      expect(r.trackRecord.won, isNull);
      expect(trackRecordLine(_en, r.trackRecord), _en.recoTrackNone);
    });
  });

  group('GET /recommendations/strategies', () {
    test('sends gold + timeframe + limit; sorted by rank; fields read', () async {
      final server = FakeRecommendationsServer(fits: {
        '1h': [
          strategyFitJson(rank: 2, key: 'rsi_reversion', name: 'RSI', insufficient: true, decided: 4, won: 2),
          strategyFitJson(rank: 1, active: true, backtestReturn: 4.2),
          strategyFitJson(rank: 3, key: 'custom:abc', name: 'My breakout', kind: 'custom', decided: 0, won: 0, insufficient: true),
        ],
      });
      final list = await server.repository.strategies(instrumentId: kTestGoldId, timeframe: '1h');
      final q = server.sent('/recommendations/strategies').single.uri.queryParameters;
      expect((q['instrument_id'], q['timeframe'], q['limit']), (kTestGoldId, '1h', '5'));
      expect(list.map((f) => f.rank), [1, 2, 3]);
      expect((list[0].alreadyActive, list[0].backtest?.totalReturnPct, list[0].insufficientHistory), (true, 4.2, false));
      expect((list[1].insufficientHistory, list[1].trackRecord.decided), (true, 4));
      expect((list[2].isCustom, list[2].name, list[2].trackRecord.hasHistory), (true, 'My breakout', false));
    });

    test('unknown instrument → 404 notFound', () async {
      final server = FakeRecommendationsServer();
      final f = await _failureOf(server.repository.strategies(instrumentId: 'nope', timeframe: '1h'));
      expect(f.kind, RecommendationsFailureKind.notFound);
    });
  });

  group('errors', () {
    Future<RecommendationsFailure> withReply(FakeReply reply) {
      final server = FakeRecommendationsServer()..fail = (_) => reply;
      return _failureOf(server.repository.mine());
    }

    test('401 session, 403 forbidden (no retry)', () async {
      final session = await withReply(const FakeReply(401, {'detail': 'Not authenticated'}));
      expect((session.kind, session.canRetry), (RecommendationsFailureKind.sessionEnded, false));
      final forbidden = await withReply(const FakeReply(403, {'detail': 'Forbidden'}));
      expect((forbidden.kind, forbidden.canRetry), (RecommendationsFailureKind.forbidden, false));
      expect(recommendationsFailureText(_en, forbidden, loadError: 'x'), _en.recoErrForbidden);
    });

    test('409 / 422 → invalid with the server detail.code', () async {
      final conflict = await withReply(const FakeReply(409, {'detail': 'Conflict'}));
      expect(conflict.kind, RecommendationsFailureKind.invalid);
      final invalid = await withReply(const FakeReply(422, {
        'detail': {'code': 'some_code', 'message': 'Nope'},
      }));
      expect((invalid.kind, invalid.code), (RecommendationsFailureKind.invalid, 'some_code'));
      expect(recommendationsFailureText(_en, invalid, loadError: 'x'), _en.recoErrInvalid);
    });

    test('429 with Retry-After → the wait in the text', () async {
      final f = await withReply(const FakeReply(429, {'detail': 'Too many'}, {'Retry-After': '30'}));
      expect((f.kind, f.retryAfter), (RecommendationsFailureKind.rateLimited, const Duration(seconds: 30)));
      expect(recommendationsFailureText(_en, f, loadError: 'x'), _en.apiErrRateLimitedIn(30));
    });

    test('503 → unavailable (calm); 500 → generic (the load text)', () async {
      final off = await withReply(const FakeReply(503, {'detail': 'Off'}));
      expect((off.kind, off.isCalm, off.canRetry), (RecommendationsFailureKind.unavailable, true, true));
      final broken = await withReply(const FakeReply(500, {'detail': 'Boom'}));
      expect(broken.kind, RecommendationsFailureKind.generic);
      expect(recommendationsFailureText(_en, broken, loadError: _en.recoLoadError), _en.recoLoadError);
    });

    test('offline and timeout', () async {
      final offline = await withReply(FakeReply.fail(
        (o) => DioException(requestOptions: o, type: DioExceptionType.connectionError),
      ));
      expect((offline.kind, offline.isCalm), (RecommendationsFailureKind.offline, true));
      final slow = await withReply(FakeReply.fail(
        (o) => DioException(requestOptions: o, type: DioExceptionType.receiveTimeout),
      ));
      expect(slow.kind, RecommendationsFailureKind.timeout);
    });
  });

  group('text', () {
    test('score reasons: every known server line in EN and AR, numbers kept Western', () {
      const lines = [
        'track record: 70 of 120 hit (58%), 95% lower bound 49%',
        'not enough history (6 of 20 decided): neutral prior 0.5',
        'on the last closed bar',
        '1 bar old: x0.85',
        '3 bars old: x0.61',
        'risk profile complete: +0.05',
        'risk profile uses defaults: no bonus',
      ];
      final en = [for (final l in lines) stripBidiIsolates(scoreReasonText(_en, l)!)];
      expect(en, [
        'Track record: 70 of 120 hit (58%), 95% lower bound 49%',
        'Not enough history yet (6 of 20 decided): neutral score 0.5',
        'On the last closed candle',
        'Candles since it appeared: 1 (×0.85)',
        'Candles since it appeared: 3 (×0.61)',
        'Risk profile complete: +0.05',
        'Risk profile uses defaults: no bonus',
      ]);
      final ar = [for (final l in lines) stripBidiIsolates(scoreReasonText(_ar, l)!)];
      expect(ar.first, 'السجل: أصابت 70 من 120 (58%)، والحد الأدنى بثقة 95% هو 49%');
      expect(ar[3], 'الشموع منذ ظهورها: 1 (×0.85)');
      for (final line in ar) {
        expect(RegExp('[٠-٩]').hasMatch(line), isFalse, reason: line);
      }
    });

    test('an unknown reason: shown as is in English, dropped in Arabic', () {
      expect(scoreReasonText(_en, 'something new'), 'something new');
      expect(scoreReasonText(_ar, 'something new'), isNull);
    });

    test('track record line and score', () {
      const record = TrackRecord(decided: 120, hitRate: 70 / 120, hitRateLower: 0.4939);
      expect(stripBidiIsolates(trackRecordLine(_en, record)), 'Won 70 of 120 · at least 49%');
      expect(stripBidiIsolates(trackRecordLine(_ar, record)), 'أصابت 70 من 120 · 49% على الأقل');
      expect(scoreOutOf100(0.4698), 47);
      expect(scoreOutOf100(1.2), 100);
    });

    test('every new key exists in both languages', () {
      final en = AppLocalizations.keysFor('en').where((k) => k.startsWith('reco')).toSet();
      final ar = AppLocalizations.keysFor('ar').where((k) => k.startsWith('reco')).toSet();
      expect(en, isNotEmpty);
      expect(ar, en);
    });
  });
}
