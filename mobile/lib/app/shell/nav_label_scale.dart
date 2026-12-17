import 'dart:math' as math;

import 'package:flutter/material.dart';

// ═══════════════════════════════════════════════════════════
// R7c3: أسماء الشريط السفلي سطر واحد دايمًا (EN + AR، أي حجم خط)
// ═══════════════════════════════════════════════════════════
//
// Material بيحدّ خط الاسم بـ 1.3 بس الـ Text ما إلو maxLines، فكلمة طويلة
// ("Community" بشاشة ضيقة) كانت تنكسر بنصها ("Commun / ity"). هون: حجم خط
// الشريط بس = حجم المستخدم لحد [kNavLabelMaxScale]، وإذا أعرض اسم لسا ما بيساع
// بخانته منصغّر الخط لحتى يساع (ولا "…"، ولا كسر كلمة). باقي التطبيق ما بيتأثّر،
// والأيقونات والـ 48 dp والـ semantics (النص الكامل) متل ما هنن.

/// أقصى تكبير لخط أسماء الشريط (نفس حد Material)
const double kNavLabelMaxScale = 1.3;

/// هامش أمان بالعرض (تقريب القياس / الـ hinting)
const double _kSlack = 2;

/// حجم الخط يلي بيخلّي كل [labels] تساع بسطر واحد بخانة عرضها [slotWidth].
/// [style] = أعرض ستايل (المختار، أعرض وزن). النتيجة = نسبة خطية ≤ نسبة المستخدم
/// المحدودة بـ [kNavLabelMaxScale].
TextScaler navLabelTextScaler({
  required TextScaler userScaler,
  required List<String> labels,
  required TextStyle style,
  required TextDirection textDirection,
  required double slotWidth,
}) {
  final fontSize = style.fontSize ?? 14;
  final capped = userScaler.clamp(maxScaleFactor: kNavLabelMaxScale);
  var factor = capped.scale(fontSize) / fontSize;
  final available = slotWidth - _kSlack;
  if (available <= 0 || labels.isEmpty) return TextScaler.linear(factor);

  double widest(double f) {
    var w = 0.0;
    for (final label in labels) {
      final painter = TextPainter(
        text: TextSpan(text: label, style: style),
        textDirection: textDirection,
        textScaler: TextScaler.linear(f),
        maxLines: 1,
      )..layout();
      w = math.max(w, painter.width);
      painter.dispose();
    }
    return w;
  }

  // العرض تقريبًا خطّي مع الحجم: تقدير أول ثم تصغير صغير لحتى يساع فعلًا
  var width = widest(factor);
  if (width <= available) return TextScaler.linear(factor);
  factor *= available / width;
  for (var i = 0; i < 8; i++) {
    width = widest(factor);
    if (width <= available) break;
    factor *= 0.95;
  }
  return TextScaler.linear(factor);
}

/// يلف [NavigationBar]: خط أسمائه بس (مش الأيقونات ولا باقي التطبيق)
class NavLabelFit extends StatelessWidget {
  const NavLabelFit({super.key, required this.labels, required this.child});

  final List<String> labels;
  final Widget child;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    // نفس الستايل يلي بيوصل للاسم فعليًا: Material بيحط bodyMedium تحته (منه
    // letterSpacing ما بيكبر مع الخط) + ستايل الشريط المختار (أعرض وزن)
    final label = theme.navigationBarTheme.labelTextStyle?.resolve({WidgetState.selected}) ?? theme.textTheme.labelMedium;
    final style = (theme.textTheme.bodyMedium ?? const TextStyle()).merge(label);
    final padding = MediaQuery.paddingOf(context);
    return LayoutBuilder(
      builder: (context, constraints) {
        final slot = (constraints.maxWidth - padding.horizontal) / labels.length;
        final scaler = navLabelTextScaler(
          userScaler: MediaQuery.textScalerOf(context),
          labels: labels,
          style: style,
          textDirection: Directionality.of(context),
          slotWidth: slot,
        );
        return MediaQuery(data: MediaQuery.of(context).copyWith(textScaler: scaler), child: child);
      },
    );
  }
}
