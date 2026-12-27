"""INTRA-F Phase E2 (docs/INTRA_F.md): INTRA-F-6 (+ PREVBAR) on 2026 — INFORMATION ONLY (2026 already seen in Phase E).
Runs scripts/intra_f_e.py's code with six families on merged rows. Writes reports/intra_f_e2.md."""
import pandas as pd

from tsr import config

P = config.DATA / "processed"
Re, Fe = pd.read_parquet(P / "intra_f_e_rows.parquet"), pd.read_parquet(P / "intra_f_e_fam.parquet")
Ra, Fa = pd.read_parquet(P / "intra_f_a3e_rows.parquet"), pd.read_parquet(P / "intra_f_a3e_fam.parquet")
Fa = Fa[Fa.family == "PREVBAR"]
Ra = Ra[Ra.i.isin(set(Fa.i))]
cols = [c for c in Re.columns if c in Ra.columns]
pd.concat([Re[cols], Ra[cols]]).drop_duplicates(["i", "side"]).reset_index(drop=True).to_parquet(P / "intra_f_e2m_rows.parquet")
pd.concat([Fe, Fa]).drop_duplicates(["i", "family", "trig"]).reset_index(drop=True).to_parquet(P / "intra_f_e2m_fam.parquet")
src = open("scripts/intra_f_e.py", encoding="utf-8").read()
src = (src.replace('"intra_f_e_rows.parquet"', '"intra_f_e2m_rows.parquet"').replace('"intra_f_e_fam.parquet"', '"intra_f_e2m_fam.parquet"')
       .replace('.replace(\'TRADED = pd.period_range("2025-04", "2025-12", freq="M")\'',
                '.replace(\'"COMPRESS", "PULLBACK"]\', \'"COMPRESS", "PULLBACK", "PREVBAR"]\').replace(\'TRADED = pd.period_range("2025-04", "2025-12", freq="M")\'')
       .replace("intra_f_e_books.parquet", "intra_f_e2_books.parquet").replace('"intra_f_e.md"', '"intra_f_e2.md"')
       .replace("# INTRA-F Phase E — the one-shot 2026 test", "# INTRA-F Phase E2 — INTRA-F-6 on 2026, INFORMATION ONLY (2026 seen in Phase E)"))
assert "PREVBAR" in src and "intra_f_e2m_rows" in src
exec(compile(src, "intra_f_e2", "exec"), {"__name__": "__main__"})
