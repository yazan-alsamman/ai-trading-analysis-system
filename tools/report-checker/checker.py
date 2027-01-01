#!/usr/bin/env python3
"""Automatic checker for the graduation report (Google Doc) against "Report Writing Standards".

Usage:
    python3 checker.py <read_doc.json> <out_dir> [--state=last.json --owners=owners.json]

<read_doc.json> is the saved result of the Google Docs connector's read_doc (either the raw
result {"content": {...}} or the document itself). Writes to <out_dir>:
    result.json      every tracked section: owner, status, violations [{rule, where}]
    summary.txt      a short human-readable summary
    table_requests.json  documents.batchUpdate requests that rewrite the Status and Violations
                     columns of the status table (apply with requiredRevisionId = result.revision)

Only the rules marked automatic (آلي) in the standards are checked. B8 (stretched word spacing in
justified lines) is measured by laying out every justified paragraph with Liberation Serif, which
has the same metrics as Times New Roman, using the page width and indents of the document.
"""
import json
import os
import re
import sys
from collections import Counter, OrderedDict

from PIL import ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
FONT_DIR = os.path.join(HERE, "fonts")
B8_GAP_PT = 6.6          # a justified gap wider than this (normal space = 3 pt) is a violation; measured error < 0.1 pt
TNR = "Times New Roman"
SYMBOL_OK = set("✓✗➖•o▪→←↑↓≥≤±×÷∑√∞°")

# ---------------------------------------------------------------- loading
def load(path):
    d = json.load(open(path))
    if "content" in d and "tabs" not in d:
        d = d["content"]
    return d


def ptext(p):
    return "".join(e.get("textRun", {}).get("content", "") for e in p["elements"])


# ---------------------------------------------------------------- text layout for B8
_fonts = {}


def font(bold, italic):
    key = (bool(bold), bool(italic))
    if key not in _fonts:
        name = {(0, 0): "Regular", (1, 0): "Bold", (0, 1): "Italic", (1, 1): "BoldItalic"}[
            (int(key[0]), int(key[1]))]
        _fonts[key] = ImageFont.truetype(os.path.join(FONT_DIR, f"LiberationSerif-{name}.ttf"), 1000)
    return _fonts[key]


def width(text, size, bold, italic):
    return font(bold, italic).getlength(text) * size / 1000.0


def words_of(p, ns_text):
    """[(word, width_pt)] for a paragraph. Each piece of a word is measured as a whole string in the
    style of its run (kerning included); measuring letter by letter overestimates the width."""
    words, pieces = [], []   # pieces of the current word: [text, size, bold, italic]

    def flush():
        if pieces:
            words.append(("".join(x[0] for x in pieces),
                          sum(width(x[0], x[1], x[2], x[3]) for x in pieces)))
            pieces.clear()

    for e in p["elements"]:
        tr = e.get("textRun")
        if not tr:
            if "inlineObjectElement" in e:
                return None  # images inside text: skip layout
            continue
        ts = tr.get("textStyle", {})
        size = ts.get("fontSize", {}).get("magnitude") or ns_text.get("fontSize", {}).get("magnitude", 12)
        bold = ts.get("bold", ns_text.get("bold", False))
        italic = ts.get("italic", ns_text.get("italic", False))
        for ch in tr["content"].replace("\n", ""):
            if ch == " ":
                flush()
            elif ch == "\x0b":      # manual line break: the line before it is not stretched
                flush()
                words.append(("\x0b", 0.0))
            elif ch == "\t":
                return None
            elif pieces and pieces[-1][1:] == [size, bold, italic]:
                pieces[-1][0] += ch
            else:
                pieces.append([ch, size, bold, italic])
    flush()
    return words


def stretched_lines(p, line_width, first_indent, ns_text):
    """Greedy line breaking (as in Google Docs, no hyphenation); returns [(gap_pt, line_text)] for
    justified lines (not the last line) whose gaps are wider than B8_GAP_PT."""
    words = words_of(p, ns_text)
    if not words:
        return []
    space = width(" ", 12, False, False)
    out, line, lw, avail = [], [], 0.0, line_width - first_indent
    for w, ww in words:
        if w == "\x0b":
            line, lw, avail = [], 0.0, line_width
            continue
        need = ww if not line else lw + space + ww
        if line and need > avail:
            gaps = len(line) - 1
            if gaps > 0:
                gap = space + (avail - lw) / gaps
                if gap > B8_GAP_PT:
                    out.append((gap, " ".join(x for x, _ in line)))
            line, lw, avail = [(w, ww)], ww, line_width
        else:
            line.append((w, ww))
            lw = need
    return out


