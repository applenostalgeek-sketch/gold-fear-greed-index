"""Replay every saved day through the preview generator and check the pages for internal consistency.

    python3 preview_build/audit_history.py [START] [END]      e.g. 2026-02-05

Read-only on the repository: works in a temporary folder. Days before 2026-02-21 lack prices
in the saved data, so "no price" is expected for them."""
import datetime as dt
import subprocess, json, os, sys, shutil, re, collections, html as H
import tempfile
REPO=os.path.dirname(os.path.dirname(os.path.abspath(__file__))); S=tempfile.mkdtemp(prefix='preview-audit-'); START=sys.argv[1] if len(sys.argv)>1 else '2026-02-21'
sys.path.insert(0, REPO+'/preview_build'); import texts as T
BACK={'gold':13,'stocks':13,'bonds':14,'crypto':13}
A=['gold','bonds','stocks','crypto']
files=[f'{a}-fear-greed.json' for a in A]+[f'history-5y-{a}.json' for a in A]+[f'correlations-{a}.json' for a in A]+['market-summary.json']
log=subprocess.run(['git','-C',REPO,'log','--format=%H %cs','--','data/gold-fear-greed.json'],capture_output=True,text=True).stdout.split('\n')
seen={}
for l in log:
    if l.strip(): h,d=l.split(); seen.setdefault(d,h)
END=sys.argv[2] if len(sys.argv)>2 else '9999'
days=[d for d in sorted(seen) if START<=d<=END]
issues=collections.defaultdict(list); stats=collections.Counter()
def vis(t):
    s=re.sub(r'</?(?:a|strong|em|span|code|i|small)\b[^>]*>','',re.sub(r'<script.*?</script>|<style.*?</style>',' ',t,flags=re.S))
    s=H.unescape(re.sub(r'<(?!/?b>)[^>]+>',' ',s)).replace(' .Markets','')
    s=re.sub(r'</?b>','',s); return re.sub(r'[ \t]+',' ',s)
