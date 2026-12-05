"""Test of the crypto 'dominance' fix over 5 years. Read-only on the repo."""
import json, sys
from datetime import date, datetime
import numpy as np, pandas as pd

S = sys.argv[1]
REPO = '/Users/admin/gold-fear-greed-index'
b = pd.read_csv(f'{S}/BTC-USD.csv', index_col=0, parse_dates=True)
e = pd.read_csv(f'{S}/ETH-USD.csv', index_col=0, parse_dates=True)
df = pd.DataFrame({'b': b.Close, 'v': b.Volume, 'e': e.Close}).dropna()
# drop today's incomplete candle (same-day close convention of the 5y file)
df = df[df.index < '2026-12-04']
c, v = df.b, df.v

# --- components, vectorised, same formulas as crypto_fear_greed.py
ctx = (50 + ((c / c.shift(29) - 1) * 100 * 1.7).clip(-50, 50)).clip(0, 100)
d = c.diff(); g = d.where(d > 0, 0).rolling(14).mean(); l = (-d.where(d < 0, 0)).rolling(14).mean()
rsi = (100 - 100 / (1 + g / l)).clip(0, 100)
ma50, ma200 = c.rolling(50).mean(), c.rolling(200).mean()
ma = np.where(c > ma200, np.where(c > ma50, 80, 60), np.where(c > ma50, 40, 20))
mom = (0.6 * rsi + 0.4 * ma).clip(0, 100)
br = (c / c.shift(13) - 1) * 100
er = (df.e / df.e.shift(13) - 1) * 100
rel = br - er
ratio = v.rolling(7).mean() / v.rolling(30).mean()
pdir = np.where(c > c.shift(6), 1, -1)
volu = pd.Series(np.where(ratio >= 1, 50 + (ratio - 1) * 50 * pdir, 50 - (1 - ratio) * 30), index=c.index).clip(0, 100)
sd = c.pct_change().rolling(14).std() * np.sqrt(365) * 100
vola = (100 - (sd - 25) / 55 * 100).clip(0, 100)

dom0 = (50 - rel * 3).clip(0, 100)
V = {
    'actuel': dom0,
    # proposal: alts doing better counts as greed only if alts actually rose
    'V1 avidité si ETH monte': pd.Series(np.where((dom0 > 50) & (er <= 0), 50, dom0), index=c.index),
    # symmetric: and BTC doing better counts as fear only if alts actually fell
    'V2 symétrique': pd.Series(np.where((dom0 > 50) & (er <= 0), 50, np.where((dom0 < 50) & (er >= 0), 50, dom0)), index=c.index),
    # variant: greed side only if BTC itself rose
    'V3 avidité si BTC monte': pd.Series(np.where((dom0 > 50) & (br <= 0), 50, dom0), index=c.index),
}
others = pd.DataFrame({'ctx': ctx, 'mom': mom, 'vol': volu, 'vola': vola})

def index_of(dom):
    return (0.3 * ctx + 0.2 * mom + 0.2 * dom + 0.15 * volu + 0.15 * vola).round(1)

start, end = '2021-12-05', '2026-12-03'
win = lambda s: s[(s.index >= start) & (s.index <= end)]

# --- fidelity check against the published 5-year file
pub = {r['date']: r['score'] for r in json.load(open(f'{REPO}/data/history-5y-crypto.json'))['history']}
rec = win(index_of(dom0))
common = [dd for dd in rec.index if dd.strftime('%Y-%m-%d') in pub]
diff = np.array([rec[dd] - pub[dd.strftime('%Y-%m-%d')] for dd in common])
print(f'FIDELITY  {len(common)} days, mean |diff| {np.abs(diff).mean():.2f}, within 1 pt {np.mean(np.abs(diff) <= 1):.0%}, max {np.abs(diff).max():.1f}')

def zone(s):
    s = round(s)
    return 'Extreme Fear' if s <= 25 else 'Fear' if s <= 45 else 'Neutral' if s <= 55 else 'Greed' if s <= 75 else 'Extreme Greed'

def sharp(idx):
    out = []
    for (d0, s0), (d1, s1) in zip(idx.items(), list(idx.items())[1:]):
        if zone(s0) != zone(s1) and zone(s1) != 'Neutral' and abs(s1 - s0) >= 8:
            out.append((d1.strftime('%Y-%m-%d'), s0, s1))
    return out

