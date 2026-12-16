import 'dart:async';
import 'dart:io';

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:trading_app/app/router/app_routes.dart';
import 'package:trading_app/core/data/json.dart';
import 'package:trading_app/core/format/formatters.dart';
import 'package:trading_app/core/network/api_exception.dart';
import 'package:trading_app/core/theme/theme_context.dart';
import 'package:trading_app/core/theme/theme_mode_provider.dart';
import 'package:trading_app/core/widgets/feedback_states.dart';
import 'package:trading_app/core/widgets/markdown_text.dart';
import 'package:trading_app/features/coach/data/coach_models.dart';
import 'package:trading_app/features/coach/data/coach_repository.dart';
import 'package:trading_app/features/coach/data/coach_session_controller.dart';
import 'package:trading_app/features/coach/views/coach_screen.dart';
import 'package:trading_app/features/coach/views/coach_session_screen.dart';
import 'package:trading_app/features/coach/widgets/coach_format.dart';
import 'package:trading_app/features/community/models/expert_subscriber.dart';
import 'package:trading_app/features/community/views/expert_subscribers_screen.dart';
import 'package:trading_app/features/signals/views/signals_screen.dart';
import 'package:trading_app/l10n/app_localizations.dart';

import '../../helpers/fake_ai_setups.dart';
import '../../helpers/fake_api.dart';
import '../../helpers/fake_coach.dart';
import '../../helpers/fake_expert_subscribers.dart';
import '../../helpers/test_app.dart';

// C1 (2026-12-13): المدرّب حسب قواعدنا (لغة، تنسيق، حالات، ألوان، semantics)
// + متابعة R6e (تجربة ملغاة بتبيّن "Won't renew"). السلوك والتدفّق والتصميم
// والدرجة متل ما هنن.

AppLocalizations _l10n(String code) => AppLocalizations(Locale(code));

final _arabic = RegExp(r'[؀-ۿ]');

/// كل وسوم المهارات يلي بيبعتها الخادم (backend/app/sim/scenarios.py)
const _knownTags = [
  'حجم الصفقة قبل الخبر', 'وقف الخسارة', 'الصبر', 'التحجيم بالتقلب', 'الهامش', 'تحمّل التراجع', //
  'ملاحقة الترند', 'تحريك الوقف', 'جني الأرباح', 'الفجوات السعرية', 'الوقف على الأخبار', 'عدم الانتقام', //
  'التداول حول الأخبار', 'نسبة العائد للمخاطرة', 'الانضباط', 'تغيّر الاتجاه', 'قطع الخاسر', 'ترك الرابح',
];

CoachSession _finished() => CoachSession.fromJson(coachFixture())!;

/// جلسة شغّالة فيها صفقة مفتوحة (خسارة) وأمرين معلّقين (limit + نوع مش معروف)
CoachSession _active({String cursor = '2022-09-13T12:15:00Z'}) {
  final json = coachFixture()
    ..['status'] = 'active'
    ..['score'] = null
    ..['report'] = null
    ..['finished_at'] = null
    ..['cursor'] = cursor
    ..['positions'] = [
      {
        'id': 5,
        'side': 'buy',
        'lots': 0.1,
        'entry_price': 1700.0,
        'entry_time': '2022-09-13T10:00:00Z',
        'open_pnl': -12.5,
        'stop_loss': 1690.0,
        'take_profit': 1720.0,
        'risk_usd': 103.0,
      },
    ]
    ..['orders'] = [
      {'id': 6, 'side': 'sell', 'type': 'limit', 'lots': 0.2, 'price': 1720.0, 'stop_loss': 1730.0, 'take_profit': 1700.0},
      {'id': 7, 'side': 'buy', 'type': 'trailing_stop', 'lots': 0.1, 'price': 1690.0},
    ];
  return CoachSession.fromJson(json)!;
}

/// السيناريوهات: الـ fixture (متاح) + كورونا (متاح، 3 وسوم) + NFP (يوم واحد) + وسم
/// جديد مش معروف + سيناريو مش متاح
List<CoachScenario> _scenarios({bool withUnknownTag = false}) => [
      coachScenario({}),
      coachScenario({
        'key': 'gold-covid-2020-03',
        'title_en': 'The COVID crash (March 2020)',
        'title_ar': 'انهيار كورونا (آذار 2020)',
        'difficulty': 'advanced',
        'start': '2020-03-09T00:00:00Z',
        'end': '2020-03-27T20:00:00Z',
        'days': 18.8,
        'skills_ar': ['التحجيم بالتقلب', 'الهامش', 'تحمّل التراجع', if (withUnknownTag) 'وسم جديد من الخادم'],
      }),
      coachScenario({
        'key': 'gold-nfp-2024-08',
        'title_en': 'A US jobs report day (NFP)',
        'title_ar': 'يوم الوظائف الأمريكية (NFP)',
        'difficulty': 'beginner',
        'start': '2024-08-02T06:00:00Z',
        'end': '2024-08-02T20:00:00Z',
        'days': 0.6,
        'skills_ar': ['حجم الصفقة قبل الخبر', 'وقف الخسارة', 'الصبر'],
      }),
      coachScenario({'key': 'gold-svb-2023-03', 'title_en': 'Hidden SVB', 'title_ar': 'SVB مخفي', 'available': false}),
    ];

