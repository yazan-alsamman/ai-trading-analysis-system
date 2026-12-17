import 'package:flutter/material.dart';
import 'package:flutter/rendering.dart';

/// L1: عنوان كبير ما بينكسر جوّا كلمة أبدًا (إنجليزي وعربي)
///
/// بيقيس العنوان بالعرض المتاح وبنفس الخط وحجم خط الجهاز: إذا كل كسر سطر
/// واقع على مسافة وعدد الأسطر ≤ [maxLines] بيرسمه متل ما هو. إذا لأ (كلمة
/// وحدة أعرض من العرض، متل "الاستراتيجيات" على خط 2.0) بيصغّره شوي شوي
/// (متل FittedBox scaleDown بس محسوب على الكلمات) لحد ما يزبط، بدل ما يكسر
/// الكلمة أو يحط "…". النص الكامل بيضل بالـ semantics.
///
/// render object مش LayoutBuilder، حتى يشتغل جوّا IntrinsicHeight (شاشة الترحيب).
class WholeWordTitle extends StatelessWidget {
  const WholeWordTitle(
    this.text, {
    super.key,
    required this.style,
    this.maxLines,
    this.textAlign,
    this.minScale = 0.5,
  });

  final String text;
  final TextStyle? style;

  /// حد الأسطر (null = بلا حد، بس برضو بلا كسر جوّا كلمة)
  final int? maxLines;
  final TextAlign? textAlign;

  /// أصغر نسبة قبل ما نقبل "…" على آخر سطر (حالة شاذة: عنوان طويل كتير)
  final double minScale;

  @override
  Widget build(BuildContext context) {
    return _WholeWordFit(
      maxLines: maxLines,
      minScale: minScale,
      child: Text(
        text,
        style: style,
        textAlign: textAlign,
        maxLines: maxLines,
        overflow: maxLines == null ? null : TextOverflow.ellipsis,
      ),
    );
  }

  /// كل نهاية سطر (غير الأخير) واقعة على مسافة، يعني ما في كلمة مقسومة على سطرين
  static bool breaksOnlyAtSpaces(TextPainter painter, String text) {
    var start = 0;
    while (start < text.length) {
      final end = painter.getLineBoundary(TextPosition(offset: start)).end;
      if (end >= text.length) return true;
      if (end <= start) return true; // احتياط: ما في تقدّم
      if (!_isSpace(text.codeUnitAt(end - 1)) && !_isSpace(text.codeUnitAt(end))) return false;
      start = end;
      while (start < text.length && _isSpace(text.codeUnitAt(start))) {
        start++;
      }
    }
    return true;
  }

  static bool _isSpace(int unit) => unit == 0x20 || unit == 0x0A || unit == 0xA0 || unit == 0x09;
}

class _WholeWordFit extends SingleChildRenderObjectWidget {
  const _WholeWordFit({required this.maxLines, required this.minScale, required Widget super.child});

  final int? maxLines;
  final double minScale;

  @override
  RenderWholeWordTitle createRenderObject(BuildContext context) =>
      RenderWholeWordTitle(maxLines: maxLines, minScale: minScale);

  @override
  void updateRenderObject(BuildContext context, RenderWholeWordTitle renderObject) {
    renderObject
      ..maxLines = maxLines
      ..minScale = minScale;
  }
}

/// بيرتّب الفقرة على عرض أكبر (العرض ÷ النسبة) وبيرسمها مصغّرة بنفس النسبة:
/// نفس شكل خط أصغر، والأسطر بتنكسر بين الكلمات بس.
class RenderWholeWordTitle extends RenderProxyBox {
  RenderWholeWordTitle({int? maxLines, double minScale = 0.5})
      : _maxLines = maxLines,
        _minScale = minScale;

  static const double _step = 0.025;
  static const double _floor = 0.1;

  int? _maxLines;
  set maxLines(int? value) {
    if (value == _maxLines) return;
    _maxLines = value;
    _cache = null;
    markNeedsLayout();
  }

  double _minScale;
  set minScale(double value) {
    if (value == _minScale) return;
    _minScale = value;
    _cache = null;
    markNeedsLayout();
  }

  /// النسبة المرسومة (1 = بلا تصغير)
  double get scale => _scale;
  double _scale = 1;

  ({double width, InlineSpan text, TextScaler scaler, TextDirection direction, double scale})? _cache;