def records(idx):
    dates = [x.strftime('%Y-%m-%d') for x in idx.index]; vals = list(idx.values)
    dd = lambda s: datetime.strptime(s, '%Y-%m-%d')
    last = {True: None, False: None}; top = {True: 0, False: 0}; sent = []
    for i in range(len(dates)):
        r = None
        for low in (True, False):
            k = i - 1
            while k >= 0 and (vals[k] > vals[i] if low else vals[k] < vals[i]): k -= 1
            st = dates[k] if k >= 0 else dates[0]
            if (dd(dates[i]) - dd(st)).days >= 180: r = (low, dates[k] if k >= 0 else None); break
        if not r: continue
        low, since = r
        gap = None if since is None else (dd(dates[i]) - dd(since)).days
        t = 4 if gap is None or gap >= 5 * 365 - 30 else 3 if gap >= 3 * 365 else 2 if gap >= 365 else 1
        inep = last[low] is not None and (dd(dates[i]) - dd(last[low])).days <= 30
        if not inep: top[low] = 0
        if not inep or t > top[low]:
            top[low] = max(top[low], t); sent.append((dates[i], 'bas' if low else 'haut', vals[i]))
        last[low] = dates[i]
    return sent

fng = {datetime.utcfromtimestamp(int(x['timestamp'])).date(): int(x['value']) for x in json.load(open(f'{S}/fng.json'))['data']}
ret1 = c.pct_change() * 100
ret30 = (c / c.shift(29) - 1) * 100
halves = [('2021-12-05', '2024-06-03'), ('2024-06-04', '2026-11-30')]

base = win(index_of(dom0))
sh0 = sharp(base)
for name, dom in V.items():
    idx = win(index_of(dom)); dm = win(dom)
    print(f'\n========== {name}')
    # test 1: does it move
    print(f'T1 composant: écart-type {dm.std():.1f} | extrêmes (<=20 ou >=80) {((dm <= 20) | (dm >= 80)).mean():.1%} | collé à 50 {(dm.round(1) == 50).mean():.1%}')
    print(f'   indice: écart-type {idx.std():.1f} | Extreme Fear {(idx.round() <= 25).mean():.1%} | Extreme Greed {(idx.round() > 75).mean():.1%}')
    # test 2: relation with the asset
    print(f'T2 corrélation composant ~ BTC 14 j {dm.corr(win(br)):+.2f} | ~ BTC 30 j {dm.corr(win(ret30)):+.2f} | variation du jour ~ BTC du jour {dm.diff().corr(win(ret1)):+.2f}')
    # test 3: own information
    X = np.column_stack([win(others[k]) for k in others] + [np.ones(len(dm))]); y = dm.values
    m = ~np.isnan(X).any(1) & ~np.isnan(y)
    coef, *_ = np.linalg.lstsq(X[m], y[m], rcond=None); res = y[m] - X[m] @ coef
    print(f'T3 information propre (variance non expliquée par les 4 autres) {res.var() / y[m].var():.0%}')
    # index level
    dif = idx - base
    print(f'Indice vs actuel: écart moyen {dif.abs().mean():.2f} pt | jours modifiés {(dif.abs() > 0.05).mean():.1%} | zone différente {np.mean([zone(a) != zone(b) for a, b in zip(idx, base)]):.1%}')
    # crash days: does the index fall when BTC falls hard?
    for lo, hi, lab in [(-100, -7, 'jours BTC <= -7 %'), (7, 100, 'jours BTC >= +7 %')]:
        sel = win(ret1)[(win(ret1) > lo) & (win(ret1) <= hi)] if lo < 0 else win(ret1)[(win(ret1) >= lo)]
        ch = idx.diff().reindex(sel.index)
        wrong = (ch > 0).sum() if lo < 0 else (ch < 0).sum()
        print(f'   {lab} ({len(sel)}): variation moyenne de l\'indice {ch.mean():+.1f} | indice dans le mauvais sens {wrong}')
    # external benchmark: alternative.me
    for a, z in [(start, end)] + halves:
        s = idx[(idx.index >= a) & (idx.index <= z)]
        f = pd.Series([fng.get(x.date()) for x in s.index], index=s.index, dtype=float)
        print(f'   alternative.me {a[:7]}→{z[:7]}: corr niveaux {s.corr(f):.3f} | corr variations quotidiennes {s.diff().corr(f.diff()):.3f}')
    sh = sharp(idx); rc = records(idx)
    print(f'Alertes mouvement fort: {len(sh)} (actuel {len(sh0)}) | alertes record: {len(rc)}')
    if name != 'actuel':
        a0 = {x[0] for x in sh0}; a1 = {x[0] for x in sh}
        for dd_ in sorted(a1 - a0):
            s0, s1 = [x for x in sh if x[0] == dd_][0][1:]
            print(f'   + ajoutée  {dd_}  {s0:.1f}→{s1:.1f} ({zone(s1)})  BTC du jour {ret1[pd.Timestamp(dd_)]:+.1f} %')
        for dd_ in sorted(a0 - a1):
            s0, s1 = [x for x in sh0 if x[0] == dd_][0][1:]
            print(f'   − retirée  {dd_}  {s0:.1f}→{s1:.1f} ({zone(s1)})  BTC du jour {ret1[pd.Timestamp(dd_)]:+.1f} %')
        r0 = {x[:2] for x in records(base)}; r1 = {x[:2] for x in rc}
        print(f'   records ajoutés {sorted(r1 - r0)} | retirés {sorted(r0 - r1)}')
