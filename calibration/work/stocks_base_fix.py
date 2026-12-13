"""Stocks S3: does a smoothed comparison base remove the window-edge jumps? Read-only on the repo.

Why (13 Dec 2026): on the run of 11 Dec, SPY had fallen 2.9 % the day before but S3 moved
+0.8: its 13-session changes started from 20 Nov (SPY -3.6 %, a low). The next day (SPY +0.3 %,
VIX -11 %) the base became 23 Nov (+4.7 %) and S3 fell 10.1 points. One base day leaving the
window moves four components at once (price, stocks vs bonds, junk, sectors).

Rules fixed BEFORE looking at any result:
  - S3b = S3 with every 13-session change measured from the MEAN of the closes 11 to 15
    sessions back (5 closes centred on the old base) instead of the single close 13 back.
    Same components, same weights; multipliers recalibrated on the FIRST HALF only
    (Dec 2021 - May 2024) by the same rule (5 % of days saturate). Momentum untouched.
  - S3c = same with 9 closes (9 to 17 back): reported as a sensitivity check only, not a candidate.
  - Measures: frozen bench (working episodes vs S0 and S3, held-back opened at the end);
    day-to-day coherence exactly as coherence_daily.py (big day = top 10 % |SPY move|,
    against = index moves the other way by >= 1 / >= 3 points, alerts against the price at
    threshold 14); quiet-day jumps = |SPY move| < 0.5 % and |index change| >= 4 points.
  - S3b goes into the shadow only if: no working episode broken vs S3, held-back not worse,
    strong contradictions on big days lower, alerts against the price not higher.
"""
import importlib.util, json, sys
import numpy as np, pandas as pd

D = sys.argv[1]
REPO = '/Users/admin/gold-fear-greed-index'
spec = importlib.util.spec_from_file_location('bench', f'{REPO}/calibration/bench.py')
bench = importlib.util.module_from_spec(spec); spec.loader.exec_module(bench)

def rd(n):
    x = pd.read_csv(f'{D}/{n}.csv', index_col=0); x.index = pd.to_datetime([str(s)[:10] for s in x.index])
    return pd.to_numeric(x.iloc[:, 0], errors='coerce')
df = pd.DataFrame({n.lower(): rd(n) for n in ['SPY', 'VIX', 'RSP', 'HYG', 'TLT', 'QQQ', 'XLP', 'IEI']}).dropna()
clamp = lambda s: s.clip(0, 100)
H1 = ('2021-12-05', '2024-05-31'); START, END, CEND = '2021-12-05', '2026-12-04', df.index[-1]
h1 = lambda s: s[(s.index >= H1[0]) & (s.index <= H1[1])]
def lin(x, centre=0.0, sign=1):
    k = 50 / h1((x - centre).abs()).quantile(0.95); return clamp(50 + sign * k * (x - centre))

def make_ch(lo, hi):
    def ch(s):
        base = pd.concat([s.shift(i) for i in range(lo, hi + 1)], axis=1).mean(axis=1)
        return (s / base - 1) * 100
    return ch

d = df.spy.diff(); g = d.where(d > 0, 0).rolling(14).mean(); l = (-d.where(d < 0, 0)).rolling(14).mean()
rsi = 100 - 100 / (1 + g / l)
ma50, ma200 = df.spy.rolling(50).mean(), df.spy.rolling(200).mean()
ma = pd.Series(np.where((df.spy > ma50) & (df.spy > ma200), 75, np.where(df.spy > ma50, 60, np.where(df.spy > ma200, 40, 25))), index=df.index)
mom = clamp(rsi * 0.7 + ma * 0.3)

ch13 = make_ch(13, 13)
S0 = pd.DataFrame({'price': clamp(50 + ch13(df.spy) * 8), 'vix': clamp(90 - (df.vix - 10) * 3.2), 'momentum': mom,
                   'participation': clamp(50 + (ch13(df.rsp) - ch13(df.spy)) * 10), 'junk': clamp(50 + (ch13(df.hyg) - ch13(df.tlt)) * 10),
                   'safe_haven': clamp(50 - ch13(df.tlt) * 8), 'sector': clamp(50 + (ch13(df.qqq) - ch13(df.xlp)) * 3)})
