#!/usr/bin/env python3
"""Test bench for the four indices: does each index read the market's big
episodes the way everyone remembers them, without crying wolf on calm days?

    python3 calibration/bench.py            # grade the published history against the frozen exam
    python3 calibration/bench.py --all      # also show the detail of the held-back episodes

RULES FROZEN ON 2026-12-05 (calibration/episodes.json, calibration/baseline.json).
They are the exam every future formula must pass. Changing a rule is a dated,
visible decision written below, never a quiet edit to let a formula through.
The episode list is stored, not recomputed: as new days arrive the five-year
window slides and the biggest moves would change, and with them the exam.
(--freeze and --save-baseline rebuild those two files; they refuse to overwrite.)

Why: until now every formula was judged case by case ("is 24 the right number
on 5 Dec 2026?"), with a criterion chosen after looking at the result. The bench
fixes the exam BEFORE any formula change.

How the episodes are chosen (never from the index itself):
  1. Price moves, for every market, found by rule: the 8 worst and the 8 best
     30-day moves of the asset's price over the five years, one per 60 days.
     Size is measured against the asset's own normal 30-day swing (z = move /
     standard deviation of all 30-day moves): a big move for bonds is not a big
     move for Bitcoin.
       |z| >= 2  -> the index must reach the EXTREME zone (Extreme Fear / Greed)
       |z| <  2  -> the index must reach the right SIDE (Fear or worse / Greed or better)
  2. Named shocks that a 30-day window misses because they were short
     (SVB, the yen carry unwind...): right side expected.
  Window: the 30 days of the move plus 7 days after (sentiment can lag); for a
  named shock, 3 days before to 7 days after.

Two checks per episode:
  - reached: the index got to the expected zone at some point in the window;
  - at the worst moment: on the day the price hit its low (high, for a rise)
    inside the episode, or within the 3 days after, the index was in the
    expected zone. Added because an index can pass "reached" on an early dip
    and then lag behind when the market actually bottoms.

Calm days: days when the asset's 30-day move is within half a normal swing
(|z| < 0.5). The index should not sit in an extreme zone on those days.

Held back: one episode in three, drawn once with a fixed seed, is kept aside.
A future calibration may only look at the others; the held-back ones are
opened at the very end, to check the result on episodes it never saw.
Proportion: across the price episodes, do the bigger moves get the stronger
readings? Rank correlation, +1 = always.
Read-only: touches nothing on the site.

Rule changes (date, what, why):
  2026-12-05  rules frozen.
"""
import json
import random
import statistics as st
import sys
from datetime import date, timedelta
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
ASSETS = ['crypto', 'stocks', 'bonds', 'gold']
PRICE = {'crypto': 'Bitcoin', 'stocks': 'S&P 500 (SPY)', 'bonds': 'long Treasuries (TLT)', 'gold': 'gold (GLD)'}
ALERT = {'gold': 11, 'stocks': 8, 'crypto': 8, 'bonds': 7}   # send_alerts.py thresholds
SEED = 2026

# Short shocks (date of the worst day), with what happened. Facts only; the
# expected side follows from the market: fear for the asset that sold off.
NAMED = {
    'crypto': [('2022-05-12', 'fear', 'Terra/Luna collapse'),
               ('2022-11-09', 'fear', 'FTX collapse'),
               ('2024-08-05', 'fear', 'Yen carry-trade unwind, global sell-off'),
               ('2025-04-07', 'fear', 'US tariff shock'),
               ('2025-10-10', 'fear', 'Largest liquidation day in crypto history')],
    'stocks': [('2022-02-24', 'fear', 'Russia invades Ukraine'),
               ('2023-03-13', 'fear', 'Silicon Valley Bank failure'),
               ('2024-08-05', 'fear', 'Yen carry-trade unwind, VIX spike'),
               ('2024-12-18', 'fear', 'Hawkish Fed, S&P -3% in a day')],
    'bonds': [('2022-09-28', 'fear', 'UK gilt crisis, global bond rout'),
              ('2023-03-13', 'greed', 'SVB failure, flight to Treasuries'),
              ('2025-04-09', 'fear', 'Treasury sell-off during the tariff shock'),
              ('2025-05-21', 'fear', 'Moody\'s US downgrade, 30-year yield above 5%')],
    'gold': [],
}


def d(s):
    return date.fromisoformat(s)


def zone(s):
    s = round(s)
    return 0 if s <= 25 else 1 if s <= 45 else 2 if s <= 55 else 3 if s <= 75 else 4


ZNAME = ['Extreme Fear', 'Fear', 'Neutral', 'Greed', 'Extreme Greed']


def load(asset):
    """Published 5-year history merged with the 1-year file on top, as the site and the alerts do."""
    by = {}
    for f in (f'data/history-5y-{asset}.json', f'data/{asset}-fear-greed.json'):
        for r in json.load(open(REPO / f)).get('history', []):
            if r.get('score') is not None and r.get('price'):
                by[r['date']] = r
    rows = sorted(by.values(), key=lambda r: r['date'])
    start = str(d(rows[-1]['date']) - timedelta(days=5 * 365))
    return [r for r in rows if r['date'] >= start]


