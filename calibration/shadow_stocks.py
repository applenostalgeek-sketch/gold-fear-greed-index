#!/usr/bin/env python3
"""Shadow mode for the candidate stocks formula (S3): computed every morning next
to the official index, never shown on the site, so that it can be judged on
days nobody has seen yet before it replaces anything.

    python calibration/shadow_stocks.py      # appends today to calibration/shadow-stocks.json

Why S3 (decided 2026-12-05, exam in calibration/bench.py): 35 % of the current
index damps or contradicts the market. "Junk bonds" (HYG vs TLT) and "safe
haven" (TLT alone, inverted) are mostly TLT upside down: when stocks and bonds
fall together, as in 2022, they read greed (12 Oct 2022, the bear-market low:
96 and 89, index 45). "Participation" (equal weight vs cap weight) reads greed
in sell-offs, where the mega caps fall most. And the VIX scale leans optimistic:
its median (16.9) already scores 68, Greed. S3, each multiplier calibrated on
the first half of the five years (Dec 2021 - May 2024) so that the component
hits 0 or 100 on 5 % of those days:

    price           20 %  50 + 6.42  x SPY change over 13 sessions (%)
    vix             25 %  50 - 4.18  x (VIX - 19.14)
    momentum        10 %  RSI(14) x 0.7 + moving-average score x 0.3 (unchanged)
    stocks vs bonds 15 %  50 + 6.17  x (SPY change - TLT change, 13 sessions)
    junk bonds      15 %  50 + 13.84 x (HYG change - IEI change, 13 sessions)
    sector rotation 15 %  50 + 5.35  x (QQQ change - XLP change, 13 sessions)
    each clamped to 0-100; participation is dropped.

Bench, against the production formula rebuilt the same way: working episodes
12/12 (was 4/12), held-back 7/8 (was 6/8), no episode broken, calm days in an
extreme zone 1.4 %. Known weak point: noisier (64 zone changes a year instead of
48), so the stocks alert threshold would go from 8 to about 14 points.

Smoothed base (S3b), added 2026-12-13 after the live run of 11-12 Dec: SPY fell
2.9 % on Thu 10 Dec but S3 moved +0.8, because its 13-session changes started from
20 Nov (SPY -3.6 %, a low); the next day (SPY +0.3 %, VIX -11 %) the base became
23 Nov (+4.7 %) and S3 fell 10.1 points: right level, one day late, and four
components (price, stocks vs bonds, junk, sectors) jump together. S3b measures
each change from the MEAN of the closes 11 to 15 sessions back instead of the single
close 13 back; multipliers recalibrated on the first half by the same rule
(price 6.75, stocks vs bonds 6.85, junk 14.58, sectors 5.61); VIX, momentum and the
weights unchanged. Bench (calibration/work/stocks_base_fix.py, rules written first):
working episodes 12/12, held back 7/8, nothing broken vs S3; big SPY days (top 10 %)
with the index moving the other way 5 -> 0 (strongly 2 -> 0); correlation of daily
changes 0.74 -> 0.87; days with SPY within 0.5 % but the index moving 4 points or more
154 -> 92 in five years; alerts at 14 points 41 -> 28, none against the price.
On 10-11 Dec 2026 it reads 49.2 -> 35.2 -> 44.0 (S3: 48.3 -> 49.1 -> 39.0).

Price-only control (B1), added 2026-12-13 after the external review: 50 + k x the
change of the price over 30 days (21 sessions; 30 days for crypto), k calibrated on the
first half like everything else, clamped to 0-100. Not a candidate: on the frozen exam
this plain price formula scores as well as or better than every candidate on all four
markets (calibration/work/price_baselines.py), so the exam cannot show that a candidate
measures more than price. Recorded daily so that each candidate can be compared with it.

Runs after the official calculation, in its own step that can fail without
consequence; touches no file of the site; the official script is left untouched.
"""
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import yfinance as yf

REPO = Path(__file__).resolve().parent.parent
OUT = REPO / 'calibration' / 'shadow-stocks.json'
K_PRICE, K_VIX, VIX_CENTRE, K_SVB, K_JUNK, K_SECTOR = 6.42, 4.18, 19.14, 6.17, 13.84, 5.35
K_B1 = 5.573   # price-only control, SPY 21-session change
K_B = {'price': 6.75, 'stocks_vs_bonds': 6.85, 'junk_bonds': 14.58, 'sector_rotation': 5.61}   # S3b
W = {'price': 0.20, 'vix': 0.25, 'momentum': 0.10, 'stocks_vs_bonds': 0.15, 'junk_bonds': 0.15, 'sector_rotation': 0.15}


def clamp(x):
    return float(max(0.0, min(100.0, x)))


def label(s):
    r = round(s)
    return 'Extreme Fear' if r <= 25 else 'Fear' if r <= 45 else 'Neutral' if r <= 55 else 'Greed' if r <= 75 else 'Extreme Greed'


