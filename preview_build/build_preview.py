#!/usr/bin/env python3
"""Build the redesigned pages into preview/ from the published data files.

    python3 preview_build/build_preview.py                 # data/ -> preview/
    python3 preview_build/build_preview.py --data DIR --out DIR

Read-only on everything except the output folder. Never raises on a bad day:
problems are written to <out>/check.json and printed, and the exit code is 0,
so the daily site update can never be blocked by the preview.
"""
import argparse
from urllib.parse import quote
import datetime as dt
import html as H
import json
import re
import sys
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
sys.path.insert(0, str(HERE))
import texts as T  # noqa: E402
sys.path.insert(0, str(REPO))
import inject_scores as IS  # noqa: E402  (today's meta description, same wording as before)

LIVE = 'https://onoff.markets/'
# Parts taken from the old pages (head texts, FAQ, method, bubbles) are read from
# frozen copies, so the generator never reads its own output once it replaces them.
SRC = Path(__file__).resolve().parent / 'frozen'
MODE = {'live': False}   # --live: real addresses, no banner, no noindex, analytics on
# Every generated page carries this; inject_scores.py leaves such pages alone.
MARK = '<meta name="generator" content="onoff-pages">'
ICONS = ('<link rel="icon" type="image/x-icon" href="/favicon.ico">\n'
         '    <link rel="icon" type="image/png" sizes="16x16" href="/favicon-16x16.png">\n'
         '    <link rel="icon" type="image/png" sizes="32x32" href="/favicon-32x32.png">\n'
         '    <link rel="apple-touch-icon" sizes="180x180" href="/apple-touch-icon.png">\n'
         '    <link rel="manifest" href="/site.webmanifest">\n'
         '    <meta name="theme-color" content="#0a0a0a">\n')
ANALYTICS = ('<!-- Google Analytics -->\n'
             '    <script async src="https://www.googletagmanager.com/gtag/js?id=G-LG19C5SPCF"></script>\n'
             '    <script>window.dataLayer = window.dataLayer || []; function gtag(){dataLayer.push(arguments);} '
             "gtag('js', new Date()); gtag('config', 'G-LG19C5SPCF');</script>\n")
DL_NOTE = ('Scores before 2026 were recalculated afterwards from historical prices, with the same method; '
           'from 2026 on, they are the scores published each morning.')

ASSETS = {
    'gold': dict(Name='Gold', acc='#efd078', acc_rgba='rgba(239,208,120', band='#2f2b21', ring1='#79715a', ring2='#897342',
                 price='#a8c7c6', price_axis='#8fb0af', ticker='GLD', toggle='Show gold price',
                 price_note='GLD is priced in USD per share.', pfmt=lambda p: f'${p:,.2f}', session="US session's",
                 ncomp='six', subject='Gold sentiment', bub="gold's", back=13, crypto=False,
                 names={'gld_price': 'GLD price momentum', 'momentum': 'RSI &amp; moving averages', 'gold_vs_spy': 'Gold vs S&amp;P 500',
                        'dollar_index': 'US dollar index', 'real_rates': 'Real interest rates', 'vix': 'Market volatility (VIX)'},
                 what='It measures gold market sentiment today. The index combines price momentum, dollar strength, real interest rates and volatility into a single 0–100 score — updated daily, with five years of free public history.'),
    'stocks': dict(Name='Stocks', acc='#7fb0ea', acc_rgba='rgba(127,176,234', band='#222830', ring1='#56657a', ring2='#5a7396',
                   price='#cdbf9f', price_axis='#b8ab8d', ticker='SPY', toggle='Show S&amp;P 500 (SPY)',
                   price_note='SPY is priced in USD per share.', pfmt=lambda p: f'${p:,.2f}', session="US session's",
                   ncomp='seven', subject='Stock market sentiment', bub="the stock market's", back=13, crypto=False,
                   names={'price_strength': 'Price strength (S&amp;P 500)', 'vix': 'Volatility (VIX)', 'momentum': 'RSI &amp; moving averages',
                          'market_participation': 'Market participation', 'junk_bonds': 'Junk bond demand',
                          'safe_haven': 'Safe-haven demand', 'sector_rotation': 'Sector rotation'},
                   what='It measures stock market sentiment day by day. The index combines price strength, the VIX, momentum, market breadth and sector rotation into a single 0–100 score — updated daily, with five years of free public history.'),
    'bonds': dict(Name='Bonds', acc='#6cd4a8', acc_rgba='rgba(108,212,168', band='#1f2c27', ring1='#55705f', ring2='#4f8a72',
                  price='#cdbf9f', price_axis='#b8ab8d', ticker='TLT', toggle='Show long-term Treasuries (TLT)',
                  price_note='TLT is priced in USD per share.', pfmt=lambda p: f'${p:,.2f}', session="US session's",
                  ncomp='six', subject='Bond market sentiment', bub="the bond market's", back=14, crypto=False,
                  names={'yield_curve': 'Yield curve (10Y–2Y)', 'duration_risk': 'Duration risk (TLT)', 'credit_quality': 'Credit quality (HYG vs LQD)',
                         'real_rates': 'Real interest rates', 'bond_volatility': 'Bond volatility', 'equity_vs_bonds': 'Bonds vs stocks'},
                  what='It measures bond market sentiment day by day. The index combines long-term Treasury moves, the yield curve, credit quality, real yields, bond volatility and bonds versus stocks into a single 0–100 score — updated daily, with five years of free public history.'),
    'crypto': dict(Name='Crypto', acc='#f5b062', acc_rgba='rgba(245,176,98', band='#30281e', ring1='#7a6650', ring2='#9a7346',
                   price='#a8c7c6', price_axis='#8fb0af', ticker='BTC', toggle='Show Bitcoin price (BTC)',
                   price_note='BTC is priced in USD.', pfmt=lambda p: f'${p:,.0f}', session="day's",
                   ncomp='five', subject='Crypto sentiment', bub="crypto's", back=13, crypto=True,
                   names={'context': 'Market context (30 days)', 'momentum': 'RSI &amp; 200-day average', 'dominance': 'Bitcoin vs Ether',
                          'volume': 'Trading volume', 'volatility': 'Volatility'},
                   what='It measures crypto market sentiment day by day. The index combines the past month’s move, momentum, Bitcoin dominance, volume and volatility into a single 0–100 score — updated daily, with five years of free public history.'),
}
DOT = {'gold': '#efd078', 'bonds': '#6cd4a8', 'stocks': '#7fb0ea', 'crypto': '#f5b062'}

