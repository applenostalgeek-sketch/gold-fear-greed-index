"""How often does the crypto volume component's direction switch drive the index? 5 years, production formula, same-day closes."""
import sys, numpy as np, pandas as pd
D = sys.argv[1]
b = pd.read_csv(f'{D}/BTC-USD.csv', index_col=0, parse_dates=True); e = pd.read_csv(f'{D}/ETH-USD.csv', index_col=0, parse_dates=True)
b.index = b.index.tz_localize(None) if b.index.tz is None else b.index.tz_convert(None)
e.index = e.index.tz_localize(None) if e.index.tz is None else e.index.tz_convert(None)
b.index = pd.to_datetime([str(x)[:10] for x in b.index]); e.index = pd.to_datetime([str(x)[:10] for x in e.index])
df = pd.DataFrame({'c': b.Close, 'v': b.Volume, 'e': e.Close}).dropna()
df = df[df.index <= '2026-12-10']      # complete days only
c, v = df.c, df.v
ctx = (50 + ((c / c.shift(29) - 1) * 100 * 1.7).clip(-50, 50)).clip(0, 100)
d = c.diff(); g = d.where(d > 0, 0).rolling(14).mean(); l = (-d.where(d < 0, 0)).rolling(14).mean()
rsi = (100 - 100 / (1 + g / l)).clip(0, 100)
ma50, ma200 = c.rolling(50).mean(), c.rolling(200).mean()
mom = (0.6 * rsi + 0.4 * pd.Series(np.where(c > ma200, np.where(c > ma50, 80, 60), np.where(c > ma50, 40, 20)), index=c.index)).clip(0, 100)
br = (c / c.shift(13) - 1) * 100; er = (df.e / df.e.shift(13) - 1) * 100
dom = (50 - (br - er) * 3).clip(0, 100)
dom1 = pd.Series(np.where((dom > 50) & (er <= 0), 50, dom), index=c.index)
ratio = v.rolling(7).mean() / v.rolling(30).mean(); pdir = pd.Series(np.where(c > c.shift(6), 1, -1), index=c.index)
vol = pd.Series(np.where(ratio >= 1, 50 + (ratio - 1) * 50 * pdir, 50 - (1 - ratio) * 30), index=c.index).clip(0, 100)
sd = c.pct_change().rolling(14).std() * np.sqrt(365) * 100
vola = (100 - (sd - 25) / 55 * 100).clip(0, 100)
W = {'context': .3, 'momentum': .2, 'dominance': .2, 'volume': .15, 'volatility': .15}
C = pd.DataFrame({'context': ctx, 'momentum': mom, 'dominance': dom, 'volume': vol, 'volatility': vola})
C = C[(C.index >= '2021-12-05')].dropna()
S = (C @ pd.Series(W)).round(1)
C1 = C.assign(dominance=dom1.reindex(C.index)); S1 = (C1 @ pd.Series(W)).round(1)
zone = lambda s: pd.cut(s.round(), [-1, 25, 45, 55, 75, 101], labels=[0, 1, 2, 3, 4]).astype(int)
yrs = (C.index[-1] - C.index[0]).days / 365.25
dc = (C.diff() * pd.Series(W))          # contribution of each component to the daily change
flip = (pdir != pdir.shift(1)).reindex(C.index) & (ratio.reindex(C.index) >= 1)
px1 = c.pct_change().reindex(C.index) * 100
for name, s, comp in (('official', S, dc), ('with V1', S1, C1.diff() * pd.Series(W))):
    z = zone(s); dS = s.diff()
    al = (z != z.shift(1)) & (z != 2) & (dS.abs() >= 8)
    print(f'\n== {name}: {al.sum()} alerts in {yrs:.1f} years ({al.sum()/yrs:.1f}/yr)')
    vshare = comp.volume / dS
    big = al & (vshare >= 0.5)
    print(f'  alerts where volume made at least half the move: {big.sum()}  · of which on a direction switch: {(big & flip).sum()}')
    print(f'  alerts where the index moved OPPOSITE to bitcoin that day: {(al & (np.sign(dS) != np.sign(px1)) ).sum()}')
    for dt in s.index[al]:
        print(f'   {dt.date()} {s.shift(1)[dt]:5.1f} -> {s[dt]:5.1f} ({dS[dt]:+5.1f}) · BTC that day {px1[dt]:+5.1f}% · volume part {comp.volume[dt]:+5.1f} · dominance part {comp.dominance[dt]:+5.1f}{"  SWITCH" if flip[dt] else ""}')
dS = S.diff()
print(f'\nDays where the direction switch alone moved the index >= 4 pts: {((dc.volume.abs() >= 4) & flip).sum()} ({((dc.volume.abs() >= 4) & flip).sum()/yrs:.0f}/yr) · of which index moved against BTC that day: {((dc.volume.abs() >= 4) & flip & (np.sign(dS) != np.sign(px1))).sum()}')
print(f'Volume component daily change: median |d| {C.volume.diff().abs().median():.1f}, on switch days {C.volume.diff().abs()[flip].median():.1f}, max {C.volume.diff().abs().max():.1f}')
print('\nlast days:'); print(pd.DataFrame({'idx': S, 'idxV1': S1, 'vol': C.volume.round(1), 'ratio': ratio.reindex(C.index).round(2), 'dir': pdir.reindex(C.index), 'BTC': c.reindex(C.index).round(0)}).tail(9))