def flag(rule, d, page, detail): issues[rule].append((d,page,detail[:160]))
for d in days:
    tmp=f'{S}/audit/{d}'; os.makedirs(tmp+'/data',exist_ok=True)
    for f in files:
        r=subprocess.run(['git','-C',REPO,'show',f'{seen[d]}:data/{f}'],capture_output=True)
        if r.returncode==0 and r.stdout: open(f'{tmp}/data/{f}','wb').write(r.stdout)
        else:
            j=json.load(open(f'{REPO}/data/{f}'))
            if 'history' in j and isinstance(j['history'],list): j['history']=[x for x in j['history'] if x.get('date','')<=d]   # no future dates
            json.dump(j,open(f'{tmp}/data/{f}','w'))
    subprocess.run([sys.executable,REPO+'/preview_build/build_preview.py','--data',tmp+'/data','--out',tmp+'/out'],capture_output=True)
    rep=json.load(open(tmp+'/out/check.json'))
    for p in rep['problems']:
        if 'AI context' not in p['problem']: flag('generator problem', d, p['page'], p['problem'])
    if len(rep['built'])<6: flag('pages missing', d, '-', str(len(rep['built'])))
    sc={a:json.load(open(f'{tmp}/data/{a}-fear-greed.json'))['score'] for a in A}
    hist={a:sorted(json.load(open(f'{tmp}/data/{a}-fear-greed.json'))['history'],key=lambda r:r['date']) for a in A}
    comp=sum(sc.values())/4
    pages={p:open(f'{tmp}/out/{p}.html').read() for p in A+['index','about'] if os.path.exists(f'{tmp}/out/{p}.html')}
    for name,t in pages.items():
        v=vis(t); stats['pages']+=1
        for bad in ['None','NaN','undefined','Ext. ','extreme fear','extreme greed','Extreme fear','Extreme greed',' .',' ,',' ;']:
            if bad in v: flag('forbidden text', d, name, bad)
        # logo dots = composite zone colour
        m=re.search(r'<span class="bdots"[^>]*><i style="background:(#[0-9a-f]+)',t)
        if m and m.group(1)!=T.zcolor(comp): flag('logo colour', d, name, f'{m.group(1)} vs {T.zcolor(comp)}')
        # menu scores = data
        for a in A:
            mm=re.search(rf'href="/preview/{a}.html"(?: aria-current="page")?><span class="mn-name">[^<]*</span><span class="mn-val" style="color:(#[0-9a-f]+)">(\d+)</span><span class="mn-zone"[^>]*>([^<]*)<',t)
            if mm and (int(mm.group(2))!=round(sc[a]) or mm.group(3)!=T.zname(sc[a]) or mm.group(1)!=T.zcolor(sc[a])): flag('menu score/zone', d, name, f'{a} {mm.groups()} vs {round(sc[a])} {T.zname(sc[a])}')
        # modal rows
        for a in A:
            mm=re.search(rf'<i class="am-dot"[^>]*></i><span class="am-name">{T.NAME[a]}</span><span class="am-val" style="color:(#[0-9a-f]+)">(\d+)</span><span class="am-zone"[^>]*>([^<]*)<',t)
            if mm and (int(mm.group(2))!=round(sc[a]) or mm.group(3)!=T.zname(sc[a])): flag('alert window score/zone', d, name, f'{a} {mm.groups()}')
    for a in A:
        t=pages.get(a); 
        if not t: continue
        s=sc[a]; z=T.zname(s)
        g=re.search(r'class="fear(?: xl)?">([^<]+)</(?:h2|p)>',t)
        if not g or g.group(1)!=z: flag('reader zone name', d, a, f'{g and g.group(1)} vs {z}')
        if f'style="--zc:{T.zcolor(s)}"' not in t: flag('reader zone colour', d, a, '')
        if f'>{round(s)}</text>' not in t: flag('gauge score', d, a, '')
        deck=re.search(r'id="deckTxt">([^<]+)<',t).group(1)
        if re.search(r'historically low|lowest|five-year low',deck) and round(s)>45: flag('deck vs zone', d, a, f'{deck} ({s})')
        if re.search(r'historically high|highest|five-year high',deck) and round(s)<56: flag('deck vs zone', d, a, f'{deck} ({s})')
        why=vis(re.search(r'id="whyTxt">(.*?)</p>',t,re.S).group(1)).strip()
        if not why: flag('empty why', d, a, '')
        if s<50 and 'biggest lift' in why: flag('why direction', d, a, why)
        if s>=50 and 'biggest drag' in why: flag('why direction', d, a, why)
        if round(s)<=45 and 'that strength' in why: flag('why direction', d, a, why)
        if round(s)>=56 and 'that weakness' in why: flag('why direction', d, a, why)
        if re.search(r'(Stocks|Bonds) (leans|holds|lags|drags|lifts) ',why) or re.search(r'\b(Gold|Crypto) (lean|hold|lag|drag|lift) ',why): flag('verb agreement', d, a, why)
        # arrow vs yesterday
        dy=s-hist[a][-2]['score']; arr=re.search(r'<text x="143"[^>]*>([^<]+)</text>',t).group(1)
        exp='&#8593;' if dy>2 else '&#8595;' if dy<-2 else '&#8594;'
        if H.unescape(arr)!=H.unescape(exp): flag('gauge arrow', d, a, f'{arr} vs {exp} ({dy:+.1f})')
        # one start date per card (sentence, figure, component details); figure = score now - score at that date
        rd=re.search(r'<section class="box reader".*?</section>',t,re.S).group(0)
        dets=H.unescape(' '.join(re.findall(r'<div class="detail">([^<]*)',t)))
        dates=set(re.findall(r'since (\d{1,2} [A-Z][a-z]{2})\b', vis(rd)+' '+dets))
        if len(dates)!=1: flag('one start date per card', d, a, str(dates))
        crypto=a=='crypto'
        start=T.sessions_back(T.last_close(dt.date.fromisoformat(d), crypto), BACK[a], crypto)
        sdict={r['date'][:10]:r['score'] for r in hist[a]}
        old=next((sdict[(start-dt.timedelta(days=k)).isoformat()] for k in range(4) if (start-dt.timedelta(days=k)).isoformat() in sdict), None)
        mm=re.search(r'<strong style="color:#[0-9a-f]+">([−+±])(\d+) pts?</strong><small>since ([^<]+)</small>',rd)
        if not mm or old is None: flag('change figure missing', d, a, '')
        else:
            got=int(mm.group(2))*(-1 if mm.group(1)=='−' else 1)
            if got!=round(s-old) or mm.group(3)!=T.short_date(start): flag('change figure', d, a, f'{mm.groups()} vs {round(s-old)} since {T.short_date(start)}')
        # distribution: sentence matches the bars
        say=vis(re.search(r'<p class="dist-say">(.*?)</p>',t,re.S).group(1))
        mm=re.search(r'spent (\d+)% of the last (30|90) days in (Fear or Extreme Fear|Greed or Extreme Greed|Neutral), against (\d+)%',say)
        if not mm: flag('distribution sentence', d, a, say)
        else:
            bars={}
            for lab,blk in re.findall(r'<span class="dist-lab">([^<]+)</span><div class="dist-bar" role="img" aria-label="([^"]+)"',t):
                bars[lab]={zz:int(p) for zz,p in re.findall(r'(Extreme Fear|Fear|Neutral|Greed|Extreme Greed) (\d+)%',blk)}
            grp={'Fear or Extreme Fear':['Extreme Fear','Fear'],'Greed or Extreme Greed':['Greed','Extreme Greed'],'Neutral':['Neutral']}[mm.group(3)]
            pn=sum(bars.get(mm.group(2)+' days',{}).get(zz,0) for zz in grp); p5=sum(bars.get('5 years',{}).get(zz,0) for zz in grp)
            if pn!=int(mm.group(1)) or p5!=int(mm.group(4)): flag('distribution sentence vs bars', d, a, f'{say} | bars {pn}/{p5}')
            zs=T.zidx(s); want='Fear or Extreme Fear' if zs<=1 else 'Greed or Extreme Greed' if zs>=3 else 'Neutral'
            if mm.group(3)!=want: flag('distribution zone group', d, a, f'{mm.group(3)} vs {want}')
            for lab,b in bars.items():
                if abs(sum(b.values())-100)>3: flag('bar total', d, a, f'{lab} {sum(b.values())}')
        # across all markets rows
        for b in A:
            mm=re.search(rf'href="/preview/{b}.html"><div class="mk-top"><span class="mk-name">[^<]*</span>(?:<span class="mk-here">you are here</span>)?<span class="mk-val" style="color:(#[0-9a-f]+)">(\d+)</span><span class="mk-trend">([^<]+)</span><span class="mk-zone"[^>]*>([^<]+)<',t)
            if not mm: flag('markets row missing', d, a, b); continue
            if int(mm.group(2))!=round(sc[b]) or mm.group(4)!=T.zname(sc[b]): flag('markets row score/zone', d, a, f'{b} {mm.groups()}')
        if t.count('you are here')!=1 or not re.search(rf'class="mk here" href="/preview/{a}.html"',t): flag('you are here', d, a, '')
    t=pages.get('index')
    if t:
        start=T.sessions_back(T.last_close(dt.date.fromisoformat(d)), 13)
        rd=re.search(r'<section class="box reader".*?</section>',t,re.S).group(0)
        mm=re.search(r'<strong style="color:#[0-9a-f]+">([−+±])(\d+) pts?</strong><small>since ([^<]+)</small>',rd)
        cd={}
        for a in A:
            for r in hist[a]: cd.setdefault(r['date'][:10],{})[a]=r['score']
        old=next((sum(cd[x].values())/4 for k in range(4) for x in [(start-dt.timedelta(days=k)).isoformat()] if len(cd.get(x,{}))==4), None)
        if not mm or old is None: flag('home change figure missing', d, 'home', '')
        else:
            got=int(mm.group(2))*(-1 if mm.group(1)=='−' else 1)
            if got!=round(comp-old) or mm.group(3)!=T.short_date(start): flag('home change figure', d, 'home', f'{mm.groups()} vs {round(comp-old)} since {T.short_date(start)}')
        g=re.search(r'class="fear(?: xl)?">([^<]+)</(?:h2|p)>',t)
        if g.group(1)!=T.zname(comp): flag('home zone name', d, 'home', f'{g.group(1)} vs {T.zname(comp)} ({comp:.2f})')
        summ=vis(re.search(r'<p class="summary">(.*?)</p>',t,re.S).group(1))
        cards={T.NAME[a]:T.zname(sc[a]) for a in A}
        mm=re.search(r'All four markets are in (Fear or Extreme Fear|Fear|Greed or Extreme Greed|Greed)\b',summ)
        if mm:
            sidew='Fear' if 'Fear' in mm.group(1) else 'Greed'
            if not all(sidew in z for z in cards.values()): flag('home: all four vs cards', d, 'home', f'{summ} | {cards}')
            if ' or Extreme' not in mm.group(1) and any('Extreme' in z for z in cards.values()): flag('home: extreme not named', d, 'home', summ)
        if 'All four markets are Neutral' in summ and not all(z=='Neutral' for z in cards.values()): flag('home: neutral vs cards', d, 'home', summ)
        mk=re.search(r'<strong>([^<]+)</strong><small>(Markets fearful|Markets greedy|Fearful · greedy)</small>',t)
        nF=sum(1 for z in cards.values() if 'Fear' in z); nG=sum(1 for z in cards.values() if 'Greed' in z)
        if mk:
            if mk.group(2)=='Markets fearful' and mk.group(1)!=f'{nF} of 4': flag('home count', d,'home',mk.groups())
            if mk.group(2)=='Markets greedy' and mk.group(1)!=f'{nG} of 4': flag('home count', d,'home',mk.groups())
            if mk.group(2)=='Fearful · greedy' and mk.group(1)!=f'{nF} · {nG}': flag('home count', d,'home',mk.groups())
        elif 'over 90 days' not in t: flag('home 90-day change missing', d,'home','')
        for nm in re.findall(r'(\w+) (?:holds up best|hold up best|lags behind|lag behind|drags the average down|drag the average down|lifts the average|lift the average) at (\d+)',summ):
            pass
        for a in A:
            mm=re.search(rf'href="/preview/{a}.html" style="--zc:(#[0-9a-f]+)">.*?<div class="mc-zone" style="color:(#[0-9a-f]+)">([^<]+)</div><div class="mc-move"(?: style="color:(#[0-9a-f]+)")?>([^<]+)',t,re.S)
            if not mm: flag('home card missing', d,'home',a); continue
            if mm.group(3)!=T.zname(sc[a]) or mm.group(1)!=T.zcolor(sc[a]): flag('home card zone', d,'home',f'{a} {mm.group(3)}')
            mv=H.unescape(mm.group(5)); dv=sc[a]-hist[a][-2]['score']
            if abs(dv)<0.05 and '±0.0' not in mv: flag('home card move', d,'home',f'{a} {mv} {dv:+.2f}')
            if dv>=0.05 and (mm.group(4)!='#22c55e' or '+' not in mv): flag('home card move colour', d,'home',f'{a} {mv} {dv:+.2f}')
            if dv<=-0.05 and (mm.group(4)!='#ef4444' or '−' not in mv): flag('home card move colour', d,'home',f'{a} {mv} {dv:+.2f}')
    stats['days']+=1
    shutil.rmtree(tmp+'/data')
print('jours audités:',stats['days'], days[0],'->',days[-1],'| pages:',stats['pages'])
if not issues: print('AUCUNE INCOHÉRENCE')
for rule,lst in sorted(issues.items(), key=lambda x:-len(x[1])):
    print(f'\n[{len(lst)}] {rule}')
    for x in [y for y in lst if 'no price' not in y[2]][:10] or lst[:2]: print('   ',x)
