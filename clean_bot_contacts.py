#!/usr/bin/env python3
"""One-off: unsubscribe the contacts a bot added through the sign-up form.

From Sat 12 Dec 2026 ~18:00 UTC a bot posted the form ~130 times (rotating
hosting IPs, no confirmation step). This script looks at every contact of the
alert audience and picks those created from BOT_WINDOW_START on.

    python clean_bot_contacts.py           # dry run: counts and lists, writes nothing
    python clean_bot_contacts.py --apply   # sets unsubscribed=true on the picked contacts

Nothing is deleted: an unsubscribed contact can be set back to subscribed.
Contacts created before the window are never touched. The repository and its
Actions logs are public, so addresses are always masked.
Env: RESEND_API_KEY, RESEND_AUDIENCE_ID
"""
import collections
import os
import sys
import time

import requests

KEY = os.environ.get('RESEND_API_KEY')
AUDIENCE = os.environ.get('RESEND_AUDIENCE_ID')
BOT_WINDOW_START = '2026-12-12T12:00:00'   # same value as send_alerts.py
API = f'https://api.resend.com/audiences/{AUDIENCE}/contacts'
H = {'Authorization': f'Bearer {KEY}', 'Content-Type': 'application/json'}


def mask(email):
    name, _, domain = (email or '').partition('@')
    return (name[:1] + '***@' + domain) if domain else '***'


def created(c):
    s = str(c.get('created_at') or '')
    return s[:10] + 'T' + s[11:19] if len(s) >= 19 else ''


def all_contacts():
    out, params = [], {}
    for _ in range(50):
        r = requests.get(API, params=params, headers=H, timeout=30)
        r.raise_for_status()
        res = r.json()
        page = res.get('data', [])
        out += page
        if not res.get('has_more') or not page:
            break
        params = {'limit': 100, 'after': page[-1]['id']}
        time.sleep(0.6)
    return out


def main():
    if not KEY or not AUDIENCE:
        sys.exit('RESEND_API_KEY / RESEND_AUDIENCE_ID missing')
    apply = '--apply' in sys.argv
    contacts = all_contacts()
    no_date = [c for c in contacts if not created(c)]
    if no_date:
        sys.exit(f'STOP: {len(no_date)} contacts without a readable created_at — the window cannot be applied safely.')
    before = [c for c in contacts if created(c) < BOT_WINDOW_START]
    picked = sorted((c for c in contacts if created(c) >= BOT_WINDOW_START), key=created)
    active_before = sum(1 for c in before if not c.get('unsubscribed'))
    print(f'Audience: {len(contacts)} contacts')
    print(f'  created before {BOT_WINDOW_START} UTC: {len(before)} ({active_before} subscribed) — never touched')
    print(f'  created since: {len(picked)} ({sum(1 for c in picked if not c.get("unsubscribed"))} still subscribed)')
    if picked:
        print(f'  first {created(picked[0])} · last {created(picked[-1])}')
        per_day = collections.Counter(created(c)[:10] for c in picked)
        print('  per day: ' + ' · '.join(f'{d} {n}' for d, n in sorted(per_day.items())))
        doms = collections.Counter((c.get('email') or '').partition('@')[2].lower() for c in picked)
        print('  top domains: ' + ' · '.join(f'{d} {n}' for d, n in doms.most_common(12)))
        prefs = collections.Counter(c.get('first_name') or '(empty)' for c in picked)
        print('  preferences field: ' + ' · '.join(f'{p!r} {n}' for p, n in prefs.most_common(5)))
    todo = [c for c in picked if not c.get('unsubscribed')]
    if not apply:
        print(f'\nDRY RUN: nothing written. --apply would unsubscribe {len(todo)} contacts.')
        return
    done, failed = 0, 0
    for c in todo:
        r = requests.patch(f'{API}/{c["id"]}', headers=H, json={'unsubscribed': True}, timeout=30)
        if r.status_code == 200:
            done += 1
        else:
            failed += 1
            print(f'  FAILED {mask(c.get("email"))}: HTTP {r.status_code}')
        time.sleep(0.6)   # Resend: 2 requests a second
    print(f'\nAPPLIED: {done} unsubscribed, {failed} failed. Contacts before {BOT_WINDOW_START} UTC untouched.')


if __name__ == '__main__':
    main()