# ---------------------------------------------------------------- the checker
class Checker:
    def __init__(self, doc):
        self.doc = doc
        tab = doc["tabs"][0]["documentTab"]
        self.body = tab["body"]["content"]
        self.inline = tab.get("inlineObjects", {})
        self.ns = {s["namedStyleType"]: s for s in tab["namedStyles"]["styles"]}
        ds = tab.get("documentStyle", doc.get("documentStyle", {}))
        pw = ds.get("pageSize", {}).get("width", {}).get("magnitude", 595.28)
        ml = ds.get("marginLeft", {}).get("magnitude", 72)
        mr = ds.get("marginRight", {}).get("magnitude", 72)
        self.text_width = pw - ml - mr
        self.revision = doc.get("revisionId")

    # effective styles
    def pstyle(self, ps, key, default=None):
        if key in ps:
            return ps[key]
        base = self.ns.get(ps.get("namedStyleType", "NORMAL_TEXT"), {}).get("paragraphStyle", {})
        if key in base:
            return base[key]
        return self.ns["NORMAL_TEXT"]["paragraphStyle"].get(key, default)

    def tstyle(self, ps, ts, key):
        if key in ts:
            return ts[key]
        st = self.ns.get(ps.get("namedStyleType", "NORMAL_TEXT"), {}).get("textStyle", {})
        if key in st:
            return st[key]
        return self.ns["NORMAL_TEXT"]["textStyle"].get(key)

    @staticmethod
    def mag(v, default=0):
        if v is None:
            return default
        return v.get("magnitude", 0) if isinstance(v, dict) else v

    # ------------------------------------------------------------ status table
    def status_table(self):
        for b in self.body:
            if "table" in b:
                rows = b["table"]["tableRows"]
                head = [ptext(c["content"][0]["paragraph"]).strip() for c in rows[0]["tableCells"]]
                if head[:3] == ["Section", "Owner", "Status"]:
                    return b
        raise SystemExit("status table not found")

    def tracked(self):
        t = self.status_table()
        rows = []
        for r in t["table"]["tableRows"][1:]:
            cells = r["tableCells"]
            vals = [ptext(c["content"][0]["paragraph"]).strip() for c in cells]
            rows.append({"section": vals[0], "owner": vals[1], "status": vals[2],
                         "violations": vals[3], "cells": cells})
        return t, rows

    # ------------------------------------------------------------ sections
    def headings(self):
        hs = []
        for i, b in enumerate(self.body):
            if "paragraph" in b:
                st = b["paragraph"]["paragraphStyle"].get("namedStyleType", "")
                if st.startswith("HEADING"):
                    hs.append((i, int(st[-1]), ptext(b["paragraph"]).strip()))
        return hs

    @property
    def front_stops(self):
        if not hasattr(self, "_stops"):
            stops = set()
            for i, b in enumerate(self.body):
                if "tableOfContents" in b:
                    stops.add(i)
                elif "paragraph" in b:
                    t = ptext(b["paragraph"]).strip().rstrip(":").lower()
                    if t in ("contents", "table of contents", "list of figures", "list of tables"):
                        stops.add(i)
            self._stops = stops
        return self._stops

    def section_ranges(self, names):
        hs = self.headings()
        names_set = set(names)
        ranges = {}
        for name in names:
            cands = [h for h in hs if h[2] == name]
            if not cands:
                continue
            i0, lvl, _ = cands[-1]
            i1 = len(self.body)
            for h in hs:
                if h[0] > i0 and (h[1] <= lvl or h[2] in names_set):
                    i1 = h[0]
                    break
            for k in range(i0 + 1, i1):   # front matter: stop at the contents and the lists
                if k in self.front_stops:
                    i1 = k
                    break
            ranges[name] = (i0, i1)
        return ranges, hs

    # ------------------------------------------------------------ rules
    def check_section(self, name, i0, i1, all_refs):
        v = []
        add = lambda rule, where: v.append({"rule": rule, "where": where})
        head_b = self.body[i0]
        head_p = head_b["paragraph"]
        hps = head_p["paragraphStyle"]
        lvl = int(hps["namedStyleType"][-1])
        is_refs = name.lower().startswith("references")
        is_abbr = name.lower().startswith("abbreviation")
        arabic = bool(re.search(r"[\u0600-\u06FF]", name))
        if arabic:
            # Arabic pages (right to left) follow the university's Arabic template, not these rules
            has = any("paragraph" in b and ptext(b["paragraph"]).strip() for b in self.body[i0 + 1:i1])
            return v, has
        self.check_heading(head_b, add)
        prev = "H"
        has_text = False
        prev_kind = None
        for k in range(i0 + 1, i1):
            b = self.body[k]
            if "table" in b:
                has_text = True
                self.check_table(b, k, add)
                prev, prev_kind = "T", "table"
                continue
            if "paragraph" not in b:
                continue
            p = b["paragraph"]
            ps = p["paragraphStyle"]
            st = ps.get("namedStyleType", "NORMAL_TEXT")
            t = ptext(p)
            s = t.strip()
            short = s[:40]
            if st.startswith("HEADING"):
                self.check_heading(b, add)
                prev, prev_kind = "H", "heading"
                continue
            has_img = any("inlineObjectElement" in e for e in p["elements"])
            has_break = any("pageBreak" in e for e in p["elements"])
            if not s:
                if has_img:
                    self.check_image_para(b, add)
                    prev_kind = "image"
                elif not has_break and k + 1 < i1:
                    add("B5", "empty line used for spacing")
                continue
            has_text = True
            if re.match(r"\[(FIGURE|TABLE|IMAGE)\b", s, re.I):
                prev_kind = "placeholder"   # D7 placeholder for a figure still to be added
                continue
            arabic = bool(re.search(r"[\u0600-\u06FF]", s))
            if "  " in t.rstrip("\n").strip():
                add("B5", f"repeated spaces: {short}")
            self.check_runs(p, ps, add, is_refs, arabic, short)
            cap = re.match(r"(Figure|Table) \d+(\.\d+)*:", s)
            if cap:
                self.check_caption(b, k, s, add, prev_kind)
                prev_kind = "caption"
                continue
            if is_refs or is_abbr or "bullet" in p:
                prev, prev_kind = "P", "list"
                self.check_language(s, add, short, is_refs)
                continue
            # body paragraph
            align = self.pstyle(ps, "alignment")
            if arabic:   # Arabic pages (right to left): only fonts, sizes and spacing apply
                ls = self.pstyle(ps, "lineSpacing", 100)
                if abs((ls or 100) - 150) > 1:
                    add("B1", f"line spacing {ls / 100:g} (must be 1.5): {short}")
                prev, prev_kind = "P", "para"
                continue
            if align != "JUSTIFIED":
                add("B3", f"paragraph not justified: {short}")
            ls = self.pstyle(ps, "lineSpacing", 100)
            if abs((ls or 100) - 150) > 1:
                add("B1", f"line spacing {ls / 100:g} (must be 1.5): {short}")
            sb = self.mag(self.pstyle(ps, "spaceBelow"))
            sa = self.mag(self.pstyle(ps, "spaceAbove"))
            if abs(sb - 10) > 0.5 or sa > 0.5:
                add("B2", f"spacing before {sa:g} / after {sb:g} (must be 0 / 10): {short}")
            ind = self.mag(self.pstyle(ps, "indentFirstLine"))
            if prev == "H" and abs(ind - 36) > 1:
                add("B4", f"first paragraph after a heading needs a 1.27 cm indent: {short}")
            elif prev != "H" and ind > 1:
                add("B4", f"only the first paragraph after a heading is indented: {short}")
            if align == "JUSTIFIED" and not arabic:
                istart = self.mag(self.pstyle(ps, "indentStart"))
                iend = self.mag(self.pstyle(ps, "indentEnd"))
                lw = self.text_width - istart - iend
                for gap, line in stretched_lines(p, lw, ind, self.ns["NORMAL_TEXT"]["textStyle"]):
                    add("B8", f"stretched word spacing ({gap:.1f}pt gaps), reword this line: {line[:25]}")
            self.check_language(s, add, short, False)
            prev, prev_kind = "P", "para"
        return v, has_text

    def check_heading(self, b, add):
        p = b["paragraph"]
        ps = p["paragraphStyle"]
        st = ps["namedStyleType"]
        lvl = int(st[-1])
        s = ptext(p).strip()
        want = {1: 26, 2: 16, 3: 14, 4: 12}.get(lvl)
        if lvl > 4:
            add("C2", f"more than 4 levels: {s[:40]}")
        for e in p["elements"]:
            tr = e.get("textRun")
            if not tr or not tr["content"].strip():
                continue
            ts = tr.get("textStyle", {})
            size = self.mag(self.tstyle(ps, ts, "fontSize"), 12)
            if want and abs(size - want) > 0.1:
                add(f"A{lvl + 2}", f"heading size {size:g} (must be {want}): {s[:40]}")
                break
            if not self.tstyle(ps, ts, "bold"):
                add(f"A{lvl + 2}", f"heading not bold: {s[:40]}")
                break
            fam = (self.tstyle(ps, ts, "weightedFontFamily") or {}).get("fontFamily")
            if fam and fam != TNR:
                add("A1", f"font {fam}: {s[:40]}")
                break
        if self.pstyle(ps, "alignment") not in ("START", None) and not re.search(r"[\u0600-\u06FF]", s):
            add("B3", f"heading not left aligned: {s[:40]}")
        m = re.match(r"^(\d+(?:\.\d+)*)\s+(.*)$", s)
        if m:
            if s.endswith("."):
                add("C3", f"heading ends with a period: {s[:40]}")
            depth = m.group(1).count(".") + 1
            if lvl >= 2 and depth != lvl:
                add("C1", f"numbering depth {depth} does not match Heading {lvl}: {s[:40]}")
            small = {"a", "an", "the", "and", "or", "of", "for", "with", "to", "in", "on", "by",
                     "from", "at", "as", "vs", "via", "per"}
            for w in re.findall(r"[A-Za-z_][A-Za-z_\-/.]*", m.group(2))[1:]:
                if w.lower() in small or "-" in w or "_" in w or "/" in w or "." in w:
                    continue
                if w[0].islower():
                    add("C4", f"heading not in Title Case ({w}): {s[:40]}")
                    break
        if lvl == 1 and not self.pstyle(ps, "pageBreakBefore", False):
            # a page break in the paragraph just before is fine too
            pass

    def check_runs(self, p, ps, add, is_refs, arabic, short):
        seen = set()
        for e in p["elements"]:
            tr = e.get("textRun")
            if not tr or not tr["content"].strip():
                continue
            ts = tr.get("textStyle", {})
            txt = tr["content"]
            fam = (self.tstyle(ps, ts, "weightedFontFamily") or {}).get("fontFamily")
            if fam and fam != TNR and not set(txt.strip()) <= SYMBOL_OK and "A1" not in seen:
                add("A1", f"font {fam}: {short}")
                seen.add("A1")
            size = self.mag(self.tstyle(ps, ts, "fontSize"), 12)
            want = 11 if is_refs else 12
            if abs(size - want) > 0.1 and "A2" not in seen and not (is_refs and abs(size - 12) < 0.1):
                add("A10" if is_refs else "A2", f"text size {size:g} (must be {want}): {short}")
                seen.add("A2")
            col = ((self.tstyle(ps, ts, "foregroundColor") or {}).get("color") or {}).get("rgbColor") or {}
            if any(col.get(c, 0) > 0.15 for c in ("red", "green", "blue")) and not ts.get("link") \
                    and "A2c" not in seen:
                add("A2", f"coloured text: {short}")
                seen.add("A2c")
            bg = ((ts.get("backgroundColor") or {}).get("color") or {}).get("rgbColor")
            if bg and any(bg.get(c, 1) < 0.98 for c in ("red", "green", "blue")) and "A2h" not in seen:
                add("A2", f"highlighted text: {short}")
                seen.add("A2h")
            if not is_refs and not ts.get("link"):
                if (ts.get("underline") or ts.get("italic")) and "A11" not in seen:
                    add("A11", f"italic or underline in body text: {txt.strip()[:30]}")
                    seen.add("A11")

    def check_language(self, s, add, short, is_refs):
        if re.search(r"\b(?:[A-Za-z]+n't|it's|that's|there's|we're|we've|we'll|they're|I'm|let's|can't|won't)\b",
                     s, re.I):
            add("F1", f"contraction: {short}")
        if not is_refs and re.search(r"(?<![A-Za-z\[(.])I(?![A-Za-z\]).\-/])", s) and \
                re.search(r"(^|[.!?]\s+|\s)I\s+(am|have|was|will|think|did|used|built|wrote|tested)\b", s):
            add("F2", f"use 'we', not 'I': {short}")
        if re.search(r"\d\s+%", s):
            add("F5", f"space before %: {short}")
        for m in ([] if is_refs else re.finditer(r"(?<![\w.,/\-:#])(?<!seed )(?<!ID )(\d{5,})(?![\w.,/\-%])", s)):
            add("F5", f"large number without thousands separator ({m.group(1)}): {short}")
            break
        if "—" in s:
            add("F6", f"em dash: {short}")
        if re.search(r"\*\*|(^|\s)#{2,}\s", s):
            add("F6", f"Markdown marks: {short}")
        if re.search("[\U0001F300-\U0001FAFF\u2600-\u26FF]", s) and not set(re.findall("[\u2600-\u26FF]", s)) <= SYMBOL_OK:
            add("F6", f"emoji: {short}")
        if re.search(r"[A-Za-z)](?<!\bal)(?<!\be\.g)(?<!\bi\.e)(?<!\betc)\.\s*\[\d+(?:[,\-–]\s*\d+)*\]", s):
            add("E1", f"citation after the period, put [n] before it: {short}")

    def check_caption(self, b, k, s, add, prev_kind):
        p = b["paragraph"]
        ps = p["paragraphStyle"]
        if self.pstyle(ps, "alignment") != "CENTER":
            add("B3", f"caption not centered: {s[:40]}")
        runs = [e["textRun"] for e in p["elements"] if e.get("textRun", {}).get("content", "").strip()]
        if not all(self.tstyle(ps, r.get("textStyle", {}), "bold") for r in runs):
            add("A9", f"caption not bold: {s[:40]}")
        if any(abs(self.mag(self.tstyle(ps, r.get("textStyle", {}), "fontSize"), 12) - 12) > 0.1 for r in runs):
            add("A9", f"caption not 12 pt: {s[:40]}")
        if s.startswith("Figure") and prev_kind not in ("image", "placeholder"):
            add("D1", f"figure caption must be directly under the figure: {s[:40]}")
        if s.startswith("Table"):
            nxt = self.body[k + 1] if k + 1 < len(self.body) else {}
            if "table" not in nxt:
                add("D2", f"table caption must be directly above the table: {s[:40]}")

    def check_image_para(self, b, add):
        p = b["paragraph"]
        ps = p["paragraphStyle"]
        if self.pstyle(ps, "alignment") != "CENTER":
            add("I4", "figure not centered")
        for e in p["elements"]:
            io = e.get("inlineObjectElement")
            if not io:
                continue
            o = self.inline.get(io["inlineObjectId"], {})
            size = o.get("inlineObjectProperties", {}).get("embeddedObject", {}).get("size", {})
            w = self.mag(size.get("width"))
            if w and w > self.text_width + 1:
                add("I3", f"figure wider than the text ({w:.0f}pt > {self.text_width:.0f}pt)")
            elif w and w < 283:
                add("I3", f"figure narrower than 10 cm ({w / 28.35:.1f} cm)")

    def check_table(self, b, k, add):
        t = b["table"]
        prevb = self.body[k - 1] if k > 0 else {}
        cap = ptext(prevb["paragraph"]).strip() if "paragraph" in prevb else ""
        if not re.match(r"Table \d+(\.\d+)*:", cap):
            add("D2", "table without a caption directly above it")
        name = cap[:40] or "table"
        issues = set()
        row_bad = False
        for ri, r in enumerate(t["tableRows"]):
            for c in r["tableCells"]:
                cs = c.get("tableCellStyle", {})
                bg = (cs.get("backgroundColor", {}).get("color") or {}).get("rgbColor")
                if bg and any(bg.get(x, 1) < 0.98 for x in ("red", "green", "blue")):
                    issues.add(("D6", f"coloured cell background: {name}"))
                for x in c["content"]:
                    if "paragraph" not in x:
                        continue
                    p = x["paragraph"]
                    ps = p["paragraphStyle"]
                    ls = self.pstyle(ps, "lineSpacing", 100)
                    if abs((ls or 100) - 100) > 1:
                        issues.add(("B1", f"table text must be single spaced: {name}"))
                    for e in p["elements"]:
                        tr = e.get("textRun")
                        if not tr or not tr["content"].strip():
                            continue
                        ts = tr.get("textStyle", {})
                        fam = (self.tstyle(ps, ts, "weightedFontFamily") or {}).get("fontFamily")
                        if fam and fam != TNR and not set(tr["content"].strip()) <= SYMBOL_OK:
                            issues.add(("A1", f"font {fam} in table: {name}"))
                        if abs(self.mag(self.tstyle(ps, ts, "fontSize"), 12) - 12) > 0.1:
                            issues.add(("A8", f"table text not 12 pt: {name}"))
                        if ri == 0 and not self.tstyle(ps, ts, "bold"):
                            row_bad = True
        if row_bad and not self.first_col_bold(t):
            issues.add(("D6", f"header row not bold: {name}"))
        for rule, where in sorted(issues):
            add(rule, where)

    def first_col_bold(self, t):
        """A key/value table (such as a use case table) has its headers in the first column."""
        for r in t["tableRows"]:
            c = r["tableCells"][0]
            for x in c["content"]:
                if "paragraph" not in x:
                    continue
                ps = x["paragraph"]["paragraphStyle"]
                for e in x["paragraph"]["elements"]:
                    tr = e.get("textRun")
                    if tr and tr["content"].strip() and not self.tstyle(ps, tr.get("textStyle", {}), "bold"):
                        return False
        return True

    # ------------------------------------------------------------ whole-document rules
    def global_rules(self, hs):
        out = []  # (heading_index, rule, where)
        # C1 numbering sequence
        last = []
        for i, lvl, s in hs:
            m = re.match(r"^(\d+(?:\.\d+)*)\s", s)
            if not m:
                m2 = re.match(r"^Chapter (\d+):", s)
                if m2:
                    last = [int(m2.group(1))]
                continue
            nums = [int(x) for x in m.group(1).split(".")]
            if last:
                ok = nums == last + [1] or any(
                    nums == last[:cut - 1] + [last[cut - 1] + 1] for cut in range(1, len(last) + 1))
                if not ok:
                    out.append((i, "C1", f"numbering jumps from {'.'.join(map(str, last))} to {m.group(1)}"))
            last = nums
        # D3 duplicate caption numbers, and figure or table numbers not under their section
        seen = Counter()
        for b in self.body:
            if "paragraph" in b:
                s = ptext(b["paragraph"]).strip()
                m = re.match(r"(Figure|Table) (\d+(?:\.\d+)*):", s)
                if m and b["paragraph"]["paragraphStyle"].get("alignment") == "CENTER":
                    seen[(m.group(1), m.group(2))] += 1
        for (kind, num), n in seen.items():
            if n > 1:
                out.append((None, "D3", f"{kind} {num} used {n} times"))
        return out

    def references(self):
        """{n: text} of the References list, and the set of [n] cited in the text before it."""
        refs, cited = {}, set()
        in_refs = False
        for b in self.body:
            if "paragraph" not in b:
                if "table" in b and not in_refs:
                    for r in b["table"]["tableRows"]:
                        for c in r["tableCells"]:
                            for x in c["content"]:
                                if "paragraph" in x:
                                    for m in re.finditer(r"\[(\d+(?:\s*[,\-–]\s*\d+)*)\]", ptext(x["paragraph"])):
                                        cited |= expand(m.group(1))
                continue
            p = b["paragraph"]
            s = ptext(p).strip()
            st = p["paragraphStyle"].get("namedStyleType", "")
            if st.startswith("HEADING"):
                in_refs = s.lower().startswith("references")
                continue
            if in_refs:
                m = re.match(r"\[(\d+)\]", s)
                if m:
                    refs[int(m.group(1))] = s
            elif b.get("startIndex", 0) > 20000:
                for m in re.finditer(r"\[(\d+(?:\s*[,\-–]\s*\d+)*)\]", s):
                    cited |= expand(m.group(1))
        return refs, cited

    # ------------------------------------------------------------ run
    def run(self):
        table, rows = self.tracked()
        names = [r["section"] for r in rows]
        ranges, hs = self.section_ranges(names)
        refs, cited = self.references()
        results = OrderedDict()
        for r in rows:
            name = r["section"]
            if name not in ranges:
                results[name] = {"owner": r["owner"], "status": "EMPTY", "violations": [],
                                 "note": "heading not found in the report"}
                continue
            i0, i1 = ranges[name]
            v, has_text = self.check_section(name, i0, i1, refs)
            if name.lower().startswith("references"):
                for n in sorted(cited - set(refs)):
                    v.append({"rule": "E3", "where": f"[{n}] is cited but not in the References list"})
                for n in sorted(set(refs) - cited):
                    v.append({"rule": "E3", "where": f"[{n}] is in the References list but never cited"})
                nums = sorted(refs)
                if nums and nums != list(range(1, len(nums) + 1)):
                    v.append({"rule": "E5", "where": "references are not numbered 1..n without gaps"})
            status = "EMPTY" if not has_text else ("REJECTED" if v else "ACCEPTED")
            results[name] = {"owner": r["owner"], "status": status, "violations": v}
        # whole-document rules go to the section that holds the heading
        idx_to_section = {}
        for name, (i0, i1) in ranges.items():
            for k in range(i0, i1):
                idx_to_section.setdefault(k, name)
        for i, rule, where in self.global_rules(hs):
            sec = idx_to_section.get(i) if i is not None else None
            if sec and sec in results:
                results[sec]["violations"].append({"rule": rule, "where": where})
                if results[sec]["status"] == "ACCEPTED":
                    results[sec]["status"] = "REJECTED"
        tracked_set = set(names)
        untracked = [s for i, lvl, s in hs if lvl <= 2 and s not in tracked_set
                     and self.body[i].get("startIndex", 0) > 20000]
        return table, rows, results, untracked


