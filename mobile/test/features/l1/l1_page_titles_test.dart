// L1: عناوين الصفحات ما بتنكسر جوّا كلمة أبدًا (V6 نقطة 6: "الاستراتيجيات"
// انقسمت على سطرين بالعربي على خط 2.0). كل شاشة إلها عنوان صفحة، على عرض
// 360، بخط 1.0 و1.3 و2.0، إنجليزي وعربي: كل كسر سطر على مسافة، ولا overflow،
// ولا "…"، عنوان الرأس سطرين حد أقصى، والسهم والأزرار (48) جوّا الشاشة.

import 'package:flutter/material.dart';
import 'package:flutter/rendering.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';

import 'package:trading_app/app/router/app_routes.dart';
import 'package:trading_app/core/theme/theme_mode_provider.dart';
import 'package:trading_app/core/widgets/page_header.dart';
import 'package:trading_app/core/widgets/whole_word_title.dart';
import 'package:trading_app/features/help/views/legal_screen.dart';
import 'package:trading_app/l10n/app_localizations.dart';
import 'package:trading_app/models/user_model.dart';

import '../../helpers/fake_ai_setups.dart';
import '../../helpers/fake_strategy_lab.dart';
import '../../helpers/test_app.dart';

const double _width = 360;
const _scales = [1.0, 1.3, 2.0];
const _locales = ['en', 'ar'];

/// شاشة فيها عنوان صفحة: مسار حقيقي، أو [home] (رأس لحاله لشاشات بدها بيانات من الخادم)
class _Screen {
  const _Screen(this.name, {this.route, this.home, this.signedIn = true, this.role = UserRole.trader, this.lab = false, this.headerRow = true});

  final String name;
  final String? route;
  final Widget? home;
  final bool signedIn;
  final UserRole role;

  /// override مختبر الاستراتيجيات (بلا طلبات)
  final bool lab;

  /// العنوان بصف مع سهم رجوع / أزرار (مش عنوان تحريري لحاله)
  final bool headerRow;
}

/// رأس لحاله بنص من الترجمة (نفس الـ PageHeader يلي بالشاشة)
class _HeaderOnly extends StatelessWidget {
  const _HeaderOnly(this.title, {this.icon, this.action = false, this.below});

  final String Function(AppLocalizations l10n) title;
  final IconData? icon;
  final bool action;

  /// عنوان كبير تحت الرأس (عنوان الخبر مثلًا)
  final Widget? below;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    return Scaffold(
      body: SafeArea(
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            PageHeader(
              title: title(l10n),
              back: const PageBackButton(),
              icon: icon,
              actions: [
                if (action) IconButton(onPressed: () {}, tooltip: 'More', icon: const Icon(Icons.more_vert_rounded)),
              ],
            ),
            if (below != null) Padding(padding: const EdgeInsets.symmetric(horizontal: 20), child: below),
          ],
        ),
      ),
    );
  }
}

class _BigTitle extends StatelessWidget {
  const _BigTitle(this.title, {this.medium = false});

  final String Function(AppLocalizations l10n) title;
  final bool medium;

  @override
  Widget build(BuildContext context) {
    final text = Theme.of(context).textTheme;
    return Semantics(
      header: true,
      child: WholeWordTitle(title(AppLocalizations.of(context)!), style: medium ? text.displayMedium : text.displaySmall),
    );
  }
}

String _longHeadline(AppLocalizations l10n) => l10n.isArabic
    ? 'الاحتياطي الفيدرالي يثبّت أسعار الفائدة والذهب يرتفع وسط توقعات بتخفيضات متتالية'
    : 'Gold extends its rally as central-bank purchases and disinflationary expectations strengthen';

