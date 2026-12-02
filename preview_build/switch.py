#!/usr/bin/env python3
"""Switch onoff.markets between the old pages and the new ones, in either direction.

    python3 preview_build/switch.py new     # the new pages replace the old ones
    python3 preview_build/switch.py old     # put the old pages back (rollback)
    python3 preview_build/switch.py status  # which site is in place

It works on the local repository only and never commits or pushes: check the
result, then commit and push (the command to use is printed at the end).

What "new" does, stopping before touching anything if a check fails:
  1. keeps the six old pages in preview_build/old_site/ (the rollback copy);
  2. builds the six new pages into a temporary folder (build_preview.py --live)
     and requires 6/6 pages and no build problem;
  3. compares them with the old ones for search engines (seo_compare.py) and
     stops on any blocking difference;
  4. copies them to the site root, writes data/pages-check.json and sets
     site-mode.txt to "new". From then on the daily run rebuilds them there
     (--live) and the watchdog checks them at the root.

What "old" does:
  1. copies the six old pages back from preview_build/old_site/;
  2. runs inject_scores.py so they carry today's numbers right away;
  3. sets site-mode.txt to "old": the daily run goes back to building the
     preview, the watchdog to checking /preview/.
"""
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
PAGES = ['index', 'gold', 'stocks', 'bonds', 'crypto', 'about']
OLD = HERE / 'old_site'
MODE_FILE = REPO / 'site-mode.txt'
MARK = '<meta name="generator" content="onoff-pages">'
FILES = ' '.join([f'{p}.html' for p in PAGES] + ['site-mode.txt', 'data/pages-check.json', 'preview_build/old_site'])


def die(msg):
    print(f'\nSTOPPED, nothing was changed: {msg}')
    sys.exit(1)


def mode():
    try:
        return MODE_FILE.read_text().strip() or 'old'
    except FileNotFoundError:
        return 'old'


def run(args, **kw):
    return subprocess.run([sys.executable] + args, cwd=REPO, capture_output=True, text=True, **kw)


def generated(p):
    return MARK in (REPO / f'{p}.html').read_text()


def to_new():
    if mode() == 'new':
        die('site-mode.txt already says "new".')
    already = [p for p in PAGES if generated(p)]
    if already:
        die(f'these root pages are already generated ones: {already}. Run "switch.py old" first.')
    tmp = Path(tempfile.mkdtemp(prefix='onoff-switch-'))
    r = run(['preview_build/build_preview.py', '--live', '--out', str(tmp), '--check', str(tmp / 'check.json')])
    print(r.stdout.strip().splitlines()[-1] if r.stdout.strip() else r.stderr)
    check = json.loads((tmp / 'check.json').read_text())
    if len(check.get('built', [])) != len(PAGES) or check.get('problems'):
        die(f'build not clean: {len(check.get("built", []))}/6 pages, problems: {check.get("problems")}')
    # the old pages are compared as they are now, before anything moves
    keep = Path(tempfile.mkdtemp(prefix='onoff-old-'))
    for p in PAGES:
        shutil.copy2(REPO / f'{p}.html', keep / f'{p}.html')
    r = run(['preview_build/seo_compare.py', str(keep), str(tmp)])
    summary = [l for l in r.stdout.splitlines() if 'BLOCKING' in l or 'blocking difference' in l]
    print('\n'.join(summary))
    if r.returncode != 0:
        die('the search-engine comparison found blocking differences (see above; full report: '
            f'python3 preview_build/seo_compare.py {keep} {tmp}).')
    # every check passed: now change the files
    OLD.mkdir(exist_ok=True)
    for p in PAGES:
        shutil.copy2(keep / f'{p}.html', OLD / f'{p}.html')
        shutil.copy2(tmp / f'{p}.html', REPO / f'{p}.html')
    shutil.copy2(tmp / 'check.json', REPO / 'data' / 'pages-check.json')
    MODE_FILE.write_text('new\n')
    print(f'\nDone locally: the six new pages are at the root, the old ones kept in {OLD.relative_to(REPO)}/,'
          ' site-mode.txt = new.')
    print('Look at them (python3 -m http.server), then publish:\n'
          f'  git add {FILES} && git commit -m "Switch to the new pages" && git push')


def to_old():
    missing = [p for p in PAGES if not (OLD / f'{p}.html').exists()]
    if missing:
        die(f'no rollback copy for: {missing} (expected in {OLD.relative_to(REPO)}/).')
    if any(MARK in (OLD / f'{p}.html').read_text() for p in PAGES):
        die('the rollback copy contains generated pages, not the old ones.')
    for p in PAGES:
        shutil.copy2(OLD / f'{p}.html', REPO / f'{p}.html')
    MODE_FILE.write_text('old\n')
    r = run(['inject_scores.py'])
    print(r.stdout.strip() or r.stderr.strip())
    if r.returncode != 0:
        print('\nWARNING: inject_scores.py failed; the old pages are back but show the numbers of the day they were saved '
              'until the next morning run (visitors still see today\'s numbers: the old pages load them themselves).')
    still = [p for p in PAGES if generated(p)]
    if still:
        die(f'unexpected: {still} still generated.')
    print('\nDone locally: the old pages are back, site-mode.txt = old (the daily run builds /preview/ again).')
    print('Publish:\n'
          f'  git add {FILES} && git commit -m "Back to the old pages" && git push')


def status():
    gen = [p for p in PAGES if generated(p)]
    print(f'site-mode.txt: {mode()}')
    print(f'generated pages at the root: {gen or "none"}')
    print(f'rollback copy: {"present" if all((OLD / f"{p}.html").exists() for p in PAGES) else "absent"} ({OLD.relative_to(REPO)}/)')


if __name__ == '__main__':
    cmd = sys.argv[1] if len(sys.argv) > 1 else ''
    {'new': to_new, 'old': to_old, 'status': status}.get(cmd, lambda: sys.exit(__doc__))()