W0 = {'price': .20, 'vix': .20, 'momentum': .15, 'participation': .15, 'junk': .10, 'safe_haven': .10, 'sector': .10}
W3 = {'price': .20, 'vix': .25, 'momentum': .10, 'safe_haven': .15, 'junk': .15, 'sector': .15}
def s3(ch):
    return pd.DataFrame({'price': lin(ch(df.spy)), 'vix': lin(df.vix, h1(df.vix).median(), -1), 'momentum': mom,
                         'safe_haven': lin(ch(df.spy) - ch(df.tlt)), 'junk': lin(ch(df.hyg) - ch(df.iei)), 'sector': lin(ch(df.qqq) - ch(df.xlp))})
forms = {'S0 actuel': (S0, W0, 8), 'S3': (s3(ch13), W3, 14), 'S3b base 5 j': (s3(make_ch(11, 15)), W3, 14), 'S3c base 9 j': (s3(make_ch(9, 17)), W3, 14)}
series = {n: (C[list(W)].dropna() @ pd.Series(W)).round(1) for n, (C, W, _) in forms.items()}

ex = json.load(open(f'{REPO}/calibration/episodes.json'))['assets']['stocks']
held_keys = {f'{e["end"]} {e["what"]}' for e in ex['episodes'] if e['held']}
r = df.spy.pct_change() * 100; r = r[(r.index >= START) & (r.index <= CEND)]
big = r.abs() >= r.abs().quantile(0.90)
zone = lambda s: pd.cut(s.round(), [-1, 25, 45, 55, 75, 101], labels=False)
r30 = (df.spy / df.spy.shift(21) - 1) * 100
res = {}
print(f'bench {START} -> {END} · coherence {START} -> {CEND:%Y-%m-%d} · big day |SPY| >= {r.abs().quantile(0.90):.2f} % ({big.sum()} days)')
for name, (C, W, th) in forms.items():
    s = series[name]; sb = s[(s.index >= START) & (s.index <= END)]
    rows = [{'date': x.strftime('%Y-%m-%d'), 'score': float(v), 'price': float(df.spy[x])} for x, v in sb.items()]
    gr = bench.grade('stocks', ex, rows, False, False)
    work = {k: v for k, v in gr['episodes'].items() if k not in held_keys}
    held = {k: v for k, v in gr['episodes'].items() if k in held_keys}
    res[name] = (work, held)
    sc = s[(s.index >= START) & (s.index <= CEND)]; dS = sc.diff().reindex(r.index)
    opp = (np.sign(dS) == -np.sign(r)) & (r != 0)
    c1, c3 = big & opp & (dS.abs() >= 1), big & opp & (dS.abs() >= 3)
    z = pd.Series(zone(sc), index=sc.index).reindex(r.index); zc = (z != z.shift(1)) & (z != 2)
    al = zc & (dS.abs() >= th)
    quiet = (r.abs() < 0.5) & (dS.abs() >= 4)
    print(f'\n=== {name}')
    print(f'  working episodes ({len(work)}): reached {sum(v[0] for v in work.values())} · worst moment {sum(v[1] for v in work.values())}'
          f' · calm days in extreme {gr["calm_extreme"]:.1%} · alerts/yr {gr["alerts_per_year"]:.1f} (bench threshold) · noise {sb.diff().std():.2f} · corr SPY 30d {sb.corr(r30.reindex(sb.index)):+.2f}')
    print(f'  big days against the market: {c1.sum()} · strongly (>= 3): {c3.sum()} · corr daily change {dS.corr(r):+.2f}'
          f' · alerts against the price {(al & opp).sum()}/{al.sum()} (threshold {th}) · quiet-day jumps >= 4: {quiet.sum()}')
    for ref in ('S0 actuel', 'S3'):
        if name in (ref, 'S0 actuel') or ref not in res: continue
        w0 = res[ref][0]
        broke = [k for k in work if (w0[k][0] and not work[k][0]) or (w0[k][1] and not work[k][1])]
        fixed = [k for k in work if (not w0[k][0] and work[k][0]) or (not w0[k][1] and work[k][1])]
        print(f'  vs {ref}: fixed {len(fixed)} · BROKEN {len(broke)}' + ''.join(f'\n     ✗ {b}' for b in broke))

print('\n=== the December 2026 case (run date = next day)')
print(pd.DataFrame({n: s for n, s in series.items()} | {'SPY day %': r.round(1), 'VIX': df.vix}).loc['2026-12-03':].to_string())

if '--open-held' in sys.argv:
    print('\n=== HELD-BACK EPISODES (opened at the end)')
    for name, (work, held) in res.items():
        print(f'  {name:14} reached {sum(v[0] for v in held.values())}/{len(held)} · worst moment {sum(v[1] for v in held.values())}/{len(held)}')
