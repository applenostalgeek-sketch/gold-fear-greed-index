"""Test of the crypto 'volume' component over 5 years. Read-only on the repo.
Multipliers are calibrated on the first half (Dec 2021 - May 2024) only and
judged on the second half (Jun 2024 - Dec 2026)."""
import json, sys
from datetime import datetime
import numpy as np, pandas as pd

S = sys.argv[1]
REPO = '/Users/admin/gold-fear-greed-index'
b = pd.read_csv(f'{S}/BTC-USD.csv', index_col=0, parse_dates=True)
e = pd.read_csv(f'{S}/ETH-USD.csv', index_col=0, parse_dates=True)
df = pd.DataFrame({'b': b.Close, 'v': b.Volume, 'e': e.Close}).dropna()
df = df[df.index < '2026-12-04']          # drop today's unfinished day
c, v = df.b, df.v

ctx = (50 + ((c / c.shift(29) - 1) * 100 * 1.7).clip(-50, 50)).clip(0, 100)
d = c.diff(); g = d.where(d > 0, 0).rolling(14).mean(); l = (-d.where(d < 0, 0)).rolling(14).mean()
rsi = (100 - 100 / (1 + g / l)).clip(0, 100)
ma50, ma200 = c.rolling(50).mean(), c.rolling(200).mean()
mom = (0.6 * rsi + 0.4 * np.where(c > ma200, np.where(c > ma50, 80, 60), np.where(c > ma50, 40, 20))).clip(0, 100)
rel = (c / c.shift(13) - 1) * 100 - (df.e / df.e.shift(13) - 1) * 100
dom = (50 - rel * 3).clip(0, 100)
sd = c.pct_change().rolling(14).std() * np.sqrt(365) * 100
vola = (100 - (sd - 25) / 55 * 100).clip(0, 100)

H1 = ('2021-12-05', '2024-05-31'); H2 = ('2024-06-01', '2026-12-03'); ALL = ('2021-12-05', '2026-12-03')
cut = lambda s, p: s[(s.index >= p[0]) & (s.index <= p[1])]

def volume(win, k_up, k_low=30):
    """Same shape as the live formula; only the window and the multiplier change."""
    ratio = v.rolling(win).mean() / v.rolling(30).mean()
    pdir = np.where(c > c.shift(win - 1), 1, -1)
    s = np.where(ratio >= 1, 50 + (ratio - 1) * k_up * pdir, 50 - (1 - ratio) * k_low)
    return pd.Series(s, index=c.index).clip(0, 100), ratio

def calibrated_k(win):
    """Multiplier so that the high-volume side saturates on 5 % of the days of the FIRST half only."""
    _, ratio = volume(win, 50)
    r95 = cut(ratio, H1).quantile(0.95)
    return 50 / (r95 - 1), r95

variants = {'actuel (7 j, x50)': (7, 50)}
for w in (7, 3):
    k, r95 = calibrated_k(w)
    variants[f'{w} j, x{k:.0f} (calibré 1re moitié)'] = (w, k)
    print(f'calibration {w} j: 95e centile du ratio en 1re moitié = {r95:.2f} -> multiplicateur x{k:.0f}')

def zone(s):
    s = round(s)
    return 'Extreme Fear' if s <= 25 else 'Fear' if s <= 45 else 'Neutral' if s <= 55 else 'Greed' if s <= 75 else 'Extreme Greed'

def sharp(idx):
    it = list(idx.items()); out = []
    for (d0, s0), (d1, s1) in zip(it, it[1:]):
        if zone(s0) != zone(s1) and zone(s1) != 'Neutral' and abs(s1 - s0) >= 8:
            out.append((d1.strftime('%Y-%m-%d'), s0, s1))
    return out

fng = {datetime.utcfromtimestamp(int(x['timestamp'])).date(): int(x['value']) for x in json.load(open(f'{S}/fng.json'))['data']}
ret1 = c.pct_change() * 100
ret30 = (c / c.shift(29) - 1) * 100

