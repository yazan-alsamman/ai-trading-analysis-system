import 'package:flutter/material.dart';
import 'package:flutter/rendering.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:trading_app/core/format/unit_text.dart';
import 'package:trading_app/core/theme/app_typography.dart';
import 'package:trading_app/core/theme/theme_mode_provider.dart';
import 'package:trading_app/core/widgets/page_header.dart';
import 'package:trading_app/core/widgets/whole_word_title.dart';
import 'package:trading_app/features/triad/data/triad_repository.dart';
import 'package:trading_app/features/triad/views/triad_screen.dart';
import 'package:trading_app/features/triad/views/triad_setup_screen.dart';
import 'package:trading_app/features/triad/widgets/triad_parts.dart';
import 'package:trading_app/l10n/app_localizations.dart';

import '../../helpers/fake_triad.dart';
import '../../helpers/test_app.dart';

// MOBILE-TRIAD: إصلاحات تجربة الهاتف (PR #167): التاريخ والحجم باتجاه السطر
// بالعربي، مربع ربح الحساب التجريبي مخفي بالتداول الورقي، الرقم مع وحدته ما بينكسر
// (حتى بخط ×2)، عنوان الشاشة بنفس نمط باقي العناوين، وملاحظة المصدر لكل صفقة.
// خطوط حقيقية (متل فحص L1) حتى قياس الأسطر يكون متل الجهاز.

final _en = AppLocalizations(const Locale('en'));
final _ar = AppLocalizations(const Locale('ar'));

String _nb(String text) => text.replaceAll(' ', kNbsp);

Future<void> _loadAppFonts() async {
  const families = {
    'Inter': ['inter/Inter-Regular.ttf', 'inter/Inter-Medium.ttf', 'inter/Inter-SemiBold.ttf', 'inter/Inter-Bold.ttf'],
    'JetBrainsMono': ['jetbrains_mono/JetBrainsMono-Regular.ttf', 'jetbrains_mono/JetBrainsMono-Medium.ttf'],
    'InstrumentSerif': ['instrument_serif/InstrumentSerif-Regular.ttf', 'instrument_serif/InstrumentSerif-Italic.ttf'],
    'IBMPlexSansArabic': [
      'ibm_plex_sans_arabic/IBMPlexSansArabic-Regular.ttf',
      'ibm_plex_sans_arabic/IBMPlexSansArabic-Medium.ttf',
      'ibm_plex_sans_arabic/IBMPlexSansArabic-SemiBold.ttf',
    ],
    'NotoNaskhArabic': ['noto_naskh_arabic/NotoNaskhArabic.ttf'],
  };
  for (final entry in families.entries) {
    final loader = FontLoader(entry.key);
    for (final file in entry.value) {
      loader.addFont(rootBundle.load('assets/fonts/$file'));
    }
    await loader.load();
  }
}

Future<void> _pump(WidgetTester tester, Widget home, FakeTriadRepository repo, {String locale = 'ar', double scale = 1}) async {
  await tester.pumpWidget(const SizedBox());
  usePhoneSize(tester, height: 1400);
  if (scale != 1) useLargeText(tester, scale: scale);
  await tester.pumpWidget(await testScope(
    TestApp(home: home),
    locale: locale,
    prefs: {themeModeStorageKey: 'light'},
    overrides: [triadRepositoryProvider.overrideWithValue(repo)],
  ));
  await tester.pumpAndSettle();
}

Future<void> _openClosed(WidgetTester tester, String label) async {
  await tester.tap(find.text(label));
  await tester.pumpAndSettle();
}

Future<void> _chooseSource(WidgetTester tester, String label) async {
  await tester.tap(find.widgetWithText(ChoiceChip, label));
  await tester.pumpAndSettle();
}

/// النص كما بيظهر (بلا علامات العزل) + اتجاه الفقرة
({String text, TextDirection direction}) _paragraph(WidgetTester tester, Finder finder) {
  final render = tester.renderObject<RenderParagraph>(finder);
  return (text: stripBidiIsolates(render.text.toPlainText()), direction: render.textDirection);
}

Finder _richContaining(String part) =>
    find.byWidgetPredicate((w) => w is RichText && stripBidiIsolates(w.text.toPlainText()).contains(part));

/// أول حرف وآخر حرف على نفس السطر = سطر واحد
bool _oneLine(WidgetTester tester, Finder finder) {
  final render = tester.renderObject<RenderParagraph>(finder);
  final end = render.text.toPlainText().length;
  final first = render.getOffsetForCaret(const TextPosition(offset: 0), Rect.zero).dy;
  final last = render.getOffsetForCaret(TextPosition(offset: end), Rect.zero).dy;
  return first == last;
}

FakeTriadRepository _repo({double totalR = -14.48, double profitUsd = 34.08}) => FakeTriadRepository(
      closed: {
        'demo_account': [triadSetupJson(id: 'd1', state: 'closed', closedTs: '2026-12-22T12:00:00Z')],
        'paper': [triadSetupJson(id: 'p1', state: 'closed', source: 'paper', r: 0.8)],
        'all': [
          triadSetupJson(id: 'd1', state: 'closed', closedTs: '2026-12-22T12:00:00Z'),
          triadSetupJson(id: 'p1', state: 'closed', source: 'paper', r: 0.8),
        ],
      },
      summary: triadSummaryJson(totalR: totalR, meanR: -4.83, profitUsd: profitUsd),
    );

