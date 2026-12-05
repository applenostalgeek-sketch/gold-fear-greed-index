"""Diagnostic of the bonds index, component by component, over 5 years. Read-only."""
import json, sys
import numpy as np, pandas as pd

B = sys.argv[1]
REPO = '/Users/admin/gold-fear-greed-index'
rd = lambda n: pd.read_csv(f'{B}/{n}.csv', index_col=0, parse_dates=True).iloc[:, 0]
tlt, hyg, lqd, spy, tnx = (rd(n) for n in ['TLT', 'HYG', 'LQD', 'SPY', 'TNX'])
dgs10, dgs2, dfii = rd('DGS10'), rd('DGS2'), rd('DFII10')
clamp = lambda s: s.clip(0, 100)
idx = tlt.index

# same formulas as bonds_fear_greed.py / rebuild_5y.calc_bonds
tlt14 = (tlt / tlt.shift(15) - 1) * 100
C = pd.DataFrame({
    'duration (30%)': clamp(50 + tlt14 * 12),
    'credit (20%)': clamp(50 + ((hyg / hyg.shift(15) - 1) - (lqd / lqd.shift(15) - 1)) * 100 * 20),
    'yield_curve (20%)': clamp(50 + (dgs10.reindex(idx, method='ffill') - dgs2.reindex(idx, method='ffill')) * 30),
    'real_rates (15%)': clamp(50 - (dfii.reindex(idx, method='ffill') - 1.5) * 20),
    'bond_vol (10%)': clamp(50 + (1 - (tlt.pct_change().rolling(5).std() / tlt.pct_change().rolling(30).std())) * 60),
    'eq_vs_bonds (5%)': clamp(50 + (tlt14 - (spy / spy.shift(15) - 1) * 100) * 8),
}).dropna()
W = np.array([.30, .20, .20, .15, .10, .05])
C = C[(C.index >= '2021-12-05') & (C.index <= '2026-12-04')]
score = (C.values @ W).round(1)
S = pd.Series(score, index=C.index)

pub = {r['date']: r['score'] for r in json.load(open(f'{REPO}/data/history-5y-bonds.json'))['history']}
common = [d for d in S.index if d.strftime('%Y-%m-%d') in pub]
diff = np.array([S[d] - pub[d.strftime('%Y-%m-%d')] for d in common])
print(f'FIDELITY {len(common)} days: mean |diff| {np.abs(diff).mean():.2f}, within 1 pt {np.mean(np.abs(diff) <= 1):.0%}')
print(f'Reconstructed index: min {S.min():.1f} ({S.idxmin().date()}), max {S.max():.1f} ({S.idxmax().date()}), std {S.std():.1f}\n')

r30 = ((tlt / tlt.shift(21) - 1) * 100).reindex(C.index)
print(f'{"component":18} {"mean":>5} {"std":>5} {"<=20|>=80":>9} {"at 0|100":>8} {"corr TLT 30d":>12} {"own info":>8} {"share of index moves":>20}')
dev = (C - 50) * W                                   # each component's pull on the index
tot = dev.sum(axis=1)
for i, k in enumerate(C):
    X = np.column_stack([C[j] for j in C if j != k] + [np.ones(len(C))]); y = C[k].values
    coef, *_ = np.linalg.lstsq(X, y, rcond=None); res = y - X @ coef
    share = np.cov(dev[k], tot)[0, 1] / tot.var()
    print(f'{k:18} {C[k].mean():5.1f} {C[k].std():5.1f} {((C[k] <= 20) | (C[k] >= 80)).mean():9.0%} {((C[k] <= 0) | (C[k] >= 100)).mean():8.0%} '
          f'{C[k].corr(r30):+12.2f} {res.var() / y.var():8.0%} {share:20.0%}')
print('\nCorrelations between components:')
print(C.corr().round(2).to_string())

# the fear episodes the index misses: what each component said at the price low
print('\nAt the TLT low of each big bond sell-off (bench episodes), each component:')
eps = ['2022-05-09', '2022-10-21', '2023-08-17', '2023-10-19', '2025-01-13', '2022-06-14']
for e in eps:
    w = C[(C.index >= pd.Timestamp(e) - pd.Timedelta(days=10)) & (C.index <= pd.Timestamp(e) + pd.Timedelta(days=5))]
    low = tlt.reindex(w.index).idxmin()
    row = C.loc[low]
    print(f'  {low.date()} TLT {tlt[low]:.1f} ({tlt14[low]:+.1f}% 14d) index {S[low]:5.1f} | ' + ' · '.join(f'{k.split()[0]} {v:3.0f}' for k, v in row.items()))
print('\nSame at the big bond rallies (TLT highs):')
for e in ['2022-12-07', '2023-12-27', '2024-09-16', '2023-03-24', '2026-11-03']:
    w = C[(C.index >= pd.Timestamp(e) - pd.Timedelta(days=10)) & (C.index <= pd.Timestamp(e) + pd.Timedelta(days=5))]
    hi = tlt.reindex(w.index).idxmax(); row = C.loc[hi]
    print(f'  {hi.date()} TLT {tlt[hi]:.1f} ({tlt14[hi]:+.1f}% 14d) index {S[hi]:5.1f} | ' + ' · '.join(f'{k.split()[0]} {v:3.0f}' for k, v in row.items()))

# credit vs rates: does HYG beat LQD when rates rise (bond sell-off)?
cr = ((hyg / hyg.shift(15) - 1) - (lqd / lqd.shift(15) - 1)).reindex(C.index) * 100
t14 = tlt14.reindex(C.index)
print(f'\ncredit component vs TLT 14d: corr {cr.corr(t14):+.2f}')
for lo, hi, lab in [(-99, -4, 'TLT 14d <= -4%'), (4, 99, 'TLT 14d >= +4%')]:
    m = (t14 > lo) & (t14 <= hi)
    print(f'  {lab}: {m.sum()} days, credit says greed (>55) {(C["credit (20%)"][m] > 55).mean():.0%}, fear (<45) {(C["credit (20%)"][m] < 45).mean():.0%}')
