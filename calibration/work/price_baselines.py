"""Price-only control indices on the frozen bench (asked by the external review, 13 Dec 2026).

Question: does the exam tell a real sentiment index from a plain price formula? If a
formula made of price alone scores as well as the candidates, the exam cannot be the
proof that the candidates measure sentiment.

Rules fixed BEFORE looking at any result:
  - price = the price stored in the published history (the one the exam uses), all four
    markets; weekend rows dropped for gold, stocks, bonds (they repeat Friday);
  - three controls, each 50 + k x measure, k so that 5 % of first-half days (Dec 2021 -
    May 2024) hit 0 or 100, clamped to 0-100:
      B1  change over 30 days (21 sessions; 30 days for crypto)
      B2  distance to a 20-session exponential moving average
      B3  21-session change divided by the volatility expected over 21 sessions
          (63-session daily std x sqrt(21)); 30 / 90 days for crypto
  - graded exactly like the candidates (bench.grade), held-back episodes included (no
    choice is made on these controls), next to the published index on the same rows;
  - also the correlation of each control's level with the published index.
"""
import importlib.util, json, sys
import numpy as np, pandas as pd

REPO = '/Users/admin/gold-fear-greed-index'
spec = importlib.util.spec_from_file_location('bench', f'{REPO}/calibration/bench.py')
bench = importlib.util.module_from_spec(spec); spec.loader.exec_module(bench)
import os; os.chdir(REPO)
H1 = ('2021-12-05', '2024-05-31')
allex = json.load(open(f'{REPO}/calibration/episodes.json'))['assets']

def lin(x):
    h = x[(x.index >= H1[0]) & (x.index <= H1[1])].dropna()
    k = 50 / h.abs().quantile(0.95)
    return (50 + k * x).clip(0, 100)

def show(name, rows, ex):
    g = bench.grade(asset, ex, rows, False, False)
    held_keys = {f'{e["end"]} {e["what"]}' for e in ex['episodes'] if e['held']}
    w = {k: v for k, v in g['episodes'].items() if k not in held_keys}
    h = {k: v for k, v in g['episodes'].items() if k in held_keys}
    print(f'  {name:22} working {sum(v[0] for v in w.values())}/{len(w)} (worst moment {sum(v[1] for v in w.values())})'
          f' · held back {sum(v[0] for v in h.values())}/{len(h)} ({sum(v[1] for v in h.values())})'
          f' · extremes reached {g["xreached"]}/{g["xn"]} · calm days in extreme {g["calm_extreme"]:.1%}'
          f' · zone changes/yr {g["zone_changes_per_year"]:.0f}')
    return g

for asset in ['gold', 'stocks', 'bonds', 'crypto']:
    rows = bench.load(asset)
    s = pd.DataFrame(rows); s.index = pd.to_datetime(s['date'])
    if asset != 'crypto':
        s = s[s.index.dayofweek < 5]
    px, pub = s['price'].astype(float), s['score'].astype(float)
    n, nv = (30, 90) if asset == 'crypto' else (21, 63)
    ret = px.pct_change()
    ctrl = {'B1 30-day change': lin((px / px.shift(n) - 1) * 100),
            'B2 distance to EMA20': lin((px / px.ewm(span=20, adjust=False).mean() - 1) * 100),
            'B3 change / volatility': lin((px / px.shift(n) - 1) / (ret.rolling(nv).std() * np.sqrt(n)))}
    ex = allex[asset]
    print(f'\n=== {asset}  ({len(px)} days, {px.index[0]:%Y-%m-%d} -> {px.index[-1]:%Y-%m-%d})')
    show('published index', [{'date': d.strftime('%Y-%m-%d'), 'score': float(v), 'price': float(px[d])} for d, v in pub.items()], ex)
    for name, c in ctrl.items():
        c = c.dropna().round(1)
        show(name, [{'date': d.strftime('%Y-%m-%d'), 'score': float(v), 'price': float(px[d])} for d, v in c.items()], ex)
        print(f'  {"":22} correlation of level with the published index {c.corr(pub.reindex(c.index)):+.2f}')
