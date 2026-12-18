"""Study 4: how break-even and partial closes change the label distribution.

Generic candidates (DEV, both sides, market entry), today's cost level ('profile'), only candidates
whose SL passes the 8% cost floor. Geometries in ATR(M15,14) units, h = 120 minutes.
For each management variant:
  win (r>0), be (|r|<=0.05), loss, exp, PF, and the agreement with the UNMANAGED label:
  P(managed win | unmanaged win), P(managed win | unmanaged loss), mean managed R per unmanaged class.
Output: out/manage.csv
"""
import numpy as np
import pandas as pd

from common import OUT, candidates, dev_frame
from engine.config import Costs
from label import Market, label_events, label_managed

GEOMS = [(1.0, 1.0), (1.5, 1.0), (1.0, 1.5), (1.5, 0.75), (2.0, 1.0)]
VARIANTS = {
    "none": {},
    "be@0.5": dict(be_at_r=0.5),
    "be@0.75": dict(be_at_r=0.75),
    "partial50@0.5": dict(partial_at_r=0.5),
    "partial50@0.5+be@0.5": dict(partial_at_r=0.5, be_at_r=0.5),
}


def stats(r):
    pos, neg = r[r > 0].sum(), -r[r < 0].sum()
    return {"win": np.mean(r > 0), "be": np.mean(np.abs(r) <= 0.05), "loss": np.mean(r < -0.05),
            "exp": r.mean(), "pf": pos / neg if neg else np.inf, "avg_win": r[r > 0].mean(),
            "avg_loss": r[r <= 0].mean()}


def main():
    costs = Costs(spread_model="profile")
    df = dev_frame("profile")
    mkt = Market.from_frame(df, costs)
    sp = df["spread_px"].to_numpy()
    del df
    c = candidates()
    c = c[c.entry_ok].dropna(subset=["atr_m15_14"]).reset_index(drop=True)
    c = c.iloc[::2].reset_index(drop=True)                         # every 10 minutes is enough here
    rows = []
    for m, q in GEOMS:
        d = m * c["atr_m15_14"].to_numpy()
        cost = sp[c["pos"].to_numpy() + 1] + 0.07
        keep = d >= cost / 0.08 - 0.07
        cc = c[keep]
        ev = pd.DataFrame({"pos": np.r_[cc.pos, cc.pos], "side": np.r_[np.ones(len(cc)), -np.ones(len(cc))].astype(int),
                           "sl_dist": np.r_[d[keep], d[keep]], "tp_dist": np.r_[q * d[keep], q * d[keep]],
                           "max_bars": 120})
        base = label_events(mkt, ev, costs, anchor="fill")
        ok = base["exit_reason"] != "no_fill"
        r0 = base.loc[ok, "r"].to_numpy()
        w0 = r0 > 0
        for name, kw in VARIANTS.items():
            lab = label_managed(mkt, ev, costs, anchor="fill", **kw) if kw else base
            r = lab.loc[ok, "r"].to_numpy()
            w = r > 0
            rows.append({"m": m, "q": q, "variant": name, "n": len(r), **stats(r),
                         "p_win_given_unm_win": w[w0].mean(), "p_win_given_unm_loss": w[~w0].mean(),
                         "label_flip": np.mean(w != w0),
                         "r_given_unm_tp": r[base.loc[ok, "exit_reason"].to_numpy() == "tp"].mean(),
                         "r_given_unm_sl": r[np.isin(base.loc[ok, "exit_reason"].to_numpy(), ["sl", "sl_gap"])].mean(),
                         "r_given_unm_to": r[np.isin(base.loc[ok, "exit_reason"].to_numpy(), ["max_bars", "forced"])].mean()})
        print(m, q, "done", flush=True)
    out = pd.DataFrame(rows)
    out.to_csv(OUT / "manage.csv", index=False)
    pd.set_option("display.width", 250)
    print(out.round(3).to_string(index=False))


if __name__ == "__main__":
    main()
