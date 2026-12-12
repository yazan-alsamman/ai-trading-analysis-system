import 'package:flutter/foundation.dart';

// ═══════════════════════════════════════════════════════════
// R7b2: Markdown صغير وآمن لنصوص الذكاء الاصطناعي (بدون حزمة، بدون HTML).
// المدعوم بس: **عريض**، *مائل* / _مائل_، أسطر نقاط (- * •)، أسطر مرقّمة
// (1. / 1))، عناوين # ## ### (بتنعرض عريضة، مش كبيرة)، `كود` (خط ثابت
// العرض)، وفقرات (سطر فاضي بينهم). أي شي تاني بيضل نص عادي كما هو: الروابط
// ما بتنفتح ولا بتنضغط أبدًا (الرابط نص قابل للتحديد بس).
// النجمة جوّا رقم أو كلمة ما بتنكسر: "5*3" بيضل "5*3".
// ═══════════════════════════════════════════════════════════

/// قطعة نص بشكل واحد
@immutable
final class MdSpan {
  const MdSpan(this.text, {this.bold = false, this.italic = false, this.code = false});

  final String text;
  final bool bold;
  final bool italic;
  final bool code;

  bool sameStyle(MdSpan o) => o.bold == bold && o.italic == italic && o.code == code;

  @override
  bool operator ==(Object other) =>
      other is MdSpan && other.text == text && other.bold == bold && other.italic == italic && other.code == code;

  @override
  int get hashCode => Object.hash(text, bold, italic, code);

  @override
  String toString() => 'MdSpan(${[if (bold) 'b', if (italic) 'i', if (code) 'c'].join()}: $text)';
}

enum MdBlockKind { paragraph, heading, bullet, numbered }

/// كتلة وحدة (فقرة / عنوان / نقطة / سطر مرقّم)
@immutable
final class MdBlock {
  const MdBlock(this.kind, this.spans, {this.marker});

  final MdBlockKind kind;
  final List<MdSpan> spans;

  /// السطر المرقّم: "1." (كما كتبه النموذج)
  final String? marker;

  /// النص بدون أي علامة Markdown
  String get text => spans.map((s) => s.text).join();

  /// للقارئ الصوتي والنسخ: النقطة "•"، الرقم "1."
  String get plain => switch (kind) {
        MdBlockKind.bullet => '• $text',
        MdBlockKind.numbered => '$marker $text',
        _ => text,
      };
}

final RegExp _heading = RegExp(r'^\s{0,3}(#{1,3})\s+(.*?)(?:\s+#+)?\s*$');
final RegExp _bullet = RegExp(r'^\s*[-*•]\s+(.*)$');
final RegExp _numbered = RegExp(r'^\s*(\d{1,3})([.)])\s+(.*)$');

/// النص → كتل. أسطر الفقرة الوحدة بتضل أسطر (`\n`).
List<MdBlock> parseMarkdown(String source) {
  final blocks = <MdBlock>[];
  final paragraph = <String>[];

  void flush() {
    if (paragraph.isEmpty) return;
    blocks.add(MdBlock(MdBlockKind.paragraph, parseInline(paragraph.join('\n'))));
    paragraph.clear();
  }

  for (final raw in source.replaceAll('\r\n', '\n').replaceAll('\r', '\n').split('\n')) {
    final line = raw.trimRight();
    if (line.trim().isEmpty) {
      flush();
      continue;
    }
    final h = _heading.firstMatch(line);
    final b = h == null ? _bullet.firstMatch(line) : null;
    final n = h == null && b == null ? _numbered.firstMatch(line) : null;
    if (h != null && h[2]!.isNotEmpty) {
      flush();
      blocks.add(MdBlock(MdBlockKind.heading, parseInline(h[2]!)));
    } else if (b != null && b[1]!.trim().isNotEmpty) {
      flush();
      blocks.add(MdBlock(MdBlockKind.bullet, parseInline(b[1]!.trim())));
    } else if (n != null && n[3]!.trim().isNotEmpty) {
      flush();
      blocks.add(MdBlock(MdBlockKind.numbered, parseInline(n[3]!.trim()), marker: '${n[1]}${n[2]}'));
    } else {
      paragraph.add(line.trimLeft());
    }
  }
  flush();
  return blocks;
}

