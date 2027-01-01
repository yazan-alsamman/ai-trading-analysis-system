# Report checker

Checks the graduation report (Google Doc "Graduation Report – Working Draft") against
"Report Writing Standards" and rewrites the Status and Violations columns of the
"REPORT WORKSPACE – STATUS" table at the top of the report.

## Run

1. Read the report with the Google Docs connector (`read_doc`, whole document). The result is
   about 4 MB and is saved to a file; use that file.
2. `python3 checker.py <saved read_doc file> <out_dir>` (needs Python 3 with Pillow).
3. If `<out_dir>/table_requests.json` is not empty, send it with `update_doc` and
   `writeControl.requiredRevisionId` = the `revision` in `<out_dir>/result.json`.
   On a revision conflict, read again and start over.
4. `<out_dir>/summary.txt` lists every violation by section.
5. With `--state=state/last.json --owners=owners.json`, `<out_dir>/emails.json` holds one email per
   section owner with the violations that are not in the state file (new since the last run).
   The scheduled run sends them from Yazan's Gmail, then copies `sections` of result.json to
   state/last.json. Owners without an address in owners.json (Yazan) get no email.
   owners.json stays only in this folder, never in the public repository.

Only the Status and Violations cells change. Nothing else in the report is touched.

## What is checked

Sections are the rows of the status table. A section runs from its heading to the next heading
of the same or a higher level, or to the next heading that has its own row. Front matter stops
at the contents and the lists of figures and tables. Arabic pages (right to left) are skipped.

- A: Times New Roman, body 12, headings 26/16/14/12 bold, captions 12 bold, references 11,
  no italic or underline in body text, no coloured or highlighted text.
- B: 1.5 spacing (tables single), 10 pt after and 0 before, body justified, captions centred,
  headings left; 1.27 cm first-line indent only on the first paragraph after a heading;
  no empty lines or repeated spaces.
- B8: stretched word spacing. Every justified paragraph is laid out with Liberation Serif
  (the same metrics as Times New Roman) on the real text width. A line whose gaps are
  wider than 6.6 pt (a normal space is 3 pt) is a violation. Checked against a PDF export
  of Google Docs: the measured gaps differ from the real ones by less than 0.1 pt.
- C: heading numbering in sequence, depth matches the heading level, at most 4 levels,
  no final period, Title Case.
- D: figure caption directly under the figure (or its [FIGURE: ...] placeholder), table
  caption directly above the table, no repeated numbers, no coloured cells, bold header row
  (or bold first column for key/value tables such as the use cases).
- E: citation [n] before the period; every reference cited and every citation listed;
  references numbered 1..n.
- F: no contractions, "we" not "I", "95.5%" and "31,311" formats, no Markdown, emoji
  or em dash.
- I: figures at least 10 cm wide and not wider than the text, centred.

Status: EMPTY (no text), REJECTED (at least one violation), ACCEPTED.
