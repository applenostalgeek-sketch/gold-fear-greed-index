"""Diagnostic of the crypto index + two candidate 'price of fear' measures. Read-only."""
import importlib.util, json, sys
import numpy as np, pandas as pd

C_DIR, D_DIR = sys.argv[1], sys.argv[2]          # crypto scratch, dominance scratch (BTC/ETH csv)
REPO = '/Users/admin/gold-fear-greed-index'
spec = importlib.util.spec_from_file_location('bench', f'{REPO}/calibration/bench.py')
bench = importlib.util.module_from_spec(spec); spec.loader.exec_module(bench)
b = pd.read_csv(f'{D_DIR}/BTC-USD.csv', index_col=0, parse_dates=True)
e = pd.read_csv(f'{D_DIR}/ETH-USD.csv', index_col=0, parse_dates=True)
dvol = pd.read_csv(f'{C_DIR}/dvol.csv', index_col=0, parse_dates=True).dvol
fund = pd.read_csv(f'{C_DIR}/funding.csv', index_col=0, parse_dates=True).funding8h
df = pd.DataFrame({'b': b.Close, 'v': b.Volume, 'e': e.Close}).dropna()
df = df[df.index < '2026-12-04']
c, v = df.b, df.v
ctx = (50 + ((c / c.shift(29) - 1) * 100 * 1.7).clip(-50, 50)).clip(0, 100)
d = c.diff(); g = d.where(d > 0, 0).rolling(14).mean(); l = (-d.where(d < 0, 0)).rolling(14).mean()
rsi = (100 - 100 / (1 + g / l)).clip(0, 100)
ma50, ma200 = c.rolling(50).mean(), c.rolling(200).mean()
mom = (0.6 * rsi + 0.4 * np.where(c > ma200, np.where(c > ma50, 80, 60), np.where(c > ma50, 40, 20))).clip(0, 100)
br = (c / c.shift(13) - 1) * 100; er = (df.e / df.e.shift(13) - 1) * 100
dom = (50 - (br - er) * 3).clip(0, 100)
ratio = v.rolling(7).mean() / v.rolling(30).mean(); pdir = np.where(c > c.shift(6), 1, -1)
vol = pd.Series(np.where(ratio >= 1, 50 + (ratio - 1) * 50 * pdir, 50 - (1 - ratio) * 30), index=c.index).clip(0, 100)
sd = c.pct_change().rolling(14).std() * np.sqrt(365) * 100
vola = (100 - (sd - 25) / 55 * 100).clip(0, 100)
C = pd.DataFrame({'context': ctx, 'momentum': mom, 'dominance': dom, 'volume': vol, 'volatility': vola})
C = C[(C.index >= '2021-12-05') & (C.index <= '2026-12-03')]
idx = C.index
r30 = ((c / c.shift(29) - 1) * 100).reindex(idx)

# raw candidate measures (not yet scaled): high = greed
cand = pd.DataFrame({
    'DVOL (implied vol, inverted)': -dvol.reindex(idx, method='ffill'),
    'DVOL vs realised vol (inverted)': -(dvol.reindex(idx, method='ffill') - sd.reindex(idx)),
    'funding 7-day avg': fund.rolling(7).mean().reindex(idx, method='ffill'),
})
print('Candidate measures (raw; high = greed):')
print(f'{"measure":34} {"corr BTC 30d":>12} {"corr volatility comp.":>21} {"own info vs current 5":>21} {"days available":>14}')
for k in cand:
    y = cand[k]; m = y.notna()
    X = np.column_stack([C[j][m] for j in C] + [np.ones(m.sum())])
    coef, *_ = np.linalg.lstsq(X, y[m].values, rcond=None); res = y[m].values - X @ coef
    print(f'{k:34} {y.corr(r30):+12.2f} {y.corr(C.volatility):+21.2f} {res.var() / y[m].var():21.0%} {m.sum():14}')

# the bench episodes: what the components and candidates said at the price turn
ex = json.load(open(f'{REPO}/calibration/episodes.json'))['assets']['crypto']
score = (C.values @ np.array([.3, .2, .2, .15, .15])).round(1)
S = pd.Series(score, index=idx)
print('\nAt each working episode\'s price low (fear) / high (greed):')
print(f'  {"episode":44} {"day":10} {"index":>5} | ctx  mom  dom  vol  vlty | DVOL  fund7d(bp/8h)')
for ep in ex['episodes']:
    if ep['held']:
        continue
    w = c[(c.index >= ep['start']) & (c.index <= ep['end'])]
    w = w[w.index.isin(idx)]
    if w.empty:
        continue
    at = w.idxmin() if ep['side'] == 'fear' else w.idxmax()
    r = C.loc[at]
    print(f'  {ep["end"]} {ep["side"]:5} {ep["what"][:32]:32} {at.date()} {S[at]:5.1f} | {r.context:3.0f} {r.momentum:4.0f} {r.dominance:4.0f} {r.volume:4.0f} {r.volatility:4.0f} | '
          f'{dvol.reindex([at], method="ffill").iloc[0]:4.0f}  {fund.rolling(7).mean().reindex([at], method="ffill").iloc[0] * 1e4:+6.1f}')
print(f'\nDVOL over the period: median {dvol.reindex(idx, method="ffill").median():.0f}, 5th pct {dvol.reindex(idx, method="ffill").quantile(.05):.0f}, 95th pct {dvol.reindex(idx, method="ffill").quantile(.95):.0f}')
f7 = fund.rolling(7).mean().reindex(idx, method='ffill') * 1e4
print(f'Funding 7-day avg (basis points per 8h): median {f7.median():+.2f}, 5th pct {f7.quantile(.05):+.2f}, 95th pct {f7.quantile(.95):+.2f}, negative {(f7 < 0).mean():.0%} of days')
