// R9c: إصلاحين عرض بالعربي من فحص V5:
// 1) خانة الرافعة بتنقرا "1:100" (كانت ":1100"): "1:" معزول LTR لازق بالرقم،
//    والعنوان / الشرح / الغلط باتجاه التطبيق، والكتابة أرقام بس.
// 2) أسعار الخطط بالعربي كلها "دولار" (حتى السعر الكبير)؛ "USD" بالعربي بس
//    بمربعات مختبر الاستراتيجيات الصغيرة. الإنجليزي ما تغيّر.

import 'package:flutter/material.dart';
import 'package:flutter/rendering.dart';
import 'package:flutter_test/flutter_test.dart';

import 'package:trading_app/core/format/unit_text.dart';
import 'package:trading_app/features/community/models/expert_plan.dart';
import 'package:trading_app/features/community/widgets/plan_card.dart';
import 'package:trading_app/features/risk/views/risk_limits_screen.dart';
import 'package:trading_app/l10n/app_localizations.dart';

import '../../helpers/fake_risk_profile.dart';
import '../../helpers/test_app.dart';

const _lri = '\u2066';
const _pdi = '\u2069';

/// معزول
String _i(String s) => '$_lri$s$_pdi';

final _en = AppLocalizations(const Locale('en'));
final _ar = AppLocalizations(const Locale('ar'));
final _uEn = UnitText(_en);
final _uAr = UnitText(_ar);

Future<void> _openLimits(WidgetTester tester, {String locale = 'ar', bool large = false}) async {
  await tester.pumpWidget(const SizedBox());
  usePhoneSize(tester, height: 4000);
  if (large) useLargeText(tester);
  await tester.pumpWidget(await testScope(
    const TestApp(home: RiskLimitsScreen()),
    locale: locale,
    overrides: [riskServerOverride(FakeRiskProfileServer(profile: setRiskProfileJson()))],
  ));
  await tester.pumpAndSettle();
}

Finder get _lev => find.byType(TextField).at(4);

/// x (عالشاشة) لمنتصف الحرف رقم [index] بفقرة
double _paragraphX(RenderParagraph p, int index) {
  final box = p.getBoxesForSelection(TextSelection(baseOffset: index, extentOffset: index + 1)).single;
  return p.localToGlobal(Offset((box.left + box.right) / 2, 0)).dx;
}

/// x (عالشاشة) لمنتصف الحرف رقم [index] بالمكتوب بالخانة
double _inputX(WidgetTester tester, Finder field, int index) {
  final editable = tester.state<EditableTextState>(find.descendant(of: field, matching: find.byType(EditableText)));
  final render = editable.renderEditable;
  final box = render.getBoxesForSelection(TextSelection(baseOffset: index, extentOffset: index + 1)).single;
  return render.localToGlobal(Offset((box.left + box.right) / 2, 0)).dx;
}

/// خانة الرافعة بتنقرا "1:<الرقم>" من اليسار لليمين: "1" ثم ":" ثم أرقام المكتوب
void _expectReadsOneColon(WidgetTester tester, {required String lead}) {
  final field = _lev;
  final text = tester.widget<TextField>(field).controller!.text;
  expect(text, isNotEmpty);
  final paragraph = tester.renderObject<RenderParagraph>(find.descendant(of: field, matching: find.text(lead)));
  final plain = paragraph.text.toPlainText();
  final one = _paragraphX(paragraph, plain.indexOf('1'));
  final colon = _paragraphX(paragraph, plain.indexOf(':'));
  expect(one, lessThan(colon), reason: '"1" before ":" (was drawn ":1")');
  var last = colon;
  for (var i = 0; i < text.length; i++) {
    final x = _inputX(tester, field, i);
    expect(x, greaterThan(last), reason: 'digit $i of "$text" after "1:"');
    last = x;
  }
}

/// كل مقطع على يمين يلي قبله بفقرة RTL (جوّا المعزول LTR)
void _ltrInsideRtl(String text, List<String> parts) {
  final tp = TextPainter(text: TextSpan(text: text, style: const TextStyle(fontSize: 14)), textDirection: TextDirection.rtl)
    ..layout(maxWidth: 4000);
  var from = 0;
  double? last;
  for (final p in parts) {
    final i = text.indexOf(p, from);
    expect(i, isNot(-1), reason: p);
    final boxes = tp.getBoxesForSelection(TextSelection(baseOffset: i, extentOffset: i + p.length));
    final x = boxes.map((b) => b.left).reduce((a, b) => a < b ? a : b);
    if (last != null) expect(x, greaterThan(last), reason: '"$p" must be right of the part before it in "$text"');
    last = x;
    from = i + p.length;
  }
  tp.dispose();
}