def closes(ticker, period='3mo', need=20):
    h = yf.Ticker(ticker).history(period=period)['Close'].dropna()
    if len(h) < need:
        raise ValueError(f'{ticker}: only {len(h)} closes')
    return h


def change(s):
    """Change over 13 sessions, as the production script and the bench measure it."""
    return (s.iloc[-1] / s.iloc[-14] - 1) * 100


def change_b(s):
    """S3b: change from the mean of the closes 11 to 15 sessions back."""
    return (s.iloc[-1] / s.iloc[-16:-11].mean() - 1) * 100


def compute():
    spy = closes('SPY', '1y', 210)
    vix = closes('^VIX', '1mo', 1)
    tlt, hyg, iei, qqq, xlp = (closes(t) for t in ('TLT', 'HYG', 'IEI', 'QQQ', 'XLP'))
    d = spy.diff()
    gain = d.where(d > 0, 0).rolling(14).mean().iloc[-1]
    loss = (-d.where(d < 0, 0)).rolling(14).mean().iloc[-1]
    rsi = 100 - 100 / (1 + gain / loss) if loss else 100.0
    price, ma50, ma200 = spy.iloc[-1], spy.tail(50).mean(), spy.tail(200).mean()
    ma = 75 if price > ma50 and price > ma200 else 60 if price > ma50 else 40 if price > ma200 else 25
    series = (('spy', spy), ('tlt', tlt), ('hyg', hyg), ('iei', iei), ('qqq', qqq), ('xlp', xlp))
    c = {t: change(s) for t, s in series}
    cb = {t: change_b(s) for t, s in series}
    comps = {
        'price': clamp(50 + K_PRICE * c['spy']),
        'vix': clamp(50 - K_VIX * (vix.iloc[-1] - VIX_CENTRE)),
        'momentum': clamp(rsi * 0.7 + ma * 0.3),
        'stocks_vs_bonds': clamp(50 + K_SVB * (c['spy'] - c['tlt'])),
        'junk_bonds': clamp(50 + K_JUNK * (c['hyg'] - c['iei'])),
        'sector_rotation': clamp(50 + K_SECTOR * (c['qqq'] - c['xlp'])),
    }
    score = round(sum(comps[k] * w for k, w in W.items()), 1)
    comps_b = {**comps,
               'price': clamp(50 + K_B['price'] * cb['spy']),
               'stocks_vs_bonds': clamp(50 + K_B['stocks_vs_bonds'] * (cb['spy'] - cb['tlt'])),
               'junk_bonds': clamp(50 + K_B['junk_bonds'] * (cb['hyg'] - cb['iei'])),
               'sector_rotation': clamp(50 + K_B['sector_rotation'] * (cb['qqq'] - cb['xlp']))}
    score_b = round(sum(comps_b[k] * w for k, w in W.items()), 1)
    b1 = round(clamp(50 + K_B1 * (spy.iloc[-1] / spy.iloc[-22] - 1) * 100), 1)
    detail = {**{f'{t}_change_pct': round(float(v), 2) for t, v in c.items()},
              **{f'{t}_change_b_pct': round(float(v), 2) for t, v in cb.items()}, 'vix': round(float(vix.iloc[-1]), 2),
              'rsi': round(float(rsi), 1), 'spy_close': round(float(price), 2), 'spy_close_date': str(spy.index[-1].date())}
    rnd = lambda d: {k: round(v, 1) for k, v in d.items()}
    return score, rnd(comps), detail, score_b, rnd(comps_b), b1


def main():
    today = datetime.now(timezone.utc).strftime('%Y-%m-%d')
    official = json.loads((REPO / 'data' / 'stocks-fear-greed.json').read_text())
    score, comps, detail, score_b, comps_b, b1 = compute()
    row = {'date': today, 'official': official.get('score'), 'official_label': official.get('label'),
           'shadow': score, 'shadow_label': label(score), 'components': comps,
           'shadow_b': score_b, 'shadow_b_label': label(score_b), 'components_b': comps_b,
           'control_b1': b1, 'control_b1_label': label(b1), 'detail': detail}
    data = json.loads(OUT.read_text()) if OUT.exists() else {
        'what': 'Candidate stocks formula S3; from 2026-12-13 also S3b (smoothed 13-session base). Computed next to the official index. Not shown on the site.',
        'started': today, 'history': []}
    data['history'] = [r for r in data['history'] if r['date'] != today] + [row]
    OUT.write_text(json.dumps(data, indent=1) + '\n')
    print(f"Shadow stocks {today}: official {row['official']} ({row['official_label']}) · "
          f"shadow S3 {score} ({row['shadow_label']}) · S3b {score_b} ({row['shadow_b_label']}) · price-only B1 {b1} · {comps}")


if __name__ == '__main__':
    sys.exit(main())
