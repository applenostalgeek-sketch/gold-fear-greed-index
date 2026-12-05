"""Diagnostic of the stocks index, component by component, over 5 years. Read-only.
Formulas as in PRODUCTION (stocks_fear_greed.py at HEAD: participation x10, junk x10,
sector x3, 14-day changes over 13 sessions), not the rebuild_5y.py ones (x18/x14/x5)."""
import importlib.util, json, sys
import numpy as np, pandas as pd

S = sys.argv[1]
REPO = '/Users/admin/gold-fear-greed-index'
spec = importlib.util.spec_from_file_location('bench', f'{REPO}/calibration/bench.py')
bench = importlib.util.module_from_spec(spec); spec.loader.exec_module(bench)
rd = lambda n: pd.read_csv(f'{S}/{n}.csv', index_col=0, parse_dates=True).iloc[:, 0]
spy, vix, rsp, hyg, tlt, qqq, xlp = (rd(n) for n in ['SPY', 'VIX', 'RSP', 'HYG', 'TLT', 'QQQ', 'XLP'])
df = pd.DataFrame({'spy': spy, 'vix': vix, 'rsp': rsp, 'hyg': hyg, 'tlt': tlt, 'qqq': qqq, 'xlp': xlp}).dropna()
clamp = lambda s: s.clip(0, 100)
ch = lambda s, n=13: (s / s.shift(n) - 1) * 100

d = df.spy.diff(); g = d.where(d > 0, 0).rolling(14).mean(); l = (-d.where(d < 0, 0)).rolling(14).mean()
rsi = 100 - 100 / (1 + g / l)
ma50, ma200 = df.spy.rolling(50).mean(), df.spy.rolling(200).mean()
ma = np.where((df.spy > ma50) & (df.spy > ma200), 75, np.where(df.spy > ma50, 60, np.where(df.spy > ma200, 40, 25)))
C = pd.DataFrame({
    'price (20%)': clamp(50 + ch(df.spy) * 8),
    'vix (20%)': clamp(90 - (df.vix - 10) * 3.2),
    'momentum (15%)': clamp(rsi * 0.7 + ma * 0.3),
    'participation (15%)': clamp(50 + (ch(df.rsp) - ch(df.spy)) * 10),
    'junk (10%)': clamp(50 + (ch(df.hyg) - ch(df.tlt)) * 10),
    'safe_haven (10%)': clamp(50 - ch(df.tlt) * 8),
    'sector (10%)': clamp(50 + (ch(df.qqq) - ch(df.xlp)) * 3),
}).dropna()
W = np.array([.20, .20, .15, .15, .10, .10, .10])
C = C[(C.index >= '2021-12-05') & (C.index <= '2026-12-04')]
Sc = pd.Series((C.values @ W).round(1), index=C.index)

pub = {r['date']: r['score'] for r in json.load(open(f'{REPO}/data/history-5y-stocks.json'))['history']}
c = [x for x in Sc.index if x.strftime('%Y-%m-%d') in pub]
dd = np.array([Sc[x] - pub[x.strftime('%Y-%m-%d')] for x in c])
print(f'FIDELITY vs published 5y file (built with the older x18/x14/x5): mean |diff| {np.abs(dd).mean():.2f}, mean diff {dd.mean():+.2f}')
print(f'Index (production formula): min {Sc.min():.1f} ({Sc.idxmin().date()}), max {Sc.max():.1f} ({Sc.idxmax().date()}), mean {Sc.mean():.1f}\n')

r30 = ((df.spy / df.spy.shift(21) - 1) * 100).reindex(C.index)
dev = (C - 50) * W; tot = dev.sum(axis=1)
print(f'{"component":20} {"mean":>5} {"std":>5} {"<=20|>=80":>9} {"at 0|100":>8} {"corr SPY 30d":>12} {"own info":>8} {"share of moves":>14} {"avg pull":>8}')
for i, k in enumerate(C):
    X = np.column_stack([C[j] for j in C if j != k] + [np.ones(len(C))]); y = C[k].values
    coef, *_ = np.linalg.lstsq(X, y, rcond=None); res = y - X @ coef
    print(f'{k:20} {C[k].mean():5.1f} {C[k].std():5.1f} {((C[k] <= 20) | (C[k] >= 80)).mean():9.0%} {((C[k] <= 0) | (C[k] >= 100)).mean():8.0%} '
          f'{C[k].corr(r30):+12.2f} {res.var() / y.var():8.0%} {np.cov(dev[k], tot)[0, 1] / tot.var():14.0%} {dev[k].mean():+8.1f}')
print('\nCorrelations:'); print(C.corr().round(2).to_string())

ex = json.load(open(f'{REPO}/calibration/episodes.json'))['assets']['stocks']
print('\nAt the S&P low / high of each failed working episode, each component:')
for e in ex['episodes']:
    if e['held'] or e['z'] is None or not e['extreme']:
        continue
    w = C[(C.index >= e['start']) & (C.index <= e['end'])]
    t = df.spy.reindex(w.index); at = t.idxmin() if e['side'] == 'fear' else t.idxmax()
    print(f'  {e["end"]} {e["side"]:5} {e["what"][:32]:32} at {at.date()} index {Sc[at]:5.1f} | ' + ' · '.join(f'{k.split()[0]} {v:3.0f}' for k, v in C.loc[at].items()))

# VIX scale: where does the VIX sit, and what does the gauge give at known stress levels
print(f'\nVIX over the 5 years: median {df.vix.median():.1f}, 95th pct {df.vix.quantile(.95):.1f}, max {df.vix.max():.1f}')
for v in (12, 15, 20, 25, 30, 40):
    print(f'  VIX {v} -> component {max(0, min(100, 90 - (v - 10) * 3.2)):.0f}')
