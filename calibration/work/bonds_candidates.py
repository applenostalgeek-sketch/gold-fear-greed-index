"""Bonds index, choice A (appetite for government bonds): candidate formulas
graded on the frozen test bench. Read-only on the repo.

Rules fixed BEFORE looking at any result:
  - multipliers / centres are calibrated on the FIRST HALF only (Dec 2021 - May 2024):
    each linear component saturates (0 or 100) on 5 % of those days;
  - weights are set by principle, not searched;
  - choice is made on the working episodes, calm days and alerts; the held-back
    episodes are opened only at the end.
"""
import importlib.util, json, sys
import numpy as np, pandas as pd

B = sys.argv[1]
REPO = '/Users/admin/gold-fear-greed-index'
spec = importlib.util.spec_from_file_location('bench', f'{REPO}/calibration/bench.py')
bench = importlib.util.module_from_spec(spec); spec.loader.exec_module(bench)

rd = lambda n: pd.read_csv(f'{B}/{n}.csv', index_col=0, parse_dates=True).iloc[:, 0]
tlt, hyg, lqd, spy = (rd(n) for n in ['TLT', 'HYG', 'LQD', 'SPY'])
idx = tlt.index
dgs10, dgs2, dfii = (rd(n).reindex(idx, method='ffill') for n in ['DGS10', 'DGS2', 'DFII10'])
clamp = lambda s: s.clip(0, 100)
H1 = ('2021-12-05', '2024-05-31'); START, END = '2021-12-05', '2026-12-04'
h1 = lambda s: s[(s.index >= H1[0]) & (s.index <= H1[1])]

# raw measures
tlt14 = (tlt / tlt.shift(15) - 1) * 100
spy14 = (spy / spy.shift(15) - 1) * 100
cred = ((hyg / hyg.shift(15) - 1) - (lqd / lqd.shift(15) - 1)) * 100
curve = dgs10 - dgs2
volx = 1 - tlt.pct_change().rolling(5).std() / tlt.pct_change().rolling(30).std()
rel = tlt14 - spy14

def lin(x, centre=0.0):
    """50 + k * (x - centre), k so that 5 % of first-half days hit 0 or 100."""
    k = 50 / h1((x - centre).abs()).quantile(0.95)
    return clamp(50 + k * (x - centre)), k

def pct(x, window=756):
    """Rank of today's value among the trailing 3 years (no look-ahead), 0-100."""
    return x.rolling(window, min_periods=500).apply(lambda a: (a[:-1] < a[-1]).mean() * 100, raw=True)

comps = {}
# C0: current formula, reconstructed
C0 = pd.DataFrame({'duration': clamp(50 + tlt14 * 12), 'credit': clamp(50 + cred * 20), 'curve': clamp(50 + curve * 30),
                   'real': clamp(50 - (dfii - 1.5) * 20), 'vol': clamp(50 + volx * 60), 'eq': clamp(50 + rel * 8)})
cands = {'C0 actuel': (C0, {'duration': .30, 'credit': .20, 'curve': .20, 'real': .15, 'vol': .10, 'eq': .05})}
# C1: remove the mirror (credit), weights renormalised, nothing else touched
w1 = {'duration': .30, 'curve': .20, 'real': .15, 'vol': .10, 'eq': .05}; s1 = sum(w1.values())
cands['C1 sans crédit'] = (C0, {k: v / s1 for k, v in w1.items()})
# C2: A-only components (credit and curve out: they say nothing clear about demand for
#     Treasuries), each recalibrated on the first half, weights by principle
d2, kd = lin(tlt14); r2, kr = lin(-dfii, -h1(dfii).median()); e2, ke = lin(rel); v2, kv = lin(volx)
C2 = pd.DataFrame({'duration': d2, 'real': r2, 'eq': e2, 'vol': v2})
W2 = {'duration': .40, 'real': .20, 'eq': .20, 'vol': .20}
cands['C2 composants A recalibrés'] = (C2, W2)
print(f'C2 calibration (first half only): duration x{kd:.1f} (was x12) · real rates x{kr:.1f} centred {h1(dfii).median():.2f}% (was x20 centred 1.5%) · '
      f'bonds vs stocks x{ke:.1f} (was x8) · volatility x{kv:.1f} (was x60)')
