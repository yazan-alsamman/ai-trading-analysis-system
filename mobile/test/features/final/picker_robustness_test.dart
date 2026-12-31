// FINAL-PICKER: «تحليل صفقاتي» + صورة الشارت: `already_active` (مثلًا بعد ما قفل
// التطبيقات عند Huawei قطع المنتقي) بيرجّع الحالة جاهزة لمحاولة جديدة، نقرة
// تانية وهو شغّال مهملة، والزر ما بيضل يلفّ أبدًا.
import 'dart:async';
import 'dart:typed_data';

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:trading_app/core/platform/single_pick.dart';
import 'package:trading_app/core/widgets/app_button.dart';
import 'package:trading_app/features/assistant/data/chart_image_picker.dart';
import 'package:trading_app/features/assistant/view_models/assistant_view_model.dart';
import 'package:trading_app/features/trader_report/data/report_file.dart';
import 'package:trading_app/features/trader_report/views/my_trades_screen.dart';
import 'package:trading_app/l10n/app_localizations.dart';

import '../../helpers/fake_assistant.dart';
import '../../helpers/test_app.dart';

PlatformException _alreadyActive() => PlatformException(code: 'already_active', message: 'File picker is already active');

final _html = Uint8List.fromList('<html><body>History</body></html>'.codeUnits);

/// كل نداء بياخد سلوكه من [steps] بالترتيب (الأخير بيتكرّر)
final class _ScriptedPicker implements ReportFilePicker {
  _ScriptedPicker(this.steps);

  final List<Future<ReportUpload?> Function()> steps;
  int calls = 0;

  @override
  Future<ReportUpload?> pick() {
    final step = steps[calls.clamp(0, steps.length - 1)];
    calls++;
    return step();
  }
}

final class _ThrowingChartPicker extends ChartImagePicker {
  bool fail = true;
  int calls = 0;
  final ChartPick next = ChartPicked('/tmp/picked/chart.png', pngBytes());

  @override
  Future<ChartPick> pick(ChartImageSource source) {
    calls++;
    if (fail) return Future.error(_alreadyActive());
    return Future.value(next);
  }
}

Future<void> _pumpMyTrades(WidgetTester tester, ReportFilePicker picker) async {
  usePhoneSize(tester);
  await tester.pumpWidget(await testScope(
    const TestApp(home: MyTradesScreen()),
    overrides: [reportFilePickerProvider.overrideWithValue(picker)],
  ));
  await tester.pumpAndSettle();
}

/// الزر الأساسي (أول AppButton؛ وهو بيلفّ النص بيختفي)
Finder _newAnalysis() => find.byType(AppButton).first;

AppButton _newAnalysisButton(WidgetTester tester, AppLocalizations l10n) {
  final button = tester.widget<AppButton>(_newAnalysis());
  expect(button.label, l10n.trNewAnalysis);
  return button;
}

Future<void> _leaveAndReturn(WidgetTester tester) async {
  tester.binding.handleAppLifecycleStateChanged(AppLifecycleState.inactive);
  tester.binding.handleAppLifecycleStateChanged(AppLifecycleState.paused);
  await tester.pump();
  tester.binding.handleAppLifecycleStateChanged(AppLifecycleState.inactive);
  tester.binding.handleAppLifecycleStateChanged(AppLifecycleState.resumed);
  await tester.pump();
}

void main() {
  final l10n = AppLocalizations(const Locale('en'));

  group('SinglePick', () {
    test('already_active → PickerAlreadyActive, then a new attempt runs', () async {
      final pick = SinglePick();
      await expectLater(pick.run<String>(() => Future.error(_alreadyActive())), throwsA(isA<PickerAlreadyActive>()));
      expect(pick.busy, isFalse);
      expect(await pick.run<String>(() async => 'ok'), 'ok');
    });

    test('a second run while one is in progress is ignored (picker not opened twice)', () async {
      final pick = SinglePick();
      final gate = Completer<String?>();
      var opened = 0;
      final first = pick.run<String>(() {
        opened++;
        return gate.future;
      });
      expect(await pick.run<String>(() async {
        opened++;
        return 'second';
      }), isNull);
      gate.complete('first');
      expect(await first, 'first');
      expect(opened, 1);
    });

    test('other errors pass through and release the state', () async {
      final pick = SinglePick();
      await expectLater(pick.run<String>(() => Future.error(StateError('x'))), throwsStateError);
      expect(pick.busy, isFalse);
    });
  });

  group('My trades «Analyse a new report»', () {
    testWidgets('already_active: message, button not spinning, next tap opens the picker again', (tester) async {
      final picker = _ScriptedPicker([
        () => Future.error(_alreadyActive()),
        () async => ReportUpload(bytes: _html, fileName: 'History.html'),
      ]);
      await _pumpMyTrades(tester, picker);

      await tester.tap(find.text(l10n.trNewAnalysis));
      await tester.pumpAndSettle();
      expect(find.text(l10n.pickerInterrupted), findsOneWidget);
      expect(_newAnalysisButton(tester, l10n).loading, isFalse);

      await tester.tap(find.text(l10n.trNewAnalysis));
      await tester.pumpAndSettle();
      expect(picker.calls, 2);
      expect(find.text(l10n.trConfirmTitle), findsOneWidget);
    });

    testWidgets('second tap while picking is ignored; a picker lost after the app returns stops spinning', (tester) async {
      final never = Completer<ReportUpload?>();
      final picker = _ScriptedPicker([
        () => never.future,
        () async => null,
      ]);
      await _pumpMyTrades(tester, picker);

      await tester.tap(find.text(l10n.trNewAnalysis));
      await tester.pump();
      expect(_newAnalysisButton(tester, l10n).loading, isTrue);
      await tester.tap(_newAnalysis(), warnIfMissed: false);
      await tester.pump();
      expect(picker.calls, 1);

      // المنتقي انقطع (قفل التطبيقات) والتطبيق رجع بلا نتيجة
      await _leaveAndReturn(tester);
      await tester.pump(const Duration(seconds: 5));
      await tester.pumpAndSettle();
      expect(_newAnalysisButton(tester, l10n).loading, isFalse);

      await tester.tap(find.text(l10n.trNewAnalysis));
      await tester.pumpAndSettle();
      expect(picker.calls, 2);
      expect(_newAnalysisButton(tester, l10n).loading, isFalse);
      expect(tester.takeException(), isNull);
    });
  });

  test('chart image: already_active fails this pick and the next pick works', () async {
    final picker = _ThrowingChartPicker();
    final c = await vmContainer([chartImagePickerProvider.overrideWithValue(picker)]);
    final vm = c.read(assistantViewModelProvider.notifier);
    expect(await vm.pickChart(ChartImageSource.gallery), isFalse);
    picker.fail = false;
    expect(await vm.pickChart(ChartImageSource.gallery), isTrue);
    expect(picker.calls, 2);
    expect(c.read(assistantViewModelProvider).draft, isNotNull);
  });

  test('en + ar have the picker message', () {
    expect(l10n.pickerInterrupted, isNot('pickerInterrupted'));
    expect(AppLocalizations(const Locale('ar')).pickerInterrupted, contains('يُرجى المحاولة مجددًا'));
  });
}