# Bonds details are written in French by the live script; shown in English here.
def en_detail(d):
    return (d.replace('Courbe: ', 'Curve: ').replace(' 14j', ' 14d').replace('Vol TLT 5j: ', 'TLT vol 5d: ').replace(' vs 30j: ', ' vs 30d: '))


# --------------------------------------------------------------------------- small helpers
class Problems(list):
    def add(self, page, msg): self.append({'page': page, 'problem': msg})


def block(s, start_marker):
    """(start, end) of the element opening at start_marker, matching nested <div>s."""
    s0 = s.index(start_marker); depth = 0; p = s0
    while True:
        o = s.find('<div', p); c = s.find('</div>', p)
        if o != -1 and o < c: depth += 1; p = o + 4
        else:
            depth -= 1; p = c + 6
            if depth == 0: return s0, p


def between(s, a, b):
    i = s.index(a) + len(a); return s[i:s.index(b, i)]


def sub1(t, pattern, repl, flags=0):
    new, n = re.subn(pattern, repl, t, count=1, flags=flags)
    if n != 1: raise ValueError('pattern not found: ' + pattern[:60])
    return new


def rep(t, old, new):
    if t.count(old) != 1: raise ValueError(f'{t.count(old)}x: {old[:70]}')
    return t.replace(old, new)


def fmt_day(d): return f'{d.day} {d.strftime("%b")}'


def back_point(series, day, days=14, slack=3):
    """(date, score) `days` before `day`; if that date is missing, the closest earlier one within `slack` days."""
    for k in range(slack + 1):
        d = (dt.date.fromisoformat(day) - dt.timedelta(days=days + k)).isoformat()
        if d in series: return d, series[d]
    return None, None


def back_value(series, day, days=14, slack=3):
    return back_point(series, day, days, slack)[1]


def change_since(now, series, start, slack=3):
    """Score change since `start` (the date the components measure from), captioned 'since 10 Nov'."""
    for k in range(slack + 1):
        d = (start - dt.timedelta(days=k)).isoformat()
        if d in series:
            ch = round(now - series[d])
            return f'<div>{pts(ch)}<small>since {fmt_day(start)}</small></div>', ch
    return None


def since_detail(d, since):
    """'GLD 14d: -10.1%' -> 'GLD since 10 Nov: -10.1%' (windows that start at the components' date; a 14-day volatility stays as is)."""
    if d.lstrip().startswith('Vol '): return d
    return re.sub(r'\(14d\)', f'(since {since})', re.sub(r' 14d(?=[:,]|$)', f' since {since}', d))


def change_cell(now, series, day, days, label_since):
    """A coloured change in points and its caption: 'since 15 Nov' (short term) or 'over 90 days'."""
    d, old = back_point(series, day, days)
    if old is None: return None
    ch = round(now - old)
    cap = f'since {fmt_day(dt.date.fromisoformat(d))}' if label_since else f'over {days} days'
    return f'<div>{pts(ch)}<small>{cap}</small></div>', ch


# --------------------------------------------------------------------------- data
class Data:
    def __init__(self, data_dir):
        self.dir = Path(data_dir)
        self.cur = {a: json.loads((self.dir / f'{a}-fear-greed.json').read_text()) for a in T.A4}
        self.long = {}
        for a in T.A4:
            by = {r['date']: r for r in json.loads((self.dir / f'history-5y-{a}.json').read_text())['history']}
            for r in self.cur[a]['history']: by[r['date']] = r
            self.long[a] = by
        self.corr = {a: json.loads((self.dir / f'correlations-{a}.json').read_text()) for a in T.A4}
        try: self.summary = json.loads((self.dir / 'market-summary.json').read_text())
        except Exception: self.summary = {}
        stamps = [self.cur[a].get('timestamp', '') for a in T.A4]
        self.stamp = max(s for s in stamps if s)
        self.run_day = dt.date.fromisoformat(self.stamp[:10])
        self.score = {a: self.cur[a]['score'] for a in T.A4}
        self.composite = sum(self.score.values()) / 4
        self.hist = {a: sorted(self.cur[a]['history'], key=lambda r: r['date']) for a in T.A4}

    def yesterday(self, a): return self.hist[a][-2]['score']

    def composite_yesterday(self): return sum(self.yesterday(a) for a in T.A4) / 4


# --------------------------------------------------------------------------- shared page parts
def logo_dots(t, D):
    c = T.zcolor(D.composite)
    return sub1(t, r'<span class="bdots"[^>]*>.*?</span>',
                f'<span class="bdots" title="Market sentiment: {round(D.composite)}, {T.zname(D.composite)}">'
                f'<i style="background:{c}"></i><i style="background:{c}"></i></span>', re.S)


def stamp(t, D):
    """Update time, on the reading card's title line."""
    s = dt.datetime.fromisoformat(D.stamp.replace('Z', '+00:00'))
    tag = f'<time class="stamp" datetime="{D.stamp}"><span class="st-u">Updated </span>{s.day} {s.strftime("%b")} · {s.strftime("%H:%M")} UTC</time>'
    return sub1(t, r'(<section class="box reader"[^>]*><div class="eyebrow label"><i class="dot"></i> Current reading)</div>',
                lambda m: m.group(1) + tag + '</div>')


