"""Crypto volume defect (alert of 11 Dec 2026): candidate fixes graded on the frozen bench.

Rules fixed BEFORE looking at any result:
  - reference = production formula (K0); no-harm rule against K0: no working or
    held-back episode that K0 passes may fail;
  - V1 (dominance fix) is in every candidate, since it is the formula in shadow;
  - W1 volume removed: the other weights scaled up in proportion (/0.85);
  - W2 volume kept, direction made progressive: instead of +1/-1 (price above or
    below 6 days ago), dir = 6-day change / X clipped to [-1, 1], X calibrated on
    the FIRST HALF only (Dec 2021 - May 2024) so that |dir| = 1 on 5 % of those
    days; the low-volume branch (ratio < 1) is unchanged;
  - extra checks: days where volume alone moves the index >= 4 pts, alerts where
    the index moves against bitcoin that day, the three known cases;
  - held-back episodes opened only with --open-held.
"""
import importlib.util, json, sys
import numpy as np, pandas as pd
D = sys.argv[1]
REPO = '/Users/admin/gold-fear-greed-index'
spec = importlib.util.spec_from_file_location('bench', f'{REPO}/calibration/bench.py')
bench = importlib.util.module_from_spec(spec); spec.loader.exec_module(bench)
def rd(t):
    x = pd.read_csv(f'{D}/{t}.csv', index_col=0); x.index = pd.to_datetime([s[:10] for s in x.index]); return x
b, e = rd('BTC-USD'), rd('ETH-USD')
df = pd.DataFrame({'c': b.Close, 'v': b.Volume, 'e': e.Close}).dropna()
df = df[df.index <= '2026-12-10']
c, v = df.c, df.v
H1 = ('2021-12-05', '2024-05-31'); START, END = '2021-12-05', '2026-12-10'
h1 = lambda s: s[(s.index >= H1[0]) & (s.index <= H1[1])]
ctx = (50 + ((c / c.shift(29) - 1) * 100 * 1.7).clip(-50, 50)).clip(0, 100)
d = c.diff(); g = d.where(d > 0, 0).rolling(14).mean(); l = (-d.where(d < 0, 0)).rolling(14).mean()
rsi = (100 - 100 / (1 + g / l)).clip(0, 100)
ma50, ma200 = c.rolling(50).mean(), c.rolling(200).mean()
mom = (0.6 * rsi + 0.4 * pd.Series(np.where(c > ma200, np.where(c > ma50, 80, 60), np.where(c > ma50, 40, 20)), index=c.index)).clip(0, 100)
br = (c / c.shift(13) - 1) * 100; er = (df.e / df.e.shift(13) - 1) * 100
dom = (50 - (br - er) * 3).clip(0, 100)
dom1 = pd.Series(np.where((dom > 50) & (er <= 0), 50, dom), index=c.index)
ratio = v.rolling(7).mean() / v.rolling(30).mean()
chg6 = (c / c.shift(6) - 1) * 100
pdir = pd.Series(np.where(c > c.shift(6), 1, -1), index=c.index)
X = h1(chg6.abs()).quantile(0.95)
pdir2 = (chg6 / X).clip(-1, 1)
volf = lambda dr: pd.Series(np.where(ratio >= 1, 50 + (ratio - 1) * 50 * dr, 50 - (1 - ratio) * 30), index=c.index).clip(0, 100)
vol, vol2 = volf(pdir), volf(pdir2)
sd = c.pct_change().rolling(14).std() * np.sqrt(365) * 100
vola = (100 - (sd - 25) / 55 * 100).clip(0, 100)
print(f'calibration (first half only): X = {X:.1f} % (a 6-day move of {X:.1f} % or more counts as a full direction)')
C = pd.DataFrame({'context': ctx, 'momentum': mom, 'dominance': dom, 'dominance_v1': dom1, 'volume': vol, 'volume_prog': vol2, 'volatility': vola})
W0 = {'context': .30, 'momentum': .20, 'dominance': .20, 'volume': .15, 'volatility': .15}
cands = {'K0 actuel': W0,
         'V1 (fantôme actuel)': {**{k: w for k, w in W0.items() if k != 'dominance'}, 'dominance_v1': .20},
         'W1 V1 + volume retiré': {k: w / .85 for k, w in {'context': .30, 'momentum': .20, 'dominance_v1': .20, 'volatility': .15}.items()},
         'W2 V1 + sens du volume progressif': {'context': .30, 'momentum': .20, 'dominance_v1': .20, 'volume_prog': .15, 'volatility': .15}}