String _allText(WidgetTester tester) => [
      for (final t in tester.widgetList<Text>(find.byType(Text))) t.data ?? t.textSpan?.toPlainText() ?? '',
      for (final r in tester.widgetList<RichText>(find.byType(RichText))) r.text.toPlainText(),
    ].join('\n');

Future<void> _pumpCoach(
  WidgetTester tester,
  FakeCoachServer server, {
  String locale = 'en',
  String theme = 'light',
  double height = 3200,
  bool settle = true,
}) async {
  await tester.pumpWidget(const SizedBox());
  usePhoneSize(tester, height: height);
  await tester.pumpWidget(await testScope(
    const TestApp(home: CoachScreen()),
    locale: locale,
    prefs: {themeModeStorageKey: theme},
    overrides: [coachRepositoryProvider.overrideWithValue(server)],
  ));
  if (settle) await tester.pumpAndSettle();
}

Future<void> _pumpSession(
  WidgetTester tester,
  FakeCoachServer server, {
  String locale = 'en',
  String theme = 'light',
  double height = 3200,
  bool settle = true,
}) async {
  await tester.pumpWidget(const SizedBox());
  usePhoneSize(tester, height: height);
  await tester.pumpWidget(await testScope(
    TestApp(home: CoachSessionScreen(sessionId: server.current?.id ?? 'missing')),
    locale: locale,
    prefs: {themeModeStorageKey: theme},
    overrides: [coachRepositoryProvider.overrideWithValue(server)],
  ));
  if (settle) await tester.pumpAndSettle();
}

/// BuildContext بلغة [locale] (MaterialLocalizations للتواريخ)
Future<BuildContext> _context(WidgetTester tester, String locale) async {
  late BuildContext captured;
  await tester.pumpWidget(await testScope(
    TestApp(home: Builder(builder: (context) {
      captured = context;
      return const SizedBox();
    })),
    locale: locale,
  ));
  await tester.pumpAndSettle();
  return captured;
}