def menu(t, D, current):
    def item(a):
        v = D.score[a]; c = T.zcolor(v)
        cur = ' aria-current="page"' if a == current else ''
        return (f'<a href="{LIVE}{a}.html"{cur}><span class="mn-name">{T.NAME[a]}</span>'
                f'<span class="mn-val" style="color:{c}">{round(v)}</span><span class="mn-zone" style="color:{c}">{T.zname(v)}</span></a>')
    cc = T.zcolor(D.composite)
    panel = ('<div class="mpanel" id="mpanel" role="navigation" aria-label="Site navigation"><div class="mn-label">Markets</div>'
             + ''.join(item(a) for a in T.A4)
             + f'<a class="mn-all" href="{LIVE}"><span class="mn-name"><span class="mn-dots"><i style="background:{cc}"></i><i style="background:{cc}"></i></span>Market Sentiment</span>'
             f'<span class="mn-val" style="color:{cc}">{round(D.composite)}</span><span class="mn-zone" style="color:{cc}">{T.zname(D.composite)}</span></a>'
             + f'<a class="mn-plain" href="{LIVE}about.html"' + (' aria-current="page"' if current == 'about' else '') + '>About</a>'
             '<a class="mn-alerts" href="#alerts">Set up alerts</a></div>')
    s0, s1 = block(t, '<div class="mpanel"')
    t = t[:s0] + panel + t[s1:]
    # desktop navigation
    t = re.sub(r' aria-current="page">(Gold|Bonds|Stocks|Crypto|About)</a>', r'>\1</a>', t)
    if current in T.A4 or current == 'about':
        name = T.NAME.get(current, 'About'); href = f'{LIVE}{current}.html'
        t = rep(t, f'<a href="{href}">{name}</a>', f'<a href="{href}" aria-current="page">{name}</a>')
    return t


def modal(t, D, preset):
    rows = ''
    for k, n, sub in [('sentiment', 'Market Sentiment', 'all four combined')] + [(a, T.NAME[a], '') for a in T.A4]:
        v = D.composite if k == 'sentiment' else D.score[k]; zc = T.zcolor(v)
        dot = (f'<span class="am-dots"><i style="background:{zc}"></i><i style="background:{zc}"></i></span>' if k == 'sentiment'
               else f'<i class="am-dot" style="background:{DOT[k]}"></i>')
        rows += (f'<label class="am-row">{dot}<span class="am-name">{n}' + (f'<small>{sub}</small>' if sub else '') + '</span>'
                 f'<span class="am-val" style="color:{zc}">{round(v)}</span><span class="am-zone" style="color:{zc}">{T.zname(v)}</span>'
                 f'<input type="checkbox" class="am-sw" value="{k}" aria-label="{n} alerts"></label>')
    s0, s1 = block(t, '<div class="am-rows">')
    t = t[:s0] + '<div class="am-rows">' + rows + '</div>' + t[s1:]
    t = sub1(t, r'PRESET="\w+"', f'PRESET="{preset}"')
    return t


BANNER = ('<div class="pv-bar">Preview of the new design · not indexed · '
          '<a href="https://onoff.markets/">live site</a></div>')
BANNER_CSS = ('.pv-bar{background:#2a2410;color:#efd078;font:12px var(--mono);text-align:center;padding:6px 12px;border-bottom:1px solid #4a3f1a}'
              '.pv-bar a{color:#efd078}')


def finish(t):
    """Head extras on every page (marker, icons; analytics when live). Preview only: banner and links to /preview/."""
    h = t.index('<meta charset="UTF-8">') + len('<meta charset="UTF-8">')   # the charset stays first in the head
    t = t[:h] + '\n    ' + (ANALYTICS + '    ' if MODE['live'] else '') + MARK + '\n    ' + ICONS + t[h:]
    b = t.index('<body')
    body = t[b:]
    body = re.sub(r'\b[Ee]xtreme ([Ff])ear\b', 'Extreme Fear', body)
    body = re.sub(r'\b[Ee]xtreme ([Gg])reed\b', 'Extreme Greed', body)
    t = t[:b] + body
    if MODE['live']:
        head = re.sub(r'<meta name="robots" content="[^"]*noindex[^"]*">\s*', '', t[:b])   # templates carry a preview noindex
        return head + body
    t = t.replace('</style></head>', BANNER_CSS + '</style></head>', 1)
    b = t.index('<body')
    body = t[b:]
    for a in T.A4 + ['about']:
        body = body.replace(f'href="{LIVE}{a}.html"', f'href="/preview/{a}.html"')
    body = body.replace(f'href="{LIVE}"', 'href="/preview/"')
    body = re.sub(r'(<body[^>]*>)', lambda m: m.group(1) + BANNER, body, count=1)   # after the rewrite: its link stays live
    return t[:b] + body


def set_meta_description(t, text):
    return re.sub(r'(<meta name="description" content=")[^"]*(")', lambda m: m.group(1) + H.escape(text) + m.group(2), t, count=1)


def head_from_live(t, page_html, extra_ld=None, faq_hook=None):
    """Swap the template head (title ... structured data) for the live page's, so meta texts stay current."""
    h0 = t.index('<title>')
    h1 = t.index('<!-- Favicons -->') if '<!-- Favicons -->' in t[:t.index('</head>')] else None
    # templates have no favicons block: the head ends at the last ld+json before <style>
    style_at = t.index('<style', h0)
    last_ld = t.rfind('</script>', h0, style_at)
    h1 = last_ld + len('</script>') if last_ld != -1 else h0
    head = page_html[page_html.index('<title>'):page_html.index('<!-- Favicons -->')]
    if faq_hook:
        head = faq_hook(head)
    if extra_ld:
        head += '<script type="application/ld+json">\n' + json.dumps(extra_ld, indent=2, ensure_ascii=False) + '\n</script>\n'
    return t[:h0] + head + t[h1:]


def crumb_ld(name, url):
    return {"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
        {"@type": "ListItem", "position": 1, "name": "Market Sentiment", "item": LIVE},
        {"@type": "ListItem", "position": 2, "name": name, "item": url}]}


