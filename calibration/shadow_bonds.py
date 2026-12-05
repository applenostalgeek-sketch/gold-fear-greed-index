#!/usr/bin/env python3
"""Shadow mode for the candidate bonds formula (C2): computed every morning next
to the official index, never shown on the site, so that it can be judged on
days nobody has seen yet before it replaces anything.

    python calibration/shadow_bonds.py      # appends today to calibration/shadow-bonds.json

Why C2 (decided 2026-12-05, see calibration/bench.py for the exam): the bonds
index measures appetite for government bonds. The current formula never reaches
an extreme zone because its credit component (HYG vs LQD) is the mirror image of
its duration component and cancels it: LQD is far more sensitive to rates than
HYG, so in a Treasury sell-off "credit" reads greed (93 % of the days with TLT
down 4 % or more in 14 days). C2 keeps only components about demand for
Treasuries, each recalibrated on the first half of the five years (Dec 2021 -
May 2024) so that it hits 0 or 100 on 5 % of those days:

    duration     40 %  50 + 6.29  x TLT change over 15 sessions (%)
    real rates   20 %  50 - 22.12 x (10-year TIPS yield - 1.47)
    bonds/stocks 20 %  50 + 5.88  x (TLT change - SPY change, 15 sessions)
    volatility   20 %  50 + 77.30 x (1 - TLT 5-day vol / 30-day vol)
    each clamped to 0-100; credit and the yield curve are dropped.

Bench, against the current formula rebuilt the same way: working episodes 14/14
(was 10/14), held-back episodes 5/6 (was 2/6), no episode broken, calm days in
an extreme zone 0.6 %. Known weak point: noisier (77 zone changes a year instead
of 51), so the bonds alert threshold would have to go from 7 to about 14 points.

It runs after the official calculation, in its own step that can fail without
consequence, and touches no file of the site. It asks Yahoo for two tickers
(TLT, SPY) and FRED for one series: the official script is left untouched.
"""
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import requests
import yfinance as yf

REPO = Path(__file__).resolve().parent.parent
OUT = REPO / 'calibration' / 'shadow-bonds.json'
K_DUR, K_REAL, CENTRE_REAL, K_REL, K_VOL = 6.29, 22.12, 1.47, 5.88, 77.30
W = {'duration': 0.40, 'real_rates': 0.20, 'bonds_vs_stocks': 0.20, 'volatility': 0.20}


def clamp(x):
    return float(max(0.0, min(100.0, x)))


def label(s):
    r = round(s)
    return 'Extreme Fear' if r <= 25 else 'Fear' if r <= 45 else 'Neutral' if r <= 55 else 'Greed' if r <= 75 else 'Extreme Greed'


def closes(ticker):
    h = yf.Ticker(ticker).history(period='3mo')['Close'].dropna()
    if len(h) < 32:
        raise ValueError(f'{ticker}: only {len(h)} closes')
    return h


def real_yield():
    key = os.environ.get('FRED_API_KEY')
    if not key:
        raise ValueError('no FRED_API_KEY')
    r = requests.get('https://api.stlouisfed.org/fred/series/observations', timeout=30, params={
        'series_id': 'DFII10', 'api_key': key, 'file_type': 'json', 'sort_order': 'desc', 'limit': 10})
    obs = [o for o in r.json()['observations'] if o['value'] != '.']
    return float(obs[0]['value']), obs[0]['date']


def compute():
    tlt, spy = closes('TLT'), closes('SPY')
    real, real_date = real_yield()
    tlt15 = (tlt.iloc[-1] / tlt.iloc[-16] - 1) * 100       # same as shift(15) in the bench
    spy15 = (spy.iloc[-1] / spy.iloc[-16] - 1) * 100
    ret = tlt.pct_change().dropna()
    vol_ratio = ret.tail(5).std() / ret.tail(30).std()
    comps = {
        'duration': clamp(50 + K_DUR * tlt15),
        'real_rates': clamp(50 - K_REAL * (real - CENTRE_REAL)),
        'bonds_vs_stocks': clamp(50 + K_REL * (tlt15 - spy15)),
        'volatility': clamp(50 + K_VOL * (1 - vol_ratio)),
    }
    score = round(sum(comps[k] * w for k, w in W.items()), 1)
    detail = {'tlt_change_pct': round(float(tlt15), 2), 'spy_change_pct': round(float(spy15), 2),
              'real_yield': real, 'real_yield_date': real_date, 'vol_ratio': round(float(vol_ratio), 3),
              'tlt_close': round(float(tlt.iloc[-1]), 2), 'tlt_close_date': str(tlt.index[-1].date())}
    return score, {k: round(v, 1) for k, v in comps.items()}, detail


def main():
    today = datetime.now(timezone.utc).strftime('%Y-%m-%d')
    official = json.loads((REPO / 'data' / 'bonds-fear-greed.json').read_text())
    score, comps, detail = compute()
    row = {'date': today, 'official': official.get('score'), 'official_label': official.get('label'),
           'shadow': score, 'shadow_label': label(score), 'components': comps, 'detail': detail}
    data = json.loads(OUT.read_text()) if OUT.exists() else {
        'what': 'Candidate bonds formula C2, computed next to the official index. Not shown on the site.',
        'started': today, 'history': []}
    data['history'] = [r for r in data['history'] if r['date'] != today] + [row]
    OUT.write_text(json.dumps(data, indent=1) + '\n')
    print(f"Shadow bonds {today}: official {row['official']} ({row['official_label']}) · "
          f"shadow C2 {score} ({row['shadow_label']}) · {comps}")


if __name__ == '__main__':
    sys.exit(main())
