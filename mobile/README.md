# AI Trading (mobile)

The mobile app of an AI trading-analysis platform. It covers gold (XAU/USD) only and shows real data from the server. It is for analysis and practice: it never places trades with real money.

## Requirements

- Flutter 3.41.x (built with 3.41.7; 3.44 and later do not compile)
- Android (iOS is not built yet)

## Setup

1. Ask the mobile owner for `google-services.json`, privately.
2. Place it at `mobile/android/app/google-services.json`. It is git-ignored: never commit it.
3. From `mobile/`, run `flutter pub get`.

## Run

```
flutter run
```

The default server is `https://triad.blog/api/v1`. To use another one, add `--dart-define=API_BASE_URL=...`.

| Task | Command |
|---|---|
| Tests | `flutter test --concurrency=2` |
| Release APK | `flutter build apk --release` |

The release APK is signed with the debug key until the real upload key is created. `key.properties` and keystores are never committed.

App id: `blog.triad.trading`

## Features

- Home gold screen: live price, market status and chart with indicators
- AI setups and AI performance
- Strategy lab (6 server strategies, current signal, backtests) and a custom strategy builder
- Risk limits and position size
- AI assistant chat and chart-image analysis
- Community, news, and experts with subscriptions and expert chat
- Notifications: in-app, push, Telegram and e-mail
- Price alerts
- Trading coach (practice on historical data)
- English and Arabic, light and dark

## Known limitations

- Push notifications need Google services. Huawei phones without Google Play get no push, and the hint to update Android System WebView needs Google Play.
- With an old Android System WebView, some news pages may be blank.
- In the coach, dragging on the chart moves the chart. To scroll the page, drag outside it.
- Custom strategy cards load their rules one by one.
- Backtest trades are shown as a list, not drawn on the chart.
- Risk limits keep only the current values, with no history.
- The coach report and its details are in Arabic only, as the server sends them.
- The large app icon appears only on notifications the app builds itself. Push notifications received in the background show the small icon.
- Push uses token methods that `firebase_messaging` 17 marks as deprecated. They are kept on purpose.
- There is no iOS build yet.
- The release signing key is not created yet.
- New posts do not appear live (pull to refresh), and posts cannot be edited.
- Number fields accept Western digits (0-9) only.
- Some accessibility gaps remain: a few text boxes are named only by their hint, some server errors show only as a short message at the bottom, and the price alert and risk sheets have no close button.