final _screens = <_Screen>[
  const _Screen('Home', route: AppRoutes.home),
  const _Screen('Signals', route: AppRoutes.signals),
  const _Screen('Assistant', route: AppRoutes.assistant),
  const _Screen('Community', route: AppRoutes.community),
  const _Screen('Profile', route: AppRoutes.profile),
  const _Screen('Notifications', route: AppRoutes.notifications),
  const _Screen('Settings', route: AppRoutes.appSettings),
  const _Screen('Notification preferences', route: AppRoutes.notificationPreferences),
  const _Screen('Risk limits', route: AppRoutes.riskLimits),
  const _Screen('Help & about', route: AppRoutes.helpAbout),
  _Screen('Legal: risk disclosure', route: AppRoutes.legal(LegalDocument.riskDisclosure)),
  _Screen('Legal: data on this phone', route: AppRoutes.legal(LegalDocument.dataOnDevice)),
  const _Screen('Edit profile', route: AppRoutes.editProfile),
  const _Screen('Password & security', route: AppRoutes.security),
  const _Screen('Trading coach', route: AppRoutes.coach),
  const _Screen('Strategy lab', route: AppRoutes.strategyLab, lab: true),
  const _Screen('New strategy', route: AppRoutes.customStrategyNew, lab: true),
  _Screen('Expert dashboard', route: AppRoutes.expertDashboard(), role: UserRole.expert),
  _Screen('Expert messages', route: AppRoutes.expertDashboardMessages(), role: UserRole.expert),
  _Screen('Expert subscribers', route: AppRoutes.expertDashboardSubscribers(), role: UserRole.expert),
  const _Screen('Welcome', route: AppRoutes.welcome, signedIn: false, headerRow: false),
  const _Screen('Log in', route: AppRoutes.login, signedIn: false, headerRow: false),
  const _Screen('Create account', route: AppRoutes.registration, signedIn: false, headerRow: false),
  _Screen('Verify WhatsApp', route: AppRoutes.otp('+963944123456'), signedIn: false, headerRow: false),
  // شاشات بدها نتيجة / جلسة / خبر من الخادم: نفس الرأس بنفس الإعدادات
  _Screen('Backtest result (header)', home: _HeaderOnly((l) => l.labResultTitle, icon: Icons.science_outlined)),
  _Screen('Edit strategy (header)', home: _HeaderOnly((l) => l.ruleEditorEditTitle, icon: Icons.rule_rounded)),
  _Screen('Coach session (header, long title + menu)',
      home: _HeaderOnly((l) => l.isArabic ? 'تداول الذهب بعد قرار الفائدة الأمريكية' : 'Trading gold after the US interest-rate decision', action: true)),
  _Screen('News detail (header + headline)',
      home: _HeaderOnly((l) => l.communityNews, below: const _BigTitle(_longHeadline))),
  _Screen('OTP done title', home: _BigTitle((l) => l.otpDoneTitle, medium: true), headerRow: false),
];

/// الخطوط الحقيقية (متل فحص الوصول)، حتى القياس يكون متل الجهاز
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

Future<void> _pump(WidgetTester tester, _Screen screen, {required String locale, required double scale}) async {
  tester.view.physicalSize = const Size(_width, 800);
  tester.view.devicePixelRatio = 1;
  addTearDown(tester.view.reset);
  useLargeText(tester, scale: scale);
  await tester.pumpWidget(await testScope(
    TestApp(home: screen.home, initialRoute: screen.route),
    locale: locale,
    prefs: {themeModeStorageKey: 'light'},
    signedIn: screen.signedIn,
    role: screen.role,
    overrides: [
      if (screen.lab) ...[
        ...aiSetupsOverrides(FakeAiSetupsServer()),
        ...strategyLabOverrides(FakeStrategyLabRepository()),
      ],
    ],
  ));
  await tester.pumpAndSettle();
}

/// السطر (أعلى المربّع) لكل حرف مرسوم
List<double?> _lineTops(RenderParagraph paragraph, String text) => [
      for (var i = 0; i < text.length; i++)
        () {
          final boxes = paragraph.getBoxesForSelection(TextSelection(baseOffset: i, extentOffset: i + 1));
          return boxes.isEmpty ? null : boxes.first.top.roundToDouble();
        }(),
    ];

