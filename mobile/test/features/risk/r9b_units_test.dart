// R9b: رقم + وحدة من مكان واحد (UnitText): قالب مترجم لكل وحدة، الأرقام / النسب /
// الرموز معزولة LRI … PDI بالعربي، "دولار" بالنص الجاري و"USD" بالمربعات بس،
// والإنجليزي ما تغيّر. نصوص بالضبط + ترتيب الرسم بالـ RTL (بلا golden) + خط 2.0.

import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

import 'package:trading_app/app/router/app_routes.dart';
import 'package:trading_app/core/data/json.dart';
import 'package:trading_app/core/format/unit_text.dart';
import 'package:trading_app/core/theme/theme_mode_provider.dart';
import 'package:trading_app/core/widgets/stat_tiles.dart';
import 'package:trading_app/features/community/data/expert_subscribers_repository.dart';
import 'package:trading_app/features/community/models/expert_plan.dart';
import 'package:trading_app/features/community/views/expert_subscribers_screen.dart';
import 'package:trading_app/features/community/widgets/plan_card.dart';
import 'package:trading_app/features/profile/views/profile_screen.dart';
import 'package:trading_app/features/risk/models/risk_profile.dart';
import 'package:trading_app/features/risk/views/risk_limits_screen.dart';
import 'package:trading_app/features/strategy_lab/models/strategy_lab_models.dart';
import 'package:trading_app/features/strategy_lab/views/strategy_lab_screen.dart';
import 'package:trading_app/features/strategy_lab/widgets/strategy_lab_text.dart';
import 'package:trading_app/features/strategy_lab/widgets/strategy_lab_widgets.dart';
import 'package:trading_app/l10n/app_localizations.dart';
import 'package:trading_app/models/user_model.dart';

import '../../helpers/fake_ai_setups.dart';
import '../../helpers/fake_api.dart';
import '../../helpers/fake_expert_subscribers.dart';
import '../../helpers/fake_risk_profile.dart';
import '../../helpers/fake_strategy_lab.dart';
import '../../helpers/test_app.dart';

const _lri = '\u2066';
const _pdi = '\u2069';

/// معزول
String _i(String s) => '$_lri$s$_pdi';

final _en = AppLocalizations(const Locale('en'));
final _ar = AppLocalizations(const Locale('ar'));
final _uEn = UnitText(_en);
final _uAr = UnitText(_ar);

RiskProfile _set() => RiskProfile.fromJson(Json(setRiskProfileJson()))!;

const _id = 'xauusd-intraday-buy:1h:low:202610211400:2400.5';

Map<String, Object?> _armed() => aiNotificationJson(
      'n-$_id',
      aiSetupData(setupId: _id, validUntil: kTestNow.add(const Duration(hours: 2)), sl: 2396.0),
    );

Map<String, Object?> _serverSize() => {
      'setup_id': _id,
      'lots': 0.07,
      'risk_amount': 33.25,
      'margin_required': 1680.35,
      'feasible': true,
      'warnings': const <String>[],
      'source': 'local',
      'computed_at': '2026-10-21T14:05:00Z',
      'inputs': {
        'balance': 10000,
        'currency': 'USD',
        'leverage': 100,
        'risk_per_trade_pct': 1,
        'daily_loss_limit_pct': 3,
        'max_drawdown_pct': 10,
        'sources': const <String, String>{},
      },
      'taken': false,
    };

Future<void> _openProfile(WidgetTester tester, {String locale = 'ar', bool large = false}) async {
  usePhoneSize(tester, height: 1600);
  if (large) useLargeText(tester);
  await tester.pumpWidget(await testScope(
    const TestApp(home: ProfileScreen()),
    locale: locale,
    prefs: {themeModeStorageKey: 'dark'},
    overrides: [riskServerOverride(FakeRiskProfileServer(profile: setRiskProfileJson()))],
  ));
  await tester.pumpAndSettle();
}

Future<void> _openLimits(WidgetTester tester, {String locale = 'ar', bool large = false}) async {
  await tester.pumpWidget(const SizedBox());
  usePhoneSize(tester, height: 2400);
  if (large) useLargeText(tester);
  await tester.pumpWidget(await testScope(
    const TestApp(home: RiskLimitsScreen()),
    locale: locale,
    overrides: [riskServerOverride(FakeRiskProfileServer(profile: setRiskProfileJson()))],
  ));
  await tester.pumpAndSettle();
}