res = {}
for name, (w, k) in variants.items():
    vol, ratio = volume(w, k)
    idx = (0.3 * ctx + 0.2 * mom + 0.2 * dom + 0.15 * vol + 0.15 * vola).round(1)
    res[name] = (vol, idx)

base_idx = res['actuel (7 j, x50)'][1]
sh_base = {p: sharp(cut(base_idx, p)) for p in (ALL, H2)}
for name, (vol, idx) in res.items():
    print(f'\n========== {name}')
    for lab, p in (('1re moitié (calibration)', H1), ('2e moitié (JUGE)', H2), ('5 ans', ALL)):
        vm, im = cut(vol, p), cut(idx, p)
        others = pd.DataFrame({'ctx': ctx, 'mom': mom, 'dom': dom, 'vola': vola})
        X = np.column_stack([cut(others[k], p) for k in others] + [np.ones(len(vm))]); y = vm.values
        m = ~np.isnan(X).any(1) & ~np.isnan(y)
        coef, *_ = np.linalg.lstsq(X[m], y[m], rcond=None); r = y[m] - X[m] @ coef
        crash = cut(ret1, p)[cut(ret1, p) <= -7]; rally = cut(ret1, p)[cut(ret1, p) >= 7]
        cch = im.diff().reindex(crash.index); rch = im.diff().reindex(rally.index)
        f = pd.Series([fng.get(x.date()) for x in im.index], index=im.index, dtype=float)
        print(f'  {lab}')
        print(f'    T1 bouge ?  écart-type {vm.std():.1f} | extrêmes (<=20 ou >=80) {((vm <= 20) | (vm >= 80)).mean():.1%} | saturé (0 ou 100) {((vm <= 0) | (vm >= 100)).mean():.1%}')
        print(f'    T2 lien     corr ~ BTC 30 j {vm.corr(cut(ret30, p)):+.2f} | variation du jour ~ BTC du jour {vm.diff().corr(cut(ret1, p)):+.2f}')
        print(f'    T3 info propre {r.var() / y[m].var():.0%}')
        print(f'    indice: écart moyen vs actuel {(im - cut(base_idx, p)).abs().mean():.2f} | zone différente {np.mean([zone(a) != zone(b2) for a, b2 in zip(im, cut(base_idx, p))]):.1%} | Extreme Fear {(im.round() <= 25).mean():.1%} | Extreme Greed {(im.round() > 75).mean():.1%}')
        print(f'    jours BTC <= -7 % ({len(crash)}): indice {cch.mean():+.1f} en moyenne, mauvais sens {(cch > 0).sum()} | jours >= +7 % ({len(rally)}): {rch.mean():+.1f}, mauvais sens {(rch < 0).sum()}')
        print(f'    alternative.me: corr niveaux {im.corr(f):.3f}')
    for p, lab in ((ALL, '5 ans'),):
        sh = sharp(cut(idx, p)); a0 = {x[0] for x in sh_base[p]}; a1 = {x[0] for x in sh}
        print(f'  alertes mouvement fort {lab}: {len(sh)} (actuel {len(a0)})')
        if name.startswith('actuel'): continue
        for dd in sorted(a1 - a0):
            s0, s1 = [x for x in sh if x[0] == dd][0][1:]
            print(f'    + {dd}  {s0:.1f}→{s1:.1f} ({zone(s1)})  BTC du jour {ret1[pd.Timestamp(dd)]:+.1f} %')
        for dd in sorted(a0 - a1):
            s0, s1 = [x for x in sh_base[p] if x[0] == dd][0][1:]
            print(f'    − {dd}  {s0:.1f}→{s1:.1f} ({zone(s1)})  BTC du jour {ret1[pd.Timestamp(dd)]:+.1f} %')
    for dd in ('2026-12-02', '2026-12-03'):
        t = pd.Timestamp(dd)
        print(f'  {dd}: volume {vol[t]:.1f} | indice {idx[t]:.1f} ({zone(idx[t])})')