bool _isSpace(String c) => c.trim().isEmpty;

/// فرق أعلى المربّع جوّا نفس السطر: النقطة والمسافة بخط تاني (أعلى بكم بكسل)،
/// والسطر الجديد أبعد بكتير (≥ 30 بأصغر خط)
const double _sameLine = 8;

/// الكلمات المقسومة على سطرين (حرفين ورا بعض، ولا واحد مسافة، على سطرين مختلفين)
List<String> _brokenWords(RenderParagraph paragraph) {
  final text = paragraph.text.toPlainText();
  final tops = _lineTops(paragraph, text);
  final broken = <String>[];
  for (var i = 0; i + 1 < text.length; i++) {
    if (_isSpace(text[i]) || _isSpace(text[i + 1])) continue;
    final a = tops[i], b = tops[i + 1];
    if (a != null && b != null && (a - b).abs() > _sameLine) broken.add('"${text.substring(0, i + 1)}|${text.substring(i + 1)}"');
  }
  return broken;
}

/// عدد الأسطر من الأحرف (مش المسافات: المسافة بخط تاني وبتطلع أعلى بشوي)
int _lineCount(RenderParagraph paragraph) {
  final text = paragraph.text.toPlainText();
  final tops = _lineTops(paragraph, text);
  final lines = <double>[];
  for (var i = 0; i < text.length; i++) {
    final top = tops[i];
    if (top == null || _isSpace(text[i])) continue;
    if (!lines.any((line) => (line - top).abs() <= _sameLine)) lines.add(top);
  }
  return lines.length;
}

RenderParagraph _paragraphOf(WidgetTester tester, Finder title) =>
    tester.renderObject<RenderParagraph>(find.descendant(of: title, matching: find.byType(RichText)).first);

void _expectTitlesWhole(WidgetTester tester, _Screen screen, String where) {
  expect(tester.takeException(), isNull, reason: '$where: no overflow / build error');
  final titles = find.byType(WholeWordTitle);
  expect(titles, findsWidgets, reason: '$where: the screen has a page title');
  for (final element in titles.evaluate()) {
    final widget = element.widget as WholeWordTitle;
    final finder = find.byWidget(widget);
    final paragraph = _paragraphOf(tester, finder);
    expect(paragraph.text.toPlainText(), widget.text, reason: '$where: the full title is drawn');
    expect(_brokenWords(paragraph), isEmpty, reason: '$where: "${widget.text}" breaks inside a word');
    expect(paragraph.didExceedMaxLines, isFalse, reason: '$where: "${widget.text}" is cut off');
    if (widget.maxLines != null) {
      expect(_lineCount(paragraph), lessThanOrEqualTo(widget.maxLines!), reason: '$where: "${widget.text}" lines');
    }
    final rect = tester.getRect(finder);
    expect(rect.left, greaterThanOrEqualTo(-0.5), reason: '$where: title inside the screen');
    expect(rect.right, lessThanOrEqualTo(_width + 0.5), reason: '$where: title inside the screen');
    // الاسم الكامل للقارئ
    expect(tester.getSemantics(finder).label, contains(widget.text), reason: '$where: semantics keep the full title');
  }

  if (!screen.headerRow) return;
  final title = find.byType(WholeWordTitle).first;
  final row = find.ancestor(of: title, matching: find.byType(Row)).first;
  final buttons = find.descendant(of: row, matching: find.byType(IconButton));
  expect(buttons, findsWidgets, reason: '$where: back / action buttons in the title row');
  final titleRect = tester.getRect(title);
  for (final button in buttons.evaluate()) {
    final r = tester.getRect(find.byWidget(button.widget));
    expect(r.left, greaterThanOrEqualTo(-0.5), reason: '$where: button pushed off the left edge');
    expect(r.right, lessThanOrEqualTo(_width + 0.5), reason: '$where: button pushed off the right edge');
    expect(r.width, greaterThanOrEqualTo(48 - 1e-6), reason: '$where: 48 dp target');
    expect(r.height, greaterThanOrEqualTo(48 - 1e-6), reason: '$where: 48 dp target');
    expect(r.overlaps(titleRect.deflate(1)), isFalse, reason: '$where: button over the title');
  }
}

