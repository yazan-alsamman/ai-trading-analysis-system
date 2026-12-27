import pandas as pd, numpy as np
O = pd.read_parquet('orders.parquet'); P = pd.read_parquet('pos.parquet'); D = pd.read_parquet('deals.parquet')
O['t'] = pd.to_datetime(O.t); O['vol0'] = pd.to_numeric(O.vol.str.split('/').str[0])
for c in ('price', 'sl', 'tp'): O[c] = pd.to_numeric(O[c].str.replace(' ', ''), errors='coerce')
P['pos'] = P['pos'].astype(str)
D['vol'] = pd.to_numeric(D.vol, errors='coerce'); D['price'] = pd.to_numeric(D.price.str.replace(' ', ''), errors='coerce')
outd = D[D.dir == 'out'][['order', 'comment']]
# map each position to its closing comment: closing order's deal comment ([tp]/[sl]/blank). Positions close deals don't carry position id,
# so match by close time + volume + price.
D['t'] = pd.to_datetime(D.t)
e1 = O[O.comment.str.endswith('_E1')].copy()
e2 = O[O.comment.str.endswith('_E2')].copy()
rows = []
for _, a in e1.iterrows():
    b = e2[(e2.t == a.t) & (e2.comment.str[:5] == a.comment[:5])]
    b = b.iloc[0] if len(b) else None
    p1 = P[P.pos == a.order]
    p2 = P[P.pos == b.order] if b is not None else P.iloc[0:0]
    if not len(p1):
        continue
    p1 = p1.iloc[0]
    side = 1 if p1.type == 'buy' else -1
    r = dict(t=p1.t_open, setup=a.comment[3:5], side=side, v1=p1.vol, f1=p1.p_open, sl=a.sl, tp1=a.tp, x1=p1.p_close, tx1=p1.t_close,
             pr1=p1.profit, sl_final=p1.sl, e2_type=None if b is None else b.type, e2_px=np.nan if b is None else (b.price if b.type.endswith('limit') else np.nan),
             e2_state=None if b is None else b.state, v2=np.nan, f2=np.nan, x2=np.nan, tp2=np.nan if b is None else b.tp, pr2=0.0, t2=pd.NaT)
    if len(p2):
        p2 = p2.iloc[0]
        r.update(v2=p2.vol, f2=p2.p_open, x2=p2.p_close, pr2=p2.profit, t2=p2.t_open)
    for k, x, tx in (('w1', p1.p_close, p1.t_close),):
        pass
    rows.append(r)
B = pd.DataFrame(rows).sort_values('t').reset_index(drop=True)
B['R1'] = B.side * (B.f1 - B.sl)
B['e2_dist'] = B.side * (B.f1 - B.e2_px) / B.R1          # limit distance below E1 in R1
B['e2_fill_dist'] = B.side * (B.f1 - B.f2) / B.R1
B['tp1_R'] = B.side * (B.tp1 - B.f1) / B.R1
B['tp2_R2'] = B.side * (B.tp2 - B.f2) / (B.side * (B.f2 - B.sl))
B['tp2_vs_f1'] = B.side * (B.tp2 - B.f1) / B.R1
B['has2'] = B.f2.notna()
B['ratio'] = B.v2 / B.v1
# normalized: E1 = 1 unit, E2 = 2 units, in R1 and in $ per 0.01 lot (1 oz)
B['g1'] = B.side * (B.x1 - B.f1)
B['g2'] = np.where(B.has2, B.side * (B.x2 - B.f2), 0.0)
B['R_norm'] = (B.g1 + 2 * B.g2) / B.R1
B['usd_norm'] = B.g1 + 2 * B.g2           # $ for 0.01 lot E1 + 0.02 lot E2
B['usd_real'] = B.pr1 + B.pr2
B['hold1_min'] = (B.tx1 - B.t).dt.total_seconds() / 60
# exit reason of E1: compare close price with tp/sl
B['exit1'] = np.select([np.isclose(B.x1, B.tp1, atol=0.06), np.isclose(B.x1, B.sl, atol=0.06) | (B.side * (B.x1 - B.sl) <= 0)], ['tp', 'sl'], 'other')
B['exit2'] = np.where(~B.has2, '', np.select([np.isclose(B.x2, B.tp2, atol=0.06), (B.side * (B.x2 - B.sl) <= 0.06)], ['tp', 'sl'], 'other'))
B.to_parquet('baskets.parquet')
pd.set_option('display.width', 250)
print(len(B), 'baskets;', B.setup.value_counts().to_dict(), '; with E2 filled', int(B.has2.sum()))
print('E2 order type', B.e2_type.value_counts().to_dict(), '| E2 state', B.e2_state.value_counts().to_dict())
print('lot ratio E2/E1', B.ratio.value_counts().to_dict())
print('E1 lots by week'); print(B.groupby(B.t.dt.to_period('W'))['v1'].agg(['min', 'max', 'size']).to_string())
q = B[['R1', 'e2_dist', 'e2_fill_dist', 'tp1_R', 'tp2_R2', 'tp2_vs_f1', 'hold1_min']].describe(percentiles=[.1, .25, .5, .75, .9]).round(3)
print(q.to_string())
print('exit1', B.exit1.value_counts().to_dict(), ' exit2', B[B.has2].exit2.value_counts().to_dict())
print('minute-second of E1 entry:', B.t.dt.second.value_counts().head(3).to_dict(), ' minute%5:', (B.t.dt.minute % 5).value_counts().to_dict(), ' minute%15', (B.t.dt.minute % 15).value_counts().head(4).to_dict())
