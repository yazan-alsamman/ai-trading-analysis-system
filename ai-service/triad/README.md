# TRIAD (gold engine for MT5)

Moved here from `D:\trading_senior` (code only). Full description: `docs/TRIAD.md`; VPS: `docs/VPS_SETUP.md`.

Unlike the rest of ai-service (advisory, stateless, Docker), TRIAD runs on a Windows machine with
MT5 and places orders on the demo account through its EAs (`mql5_v2/`). It keeps its own Python
3.11 environment and is not part of the ai-service image (`../.dockerignore` keeps only `app/`).

| Brain | Service | EA / magic |
| --- | --- | --- |
| LEVELS | `scripts/run_live.py` | 550012 |
| TREND (INTRA-5) | `scripts/run_intra5.py` | 550005 |
| SWARM (INTRA-F) | `scripts/run_intraf.py` (arm F runs `../app` with ai-service's `.venv`) | 550020 |

## Setup

```
cd ai-service\triad
py -3.11 -m venv .venv
.venv\Scripts\python.exe -m pip install -e . lightgbm scikit-learn MetaTrader5
```

Not in git: `data/`, `models/`, `reports/`, `.env` (Telegram token), `.venv`.
The live services need only the files listed in `vps/build_bundle.py` (`TS_FILES`, about 77 MB) and `models/`.

## Paths

- `TSR_DATA`: data folder kept elsewhere (default `triad/data`).
- `TSR_OLD_PROJECT`: the ai-service folder for SWARM arm F (default: the folder this `triad/` sits in).