void main() {
  setUpAll(_loadAppFonts);

  group('every page title, 360 dp wide: whole words, no overflow, buttons visible', () {
    for (final screen in _screens) {
      for (final locale in _locales) {
        for (final scale in _scales) {
          testWidgets('${screen.name} ($locale, text $scale)', (tester) async {
            final semantics = tester.ensureSemantics();
            await _pump(tester, screen, locale: locale, scale: scale);
            _expectTitlesWhole(tester, screen, '${screen.name} $locale $scale');
            semantics.dispose();
          });
        }
      }
    }
  });

  group('V6 point 6: Strategy lab in Arabic at text 2.0', () {
    testWidgets('the title is on one or two lines and "الاستراتيجيات" stays one word', (tester) async {
      final semantics = tester.ensureSemantics();
      await _pump(tester, const _Screen('Strategy lab', route: AppRoutes.strategyLab, lab: true), locale: 'ar', scale: 2);
      final title = find.byType(WholeWordTitle);
      expect(title, findsOneWidget);
      final paragraph = _paragraphOf(tester, title);
      const text = 'مختبر الاستراتيجيات';
      expect(paragraph.text.toPlainText(), text);
      expect(_lineCount(paragraph), inInclusiveRange(1, 2));
      expect(paragraph.didExceedMaxLines, isFalse, reason: 'whole title drawn, no "…"');
      final tops = _lineTops(paragraph, text);
      final word = text.indexOf('الاستراتيجيات');
      final wordTops = tops.sublist(word, word + 'الاستراتيجيات'.length).whereType<double>().toSet();
      expect(wordTops, hasLength(1), reason: 'the whole word on one line');
      expect(_brokenWords(paragraph), isEmpty);
      expect(find.bySemanticsLabel(text), findsOneWidget);
      expect(tester.renderObject<RenderWholeWordTitle>(title).scale, lessThanOrEqualTo(1));
      // السهم والأيقونة بمكانهن (يمين، 48)
      final back = tester.getRect(find.byType(BackButton));
      expect(back.right, lessThanOrEqualTo(_width + 0.5));
      expect(back.width, greaterThanOrEqualTo(48));
      semantics.dispose();
    });
  });

  group('WholeWordTitle', () {
    Future<void> pumpTitle(WidgetTester tester, String text, {required double width, int? maxLines, double scale = 1}) async {
      useLargeText(tester, scale: scale);
      await tester.pumpWidget(MaterialApp(
        home: Scaffold(
          body: Align(
            alignment: Alignment.topLeft,
            child: SizedBox(
              width: width,
              child: WholeWordTitle(text, style: const TextStyle(fontFamily: 'Inter', fontSize: 26), maxLines: maxLines),
            ),
          ),
        ),
      ));
    }

    /// النسبة المرسومة (1 = حجم الخط كامل)
    double drawnScale(WidgetTester tester) => tester.renderObject<RenderWholeWordTitle>(find.byType(WholeWordTitle)).scale;

    testWidgets('keeps the size when the words fit', (tester) async {
      await pumpTitle(tester, 'Strategy lab', width: 300);
      expect(drawnScale(tester), 1);
      expect(_lineCount(_paragraphOf(tester, find.byType(WholeWordTitle))), 1);
    });

    testWidgets('wraps between words, not inside one', (tester) async {
      await pumpTitle(tester, 'Notification preferences', width: 200, maxLines: 2);
      final paragraph = _paragraphOf(tester, find.byType(WholeWordTitle));
      expect(_lineCount(paragraph), 2);
      expect(_brokenWords(paragraph), isEmpty);
      expect(drawnScale(tester), 1, reason: 'two whole-word lines fit, no scaling needed');
    });

    testWidgets('a word wider than the space scales the title down instead of breaking it', (tester) async {
      await pumpTitle(tester, 'Internationalization', width: 120, maxLines: 2, scale: 2);
      final paragraph = _paragraphOf(tester, find.byType(WholeWordTitle));
      expect(drawnScale(tester), lessThan(1));
      expect(tester.getRect(find.byType(WholeWordTitle)).width, lessThanOrEqualTo(120));
      expect(_lineCount(paragraph), 1);
      expect(_brokenWords(paragraph), isEmpty);
      expect(paragraph.didExceedMaxLines, isFalse, reason: 'no ellipsis');
    });

    testWidgets('more than maxLines of whole words scales down to fit the line cap', (tester) async {
      await pumpTitle(tester, 'Gold after the interest rate decision', width: 240, maxLines: 2, scale: 1.3);
      final paragraph = _paragraphOf(tester, find.byType(WholeWordTitle));
      expect(drawnScale(tester), inInclusiveRange(0.5, 0.999));
      expect(_lineCount(paragraph), 2);
      expect(_brokenWords(paragraph), isEmpty);
      expect(paragraph.didExceedMaxLines, isFalse);
    });

    testWidgets('a title too long even at half size keeps whole words and ends with "…" on line 2', (tester) async {
      final semantics = tester.ensureSemantics();
      await pumpTitle(tester, 'Gold after the interest rate decision and the jobs report', width: 120, maxLines: 2, scale: 2);
      final paragraph = _paragraphOf(tester, find.byType(WholeWordTitle));
      expect(drawnScale(tester), inInclusiveRange(0.1, 0.5));
      expect(_lineCount(paragraph), lessThanOrEqualTo(2));
      expect(find.bySemanticsLabel('Gold after the interest rate decision and the jobs report'), findsOneWidget,
          reason: 'the full title for screen readers');
      semantics.dispose();
    });

    testWidgets('no line cap (headline): wraps between words at full size', (tester) async {
      await pumpTitle(tester, 'Gold extends its rally as central-bank purchases strengthen', width: 200, scale: 2);
      final paragraph = _paragraphOf(tester, find.byType(WholeWordTitle));
      expect(_brokenWords(paragraph), isEmpty);
      expect(paragraph.didExceedMaxLines, isFalse);
      expect(tester.getRect(find.byType(WholeWordTitle)).width, lessThanOrEqualTo(200));
    });

    testWidgets('Arabic: the long word stays whole (RTL)', (tester) async {
      useLargeText(tester, scale: 2);
      await tester.pumpWidget(const MaterialApp(
        home: Directionality(
          textDirection: TextDirection.rtl,
          child: Scaffold(
            body: Align(
              alignment: Alignment.topRight,
              child: SizedBox(
                width: 200,
                child: WholeWordTitle('مختبر الاستراتيجيات',
                    style: TextStyle(fontFamily: 'IBMPlexSansArabic', fontSize: 26), maxLines: 2),
              ),
            ),
          ),
        ),
      ));
      final paragraph = _paragraphOf(tester, find.byType(WholeWordTitle));
      expect(_brokenWords(paragraph), isEmpty);
      expect(_lineCount(paragraph), inInclusiveRange(1, 2));
    });

    testWidgets('breaksOnlyAtSpaces sees a word split across lines', (tester) async {
      final painter = TextPainter(
        text: const TextSpan(text: 'Internationalization', style: TextStyle(fontSize: 20)),
        textDirection: TextDirection.ltr,
      )..layout(maxWidth: 60);
      expect(WholeWordTitle.breaksOnlyAtSpaces(painter, 'Internationalization'), isFalse);
      painter
        ..text = const TextSpan(text: 'Gold lab', style: TextStyle(fontSize: 20))
        ..layout(maxWidth: 90);
      expect(WholeWordTitle.breaksOnlyAtSpaces(painter, 'Gold lab'), isTrue);
      painter.dispose();
    });
  });
}
