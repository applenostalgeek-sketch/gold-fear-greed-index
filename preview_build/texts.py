"""Texts of the redesigned pages, computed only from the published data (no AI).

Everything here is deterministic: the same data files always give the same words.
"""
import datetime as dt
import re
import statistics

# --------------------------------------------------------------------------- zones
ZONES = ['Extreme Fear', 'Fear', 'Neutral', 'Greed', 'Extreme Greed']
COLORS = ['#ef4444', '#f59e0b', '#ffffff', '#22c55e', '#06b6d4']
DARK = ['#a32f2f', '#b66c08', '#9a9a9a', '#16833f', '#057f94']


def zidx(s):
    r = round(s)
    return 0 if r <= 25 else 1 if r <= 45 else 2 if r <= 55 else 3 if r <= 75 else 4


def zcolor(s): return COLORS[zidx(s)]
def zname(s): return ZONES[zidx(s)]
def zdark(s): return DARK[zidx(s)]


def water(s):
    """(surface, depth) colours of the gauge water. Neutral is a light grey: white water would hide white digits."""
    return ('#b9bab2', '#7f807a') if zidx(s) == 2 else (zcolor(s), zdark(s))


# --------------------------------------------------------------------------- calendar
# NYSE full-day closures. Dates outside the table raise a warning in the checks.
NYSE_HOLIDAYS = {
    '2025-01-01', '2025-01-09', '2025-01-20', '2025-02-17', '2025-04-18', '2025-05-26', '2025-06-19',
    '2025-07-04', '2025-09-01', '2025-11-27', '2025-12-25',
    '2026-01-01', '2026-01-19', '2026-02-16', '2026-04-03', '2026-05-25', '2026-06-19', '2026-07-03',
    '2026-09-07', '2026-11-26', '2026-12-25',
    '2027-01-01', '2027-01-18', '2027-02-15', '2027-03-26', '2027-05-31', '2027-06-18', '2027-07-05',
    '2027-09-06', '2027-11-25', '2027-12-24',
}
CALENDAR_END = dt.date(2027, 12, 31)


def is_session(d):
    return d.weekday() < 5 and d.isoformat() not in NYSE_HOLIDAYS


def last_close(run_day, crypto=False):
    """The close the morning run is based on: the previous session (crypto: the previous day)."""
    d = run_day - dt.timedelta(days=1)
    if crypto:
        return d
    while not is_session(d):
        d -= dt.timedelta(days=1)
    return d


def sessions_back(close, back, crypto=False):
    """What the scripts' iloc[-(back+1)] points at: `back` sessions (or days) before `close`."""
    if crypto:
        return close - dt.timedelta(days=back)
    d, n = close, 0
    while n < back:
        d -= dt.timedelta(days=1)
        if is_session(d):
            n += 1
    return d


def short_date(d): return f'{d.day} ' + d.strftime('%b')   # '10 Nov', the site's date style


# --------------------------------------------------------------------------- helpers
def _f(x):
    x = abs(x)
    return ('%.2f' % x).rstrip('0').rstrip('.') if 0 < x < 1 else ('%.1f' % x).rstrip('0').rstrip('.')


def _num(p, d, i=1):
    m = re.search(p, d)
    return float(m.group(i)) if m else None