/// كل مقطع على يسار يلي قبله (قراءة عربية من اليمين لليسار)
void _readsRightToLeft(String text, List<String> parts) {
  final tp = TextPainter(text: TextSpan(text: text, style: const TextStyle(fontSize: 14)), textDirection: TextDirection.rtl)
    ..layout(maxWidth: 4000);
  var from = 0;
  double? last;
  for (final p in parts) {
    final i = text.indexOf(p, from);
    expect(i, isNot(-1), reason: p);
    final boxes = tp.getBoxesForSelection(TextSelection(baseOffset: i, extentOffset: i + p.length));
    final x = boxes.map((b) => b.left).reduce((a, b) => a < b ? a : b);
    if (last != null) expect(x, lessThan(last), reason: '"$p" must be left of the part before it in "$text"');
    last = x;
    from = i + p.length;
  }
  tp.dispose();
}

const _monthly = ExpertPlan(id: 'p1', name: 'Basic', price: 9.99, currency: 'USD', interval: PlanInterval.month);
const _pro = ExpertPlan(id: 'p2', name: 'Pro', price: 29, currency: 'USD', interval: PlanInterval.month);
const _euro = ExpertPlan(id: 'p3', name: 'Desk', price: 1200.5, currency: 'EUR', interval: PlanInterval.year);

Future<void> _pumpPlans(WidgetTester tester, String locale) async {
  await tester.pumpWidget(const SizedBox());
  usePhoneSize(tester, height: 2000);
  await tester.pumpWidget(await testScope(
    TestApp(
      home: Scaffold(
        body: ListView(children: [
          for (final p in [_monthly, _pro, _euro])
            PlanCard(plan: p, action: PlanCardAction.subscribe, onSubscribe: () {}),
        ]),
      ),
    ),
    locale: locale,
  ));
  await tester.pumpAndSettle();
}

