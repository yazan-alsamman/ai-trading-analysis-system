import 'dart:io';

import 'package:flutter_test/flutter_test.dart';

// MOBILE-TRADER-REPORT: قواعد على الكود نفسه.
// - الثيم: ولا لون / حجم خط / مسافة رقمية مكتوبة بالميزة (كلها من الثيم والـ tokens).
// - الخصوصية: ولا print أبدًا، وdebugPrint ما بيطبع التقرير أو الملف أو الـ JSON.

List<File> _dartFiles(String dir) => [
      for (final f in Directory(dir).listSync(recursive: true))
        if (f is File && f.path.endsWith('.dart') && !f.path.endsWith('.g.dart')) f,
    ];

void main() {
  const feature = 'lib/features/trader_report';

  test('theme: no hard-coded colors, font sizes or numeric paddings', () {
    final rules = {
      'Color(0x': RegExp(r'Color\(0x'),
      'Colors.': RegExp(r'\bColors\.'),
      'fontSize:': RegExp(r'fontSize\s*:'),
      'EdgeInsets.all(<number>)': RegExp(r'EdgeInsets\.all\(\s*\d'),
      'EdgeInsets.<any>(<number>)': RegExp(r'EdgeInsets(Directional)?\.\w+\([^)]*:\s*\d'),
      'BorderRadius.circular(<number>)': RegExp(r'BorderRadius\.circular\(\s*\d'),
    };
    final hits = <String>[];
    for (final file in _dartFiles(feature)) {
      final lines = file.readAsLinesSync();
      for (var i = 0; i < lines.length; i++) {
        for (final rule in rules.entries) {
          if (rule.value.hasMatch(lines[i])) hits.add('${file.path}:${i + 1} ${rule.key}');
        }
      }
    }
    expect(hits, isEmpty);
  });

  test('privacy: no print, and debugPrint never logs report data', () {
    final forbidden = RegExp(r'(json|report|narrative|trades?|bytes|upload|raw|body|response)', caseSensitive: false);
    final hits = <String>[];
    final files = [
      ..._dartFiles(feature),
      File('lib/core/database/user_cache_guard.dart'),
      File('lib/core/network/api_client.dart'),
    ];
    for (final file in files) {
      final lines = file.readAsLinesSync();
      for (var i = 0; i < lines.length; i++) {
        final line = lines[i];
        if (RegExp(r'(^|[^\w.])print\(').hasMatch(line)) hits.add('${file.path}:${i + 1} print');
        final call = RegExp(r'debugPrint\((.*)').firstMatch(line);
        // نص الرسالة الثابت مسموح؛ المتغيّرات بس runtimeType
        if (call != null) {
          final interpolated = RegExp(r'\$\{?([\w.]+)').allMatches(call.group(1)!).map((m) => m.group(1)!);
          for (final v in interpolated) {
            if (!v.endsWith('runtimeType') && forbidden.hasMatch(v)) hits.add('${file.path}:${i + 1} debugPrint \$$v');
          }
        }
      }
    }
    expect(hits, isEmpty);
    // الميزة نفسها ما بتطبع شي
    final featurePrints = [
      for (final f in _dartFiles(feature))
        if (f.readAsStringSync().contains('debugPrint(')) f.path,
    ];
    expect(featurePrints, isEmpty);
  });

  test('privacy: the picked file is never written anywhere', () {
    final source = _dartFiles(feature).map((f) => f.readAsStringSync()).join('\n');
    expect(source, isNot(contains('writeAsBytes')));
    expect(source, isNot(contains('writeAsString')));
    expect(File('$feature/data/report_file.dart').readAsStringSync(), contains('clearTemporaryFiles'));
  });
}
