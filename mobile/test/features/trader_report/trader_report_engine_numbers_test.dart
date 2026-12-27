import 'dart:io';

import 'package:flutter/widgets.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:trading_app/features/trader_report/models/trader_report.dart';
import 'package:trading_app/features/trader_report/widgets/trader_labels.dart';
import 'package:trading_app/l10n/app_localizations.dart';

// MOBILE-TRADER-REPORT: أرقام الملاحظات (حدود الصفقات، "ماذا لو") لازم تطابق المحرّك.
// التقرير ما بيبعت الحدود، فالتطبيق عندو ثابت واحد لكل حد؛ هالاختبار بيقرا
// ملفات المحرّك بالـ repo (قراءة بس) وبيقارن. بلا ai-service (نسخة mobile لحالها) = skip.

const _engine = '../ai-service/app/trader';

/// قيمة `name = <number>` بأول السطر بملف المحرّك
num _value(String file, String name) {
  final match = RegExp('^${RegExp.escape(name)}\\s*=\\s*([0-9.]+)', multiLine: true).firstMatch(File('$_engine/$file').readAsStringSync());
  expect(match, isNotNull, reason: '$name in $file');
  return num.parse(match!.group(1)!);
}

void main() {
  final skip = Directory(_engine).existsSync() ? false : 'ai-service is not in this checkout';

  group('engine thresholds', () {
    test('score minimum and low confidence (config/score_v3.toml, the engine default)', () {
      expect(File('$_engine/engine/config.py').readAsStringSync(), contains('DEFAULT_PATH = CONFIG_DIR / "score_v3.toml"'));
      expect(_value('config/score_v3.toml', 'no_score_below'), kTraderMinTrades);
      expect(_value('config/score_v3.toml', 'low_confidence_below'), kTraderLowConfidenceBelow);
    });

    test('trader type minimum (classifier.py)', () {
      expect(_value('classifier.py', 'MIN_TRADES'), kTraderMinTrades);
    });

    test('weak points and what-if minimum, what-if rules (weak_points.py)', () {
      expect(_value('weak_points.py', 'MIN_HISTORY'), kTraderMinTrades);
      expect(_value('weak_points.py', 'RISK_PCT') * 100, kWhatIfRiskPct);
      expect(_value('weak_points.py', 'WHAT_IF_AFTER_LOSS_MINUTES'), kWhatIfWaitMinutes);
    });
  }, skip: skip);

  test('notes take their numbers from the constants, not the strings', () {
    for (final code in ['en', 'ar']) {
      final l10n = AppLocalizations(Locale(code));
      for (final text in [minTradesText(l10n), typeInsufficientText(l10n), weakNotAssessedText(l10n)]) {
        expect(text, contains('$kTraderMinTrades'));
      }
      expect(lowConfidenceText(l10n), contains('$kTraderLowConfidenceBelow'));
      for (final key in ['trNotScoredBody', 'trTypeInsufficient', 'trWeakNotAssessed', 'trConfidenceLow']) {
        final raw = l10n.engineText(key)!;
        expect(raw, contains('{n}'), reason: '$code $key');
        expect(raw, isNot(contains(RegExp(r'[0-9٠-٩]'))), reason: '$code $key');
      }
    }
  });
}
