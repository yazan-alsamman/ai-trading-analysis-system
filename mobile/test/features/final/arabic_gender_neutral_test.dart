// FINAL-AR-NEUTRAL: النصوص العربية المشتركة محايدة (يُرجى / مصدر)، بلا أفعال
// أمر مذكّرة متل «حاول / اضغط / اختر / أدخل» ببداية الجملة.
import 'dart:io';

import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:trading_app/l10n/app_localizations.dart';

/// قيم الخريطة العربية من الملف نفسه (المفتاح → النص)
Map<String, String> _arValues() {
  final source = File('lib/l10n/app_localizations.dart').readAsStringSync();
  final start = source.indexOf("'ar': {");
  final end = source.indexOf('\n  };', start);
  return {
    for (final m in RegExp(r"^\s{6}'([^']+)': '(.*)',\s*$", multiLine: true).allMatches(source.substring(start, end)))
      m[1]!: m[2]!,
  };
}

void main() {
  final ar = AppLocalizations(const Locale('ar'));

  test('shared retry label is the neutral verbal noun', () {
    expect(ar.tryAgain, 'إعادة المحاولة');
  });

  test('no Arabic sentence starts with a gendered imperative', () {
    const verbs = [
      'حاول', 'اضغط', 'انقر', 'اختر', 'أدخل', 'اكتب', 'جرّب', 'اسحب', 'أضف', 'افتح', 'تأكّد', 'راجع', 'انتظر',
      'استخدم', 'اجعل', 'ارفع', 'حدّد', 'غيّر', 'اقرأ', 'شغّل', 'اتصل', 'أنشئ', 'ابدأ', 'احذف', 'انسخ', 'الصق',
      'أرسل', 'اطلب', 'عدّل', 'اربط', 'اترك', 'اسمح', 'فعّل', 'اشترك', 'سجّل', 'احفظ', 'قارن', 'انشر', 'خذ', 'ضع',
    ];
    final sentenceStart = RegExp('(?:^|[.!؟:]\\s|\\d\\.\\s)(${verbs.join('|')})(?=[\\s.،]|\$)');
    // أمثلة نصوص احتيال (مقصودة) وأفعال ماضية بنفس الحروف
    const allowed = {'sdExVipAdText', 'triadExitTarget', 'sizeServerGuard'};
    final bad = [
      for (final e in _arValues().entries)
        if (!allowed.contains(e.key) && sentenceStart.hasMatch(e.value.replaceAll(RegExp('«[^»]*»'), ''))) '${e.key}: ${e.value}',
    ];
    expect(bad, isEmpty, reason: bad.join('\n'));
  });
}