# --------------------------------------------------------------------------- per-asset phrases
def gold_phrase(k, c, span):
    d = c.get('detail') or ''; s = c['score']
    if k == 'gld_price' and (v := _num(r'([+-]?[\d.]+)%', d)) is not None:
        return f"GLD {'fell' if v < 0 else 'rose'} <b>{_f(v)}% {span}</b>"
    if k == 'momentum' and 'RSI' in d:
        return f"Momentum is <b>{'weak' if s < 50 else 'strong'}</b>, with gold {'below' if '<' in d else 'above'} its 50-day average"
    if k == 'gold_vs_spy' and (m := re.search(r'GLD ([+-]?[\d.]+)% vs SPY ([+-]?[\d.]+)%', d)):
        g = float(m.group(1)) - float(m.group(2))
        return f"Gold {'trailed' if g < 0 else 'beat'} the S&amp;P 500 by <b>{_f(g)} points {span}</b>"
    if k == 'dollar_index' and (v := _num(r'\(([+-]?[\d.]+)% 14d', d)) is not None:
        return f"The dollar {'rose' if v > 0 else 'fell'} <b>{_f(v)}% {span}</b>"
    if k == 'real_rates' and (m := re.search(r'TIPS 10Y: \+?(-?[\d.]+)%', d)):
        return f"Real yields are {'high' if s < 50 else 'low'} at <b>{m.group(1)}%</b>"
    if k == 'vix' and (m := re.search(r'VIX: ([\d.]+)', d)):
        return f"Market volatility is {'elevated' if s > 50 else 'calm'}, with the VIX at <b>{m.group(1)}</b>"
    return None


GOLD_COUNTER = {'gld_price': ('Recent gold-price gains', 'Recent gold-price losses'),
                'momentum': ('Solid momentum', 'Weak momentum'),
                'gold_vs_spy': ("Gold's lead over stocks", "Gold's lag behind stocks"),
                'dollar_index': ('A softer dollar', 'A firmer dollar'),
                'real_rates': ('Lower real yields', 'Higher real yields'),
                'vix': ('Elevated market volatility', 'Calm markets')}
GOLD_PLURAL = {'Recent gold-price gains', 'Recent gold-price losses', 'Lower real yields', 'Higher real yields', 'Calm markets'}


def stocks_phrase(k, c, span):
    d = c.get('detail') or ''; s = c['score']
    if k == 'price_strength' and (v := _num(r'SPY ([+-]?[\d.]+)%', d)) is not None:
        return f"The S&amp;P 500 {'fell' if v < 0 else 'rose'} <b>{_f(v)}% {span}</b>"
    if k == 'vix' and (m := re.search(r'VIX: ([\d.]+)', d)):
        return f"Volatility is {'elevated' if s < 50 else 'calm'}, with the VIX at <b>{m.group(1)}</b>"
    if k == 'momentum' and 'RSI' in d:
        return f"Momentum is <b>{'weak' if s < 50 else 'strong'}</b>, with the S&amp;P 500 {'below' if '<' in d else 'above'} its 50-day average"
    if k == 'market_participation' and (m := re.search(r'RSP ([+-]?[\d.]+)% vs SPY ([+-]?[\d.]+)%', d)):
        g = float(m.group(1)) - float(m.group(2))
        return f"The average stock {'beat' if g > 0 else 'trailed'} the index by <b>{_f(g)} points {span}</b>"
    if k == 'junk_bonds' and (m := re.search(r'HYG ([+-]?[\d.]+)% vs TLT ([+-]?[\d.]+)%', d)):
        g = float(m.group(1)) - float(m.group(2))
        return f"Junk bonds {'beat' if g > 0 else 'trailed'} Treasuries by <b>{_f(g)} points {span}</b>"
    if k == 'safe_haven' and (v := _num(r'TLT ([+-]?[\d.]+)%', d)) is not None:
        return f"Treasuries {'rose' if v > 0 else 'fell'} <b>{_f(v)}% {span}</b>"
    if k == 'sector_rotation' and (m := re.search(r'QQQ ([+-]?[\d.]+)% vs XLP ([+-]?[\d.]+)%', d)):
        g = float(m.group(1)) - float(m.group(2))
        return (f"Tech beat defensive stocks by <b>{_f(g)} points {span}</b>" if g > 0
                else f"Defensive stocks beat tech by <b>{_f(g)} points {span}</b>")
    return None