void main() {
  // ── A) Arabic-only server text ─────────────────────────────

  group('A: skill tags, rule titles, server text', () {
    test('every known tag has an English label without Arabic and an Arabic label', () {
      final en = _l10n('en');
      final ar = _l10n('ar');
      expect(coachSkillTable.keys.toSet(), _knownTags.toSet());
      for (final tag in _knownTags) {
        final label = coachSkillLabel(en, tag);
        expect(label, isNot(contains(_arabic)), reason: tag);
        expect(label, isNotEmpty);
        expect(coachSkillLabel(ar, tag), contains(_arabic), reason: tag);
      }
      expect(coachSkillLabel(en, 'الصبر'), 'Patience');
      expect(coachSkillLabel(en, ' وقف الخسارة '), 'Stop loss', reason: 'spaces trimmed');
    });

    test('the table covers every tag in the backend scenarios.py (when the backend is in the repo)', () {
      final file = File('../backend/app/sim/scenarios.py');
      if (!file.existsSync()) return;
      final source = file.readAsStringSync();
      final tags = <String>{};
      for (final m in RegExp(r'skills_ar=\(([^)]*)\)').allMatches(source)) {
        tags.addAll(RegExp(r'"([^"]+)"').allMatches(m.group(1)!).map((t) => t.group(1)!));
      }
      expect(tags, isNotEmpty);
      expect(tags.difference(coachSkillTable.keys.toSet()), isEmpty, reason: 'a new server tag shows as sent until it is added');
    });

    test('an unknown tag is shown as sent, never dropped', () {
      expect(coachSkillLabel(_l10n('en'), 'وسم جديد من الخادم'), 'وسم جديد من الخادم');
      expect(coachSkillLabel(_l10n('ar'), 'وسم جديد من الخادم'), 'وسم جديد من الخادم');
    });

    test('rule titles come from the stable key (EN + AR); an unknown key shows the sent title', () {
      final en = _l10n('en');
      const keys = [
        'stop_coverage', 'risk_per_trade', 'drawdown', 'planned_rr', 'exit_efficiency', 'payoff', //
        'entry_timing', 'stop_widened', 'revenge', 'overtrading', 'news', 'return',
      ];
      for (final key in keys) {
        expect(coachRuleTitle(en, key, 'عربي'), isNot(contains(_arabic)), reason: key);
        expect(coachRuleTitle(_l10n('ar'), key, 'x'), contains(_arabic), reason: key);
      }
      expect(coachRuleTitle(en, 'stop_coverage', 'وقف الخسارة'), 'Stop on every trade');
      expect(coachRuleTitle(en, 'new_rule', 'قاعدة جديدة'), 'قاعدة جديدة');
    });

    for (final locale in ['en', 'ar']) {
      testWidgets('scenario cards: tags in the app language ($locale)', (tester) async {
        await _pumpCoach(tester, FakeCoachServer(scenarioList: _scenarios(withUnknownTag: true)), locale: locale);
        expect(tester.takeException(), isNull);
        final texts = _allText(tester);
        final l10n = _l10n(locale);
        if (locale == 'en') {
          for (final tag in _knownTags) {
            expect(find.text(tag), findsNothing, reason: tag);
          }
          for (final label in ['Sizing by volatility', 'Margin', 'Handling drawdown', 'Patience', 'Stop loss', 'Position size before news']) {
            expect(find.text(label), findsOneWidget, reason: label);
          }
          // العناوين والملخّصات من `title_en` / `briefing_en`
          expect(texts, contains('The COVID crash (March 2020)'));
          expect(texts, isNot(contains('انهيار كورونا')));
        } else {
          expect(find.text(coachSkillLabel(l10n, 'الهامش')), findsOneWidget);
          expect(texts, contains('انهيار كورونا (آذار 2020)'));
        }
        // وسم جديد: متل ما إجا
        expect(find.text('وسم جديد من الخادم'), findsOneWidget);
      });
    }

    testWidgets('Arabic server text keeps its own direction in the English app', (tester) async {
      await _pumpCoach(tester, FakeCoachServer(scenarioList: _scenarios(withUnknownTag: true)));
      final server = tester.widget<Text>(find.text('وسم جديد من الخادم'));
      expect(server.data, contains(_arabic));
      final title = tester.widget<Text>(find.text('The COVID crash (March 2020)'));
      expect(title.textDirection, TextDirection.ltr);
    });

    test('no language field exists in the contract: none is sent; the off switch is read', () async {
      final adapter = FakeApiAdapter((options) {
        if (options.uri.path.endsWith('/me/sim/scenarios')) {
          return const FakeReply(503, {
            'detail': {'code': 'not_configured', 'message': 'the coach simulator is turned off'},
          });
        }
        return FakeReply(201, coachFixture());
      });
      final repo = ApiCoachRepository(fakeApiClient(adapter));
      Object? error;
      try {
        await repo.scenarios();
      } catch (e) {
        error = e;
      }
      expect(coachIsOff(error), isTrue);
      await repo.start('gold-rates-2022-09', '15m');
      final start = adapter.to('/me/sim/sessions').single;
      expect(start.data, {'scenario_key': 'gold-rates-2022-09', 'step': '15m'});
      for (final r in adapter.requests) {
        expect(r.uri.queryParameters.keys, isNot(anyOf(contains('lang'), contains('language'))));
      }
    });
  });

  // ── B) Plural ─────────────────────────────────────────────

  group('B: plural days', () {
    test('EN 1 day / 2 days / 3 days / 19 days', () {
      final l = _l10n('en');
      expect(coachDaysLabel(l, 1), '1 day');
      expect(coachDaysLabel(l, 2), '2 days');
      expect(coachDaysLabel(l, 3), '3 days');
      expect(coachDaysLabel(l, 19), '19 days');
      expect(coachDaysLabel(l, 0.6), '1 day', reason: 'a 14 h scenario is one day');
      expect(coachDaysLabel(l, 18.8), '19 days');
    });

    test('AR يوم واحد / يومان / 3 أيام / 19 يومًا', () {
      final l = _l10n('ar');
      expect(coachDaysLabel(l, 1), 'يوم واحد');
      expect(coachDaysLabel(l, 2), 'يومان');
      expect(coachDaysLabel(l, 3), '3 أيام');
      expect(coachDaysLabel(l, 19), '19 يومًا');
    });
  });

  // ── C) Dates ──────────────────────────────────────────────

  group('C: dates', () {
    testWidgets('range in the app format (EN): no ISO dates; single day = one date', (tester) async {
      final context = await _context(tester, 'en');
      expect(coachDateRange(context, DateTime.utc(2020, 3, 9), DateTime.utc(2020, 3, 27, 20)), 'Mar 9, 2020 → Mar 27, 2020');
      expect(coachDateRange(context, DateTime.utc(2024, 8, 2, 6), DateTime.utc(2024, 8, 2, 20)), 'Aug 2, 2024');
    });

    testWidgets('range in Arabic: Arabic month names, RTL arrow, single day', (tester) async {
      final context = await _context(tester, 'ar');
      final range = coachDateRange(context, DateTime.utc(2020, 3, 9), DateTime.utc(2020, 3, 27, 20));
      expect(range, contains('مارس'));
      expect(range, contains('←'));
      expect(range, isNot(contains('2020-03')));
      final single = coachDateRange(context, DateTime.utc(2024, 8, 2, 6), DateTime.utc(2024, 8, 2, 20));
      expect(single, isNot(contains('←')));
      expect(single, contains('أغسطس'));
    });

    for (final locale in ['en', 'ar']) {
      testWidgets('scenario card date + days line ($locale)', (tester) async {
        await _pumpCoach(tester, FakeCoachServer(scenarioList: _scenarios()), locale: locale);
        final texts = _allText(tester);
        expect(texts, isNot(contains('2020-03-09')));
        if (locale == 'en') {
          expect(find.text('Mar 9, 2020 → Mar 27, 2020 · 19 days'), findsOneWidget);
          expect(find.text('Aug 2, 2024 · 1 day'), findsOneWidget);
          expect(find.text('Sep 12, 2022 → Sep 23, 2022 · 12 days'), findsOneWidget);
          expect(texts, isNot(contains('1 days')));
        } else {
          expect(find.textContaining('19 يومًا'), findsOneWidget);
          expect(find.textContaining('يوم واحد'), findsOneWidget);
        }
      });
    }

    testWidgets('scenario time stays UTC (historical) in the app format', (tester) async {
      final context = await _context(tester, 'en');
      expect(coachScenarioTime(context, DateTime.utc(2022, 9, 13, 12, 15)), 'Sep 13, 2022 ${ltr('12:15 UTC')}');
    });
  });

  // ── Gap 6: device-zone times ─────────────────────────────

  group('device-zone times', () {
    testWidgets('session list "created" in the device zone and app format', (tester) async {
      final created = DateTime.utc(2026, 12, 12, 23, 30);
      final server = FakeCoachServer(scenarioList: _scenarios(), sessionList: [
        CoachSessionSummary.fromJson(Json({
          'id': 's1',
          'scenario_key': 'gold-covid-2020-03',
          'title_ar': 'انهيار كورونا (آذار 2020)',
          'status': 'finished',
          'total': 72.5,
          'grade': 'B',
          'return_pct': 1.5,
          'created_at': created.toIso8601String(),
        }))!,
      ]);
      await _pumpCoach(tester, server);
      final local = created.toLocal();
      final context = tester.element(find.byType(CoachScreen));
      final date = MaterialLocalizations.of(context).formatShortDate(local);
      expect(find.textContaining(date), findsWidgets);
      expect(find.textContaining(Formatters.clock(local)), findsOneWidget);
      // العنوان الإنجليزي من السيناريو (السطر فيه `title_ar` بس)
      expect(find.text('The COVID crash (March 2020)'), findsNWidgets(2));
      expect(find.text('انهيار كورونا (آذار 2020)'), findsNothing);
    });

    testWidgets('report: finished time in the device zone', (tester) async {
      await _pumpSession(tester, FakeCoachServer(current: _finished()));
      final finished = DateTime.parse('2026-12-12T15:49:11.321381Z').toLocal();
      expect(find.textContaining('Finished '), findsOneWidget);
      expect(find.textContaining(Formatters.clock(finished)), findsOneWidget);
    });
  });

  // ── Gap 1: the Signals card ──────────────────────────────

  group('Signals card visibility', () {
    Future<void> pumpSignals(WidgetTester tester, FakeCoachServer coach, {required bool aiSetups}) async {
      usePhoneSize(tester, height: 2400);
      await tester.pumpWidget(await testScope(
        const TestApp(initialRoute: AppRoutes.signals),
        overrides: [...aiSetupsOverrides(FakeAiSetupsServer(), real: aiSetups ? const {'XAU/USD': kTestGoldId} : const <String, String>{}), coachRepositoryProvider.overrideWithValue(coach)],
      ));
      await tester.pumpAndSettle();
    }

    for (final aiSetups in [true, false]) {
      testWidgets('shown when the server has the coach on (gold listed $aiSetups)', (tester) async {
        await pumpSignals(tester, FakeCoachServer(scenarioList: _scenarios()), aiSetups: aiSetups);
        expect(find.byType(CoachLink), findsOneWidget);
      });

      testWidgets('hidden when the server switch is off (gold listed $aiSetups)', (tester) async {
        await pumpSignals(tester, FakeCoachServer.off(), aiSetups: aiSetups);
        expect(find.byType(CoachLink), findsNothing);
        expect(find.text('Trading coach'), findsNothing);
      });
    }

    testWidgets('hidden when unknown (network error), shown after a refresh that works', (tester) async {
      final coach = FakeCoachServer(scenarioList: _scenarios(), scenariosError: const ApiException(ApiErrorKind.network));
      await pumpSignals(tester, coach, aiSetups: true);
      expect(find.byType(CoachLink), findsNothing);
      coach.scenariosError = null;
      final before = coach.scenarioCalls;
      // سحب للتحديث بتبويب Signals
      unawaited(tester.state<RefreshIndicatorState>(find.byType(RefreshIndicator)).show());
      await tester.pumpAndSettle();
      expect(coach.scenarioCalls, greaterThan(before));
      expect(find.byType(CoachLink), findsOneWidget);
    });

    testWidgets('hidden on a 404 (server without the route)', (tester) async {
      await pumpSignals(tester, FakeCoachServer(scenariosError: const ApiException(ApiErrorKind.notFound, statusCode: 404)), aiSetups: true);
      expect(find.byType(CoachLink), findsNothing);
    });

    testWidgets('the default test scope has the coach off (no card, no crash)', (tester) async {
      usePhoneSize(tester, height: 2400);
      await tester.pumpWidget(await testScope(const TestApp(home: SignalsScreen())));
      await tester.pumpAndSettle();
      expect(find.byType(CoachLink), findsNothing);
    });
  });

  // ── Gap 2: no "Coming soon" ──────────────────────────────

  group('no Coming soon', () {
    for (final locale in ['en', 'ar']) {
      testWidgets('unavailable scenarios are hidden ($locale)', (tester) async {
        await _pumpCoach(tester, FakeCoachServer(scenarioList: _scenarios()), locale: locale);
        final texts = _allText(tester);
        expect(texts, isNot(contains('Coming soon')));
        expect(texts, isNot(contains('قريبًا')));
        expect(texts, isNot(contains('Hidden SVB')));
        expect(texts, isNot(contains('SVB مخفي')));
      });
    }

    test('no "Coming soon" text or key left in the coach code', () {
      for (final f in Directory('lib/features/coach').listSync(recursive: true).whereType<File>()) {
        final src = f.readAsStringSync();
        expect(src, isNot(contains('coachSoon')), reason: f.path);
        expect(src, isNot(contains('Coming soon')), reason: f.path);
      }
      final l10n = File('lib/l10n/app_localizations.dart').readAsStringSync();
      expect(l10n, isNot(contains("'coachSoon'")));
    });
  });

  // ── Gap 3: enum labels ───────────────────────────────────

  group('server enums → labels', () {
    test('EN + AR + unknown (capitalised, never dropped)', () {
      final en = _l10n('en');
      final ar = _l10n('ar');
      expect([coachOrderType(en, 'market'), coachOrderType(en, 'limit'), coachOrderType(en, 'stop')], ['Market', 'Limit', 'Stop']);
      expect(coachOrderType(ar, 'limit'), ar.coachLimit);
      expect(coachOrderType(en, 'trailing_stop'), 'Trailing stop');
      expect([coachSide(en, 'buy'), coachSide(en, 'sell'), coachSide(en, 'hedge')], ['Buy', 'Sell', 'Hedge']);
      expect(coachSide(ar, 'sell'), ar.coachSell);
      expect(coachExitReason(en, 'take_profit'), 'Take profit');
      expect(coachExitReason(ar, 'stop_out'), ar.coachExitStopOut);
      expect(coachExitReason(en, 'margin_call'), 'Margin call');
      expect(coachDifficulty(en, 'advanced'), 'Advanced');
      expect(coachDifficulty(ar, 'beginner'), ar.coachBeginner);
      expect(coachDifficulty(en, 'expert'), 'Expert');
      expect(coachAxis(en, 'outcome'), 'Outcome');
      expect(coachAxis(en, 'psychology'), 'Psychology');
      expect(coachSessionStatus(en, 'active'), 'In progress');
      expect(coachSessionStatus(ar, 'abandoned'), ar.coachStatusAbandoned);
      expect(coachSessionStatus(en, 'paused'), 'Paused');
    });

    for (final locale in ['en', 'ar']) {
      testWidgets('pending orders show the order type as a word ($locale)', (tester) async {
        await _pumpSession(tester, FakeCoachServer(current: _active()), locale: locale);
        expect(tester.takeException(), isNull);
        final l10n = _l10n(locale);
        final texts = _allText(tester);
        expect(texts, contains(' ${l10n.coachLimit} '));
        expect(texts, contains(' Trailing stop '));
        expect(RegExp(r' limit ').hasMatch(texts), isFalse);
      });
    }
  });

  // ── Gap 4: colours ───────────────────────────────────────

  group('colours', () {
    for (final theme in ['light', 'dark']) {
      testWidgets('level badges never use up / down ($theme)', (tester) async {
        await _pumpCoach(tester, FakeCoachServer(scenarioList: _scenarios()), theme: theme);
        final c = tester.element(find.byType(CoachScreen)).colors;
        final l10n = _l10n('en');
        final levels = {l10n.coachBeginner, l10n.coachIntermediate, l10n.coachAdvanced};
        final pills = tester.widgetList<CoachPill>(find.byType(CoachPill)).where((p) => levels.contains(p.text)).toList();
        expect(pills.map((p) => p.text).toSet(), levels);
        for (final p in pills) {
          expect(p.color, isNot(anyOf(c.up, c.down)), reason: p.text);
        }
        expect(coachDifficultyColor(c, 'beginner'), c.fg2);
        expect(coachDifficultyColor(c, 'intermediate'), c.accent);
        expect(coachDifficultyColor(c, 'advanced'), c.warning);
      });
    }

    testWidgets('report: axis bars and mistakes are not up / down', (tester) async {
      await _pumpSession(tester, FakeCoachServer(current: _finished()));
      final c = tester.element(find.byType(CoachSessionScreen)).colors;
      final bars = tester.widgetList<LinearProgressIndicator>(find.byType(LinearProgressIndicator)).toList();
      expect(bars, isNotEmpty);
      for (final b in bars) {
        expect(b.color, isNot(anyOf(c.up, c.down)));
      }
      final mistakeTitle = tester.widget<Text>(find.text('صفقة بدون وقف'));
      expect(mistakeTitle.style?.color, isNot(c.down));
    });
  });

  // ── Gap 5: states ────────────────────────────────────────

  group('states: coach screen', () {
    testWidgets('loading → skeletons', (tester) async {
      final server = FakeCoachServer(scenarioList: _scenarios())..hold = Completer<void>();
      await _pumpCoach(tester, server, settle: false);
      await tester.pump();
      expect(find.byType(Skeleton), findsWidgets);
      server.hold!.complete();
      await tester.pumpAndSettle();
      expect(find.byType(Skeleton), findsNothing);
    });

    testWidgets('empty: no available scenario', (tester) async {
      await _pumpCoach(tester, FakeCoachServer(scenarioList: [coachScenario({'available': false})]));
      expect(find.text('No scenarios right now'), findsOneWidget);
      await _pumpCoach(tester, FakeCoachServer(scenarioList: const []), locale: 'ar');
      expect(find.text(_l10n('ar').coachEmptyTitle), findsOneWidget);
    });

    testWidgets('switched off on the server → calm "not available"', (tester) async {
      await _pumpCoach(tester, FakeCoachServer.off());
      expect(find.text('The coach isn’t available yet'), findsOneWidget);
      expect(find.byType(ErrorState), findsNothing);
    });

    testWidgets('offline → offline state + Try again', (tester) async {
      final server = FakeCoachServer(scenarioList: _scenarios(), scenariosError: const ApiException(ApiErrorKind.network));
      await _pumpCoach(tester, server);
      expect(find.text('You’re offline'), findsOneWidget);
      final calls = server.scenarioCalls;
      server.scenariosError = null;
      await tester.tap(find.text('Try again'));
      await tester.pumpAndSettle();
      expect(server.scenarioCalls, greaterThan(calls));
      expect(find.text('You’re offline'), findsNothing);
    });

    testWidgets('error → message + Try again', (tester) async {
      await _pumpCoach(tester, FakeCoachServer(scenariosError: const ApiException(ApiErrorKind.server, statusCode: 500)), locale: 'ar');
      expect(find.byType(ErrorState), findsOneWidget);
      expect(find.text(_l10n('ar').tryAgain), findsOneWidget);
    });
  });

  group('states: session screen + report', () {
    testWidgets('loading → progress, then the session', (tester) async {
      final server = FakeCoachServer(current: _active())..hold = Completer<void>();
      await _pumpSession(tester, server, settle: false);
      await tester.pump();
      expect(find.byType(CircularProgressIndicator), findsOneWidget);
      server.hold!.complete();
      await tester.pumpAndSettle();
      expect(find.text('Virtual account · Practice'), findsOneWidget);
    });

    for (final finished in [false, true]) {
      final what = finished ? 'report' : 'session';
      testWidgets('$what: offline → offline state + Try again', (tester) async {
        final server = FakeCoachServer(current: finished ? _finished() : _active())..sessionError = const ApiException(ApiErrorKind.network);
        await _pumpSession(tester, server);
        expect(find.text('You’re offline'), findsOneWidget);
        server.sessionError = null;
        await tester.tap(find.text('Try again'));
        await tester.pumpAndSettle();
        expect(find.text('You’re offline'), findsNothing);
        expect(find.text(finished ? 'Your score' : 'Virtual account · Practice'), findsOneWidget);
      });

      testWidgets('$what: error → message + Try again', (tester) async {
        final server = FakeCoachServer(current: finished ? _finished() : _active())
          ..sessionError = const ApiException(ApiErrorKind.server, statusCode: 500);
        await _pumpSession(tester, server);
        expect(find.byType(ErrorState), findsOneWidget);
        server.sessionError = null;
        await tester.tap(find.text('Try again'));
        await tester.pumpAndSettle();
        expect(find.byType(ErrorState), findsNothing);
      });
    }

    testWidgets('report empty: a finished session without trades has no score', (tester) async {
      final json = coachFixture()
        ..['score'] = {'status': 'no_trades', 'trades': 0, 'return_pct': 0.0, 'max_drawdown_pct': 0.0}
        ..['trades'] = [];
      await _pumpSession(tester, FakeCoachServer(current: CoachSession.fromJson(json)!));
      expect(tester.takeException(), isNull);
      expect(find.text('—'), findsOneWidget);
      expect(find.byType(LinearProgressIndicator), findsNothing, reason: 'no axes without a score');
    });

    testWidgets('abandoned session → empty state', (tester) async {
      final json = coachFixture()..['status'] = 'abandoned';
      await _pumpSession(tester, FakeCoachServer(current: CoachSession.fromJson(json)!), locale: 'ar');
      expect(find.text(_l10n('ar').coachAbandonedTitle), findsOneWidget);
    });

    testWidgets('a failed order shows a clear message, keeps the sheet and the session usable', (tester) async {
      final server = FakeCoachServer(current: _active())
        ..actionError = const ApiException(ApiErrorKind.conflict, statusCode: 409, code: 'insufficient_margin');
      await _pumpSession(tester, server);
      await tester.tap(find.text('Buy'));
      await tester.pumpAndSettle();
      await tester.tap(find.text('Place buy'));
      await tester.pumpAndSettle();
      expect(find.text('Not enough free margin for this size.'), findsOneWidget);
      expect(find.text('Place buy'), findsOneWidget, reason: 'the sheet stays open with the draft');
      expect(server.orders, hasLength(1));
      // الورقة بتتسكّر والجلسة شغّالة
      await tester.tapAt(const Offset(10, 10));
      await tester.pumpAndSettle();
      server.actionError = null;
      await tester.tap(find.text('Next ${server.current!.step}'));
      await tester.pumpAndSettle();
      expect(server.advances, 1);
    });

    testWidgets('a failed action offline shows a message and the session stays', (tester) async {
      final server = FakeCoachServer(current: _active())..actionError = const ApiException(ApiErrorKind.network);
      await _pumpSession(tester, server);
      await tester.tap(find.text('Next ${server.current!.step}'));
      await tester.pumpAndSettle();
      expect(find.byType(SnackBar), findsOneWidget);
      expect(find.text('Virtual account · Practice'), findsOneWidget);
    });

    test('the action worked but the chart reload failed: the new session is kept', () async {
      final server = FakeCoachServer(current: _active());
      final container = ProviderContainer(overrides: [coachRepositoryProvider.overrideWithValue(server)]);
      addTearDown(container.dispose);
      final sub = container.listen(coachSessionControllerProvider('x'), (_, __) {});
      addTearDown(sub.close);
      await container.read(coachSessionControllerProvider('x').future);
      server.current = _active(cursor: '2022-09-13T12:30:00Z');
      server.barsError = const ApiException(ApiErrorKind.network);
      final error = await container.read(coachSessionControllerProvider('x').notifier).run((r, id) => r.advance(id));
      expect(error, isNotNull);
      final view = container.read(coachSessionControllerProvider('x')).value!;
      expect(view.session.cursor, DateTime.utc(2022, 9, 13, 12, 30));
      expect(view.busy, isFalse);
    });
  });

  // ── Product rule: practice label ─────────────────────────

  for (final locale in ['en', 'ar']) {
    testWidgets('"Virtual account · Practice" on the session screen ($locale)', (tester) async {
      await _pumpSession(tester, FakeCoachServer(current: _active()), locale: locale);
      expect(find.text(locale == 'en' ? 'Virtual account · Practice' : 'حساب افتراضي · تدريب'), findsOneWidget);
    });
  }

  // ── Gap 7: semantics ─────────────────────────────────────

  group('semantics', () {
    testWidgets('scenario card = one node (title, level, dates, briefing, skills) + its Start button', (tester) async {
      final handle = tester.ensureSemantics();
      await _pumpCoach(tester, FakeCoachServer(scenarioList: _scenarios()));
      expect(
          find.bySemanticsLabel(RegExp(r'^The COVID crash \(March 2020\)\nAdvanced\nMar 9, 2020 → Mar 27, 2020 · 19 days\n.*Sizing by volatility\nMargin\nHandling drawdown$',
              dotAll: true)),
          findsOneWidget);
      expect(find.bySemanticsLabel('Start'), findsNWidgets(3));
      handle.dispose();
    });

    testWidgets('position, order and ×10 nodes say what they are; P/L as a word', (tester) async {
      final handle = tester.ensureSemantics();
      await _pumpSession(tester, FakeCoachServer(current: _active()));
      expect(find.bySemanticsLabel(RegExp(r'^Position 5, Buy, 0\.1 lots at 1700\.00, loss \$12\.5, SL 1690\.00, TP 1720\.00, risk \$103$')), findsOneWidget);
      expect(find.bySemanticsLabel(RegExp(r'^Pending order 6, Sell, Limit, 0\.2 lots at 1720\.00, SL 1730\.00, TP 1700\.00$')), findsOneWidget);
      expect(find.bySemanticsLabel('Next 10 candles'), findsOneWidget);
      handle.dispose();
    });

    testWidgets('closed trade = one node with a P/L word; report sections are nodes', (tester) async {
      final handle = tester.ensureSemantics();
      await _pumpSession(tester, FakeCoachServer(current: _active()));
      expect(find.bySemanticsLabel(RegExp(r'^Trade 2, Buy, 0\.2 lots, 1913\.77 to 1909\.77, Stop loss, loss \$86, Sep 12, 2022')), findsOneWidget);
      await _pumpSession(tester, FakeCoachServer(current: _finished()));
      expect(find.bySemanticsLabel(RegExp(r'^Coach’s report\n?.*درجتك', dotAll: true)), findsOneWidget);
      expect(find.bySemanticsLabel(RegExp(r'^What to fix', dotAll: true)), findsOneWidget);
      handle.dispose();
    });
  });

  // ── Report: Markdown + direction ─────────────────────────

  testWidgets('report: Arabic summary as sent (Markdown renderer, RTL) in the English app', (tester) async {
    final json = coachFixture();
    (json['report']! as Map<String, Object?>)['summary'] = 'درجتك **40** من 100.\n\n- حط وقف خسارة';
    await _pumpSession(tester, FakeCoachServer(current: CoachSession.fromJson(json)!));
    final md = tester.widget<MarkdownText>(find.byType(MarkdownText).first);
    expect(md.source, contains('**40**'));
    final rich = tester.widgetList<RichText>(find.descendant(of: find.byType(MarkdownText).first, matching: find.byType(RichText)));
    expect(rich.first.textDirection, TextDirection.rtl);
    await tester.tap(find.text('Every rule'));
    await tester.pumpAndSettle();
    expect(find.text('Stop on every trade'), findsOneWidget, reason: 'rule titles from the key, in English');
    expect(find.text('وقف الخسارة'), findsNothing);
  });

  // ── COMMON: dark + text scale 2.0 ────────────────────────

  for (final locale in ['en', 'ar']) {
    for (final theme in ['light', 'dark']) {
      testWidgets('text scale 2.0, $theme ($locale): coach, session, report, order sheet', (tester) async {
        useLargeText(tester);
        await _pumpCoach(tester, FakeCoachServer(scenarioList: _scenarios(withUnknownTag: true)), locale: locale, theme: theme, height: 812);
        expect(tester.takeException(), isNull);
        await tester.drag(find.byType(Scrollable).first, const Offset(0, -3000));
        await tester.pumpAndSettle();
        expect(tester.takeException(), isNull);

        final server = FakeCoachServer(current: _active());
        await _pumpSession(tester, server, locale: locale, theme: theme, height: 812);
        expect(tester.takeException(), isNull);
        // الرسم بياخد السحب، فمنحرّك القائمة مباشرة لحد آخرها (كل شي بينبني)
        final pos = tester.state<ScrollableState>(find.byType(Scrollable).first).position;
        final sell = find.text(_l10n(locale).coachSell);
        while (pos.pixels < pos.maxScrollExtent) {
          pos.jumpTo((pos.pixels + 200).clamp(0, pos.maxScrollExtent));
          await tester.pump();
          expect(tester.takeException(), isNull);
        }
        pos.jumpTo(0);
        await tester.pumpAndSettle();
        while (sell.evaluate().isEmpty) {
          pos.jumpTo(pos.pixels + 100);
          await tester.pump();
        }
        await tester.pumpAndSettle();
        // فوق شريط "التالي" الثابت
        pos.jumpTo(pos.pixels + 250);
        await tester.pumpAndSettle();
        await tester.tap(find.text(_l10n(locale).coachSell).first);
        await tester.pumpAndSettle();
        expect(tester.takeException(), isNull);

        await _pumpSession(tester, FakeCoachServer(current: _finished()), locale: locale, theme: theme, height: 812);
        expect(tester.takeException(), isNull);
        await tester.drag(find.byType(Scrollable).first, const Offset(0, -4000));
        await tester.pumpAndSettle();
        expect(tester.takeException(), isNull);
        if (locale == 'ar') {
          expect(Directionality.of(tester.element(find.byType(CoachSessionScreen))), TextDirection.rtl);
        }
      });
    }
  }

  // ── R6e follow-up: trial cancelled ───────────────────────

  group('subscribers: trial cancelled', () {
    ExpertSubscriber row(Map<String, Object?> json) => expertSubscriberFromJson(Json(json))!;
    String fmt(DateTime d) => '${d.year}-${d.month}-${d.day}';

    test('date line rules (trialing with / without cancel; others unchanged)', () {
      final en = _l10n('en');
      final trial = row(fakeSubscriberRow(id: 't', status: 'trialing'));
      final cancelled = row(fakeSubscriberRow(id: 'tc', status: 'trialing', cancelAtPeriodEnd: true));
      expect(subscriberDateLine(en, trial, fmt), 'Trial ends 2027-1-10');
      expect(subscriberWontRenew(trial), isFalse);
      expect(subscriberDateLine(en, cancelled, fmt), 'Trial ends 2027-1-10');
      expect(subscriberWontRenew(cancelled), isTrue);
      expect(subscriberStatusLabel(en, cancelled.status), 'Trialing', reason: 'the chip stays Trialing');
      // باقي القواعد متل R6e
      expect(subscriberDateLine(en, row(fakeSubscriberRow(id: 'a')), fmt), 'Renews 2027-1-10');
      expect(subscriberDateLine(en, row(fakeSubscriberRow(id: 'b', cancelAtPeriodEnd: true)), fmt), 'Ends 2027-1-10');
      expect(subscriberWontRenew(row(fakeSubscriberRow(id: 'b', cancelAtPeriodEnd: true))), isFalse);
      expect(
          subscriberDateLine(en, row(fakeSubscriberRow(id: 'p', status: 'past_due', pastDueSince: '2026-12-09T09:00:00Z')), fmt), 'Payment overdue since 2026-12-9');
      expect(subscriberDateLine(en, row(fakeSubscriberRow(id: 'c', status: 'canceled', endedAt: '2026-12-01T09:00:00Z')), fmt), 'Ended 2026-12-1');
    });

    Future<void> pumpCard(WidgetTester tester, ExpertSubscriber s, {String locale = 'en', String theme = 'light'}) async {
      await tester.pumpWidget(const SizedBox());
      usePhoneSize(tester);
      await tester.pumpWidget(await testScope(
        TestApp(home: Scaffold(body: ListView(children: [SubscriberCard(subscriber: s)]))),
        locale: locale,
        prefs: {themeModeStorageKey: theme},
      ));
      await tester.pumpAndSettle();
    }

    for (final locale in ['en', 'ar']) {
      testWidgets('card: trialing + cancel shows "Won\'t renew" with an icon ($locale)', (tester) async {
        final handle = tester.ensureSemantics();
        final l10n = _l10n(locale);
        await pumpCard(tester, row(fakeSubscriberRow(id: 'tc', status: 'trialing', cancelAtPeriodEnd: true)), locale: locale);
        expect(find.text(l10n.subsWontRenew), findsOneWidget);
        expect(find.byIcon(Icons.event_busy_rounded), findsOneWidget);
        expect(find.textContaining(locale == 'en' ? 'Trial ends ' : 'تنتهي التجربة في'), findsOneWidget);
        expect(find.text(l10n.subsStatusTrialing), findsOneWidget);
        final c = tester.element(find.byType(SubscriberCard)).colors;
        final icon = tester.widget<Icon>(find.byIcon(Icons.event_busy_rounded));
        expect(icon.color, c.warning);
        expect(icon.color, isNot(anyOf(c.up, c.down)));
        expect(find.bySemanticsLabel(RegExp('${RegExp.escape(l10n.subsStatusTrialing)}.*${RegExp.escape(l10n.subsWontRenew)}', dotAll: true)), findsOneWidget);
        handle.dispose();
      });

      testWidgets('card: trialing without cancel has no "Won\'t renew" ($locale)', (tester) async {
        await pumpCard(tester, row(fakeSubscriberRow(id: 't', status: 'trialing')), locale: locale);
        expect(find.text(_l10n(locale).subsWontRenew), findsNothing);
        expect(find.textContaining(locale == 'en' ? 'Trial ends ' : 'تنتهي التجربة في'), findsOneWidget);
      });

      for (final theme in ['light', 'dark']) {
        testWidgets('card at text scale 2.0 ($locale, $theme)', (tester) async {
          useLargeText(tester);
          await pumpCard(tester, row(fakeSubscriberRow(id: 'tc', name: 'A very long subscriber name here', status: 'trialing', cancelAtPeriodEnd: true)),
              locale: locale, theme: theme);
          expect(tester.takeException(), isNull);
          expect(find.text(_l10n(locale).subsWontRenew), findsOneWidget);
        });
      }
    }
  });
}
