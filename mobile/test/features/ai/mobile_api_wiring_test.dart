import 'package:flutter_test/flutter_test.dart';
import 'package:trading_app/core/data/json.dart';
import 'package:trading_app/features/ai_insights/data/ai_insights_repository.dart';
import 'package:trading_app/features/assistant/data/chart_analysis_dto.dart';
import 'package:trading_app/features/assistant/models/chart_analysis.dart';
import 'package:trading_app/features/auth/data/auth_api.dart';
import 'package:trading_app/features/markets/data/api_market_data_repository.dart';
import 'package:trading_app/features/markets/data/instrument_resolver.dart';
import 'package:trading_app/features/markets/models/market_models.dart';
import 'package:trading_app/features/news/data/news_repository.dart';

import '../../helpers/fake_api.dart';

/// الربط الحقيقي التاني: التسجيل، السوق، الأخبار، تحليل الصور، و AI insights.
void main() {
  const instruments = {
    'items': [
      {'id': 'i-xau', 'symbol': 'XAU/USD', 'source': 'fxpro', 'market': 'commodity', 'price_precision': 2, 'is_active': true},
      {'id': 'i-eur', 'symbol': 'EUR/USD', 'source': 'fxpro', 'market': 'forex', 'price_precision': 5, 'is_active': true},
      {'id': 'i-btc', 'symbol': 'BTC/USDT', 'source': 'fxpro', 'market': 'crypto', 'price_precision': 2, 'is_active': true},
    ],
    'total': 3,
  };

  Map<String, Object?> candles(int n, double start) => {
        'instrument_id': 'i-xau',
        'timeframe': '1h',
        'candles': [
          for (var i = 0; i < n; i++)
            {'time': 1764000000 + i * 3600, 'open': start + i, 'high': start + i + 2, 'low': start + i - 1, 'close': start + i + 1, 'volume': 10},
        ],
      };

  test('AuthApi.register: /auth/register, then /auth/login and /users/me', () async {
    final adapter = FakeApiAdapter((o) {
      final path = o.uri.path;
      if (path.endsWith('/auth/register')) return const FakeReply(201, {'id': 'u-2', 'email': 'new@example.com'});
      if (path.endsWith('/auth/login')) return FakeReply(200, tokenPairJson('a2', 'r2'));
      return const FakeReply(200, {'id': 'u-2', 'email': 'new@example.com', 'full_name': 'Batoul', 'role': 'trader'});
    });
    final result = await AuthApi(fakeApiClient(adapter)).register(fullName: ' Batoul ', email: 'new@example.com', password: 'Str0ng!pass');
    expect(result.user.displayName, 'Batoul');
    expect(adapter.to('/auth/register').single.data, {'email': 'new@example.com', 'password': 'Str0ng!pass', 'full_name': 'Batoul'});
    expect(adapter.to('/auth/login'), hasLength(1));
  });

  test('markets (R4): real instruments from the resolver only, candles by server id, quote from 25 hourly candles', () async {
    final adapter = FakeApiAdapter((o) {
      if (o.uri.path.endsWith('/market/instruments')) return const FakeReply(200, instruments);
      return FakeReply(200, candles(25, 2600));
    });
    final client = fakeApiClient(adapter);
    final resolver = ApiInstrumentResolver.client(client);
    // R4: catalog rule: only XAU/USD may be real; EUR/USD stays simulated, crypto is dropped
    final repo = ApiMarketDataRepository(client, resolver: resolver, now: () => DateTime.utc(2025, 11, 25, 16, 30));
    expect((await repo.instruments()).map((i) => i.symbol), ['XAU/USD']);
    final series = await repo.candles('XAU/USD', Timeframe.h4, limit: 50);
    expect(series, hasLength(25));
    expect(adapter.requests.last.uri.path, endsWith('/market/instruments/i-xau/candles'));
    expect(adapter.requests.last.uri.queryParameters, {'timeframe': '4h', 'limit': '50'});
    final quotes = await repo.quotes();
    final gold = quotes.single;
    expect(gold.symbol, 'XAU/USD');
    expect(gold.price, 2625);
    // the close 24 hours before the last candle (index 0 of 25 hourly candles)
    expect(gold.reference, 2601);
    expect(adapter.to('/market/instruments'), hasLength(1), reason: 'instruments are loaded once');
  });

  test('news: articles, mood and comments from the backend shapes', () async {
    final adapter = FakeApiAdapter((o) {
      final path = o.uri.path;
      if (path.endsWith('/news/sentiment')) {
        return const FakeReply(200, {
          'window': '24h',
          'overall': {'articles': 5, 'scored': 5, 'positive': 2, 'neutral': 2, 'negative': 1, 'mean_score': 0.1},
          'instruments': [],
        });
      }
      if (path.endsWith('/comments')) {
        return const FakeReply(200, {
          'items': [
            {'id': 'c1', 'body': 'Nice', 'status': 'published', 'created_at': '2026-12-01T10:00:00Z', 'author': {'display_name': 'Sara'}, 'can_edit': true},
          ],
          'total': 1,
        });
      }
      return const FakeReply(200, {
        'items': [
          {
            'id': 'n1',
            'source': {'key': 'fxs', 'name': 'FXStreet'},
            'title': 'Gold steadies',
            'summary': 'Gold holds near highs',
            'published_at': '2026-12-01T09:00:00Z',
            'sentiment': {'label': 'positive', 'score': 0.6},
            'instruments': [
              {'symbol': 'XAU/USD'},
            ],
            'comments_count': 1,
          },
        ],
        'total': 1,
      });
    });
    final repo = ApiNewsRepository(fakeApiClient(adapter));
    final articles = (await repo.page(languageCode: 'ar', offset: 0)).items;
    expect(articles.single.title, 'Gold steadies');
    expect(articles.single.symbols, ['XAU/USD']);
    final mood = await repo.mood();
    expect((mood.positive, mood.neutral, mood.negative), (2, 2, 1));
    final comments = await repo.comments('n1', languageCode: 'en');
    expect(comments.single.isOwn, isTrue);
  });

  test('chart image analysis: the server reading as sent (symbol, timeframe, pattern, trend); not_chart = no result', () {
    final a = chartAnalysisFromJson(const Json({
      'id': 'ca-1',
      'status': 'ok',
      'created_at': '2026-12-01T10:00:00Z',
      'result': {
        'is_chart': true,
        'symbol_guess': 'XAUUSD',
        'timeframe_guess': '1H',
        'trend': 'up',
        'patterns': [
          {'name': 'Ascending Triangle', 'confidence': 0.6, 'description': ''},
        ],
      },
    }))!;
    expect(a.symbol, 'XAUUSD');
    expect(a.timeframe, '1H');
    expect(a.patterns.single.name, 'Ascending Triangle');
    expect(a.patterns.single.description, isNull, reason: 'empty text = hidden');
    expect(a.trend, ChartTrend.up);
    final notChart = chartAnalysisFromJson(const Json({
      'id': 'ca-2',
      'status': 'not_chart',
      'created_at': '2026-12-01T10:00:00Z',
      'result': {'is_chart': false},
    }))!;
    expect(notChart.isOk, isFalse);
  });

  test('AI insights: typical range, rule-based setups and TRIAD from the backend', () async {
    final adapter = FakeApiAdapter((o) {
      final path = o.uri.path;
      if (path.endsWith('/market/instruments')) return const FakeReply(200, instruments);
      if (path.endsWith('/ai/volatility/today')) {
        return const FakeReply(200, {
          'instrument_id': 'i-xau',
          'day': '2026-12-02',
          'status': 'ok',
          'expected_move_pct': 1.2,
          'range_pct': {'p20': 0.8, 'p50': 1.1, 'p80': 1.6},
          'range_usd': {'p20': 20, 'p50': 28, 'p80': 41},
          'level': 'lively',
          'level_label': {'ar': 'نشط', 'en': 'lively'},
        });
      }
      if (path.endsWith('/predictions')) {
        return const FakeReply(200, {
          'items': [
            {'id': 'ai:1', 'source': 'ai', 'symbol': 'XAU/USD', 'timeframe': '15m', 'direction': 'buy', 'generated_at': '2026-12-01T10:00:00Z', 'outcome': 'tp_hit'},
          ],
          'total': 1,
        });
      }
      if (path.endsWith('/triad/setups/open')) {
        return const FakeReply(200, {
          'items': [
            {
              'setup_id': 's1',
              'brain': 'gold',
              'symbol': 'XAUUSD',
              'state': 'signalled',
              'expired': false,
              'last_ts': '2026-12-02T08:00:00Z',
              'signal': {'side': 'sell', 'ref_price': 2650.5, 'sl_dist': 6},
            },
          ],
          'total': 1,
        });
      }
      return const FakeReply(200, {
        'advisory': 'TRIAD forward test on a demo account.',
        'items': [
          {
            'setup_id': 's0',
            'brain': 'gold',
            'symbol': 'XAUUSD',
            'state': 'closed',
            'expired': false,
            'last_ts': '2026-12-01T18:00:00Z',
            'opened': {'side': 'buy', 'entry_price': 2640},
            'closed': {'exit_reason': 'tp', 'r': 1.5},
          },
        ],
        'total': 1,
      });
    });
    final client = fakeApiClient(adapter);
    final repo = ApiAiInsightsRepository(client, InstrumentIndex(client));
    final range = await repo.typicalRange('XAU/USD');
    expect(range!.published, isTrue);
    expect(range.rangePct!.p80, 1.6);
    expect(range.levelLabelAr, 'نشط');
    expect(adapter.to('/ai/volatility/today').single.uri.queryParameters['instrument_id'], 'i-xau');
    expect(await repo.typicalRange('GBP/USD'), isNull, reason: 'not on the server');

    final setups = await repo.ruleBasedSetups();
    expect(setups.single.outcome, 'tp_hit');
    expect(adapter.to('/predictions').single.uri.queryParameters['source'], 'ai');

    final board = await repo.triad();
    expect(board.open.single.side, 'sell');
    expect(board.open.single.refPrice, 2650.5);
    expect(board.closed.single.r, 1.5);
    expect(board.closed.single.side, 'buy');
    expect(board.advisory, startsWith('TRIAD'));
  });
}