void main() {
  setUpAll(_loadAppFonts);

  group('1 · dates and size read in the Arabic direction', () {
    testWidgets('timeline date reads "22 ديسمبر …" right to left; size "0.1 لوت" too', (tester) async {
      await _pump(tester, const TriadSetupScreen(setupId: 'd1'), _repo());
      final date = _paragraph(tester, _richContaining('ديسمبر'));
      expect(date.text, startsWith('22 ديسمبر'));
      expect(date.direction, TextDirection.rtl, reason: 'a date is never forced LTR');

      final size = _paragraph(tester, _richContaining('لوت'));
      expect(size.text, _nb('0.1 لوت'));
      expect(size.direction, TextDirection.rtl);

      // سعر الخروج رقم صافي: LTR بخط الأرقام
      final price = tester.widget<Text>(find.text('2,659.00'));
      expect(price.textDirection, TextDirection.ltr);
    });

    testWidgets('list cards: the closing date line follows the Arabic direction', (tester) async {
      await _pump(tester, const TriadScreen(), _repo());
      await _openClosed(tester, _ar.triadTabClosed);
      final line = _paragraph(tester, _richContaining('ديسمبر'));
      expect(line.text, contains('22 ديسمبر'));
      expect(line.direction, TextDirection.rtl);
    });
  });

  group('2 · demo profit tile only where it applies', () {
    testWidgets('shown for demo account and all, hidden for paper (no misleading 0)', (tester) async {
      await _pump(tester, const TriadScreen(), _repo(), locale: 'en');
      await _openClosed(tester, _en.triadTabClosed);
      expect(find.text(_en.triadProfitDemo), findsOneWidget);

      await _chooseSource(tester, _en.triadSourcePaper);
      expect(find.text(_en.triadProfitDemo), findsNothing);
      expect(find.textContaining('USD'), findsNothing);
      expect(find.text(_en.triadTotalR), findsOneWidget, reason: 'the R tiles stay');

      await _chooseSource(tester, _en.triadSourceAll);
      expect(find.text(_en.triadProfitDemo), findsOneWidget);
    });

    testWidgets('Arabic: hidden for «تداول ورقي»', (tester) async {
      await _pump(tester, const TriadScreen(), _repo());
      await _openClosed(tester, _ar.triadTabClosed);
      await _chooseSource(tester, _ar.triadSourcePaper);
      expect(find.text(_ar.triadProfitDemo), findsNothing);
    });
  });

  group('3 · number and unit never break apart', () {
    for (final scale in [1.0, 2.0]) {
      for (final locale in ['ar', 'en']) {
        testWidgets('summary tiles on one line ($locale, ×$scale)', (tester) async {
          await _pump(tester, const TriadScreen(), _repo(), locale: locale, scale: scale);
          final l10n = locale == 'ar' ? _ar : _en;
          await _openClosed(tester, l10n.triadTabClosed);
          for (final value in ['−14.48 R', '−4.83 R', '+34.08 USD']) {
            final finder = find.text(_nb(value));
            expect(finder, findsOneWidget, reason: value);
            expect(_oneLine(tester, finder), isTrue, reason: '$value stays on one line');
          }
          expect(tester.takeException(), isNull);
        });
      }
    }

    test('values use a no-break space between number and unit', () {
      expect(triadKeepTogether('+34.08 USD'), '+34.08${kNbsp}USD');
      expect(triadKeepTogether('+34.08 USD').contains(' '), isFalse);
    });
  });

  group('4 · title style', () {
    testWidgets('TRIAD title = the same page-title style as other screens; Arabic uses the Arabic title face', (tester) async {
      await _pump(tester, const TriadScreen(), _repo());
      final context = tester.element(find.byType(TriadScreen));
      final expected = Theme.of(context).textTheme.displaySmall;
      final triad = tester.widget<WholeWordTitle>(find.descendant(of: find.byType(PageHeader), matching: find.byType(WholeWordTitle)));
      expect(triad.style, expected);
      expect(triad.style!.fontFamily, AppFonts.displayArabic, reason: 'Latin "TRIAD" uses the same face as Arabic titles');

      // شاشة تانية بنفس الرأس المشترك: نفس النمط بالظبط
      await tester.pumpWidget(const SizedBox());
      await tester.pumpWidget(await testScope(
        TestApp(home: Scaffold(body: PageHeader(title: _ar.labTitle, back: const PageBackButton()))),
        locale: 'ar',
        prefs: {themeModeStorageKey: 'light'},
      ));
      await tester.pumpAndSettle();
      expect(tester.widget<WholeWordTitle>(find.byType(WholeWordTitle)).style, triad.style);
    });
  });

  group('5 · source note per trade', () {
    testWidgets('demo-account trade: «حساب تجريبي» note only', (tester) async {
      await _pump(tester, const TriadSetupScreen(setupId: 'd1'), _repo());
      expect(find.text(_ar.triadNoteDemo), findsOneWidget);
      expect(find.text(_ar.triadNotePaper), findsNothing);
      expect(find.textContaining('حساب تجريبي (تداول ورقي)'), findsNothing);
    });

    testWidgets('paper trade: «تداول ورقي» note only', (tester) async {
      await _pump(tester, const TriadSetupScreen(setupId: 'p1'), _repo());
      expect(find.text(_ar.triadNotePaper), findsOneWidget);
      expect(find.text(_ar.triadNoteDemo), findsNothing);
    });

    test('notes name one source each, in en and ar', () {
      for (final l10n in [_en, _ar]) {
        expect(l10n.triadNoteDemo, startsWith(l10n.triadSourceDemo));
        expect(l10n.triadNotePaper, startsWith(l10n.triadSourcePaper));
        expect(l10n.triadNoteDemo, isNot(contains(l10n.triadSourcePaper)));
      }
    });
  });
}