STOCKS_COUNTER = {'price_strength': ('Recent S&amp;P 500 gains', 'Recent S&amp;P 500 losses'),
                  'vix': ('A calm VIX', 'An elevated VIX'),
                  'momentum': ('Solid momentum', 'Weak momentum'),
                  'market_participation': ('Broad market participation', 'Narrow market participation'),
                  'junk_bonds': ('Healthy demand for junk bonds', 'Weak demand for junk bonds'),
                  'safe_haven': ('Little demand for safe havens', 'Rising demand for safe havens'),
                  'sector_rotation': ('A rotation into tech', 'A rotation into defensive stocks')}
STOCKS_PLURAL = {'Recent S&amp;P 500 gains', 'Recent S&amp;P 500 losses'}


def bonds_phrase(k, c, span):
    d = c.get('detail') or ''; s = c['score']
    if k == 'duration_risk' and (v := _num(r'TLT 14[jd]: ([+-]?[\d.]+)%', d)) is not None:
        return f"Long-term Treasuries (TLT) {'fell' if v < 0 else 'rose'} <b>{_f(v)}% {span}</b>"
    if k == 'yield_curve' and (v := _num(r': ([+-]?[\d.]+)% \(10Y-2Y\)', d)) is not None:
        shape = 'inverted' if v < 0 else 'positive' if s >= 50 else 'flat'
        return f"The yield curve is <b>{shape}</b>, with 10-year yields {_f(v)} points {'below' if v < 0 else 'above'} 2-year yields"
    if k == 'credit_quality' and (v := _num(r'HYG vs LQD: ([+-]?[\d.]+)%', d)) is not None:
        return f"High-yield bonds {'beat' if v > 0 else 'trailed'} investment grade by <b>{_f(v)} points {span}</b>"
    if k == 'real_rates' and (m := re.search(r'TIPS 10Y: \+?(-?[\d.]+)%', d)):
        return f"Real yields are {'high' if s < 50 else 'low'} at <b>{m.group(1)}%</b>"
    if k == 'bond_volatility' and (m := re.search(r'([\d.]+)% vs 30[jd]: ([\d.]+)%', d)):
        return f"Bond volatility is {'rising' if s < 50 else 'calm'}, at <b>{m.group(1)}%</b> against {m.group(2)}% on average"
    if k == 'equity_vs_bonds' and (v := _num(r'TLT vs SPY: ([+-]?[\d.]+)%', d)) is not None:
        return f"Bonds {'beat' if v > 0 else 'trailed'} stocks by <b>{_f(v)} points {span}</b>"
    return None


BONDS_COUNTER = {'duration_risk': ('Gains in long-term Treasuries', 'Losses in long-term Treasuries'),
                 'yield_curve': ('A positive yield curve', 'A flat yield curve'),
                 'credit_quality': ('Healthy credit demand', 'Weak credit demand'),
                 'real_rates': ('Low real yields', 'High real yields'),
                 'bond_volatility': ('Calm bond volatility', 'Rising bond volatility'),
                 'equity_vs_bonds': ('Bonds beating stocks', 'Bonds lagging stocks')}
BONDS_PLURAL = {'Gains in long-term Treasuries', 'Losses in long-term Treasuries', 'Low real yields', 'High real yields'}


