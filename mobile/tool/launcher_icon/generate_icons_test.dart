// R10b: بيولّد أيقونة التطبيق وأيقونة الإشعار من شعار Welcome (icon_geometry.dart).
// التشغيل (من mobile/):  flutter test tool/launcher_icon/generate_icons_test.dart
// بيكتب: res/drawable (foreground / background / monochrome / ic_stat_notify)،
// res/mipmap-anydpi-v26 (ic_launcher + ic_launcher_round)، الـ PNG القديمة
// mipmap-mdpi … xxxhdpi، N2: الأيقونة الكبيرة للإشعار drawable-nodpi/ic_notify_large.png
// (192 px)، ومعاينات بـ build/icon_preview/ (git-ignored).
// مش جزء من `flutter test` العادي (برّا test/).

import 'dart:io';
import 'dart:ui' as ui;

import 'package:flutter/painting.dart';
import 'package:flutter_test/flutter_test.dart';

import 'icon_geometry.dart';

const _res = 'android/app/src/main/res';
const _preview = 'build/icon_preview';

/// كثافات الـ PNG القديمة (48dp)
const _densities = {'mdpi': 1.0, 'hdpi': 1.5, 'xhdpi': 2.0, 'xxhdpi': 3.0, 'xxxhdpi': 4.0};

void _write(String path, String text) {
  File(path)
    ..parent.createSync(recursive: true)
    ..writeAsStringSync(text.replaceAll('\r\n', '\n'));
}

Future<void> _png(String path, int w, int h, void Function(Canvas canvas) paint) async {
  final recorder = ui.PictureRecorder();
  paint(Canvas(recorder));
  final image = await recorder.endRecording().toImage(w, h);
  final bytes = await image.toByteData(format: ui.ImageByteFormat.png);
  File(path)
    ..parent.createSync(recursive: true)
    ..writeAsBytesSync(bytes!.buffer.asUint8List());
  image.dispose();
}

/// الشعار (شبكة 32) بالمكان [at]
void _glyph(Canvas canvas, GlyphPlacement at, {required Color gold, required Color violet}) {
  canvas
    ..save()
    ..translate(at.translate.dx, at.translate.dy)
    ..scale(at.scale);
  final stroke = Paint()
    ..strokeWidth = kStroke
    ..strokeCap = StrokeCap.round
    ..isAntiAlias = true;
  stroke.color = gold;
  for (final (x, top, bottom) in kWicks) {
    canvas.drawLine(Offset(x, top), Offset(x, bottom), stroke);
  }
  final fill = Paint()..color = gold;
  for (final (x, y, h) in kBodies) {
    canvas.drawRRect(
      RRect.fromRectAndRadius(Rect.fromLTWH(x, y, kBodyWidth, h), const Radius.circular(kBodyRadius)),
      fill,
    );
  }
  stroke.color = violet;
  for (final (a, b) in dashSegments()) {
    canvas.drawLine(a, b, stroke);
  }
  canvas
    ..drawCircle(kNode, kNodeRadius, Paint()..color = violet)
    ..restore();
}

/// الأيقونة الكاملة بمساحة الـ 108dp
void _adaptive(Canvas canvas) {
  const area = Rect.fromLTWH(0, 0, kAdaptiveSize, kAdaptiveSize);
  canvas.drawRect(area, Paint()..color = kIconBackground);
  canvas.drawRect(
    area,
    Paint()
      ..shader = ui.Gradient.radial(
        const Offset(54, 54),
        kGlowRadius,
        kGlowAlphas.map((a) => kIconGold.withValues(alpha: a)).toList(),
        const [0, 0.5, 1],
      ),
  );
  _glyph(canvas, kAdaptivePlacement, gold: kIconGold, violet: kIconViolet);
}

enum _Mask { circle, roundedSquare, squircle }

/// المنطقة الظاهرة (72dp بالنص) بقناع [mask]، مرسومة بمربّع [box] px عند [origin]
void _masked(Canvas canvas, _Mask mask, Offset origin, double box) {
  const visible = Rect.fromLTWH(18, 18, 72, 72);
  canvas
    ..save()
    ..translate(origin.dx, origin.dy)
    ..scale(box / 72)
    ..translate(-18, -18);
  final path = switch (mask) {
    _Mask.circle => Path()..addOval(visible),
    // نفس نسبة زوايا بلاطة الشعار (9 من 32)
    _Mask.roundedSquare => Path()..addRRect(RRect.fromRectAndRadius(visible, const Radius.circular(72 * 9 / 32))),
    _Mask.squircle => Path()..addRRect(RRect.fromRectAndRadius(visible, const Radius.circular(72 * 0.36))),
  };
  canvas.clipPath(path);
  _adaptive(canvas);
  canvas.restore();
}

