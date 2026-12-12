import 'package:flutter_test/flutter_test.dart';
import 'package:trading_app/core/data/json.dart';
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
}