def crypto_phrase(k, c, span):
    d = c.get('detail') or ''; s = c['score']
    if k == 'context' and (v := _num(r'30-day change: ([+-]?[\d.]+)%', d)) is not None:
        return f"Bitcoin {'fell' if v < 0 else 'rose'} <b>{_f(v)}% over 30 days</b>"
    if k == 'momentum' and (v := _num(r'MA200: ([+-]?[\d.]+)%', d)) is not None:
        return f"Momentum is <b>{'weak' if s < 50 else 'strong'}</b>, with Bitcoin {_f(v)}% {'below' if v < 0 else 'above'} its 200-day average"
    if k == 'dominance' and (m := re.search(r'BTC ([+-]?[\d.]+)% vs ETH ([+-]?[\d.]+)%', d)):
        g = float(m.group(2)) - float(m.group(1))
        return (f"Ether beat Bitcoin by <b>{_f(g)} points {span}</b>" if g > 0
                else f"Bitcoin beat Ether by <b>{_f(g)} points {span}</b>")
    if k == 'volume' and (m := re.search(r'7d/30d: ([\d.]+)x, price (\w+)', d)):
        r = float(m.group(1))
        return (f"Trading volume is <b>{abs(r - 1) * 100:.0f}% {'above' if r >= 1 else 'below'}</b> its monthly average, "
                f"with prices {'falling' if m.group(2) == 'down' else 'rising'}")
    if k == 'volatility' and (v := _num(r'Vol 14d: ([\d.]+)%', d)) is not None:
        return f"Volatility is {'contained' if s >= 50 else 'high'}, at <b>{_f(v)}%</b> annualized"
    return None


def crypto_dominance_names(c):
    """The component reads Ether beating Bitcoin as appetite for altcoins and the
    reverse as a flight to Bitcoin. Those words hold only when the market goes the
    way the story says: on 3 Dec 2026 Bitcoin alone crashed (-10%, Ether -2%) and
    the page said 'Appetite for altcoins' on a day of fear. Say what happened instead."""
    m = re.search(r'BTC ([+-]?[\d.]+)% vs ETH ([+-]?[\d.]+)%', c.get('detail') or '')
    eth = float(m.group(2)) if m else None
    return ('Appetite for altcoins' if eth is None or eth > 0 else 'Ether falling less than Bitcoin',
            'A flight to Bitcoin' if eth is None or eth < 0 else 'Bitcoin outpacing Ether')


CRYPTO_COUNTER = {'context': ('Gains over the past month', 'Losses over the past month'),
                  'momentum': ('Solid momentum', 'Weak momentum'),
                  'dominance': crypto_dominance_names,
                  'volume': ('Buying volume', 'Selling volume'),
                  'volatility': ('Contained volatility', 'High volatility')}
CRYPTO_PLURAL = {'Gains over the past month', 'Losses over the past month'}

PHRASES = {'gold': (gold_phrase, GOLD_COUNTER, GOLD_PLURAL),
           'stocks': (stocks_phrase, STOCKS_COUNTER, STOCKS_PLURAL),
           'bonds': (bonds_phrase, BONDS_COUNTER, BONDS_PLURAL),
           'crypto': (crypto_phrase, CRYPTO_COUNTER, CRYPTO_PLURAL)}


def why(asset, comps, score, since):
    """'Why' sentence: the component pulling hardest in the score's direction, and the strongest counter-pull."""
    if not comps:
        return ''
    phrase, counter_names, plural = PHRASES[asset]
    span = ('since ' + since) if since else 'in two weeks'
    dirn = -1 if score < 50 else 1
    ws = sorted((c['weight'] for c in comps.values()), reverse=True)
    heaviest = max(comps, key=lambda k: comps[k]['weight']) if len(ws) < 2 or ws[0] > ws[1] else None
    pulls = [(k, c, (c['score'] - 50) * c['weight']) for k, c in comps.items()]
    main = max((p for p in pulls if p[2] * dirn > 0 and phrase(p[0], p[1], span)), key=lambda p: abs(p[2]), default=None)
    counter = max((p for p in pulls if p[2] * dirn < 0 and abs(p[2]) >= 2 and p[0] in counter_names),
                  key=lambda p: abs(p[2]), default=None)
    neutral = 45.5 <= score < 55.5
    out = []
    if main:
        k, c, _ = main
        if c['score'] <= 5 or c['score'] >= 95:
            where = 'zero' if c['score'] <= 5 else 'the top'
            tail = (f"taking the index’s largest component to {where}" if k == heaviest
                    else f"taking that component to {where}")
        else:
            tail = 'the biggest drag on the score' if dirn < 0 else 'the biggest lift to the score'
        ph = phrase(k, c, span)
        out.append(ph + (' — ' if ',' in ph else ', ') + tail + '.')
    if counter:
        k, c, _ = counter
        names = counter_names[k](c) if callable(counter_names[k]) else counter_names[k]
        name = names[0] if c['score'] > 50 else names[1]
        pl = name in plural
        out.append(f"{name} {'pull' if pl else 'pulls'} the other way." if neutral else
                   f"{name} partly {'offset' if pl else 'offsets'} that {'weakness' if dirn < 0 else 'strength'}.")
    return ' '.join(out)


