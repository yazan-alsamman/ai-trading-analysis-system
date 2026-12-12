import 'package:flutter/material.dart';

import '../format/simple_markdown.dart';
import '../format/text_direction.dart';
import '../theme/theme_context.dart';

/// R7b2: نص ذكاء اصطناعي بـ Markdown بسيط ([parseMarkdown]): كل فقرة / سطر
/// باتجاهه هو (أول حرف قوي، مش لغة التطبيق)، العناوين عريضة بحجم النص، النقاط
/// والأرقام بمكانها حسب اتجاه السطر، والنص كله قابل للتحديد (SelectionArea).
/// الروابط نص عادي: ما بتنفتح ولا بتنضغط. القارئ الصوتي بياخد [plainMarkdown]
/// (بدون نجوم ولا علامات) بعقدة وحدة.
class MarkdownText extends StatelessWidget {
  const MarkdownText(this.source, {super.key, this.style, this.selectable = true, this.semantics = true});

  final String source;
  final TextStyle? style;

  /// false = جوّا مكان قابل للتحديد أصلًا
  final bool selectable;

  /// false = الأب بيقرا النص بعقدته هو (متل فقاعة المحادثة)
  final bool semantics;

  @override
  Widget build(BuildContext context) {
    final base = style ?? context.textTheme.bodyLarge!;
    final screen = Directionality.of(context);
    final blocks = parseMarkdown(source);
    final children = <Widget>[];
    for (final (i, block) in blocks.indexed) {
      if (i > 0) {
        final list = block.kind == MdBlockKind.bullet || block.kind == MdBlockKind.numbered;
        final previousList = blocks[i - 1].kind == MdBlockKind.bullet || blocks[i - 1].kind == MdBlockKind.numbered;
        children.add(SizedBox(height: list && previousList ? AppSpacing.xxs : AppSpacing.sm));
      }
      children.add(_Block(block: block, base: base, fallback: screen));
    }

    Widget body = Column(crossAxisAlignment: CrossAxisAlignment.stretch, mainAxisSize: MainAxisSize.min, children: children);
    if (selectable) body = SelectionArea(child: body);
    if (!semantics) return ExcludeSemantics(child: body);
    final plain = blocks.map((b) => b.plain).join('\n');
    return Semantics(
      container: true,
      label: plain,
      textDirection: textDirectionFor(plain, screen),
      excludeSemantics: true,
      child: body,
    );
  }
}

class _Block extends StatelessWidget {
  const _Block({required this.block, required this.base, required this.fallback});

  final MdBlock block;
  final TextStyle base;
  final TextDirection fallback;

  @override
  Widget build(BuildContext context) {
    final direction = textDirectionFor(block.text, fallback);
    final style = block.kind == MdBlockKind.heading ? base.copyWith(fontWeight: FontWeight.w700) : base;
    final mono = style.copyWith(
      fontFamily: AppFonts.mono,
      fontFamilyFallback: AppFonts.sansFallback,
      fontSize: (style.fontSize ?? 14) * 0.92,
      backgroundColor: context.colors.inset,
    );
    final text = Text.rich(
      TextSpan(children: [
        for (final s in block.spans)
          TextSpan(
            text: s.code ? s.text : isolateNumbersForRtl(s.text, direction),
            style: s.code
                ? mono.copyWith(fontWeight: s.bold ? FontWeight.w700 : null)
                : style.copyWith(
                    fontWeight: s.bold ? FontWeight.w700 : null,
                    fontStyle: s.italic ? FontStyle.italic : null,
                  ),
          ),
      ]),
      textDirection: direction,
      textAlign: TextAlign.start,
    );
    final marker = switch (block.kind) {
      MdBlockKind.bullet => '•',
      MdBlockKind.numbered => block.marker,
      _ => null,
    };
    if (marker == null) return text;
    // النقطة / الرقم بأول السطر حسب اتجاهه هو
    return Directionality(
      textDirection: direction,
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(marker, style: style.copyWith(color: context.colors.fg2), textDirection: TextDirection.ltr),
          const SizedBox(width: AppSpacing.xs),
          Expanded(child: text),
        ],
      ),
    );
  }
}