def expand(spec):
    out = set()
    for part in re.split(r"\s*,\s*", spec):
        if re.match(r"^\d+\s*[\-–]\s*\d+$", part):
            a, b = [int(x) for x in re.split(r"\s*[\-–]\s*", part)]
            if b - a < 50:
                out |= set(range(a, b + 1))
        elif part.isdigit():
            out.add(int(part))
    return out


def violations_cell(v):
    if not v:
        return "-"
    c = Counter(x["rule"] for x in v)
    rules = ", ".join(sorted(c, key=lambda r: (r[0], int(re.sub(r"\D", "", r) or 0))))
    return f"{len(v)}: {rules}"


def table_requests(rows, results):
    """Rewrite the Status and Violations cells that changed, from the end of the table back."""
    reqs = []
    edits = []
    for r in rows:
        res = results[r["section"]]
        new_status, new_v = res["status"], violations_cell(res["violations"])
        for col, new in ((2, new_status), (3, new_v)):
            cell = r["cells"][col]["content"][0]
            old = ptext(cell["paragraph"]).rstrip("\n")
            if old != new:
                s = cell["startIndex"]
                edits.append((s, s + len(old.encode("utf-16-le")) // 2, new))
    for s, e, new in sorted(edits, key=lambda x: -x[0]):
        if e > s:
            reqs.append({"deleteContentRange": {"range": {"startIndex": s, "endIndex": e}}})
        reqs.append({"insertText": {"location": {"index": s}, "text": new}})
    return reqs


STANDARDS_URL = "https://docs.google.com/document/d/1frJVq8rbR5-4EPDeZmhi0TXCCzsXLflHHnY0hqUD76g/edit"
REPORT_URL = "https://docs.google.com/document/d/1_UNYy48pip6_-NRLqXg_QOI66zdX-bisqYAYzF3A1BE/edit"


def esc(t):
    return t.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def new_violation_emails(results, state_path, owners_path):
    """One email per owner listing the violations that were not in the previous run (state file).
    Owners without an address in owners.json get no email. The first run only writes the state."""
    prev = None
    if state_path and os.path.exists(state_path):
        prev = json.load(open(state_path))
    emails = []
    owners = json.load(open(owners_path)) if owners_path and os.path.exists(owners_path) else {}
    if prev is not None:
        old = {(sec, x["rule"], x["where"]) for sec, r in prev.items() for x in r.get("violations", [])}
        by_owner = OrderedDict()
        for sec, r in results.items():
            for x in r["violations"]:
                if (sec, x["rule"], x["where"]) not in old:
                    by_owner.setdefault(r["owner"], []).append((sec, x["rule"], x["where"]))
        for owner, items in by_owner.items():
            to = owners.get(owner, {}).get("email")
            if not to:
                continue
            name = owners[owner].get("name", owner)
            rows = "".join(f"<tr><td>{esc(a)}</td><td><b>{esc(b)}</b></td><td>{esc(c)}</td></tr>"
                           for a, b, c in items)
            html = (f'<p dir="rtl">مرحبا {esc(name)}،</p>'
                    f'<p dir="rtl">الفحص الآلي للريبورت لقى <b>{len(items)}</b> مخالفة جديدة للمعايير بأقسامك. '
                    'القسم بيضل <b>REJECTED</b> وما بيدخل للريبورت النهائي لحتى تتصلح كل المخالفات.</p>'
                    '<table border="1" cellpadding="4" style="border-collapse:collapse">'
                    f'<tr><th>Section</th><th>Rule</th><th>Where</th></tr>{rows}</table>'
                    f'<p dir="rtl">شرح كل قاعدة برقمها: <a href="{STANDARDS_URL}">Report Writing Standards</a><br>'
                    f'ملف الريبورت: <a href="{REPORT_URL}">Graduation Report</a></p>'
                    '<p dir="rtl">هاد إيميل آلي من فحص الريبورت.</p>')
            emails.append({"owner": owner, "to": to,
                           "subject": f"Report standards: {len(items)} new violation(s) in your sections",
                           "html": html})
    return emails


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    opts = dict(a[2:].split("=", 1) for a in sys.argv[1:] if a.startswith("--") and "=" in a)
    src, out = args[0], args[1]
    os.makedirs(out, exist_ok=True)
    doc = load(src)
    ch = Checker(doc)
    table, rows, results, untracked = ch.run()
    reqs = table_requests(rows, results)
    json.dump({"revision": ch.revision, "sections": results, "untracked_headings": untracked},
              open(os.path.join(out, "result.json"), "w"), ensure_ascii=False, indent=1)
    json.dump(reqs, open(os.path.join(out, "table_requests.json"), "w"), ensure_ascii=False)
    lines = [f"revision {ch.revision}"]
    for name, r in results.items():
        lines.append(f"{r['status']:9} {r['owner']:7} {name}  {violations_cell(r['violations'])}")
        for x in r["violations"][:40]:
            lines.append(f"            {x['rule']:4} {x['where']}")
    if untracked:
        lines.append("untracked headings: " + " | ".join(untracked))
    lines.append(f"table edits: {len(reqs)} requests")
    emails = new_violation_emails(results, opts.get("state"), opts.get("owners"))
    json.dump(emails, open(os.path.join(out, "emails.json"), "w"), ensure_ascii=False, indent=1)
    lines.append(f"emails: {len(emails)} (" + ", ".join(f"{e['owner']} {e['subject'].split(':')[1].split()[0]}"
                                                       for e in emails) + ")")
    open(os.path.join(out, "summary.txt"), "w").write("\n".join(lines) + "\n")
    print("\n".join(lines[:400]))


if __name__ == "__main__":
    main()