# --------------------------------------------------------------------------- shared figures
def deck(subject, score, window):
    """Where the score stands over the past five years. 'Low' / 'high' words only in Fear / Greed."""
    pct = sum(1 for v in window if v < score) / len(window) * 100
    low_ok, high_ok = round(score) <= 45, round(score) >= 56
    if score - min(window) <= 5 and low_ok: d = 'near its five-year low.'
    elif max(window) - score <= 5 and high_ok: d = 'near its five-year high.'
    elif pct <= 10 and low_ok: d = 'among its lowest readings of the past five years.'
    elif pct <= 25 and low_ok: d = 'historically low.'
    elif pct >= 90 and high_ok: d = 'among its highest readings of the past five years.'
    elif pct >= 75 and high_ok: d = 'historically high.'
    else: d = 'below its five-year average.' if pct < 40 else 'close to its five-year average.' if pct <= 60 else 'above its five-year average.'
    return f'{subject} is {d}'


def zone_run(values):
    """Days in today's zone, and the usual (median) length of past runs in that zone."""
    z = zidx(values[-1]); streak = 0
    for v in reversed(values):
        if zidx(v) == z: streak += 1
        else: break
    runs, cur = [], 1
    for a, b in zip(values, values[1:]):
        if zidx(a) == zidx(b): cur += 1
        else:
            if zidx(a) == z: runs.append(cur)
            cur = 1
    return streak, (round(statistics.median(runs)) if runs else None)


def arrow(today, yesterday):
    d = today - yesterday
    return '&#8593;' if d > 2 else '&#8595;' if d < -2 else '&#8594;'


# --------------------------------------------------------------------------- homepage
A4 = ['gold', 'bonds', 'stocks', 'crypto']
NAME = {'gold': 'Gold', 'bonds': 'Bonds', 'stocks': 'Stocks', 'crypto': 'Crypto'}
NUM = {1: 'One', 2: 'Two', 3: 'Three', 4: 'All four'}


def side(s):
    r = round(s)
    return 'F' if r <= 45 else 'G' if r >= 56 else 'N'


def _plural(ks):
    """Stocks and Bonds read as plurals, Gold and Crypto as singulars; a list is plural."""
    return len(ks) > 1 or ks[0] in ('stocks', 'bonds')


def _v(ks, singular, plural):
    return plural if _plural(ks) else singular


def _names(ks):
    n = [NAME[k] for k in ks]
    return n[0] if len(n) == 1 else ', '.join(n[:-1]) + ' and ' + n[-1]


