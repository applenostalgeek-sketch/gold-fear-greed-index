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

3. Volume fix (W2), added 2026-12-11 after a wrong alert. The volume component
   multiplies the volume surge by a direction that is all or nothing: +1 if the
   price is above its level 6 days ago, -1 if below. On 11 Dec 2026 the crash
   low (5 Dec) became the comparison point, the direction flipped to "up" while
   bitcoin was falling 4 %, the component jumped 18.7 -> 62.4 and the index
   +8.0: an "Extreme Fear -> Fear" alert went to 80 subscribers. Over five years
   that flip moved the index 4 points or more on 25 days and drove 2 of the 24
   alerts. W2: the direction becomes progressive, 6-day change / 15.9 % clipped
   to [-1, 1] (15.9 % = the move reached on 5 % of the first-half days, Dec
   2021 - May 2024). Bench, with V1: no episode broken (working 12/12, held back
   9/9), the two flip alerts gone, one alert added (22 Jan 2024, from V1), calm
   days in an extreme zone 0.2 % -> 0 %, alerts 4.8 -> 4.6 a year.
   Removing volume instead (W1) also passed the episodes but reshuffled 13
   alerts and lost real ones (13 Jun 2022, BTC -16 %; 10 Oct 2025): rejected.
   Needs bitcoin's last 3 months (one Yahoo call); the binary component is
   recomputed too and checked against the official one (volume_check).

Price-only control (B1), added 2026-12-13 after the external review: 50 + k x the
change of the price over 30 days (21 sessions; 30 days for crypto), k calibrated on the
first half like everything else, clamped to 0-100. Not a candidate: on the frozen exam
this plain price formula scores as well as or better than every candidate on all four
markets (calibration/work/price_baselines.py), so the exam cannot show that a candidate
measures more than price. Recorded daily so that each candidate can be compared with it.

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


K_B1 = 1.413   # price-only control, BTC 30-day change
X_DIR = 15.9   # % : a 6-day move this large counts as a full direction (W2)


def volume_scores():
    """Official volume component (binary direction) and W2 (progressive), same data."""
    import yfinance as yf
    h = yf.Ticker('BTC-USD').history(period='3mo').dropna(subset=['Close'])
    if len(h) < 30:
        raise ValueError(f'BTC-USD: only {len(h)} rows')
    ratio = h['Volume'].tail(7).mean() / h['Volume'].tail(30).mean()
    chg6 = (h['Close'].iloc[-1] / h['Close'].iloc[-7] - 1) * 100
    def score(direction):
        s = 50 + (ratio - 1) * 50 * direction if ratio >= 1 else 50 - (1 - ratio) * 30
        return round(max(0.0, min(100.0, s)), 1)
    b1 = round(max(0.0, min(100.0, 50 + K_B1 * (h['Close'].iloc[-1] / h['Close'].iloc[-31] - 1) * 100)), 1)
    return score(1 if chg6 > 0 else -1), score(max(-1.0, min(1.0, chg6 / X_DIR))), round(float(ratio), 3), round(float(chg6), 2), b1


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
    comps = official['components']
    try:
        check, prog, ratio, chg6, b1 = volume_scores()
        w2 = round(score + (prog - comps['volume']['score']) * comps['volume']['weight'], 1)
        row.update({'shadow_w2': w2, 'shadow_w2_label': label(w2), 'volume_official': comps['volume']['score'],
                    'volume_check': check, 'volume_progressive': prog, 'volume_ratio': ratio, 'btc_6d_pct': chg6,
                    'control_b1': b1, 'control_b1_label': label(b1)})
    except Exception as e:
        row['w2_error'] = str(e)[:200]
    data = json.loads(OUT.read_text()) if OUT.exists() else {
        'what': 'Official crypto index with the dominance fix (V1); from 2026-12-11 also V1 + progressive volume direction (W2); Deribit DVOL and funding recorded unused. Not shown on the site.',
        'started': today, 'history': []}
    data['history'] = [r for r in data['history'] if r['date'] != today] + [row]
    OUT.write_text(json.dumps(data, indent=1) + '\n')
    print(f"Shadow crypto {today}: official {row['official']} ({row['official_label']}) · shadow V1 {score} ({row['shadow_label']}) · "
          f"dominance {row['dominance_official']} -> {fixed} · W2 (+ volume fix) {row.get('shadow_w2')} ({row.get('shadow_w2_label')}), "
          f"volume {row.get('volume_official')} -> {row.get('volume_progressive')} (check {row.get('volume_check')}) · price-only B1 {row.get('control_b1')} {row.get('w2_error', '')}· unused {row['unused_measures']}")


if __name__ == '__main__':
    sys.exit(main())