def gauge(label, score, arr, ring1, ring2):
    y = 186 - score * 1.72; zc, dk = T.water(score)
    return (f'<div class="gauge"><svg viewBox="0 0 200 200" role="img" aria-label="{label} score {round(score)} out of 100"><defs><clipPath id="bowl"><circle cx="100" cy="100" r="86"/></clipPath></defs>'
            f'<circle cx="100" cy="100" r="97" fill="none" stroke="{ring1}" stroke-width="3" stroke-dasharray="1 7.46"/><circle cx="100" cy="100" r="87" fill="#222222" stroke="{ring2}"/>'
            f'<g clip-path="url(#bowl)"><g class="water"><path class="wave" fill="{dk}" d="M-40 {y:.0f} Q-15 {y-6:.0f} 10 {y:.0f}T60 {y:.0f}T110 {y:.0f}T160 {y:.0f}T210 {y:.0f}T260 {y:.0f}V200H-40Z"/>'
            f'<path class="wave" fill="{zc}" d="M-40 {y+4:.0f} Q-15 {y+11:.0f} 10 {y+4:.0f}T60 {y+4:.0f}T110 {y+4:.0f}T160 {y+4:.0f}T210 {y+4:.0f}T260 {y+4:.0f}V200H-40Z"/></g></g>'
            f'<text x="100" y="107" text-anchor="middle" fill="#faf9ef" font-family="Arial,sans-serif" font-size="68" font-weight="600" letter-spacing="-4" stroke="#1d1d1d" stroke-width="4" stroke-opacity=".6" paint-order="stroke">{round(score)}</text>'
            f'<text x="143" y="86" text-anchor="start" fill="#b4b8aa" fill-opacity=".75" font-size="20" font-family="Arial,sans-serif">{arr}</text>'
            '<text x="100" y="128" text-anchor="middle" fill="#e9e7dc" font-size="13" font-family="monospace" stroke="#1d1d1d" stroke-width="3" stroke-opacity=".55" paint-order="stroke">/ 100</text></svg></div>')


def pts(ch):
    c = '#ef4444' if ch < 0 else '#22c55e' if ch > 0 else '#f3f2eb'
    return f'<strong style="color:{c}">{"−" if ch < 0 else "+" if ch > 0 else "±"}{abs(ch)} pt{"s" if abs(ch) != 1 else ""}</strong>'


