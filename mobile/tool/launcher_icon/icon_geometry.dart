// R10b: هندسة أيقونة التطبيق من نفس شعار Welcome (BrandGlyph، شبكة 32×32 بـ
// lib/core/widgets/brand_mark.dart): 3 شموع ذهبية + خط بنفسجي متقطّع + نقطة.
// مصدر واحد لكل شي: ملفات الـ vector (adaptive + monochrome + أيقونة الإشعار)
// والـ PNG القديمة والمعاينات (generate_icons_test.dart).

import 'dart:math' as math;
import 'dart:ui';

/// ألوان الثيم الغامق (DESIGN_SPEC §3.2): بلاطة الشعار `raised`، الشموع `accent`،
/// التوقّع `forecast`
const Color kIconBackground = Color(0xFF13131A);
const Color kIconGold = Color(0xFFE2BD72);
const Color kIconViolet = Color(0xFFB9A0FF);

/// N2: لون الإشعار الوحيد (= kPushAccentColor + @color/notification_accent)
const Color kNotifyAccent = kIconGold;

/// N2: الأيقونة الكبيرة للإشعار: res/drawable-nodpi/ic_notify_large.png
/// (Android بيعرضها 64dp = 192 px على xxhdpi)
const String kNotifyLargeName = 'ic_notify_large';
const int kNotifyLargePx = 192;

/// الهالة الذهبية الناعمة متل Welcome (BrandGlow بالغامق: 0.22 → 0.099 → 0)
const List<double> kGlowAlphas = [0.22, 0.22 * 0.45, 0];

// ── الشعار على شبكة 32 (نفس _BrandGlyphPainter بالضبط) ─────────────
const List<(double x, double top, double bottom)> kWicks = [
  (8, 15, 25),
  (14, 11, 22),
  (20, 7.5, 18),
];
const List<(double x, double y, double h)> kBodies = [
  (6, 17.5, 5.5),
  (12, 13.5, 6),
  (18, 10, 5.5),
];
const double kBodyWidth = 4;
const double kBodyRadius = 1;
const double kStroke = 1.5;
const Offset kDashStart = Offset(22.6, 9.6);
const Offset kDashEnd = Offset(25.9, 6.6);
const double kDashOn = 1.4;
const double kDashGap = 1.8;
const Offset kNode = Offset(26.6, 6);
const double kNodeRadius = 1.9;

/// قطع الخط المتقطّع (بداية، نهاية) متل الـ painter
List<(Offset, Offset)> dashSegments() {
  final total = (kDashEnd - kDashStart).distance;
  final dir = (kDashEnd - kDashStart) / total;
  final out = <(Offset, Offset)>[];
  for (var d = 0.0; d < total; d += kDashOn + kDashGap) {
    final to = math.min(d + kDashOn, total);
    out.add((kDashStart + dir * d, kDashStart + dir * to));
  }
  return out;
}

/// نقاط الحدود الخارجية للشعار (زوايا الأجسام، أطراف الفتايل والقطع مع الغطاء
/// المدوّر، ومحيط النقطة)
List<Offset> outlinePoints() {
  const cap = kStroke / 2;
  final pts = <Offset>[];
  void disc(Offset c, double r) {
    for (var i = 0; i < 32; i++) {
      final a = i * math.pi / 16;
      pts.add(c + Offset(math.cos(a), math.sin(a)) * r);
    }
  }

  for (final (x, top, bottom) in kWicks) {
    disc(Offset(x, top), cap);
    disc(Offset(x, bottom), cap);
  }
  for (final (x, y, h) in kBodies) {
    pts.addAll([Offset(x, y), Offset(x + kBodyWidth, y), Offset(x, y + h), Offset(x + kBodyWidth, y + h)]);
  }
  for (final (a, b) in dashSegments()) {
    disc(a, cap);
    disc(b, cap);
  }
  disc(kNode, kNodeRadius);
  return pts;
}

Rect glyphBounds() {
  final pts = outlinePoints();
  var l = double.infinity, t = double.infinity, r = -double.infinity, b = -double.infinity;
  for (final p in pts) {
    l = math.min(l, p.dx);
    t = math.min(t, p.dy);
    r = math.max(r, p.dx);
    b = math.max(b, p.dy);
  }
  return Rect.fromLTRB(l, t, r, b);
}