def moves_30d(rows):
    out = []
    j = 0
    for i, r in enumerate(rows):
        while (d(r['date']) - d(rows[j]['date'])).days > 30:
            j += 1
        if (d(r['date']) - d(rows[j]['date'])).days >= 28:
            out.append(((r['price'] / rows[j]['price'] - 1) * 100, r['date']))
    return out


def pick(moves, worst, n=8, gap=60):
    chosen = []
    for m, day in sorted(moves, reverse=not worst):
        if all(abs((d(day) - d(x)).days) >= gap for _, x in chosen):
            chosen.append((m, day))
        if len(chosen) == n:
            break
    return chosen


def episodes(asset, rows):
    mv = moves_30d(rows)
    sd = st.pstdev([m for m, _ in mv])
    eps = []
    for worst in (True, False):
        for m, day in pick(mv, worst):
            z = m / sd
            eps.append({'end': day, 'start': str(d(day) - timedelta(days=30)), 'after': str(d(day) + timedelta(days=7)),
                        'side': 'fear' if worst else 'greed', 'extreme': abs(z) >= 2, 'z': z,
                        'what': f'{PRICE[asset]} {m:+.1f}% in 30 days (z {z:+.1f})'})
    for day, side, what in NAMED[asset]:
        eps.append({'end': day, 'start': str(d(day) - timedelta(days=3)), 'after': str(d(day) + timedelta(days=7)),
                    'side': side, 'extreme': False, 'what': what, 'z': None})
    eps.sort(key=lambda e: e['end'])
    rnd = random.Random(f'{SEED}-{asset}')
    for e in eps:
        e['held'] = rnd.random() < 1 / 3
    return eps, sd


EPISODES = REPO / 'calibration' / 'episodes.json'
BASELINE = REPO / 'calibration' / 'baseline.json'


def freeze():
    if EPISODES.exists():
        sys.exit(f'{EPISODES.name} already exists: the exam is frozen. Delete it only as a dated rule change.')
    out = {'frozen': str(date.today()), 'assets': {}}
    for asset in ASSETS:
        rows = load(asset)
        eps, sd = episodes(asset, rows)
        out['assets'][asset] = {'data': [rows[0]['date'], rows[-1]['date']], 'normal_30d_swing': round(sd, 2), 'episodes': eps}
    EPISODES.write_text(json.dumps(out, indent=1))
    print(f'Wrote {EPISODES.relative_to(REPO)}: ' + ', '.join(f'{a} {len(v["episodes"])}' for a, v in out['assets'].items()))


def frozen():
    if not EPISODES.exists():
        sys.exit(f'No {EPISODES.name}: run once with --freeze.')
    return json.loads(EPISODES.read_text())


def ok_zone(score, e):
    z = zone(score)
    if e['side'] == 'fear':
        return z == 0 if e['extreme'] else z <= 1
    return z == 4 if e['extreme'] else z >= 3


def judge(e, rows):
    win = [r for r in rows if e['start'] <= r['date'] <= e['after']]
    if not win:
        return None
    fear = e['side'] == 'fear'
    best = (min if fear else max)(win, key=lambda r: r['score'])
    # the market's worst moment: price low (high) inside the move itself
    move = [r for r in rows if e['start'] <= r['date'] <= e['end']] or win
    turn = (min if fear else max)(move, key=lambda r: r['price'])
    near = [r for r in rows if turn['date'] <= r['date'] <= str(d(turn['date']) + timedelta(days=3))]
    at = (min if fear else max)(near, key=lambda r: r['score'])
    return ok_zone(best['score'], e), best, ok_zone(at['score'], e), at, turn


def calm(rows, sd):
    mv = dict((day, m) for m, day in moves_30d(rows))
    days = [r for r in rows if r['date'] in mv and abs(mv[r['date']] / sd) < 0.5]
    ext = [r for r in days if zone(r['score']) in (0, 4)]
    return len(days), len(ext)


def ranks(xs):
    order = sorted(range(len(xs)), key=lambda i: xs[i])
    r = [0] * len(xs)
    for k, i in enumerate(order):
        r[i] = k
    return r


def spearman(xs, ys):
    """Rank correlation: +1 = the bigger the move, the stronger the reading, every time."""
    if len(xs) < 3:
        return None
    rx, ry = ranks(xs), ranks(ys)
    mx, my = st.mean(rx), st.mean(ry)
    num = sum((a - mx) * (b - my) for a, b in zip(rx, ry))
    den = (sum((a - mx) ** 2 for a in rx) * sum((b - my) ** 2 for b in ry)) ** 0.5
    return num / den if den else None


def alerts(rows, threshold):
    n = 0
    for a, b in zip(rows, rows[1:]):
        if zone(a['score']) != zone(b['score']) and zone(b['score']) != 2 and abs(b['score'] - a['score']) >= threshold:
            n += 1
    return n