def home_why(day, prev, ser, win):
    """ser[a][date] = score; win = the five-year list of common dates up to `day`.

    Wording rules shared with the rest of the site: a zone is always named in full
    ("Extreme Fear"), a group of zones says so ("Fear or Extreme Fear"), and counts of
    markets use an adjective ("fearful") so they never contradict a card's zone name.
    """
    s = {a: ser[a][day] for a in A4}; sd = {a: side(s[a]) for a in A4}
    c = sum(s.values()) / 4; cs = side(c)
    fs = [a for a in A4 if sd[a] == 'F']; gs = [a for a in A4 if sd[a] == 'G']
    best = max(A4, key=lambda a: s[a]); worst = min(A4, key=lambda a: s[a])

    def group_word(markets, sd_):
        ext = any(zidx(s[a]) in (0, 4) for a in markets)
        base = 'Fear' if sd_ == 'F' else 'Greed'
        return f'{base} or Extreme {base}' if ext else base

    if cs in 'FG':
        grp = fs if cs == 'F' else gs; k = len(grp); word = group_word(grp, cs)
        if k == 4:
            n = sum(1 for d in win if all(side(ser[a][d]) == cs for a in A4))
            why_ = f'All four markets are in {word}' + (f', an alignment seen on only <b>{n} days in five years</b>.' if n <= 90 else '.')
        elif k >= 2:
            other = best if cs == 'F' else worst
            verb = _v([other], 'holds up best', 'hold up best') if cs == 'F' else _v([other], 'lags behind', 'lag behind')
            why_ = f'{NUM[k]} of four markets are in {word}; {NAME[other]} {verb} at <b>{round(s[other])}</b>.'
        else:
            drag = worst if cs == 'F' else best
            verb = _v([drag], 'drags the average down', 'drag the average down') if cs == 'F' else _v([drag], 'lifts the average', 'lift the average')
            why_ = f'{NAME[drag]} {verb} at <b>{round(s[drag])}</b>.'
    else:
        if fs and gs: why_ = f'Markets are split: {_names(fs)} {_v(fs, "leans", "lean")} to fear, while {_names(gs)} {_v(gs, "leans", "lean")} to greed.'
        elif fs: why_ = f'{_names(fs)} {_v(fs, "leans", "lean")} to fear; the other markets are Neutral.'
        elif gs: why_ = f'{_names(gs)} {_v(gs, "leans", "lean")} to greed; the other markets are Neutral.'
        else: why_ = 'All four markets are Neutral.'
    mv = max(A4, key=lambda a: abs(ser[a][day] - ser[a][prev])); dv = ser[mv][day] - ser[mv][prev]
    if abs(dv) >= 3:
        why_ += f' {NAME[mv]} {"rose" if dv > 0 else "fell"} <b>{_f(dv)} points since yesterday</b>, the biggest move of the day.'
    if cs == 'F': markets = (f'{len(fs)} of 4', 'Markets fearful')
    elif cs == 'G': markets = (f'{len(gs)} of 4', 'Markets greedy')
    else: markets = (f'{len(fs)} · {len(gs)}', 'Fearful · greedy')
    return why_, markets


def context_lead(summary, max_len=220):
    parts = re.split(r'(?<=\.)\s+', summary, maxsplit=1)
    if len(parts) == 2 and len(parts[0]) <= max_len:
        return parts[0], parts[1]
    return None, summary


# --------------------------------------------------------------------------- AI context: which markets each sentence talks about
# Plain keyword lists (no AI). "growth" counts as stocks unless it is economic growth.
MARKET_WORDS = {
    'gold': r'\b(gold|bullion|GLD|precious metals?)\b',
    'bonds': r'\b(bonds?|Treasur(?:y|ies)|(?:real )?yields?|TLT|fixed income|duration)\b',
    'stocks': (r'\b(stocks?|equit(?:y|ies)|S&P(?: 500)?|Nasdaq|Dow|staples|small caps?|megacaps?|tech(?:nology)?(?: stocks| shares| names)?|'
               r'(?<!economic )(?<!job )(?<!wage )(?<!GDP )(?<!earnings )growth(?! (?:data|outlook|slowdown|concerns|fears|forecasts?)))\b'),
    'crypto': r'\b(crypto\w*|bitcoin|ether(?:eum)?|BTC|ETH|altcoins?)\b',
}


def context_lines(summary):
    """The AI context split into sentences, each with the markets it mentions."""
    out = []
    for s in re.split(r'(?<=\.)\s+', (summary or '').strip()):
        if s:
            out.append((s, [m for m in A4 if re.search(MARKET_WORDS[m], s, re.I)]))
    return out