/// النص بدون علامات Markdown (للقارئ الصوتي، الكروت المختصرة، والنسخ)
String plainMarkdown(String source) => parseMarkdown(source).map((b) => b.plain).join('\n');

final RegExp _wordChar = RegExp(r'[\p{L}\p{N}]', unicode: true);

bool _isWord(String? ch) => ch != null && _wordChar.hasMatch(ch);

bool _isSpace(String? ch) => ch == null || ch.trim().isEmpty;

/// سطر → قطع: `كود`، **عريض**، *مائل* / _مائل_ (متداخلين مسموح). العلامة
/// بتفتح بس إذا قبلها مش حرف / رقم وبعدها مش فراغ، وبتسكّر إذا قبلها مش فراغ
/// وبعدها مش حرف / رقم. غير هيك = النجمة نص عادي.
List<MdSpan> parseInline(String text) {
  final out = <MdSpan>[];
  _inline(text, out, bold: false, italic: false);
  final merged = <MdSpan>[];
  for (final s in out) {
    if (merged.isNotEmpty && merged.last.sameStyle(s)) {
      final last = merged.removeLast();
      merged.add(MdSpan(last.text + s.text, bold: s.bold, italic: s.italic, code: s.code));
    } else {
      merged.add(s);
    }
  }
  return merged;
}

int _codeEnd(String s, int i) {
  final end = s.indexOf('`', i + 1);
  if (end <= i + 1 || s.substring(i + 1, end).contains('\n')) return -1;
  return end;
}

void _inline(String s, List<MdSpan> out, {required bool bold, required bool italic}) {
  final buf = StringBuffer();
  void flush() {
    if (buf.isEmpty) return;
    out.add(MdSpan(buf.toString(), bold: bold, italic: italic));
    buf.clear();
  }

  var i = 0;
  while (i < s.length) {
    final ch = s[i];
    if (ch == '`') {
      final end = _codeEnd(s, i);
      if (end > 0) {
        flush();
        out.add(MdSpan(s.substring(i + 1, end), bold: bold, italic: italic, code: true));
        i = end + 1;
        continue;
      }
    } else if (ch == '*' || ch == '_') {
      var n = 1;
      while (i + n < s.length && s[i + n] == ch) {
        n++;
      }
      // `*` و`_` = مائل، `**` = عريض. `__` و`***` وأكتر = نص عادي
      final supported = n == 1 || (n == 2 && ch == '*');
      final before = i > 0 ? s[i - 1] : null;
      final after = i + n < s.length ? s[i + n] : null;
      if (supported && !_isWord(before) && !_isSpace(after)) {
        final close = _findClose(s, i + n, ch, n);
        if (close != null) {
          flush();
          _inline(s.substring(i + n, close), out, bold: bold || n == 2, italic: italic || n == 1);
          i = close + n;
          continue;
        }
      }
      buf.write(s.substring(i, i + n));
      i += n;
      continue;
    }
    buf.write(ch);
    i++;
  }
  flush();
}

int? _findClose(String s, int from, String ch, int n) {
  var j = from;
  while (j < s.length) {
    final c = s[j];
    if (c == '`') {
      final end = _codeEnd(s, j);
      if (end > 0) {
        j = end + 1;
        continue;
      }
    }
    if (c == ch) {
      var m = 1;
      while (j + m < s.length && s[j + m] == ch) {
        m++;
      }
      final after = j + m < s.length ? s[j + m] : null;
      // `***` بيسكّر الاتنين: آخر [n] نجمة لهاد، والباقي للي جوّا
      final k = j + m - n;
      if ((m == n || (m == 3 && ch == '*')) && k > from && !_isSpace(s[j - 1]) && !_isWord(after)) return k;
      j += m;
      continue;
    }
    j++;
  }
  return null;
}