  /// أكبر نسبة (≤ 1) فيها كل كسر سطر على مسافة والأسطر ≤ حدّها. إذا ما في
  /// وحدة ≥ [_minScale]: أكبر نسبة بلا كسر جوّا كلمة (و"…" لو زاد عن الحد).
  double _scaleFor(double width) {
    final paragraph = child;
    if (paragraph is! RenderParagraph || !width.isFinite || width <= 0) return 1;
    final cache = _cache;
    if (cache != null &&
        cache.width == width &&
        cache.scaler == paragraph.textScaler &&
        cache.direction == paragraph.textDirection &&
        identical(cache.text, paragraph.text)) {
      return cache.scale;
    }
    final plain = paragraph.text.toPlainText(includeSemanticsLabels: false);
    final painter = TextPainter(
      text: paragraph.text,
      textAlign: paragraph.textAlign,
      textDirection: paragraph.textDirection,
      textScaler: paragraph.textScaler,
      locale: paragraph.locale,
      strutStyle: paragraph.strutStyle,
      textWidthBasis: paragraph.textWidthBasis,
      textHeightBehavior: paragraph.textHeightBehavior,
    );
    double result = _minScale;
    try {
      bool fits(double s, {required bool capLines}) {
        painter.layout(maxWidth: width / s);
        if (!WholeWordTitle.breaksOnlyAtSpaces(painter, plain)) return false;
        final cap = _maxLines;
        return !capLines || cap == null || painter.computeLineMetrics().length <= cap;
      }

      var found = false;
      for (var i = 0; !found; i++) {
        final s = 1 - i * _step;
        if (s < _minScale - 1e-9) break;
        if (fits(s, capLines: true)) {
          result = s;
          found = true;
        }
      }
      for (var i = 0; !found; i++) {
        final s = _minScale - i * _step;
        if (s < _floor) break;
        if (fits(s, capLines: false)) {
          result = s;
          found = true;
        }
      }
    } finally {
      painter.dispose();
    }
    _cache = (
      width: width,
      text: paragraph.text,
      scaler: paragraph.textScaler,
      direction: paragraph.textDirection,
      scale: result,
    );
    return result;
  }

  BoxConstraints _inner(BoxConstraints c, double s) => BoxConstraints(
        minWidth: c.minWidth / s,
        maxWidth: c.maxWidth / s,
        minHeight: c.minHeight / s,
        maxHeight: c.maxHeight / s,
      );

  @override
  void performLayout() {
    final c = constraints;
    final box = child;
    if (box == null) {
      size = c.smallest;
      return;
    }
    _scale = c.hasBoundedWidth ? _scaleFor(c.maxWidth) : 1;
    box.layout(_inner(c, _scale), parentUsesSize: true);
    size = c.constrain(box.size * _scale);
  }

  @override
  Size computeDryLayout(BoxConstraints constraints) {
    final box = child;
    if (box == null) return constraints.smallest;
    final s = constraints.hasBoundedWidth ? _scaleFor(constraints.maxWidth) : 1.0;
    return constraints.constrain(box.getDryLayout(_inner(constraints, s)) * s);
  }

  double _heightFor(double width, double Function(RenderBox box, double width) measure) {
    final box = child;
    if (box == null) return 0;
    final s = width.isFinite ? _scaleFor(width) : 1.0;
    return measure(box, width / s) * s;
  }

  @override
  double computeMinIntrinsicHeight(double width) => _heightFor(width, (b, w) => b.getMinIntrinsicHeight(w));

  @override
  double computeMaxIntrinsicHeight(double width) => _heightFor(width, (b, w) => b.getMaxIntrinsicHeight(w));

  @override
  double? computeDistanceToActualBaseline(TextBaseline baseline) {
    final distance = child?.getDistanceToActualBaseline(baseline);
    return distance == null ? null : distance * _scale;
  }

  Matrix4 get _transform => Matrix4.diagonal3Values(_scale, _scale, 1);

  @override
  void paint(PaintingContext context, Offset offset) {
    final box = child;
    if (box == null) return;
    if (_scale == 1) {
      layer = null;
      context.paintChild(box, offset);
      return;
    }
    layer = context.pushTransform(needsCompositing, offset, _transform, (context, offset) {
      context.paintChild(box, offset);
    }, oldLayer: layer is TransformLayer ? layer! as TransformLayer : null);
  }

  @override
  bool hitTestChildren(BoxHitTestResult result, {required Offset position}) {
    final box = child;
    if (box == null) return false;
    return result.addWithPaintTransform(
      transform: _transform,
      position: position,
      hitTest: (result, position) => box.hitTest(result, position: position),
    );
  }

  @override
  void applyPaintTransform(RenderBox child, Matrix4 transform) {
    transform.multiply(_transform);
  }
}
