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
    c = {t: change(s) for t, s in (('spy', spy), ('tlt', tlt), ('hyg', hyg), ('iei', iei), ('qqq', qqq), ('xlp', xlp))}
    comps = {
        'price': clamp(50 + K_PRICE * c['spy']),
        'vix': clamp(50 - K_VIX * (vix.iloc[-1] - VIX_CENTRE)),
        'momentum': clamp(rsi * 0.7 + ma * 0.3),
        'stocks_vs_bonds': clamp(50 + K_SVB * (c['spy'] - c['tlt'])),
        'junk_bonds': clamp(50 + K_JUNK * (c['hyg'] - c['iei'])),
        'sector_rotation': clamp(50 + K_SECTOR * (c['qqq'] - c['xlp'])),
    }
    score = round(sum(comps[k] * w for k, w in W.items()), 1)
    detail = {**{f'{t}_change_pct': round(float(v), 2) for t, v in c.items()}, 'vix': round(float(vix.iloc[-1]), 2),
              'rsi': round(float(rsi), 1), 'spy_close': round(float(price), 2), 'spy_close_date': str(spy.index[-1].date())}
    return score, {k: round(v, 1) for k, v in comps.items()}, detail


def main():
    today = datetime.now(timezone.utc).strftime('%Y-%m-%d')
    official = json.loads((REPO / 'data' / 'stocks-fear-greed.json').read_text())
    score, comps, detail = compute()
    row = {'date': today, 'official': official.get('score'), 'official_label': official.get('label'),
           'shadow': score, 'shadow_label': label(score), 'components': comps, 'detail': detail}
    data = json.loads(OUT.read_text()) if OUT.exists() else {
        'what': 'Candidate stocks formula S3, computed next to the official index. Not shown on the site.',
        'started': today, 'history': []}
    data['history'] = [r for r in data['history'] if r['date'] != today] + [row]
    OUT.write_text(json.dumps(data, indent=1) + '\n')
    print(f"Shadow stocks {today}: official {row['official']} ({row['official_label']}) · "
          f"shadow S3 {score} ({row['shadow_label']}) · {comps}")


if __name__ == '__main__':
    sys.exit(main())