ex = json.load(open(f'{REPO}/calibration/episodes.json'))['assets']['crypto']
held_keys = {f'{x["end"]} {x["what"]}' for x in ex['episodes'] if x['held']}
px1 = c.pct_change() * 100
res = {}
for name, W in cands.items():
    CC = C[list(W)].dropna()
    s = (CC @ pd.Series(W)).round(1); s = s[(s.index >= START) & (s.index <= END)]
    rows = [{'date': x.strftime('%Y-%m-%d'), 'score': float(val), 'price': float(c[x])} for x, val in s.items()]
    gr = bench.grade('crypto', ex, rows, False, False)
    work = {k: x for k, x in gr['episodes'].items() if k not in held_keys}
    held = {k: x for k, x in gr['episodes'].items() if k in held_keys}
    res[name] = (work, held)
    z = pd.Series([bench.zone(x) for x in s], index=s.index); dS = s.diff()
    al = (z != z.shift(1)) & (z != 2) & (dS.abs() >= 8)
    vk = [k for k in W if k.startswith('volume')]
    vpart = (CC[vk[0]].diff() * W[vk[0]]).reindex(s.index) if vk else pd.Series(0.0, index=s.index)
    yrs = (s.index[-1] - s.index[0]).days / 365.25
    print(f'\n=== {name}')
    print(f'  working episodes ({len(work)}): reached {sum(x[0] for x in work.values())} · at the worst moment {sum(x[1] for x in work.values())}')
    print(f'  proportion falls {gr["prop_falls"]:+.2f} / rises {gr["prop_rises"]:+.2f} · calm days in extreme {gr["calm_extreme"]:.1%} · zone changes/yr {gr["zone_changes_per_year"]:.0f} · alerts/yr {al.sum()/yrs:.1f} ({al.sum()})')
    print(f'  daily noise {dS.std():.2f} · days where volume alone moves the index >= 4 pts: {(vpart.abs() >= 4).sum()} · alerts against bitcoin that day: {(al & (np.sign(dS) != np.sign(px1.reindex(s.index)))).sum()}')
    print('  known cases: ' + ' · '.join(f'{a}->{bb}: {s[a]:.1f}->{s[bb]:.1f} ({s[bb]-s[a]:+.1f}{" ALERT" if al[bb] else ""})' for a, bb in (('2022-05-14', '2022-05-15'), ('2025-01-23', '2025-01-24'), ('2026-12-09', '2026-12-10'))))
    if name != 'K0 actuel':
        w0 = res['K0 actuel'][0]
        broke = [k for k in work if (w0[k][0] and not work[k][0]) or (w0[k][1] and not work[k][1])]
        fixed = [k for k in work if (not w0[k][0] and work[k][0]) or (not w0[k][1] and work[k][1])]
        print(f'  vs K0, working episodes: fixed {len(fixed)} · BROKEN {len(broke)}' + ''.join(f'\n     ✗ {x}' for x in broke) + ''.join(f'\n     ✓ {x}' for x in fixed))
    if name == 'W2 V1 + sens du volume progressif':
        print(f'  volume component: std {C.volume.std():.1f} -> {C.volume_prog.std():.1f} · |daily change| median {C.volume.diff().abs().median():.1f} -> {C.volume_prog.diff().abs().median():.1f}, 99th pct {C.volume.diff().abs().quantile(.99):.1f} -> {C.volume_prog.diff().abs().quantile(.99):.1f}')
if '--open-held' in sys.argv:
    print('\n=== HELD-BACK EPISODES (opened at the end)')
    h0 = res['K0 actuel'][1]
    for name, (work, held) in res.items():
        broke = [k for k in held if (h0[k][0] and not held[k][0]) or (h0[k][1] and not held[k][1])]
        print(f'  {name:36} reached {sum(x[0] for x in held.values())}/{len(held)} · at the worst moment {sum(x[1] for x in held.values())}/{len(held)} · broken {len(broke)}' + ''.join(f'\n     ✗ {x}' for x in broke))

if '--list' in sys.argv:
    for name in ('W1 V1 + volume retiré', 'W2 V1 + sens du volume progressif'):
        W = cands[name]; CC = C[list(W)].dropna(); s = (CC @ pd.Series(W)).round(1); s = s[(s.index >= START) & (s.index <= END)]
        z = pd.Series([bench.zone(x) for x in s], index=s.index); dS = s.diff()
        al = (z != z.shift(1)) & (z != 2) & (dS.abs() >= 8)
        opp = al & (np.sign(dS) != np.sign(px1.reindex(s.index)))
        print(f'\n{name}: alerts against bitcoin: ' + ' · '.join(f'{x.date()} {dS[x]:+.1f} BTC {px1[x]:+.1f}%' for x in s.index[opp]))
        k0 = (C[list(W0)].dropna() @ pd.Series(W0)).round(1); k0 = k0[(k0.index >= START) & (k0.index <= END)]
        z0 = pd.Series([bench.zone(x) for x in k0], index=k0.index); a0 = (z0 != z0.shift(1)) & (z0 != 2) & (k0.diff().abs() >= 8)
        print(f'  alerts not in K0: ' + ' · '.join(f'{x.date()} {s.shift(1)[x]:.1f}->{s[x]:.1f} BTC {px1[x]:+.1f}%' for x in s.index[al & ~a0.reindex(s.index, fill_value=False)]))
        print(f'  K0 alerts dropped: ' + ' · '.join(f'{x.date()}' for x in k0.index[a0 & ~al.reindex(k0.index, fill_value=False)]))
