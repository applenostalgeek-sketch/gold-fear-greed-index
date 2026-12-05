"""Stocks index: candidate formulas graded on the frozen test bench. Read-only on the repo.

Rules fixed BEFORE looking at any result:
  - multipliers / centres calibrated on the FIRST HALF only (Dec 2021 - May 2024):
    each linear component hits 0 or 100 on 5 % of those days;
  - weights set by principle: VIX is the one measure where fear has a price (gold
    audit, Sept 2026) -> 25 %; momentum halved because it repeats price;
  - choice made on the working episodes, calm days and alerts; held-back episodes
    opened only at the end (--open-held).
"""
import importlib.util, json, sys
import numpy as np, pandas as pd

S = sys.argv[1]
REPO = '/Users/admin/gold-fear-greed-index'
spec = importlib.util.spec_from_file_location('bench', f'{REPO}/calibration/bench.py')
bench = importlib.util.module_from_spec(spec); spec.loader.exec_module(bench)
rd = lambda n: pd.read_csv(f'{S}/{n}.csv', index_col=0, parse_dates=True).iloc[:, 0]
df = pd.DataFrame({n.lower(): rd(n) for n in ['SPY', 'VIX', 'RSP', 'HYG', 'TLT', 'QQQ', 'XLP', 'IEI']}).dropna()
clamp = lambda s: s.clip(0, 100)
ch = lambda s, n=13: (s / s.shift(n) - 1) * 100
H1 = ('2021-12-05', '2024-05-31'); START, END = '2021-12-05', '2026-12-04'
h1 = lambda s: s[(s.index >= H1[0]) & (s.index <= H1[1])]

def lin(x, centre=0.0, sign=1):
    k = 50 / h1((x - centre).abs()).quantile(0.95)
    return clamp(50 + sign * k * (x - centre)), k

d = df.spy.diff(); g = d.where(d > 0, 0).rolling(14).mean(); l = (-d.where(d < 0, 0)).rolling(14).mean()
rsi = 100 - 100 / (1 + g / l)
ma50, ma200 = df.spy.rolling(50).mean(), df.spy.rolling(200).mean()
ma = pd.Series(np.where((df.spy > ma50) & (df.spy > ma200), 75, np.where(df.spy > ma50, 60, np.where(df.spy > ma200, 40, 25))), index=df.index)
mom = clamp(rsi * 0.7 + ma * 0.3)

S0 = pd.DataFrame({'price': clamp(50 + ch(df.spy) * 8), 'vix': clamp(90 - (df.vix - 10) * 3.2), 'momentum': mom,
                   'participation': clamp(50 + (ch(df.rsp) - ch(df.spy)) * 10), 'junk': clamp(50 + (ch(df.hyg) - ch(df.tlt)) * 10),
                   'safe_haven': clamp(50 - ch(df.tlt) * 8), 'sector': clamp(50 + (ch(df.qqq) - ch(df.xlp)) * 3)})
W0 = {'price': .20, 'vix': .20, 'momentum': .15, 'participation': .15, 'junk': .10, 'safe_haven': .10, 'sector': .10}
cands = {'S0 actuel': (S0, W0)}
w1 = {'price': .20, 'vix': .20, 'momentum': .15, 'sector': .10}; s1 = sum(w1.values())
cands['S1 sans les miroirs'] = (S0, {k: v / s1 for k, v in w1.items()})

p2, kp = lin(ch(df.spy))
vrel = df.vix / df.vix.rolling(50).mean() - 1
v2, kv = lin(vrel, 0, -1)
sh2, ks = lin(ch(df.spy) - ch(df.tlt))
j2, kj = lin(ch(df.hyg) - ch(df.iei))
se2, kse = lin(ch(df.qqq) - ch(df.xlp))
vmed = h1(df.vix).median()
v3, kv3 = lin(df.vix, vmed, -1)
W2 = {'price': .20, 'vix': .25, 'momentum': .10, 'safe_haven': .15, 'junk': .15, 'sector': .15}
S2 = pd.DataFrame({'price': p2, 'vix': v2, 'momentum': mom, 'safe_haven': sh2, 'junk': j2, 'sector': se2})
S3 = S2.assign(vix=v3)
cands['S2 corrigés, VIX relatif'] = (S2, W2)
cands['S3 corrigés, VIX recentré'] = (S3, W2)
print(f'calibration (first half only): price x{kp:.1f} (was x8) · VIX vs 50-day avg x{kv:.1f} · VIX recentred on {vmed:.1f} x{kv3:.2f} (was 90-(VIX-10)x3.2) · '
      f'stocks vs bonds x{ks:.1f} · HYG vs IEI x{kj:.1f} · QQQ vs XLP x{kse:.1f} (was x3)')

ex = json.load(open(f'{REPO}/calibration/episodes.json'))['assets']['stocks']
r30 = (df.spy / df.spy.shift(21) - 1) * 100
held_keys = {f'{e["end"]} {e["what"]}' for e in ex['episodes'] if e['held']}
results = {}
for name, (C, W) in cands.items():
    s = (C[list(W)].dropna() @ pd.Series(W)).round(1)
    s = s[(s.index >= START) & (s.index <= END)]
    rows = [{'date': x.strftime('%Y-%m-%d'), 'score': float(v), 'price': float(df.spy[x])} for x, v in s.items()]
    gr = bench.grade('stocks', ex, rows, False, False)
    work = {k: v for k, v in gr['episodes'].items() if k not in held_keys}
    held = {k: v for k, v in gr['episodes'].items() if k in held_keys}
    results[name] = (gr, work, held)
    yrs = (s.index[-1] - s.index[0]).days / 365.25
    th = next((t for t in range(8, 40) if bench.alerts(rows, t) / yrs <= 8.5), None)
    print(f'\n=== {name}  (min {s.min():.1f}, max {s.max():.1f}, mean {s.mean():.1f})')
    print(f'  working episodes ({len(work)}): reached {sum(v[0] for v in work.values())} · at the worst moment {sum(v[1] for v in work.values())}')
    print(f'  proportion falls {gr["prop_falls"]:+.2f} / rises {gr["prop_rises"]:+.2f} · calm days in extreme {gr["calm_extreme"]:.1%} · '
          f'extremes {gr["extreme_time"]:.0%} of the time · zone changes/yr {gr["zone_changes_per_year"]:.0f} · alerts/yr {gr["alerts_per_year"]:.1f}')
    print('  time per zone: ' + ' · '.join(f'{z} {p:.0%}' for z, p in zip(bench.ZNAME, gr['zones'])))
    print(f'  alert threshold for today\'s ~8 alerts a year (today 8 points): {th} · daily noise {s.diff().std():.2f} · corr SPY 30d {s.corr(r30.reindex(s.index)):+.2f}')
    if not name.startswith('S0'):
        w0 = results['S0 actuel'][1]
        broke = [k for k in work if (w0[k][0] and not work[k][0]) or (w0[k][1] and not work[k][1])]
        fixed = [k for k in work if (not w0[k][0] and work[k][0]) or (not w0[k][1] and work[k][1])]
        print(f'  vs S0 on working episodes: fixed {len(fixed)} · BROKEN {len(broke)}' + ''.join(f'\n     ✗ {b}' for b in broke))

if '--open-held' in sys.argv:
    print('\n=== HELD-BACK EPISODES (opened at the end)')
    for name, (gr, work, held) in results.items():
        print(f'  {name:28} reached {sum(v[0] for v in held.values())}/{len(held)} · at the worst moment {sum(v[1] for v in held.values())}/{len(held)}')
