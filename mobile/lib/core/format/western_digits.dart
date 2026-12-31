import 'package:flutter/material.dart';
import 'package:flutter_localizations/flutter_localizations.dart';
import 'package:intl/intl.dart';

/// الأرقام دايمًا لاتينية بالتطبيق (متل Formatters): MaterialLocalizations
/// بالعربي بيكتب التاريخ بأرقام هندية (٢٨)، فمنرجّعها 0–9. أسماء الأشهر بتضل
/// من لغة الهاتف.
String westernDigits(String text) => text.replaceAllMapped(
      RegExp('[\u0660-\u0669\u06F0-\u06F9]'),
      (m) {
        final code = m[0]!.codeUnitAt(0);
        return String.fromCharCode(0x30 + code - (code >= 0x06F0 ? 0x06F0 : 0x0660));
      },
    );

/// FINAL-DIGITS: بديل [GlobalMaterialLocalizations.delegate] بيطفّي الأرقام
/// الهندية بكل تواريخ MaterialLocalizations (formatShortDate، formatShortMonthDay،
/// formatMediumDate، formatYear…) على مستوى التطبيق كلّه، قبل ما تنبني أول مرة
/// (الـ delegate الأصلي بيخزّن النسخة لكل لغة). الدوال المساعدة بتلفّ النتيجة
/// بـ [westernDigits] كمان كحماية تانية.
class WesternDigitsMaterialLocalizationsDelegate extends LocalizationsDelegate<MaterialLocalizations> {
  const WesternDigitsMaterialLocalizationsDelegate();

  /// بيتنادى قبل أي تحميل (load + main)؛ آمن يتكرّر
  static void useWesternDigits(Locale locale) {
    DateFormat.useNativeDigitsByDefaultFor(locale.languageCode, false);
    DateFormat.useNativeDigitsByDefaultFor(locale.toString(), false);
    DateFormat.useNativeDigitsByDefaultFor('ar', false);
  }

  @override
  bool isSupported(Locale locale) => GlobalMaterialLocalizations.delegate.isSupported(locale);

  @override
  Future<MaterialLocalizations> load(Locale locale) {
    useWesternDigits(locale);
    return GlobalMaterialLocalizations.delegate.load(locale);
  }

  @override
  bool shouldReload(WesternDigitsMaterialLocalizationsDelegate old) => false;
}
