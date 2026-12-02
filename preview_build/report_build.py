#!/usr/bin/env python3
"""After the daily page build: mail the owner if the pages are not right.

The pages are written once a morning by build_preview.py. If that fails, the
site keeps showing yesterday and nothing else would say so, because the build
step can never fail the daily run. This reads the build's check.json and sends
one mail (through incidents.py) when:
  - check.json is missing, unreadable, or from another day (the build crashed
    or timed out before writing it),
  - fewer than 6 pages were written,
  - the build reported problems (each one is listed).
No problem, no mail. It never fails the run.

    python preview_build/report_build.py [path/to/check.json]
"""
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import incidents  # noqa: E402

PAGES = 6
FOOTER = ("Envoyé par le robot quotidien (report_build.py). Les données du jour sont publiées ; "
          "ce sont les pages qui posent problème. Pour relancer : GitHub → Actions → "
          "« Update Gold, Stocks, Crypto & Bonds Fear & Greed Indices » → Run workflow.")


def rows_for(check_path, today):
    """The lines of the mail, or [] when everything is fine."""
    try:
        report = json.loads(Path(check_path).read_text())
    except FileNotFoundError:
        return [('pages', 'Les pages n\'ont pas été fabriquées ce matin', f'{check_path} absent : le site montre encore les pages d\'avant')]
    except Exception as e:
        return [('pages', 'Le rapport de fabrication des pages est illisible', str(e))]
    rows = []
    day = report.get('run_day')
    if day != today:
        rows.append(('pages', 'Les pages n\'ont pas été refaites aujourd\'hui',
                     f'dernier rapport : {day or "sans date"} — le site montre ces pages-là'))
        return rows
    built = len(report.get('built', []))
    if built < PAGES:
        done = ', '.join(b.get('page', '?') for b in report.get('built', [])) or 'aucune'
        rows.append(('pages', f'{built} page(s) sur {PAGES} refaites ce matin', f'refaites : {done} ; les autres montrent la veille'))
    for p in report.get('problems', []):
        rows.append((p.get('page', '?'), p.get('problem', '?'), ''))
    return rows


def main():
    check = sys.argv[1] if len(sys.argv) > 1 else 'preview/check.json'
    today = datetime.now(timezone.utc).strftime('%Y-%m-%d')
    rows = rows_for(check, today)
    if not rows:
        print('Pages: all built, no problem.')
        return
    for page, msg, detail in rows:
        print(f'::warning::pages/{page}: {msg}' + (f' ({detail})' if detail else ''))
    at = datetime.now(timezone.utc).strftime('%H:%M UTC')
    serious = any(r[0] == 'pages' for r in rows)
    subject = (f"OnOff.Markets — pages du {today} NON à jour" if serious
               else f"OnOff.Markets — {len(rows)} problème{'s' if len(rows) > 1 else ''} sur les pages du {today}")
    incidents._send(subject, [{'asset': p, 'message': m, 'detail': d, 'at': at} for p, m, d in rows], footer=FOOTER)


if __name__ == '__main__':
    try:
        main()
    except Exception as e:
        print(f'Page report crashed, run unaffected: {e}')