# --------------------------------------------------------------------------- asset page
def build_asset(K, D, P, tpl):
    A = ASSETS[K]; N = A['Name']; t = tpl
    live = (SRC / f'{K}.html').read_text()
    cur = D.cur[K]; C = cur['components']; sc = cur['score']; hs = D.hist[K]
    if K != 'gold':
        for a, b in [('#efd078', A['acc']), ('rgba(239,208,120', A['acc_rgba']), ('#79715a', A['ring1']),
                     ('#897342', A['ring2']), ('#a8c7c6', A['price']), ('#8fb0af', A['price_axis'])]:
            t = t.replace(a, b)
        t = re.sub(r'--gold:#[0-9a-fA-F]{6}', '--gold:' + A['acc'], t, count=1)
        # the alert button stays the same yellow on every page
        t = t.replace(f'.alert .cta,.mpanel .mn-alerts{{background:{A["acc"]}!important;color:#151515!important;border-color:{A["acc"]}!important}}',
                      '.alert .cta,.mpanel .mn-alerts{background:#efd078!important;color:#151515!important;border-color:#efd078!important}')
        for sel in ('.am-mail:focus{outline:none;border-color:', '.am-sw:checked{background:', '.am-go{width:100%;margin-top:16px;background:'):
            t = t.replace(sel + A['acc'], sel + '#efd078')
        t = t.replace(f'.am-sw:checked{{background:#efd078;border-color:{A["acc"]}}}', '.am-sw:checked{background:#efd078;border-color:#efd078}')
        t = t.replace(f'.am-sw:focus-visible{{outline:2px solid {A["acc"]}', '.am-sw:focus-visible{outline:2px solid #efd078')
    # head: live meta + FAQ (with the two added questions) + breadcrumb
    def faq_hook(head):
        inner = between(head, '<!-- FAQ Schema -->\n    <script type="application/ld+json">', '</script>')
        ld = json.loads(inner)
        qs = ld['mainEntity']
        if not any(q['name'].startswith(('What is the', 'What does the')) for q in qs):
            qs.insert(0, {"@type": "Question", "name": f"What is the {N} Fear & Greed Index?", "acceptedAnswer": {"@type": "Answer", "text": A['what']}})
        how = [q for q in qs if q['name'].startswith('How often')]
        if how:
            if DL_NOTE not in how[0]['acceptedAnswer']['text']:
                how[0]['acceptedAnswer']['text'] = how[0]['acceptedAnswer']['text'].rstrip() + ' ' + DL_NOTE
        else:
            qs.append({"@type": "Question", "name": "How often is it updated — and can I download the history?", "acceptedAnswer": {"@type": "Answer",
                       "text": f"Once a day at 04:07 UTC, on the previous {A['session']} close. The full data is free and public: current score, all {A['ncomp']} components, one year of daily history — plus five years of aligned score-and-price history in open JSON. No key, no signup. " + DL_NOTE}})
        return head.replace(inner, '\n' + json.dumps(ld, indent=2, ensure_ascii=False) + '\n    ')
    t = head_from_live(t, live, None, faq_hook)
    if K in IS.ASSET_PAGES:   # today's numbers in the search snippet (gold brings almost all search clicks)
        t = set_meta_description(t, IS.asset_meta(K, cur)[0])
    if not MODE['live'] and 'name="robots"' not in t[:t.index('</head>')]:
        t = t.replace('<title>', '<meta name="robots" content="noindex">\n    <title>', 1)
    # page identity
    if K != 'gold':
        t = rep(t, '<h1>Gold Fear &amp; Greed Index</h1>', f'<h1>{N} Fear &amp; Greed Index</h1>')
        t = rep(t, '> Show gold price</label>', f'> {A["toggle"]}</label>')
        t = rep(t, '<b></b>GLD price</span>', f'<b></b>{A["ticker"]} price</span>')
        t = rep(t, "GLD $'+current[2]", f"{A['ticker']} $'+current[2]")
        t = rep(t, 'GLD is priced in USD per share.', A['price_note'])
        t = rep(t, '<h2 class="cardtitle">Gold sentiment alerts</h2>', f'<h2 class="cardtitle">{N} sentiment alerts</h2>')
        t = rep(t, 'href="https://onoff.markets/gold.html#ctaSection"', f'href="https://onoff.markets/{K}.html#ctaSection"')
    # figures
    by = D.long[K]; ds = sorted(by)[-1826:]; v = [by[d]['score'] for d in ds]
    close = T.last_close(D.run_day, A['crypto']); start = T.sessions_back(close, A['back'], A['crypto']); since = T.short_date(start)
    why = T.why(K, C, sc, since)
    scores = {d: r['score'] for d, r in by.items()}
    c14 = change_since(sc, scores, start)
    c90 = change_cell(sc, scores, D.run_day.isoformat(), 90, False)
    if c14 is None: P.add(K, f'no score near {start}')
    if c90 is None: P.add(K, 'no score about 90 days back')
    ch = c14[1] if c14 else None
    streak, usual = T.zone_run(v)
    price = hs[-1].get('price')
    if not price: P.add(K, 'no price in the latest history entry')
    reader = (f'<section class="box reader" style="--zc:{T.zcolor(sc)}"><div class="eyebrow label"><i class="dot"></i> Current reading</div><div class="heroBody">'
              + gauge(f'{N} sentiment', sc, T.arrow(sc, hs[-2]['score']), A['ring1'], A['ring2'])
              + f'<div><p class="fear{" xl" if T.zname(sc).startswith("Extreme") else ""}">{T.zname(sc)}</p><p class="deck" id="deckTxt">{T.deck(A["subject"], sc, v)}</p></div></div>'
              f'<p class="summary" id="whyTxt">{why}</p>'
              '<div class="metrics">' + (c14[0] if c14 else '<div><strong>–</strong><small>2 weeks</small></div>')
              + (c90[0] if c90 else '<div><strong>–</strong><small>90 days</small></div>')
              + f'<div><strong>{streak} day{"s" if streak != 1 else ""}</strong><small>In zone · usually {usual}</small></div></div></section>')
    r0 = t.index('<section class="box reader">'); r1 = t.index('</section>', r0) + len('</section>'); t = t[:r0] + reader + t[r1:]
    # chart data
    daily = [[d, round(by[d]['score'], 1), round(by[d].get('price') or 0, 2)] for d in ds]   # five years, every day
    full = [[d, round(by[d]['score'], 1)] for d in ds]
    t = sub1(t, r'const daily = \[\[.*?\]\];', lambda m: 'const daily = ' + json.dumps(daily, separators=(',', ':')) + ';', re.S)
    t = re.sub(r'const monthly = \[\[.*?\]\];', 'const monthly = [];', t, count=1, flags=re.S)
    t = sub1(t, r'const full = \[\[.*?\]\];', lambda m: 'const full = ' + json.dumps(full, separators=(',', ':')) + ';', re.S)
    t = sub1(t, r'<noscript>Latest index [^<]*</noscript>', f'<noscript>Latest index {sc}/100. {A["ticker"]} closed at {A["pfmt"](price or 0)}. Enable JavaScript to explore the chart.</noscript>')
    # how unusual: share of days in each zone over four periods
    periods = [(30, '30 days'), (90, '90 days'), (365, '1 year'), (1826, '5 years')]
    shares = {}
    for n, _ in periods:
        vals = [by[d]['score'] for d in ds[-n:]]; cnt = [0] * 5
        for x in vals: cnt[T.zidx(x)] += 1
        shares[n] = [round(k / len(vals) * 100) for k in cnt]
    zi = T.zidx(sc)
    grp = [0, 1] if zi <= 1 else [3, 4] if zi >= 3 else [2]
    word = 'Fear or Extreme Fear' if zi <= 1 else 'Greed or Extreme Greed' if zi >= 3 else 'Neutral'
    p5 = sum(shares[1826][g] for g in grp)
    # the most telling recent period: the one that differs most from the five-year usual (ties: 90 days)
    pick = max((90, 30), key=lambda k: abs(sum(shares[k][g] for g in grp) - p5))
    pn = sum(shares[pick][g] for g in grp)
    say = f'{N} spent <b>{pn}% of the last {pick} days</b> in {word}, against {p5}% over five years.'
    def seg(p, z):
        return (f'<i style="width:{p}%;background:{T.COLORS[z]}" title="{T.ZONES[z]}: {p}% of days">{str(p) + "%" if p >= 10 else ""}</i>' if p else '')
    rows_d = ''.join(f'<div class="dist-row"><span class="dist-lab">{lab}</span><div class="dist-bar" role="img" aria-label="{lab}: '
                     + ', '.join(f'{T.ZONES[z]} {shares[n][z]}%' for z in range(5) if shares[n][z]) + '">'
                     + ''.join(seg(shares[n][z], z) for z in range(5)) + '</div></div>' for n, lab in periods)
    legend = ''.join(f'<span><i style="background:{T.COLORS[z]}"></i>{T.ZONES[z]}</span>' for z in range(5))
    dist = (f'<section class="box dist" id="distCard"><h2 class="cardtitle">Days in each zone</h2>'
            f'<p class="dist-say">{say}</p><div class="dist-rows">{rows_d}</div><div class="zlegend" aria-hidden="true">{legend}</div>'
            '<p class="chartfoot">Share of days spent in each zone. Five-year figures include history recalculated before 2026.</p></section>')
    q0 = t.index('<section class="box dist" id="distCard">'); q1 = t.index('</section>', q0) + len('</section>'); t = t[:q0] + dist + t[q1:]
    # what drives the score
    rows = ''.join(f'<tr><td><div class="name">{A["names"].get(k, k)}</div><div class="detail">{H.escape(since_detail(en_detail(c.get("detail") or ""), since))}</div></td>'
                   f'<td class="num">{round(c["weight"] * 100)}%</td><td class="barcell"><span class="bar"><i style="width:{c["score"]}%"></i></span></td>'
                   f'<td class="num val">{c["score"]:g}</td></tr>' for k, c in C.items())
    tb0 = t.index('<tbody>', t.index('What drives the score?')) + len('<tbody>'); tb1 = t.index('</tbody>', tb0); t = t[:tb0] + rows + t[tb1:]
    # across all markets
    def mrow(a):
        s = D.score[a]; c = T.zcolor(s); here = a == K
        return (f'<a class="mk{" here" if here else ""}" href="{LIVE}{a}.html"><div class="mk-top"><span class="mk-name">{T.NAME[a]}</span>'
                + ('<span class="mk-here">you are here</span>' if here else '')
                + f'<span class="mk-val" style="color:{c}">{round(s)}</span><span class="mk-trend">{T.arrow(s, D.yesterday(a))}</span>'
                f'<span class="mk-zone" style="color:{c}">{T.zname(s)}</span><span class="mk-arr">&#8250;</span></div>'
                f'<div class="mk-track"><span class="mk-dot" style="left:{round(s)}%;background:{c}"></span></div></a>')
    cc = T.zcolor(D.composite)
    rows_html = ('<div class="mks" id="marketRows">' + ''.join(mrow(a) for a in T.A4)
                 + f'<a class="mk mk-all" href="{LIVE}"><div class="mk-top"><span class="mk-dots"><i style="background:{cc}"></i><i style="background:{cc}"></i></span>'
                 f'<span class="mk-name">Market Sentiment</span><span class="mk-here">all four combined</span>'
                 f'<span class="mk-val" style="color:{cc}">{round(D.composite)}</span><span class="mk-trend">{T.arrow(D.composite, D.composite_yesterday())}</span>'
                 f'<span class="mk-zone" style="color:{cc}">{T.zname(D.composite)}</span><span class="mk-arr">&#8250;</span></div></a></div>')
    s0, s1 = block(t, '<div class="mks" id="marketRows">'); t = t[:s0] + rows_html + t[s1:]
    # moving with the market
    s0, s1 = block(live, '<div class="bub" id="bubRoot">'); bub = live[s0:s1]
    for a, b in [('#FFD700', '#efd078'), ('#10b981', '#91b7a3'), ('#4A90E2', '#94afcb'), ('#F7931A', '#d49c76')]: bub = bub.replace(a, b)
    b0, b1 = block(t, '<div class="bub" id="bubRoot">'); t = t[:b0] + bub + t[b1:]
    sc0 = live.index("    (function(){\n      const COL="); sc1 = live.index("    })();", sc0) + len("    })();")
    default = re.search(r"DATA = J\.pairs; setVs\('(\w+)'\)", live[sc0:sc1]).group(1)
    script = re.sub(rf"fetch\('data/correlations-{K}.json'\)[\s\S]*?\}}\);", f"DATA = CORR.pairs; setVs('{default}');", live[sc0:sc1])
    if 'CORR.pairs' not in script: raise ValueError('correlation script not rewired')
    for a, b in [('"gold": "#FFD700"', '"gold": "#efd078"'), ('"bonds": "#10b981"', '"bonds": "#91b7a3"'),
                 ('"stocks": "#4A90E2"', '"stocks": "#94afcb"'), ('"crypto": "#F7931A"', '"crypto": "#d49c76"')]: script = script.replace(a, b)
    j0 = t.index('<script>const CORR = '); j1 = t.index('</script>', j0) + len('</script>')
    t = t[:j0] + '<script>const CORR = ' + json.dumps(D.corr[K], separators=(',', ':')) + ';\n' + script + '\n</script>' + t[j1:]
    # method and FAQ from the live page
    m_in = between(live, '<div class="methodology-body">', '\n                </div>\n            </details>')
    m_in = re.sub(r'href="about.html" style="color: #[0-9A-Fa-f]+;"', f'class="textlink" href="{LIVE}about.html"', m_in)
    a0 = t.index('How this index is calculated</h2></summary><div class="prose">') + len('How this index is calculated</h2></summary><div class="prose">')
    a1 = t.index('</div></details>', a0); t = t[:a0] + m_in + '\n' + t[a1:]
    f_in = between(live, '<div class="faq-body">', '\n                </div>\n            </details>')
    if not re.search(r'<h3>What (is|does) the', f_in):
        f_in = f'\n            <h3>What is the {N} Fear &amp; Greed Index?</h3>\n            <p>' + A['what'].replace('–', '&ndash;').replace('—', '&mdash;') + '</p>' + f_in
    links = (f'<a class="textlink" href="{LIVE}data/{K}-fear-greed.json">daily data</a> and '
             f'<a class="textlink" href="{LIVE}data/history-5y-{K}.json">five-year history</a>')
    if '<h3>How often' in f_in and 'No key, no signup.' in f_in:
        f_in = f_in.replace('in open JSON. No key, no signup.', f'in open JSON: {links}. No key, no signup. {DL_NOTE}', 1)
        if DL_NOTE not in f_in: f_in = f_in.replace('No key, no signup.', f'No key, no signup. {DL_NOTE}', 1)
    else:
        f_in += (f'\n            <h3>How often is it updated &mdash; and can I download the history?</h3>\n            <p>Once a day at 04:07 UTC, on the previous {A["session"]} close. '
                 f'The full data is free and public: current score, all {A["ncomp"]} components, one year of daily history &mdash; plus five years of aligned '
                 f'score-and-price history in open JSON: {links}. No key, no signup. {DL_NOTE}</p>\n')
    a0 = t.index('Frequently asked questions</h2></summary><div class="prose">') + len('Frequently asked questions</h2></summary><div class="prose">')
    a1 = t.index('</div></details>', a0); t = t[:a0] + f_in + t[a1:]
    # shared parts
    t = logo_dots(t, D); t = stamp(t, D); t = menu(t, D, K); t = modal(t, D, K)
    return finish(t), dict(score=sc, why=why, since=since, price=price, ch=ch, streak=streak, usual=usual)


