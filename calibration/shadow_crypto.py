#!/usr/bin/env python3
"""Shadow mode for crypto: the official index with the dominance fix (V1), plus a
daily record of two measures not used yet (Deribit implied volatility and funding).

    python calibration/shadow_crypto.py      # appends today to calibration/shadow-crypto.json

1. Dominance fix (V1). The dominance component reads Ether beating Bitcoin as
   appetite for altcoins (greed). When the fear is about Bitcoin itself (3 Dec
   2026, quantum-computing scare: BTC -10 %, ETH -2 %), it reads greed in a crash
   and on 5 Dec it held 15.5 of the index's 24 points. V1: Ether doing better
   counts as greed only if Ether actually rose; if Ether fell too, the component
   stays at 50 at most. Bench (calibration/bench.py): no episode broken, alerts
   4.8 -> 5.0 a year; 3 Dec 2026 would have read 25.7 instead of 31.5.
   No new data: it reuses this morning's official components and only changes
   the dominance one, read from data/crypto-fear-greed.json.

2. A full redesign (implied volatility + funding, less weight on price) was
   tested and REJECTED on 2026-12-05: every version broke episodes of the exam,
   mainly the 2023 rallies, where options and leverage showed no euphoria while
   the price soared. The exam is built on price moves and the current crypto
   index IS largely price, so it cannot judge a measure that is not price. The
   two measures are recorded here every morning, unused, to check that Deribit
   answers from GitHub's servers and to build a history for later:
     dvol        Deribit BTC volatility index (the "VIX of Bitcoin"), latest daily close
     funding_7d  BTC-PERPETUAL funding, 7-day average, basis points per 8 hours
                 (positive: buyers pay to stay leveraged = greed; negative = fear)

Runs after the official calculation, in its own step that can fail without
consequence, and touches no file of the site.
"""
import json
import re
import sys
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
OUT = REPO / 'calibration' / 'shadow-crypto.json'
DERIBIT = 'https://www.deribit.com/api/v2/public/'


def label(s):
    r = round(s)
    return 'Extreme Fear' if r <= 25 else 'Fear' if r <= 45 else 'Neutral' if r <= 55 else 'Greed' if r <= 75 else 'Extreme Greed'


def with_dominance_fix(official):
    comps = official['components']
    dom = comps['dominance']
    m = re.search(r'ETH ([+-]?[\d.]+)%', dom.get('detail') or '')
    if not m:
        raise ValueError(f'dominance detail unreadable: {dom.get("detail")!r}')
    eth = float(m.group(1))
    fixed = min(dom['score'], 50.0) if eth <= 0 else dom['score']
    score = round(sum((fixed if k == 'dominance' else c['score']) * c['weight'] for k, c in comps.items()), 1)
    return score, fixed, eth


def deribit(method, **params):
    q = '&'.join(f'{k}={v}' for k, v in params.items())
    req = urllib.request.Request(f'{DERIBIT}{method}?{q}', headers={'User-Agent': 'onoff-markets-shadow'})
    return json.load(urllib.request.urlopen(req, timeout=30))['result']


def extra_measures():
    now = int(time.time() * 1000)
    out = {}
    try:
        d = deribit('get_volatility_index_data', currency='BTC', start_timestamp=now - 5 * 86400000,
                    end_timestamp=now, resolution='1D')['data']
        out['dvol'] = round(d[-1][4], 2)
        out['dvol_date'] = datetime.fromtimestamp(d[-1][0] / 1000, timezone.utc).strftime('%Y-%m-%d')
    except Exception as e:
        out['dvol_error'] = str(e)[:200]
    try:
        f = deribit('get_funding_rate_history', instrument_name='BTC-PERPETUAL',
                    start_timestamp=now - 7 * 86400000, end_timestamp=now)
        out['funding_7d_bp'] = round(sum(x['interest_8h'] for x in f) / len(f) * 1e4, 3)
        out['funding_points'] = len(f)
    except Exception as e:
        out['funding_error'] = str(e)[:200]
    return out


def main():
    today = datetime.now(timezone.utc).strftime('%Y-%m-%d')
    official = json.loads((REPO / 'data' / 'crypto-fear-greed.json').read_text())
    score, fixed, eth = with_dominance_fix(official)
    row = {'date': today, 'official': official.get('score'), 'official_label': official.get('label'),
           'shadow': score, 'shadow_label': label(score),
           'dominance_official': official['components']['dominance']['score'], 'dominance_fixed': fixed,
           'eth_14d_pct': eth, 'unused_measures': extra_measures()}
    data = json.loads(OUT.read_text()) if OUT.exists() else {
        'what': 'Official crypto index with the dominance fix (V1), plus Deribit DVOL and funding recorded unused. Not shown on the site.',
        'started': today, 'history': []}
    data['history'] = [r for r in data['history'] if r['date'] != today] + [row]
    OUT.write_text(json.dumps(data, indent=1) + '\n')
    print(f"Shadow crypto {today}: official {row['official']} ({row['official_label']}) · shadow V1 {score} ({row['shadow_label']}) · "
          f"dominance {row['dominance_official']} -> {fixed} · unused {row['unused_measures']}")


if __name__ == '__main__':
    sys.exit(main())