/// أبعد نقطة من مركز الحدود (بوحدات الشبكة)
double maxRadiusFromCentre() {
  final c = glyphBounds().center;
  return outlinePoints().map((p) => (p - c).distance).reduce(math.max);
}

/// تحويل الشبكة → إحداثيات اللوحة: p * scale + translate
final class GlyphPlacement {
  const GlyphPlacement(this.scale, this.translate);

  final double scale;
  final Offset translate;

  /// الشعار بالنص، أبعد نقطة على بعد [radius] من المركز [centre]
  factory GlyphPlacement.inCircle({required Offset centre, required double radius}) {
    final s = radius / maxRadiusFromCentre();
    return GlyphPlacement(s, centre - glyphBounds().center * s);
  }

  /// الشعار بالنص، أطول ضلع لحدوده = [box]
  factory GlyphPlacement.inBox({required Offset centre, required double box}) {
    final b = glyphBounds();
    final s = box / math.max(b.width, b.height);
    return GlyphPlacement(s, centre - b.center * s);
  }

  Offset map(Offset p) => p * scale + translate;
}

// ── Adaptive icon (108dp) ───────────────────────────────────
const double kAdaptiveSize = 108;

/// دائرة الأمان 66dp (نص قطرها 33)؛ الشعار لحد 30dp من المركز (هامش 3dp)
const double kSafeZoneRadius = 33;
const double kForegroundRadius = 30;

final GlyphPlacement kAdaptivePlacement =
    GlyphPlacement.inCircle(centre: const Offset(54, 54), radius: kForegroundRadius);

/// نص قطر الهالة = حجم بلاطة الشعار (متل BrandGlow: الهالة بتمتد نص الحجم برّا)
double get kGlowRadius => 32 * kAdaptivePlacement.scale;

// ── أيقونة الإشعار (24dp، منطقة حيّة 22dp) ─────────────────────
const double kNotifySize = 24;
final GlyphPlacement kNotifyPlacement = GlyphPlacement.inBox(centre: const Offset(12, 12), box: 21);

// ── XML ─────────────────────────────────────────────────────
String _n(double v) {
  final s = v.toStringAsFixed(3);
  return s.contains('.') ? s.replaceFirst(RegExp(r'\.?0+$'), '') : s;
}

String _hex(Color c) =>
    '#${(c.toARGB32() & 0xFFFFFFFF).toRadixString(16).padLeft(8, '0').toUpperCase()}';

String _bodyPath(double x, double y, double h) {
  const w = kBodyWidth, r = kBodyRadius;
  return 'M${_n(x + r)},${_n(y)} H${_n(x + w - r)} A${_n(r)},${_n(r)} 0 0 1 ${_n(x + w)},${_n(y + r)} '
      'V${_n(y + h - r)} A${_n(r)},${_n(r)} 0 0 1 ${_n(x + w - r)},${_n(y + h)} '
      'H${_n(x + r)} A${_n(r)},${_n(r)} 0 0 1 ${_n(x)},${_n(y + h - r)} '
      'V${_n(y + r)} A${_n(r)},${_n(r)} 0 0 1 ${_n(x + r)},${_n(y)} Z';
}

String _circlePath(Offset c, double r) =>
    'M${_n(c.dx - r)},${_n(c.dy)} A${_n(r)},${_n(r)} 0 1 1 ${_n(c.dx + r)},${_n(c.dy)} '
    'A${_n(r)},${_n(r)} 0 1 1 ${_n(c.dx - r)},${_n(c.dy)} Z';

String _stroke(String data, Color color) => '        <path\n'
    '            android:pathData="$data"\n'
    '            android:strokeColor="${_hex(color)}"\n'
    '            android:strokeWidth="${_n(kStroke)}"\n'
    '            android:strokeLineCap="round" />\n';

String _fill(String data, Color color) => '        <path\n'
    '            android:pathData="$data"\n'
    '            android:fillColor="${_hex(color)}" />\n';

