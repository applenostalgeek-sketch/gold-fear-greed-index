"""Crypto index: candidate formulas graded on the frozen test bench. Read-only on the repo.

Rules fixed BEFORE looking at any result:
  - multipliers / centres calibrated on the FIRST HALF only (Dec 2021 - May 2024):
    each linear component hits 0 or 100 on 5 % of those days;
  - weights set by principle: price trend cut from 50 % to 35 % (context 20 +
    momentum 15), implied volatility (DVOL) 25 %, funding 20 %, dominance 20 %;
    volume (inert) dropped; without dominance, the rest renormalised;
  - extra condition for crypto: the candidate may not copy the price more than
    the current index does (correlation with the 30-day BTC change);
  - held-back episodes opened only at the end (--open-held).
"""
import importlib.util, json, sys
import numpy as np, pandas as pd

C_DIR, D_DIR = sys.argv[1], sys.argv[2]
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
H1 = ('2021-12-05', '2024-05-31'); START, END = '2021-12-05', '2026-12-03'
h1 = lambda s: s[(s.index >= H1[0]) & (s.index <= H1[1])]
clamp = lambda s: s.clip(0, 100)

def lin(x, centre=0.0, sign=1):
    k = 50 / h1((x - centre).abs()).quantile(0.95)
    return clamp(50 + sign * k * (x - centre)), k

c30 = (c / c.shift(29) - 1) * 100
d = c.diff(); g = d.where(d > 0, 0).rolling(14).mean(); l = (-d.where(d < 0, 0)).rolling(14).mean()
rsi = (100 - 100 / (1 + g / l)).clip(0, 100)
ma50, ma200 = c.rolling(50).mean(), c.rolling(200).mean()
mom = (0.6 * rsi + 0.4 * pd.Series(np.where(c > ma200, np.where(c > ma50, 80, 60), np.where(c > ma50, 40, 20)), index=c.index)).clip(0, 100)
br = (c / c.shift(13) - 1) * 100; er = (df.e / df.e.shift(13) - 1) * 100
dom = (50 - (br - er) * 3).clip(0, 100)
dom_v1 = pd.Series(np.where((dom > 50) & (er <= 0), 50, dom), index=c.index)
ratio = v.rolling(7).mean() / v.rolling(30).mean(); pdir = np.where(c > c.shift(6), 1, -1)
vol = pd.Series(np.where(ratio >= 1, 50 + (ratio - 1) * 50 * pdir, 50 - (1 - ratio) * 30), index=c.index).clip(0, 100)
sd = c.pct_change().rolling(14).std() * np.sqrt(365) * 100
vola = (100 - (sd - 25) / 55 * 100).clip(0, 100)
ctx0 = (50 + (c30 * 1.7).clip(-50, 50)).clip(0, 100)

dv = dvol.reindex(c.index, method='ffill')
f7 = (fund.rolling(7).mean() * 1e4).reindex(c.index, method='ffill')     # basis points per 8 h
ctx1, kc = lin(c30)
dv1, kd = lin(dv, h1(dv).median(), -1)
fu1, kf = lin(f7, h1(f7).median())
print(f'calibration (first half only): 30-day change x{kc:.2f} (was x1.7) · DVOL centred {h1(dv).median():.1f} x{kd:.2f} · '
      f'funding 7d centred {h1(f7).median():+.2f} bp x{kf:.1f}')

K0 = pd.DataFrame({'context': ctx0, 'momentum': mom, 'dominance': dom, 'volume': vol, 'volatility': vola})
new = pd.DataFrame({'context': ctx1, 'momentum': mom, 'dvol': dv1, 'funding': fu1, 'dominance': dom, 'dominance_v1': dom_v1})
W1 = {'context': .20, 'momentum': .15, 'dvol': .25, 'funding': .20, 'dominance': .20}
W2 = {'context': .20, 'momentum': .15, 'dvol': .25, 'funding': .20, 'dominance_v1': .20}
w3 = {'context': .20, 'momentum': .15, 'dvol': .25, 'funding': .20}; s3 = sum(w3.values())
cands = {'K0 actuel': (K0, {'context': .30, 'momentum': .20, 'dominance': .20, 'volume': .15, 'volatility': .15}),
         'K1 DVOL + financement + dominance': (new, W1),
         'K2 idem, dominance corrigée (V1)': (new, W2),
         'K3 idem, sans dominance': (new, {k: x / s3 for k, x in w3.items()})}

