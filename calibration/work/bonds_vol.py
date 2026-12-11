"""Bonds C2: variants of the volatility component, graded on the frozen bench + day-to-day coherence.

Rules fixed BEFORE looking at any result (11 Dec 2026):
  - C2 as in shadow (vol = 1 - std 5 days / std 30 days of TLT daily returns, weight 20 %);
  - C6 longer windows: 1 - std 10 days / std 60 days, recalibrated on the first half like the others, weight 20 %;
  - C7 C2 with the volatility weight halved (10 %), the 10 % given back in proportion
    (duration .45, real rates .225, bonds vs stocks .225);
  - C8 both (10/60 windows, 10 %);
  - no-harm rule against the CURRENT index (C0), held-back episodes opened only with --open-held;
  - judged also on: calm days in an extreme zone (C4 was rejected at 2.8 %), zone changes a year,
    alert threshold for ~6 alerts a year, big days against the market, alerts against the price.
"""
import importlib.util, json, sys
import numpy as np, pandas as pd
D = sys.argv[1]; REPO = '/Users/admin/gold-fear-greed-index'
spec = importlib.util.spec_from_file_location('bench', f'{REPO}/calibration/bench.py')
bench = importlib.util.module_from_spec(spec); spec.loader.exec_module(bench)
def rd(n):
    x = pd.read_csv(f'{D}/{n}.csv', index_col=0); x.index = pd.to_datetime([str(s)[:10] for s in x.index]); return pd.to_numeric(x.iloc[:, 0], errors='coerce')
START, END = '2021-12-05', '2026-12-10'
tlt = rd('TLT'); tlt = tlt[tlt.index <= END]; idx = tlt.index
hyg, lqd, spy = (rd(n).reindex(idx) for n in ['HYG', 'LQD', 'SPY'])
dgs10, dgs2, dfii = (rd(n).reindex(idx, method='ffill') for n in ['DGS10', 'DGS2', 'DFII10'])
clamp = lambda s: s.clip(0, 100)
H1 = ('2021-12-05', '2024-05-31'); h1 = lambda s: s[(s.index >= H1[0]) & (s.index <= H1[1])]
def lin(x, centre=0.0):
    k = 50 / h1((x - centre).abs()).quantile(0.95); return clamp(50 + k * (x - centre)), k
tlt14 = (tlt / tlt.shift(15) - 1) * 100; spy14 = (spy / spy.shift(15) - 1) * 100
cred = ((hyg / hyg.shift(15) - 1) - (lqd / lqd.shift(15) - 1)) * 100; curve = dgs10 - dgs2
rr = tlt.pct_change()
volx = 1 - rr.rolling(5).std() / rr.rolling(30).std(); volx2 = 1 - rr.rolling(10).std() / rr.rolling(60).std()
rel = tlt14 - spy14
C0 = pd.DataFrame({'duration': clamp(50 + tlt14 * 12), 'credit': clamp(50 + cred * 20), 'curve': clamp(50 + curve * 30),
                   'real': clamp(50 - (dfii - 1.5) * 20), 'vol': clamp(50 + volx * 60), 'eq': clamp(50 + rel * 8)})
d2, _ = lin(tlt14); r2, _ = lin(-dfii, -h1(dfii).median()); e2, _ = lin(rel); v2, kv = lin(volx); v6, kv6 = lin(volx2)
C2 = pd.DataFrame({'duration': d2, 'real': r2, 'eq': e2, 'vol': v2}); C6 = C2.assign(vol=v6)
print(f'calibration (first half): vol 5/30 x{kv:.2f} · vol 10/60 x{kv6:.2f}')
W2 = {'duration': .40, 'real': .20, 'eq': .20, 'vol': .20}; W7 = {'duration': .45, 'real': .225, 'eq': .225, 'vol': .10}
cands = {'C0 actuel': (C0, {'duration': .30, 'credit': .20, 'curve': .20, 'real': .15, 'vol': .10, 'eq': .05}),
         'C2 (fantôme)': (C2, W2), 'C6 vol 10/60': (C6, W2), 'C7 vol 10 %': (C2, W7), 'C8 vol 10/60 à 10 %': (C6, W7)}
