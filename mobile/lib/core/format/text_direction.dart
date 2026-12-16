import 'package:flutter/widgets.dart';

// ═══════════════════════════════════════════════════════════
// R7b2: اتجاه النص من النص نفسه (مش من لغة التطبيق): أول حرف "قوي" بيقرّر.
// عربي (أو عبري) → RTL، حرف لاتيني (أو أي حرف تاني) → LTR. أرقام ورموز بس
// = ما في قرار (null: اتجاه الشاشة).
// ═══════════════════════════════════════════════════════════

final RegExp _rtlChar = RegExp(r'[\u0590-\u08FF\uFB1D-\uFDFF\uFE70-\uFEFF]');
final RegExp _letter = RegExp(r'\p{L}', unicode: true);

/// اتجاه [text] من أول حرف قوي فيه (null = ما في حرف: أرقام / رموز / فاضي)
TextDirection? firstStrongDirection(String text) {
  for (final rune in text.runes) {
    final ch = String.fromCharCode(rune);
    if (_rtlChar.hasMatch(ch)) return TextDirection.rtl;
    if (_letter.hasMatch(ch)) return TextDirection.ltr;
  }
  return null;
}

/// اتجاه [text]، وإذا ما في حرف قوي = [fallback] (اتجاه الشاشة)
TextDirection textDirectionFor(String text, TextDirection fallback) => firstStrongDirection(text) ?? fallback;

/// LRI … PDI (Unicode isolates): الرقم بإشارته بيضل كتلة وحدة من اليسار لليمين
const String kLri = '\u2066';
const String kPdi = '\u2069';

// رقم بإشارة (+1.04% / -0.5 / −3) مش لازق بحرف أو رقم قبله
final RegExp _signedNumber = RegExp(r'(?<![\p{L}\p{N}])[+\-−±]\d[\d.,]*(?:\s?[%٪])?', unicode: true);

/// جوّا نص RTL: الأرقام بإشارة بتنعزل حتى ما تنقلب ("+1.04%" ما بتصير "1.04%+").
/// الأرقام بلا إشارة، النسب، وXAU/USD بيضلوا مقروءين لحالهم بخوارزمية الاتجاه.
/// نص LTR بيرجع كما هو. للعرض بس (القارئ الصوتي بياخد النص الأصلي).
String isolateNumbersForRtl(String text, TextDirection direction) {
  if (direction != TextDirection.rtl) return text;
  return text.replaceAllMapped(_signedNumber, (m) => '$kLri${m[0]}$kPdi');
}