/// PNG قديمة (Android 7 وأقدم): البلاطة 44dp من 48 (هامش 2dp)
Future<void> _legacy(String path, double density, _Mask mask) {
  final px = (48 * density).round();
  return _png(path, px, px, (canvas) => _masked(canvas, mask, Offset(2 * density, 2 * density), 44 * density));
}

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  test('generate the launcher + notification icons', () async {
    expect(maxRadiusFromCentre() * kAdaptivePlacement.scale, lessThanOrEqualTo(kSafeZoneRadius));

    // ── vectors ──
    _write('$_res/drawable/ic_launcher_background.xml', backgroundVector());
    _write('$_res/drawable/ic_launcher_foreground.xml', foregroundVector());
    _write('$_res/drawable/ic_launcher_monochrome.xml', monochromeVector());
    _write('$_res/drawable/ic_stat_notify.xml', notifyVector());
    _write('$_res/mipmap-anydpi-v26/ic_launcher.xml', adaptiveIconXml());
    _write('$_res/mipmap-anydpi-v26/ic_launcher_round.xml', adaptiveIconXml());

    // ── legacy PNGs ──
    for (final MapEntry(key: name, value: d) in _densities.entries) {
      await _legacy('$_res/mipmap-$name/ic_launcher.png', d, _Mask.roundedSquare);
      await _legacy('$_res/mipmap-$name/ic_launcher_round.png', d, _Mask.circle);
    }

    // ── N2: الأيقونة الكبيرة للإشعار (أيقونة التطبيق كاملة: بلاطة غامقة + توهّج) ──
    await _png('$_res/drawable-nodpi/$kNotifyLargeName.png', kNotifyLargePx, kNotifyLargePx,
        (c) => _masked(c, _Mask.roundedSquare, Offset.zero, kNotifyLargePx.toDouble()));

    // ── previews (build/, git-ignored) ──
    await _png('$_preview/launcher_round.png', 384, 384, (c) => _masked(c, _Mask.circle, Offset.zero, 384));
    await _png('$_preview/launcher_square.png', 384, 384, (c) => _masked(c, _Mask.roundedSquare, Offset.zero, 384));
    await _png('$_preview/launcher_squircle.png', 384, 384, (c) => _masked(c, _Mask.squircle, Offset.zero, 384));
    await _png('$_preview/launcher_full_108dp.png', 432, 432, (c) {
      c.scale(4);
      _adaptive(c);
      // دائرة الأمان (للمعاينة بس)
      c.drawCircle(
        const Offset(54, 54),
        kSafeZoneRadius,
        Paint()
          ..style = PaintingStyle.stroke
          ..strokeWidth = 0.4
          ..color = const Color(0x88FFFFFF),
      );
    });

    // كل الأحجام على خلفية فاتحة وغامقة (متل شاشة الهاتف)
    const sizes = [48.0, 72.0, 96.0, 144.0, 192.0];
    await _png('$_preview/launcher_sizes.png', 1100, 880, (c) {
      for (final (row, wall) in [(0, const Color(0xFFE8E6E1)), (1, const Color(0xFF1E1F24))]) {
        c.drawRect(Rect.fromLTWH(0, row * 440.0, 1100, 440), Paint()..color = wall);
        var x = 20.0;
        for (final s in sizes) {
          _masked(c, _Mask.circle, Offset(x, row * 440.0 + 20), s);
          _masked(c, _Mask.roundedSquare, Offset(x, row * 440.0 + 230), s);
          x += s + 30;
        }
      }
    });

    // أيقونة الإشعار: أبيض على شريط حالة غامق، وملوّنة ذهبي (N2: #E2BD72 بس)
    // على إشعار غامق وفاتح
    await _png('$_preview/notification_icon.png', 760, 480, (c) {
      c.drawRect(const Rect.fromLTWH(0, 0, 760, 160), Paint()..color = const Color(0xFF202124));
      c.drawRect(const Rect.fromLTWH(0, 160, 760, 160), Paint()..color = const Color(0xFF2D2E31));
      c.drawRect(const Rect.fromLTWH(0, 320, 760, 160), Paint()..color = const Color(0xFFFFFFFF));
      var x = 20.0;
      for (final px in [24.0, 36.0, 48.0, 72.0, 96.0]) {
        for (final (y, color) in [(20.0, const Color(0xFFFFFFFF)), (180.0, kNotifyAccent), (340.0, kNotifyAccent)]) {
          c
            ..save()
            ..translate(x, y)
            ..scale(px / kNotifySize);
          _glyph(c, kNotifyPlacement, gold: color, violet: color);
          c.restore();
        }
        x += px + 40;
      }
    });

    // N2: الأيقونة الصغيرة بالذهبي لحالها (حجم كبير للمعاينة)
    await _png('$_preview/notification_small_gold.png', 192, 192, (c) {
      c
        ..drawRect(const Rect.fromLTWH(0, 0, 192, 192), Paint()..color = const Color(0xFF2D2E31))
        ..scale(192 / kNotifySize);
      _glyph(c, kNotifyPlacement, gold: kNotifyAccent, violet: kNotifyAccent);
    });

    // N2: الأيقونة الكبيرة بحجمها (192 px) + على إشعار فاتح وغامق (64dp)
    await _png('$_preview/notification_large_icon.png', kNotifyLargePx, kNotifyLargePx,
        (c) => _masked(c, _Mask.roundedSquare, Offset.zero, kNotifyLargePx.toDouble()));
    await _png('$_preview/notification_n2.png', 900, 400, (c) {
      for (final (row, shade) in [(0, const Color(0xFF2D2E31)), (1, const Color(0xFFF1F1F1))]) {
        final top = row * 200.0;
        c.drawRect(Rect.fromLTWH(0, top, 900, 200), Paint()..color = shade);
        // الصغيرة (ذهبي) فوق يسار، الكبيرة يمين متل Android 9
        c
          ..save()
          ..translate(24, top + 24)
          ..scale(48 / kNotifySize);
        _glyph(c, kNotifyPlacement, gold: kNotifyAccent, violet: kNotifyAccent);
        c.restore();
        _masked(c, _Mask.roundedSquare, Offset(900 - 24 - 144, top + 28), 144);
      }
    });
  });
}