ex = json.load(open(f'{REPO}/calibration/episodes.json'))['assets']['bonds']
held_keys = {f'{x["end"]} {x["what"]}' for x in ex['episodes'] if x['held']}
r = (rr * 100); r = r[(r.index >= START) & (r.index <= END)]; big = r.abs() >= r.abs().quantile(0.90)
res = {}
for name, (C, W) in cands.items():
    s = (C[list(W)].dropna() @ pd.Series(W)).round(1); s = s[(s.index >= START) & (s.index <= END)]
    rows = [{'date': x.strftime('%Y-%m-%d'), 'score': float(v), 'price': float(tlt[x])} for x, v in s.items()]
    gr = bench.grade('bonds', ex, rows, False, False)
    work = {k: v for k, v in gr['episodes'].items() if k not in held_keys}; held = {k: v for k, v in gr['episodes'].items() if k in held_keys}
    res[name] = (work, held)
    yrs = (s.index[-1] - s.index[0]).days / 365.25
    th = next((t for t in range(7, 31) if bench.alerts(rows, t) / yrs <= 6.5), None)
    dS = s.diff().reindex(r.index); opp = (np.sign(dS) == -np.sign(r)) & (r != 0)
    z = pd.Series([bench.zone(x) for x in s], index=s.index).reindex(r.index); zc = (z != z.shift(1)) & (z != 2)
    al = lambda t: zc & (dS.abs() >= t)
    print(f'\n=== {name}')
    print(f'  working episodes ({len(work)}): reached {sum(v[0] for v in work.values())} · at the worst moment {sum(v[1] for v in work.values())} · '
          f'calm days in extreme {gr["calm_extreme"]:.1%} · zone changes/yr {gr["zone_changes_per_year"]:.0f} · threshold for ~6 alerts/yr {th} · daily noise {s.diff().std():.2f}')
    print(f'  coherence: big days against {((big & opp & (dS.abs() >= 1)).sum() / big.sum()):.1%} · strongly {((big & opp & (dS.abs() >= 3)).sum() / big.sum()):.1%} · '
          f'corr {dS.corr(r):+.2f} · alerts against the price {(al(th) & opp).sum()}/{al(th).sum()} at its threshold {th}, {(al(14) & opp).sum()}/{al(14).sum()} at 14')
    print(f'  9 Dec 2026: {s.get(pd.Timestamp("2026-12-07"), np.nan):.1f} -> {s.get(pd.Timestamp("2026-12-08"), np.nan):.1f} · 10 Dec: {s.iloc[-1]:.1f}')
    if name != 'C0 actuel':
        w0 = res['C0 actuel'][0]
        broke = [k for k in work if (w0[k][0] and not work[k][0]) or (w0[k][1] and not work[k][1])]
        fixed = [k for k in work if (not w0[k][0] and work[k][0]) or (not w0[k][1] and work[k][1])]
        print(f'  vs C0: fixed {len(fixed)} · BROKEN {len(broke)}' + ''.join(f'\n     ✗ {b}' for b in broke))
if '--open-held' in sys.argv:
    print('\n=== HELD-BACK EPISODES (opened at the end)')
    h0 = res['C0 actuel'][1]
    for name, (work, held) in res.items():
        broke = [k for k in held if (h0[k][0] and not held[k][0]) or (h0[k][1] and not held[k][1])]
        print(f'  {name:22} reached {sum(v[0] for v in held.values())}/{len(held)} · at the worst moment {sum(v[1] for v in held.values())}/{len(held)} · broken {len(broke)}' + ''.join(f'\n     ✗ {b}' for b in broke))
if '--diff-held' in sys.argv:
    for name in ('C6 vol 10/60', 'C8 vol 10/60 à 10 %', 'C7 vol 10 %'):
        h2, hx = res['C2 (fantôme)'][1], res[name][1]
        for k in hx:
            if hx[k][:2] != h2[k][:2]: print(f'  {name}: {k}  C2 {h2[k][:2]} -> {hx[k][:2]}')
        C, W = cands[name]; s = (C[list(W)].dropna() @ pd.Series(W)).round(1)
        Cr, Wr = cands['C2 (fantôme)']; s2 = (Cr[list(Wr)].dropna() @ pd.Series(Wr)).round(1)
        for e in ex['episodes']:
            if e['held'] and f'{e["end"]} {e["what"]}' in hx and hx[f'{e["end"]} {e["what"]}'][:2] != h2[f'{e["end"]} {e["what"]}'][:2]:
                w = tlt[(tlt.index >= e['start']) & (tlt.index <= e['end'])]; t = w.idxmin() if e['side'] == 'fear' else w.idxmax()
                win = s.index[(s.index >= t) & (s.index <= t + pd.Timedelta(days=5))]
                print(f'     {e["side"]} turn {t.date()}: {name} ' + ' '.join(f'{s[x]:.1f}' for x in win) + ' | C2 ' + ' '.join(f'{s2[x]:.1f}' for x in win))
if '--c8-json' in sys.argv:
    C, W = cands['C8 vol 10/60 à 10 %']; s = (C[list(W)].dropna() @ pd.Series(W)).round(1)
    print(json.dumps({str(k.date()): float(v) for k, v in s.tail(8).items()}))