Future<void> _openSetup(WidgetTester tester, {String locale = 'ar', bool large = false}) async {
  usePhoneSize(tester, height: 3200);
  if (large) useLargeText(tester);
  await tester.pumpWidget(await testScope(
    TestApp(initialRoute: AppRoutes.aiSetup(_id)),
    locale: locale,
    overrides: [
      ...aiSetupsOverrides(FakeAiSetupsServer(notifications: [_armed()], sizeReply: FakeReply(200, _serverSize())),
          real: const {'XAU/USD': kTestGoldId}),
      riskServerOverride(FakeRiskProfileServer(profile: setRiskProfileJson())),
    ],
  ));
  await tester.pumpAndSettle();
}

final _equity = [
  (DateTime.utc(2026, 9, 14, 12), 10000.0),
  (DateTime.utc(2026, 10, 2, 12), 10450.0),
  (DateTime.utc(2026, 11, 24, 12), 9080.0),
  (DateTime.utc(2026, 12, 13, 9), 9500.0),
];

FakeStrategyLabRepository _labRepo() => FakeStrategyLabRepository(
      runs: {
        'bt-1': [backtestJson(id: 'bt-1', metrics: fullMetrics, equity: _equity)],
      },
      list: [backtestJson(id: 'bt-1', metrics: fullMetrics)],
    );

Future<void> _openLab(WidgetTester tester, String route, {String locale = 'ar', bool large = false}) async {
  await tester.pumpWidget(const SizedBox());
  usePhoneSize(tester, height: 4000);
  if (large) useLargeText(tester);
  await tester.pumpWidget(await testScope(
    TestApp(initialRoute: route),
    locale: locale,
    overrides: [
      ...aiSetupsOverrides(FakeAiSetupsServer(), real: const {'XAU/USD': kTestGoldId}),
      ...strategyLabOverrides(_labRepo()),
    ],
  ));
  await tester.pumpAndSettle();
}

Future<void> _openSubscribers(WidgetTester tester, {String locale = 'ar'}) async {
  await tester.pumpWidget(const SizedBox());
  usePhoneSize(tester, height: 1800);
  await tester.pumpWidget(await testScope(
    const TestApp(home: ExpertSubscribersScreen()),
    role: UserRole.expert,
    locale: locale,
    overrides: [
      expertSubscribersRepositoryProvider.overrideWithValue(FakeExpertSubscribersRepository(rows: [
        fakeSubscriberRow(id: 'a'),
        fakeSubscriberRow(id: 'b', name: 'Lina', price: '1200.5', currency: 'EUR', interval: 'year'),
      ])),
    ],
  ));
  await tester.pumpAndSettle();
}

EquityPainter _equityPainter(WidgetTester tester) => tester
    .widget<CustomPaint>(find.descendant(of: find.byType(EquityCurve), matching: find.byType(CustomPaint)).first)
    .painter! as EquityPainter;

/// نص بفقرة RTL (نفس خوارزمية الاتجاه تبع الشاشة)
TextPainter _rtl(String text) =>
    TextPainter(text: TextSpan(text: text, style: const TextStyle(fontSize: 14)), textDirection: TextDirection.rtl)
      ..layout(maxWidth: 4000);

/// منتصف المقطع [part] (أول ظهور من [from]) بالرسم
double _x(TextPainter tp, String text, String part, {int from = 0}) {
  final i = text.indexOf(part, from);
  expect(i, isNot(-1), reason: part);
  final boxes = tp.getBoxesForSelection(TextSelection(baseOffset: i, extentOffset: i + part.length));
  expect(boxes, isNotEmpty, reason: part);
  final left = boxes.map((b) => b.left).reduce((a, b) => a < b ? a : b);
  final right = boxes.map((b) => b.right).reduce((a, b) => a > b ? a : b);
  return (left + right) / 2;
}

