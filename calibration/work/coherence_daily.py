"""Day-to-day coherence: on the days the market really moves, does the index move with it?

Rules fixed BEFORE looking at any result (11 Dec 2026):
  - price per index: SPY (stocks), TLT (bonds), BTC (crypto); same-day closes, 2021-12-05 -> 2026-12-10;
  - big day = the asset's daily move is in the top 10 % (absolute) of those five years;
  - contradiction = the index moves the OTHER way by at least 1 point; strong = at least 3 points;
  - also: correlation of daily index change with daily price change (all days), and
    alerts sent against the price that day (zone change not to Neutral, |change| >= threshold,
    current threshold and the one proposed for the candidate);
  - formulas exactly as in calibration/work/*_candidates.py and crypto_volume_fix.py (K0 = production);
  - nothing is tuned here: this is a measurement, not a calibration.
"""
import sys, numpy as np, pandas as pd
D = sys.argv[1]; START, END = '2021-12-05', '2026-12-10'
def rd(n):
    x = pd.read_csv(f'{D}/{n}.csv', index_col=0); x.index = pd.to_datetime([str(s)[:10] for s in x.index])
    return pd.to_numeric(x.iloc[:, 0], errors='coerce')
clamp = lambda s: s.clip(0, 100)
H1 = ('2021-12-05', '2024-05-31'); h1 = lambda s: s[(s.index >= H1[0]) & (s.index <= H1[1])]
def lin(x, centre=0.0, sign=1):
    k = 50 / h1((x - centre).abs()).quantile(0.95); return clamp(50 + sign * k * (x - centre))
out = {}

# ---- stocks (stocks_candidates.py) ----
df = pd.DataFrame({n.lower(): rd(n) for n in ['SPY', 'VIX', 'RSP', 'HYG', 'TLT', 'QQQ', 'XLP', 'IEI']}).dropna()
df = df[df.index <= END]
ch = lambda s, n=13: (s / s.shift(n) - 1) * 100
d = df.spy.diff(); g = d.where(d > 0, 0).rolling(14).mean(); l = (-d.where(d < 0, 0)).rolling(14).mean()
rsi = 100 - 100 / (1 + g / l)
ma50, ma200 = df.spy.rolling(50).mean(), df.spy.rolling(200).mean()
ma = pd.Series(np.where((df.spy > ma50) & (df.spy > ma200), 75, np.where(df.spy > ma50, 60, np.where(df.spy > ma200, 40, 25))), index=df.index)
mom = clamp(rsi * 0.7 + ma * 0.3)
S0 = pd.DataFrame({'price': clamp(50 + ch(df.spy) * 8), 'vix': clamp(90 - (df.vix - 10) * 3.2), 'momentum': mom,
                   'participation': clamp(50 + (ch(df.rsp) - ch(df.spy)) * 10), 'junk': clamp(50 + (ch(df.hyg) - ch(df.tlt)) * 10),
                   'safe_haven': clamp(50 - ch(df.tlt) * 8), 'sector': clamp(50 + (ch(df.qqq) - ch(df.xlp)) * 3)})
W0 = {'price': .20, 'vix': .20, 'momentum': .15, 'participation': .15, 'junk': .10, 'safe_haven': .10, 'sector': .10}
S3 = pd.DataFrame({'price': lin(ch(df.spy)), 'vix': lin(df.vix, h1(df.vix).median(), -1), 'momentum': mom,
                   'safe_haven': lin(ch(df.spy) - ch(df.tlt)), 'junk': lin(ch(df.hyg) - ch(df.iei)), 'sector': lin(ch(df.qqq) - ch(df.xlp))})
W3 = {'price': .20, 'vix': .25, 'momentum': .10, 'safe_haven': .15, 'junk': .15, 'sector': .15}
out['stocks'] = (df.spy, {'actuel': ((S0[list(W0)].dropna() @ pd.Series(W0)), 8, 8), 'S3': ((S3.dropna() @ pd.Series(W3)), 8, 14)}, {'S3': (S3, W3), 'actuel': (S0, W0)})

# ---- bonds (bonds_candidates.py) ----
tlt, hyg, lqd, spy = (rd(n) for n in ['TLT', 'HYG', 'LQD', 'SPY']); tlt = tlt[tlt.index <= END]; idx = tlt.index
dgs10, dgs2, dfii = (rd(n).reindex(idx, method='ffill') for n in ['DGS10', 'DGS2', 'DFII10'])
spy = spy.reindex(idx); hyg = hyg.reindex(idx); lqd = lqd.reindex(idx)
tlt14 = (tlt / tlt.shift(15) - 1) * 100; spy14 = (spy / spy.shift(15) - 1) * 100
cred = ((hyg / hyg.shift(15) - 1) - (lqd / lqd.shift(15) - 1)) * 100; curve = dgs10 - dgs2
volx = 1 - tlt.pct_change().rolling(5).std() / tlt.pct_change().rolling(30).std(); rel = tlt14 - spy14
C0 = pd.DataFrame({'duration': clamp(50 + tlt14 * 12), 'credit': clamp(50 + cred * 20), 'curve': clamp(50 + curve * 30),
                   'real': clamp(50 - (dfii - 1.5) * 20), 'vol': clamp(50 + volx * 60), 'eq': clamp(50 + rel * 8)})