/// الشعار كـ vector: [gold] للشموع، [violet] للخط والنقطة
String glyphVector({
  required String comment,
  required double size,
  required GlyphPlacement at,
  required Color gold,
  required Color violet,
}) {
  final b = StringBuffer()
    ..writeln('<?xml version="1.0" encoding="utf-8"?>')
    ..writeln('<!-- $comment')
    ..writeln('     Generated by tool/launcher_icon/generate_icons_test.dart: do not edit by hand. -->')
    ..writeln('<vector xmlns:android="http://schemas.android.com/apk/res/android"')
    ..writeln('    android:width="${_n(size)}dp"')
    ..writeln('    android:height="${_n(size)}dp"')
    ..writeln('    android:viewportWidth="${_n(size)}"')
    ..writeln('    android:viewportHeight="${_n(size)}">')
    ..writeln('    <group')
    ..writeln('        android:scaleX="${_n(at.scale)}"')
    ..writeln('        android:scaleY="${_n(at.scale)}"')
    ..writeln('        android:translateX="${_n(at.translate.dx)}"')
    ..writeln('        android:translateY="${_n(at.translate.dy)}">');
  for (final (x, top, bottom) in kWicks) {
    b.write(_stroke('M${_n(x)},${_n(top)} L${_n(x)},${_n(bottom)}', gold));
  }
  for (final (x, y, h) in kBodies) {
    b.write(_fill(_bodyPath(x, y, h), gold));
  }
  for (final (p, q) in dashSegments()) {
    b.write(_stroke('M${_n(p.dx)},${_n(p.dy)} L${_n(q.dx)},${_n(q.dy)}', violet));
  }
  b
    ..write(_fill(_circlePath(kNode, kNodeRadius), violet))
    ..writeln('    </group>')
    ..writeln('</vector>');
  return b.toString();
}

const Color _white = Color(0xFFFFFFFF);

String foregroundVector() => glyphVector(
      comment: 'R10b: launcher icon foreground = the Welcome logo (BrandGlyph), inside the 66dp safe zone.',
      size: kAdaptiveSize,
      at: kAdaptivePlacement,
      gold: kIconGold,
      violet: kIconViolet,
    );

String monochromeVector() => glyphVector(
      comment: 'R10b: themed icon (Android 13+), one colour; the system tints it.',
      size: kAdaptiveSize,
      at: kAdaptivePlacement,
      gold: _white,
      violet: _white,
    );

String notifyVector() => glyphVector(
      comment: 'R10b: notification small icon = white silhouette of the logo on transparent; the system tints it.',
      size: kNotifySize,
      at: kNotifyPlacement,
      gold: _white,
      violet: _white,
    );

String backgroundVector() {
  final glow = kGlowAlphas.map((a) => kIconGold.withValues(alpha: a)).toList();
  return '''
<?xml version="1.0" encoding="utf-8"?>
<!-- R10b: launcher icon background = the logo tile (dark `raised`) + the soft gold
     glow of the Welcome screen (BrandGlow). No ring, line or edge.
     Generated by tool/launcher_icon/generate_icons_test.dart: do not edit by hand. -->
<vector xmlns:android="http://schemas.android.com/apk/res/android"
    xmlns:aapt="http://schemas.android.com/aapt"
    android:width="108dp"
    android:height="108dp"
    android:viewportWidth="108"
    android:viewportHeight="108">
    <path
        android:pathData="M0,0 H108 V108 H0 Z"
        android:fillColor="${_hex(kIconBackground)}" />
    <path android:pathData="M0,0 H108 V108 H0 Z">
        <aapt:attr name="android:fillColor">
            <gradient
                android:type="radial"
                android:centerX="54"
                android:centerY="54"
                android:gradientRadius="${_n(kGlowRadius)}">
                <item android:offset="0" android:color="${_hex(glow[0])}" />
                <item android:offset="0.5" android:color="${_hex(glow[1])}" />
                <item android:offset="1" android:color="${_hex(glow[2])}" />
            </gradient>
        </aapt:attr>
    </path>
</vector>
''';
}

String adaptiveIconXml() => '''
<?xml version="1.0" encoding="utf-8"?>
<!-- R10b: adaptive launcher icon (Android 8+). Generated by
     tool/launcher_icon/generate_icons_test.dart: do not edit by hand. -->
<adaptive-icon xmlns:android="http://schemas.android.com/apk/res/android">
    <background android:drawable="@drawable/ic_launcher_background" />
    <foreground android:drawable="@drawable/ic_launcher_foreground" />
    <monochrome android:drawable="@drawable/ic_launcher_monochrome" />
</adaptive-icon>
''';