/// كل مقطع على يسار يلي قبله (قراءة من اليمين لليسار)
void _readsRightToLeft(String text, List<String> parts) {
  final tp = _rtl(text);
  var from = 0;
  double? last;
  for (final p in parts) {
    final i = text.indexOf(p, from);
    final x = _x(tp, text, p, from: from);
    if (last != null) expect(x, lessThan(last), reason: '"$p" must be left of the part before it in "$text"');
    last = x;
    from = i + p.length;
  }
  tp.dispose();
}

void main() {
  // ── 1) الصياغة المشتركة: نصوص بالضبط ───────────────────────────

  group('UnitText: one template per unit', () {
    test('money in running text: EN "10,000 USD"; AR "دولار" with the number isolated; USDT / USDC = USD', () {
      expect(_uEn.money(10000, 'USD'), '10,000 USD');
      expect(_uEn.money(4.5, 'USD'), '4.5 USD');
      expect(_uEn.money(1200.5, 'eur'), '1,200.5 EUR');
      expect(_uAr.money(10000, 'USD'), '${_i('10,000')} دولار');
      expect(_uAr.money(10000, 'USDT'), '${_i('10,000')} دولار');
      expect(_uAr.money(-52.15, 'USD'), '${_i('−52.15')} دولار');
      expect(_uAr.money(26.1, 'USD', signed: true), '${_i('+26.1')} دولار');
      expect(_uAr.money(1200.5, 'EUR'), '${_i('1,200.5')} ${_i('EUR')}');
    });

    test('code in a compact tile: the whole value is one isolated run; EN unchanged', () {
      expect(_uEn.moneyCode(-52.15, 'USD'), '−52.15 USD');
      expect(_uEn.moneyCode(26.1, 'USDC', signed: true), '+26.1 USD');
      expect(_uAr.moneyCode(-52.15, 'USD'), _i('−52.15 USD'));
      expect(_uAr.moneyCode(33.25, 'USD'), _i('33.25 USD'));
    });

    test('percent units: the "%" stays inside the isolate', () {
      expect(_uEn.pctPerTrade(1), '1% per trade');
      expect(_uEn.pctPerDay(3), '3% a day');
      expect(_uEn.pctBelowPeak(10), '10% below the peak');
      expect(_uAr.pctPerTrade(1), '${_i('1%')} لكل صفقة');
      expect(_uAr.pctPerDay(3), '${_i('3%')} يومياً');
      expect(_uAr.pctBelowPeak(10), '${_i('10%')} تحت القمة');
      expect(_uAr.pctPerTrade(0.5), '${_i('0.5%')} لكل صفقة');
      expect(_uAr.signedPercent(-8.1), _i('−8.1%'));
      expect(_uEn.signedPercent(12.3), '+12.3%');
    });

    test('leverage ratio isolated whole; lots; symbol; currency name', () {
      expect(_uEn.leverage(100), '1:100');
      expect(_uAr.leverage(100), _i('1:100'));
      expect(_uEn.lots(0.03), '0.03 lots');
      expect(_uAr.lots(0.03), '${_i('0.03')} لوت');
      expect(_uAr.lotsValue(0.1), _i('0.1'));
      expect(_uAr.symbol('XAU/USD'), _i('XAU/USD'));
      expect(_uEn.symbol('XAU/USD'), 'XAU/USD');
      expect(_uEn.currencyName('USD'), 'USD');
      expect(_uAr.currencyName('USDT'), 'الدولار');
      expect(_uAr.currencyName('EUR'), _i('EUR'));
    });

    test('price per interval (subscribers, plan buttons)', () {
      expect(_uEn.pricePer('29', 'USD', monthly: true), '29 USD / month');
      expect(_uEn.pricePer('1,200.50', 'EUR', monthly: false), '1,200.50 EUR / year');
      expect(_uAr.pricePer('29', 'USD', monthly: true), '${_i('29')} دولارًا / شهر');
      expect(_uAr.pricePer('1,200.50', 'EUR', monthly: false), '${_i('1,200.50')} ${_i('EUR')} / سنة');
      expect(priceLine(_ar, 9.99, 'USD', PlanInterval.month), '${_i('9.99')} دولار / شهر');
      expect(priceLine(_en, 9.99, 'USD', null), '9.99 USD');
    });

    test('join keeps each phrase whole; stripBidiIsolates gives the plain text', () {
      expect(UnitText.join(['a', '', 'b']), 'a · b');
      expect(stripBidiIsolates(_uAr.pctPerTrade(1)), '1% لكل صفقة');
      expect(_en.isArabic, isFalse);
      // الإنجليزي بلا ولا علامة عزل
      for (final s in [_uEn.money(1, 'USD'), _uEn.pctPerDay(3), _uEn.leverage(5), _uEn.lots(1), _uEn.signedPercent(-1)]) {
        expect(s.contains(RegExp('[\u2066-\u2069]')), isFalse, reason: s);
      }
    });

    test('other templates now taking isolated values: running %, leverage helper, coach account line', () {
      expect(_en.labRunning(_uEn.percentText('45%')), 'Running · 45%');
      expect(_ar.labRunning(_uAr.percentText('45%')), 'قيد التشغيل · ${_i('45%')}');
      expect(_en.riskLeverageUnit(_uEn.leverage(100), _uEn.number(100)), 'Used for the margin of AI setups. 1:100 = 100.');
      expect(_ar.riskLeverageUnit(_uAr.leverage(100), _uAr.number(100)),
          'تُستخدم لحساب الهامش في فرص الذكاء الاصطناعي. ${_i('1:100')} = ${_i('100')}.');
      expect(_en.coachAccountLine(r'$10,000.00', _uEn.leverage(100)), r'Account $10,000.00 · leverage 1:100');
      expect(_ar.coachAccountLine('X', _uAr.leverage(100)), 'الحساب X · رافعة ${_i('1:100')}');
      expect(statusText(_ar, BacktestRun.fromJson(backtestJson(status: 'running', progress: 45))!),
          'قيد التشغيل · ${_i('45%')}');
    });
  });

  // ── 2) ترتيب الرسم بالـ RTL (بلا golden) ─────────────────────────

  group('RTL render order', () {
    testWidgets('Profile summary reads 10,000 → دولار → 1% → لكل صفقة → 3% → يومياً, "1%" stays "1%"', (tester) async {
      final text = riskLimitsSummary(_ar, _set());
      _readsRightToLeft(text, ['10,000', 'دولار', '1%', 'لكل صفقة', '3%', 'يومياً']);
      // جوّا العزل: "1" على يسار "%" (مش "%1")
      final tp = _rtl(text);
      final one = text.indexOf('1%');
      expect(_x(tp, text, '1', from: one), lessThan(_x(tp, text, '%', from: one)));
      tp.dispose();
    });

    testWidgets('size inputs, leverage, signed numbers keep their order inside Arabic', (tester) async {
      _readsRightToLeft(_ar.sizeInputs(_uAr.percent(1), _uAr.money(10000, 'USD'), _uAr.money(4.5, 'USD')),
          ['1%', 'من', '10,000', 'دولار', 'والوقف', '4.5', 'دولار']);
      final ratio = _ar.coachAccountLine('X', _uAr.leverage(100));
      final tp = _rtl(ratio);
      expect(_x(tp, ratio, '1:'), lessThan(_x(tp, ratio, '100')), reason: '"1:100", not "100:1"');
      tp.dispose();
      final ret = '${_ar.labStatReturn} ${_uAr.signedPercent(-8.1)}';
      final tp2 = _rtl(ret);
      expect(_x(tp2, ret, '−'), lessThan(_x(tp2, ret, '8.1')), reason: 'the minus stays in front');
      tp2.dispose();
    });
  });

  // ── 3) Profile ───────────────────────────────────────────────────

  group('Profile risk summary', () {
    test('EN unchanged; AR = isolated numbers, "دولار", one template per unit', () {
      expect(riskLimitsSummary(_en, _set()), '10,000 USD · 1% per trade · 3% a day');
      final ar = riskLimitsSummary(_ar, _set());
      expect(ar, '${_i('10,000')} دولار · ${_i('1%')} لكل صفقة · ${_i('3%')} يومياً');
      expect(stripBidiIsolates(ar), '10,000 دولار · 1% لكل صفقة · 3% يومياً');
    });

    testWidgets('AR + dark + text 2.0: the summary is one Text, no overflow', (tester) async {
      await _openProfile(tester, large: true);
      expect(find.text('${_i('10,000')} دولار · ${_i('1%')} لكل صفقة · ${_i('3%')} يومياً'), findsOneWidget);
      expect(find.textContaining('USD'), findsNothing);
      expect(tester.takeException(), isNull);
    });

    testWidgets('EN row unchanged', (tester) async {
      await _openProfile(tester, locale: 'en');
      expect(find.text('10,000 USD · 1% per trade · 3% a day'), findsOneWidget);
    });
  });

  // ── 4) Risk limits screen ────────────────────────────────────────

  group('Risk limits screen', () {
    testWidgets('AR helpers: "% …" phrase · isolated amount in "دولار"; account in "الدولار"; leverage ratio isolated',
        (tester) async {
      await _openLimits(tester);
      for (final t in [
        'الرصيد الذي تتداول به، بعملة الدولار. لا نتصل بوسيطك أبدًا.',
        '% من الحساب لكل صفقة · ${_i('100')} دولار',
        '% من الحساب في اليوم · ${_i('300')} دولار',
        '% من الحساب تحت أعلى نقطة وصلها · ${_i('1,000')} دولار',
        'تُستخدم لحساب الهامش في فرص الذكاء الاصطناعي. ${_i('1:100')} = ${_i('100')}.',
      ]) {
        expect(find.text(t), findsOneWidget, reason: t);
      }
      // الرمز بالخانة الصغيرة معزول
      final account = tester.widget<TextField>(find.byType(TextField).at(0));
      expect(account.decoration!.suffixText, _i('USD'));
    });

    testWidgets('AR leverage: "1:" sits on the left of the number (reads 1:100); EN keeps the "1:" prefix',
        (tester) async {
      await _openLimits(tester);
      final lev = find.byType(TextField).at(4);
      final field = tester.widget<TextField>(lev);
      // R9c: "1:" نفسه معزول (كان بينرسم ":1")
      expect((field.decoration!.prefixText, field.decoration!.suffixText), (null, _i('1:')));
      expect((field.textAlign, field.textDirection), (TextAlign.left, TextDirection.ltr));
      final ratio = find.descendant(of: lev, matching: find.text(_i('1:')));
      final input = find.descendant(of: lev, matching: find.byType(EditableText));
      expect(tester.getRect(ratio).right, lessThanOrEqualTo(tester.getRect(input).left + 1));

      await _openLimits(tester, locale: 'en');
      final en = tester.widget<TextField>(find.byType(TextField).at(4));
      expect((en.decoration!.prefixText, en.decoration!.suffixText), ('1:', null));
      expect(find.text('% of account per trade · 100 USD'), findsOneWidget);
      expect(find.text('The balance you trade with, in USD. We never connect to your broker.'), findsOneWidget);
    });

    testWidgets('AR + text 2.0: no overflow', (tester) async {
      await _openLimits(tester, large: true);
      expect(tester.takeException(), isNull);
    });
  });

  // ── 5) AI setup Size ─────────────────────────────────────────────

  group('AI setup Size section', () {
    testWidgets('AR: lots + risk tiles isolated (code), inputs line in "دولار", spoken without marks', (tester) async {
      final handle = tester.ensureSemantics();
      await _openSetup(tester);
      expect(find.text(_i('0.07')), findsOneWidget);
      expect(find.text(_i('33.25 USD')), findsOneWidget);
      expect(find.text('${_i('1%')} من ${_i('10,000')} دولار، والوقف على بُعد ${_i('4.5')} دولار'), findsOneWidget);
      expect(
        find.bySemanticsLabel('تقدير حجم الصفقة: 0.07 لوت، والمخاطرة 33.25 دولار. حُسبت على الخادم. '
            '1% من 10,000 دولار، والوقف على بُعد 4.5 دولار. تقدير من حدود المخاطرة الخاصة بك، وليس نصيحة'),
        findsOneWidget,
      );
      handle.dispose();
    });

    testWidgets('EN unchanged', (tester) async {
      await _openSetup(tester, locale: 'en');
      expect(find.text('0.07'), findsOneWidget);
      expect(find.text('33.25 USD'), findsOneWidget);
      expect(find.text('1% of 10,000 USD, stop 4.5 USD away'), findsOneWidget);
    });

    testWidgets('AR + text 2.0: no overflow', (tester) async {
      await _openSetup(tester, large: true);
      expect(find.textContaining('دولار'), findsWidgets);
      expect(tester.takeException(), isNull);
    });
  });

  // ── 6) Strategy lab + Signals card ───────────────────────────────

  group('Strategy lab results', () {
    testWidgets('AR result: tiles, equity labels, trade prices + results isolated; EN unchanged', (tester) async {
      await _openLab(tester, AppRoutes.backtestResult('bt-1'));
      for (final v in [_i('+12.3%'), _i('38.3%'), _i('+26.1 USD'), _i('−8.1%')]) {
        expect(find.text(v), findsOneWidget, reason: v);
      }
      expect(find.text('البداية ${_i('10,000')}'), findsOneWidget);
      expect(find.text('النهاية ${_i('9,500')}'), findsOneWidget);
      final painter = _equityPainter(tester);
      expect((painter.highLabel, painter.lowLabel), ('الأعلى ${_i('10,450')}', 'الأدنى ${_i('9,080')}'));
      expect(find.text('${_ar.labTradeWin} ${_uAr.signedPercent(1.25)}'), findsWidgets);
      expect(find.textContaining('عند ${_i('2,040.5')}'), findsWidgets);
      expect(find.textContaining('عند ${_i('2,045.25')}'), findsWidgets);
      expect(find.textContaining('تكلفة الذهب ${_i('0.25')} لكل وحدة'), findsOneWidget);

      await _openLab(tester, AppRoutes.backtestResult('bt-1'), locale: 'en');
      for (final v in ['+12.3%', '38.3%', '+26.1 USD', '−8.1%', 'Start 10,000', 'End 9,500']) {
        expect(find.text(v), findsOneWidget, reason: v);
      }
      expect(find.textContaining('at 2,040.5'), findsWidgets);
    });

    testWidgets('AR past backtests row: status · total return isolated; spoken without marks', (tester) async {
      final handle = tester.ensureSemantics();
      await _openLab(tester, AppRoutes.strategyLab);
      await scrollTo(tester, find.byType(PastBacktestRow));
      expect(find.text('مكتمل · العائد الكلي ${_i('+12.3%')}'), findsOneWidget);
      final label = tester.getSemantics(find.byType(PastBacktestRow)).label;
      expect(label, contains('مكتمل · العائد الكلي +12.3%'));
      expect(label.contains(RegExp('[\u2066-\u2069]')), isFalse);
      handle.dispose();
    });

    testWidgets('Signals tab card tiles (max 3) come from the same formatter', (tester) async {
      usePhoneSize(tester);
      final metrics = BacktestRun.fromJson(backtestJson(metrics: fullMetrics))!.metrics!;
      late List<StatTileData> ar;
      await tester.pumpWidget(await testScope(
        TestApp(home: Builder(builder: (context) {
          ar = backtestStatTiles(context, metrics, max: 3, currency: 'USD');
          return const SizedBox();
        })),
        locale: 'ar',
      ));
      await tester.pumpAndSettle();
      expect(ar.map((t) => t.value), [_i('+12.3%'), _i('38.3%'), '47']);
      expect(ar.first.spoken, 'العائد الكلي +12.3%');
    });

    testWidgets('AR result at text 2.0: no overflow', (tester) async {
      await _openLab(tester, AppRoutes.backtestResult('bt-1'), large: true);
      expect(tester.takeException(), isNull);
    });
  });

  // ── 7) Subscribers ───────────────────────────────────────────────

  group('subscribers prices', () {
    testWidgets('AR: price + currency + interval from one template; EN unchanged', (tester) async {
      await _openSubscribers(tester);
      expect(find.text('${_i('29')} دولارًا / شهر'), findsOneWidget);
      expect(find.text('${_i('1,200.50')} ${_i('EUR')} / سنة'), findsOneWidget);
      await _openSubscribers(tester, locale: 'en');
      expect(find.text('29 USD / month'), findsOneWidget);
      expect(find.text('1,200.50 EUR / year'), findsOneWidget);
    });
  });
}