# --------------------------------------------------------------------------- home page
def build_home(D, P, tpl):
    t = tpl; live = (SRC / 'index.html').read_text()
    t = head_from_live(t, live)
    meta, app = IS.home_meta(round(D.composite), {a: round(D.score[a]) for a in T.A4}, D.run_day.isoformat())
    t = set_meta_description(t, meta)
    t = re.sub(r'<script type="application/ld\+json">\s*\{\s*"@context": "https://schema.org",\s*"@type": "WebApplication"[\s\S]*?</script>',
               lambda m: '<script type="application/ld+json">\n' + json.dumps(app, indent=2, ensure_ascii=False) + '\n</script>', t, count=1)
    if not MODE['live'] and 'name="robots"' not in t[:t.index('</head>')]:
        t = t.replace('<title>', '<meta name="robots" content="noindex">\n    <title>', 1)
    ser = {a: {d: r['score'] for d, r in D.long[a].items()} for a in T.A4}
    common = sorted(set.intersection(*[set(ser[a]) for a in T.A4]))
    day, prev = common[-1], common[-2]
    comp = {d: sum(ser[a][d] for a in T.A4) / 4 for d in common}
    win = common[-1826:]; c = comp[day]
    why, markets = T.home_why(day, prev, ser, win)
    c14 = change_since(c, comp, T.sessions_back(T.last_close(D.run_day), 13))
    c90 = change_cell(c, comp, day, 90, False)
    ch = c14[1] if c14 else 0
    streak, usual = T.zone_run([comp[d] for d in win])
    reader = (f'<section class="box reader" style="--zc:{T.zcolor(c)}"><div class="eyebrow label"><i class="dot"></i> Current reading</div><div class="heroBody">'
              + gauge('Market sentiment', c, T.arrow(c, comp[prev]), '#79715a', '#897342')
              + f'<div><p class="fear{" xl" if T.zname(c).startswith("Extreme") else ""}">{T.zname(c)}</p><p class="deck">{T.deck("Market sentiment", c, [comp[d] for d in win])}</p></div></div>'
              f'<p class="summary">{why}</p>'
              '<div class="metrics">' + (c14[0] if c14 else '<div><strong>–</strong><small>2 weeks</small></div>')
              + (c90[0] if c90 else '<div><strong>–</strong><small>90 days</small></div>')
              + f'<div><strong>{streak} day{"s" if streak != 1 else ""}</strong><small>In zone · usually {usual}</small></div></div></section>')
    r0 = t.index('<section class="box reader">'); r1 = t.index('</section>', r0) + len('</section>'); t = t[:r0] + reader + t[r1:]
    t = t.replace('.reader{border-top-color:#f59e0b}.reader .dot{background:#f59e0b}',
                  f'.reader{{border-top-color:{T.zcolor(c)}}}.reader .dot{{background:{T.zcolor(c)}}}')
    # four market cards
    def mini(v, col, uid):
        y = 186 - v * 1.72
        return (f'<svg class="mc-g" viewBox="0 0 200 200" aria-hidden="true"><defs><clipPath id="mb{uid}"><circle cx="100" cy="100" r="86"/></clipPath></defs>'
                f'<circle cx="100" cy="100" r="92" fill="#1e1e1e" stroke="{col}" stroke-opacity=".35" stroke-width="4"/>'
                f'<g clip-path="url(#mb{uid})"><path fill="{col}" fill-opacity=".55" d="M-40 {y:.0f} Q-15 {y-7:.0f} 10 {y:.0f}T60 {y:.0f}T110 {y:.0f}T160 {y:.0f}T210 {y:.0f}T260 {y:.0f}V200H-40Z"/>'
                f'<path fill="{col}" d="M-40 {y+6:.0f} Q-15 {y+14:.0f} 10 {y+6:.0f}T60 {y+6:.0f}T110 {y+6:.0f}T160 {y+6:.0f}T210 {y+6:.0f}T260 {y+6:.0f}V200H-40Z"/></g>'
                f'<text x="100" y="122" text-anchor="middle" fill="#faf9ef" font-family="Arial,sans-serif" font-size="74" font-weight="700" letter-spacing="-4" stroke="#1d1d1d" stroke-width="6" stroke-opacity=".7" paint-order="stroke">{round(v)}</text></svg>')
    def spark(vals, col):
        lo, hi = min(vals), max(vals); pad = (hi - lo) * .15 + 1; lo -= pad; hi += pad
        p = ' '.join(f'{i * 200 / (len(vals) - 1):.1f},{40 - (x - lo) / (hi - lo) * 40:.1f}' for i, x in enumerate(vals))
        return f'<svg class="mc-s" viewBox="0 0 200 40" preserveAspectRatio="none" aria-hidden="true"><polyline points="{p}" fill="none" stroke="{col}" stroke-width="1.6" vector-effect="non-scaling-stroke" stroke-linejoin="round"/></svg>'
    MC = {'gold': '#FFD700', 'bonds': '#10b981', 'stocks': '#4A90E2', 'crypto': '#F7931A'}
    cards = ''
    for a in T.A4:
        v = ser[a][day]; d = v - ser[a][prev]; zc = T.zcolor(v); wc = T.water(v)[0]
        cards += (f'<a class="mc" href="{LIVE}{a}.html" style="--zc:{zc}"><div class="mc-top"><span class="mc-name"><i style="background:{MC[a]}"></i>{T.NAME[a]}</span><span class="mc-arr">&#8250;</span></div>'
                  f'<div class="mc-mid">{mini(v, wc, a)}<div><div class="mc-zone" style="color:{zc}">{T.zname(v)}</div>'
                  + (f'<div class="mc-move">{T.arrow(v, ser[a][prev])} ±0.0</div></div></div>' if abs(d) < 0.05 else
                     f'<div class="mc-move" style="color:{"#22c55e" if d > 0 else "#ef4444"}">{T.arrow(v, ser[a][prev])} {"+" if d > 0 else "−"}{abs(d):.1f}</div></div></div>')
                  + f'{spark([ser[a][x] for x in common[-30:]], MC[a])}<div class="mc-foot">30 days</div></a>')
    s0, s1 = block(t, '<div class="mcgrid">'); t = t[:s0] + '<div class="mcgrid">' + cards + '</div>' + t[s1:]
    # context: only the AI text written for today
    s = D.summary; c0 = t.index('<section class="box context">'); c1 = t.index('</section>', c0) + len('</section>')
    if s.get('source') == 'ai' and s.get('date') == D.run_day.isoformat() and s.get('summary'):
        MC_ = {'gold': '#FFD700', 'bonds': '#10b981', 'stocks': '#4A90E2', 'crypto': '#F7931A'}
        lines = ''.join('<li>' + ('<span class="cx-dots">' + ''.join(f'<i style="background:{MC_[m]}" title="{T.NAME[m]}"></i>' for m in ms) + '</span>' if ms else '')
                        + H.escape(x) + '</li>' for x, ms in T.context_lines(s['summary']))
        ctx = (f'<section class="box context"><div class="ctxhead"><h2 class="cardtitle" style="margin:0!important">Today\'s context</h2>'
               f'<span class="ctxdate">{D.run_day.strftime("%a")} {fmt_day(D.run_day)} · <span class="aitag">AI</span></span></div>'
               f'<ul class="cx-lines">{lines}</ul>'
               '<p class="ctxnote">Written each morning by AI from the day\'s market data. May contain inaccuracies.'
               f'<a class="cx-tr" id="cxTranslate" href="https://translate.google.com/?sl=en&amp;text={quote(s["summary"])}&amp;op=translate" target="_blank" rel="noopener">Translate &#8599;</a></p></section>')
        t = t[:c0] + ctx + t[c1:]
    else:
        P.add('home', 'no AI context for today: block hidden')
        t = t[:c0] + t[c1:]
    # chart data for the five lines
    mood = {}; win5 = []; prevp = None; last = None
    for d in sorted(D.long['stocks']):
        r = D.long['stocks'][d]; cr = D.long['crypto'].get(d); gr = D.long['gold'].get(d)
        trading = prevp is not None and r.get('price') is not None and r['price'] != prevp
        if r.get('price') is not None: prevp = r['price']
        if trading and cr and gr:
            win5.append(((r['score'] + cr['score']) / 2, gr['score'])); win5 = win5[-5:]
            risk = sum(e[0] for e in win5) / len(win5); gl = sum(e[1] for e in win5) / len(win5)
            key = ('b' if gl >= 50 else 'o') if risk >= 50 else ('d' if gl >= 50 else 's')
            last = [key, round(min(abs(risk - 50), abs(gl - 50)), 1)]
        if last: mood[d] = last
    start = (dt.date.fromisoformat(day) - dt.timedelta(days=1825)).isoformat()
    rows = [[d, round(comp[d], 1)] + [round(ser[a][d], 1) for a in T.A4] + mood.get(d, [None, 0]) for d in common if d >= start]
    home = {'rows': rows, 'full': [[d, round(comp[d], 1)] for d in win]}
    t = sub1(t, r'const HOME = \{.*?\};</script>', lambda m: 'const HOME = ' + json.dumps(home, separators=(',', ':')) + ';</script>', re.S)
    t = logo_dots(t, D); t = stamp(t, D); t = menu(t, D, 'home'); t = modal(t, D, 'all')
    return finish(t), dict(score=round(c, 1), why=why, ch=ch, streak=streak, usual=usual, markets=markets)