# Added AFTER seeing K1-K3 break the two 2023 rallies: the most cautious swap, one for
# one. Keep the current price trend, momentum and dominance with their weights; put
# DVOL in place of realised volatility and funding in place of the inert volume.
sw = new.assign(context=ctx0)
cands['K4 échange 1 pour 1'] = (sw, {'context': .30, 'momentum': .20, 'dominance': .20, 'dvol': .15, 'funding': .15})
cands['K5 échange 1 pour 1, dominance V1'] = (sw, {'context': .30, 'momentum': .20, 'dominance_v1': .20, 'dvol': .15, 'funding': .15})

ex = json.load(open(f'{REPO}/calibration/episodes.json'))['assets']['crypto']
held_keys = {f'{x["end"]} {x["what"]}' for x in ex['episodes'] if x['held']}
results = {}
for name, (C, W) in cands.items():
    s = (C[list(W)].dropna() @ pd.Series(W)).round(1)
    s = s[(s.index >= START) & (s.index <= END)]
    rows = [{'date': x.strftime('%Y-%m-%d'), 'score': float(val), 'price': float(c[x])} for x, val in s.items()]
    gr = bench.grade('crypto', ex, rows, False, False)
    work = {k: val for k, val in gr['episodes'].items() if k not in held_keys}
    held = {k: val for k, val in gr['episodes'].items() if k in held_keys}
    results[name] = (gr, work, held, s)
    yrs = (s.index[-1] - s.index[0]).days / 365.25
    th = next((t for t in range(8, 40) if bench.alerts(rows, t) / yrs <= 5.3), None)
    print(f'\n=== {name}  (min {s.min():.1f}, max {s.max():.1f}, mean {s.mean():.1f})')
    print(f'  working episodes ({len(work)}): reached {sum(x[0] for x in work.values())} · at the worst moment {sum(x[1] for x in work.values())}')
    print(f'  proportion falls {gr["prop_falls"]:+.2f} / rises {gr["prop_rises"]:+.2f} · calm days in extreme {gr["calm_extreme"]:.1%} · '
          f'extremes {gr["extreme_time"]:.0%} of the time · zone changes/yr {gr["zone_changes_per_year"]:.0f} · alerts/yr {gr["alerts_per_year"]:.1f}')
    print('  time per zone: ' + ' · '.join(f'{z} {p:.0%}' for z, p in zip(bench.ZNAME, gr['zones'])))
    print(f'  COPY OF THE PRICE: corr with BTC 30-day change {s.corr(c30.reindex(s.index)):+.2f} · daily noise {s.diff().std():.2f} · '
          f'alert threshold for today\'s ~5 alerts a year (today 8): {th}')
    print(f'  Dec 2026 crash: {s.loc["2026-12-02"]:.1f} → {s.loc["2026-12-03"]:.1f} · Feb 2026 low {s.loc["2026-02-05"]:.1f} · 21 Nov 2026 {s.loc["2026-11-21"]:.1f}')
    if not name.startswith('K0'):
        w0 = results['K0 actuel'][1]
        broke = [k for k in work if (w0[k][0] and not work[k][0]) or (w0[k][1] and not work[k][1])]
        fixed = [k for k in work if (not w0[k][0] and work[k][0]) or (not w0[k][1] and work[k][1])]
        print(f'  vs K0 on working episodes: fixed {len(fixed)} · BROKEN {len(broke)}' + ''.join(f'\n     ✗ {x}' for x in broke))

if '--open-held' in sys.argv:
    print('\n=== HELD-BACK EPISODES (opened at the end)')
    h0 = results['K0 actuel'][2]
    for name, (gr, work, held, s) in results.items():
        broke = [k for k in held if (h0[k][0] and not held[k][0]) or (h0[k][1] and not held[k][1])]
        print(f'  {name:36} reached {sum(x[0] for x in held.values())}/{len(held)} · at the worst moment {sum(x[1] for x in held.values())}/{len(held)} · broken {len(broke)}'
              + ''.join(f'\n     ✗ {x}' for x in broke))