WC0 = {'duration': .30, 'credit': .20, 'curve': .20, 'real': .15, 'vol': .10, 'eq': .05}
C2 = pd.DataFrame({'duration': lin(tlt14), 'real': lin(-dfii, -h1(dfii).median()), 'eq': lin(rel), 'vol': lin(volx)})
WC2 = {'duration': .40, 'real': .20, 'eq': .20, 'vol': .20}
out['bonds'] = (tlt, {'actuel': ((C0.dropna() @ pd.Series(WC0)), 7, 7), 'C2': ((C2.dropna() @ pd.Series(WC2)), 7, 14)}, {'C2': (C2, WC2), 'actuel': (C0, WC0)})

# ---- crypto (crypto_volume_fix.py) ----
def rdc(n):
    x = pd.read_csv(f'{D}/{n}.csv', index_col=0); x.index = pd.to_datetime([str(s)[:10] for s in x.index]); return x
b, e = rdc('BTC-USD'), rdc('ETH-USD')
cf = pd.DataFrame({'c': b.Close, 'v': b.Volume, 'e': e.Close}).dropna(); cf = cf[cf.index <= END]; c, v = cf.c, cf.v
ctx = clamp(50 + ((c / c.shift(29) - 1) * 100 * 1.7).clip(-50, 50))
dd = c.diff(); gg = dd.where(dd > 0, 0).rolling(14).mean(); ll = (-dd.where(dd < 0, 0)).rolling(14).mean()
rsic = clamp(100 - 100 / (1 + gg / ll))
m50, m200 = c.rolling(50).mean(), c.rolling(200).mean()
momc = clamp(0.6 * rsic + 0.4 * pd.Series(np.where(c > m200, np.where(c > m50, 80, 60), np.where(c > m50, 40, 20)), index=c.index))
br = (c / c.shift(13) - 1) * 100; er = (cf.e / cf.e.shift(13) - 1) * 100
dom = clamp(50 - (br - er) * 3); dom1 = pd.Series(np.where((dom > 50) & (er <= 0), 50, dom), index=c.index)
ratio = v.rolling(7).mean() / v.rolling(30).mean(); chg6 = (c / c.shift(6) - 1) * 100
volf = lambda dr: clamp(pd.Series(np.where(ratio >= 1, 50 + (ratio - 1) * 50 * dr, 50 - (1 - ratio) * 30), index=c.index))
vol0, vol2 = volf(np.where(c > c.shift(6), 1, -1)), volf((chg6 / 15.9).clip(-1, 1))
sd = c.pct_change().rolling(14).std() * np.sqrt(365) * 100; vola = clamp(100 - (sd - 25) / 55 * 100)
K = pd.DataFrame({'context': ctx, 'momentum': momc, 'dominance': dom, 'volume': vol0, 'volatility': vola}).dropna()
WK = {'context': .30, 'momentum': .20, 'dominance': .20, 'volume': .15, 'volatility': .15}
KV1 = K.assign(dominance=dom1.reindex(K.index)); KW2 = KV1.assign(volume=vol2.reindex(K.index))
out['crypto'] = (c, {'actuel': (K @ pd.Series(WK), 8, 8), 'V1': (KV1 @ pd.Series(WK), 8, 8), 'V1+W2': (KW2 @ pd.Series(WK), 8, 8)}, {'V1+W2': (KW2, WK), 'actuel': (K, WK)})

zone = lambda s: pd.cut(s.round(), [-1, 25, 45, 55, 75, 101], labels=False)
for a, (px, forms, comps) in out.items():
    r = px.pct_change() * 100; r = r[(r.index >= START) & (r.index <= END)]
    cut = r.abs().quantile(0.90); big = r.abs() >= cut
    print(f'\n=== {a}: {len(r)} days · big day = |move| >= {cut:.2f} % ({big.sum()} days)')
    for name, (s, th, th2) in forms.items():
        s = s.round(1); s = s[(s.index >= START) & (s.index <= END)]; dS = s.diff().reindex(r.index)
        opp = (np.sign(dS) == -np.sign(r)) & (r != 0)
        c1, c3 = (big & opp & (dS.abs() >= 1)), (big & opp & (dS.abs() >= 3))
        z = pd.Series(zone(s), index=s.index).reindex(r.index); zc = (z != z.shift(1)) & (z != 2)
        al = lambda t: zc & (dS.abs() >= t)
        print(f'  {name:7} big days against the market: {c1.sum():3} ({c1.sum()/big.sum():5.1%}) · strongly (>= 3 pts): {c3.sum():3} ({c3.sum()/big.sum():5.1%})'
              f' · corr daily change {dS.corr(r):+.2f} · alerts against the price: {(al(th) & opp).sum()}/{al(th).sum()} (threshold {th})'
              + (f', {(al(th2) & opp).sum()}/{al(th2).sum()} (threshold {th2})' if th2 != th else ''))
    for name, (C, W) in comps.items():
        dc = (C.diff() * pd.Series(W)).reindex(r.index)
        bad = big & (np.sign(dc.sum(axis=1)) == -np.sign(r))
        print(f'    {name}: on big days against the market, points pushed the wrong way by component (total): ' +
              ' · '.join(f'{k} {(-np.sign(r[bad]) * dc[k][bad]).clip(lower=0).sum():.0f}' for k in W))
    if '--recent' in sys.argv:
        print(pd.DataFrame({k: f[0].round(1) for k, f in forms.items()} | {'price': px.round(2)}).tail(5))