def build_about(D, P, tpl):
    t = logo_dots(tpl, D); t = menu(t, D, 'about'); t = modal(t, D, 'all')
    return finish(t), {}


# --------------------------------------------------------------------------- checks
def check_page(name, html, info, D, P):
    vis = re.sub(r'<script.*?</script>|<style.*?</style>|<[^>]+>', ' ', html, flags=re.S)
    for bad in ('None', 'NaN', 'undefined', 'nan%', '{{', '}}'):
        if re.search(r'(?<![A-Za-z])' + re.escape(bad) + r'(?![A-Za-z])', vis): P.add(name, f'"{bad}" visible on the page')
    for blk in re.findall(r'<script type="application/ld\+json">(.*?)</script>', html, re.S):
        try: json.loads(blk)
        except Exception as e: P.add(name, f'invalid structured data: {e}')
    if len(html) > 900_000: P.add(name, f'page is large: {len(html) // 1024} KB')
    if name in T.A4:
        if f'>{round(D.score[name])}</text>' not in html: P.add(name, 'gauge score differs from the data file')
        if not info.get('why'): P.add(name, 'empty why sentence')
    if name == 'home' and f'>{round(D.composite)}</text>' not in html: P.add(name, 'home gauge differs from the average of the four')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--data', default=str(REPO / 'data'))
    ap.add_argument('--out', help='folder for the pages (default: preview/, or the site root with --live)')
    ap.add_argument('--check', help='where to write the build report (default: <out>/check.json, or data/pages-check.json with --live)')
    ap.add_argument('--live', action='store_true', help='real pages: no banner, no noindex, links to the real addresses, analytics on')
    a = ap.parse_args()
    MODE['live'] = a.live
    out = Path(a.out or (REPO if a.live else REPO / 'preview')); out.mkdir(parents=True, exist_ok=True)
    check = Path(a.check or (REPO / 'data' / 'pages-check.json' if a.live else out / 'check.json'))
    P = Problems(); report = {'built': [], 'problems': P}
    try:
        D = Data(a.data)
    except Exception as e:
        P.add('data', f'cannot read data files: {e}')
        check.write_text(json.dumps(report, indent=2)); print(json.dumps(report, indent=2)); return 0
    report['run_day'] = D.run_day.isoformat(); report['scores'] = {k: round(v, 1) for k, v in D.score.items()}
    report['composite'] = round(D.composite, 1)
    if D.run_day > T.CALENDAR_END - dt.timedelta(days=45): P.add('calendar', 'NYSE holiday table ends soon: extend texts.NYSE_HOLIDAYS')
    for k in T.A4:
        ts = D.cur[k].get('timestamp', '')[:10]
        if ts != D.run_day.isoformat(): P.add(k, f'data not updated today (timestamp {ts})')
    tpl = {n: (HERE / 'templates' / f'{n}.html').read_text() for n in ('asset', 'home', 'about')}
    jobs = [(k, lambda k=k: build_asset(k, D, P, tpl['asset'])) for k in T.A4] + \
           [('home', lambda: build_home(D, P, tpl['home'])), ('about', lambda: build_about(D, P, tpl['about']))]
    for name, fn in jobs:
        try:
            html, info = fn()
            check_page(name, html, info, D, P)
            (out / ('index.html' if name == 'home' else f'{name}.html')).write_text(html)
            report['built'].append({'page': name, **{k: v for k, v in info.items() if k != 'why'},
                                    'why': re.sub(r'</?b>', '', info.get('why', '')).replace('&amp;', '&')})
        except Exception as e:
            P.add(name, 'build failed: ' + ''.join(traceback.format_exception_only(type(e), e)).strip())
    check.write_text(json.dumps(report, indent=2, ensure_ascii=False, default=str))
    print(f"{'live' if a.live else 'preview'}: {len(report['built'])}/6 pages built for {report.get('run_day')}, {len(P)} problem(s)")
    for p in P: print('  -', p['page'], ':', p['problem'])
    return 0


if __name__ == '__main__':
    sys.exit(main())
