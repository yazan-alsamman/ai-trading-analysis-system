"""INTRA-F-X step 3 (docs/INTRA_FX.md): the ONE 2026 test of arm F vs BASE, traded 2026-01 → 2026-11-05. Runs intra_fx_armf.py's
code with the 2026 window. Writes reports/intra_fx_step3.md."""
src = open("scripts/intra_fx_armf.py", encoding="utf-8").read()
rep = [('SCORED = pd.period_range("2025-01", "2025-12", freq="M"); TRADED = pd.period_range("2025-04", "2025-12", freq="M")',
        'SCORED = pd.period_range("2025-01", "2026-11", freq="M"); TRADED = pd.period_range("2026-01", "2026-11", freq="M")'),
       ('(R0.entry_time < "2026-01-01")', '(R0.entry_time < "2026-11-06")'),
       ('"intra_fx_armf.md"', '"intra_fx_step3.md"'), ('"intra_fx_armf.json"', '"intra_fx_step3.json"'),
       ("# INTRA-F-X arm F — consensus features from the old strategies (design 2025-04 → 12)",
        "# INTRA-F-X step 3 — the ONE 2026 test of arm F (2026-01 → 2026-11-05)"),
       ("ADOPTED → one 2026 test", "PASSES the 2026 test"), ("NOT adopted", "FAILS the 2026 test")]
for a, b in rep:
    assert a in src, a
    src = src.replace(a, b)
exec(compile(src, "intra_fx_step3", "exec"), {"__name__": "__main__"})