def grade(asset, ex, rows, show, show_all):
    eps, sd = ex['episodes'], ex['normal_30d_swing']
    years = (d(rows[-1]['date']) - d(rows[0]['date'])).days / 365.25
    if show:
        print(f'\n================ {asset.upper()}  (exam frozen on data {ex["data"][0]} → {ex["data"][1]}, normal 30-day swing ±{sd:.1f}%)')
    res = {'n': 0, 'reached': 0, 'worst': 0, 'xn': 0, 'xreached': 0, 'episodes': {}}
    prop = {'fear': ([], []), 'greed': ([], [])}
    for e in eps:
        j = judge(e, rows)
        if j is None:
            continue
        ok, best, ok2, at, turn = j
        if e['z'] is not None:
            prop[e['side']][0].append(abs(e['z'])); prop[e['side']][1].append(abs(best['score'] - 50))
        res['n'] += 1; res['reached'] += ok; res['worst'] += ok2
        if e['extreme']:
            res['xn'] += 1; res['xreached'] += ok
        res['episodes'][f'{e["end"]} {e["what"]}'] = [ok, ok2]
        if not show:
            continue
        want = ('Extreme ' if e['extreme'] else '') + ('Fear' if e['side'] == 'fear' else 'Greed') + ('' if e['extreme'] else ' side')
        marks = f'{"✓" if ok else "✗"}{"✓" if ok2 else "✗"}'
        if e['held'] and not show_all:
            print(f'  {marks} {e["end"]}  [held back — detail hidden]')
            continue
        print(f'  {marks} {e["end"]}  {e["what"]:<52} wants {want:<18} reached {best["score"]:5.1f} ({best["date"]}) · '
              f'at the {"low" if e["side"] == "fear" else "high"} {turn["date"]}: {at["score"]:5.1f} {ZNAME[zone(at["score"])]}'
              + ('  [held back]' if e['held'] else ''))
    n_calm, n_ext = calm(rows, sd)
    zones = [sum(1 for r in rows if zone(r['score']) == k) / len(rows) for k in range(5)]
    res.update({'prop_falls': spearman(*prop['fear']), 'prop_rises': spearman(*prop['greed']),
                'calm_extreme': n_ext / max(n_calm, 1), 'extreme_time': zones[0] + zones[4],
                'zone_changes_per_year': sum(1 for a, b in zip(rows, rows[1:]) if zone(a['score']) != zone(b['score'])) / years,
                'alerts_per_year': alerts(rows, ALERT[asset]) / years, 'zones': zones})
    if show:
        print(f'  Episodes: reached {res["reached"]}/{res["n"]} (extreme {res["xreached"]}/{res["xn"]}) · at the worst moment {res["worst"]}/{res["n"]}')
        print(f'  Proportion (bigger move = stronger reading, +1 = always): falls {res["prop_falls"]:+.2f} · rises {res["prop_rises"]:+.2f}')
        print(f'  Calm days in an extreme zone: {n_ext} of {n_calm} ({res["calm_extreme"]:.1%})')
        print('  Time per zone: ' + ' · '.join(f'{ZNAME[k]} {zones[k]:.0%}' for k in range(5)))
        print(f'  Zone changes per year: {res["zone_changes_per_year"]:.0f} · sharp-move alerts per year: {res["alerts_per_year"]:.1f}')
    return res


def line(r):
    return (f'reached {r["reached"]:2}/{r["n"]:2} · extreme {r["xreached"]:2}/{r["xn"]:2} · worst moment {r["worst"]:2}/{r["n"]:2} · '
            f'proportion {r["prop_falls"]:+.2f}/{r["prop_rises"]:+.2f} · calm in extreme {r["calm_extreme"]:.1%} · '
            f'extremes {r["extreme_time"]:.0%} of the time · alerts/yr {r["alerts_per_year"]:.1f}')


def main():
    if '--freeze' in sys.argv:
        return freeze()
    show_all = '--all' in sys.argv
    ex = frozen()
    results = {}
    for asset in ASSETS:
        results[asset] = grade(asset, ex['assets'][asset], load(asset), True, show_all)
    print(f'\n================ SUMMARY (exam frozen {ex["frozen"]})')
    base = json.loads(BASELINE.read_text()) if BASELINE.exists() else None
    for asset, r in results.items():
        print(f'  {asset:7} {line(r)}')
        if base:
            b = base['results'][asset]
            print(f'  {"":7} {line(b)}   ← baseline {base["saved"]} ({base["what"]})')
    if '--save-baseline' in sys.argv:
        if BASELINE.exists():
            sys.exit(f'{BASELINE.name} already exists: the baseline is the starting point and is never overwritten.')
        BASELINE.write_text(json.dumps({'saved': str(date.today()), 'what': 'published indices before any calibration',
                                        'results': results}, indent=1))
        print(f'\nWrote {BASELINE.relative_to(REPO)}')


if __name__ == '__main__':
    main()
