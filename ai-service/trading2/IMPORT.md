# Import note (2026-12-18)

`trading2` is Fadi's gold engine research (originally `D:\trading2`), imported into
`ai-service/trading2/` with its full git history (`git subtree`, 211 commits, `main` at
`625a38b`, tag `forward-2026-12-16` at `9abf0ec`), plus the files that were not committed there
yet, as they were in `trading2_package_2026-12-18.zip`.

Start with `README_AR.md` (map, results, what is live and what is not) and
`INDEX_EXPERIMENTS.md` (every result file and its verdict).

## Left out on purpose

- Market data (`trading2_data_2026-12-18.zip`: FxPro GOLD M1 2015 to 2026-11-05, the economic
  calendar, the FORWARD file and the sealed follow-up file) and every rebuildable cache
  (`*.parquet`, `*.pkl`, `*.npy`, `gold_ai/datasets/`, `GOLD/`). They stay on Fadi's machine;
  `.gitignore` here keeps them out.
- **The follow-up file `GOLD_M1_202611060100_202612160305.csv` is sealed** until the verdict at
  the end of March 2027 (`gold_ai/plans/FORWARD_SEAL.md`). Never open it for anything else.
- `forward_sandbox/ai-service`: byte-identical to `ai-service/app` (checked file by file).
- `forward_sandbox/trading_senior` and `ref_inputs/`: copies from the separate TRIAD project
  (`D:\trading_senior`). TRIAD itself is imported in `ai-service/triad`.
- `mql5/Experts/RefReplay.ex5` (compiled binary; rebuild from the `.mq5`).

## Running it

Python 3.11 with `requirements.txt`, from this folder. Several scripts still use absolute
Windows paths (`D:/trading2`, `D:/trading_senior/data/processed/`, `D:/forward_sandbox`); keep
those folders or change the constants before running. Frozen plans (`*.sha256`) and the code
that checks them must not be edited: any change is a new version under a new name.

CI does not lint or test this folder (`ai-service/pyproject.toml`: ruff `extend-exclude`;
pytest runs only `ai-service/tests`).