void main() {
  // ── 1) خانة الرافعة ─────────────────────────────────────────────

  group('leverage field', () {
    test('"1:" lead comes from the leverage template; isolated in Arabic only', () {
      expect(_uEn.leverageLead, '1:');
      expect(_uAr.leverageLead, _i('1:'));
    });

    testWidgets('AR text 1.0: "1:" on the left of the number, drawn "1:" (not ":1"); reads 1:100', (tester) async {
      await _openLimits(tester);
      final field = tester.widget<TextField>(_lev);
      expect((field.decoration!.prefixText, field.decoration!.suffixText), (null, _i('1:')));
      expect((field.textAlign, field.textDirection), (TextAlign.left, TextDirection.ltr));
      expect(field.controller!.text, '100');
      _expectReadsOneColon(tester, lead: _i('1:'));
      // العنوان والشرح باتجاه التطبيق (يمين)
      final box = tester.getRect(_lev);
      final label = tester.getRect(find.descendant(of: _lev, matching: find.text(_ar.riskLeverageLabel)));
      expect(label.right, greaterThan(box.center.dx));
      final helper = tester.getRect(find.descendant(of: _lev, matching: find.textContaining('تُستخدم لحساب الهامش')));
      expect(helper.right, greaterThan(box.center.dx));
      expect(tester.takeException(), isNull);
    });

    testWidgets('AR text 2.0: still reads 1:100, no overflow', (tester) async {
      await _openLimits(tester, large: true);
      await scrollTo(tester, _lev);
      _expectReadsOneColon(tester, lead: _i('1:'));
      expect(tester.takeException(), isNull);
    });

    testWidgets('AR typing: digits only, the lead stays "1:" before them', (tester) async {
      await _openLimits(tester);
      await tester.enterText(_lev, '2a5');
      await tester.pumpAndSettle();
      expect(tester.widget<TextField>(_lev).controller!.text, '25');
      _expectReadsOneColon(tester, lead: _i('1:'));
      await tester.enterText(_lev, '500');
      await tester.pumpAndSettle();
      expect(tester.widget<TextField>(_lev).controller!.text, '500');
      _expectReadsOneColon(tester, lead: _i('1:'));
    });

    testWidgets('AR error: under the field, on the app side (right); EN on the left', (tester) async {
      for (final locale in ['ar', 'en']) {
        await _openLimits(tester, locale: locale);
        await tester.enterText(_lev, '0');
        await tester.pumpAndSettle();
        final l10n = locale == 'ar' ? _ar : _en;
        await scrollTo(tester, find.text(l10n.save));
        await tester.tap(find.text(l10n.save));
        await tester.pumpAndSettle();
        final error = tester.widget<TextField>(_lev).decoration!.errorText;
        expect(error, isNotNull, reason: locale);
        final box = tester.getRect(_lev);
        final rect = tester.getRect(find.descendant(of: _lev, matching: find.text(error!)));
        final input = tester.getRect(find.descendant(of: _lev, matching: find.byType(EditableText)));
        expect(rect.top, greaterThan(input.bottom), reason: 'error under the input ($locale)');
        if (locale == 'ar') {
          expect(rect.right, greaterThan(box.center.dx));
          _expectReadsOneColon(tester, lead: _i('1:'));
        } else {
          expect(rect.left, lessThan(box.center.dx));
        }
      }
    });

    testWidgets('EN unchanged: "1:" prefix before the number', (tester) async {
      await _openLimits(tester, locale: 'en');
      final field = tester.widget<TextField>(_lev);
      expect((field.decoration!.prefixText, field.decoration!.suffixText), ('1:', null));
      _expectReadsOneColon(tester, lead: '1:');
    });

    test('every other leverage display reads 1:100 (helper, coach account line) in both languages', () {
      final helperAr = _ar.riskLeverageUnit(_uAr.leverage(100), _uAr.number(100));
      final coachAr = _ar.coachAccountLine('X', _uAr.leverage(100));
      for (final s in [helperAr, coachAr]) {
        _ltrInsideRtl(s, ['1', ':', '100']);
      }
      expect(_en.riskLeverageUnit(_uEn.leverage(100), _uEn.number(100)), contains('1:100'));
      expect(_en.coachAccountLine('X', _uEn.leverage(100)), 'Account X · leverage 1:100');
    });
  });

  // ── 2) أسعار الخطط ─────────────────────────────────────────────

  group('plan prices', () {
    testWidgets('AR: large and small prices say "دولار" (number first, then the word, then the period)',
        (tester) async {
      await _pumpPlans(tester, 'ar');
      // الكبير
      expect(find.text('${_i('9.99')} دولار / شهر'), findsOneWidget);
      expect(find.text('${_i('29')} دولارًا / شهر'), findsOneWidget);
      expect(find.text('${_i('1,200.50')} ${_i('EUR')} / سنة'), findsOneWidget);
      // الصغير (زر الاشتراك)
      expect(find.text('الاشتراك · ${_i('9.99')} دولار / شهر'), findsOneWidget);
      expect(find.text('الاشتراك · ${_i('29')} دولارًا / شهر'), findsOneWidget);
      expect(find.textContaining('USD'), findsNothing);
      _readsRightToLeft('${_i('29')} دولارًا / شهر', ['29', 'دولار', 'شهر']);
      _readsRightToLeft('الاشتراك · ${_i('9.99')} دولار / شهر', ['الاشتراك', '9.99', 'دولار', 'شهر']);
      expect(tester.takeException(), isNull);
    });

    testWidgets('AR at text 2.0: plan cards fit', (tester) async {
      useLargeText(tester);
      await _pumpPlans(tester, 'ar');
      expect(find.textContaining('دولار'), findsWidgets);
      expect(tester.takeException(), isNull);
    });

    testWidgets('EN unchanged: "9.99 USD / month", button "Subscribe · 29 USD / month"', (tester) async {
      await _pumpPlans(tester, 'en');
      expect(find.text('9.99 USD / month'), findsOneWidget);
      expect(find.text('29 USD / month'), findsOneWidget);
      expect(find.text('1,200.50 EUR / year'), findsOneWidget);
      expect(find.text('Subscribe · 29 USD / month'), findsOneWidget);
      expect(find.textContaining('دولار'), findsNothing);
    });

    test('AR running-text prices (trial, From) use "دولار"; tiles keep "USD"', () {
      expect(_ar.planFrom(priceLine(_ar, 29, 'USD', PlanInterval.month)), contains('${_i('29')} دولارًا / شهر'));
      expect(_ar.planTrialThen(7, priceLine(_ar, 9.99, 'USD', PlanInterval.month)), contains('${_i('9.99')} دولار'));
      // مربعات المختبر الصغيرة بتضل بالرمز (قرار R9b)
      expect(_uAr.moneyCode(-46.19, 'USD'), _i('−46.19 USD'));
    });
  });
}
