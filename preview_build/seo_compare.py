#!/usr/bin/env python3
"""Compare what search engines read on the old pages and on the generated ones.

    python3 preview_build/seo_compare.py OLD_DIR NEW_DIR

OLD_DIR holds the current pages (index.html, gold.html, ...), NEW_DIR the pages
built with `build_preview.py --live --out NEW_DIR`. For each page it prints the
head tags, headings, structured data, FAQ questions, internal links, amount of
visible text and key phrases, side by side, and flags what was lost.
Read-only; exit code 1 when a blocking difference is found.
"""
import html as H
import json
import re
import sys
from pathlib import Path

PAGES = ['index', 'gold', 'stocks', 'bonds', 'crypto', 'about']
KEYS = {
    'index': ['fear & greed', 'market sentiment', 'gold', 'stocks', 'bonds', 'crypto'],
    'gold': ['gold fear & greed index', 'gold sentiment', 'gld', 'vix', 'real rates', 'dollar'],
    'stocks': ['stocks fear & greed index', 'stock market sentiment', 's&p 500', 'vix', 'junk bond'],
    'bonds': ['bonds fear & greed index', 'bond market sentiment', 'tlt', 'yield curve', 'real rates'],
    'crypto': ['crypto fear & greed index', 'crypto sentiment', 'bitcoin', 'volatility', 'dominance'],
    'about': ['methodology', 'data sources', 'fear & greed'],
}


def head_of(t):
    return t[:t.index('</head>')] if '</head>' in t else t


def tag(head, attr, name):
    m = re.search(rf'<meta {attr}="{re.escape(name)}" content="([^"]*)"', head)
    return H.unescape(m.group(1)) if m else None


def visible(t):
    b = t[t.index('<body'):] if '<body' in t else t
    b = re.sub(r'<script.*?</script>|<style.*?</style>|<svg.*?</svg>', ' ', b, flags=re.S)
    return re.sub(r'\s+', ' ', H.unescape(re.sub(r'<[^>]+>', ' ', b))).strip()


def facts(t):
    head = head_of(t)
    lds = []
    for blk in re.findall(r'<script type="application/ld\+json">(.*?)</script>', t, re.S):
        try:
            lds.append(json.loads(blk))
        except Exception as e:
            lds.append({'@type': f'INVALID ({e})'})
    types = sorted(d.get('@type', '?') for d in lds if isinstance(d, dict))
    faq = [q.get('name') for d in lds if isinstance(d, dict) and d.get('@type') == 'FAQPage' for q in d.get('mainEntity', [])]
    canon = re.search(r'<link rel="canonical" href="([^"]+)"', head)
    title = re.search(r'<title>(.*?)</title>', head, re.S)
    h1 = [visible('<body>' + x + '</body>') for x in re.findall(r'<h1[^>]*>(.*?)</h1>', t, re.S)]
    h2 = [visible('<body>' + x + '</body>') for x in re.findall(r'<h2[^>]*>(.*?)</h2>', t, re.S)]
    h3 = re.findall(r'<h3[^>]*>', t)
    links = sorted(set(re.findall(r'href="(?:https://onoff\.markets)?/?([a-z0-9-]*\.html|)(?:[#?][^"]*)?"', t)))
    text = visible(t)
    return {
        'title': H.unescape(title.group(1).strip()) if title else None,
        'description': tag(head, 'name', 'description'),
        'canonical': canon.group(1) if canon else None,
        'robots': tag(head, 'name', 'robots'),
        'og:title': tag(head, 'property', 'og:title'), 'og:description': tag(head, 'property', 'og:description'),
        'og:url': tag(head, 'property', 'og:url'), 'og:image': tag(head, 'property', 'og:image'),
        'twitter:card': tag(head, 'name', 'twitter:card'), 'twitter:image': tag(head, 'name', 'twitter:image'),
        'lang': (re.search(r'<html lang="([^"]+)"', t) or [None, None])[1],
        'analytics': 'G-LG19C5SPCF' in head,
        'h1': h1, 'h2': h2, 'h3 count': len(h3), 'ld types': types, 'faq': faq,
        'links': [l or '/' for l in links], 'words': len(text.split()), 'text': text.lower(),
    }


def main():
    old_dir, new_dir = Path(sys.argv[1]), Path(sys.argv[2])
    blocking = 0
    for p in PAGES:
        o, n = facts((old_dir / f'{p}.html').read_text()), facts((new_dir / f'{p}.html').read_text())
        print(f'\n=================== {p}.html')
        for k in ['title', 'description', 'canonical', 'robots', 'lang', 'analytics', 'og:title', 'og:description',
                  'og:url', 'og:image', 'twitter:card', 'twitter:image']:
            same = o[k] == n[k]
            print(f'  {"=" if same else "≠"} {k:15} old: {o[k]}')
            if not same:
                print(f'    {"":15} new: {n[k]}')
        for k in ['canonical', 'og:url', 'og:image', 'lang']:
            if o[k] != n[k]: blocking += 1; print(f'  !! BLOCKING: {k} changed')
        if n['robots'] and 'noindex' in n['robots']: blocking += 1; print('  !! BLOCKING: noindex on the new page')
        if not n['analytics']: blocking += 1; print('  !! BLOCKING: no analytics on the new page')
        if not n['title'] or not n['description']: blocking += 1; print('  !! BLOCKING: missing title or description')
        print(f'  h1     old: {o["h1"]}\n         new: {n["h1"]}')
        if len(n['h1']) != 1: blocking += 1; print('  !! BLOCKING: the new page needs exactly one h1')
        print(f'  h2     old: {o["h2"]}\n         new: {n["h2"]}')
        print(f'  h3     old: {o["h3 count"]}  new: {n["h3 count"]}')
        print(f'  structured data  old: {o["ld types"]}\n                   new: {n["ld types"]}')
        if any('INVALID' in x for x in n['ld types']): blocking += 1; print('  !! BLOCKING: invalid structured data')
        lost_types = sorted(set(o['ld types']) - set(n['ld types']))
        if lost_types: print(f'  !  structured data lost: {lost_types}')
        lost_q = [q for q in o['faq'] if q not in n['faq']]
        added_q = [q for q in n['faq'] if q not in o['faq']]
        print(f'  FAQ questions    old: {len(o["faq"])}  new: {len(n["faq"])}' + (f'\n     lost: {lost_q}' if lost_q else '') + (f'\n     added: {added_q}' if added_q else ''))
        lost_l = sorted(set(o['links']) - set(n['links'])); add_l = sorted(set(n['links']) - set(o['links']))
        print(f'  internal links   old: {len(o["links"])}  new: {len(n["links"])}' + (f'\n     lost: {lost_l}' if lost_l else '') + (f'\n     added: {add_l}' if add_l else ''))
        print(f'  visible words    old: {o["words"]}  new: {n["words"]}  ({(n["words"] - o["words"]) / max(o["words"], 1):+.0%})')
        kp = [(k, o['text'].count(k), n['text'].count(k)) for k in KEYS[p]]
        print('  key phrases      ' + ' · '.join(f'"{k}" {a}→{b}' for k, a, b in kp))
        for k, a, b in kp:
            if a and not b: print(f'  !  key phrase gone: "{k}"')
    print(f'\n{blocking} blocking difference(s)')
    return 1 if blocking else 0


if __name__ == '__main__':
    sys.exit(main())