# C3: same components and weights, scored as trailing 3-year percentiles
C3 = pd.DataFrame({'duration': pct(tlt14), 'real': 100 - pct(dfii), 'eq': pct(rel), 'vol': pct(volx)})
cands['C3 percentiles 3 ans'] = (C3, W2)

# Added AFTER seeing C2's noise (77 zone changes a year): the volatility component is the
# noisiest (3.3 pts a day) and ambiguous for choice A (flight-to-safety rallies are volatile
# too). C4 drops it, weights renormalised; C5 also measures over 21 trading days instead of 14.
W4 = {'duration': .50, 'real': .25, 'eq': .25}
cands['C4 sans volatilité'] = (C2, W4)
tlt21 = (tlt / tlt.shift(22) - 1) * 100; rel21 = tlt21 - (spy / spy.shift(22) - 1) * 100
d5, kd5 = lin(tlt21); e5, ke5 = lin(rel21)
C5 = pd.DataFrame({'duration': d5, 'real': r2, 'eq': e5})
cands['C5 sans volatilité, 21 j'] = (C5, W4)
print(f'C5 calibration: duration 21 d x{kd5:.1f} · bonds vs stocks 21 d x{ke5:.1f}')

ex = json.load(open(f'{REPO}/calibration/episodes.json'))['assets']['bonds']
r30 = (tlt / tlt.shift(21) - 1) * 100
results = {}
for name, (C, W) in cands.items():
    cols = list(W)
    s = (C[cols].dropna() @ pd.Series(W)).round(1)
    s = s[(s.index >= START) & (s.index <= END)]
    rows = [{'date': d.strftime('%Y-%m-%d'), 'score': float(v), 'price': float(tlt[d])} for d, v in s.items()]
    g = bench.grade('bonds', ex, rows, False, False)
    work = {k: v for k, v in g['episodes'].items() if not any(e['held'] and k.startswith(e['end']) and e['what'] in k for e in ex['episodes'])}
    held = {k: v for k, v in g['episodes'].items() if k not in work}
    results[name] = (g, work, held, s)
    print(f'\n=== {name}  (min {s.min():.1f}, max {s.max():.1f})')
    print(f'  working episodes ({len(work)}): reached {sum(v[0] for v in work.values())} · at the worst moment {sum(v[1] for v in work.values())}')
    print(f'  proportion falls {g["prop_falls"]:+.2f} / rises {g["prop_rises"]:+.2f} · calm days in extreme {g["calm_extreme"]:.1%} · '
          f'extremes {g["extreme_time"]:.0%} of the time · zone changes/yr {g["zone_changes_per_year"]:.0f} · alerts/yr {g["alerts_per_year"]:.1f}')
    print('  time per zone: ' + ' · '.join(f'{z} {p:.0%}' for z, p in zip(bench.ZNAME, g['zones'])))
    for th in range(7, 31):
        if bench.alerts(rows, th) / ((pd.Timestamp(rows[-1]['date']) - pd.Timestamp(rows[0]['date'])).days / 365.25) <= 6.5:
            break
    print(f'  alert threshold needed for ~6 alerts a year (today 7 points): {th} points')
    print(f'  daily noise (std of the day-to-day change): {s.diff().std():.2f} points')
    print(f'  copy of the price? corr with TLT 30-day change {s.corr(r30.reindex(s.index)):+.2f}')
    if not name.startswith('C0'):
        w0 = results['C0 actuel'][1]
        broke = [k for k in work if k in w0 and (w0[k][0] and not work[k][0] or w0[k][1] and not work[k][1])]
        fixed = [k for k in work if k in w0 and (not w0[k][0] and work[k][0] or not w0[k][1] and work[k][1])]
        print(f'  vs C0 on working episodes: fixed {len(fixed)} · BROKEN {len(broke)}' + (''.join(f'\n     ✗ {b}' for b in broke)))

if '--open-held' in sys.argv:
    print('\n=== HELD-BACK EPISODES (opened at the end)')
    for name, (g, work, held, s) in results.items():
        print(f'  {name:28} reached {sum(v[0] for v in held.values())}/{len(held)} · at the worst moment {sum(v[1] for v in held.values())}/{len(held)}')
