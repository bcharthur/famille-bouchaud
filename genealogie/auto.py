"""Orchestrateur autonome, local, borné et reprenable. Aucun ajout automatique à l'arbre."""
from __future__ import annotations
import argparse, json, re, os
from contextlib import contextmanager
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from html import escape
from urllib.parse import urljoin, urlparse
from bs4 import BeautifulSoup
from .model import claims_from_tree, read_json, write_json, norm, sha, now, year_of, exact_dates, name_match, inside
from .collect import Collector
from . import __main__ as engine

def surname(name):
    return name.split(' / ')[0].split()[-1]

def locality(place):
    p=re.split(r'[;,(/]',place or '')[0].strip()
    return p if 2<len(p)<60 else ''

def task(provider, terms, target):
    terms=[str(t).strip() for t in terms if str(t).strip()]
    return {'id':sha(json.dumps([provider,[norm(t) for t in terms]],ensure_ascii=False).encode())[:24],
            'provider':provider,'terms':terms,'targets':[target],'status':'pending','attempts':0}

def plan(tree, report):
    """Priorité aux liens manquants de la chaîne directe ; diversifie les requêtes."""
    people={p['id']:p for p in tree['people']}
    results={c['id']:c for c in report.get('claims',[])}
    claims=claims_from_tree(tree)
    claims.sort(key=lambda c:(c['kind'] not in ('filiation','mariage'),
        min(people[i].get('gen') or 999 for i in c['persons']),
        c['initial_status'] in ('prouve','documente'), c['id']))
    out=[]
    for c in claims:
        if results.get(c['id'],{}).get('classification')=='candidat_fort' and c['kind']!='filiation':
            continue
        name=c['names'][0].split(' / ')[0];place=locality(c['place']);y=year_of(c['date'])
        out.append(task('archives',[name,place,str(y or '')],c['id']))
        out.append(task('gallica',[name,place],c['id']))
        if c['kind']=='mariage':
            out.append(task('mariages',[surname(n) for n in c['names']],c['id']))
        if place:
            out.append(task('gallica',[surname(name),place],c['id']))
            if c['kind'] in ('naissance','mariage','deces') and y:
                out.append(task('archives',[place,'état civil',str(y)],c['id']))
            if c['kind']=='naissance' and y and 1850<=y<=1906:
                out.append(task('archives',['Parthenay','registres matricules',str(y+20)],c['id']))
        if surname(name).lower()=='bouchaud' and place:
            out.append(task('gallica',['Bouchault',place],c['id']))
    return out

def enqueue(state, tasks):
    for t in tasks:
        old=state['tasks'].get(t['id'])
        if old:
            old['targets']=sorted(set(old['targets']+t['targets']))
        else:state['tasks'][t['id']]=t

def research_archives(collector,t):
    """FranceArchives : pages publiques d'inventaire, jamais actes ni preuves."""
    url='https://francearchives.gouv.fr/fr/search'
    entry=collector.save(url,'metadata','francearchives','Inventaire FranceArchives',
        params={'q':' '.join(t['terms'])},expected=['.html'])
    soup=BeautifulSoup(inside(collector.root,entry['path']).read_bytes(),'html.parser')
    links={}
    for a in soup.select('a[href]'):
        u=urljoin(entry.get('final_url',url),a['href']);p=urlparse(u)
        if p.hostname not in ('francearchives.gouv.fr','www.francearchives.gouv.fr'):continue
        if not re.match(r'^/fr/(facomponent|findingaid|agent|location)/[^/]+/?
        label=' '.join(a.get_text(' ',strip=True).split())
        if len(label)>5:links[u]={'url':u,'title':label[:300],'kind':'metadata'}
    return list(links.values())[:20]

def discover_parents(root, tree, report):
    """Détecte des mentions explicites dans un original ou sa transcription liée.
    Une mention est un candidat de recherche, pas une personne résolue.
    N'interroge jamais les parents possibles d'un enfant né après 1906.
    """
    eligible=[p for p in tree['people'] if not p.get('living') and (year_of(p.get('b')) or 9999)<=1906 and exact_dates(p.get('b',''))]
    people={p['id']:p for p in tree['people']}
    related={}
    for r in tree.get('relations',[]):
        related.setdefault(r['child'],[]).append(people[r['parent']]['n'])
    units=[]
    for p in (root/'preuves/moteur/extractions').glob('*.json'):
        doc=read_json(p,{})
        s=doc.get('source',{})
        if s.get('kind')!='original':continue
        try:
            if sha(inside(root,s['path']).read_bytes())!=s['sha256']:continue
        except (OSError,ValueError,KeyError):continue
        for u in doc.get('units',[]):
            if u.get('method')=='ocr' and (u.get('confidence') or 0)<75:continue
            units.append((s,u))
    for tr in read_json(root/'config/transcriptions.json',[]) or []:
        s=next((x for x in report.get('documents',[]) if x.get('path')==tr['path'] and x.get('sha256')==tr['sha256'] and x.get('kind')=='original'),None)
        try:valid=bool(s and sha(inside(root,s['path']).read_bytes())==s['sha256'])
        except (OSError,ValueError,KeyError):valid=False
        if valid:
            units.append((s,{'text':tr['text'],'page':tr.get('page',1),'method':'transcription'}))
    # AI transcriptions are additional unverified leads, never upgraded to proof.
    for v in (read_json(root/'preuves/moteur/vision.json',{}) or {}).get('documents',[]):
        s=next((x for x in report.get('documents',[]) if x.get('path')==v.get('source') and x.get('sha256')==v.get('sha256') and x.get('kind')=='original'),None)
        try:valid=bool(s and sha(inside(root,s['path']).read_bytes())==s['sha256'])
        except (OSError,ValueError,KeyError):valid=False
        if valid:units.append((s,{'text':v['text'],'page':v['page'],'method':'vision_locale'}))
    # Strict patterns: two or three named tokens; reject bracketed or implicit names.
    named=r"[A-ZÀ-ÖØ-Þ][A-Za-zÀ-ÖØ-öø-ÿ'’-]+(?:[ \t]+[A-ZÀ-ÖØ-Þ][A-Za-zÀ-ÖØ-öø-ÿ'’-]+){1,3}"
    pattern=re.compile(r'\b(?:fils|fille)\s+de\s+('+named+r')\s+et\s+de\s+('+named+r')(?=[,.;\n]|$)')
    result={}
    for s,u in units:
        text=u.get('text','')
        for m in pattern.finditer(text):
            segment=text[max(0,m.start()-250):min(len(text),m.end()+80)]
            for child in eligible:
                if not exact_dates(child['b']) & exact_dates(segment) or not name_match(child['n'],segment):continue
                for name in m.groups():
                    if name_match(name,child['n']) or any(name_match(name,n) for n in related.get(child['id'],[])):continue
                    ident=sha((child['id']+'|'+norm(name)+'|'+s['sha256']+'|'+str(u['page'])).encode())[:24]
                    if ident in result:continue
                    result[ident]={'id':ident,'child':child['id'],'parent_mention':name,
                        'status':'hypothese_a_verifier','place_hint':locality(child.get('place')),
                        'source':s['path'],'sha256':s['sha256'],'page':u['page'],
                        'method':u['method'],'excerpt':segment}
    return list(result.values())

def candidate_tasks(candidates):
    out=[]
    for c in candidates:
        # Only the historical parent mention is queried; no inferred date or identity.
        for provider in ('archives','gallica'):
            out.append(task(provider,[c['parent_mention'],c['place_hint']],c['id']))
    return out

def save_report(base,state):
    tasks=list(state['tasks'].values()); counts={}
    for t in tasks:counts[t['status']]=counts.get(t['status'],0)+1
    summary={'updated':now(),'counts':counts,'candidates':list(state['candidates'].values()),
             'tasks':tasks,'history':state['history'],'seed_errors':state.get('seed_errors',[]),'vision':state.get('vision',{})}
    write_json(base/'auto-resultats.json',summary)
    rows=''.join('<tr><td>'+escape(t['provider'])+'</td><td>'+escape(' / '.join(t['terms']))+'</td><td>'+escape(t['status'])+'</td><td>'+escape(t.get('error',''))+'</td><td>'+str(len(t.get('results',[])))+'</td></tr>' for t in tasks)
    candidates=''.join('<li>'+escape(c['parent_mention'])+' — '+escape(c['source'])+' (page '+str(c['page'])+')<pre>'+escape(c['excerpt'])+'</pre></li>' for c in summary['candidates'])
    links=''.join('<li><a href="'+escape(r['url'],quote=True)+'">'+escape(r.get('title') or r['url'])+'</a></li>' for t in tasks for r in t.get('results',[]) if urlparse(r.get('url','')).scheme=='https' and urlparse(r.get('url','')).hostname in ('gallica.bnf.fr','francearchives.gouv.fr','www.francearchives.gouv.fr'))
    (base/'auto.html').write_text('<!doctype html><meta charset="utf-8"><title>Recherche autonome</title><style>body{font:16px system-ui;max-width:1200px;margin:2em auto}td,th{padding:.5em;border-bottom:1px solid #ccc;text-align:left}pre{white-space:pre-wrap}</style><h1>Recherche autonome</h1><p>Mentions et notices à vérifier, jamais filiations certifiées.</p><p><a href="index.html">Rapport documentaire et annotations</a> | <a href="vision.json">Lectures IA locales (si activées, non vérifiées)</a></p><p>'+escape(str(counts))+'</p><h2>Parents candidats</h2><ul>'+candidates+'</ul><h2>Notices repérées</h2><ul>'+links+'</ul><h2>Journal des recherches</h2><table><tr><th>Agent</th><th>Requête</th><th>Statut</th><th>Incident</th><th>Notices</th></tr>'+rows+'</table>',encoding='utf-8')
    return counts

def analyse(root):
    args=['--root',str(root),'run','--offline','--all-views','--ocr-timeout','90','--max-annotations','200','--input','preuves/a_analyser']
    if engine.main(args)!=0:raise RuntimeError('Analyse documentaire interrompue')
    return read_json(root/'preuves/moteur/resultats.json',{})

def execute(collector,t,cfg):
    before=len(collector.errors)
    if t['provider']=='gallica':
        hits=collector.search([{'terms':t['terms'],'target':','.join(t['targets'])}],3,2,True)
    elif t['provider']=='archives':
        hits=research_archives(collector,t)
    elif t['provider']=='mariages':
        forms=[{**f,'queries':[t['terms']]} for f in cfg.get('forms',[]) if f.get('enabled')]
        if not forms:raise ValueError('Aucun formulaire public configuré')
        prior=set(collector.manifest)
        collector.search_forms(forms)
        hits=[{'url':s['url'],'title':s['title'],'kind':'releve','path':s['path']} for k,s in collector.manifest.items() if k not in prior]
    else:raise ValueError('Agent inconnu')
    errors=collector.errors[before:]
    if errors:
        t['error']=' ; '.join(e['error'] for e in errors)[:1000]
        t['status']='blocked' if any('403' in e['error'] or 'robots.txt' in e['error'] or '401' in e['error'] for e in errors) else 'retry'
    else:
        t['status']='done' if hits else 'no_hits_or_unindexed'
        t.pop('error',None)
    t['results']=hits

def campaign(root, rounds, budget, offline, retry_blocked=False, vision=False):
    base=root/'preuves/moteur';base.mkdir(parents=True,exist_ok=True)
    state_path=base/'auto-state.json'
    state=read_json(state_path,{'tasks':{},'candidates':{},'history':[]})
    tree=read_json(root/'data/genealogie.json');cfg=read_json(root/'config/sources.json',{})
    if not tree:raise ValueError('Arbre absent')
    if retry_blocked:
        state['seeds_attempted']=False
        for t in state['tasks'].values():
            if t['status']=='blocked':t['status']='pending';t['attempts']=0
    report=analyse(root)
    if vision:
        from .vision import transcribe
        try:
            v=transcribe(root,report)
            state['vision']={'documents':len(v['documents']),'errors':v['errors'],'model':v['model']}
            report=analyse(root)
        except Exception as e:
            state['vision']={'documents':0,'errors':[{'error':str(e)}]}
            print('Agent vision indisponible :',e,flush=True)
    collector=Collector(root)
    if not offline and not state.get('seeds_attempted'):
        collector.collect_seeds(cfg.get('seeds',[]))
        state['seeds_attempted']=True
        state['seed_errors']=collector.errors[:]
        write_json(state_path,state)
    # Collecte réseau sérialisée : un seul manifeste et respect des limites des hôtes.
    # Les agents locaux de planification et de découverte travaillent en parallèle.
    for number in range(rounds):
        with ThreadPoolExecutor(max_workers=2) as pool:
            p=pool.submit(plan,tree,report);d=pool.submit(discover_parents,root,tree,report)
            enqueue(state,p.result())
            candidates=d.result()
        for c in candidates:state['candidates'][c['id']]=c
        enqueue(state,candidate_tasks(candidates))
        write_json(state_path,state)
        pending=[t for t in state['tasks'].values() if t['status'] in ('pending','retry') and t['attempts']<2]
        # New documentary discoveries go first; do not starve them behind the initial tree.
        pending.sort(key=lambda t:(not any(x in state['candidates'] for x in t['targets']),t['attempts']))
        if offline or not pending or budget<=0:break
        # Interleave the agents so one provider cannot consume every round.
        selected=[]
        while pending and len(selected)<min(6,budget):
            for provider in ('archives','gallica','mariages'):
                t=next((x for x in pending if x['provider']==provider),None)
                if t is not None and len(selected)<min(6,budget):
                    pending.remove(t);selected.append(t)
            if not any(t['provider'] in ('archives','gallica','mariages') for t in pending):break
        for t in selected:
            if collector.calls>=150 or collector.total_bytes>=collector.budget:break
            print('Agent',t['provider'],':',' / '.join(t['terms']),flush=True)
            t['attempts']+=1
            try:execute(collector,t,cfg)
            except Exception as e:
                t['error']=str(e);t['status']='blocked' if isinstance(e,PermissionError) else 'retry'
            t['updated']=now()
            if t['status']=='retry' and t['attempts']>=2:t['status']='exhausted'
            budget-=1;write_json(state_path,state)
        report=analyse(root)
        state['history'].append({'at':now(),'round':number+1,'assertions':report.get('counts',{}),'documents':len(report.get('documents',[])),'annotations':report.get('annotations',0),'network_errors':collector.errors[:]})
        write_json(state_path,state);save_report(base,state)
        if collector.calls>=150 or collector.total_bytes>=collector.budget:break
    # Last-round discoveries are persisted even if the network budget is exhausted.
    for c in discover_parents(root,tree,report):state['candidates'][c['id']]=c;enqueue(state,candidate_tasks([c]))
    write_json(state_path,state)
    print(json.dumps(save_report(base,state),ensure_ascii=False))
    print('Rapport autonome :',base/'auto.html')

@contextmanager
def campaign_lock(root):
    """Verrou noyau, libéré automatiquement après arrêt brutal du processus."""
    path=root/'preuves/moteur/auto.lock';path.parent.mkdir(parents=True,exist_ok=True)
    with path.open('a+b') as f:
        if f.tell()==0:f.write(b'0');f.flush()
        f.seek(0)
        if os.name=='nt':
            import msvcrt
            try:msvcrt.locking(f.fileno(),msvcrt.LK_NBLCK,1)
            except OSError as e:raise BlockingIOError('Campagne verrouillée') from e
            try:yield
            finally:f.seek(0);msvcrt.locking(f.fileno(),msvcrt.LK_UNLCK,1)
        else:
            import fcntl
            fcntl.flock(f.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
            try:yield
            finally:fcntl.flock(f.fileno(),fcntl.LOCK_UN)

def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root',default='.');p.add_argument('--rounds',type=int,default=5)
    p.add_argument('--budget',type=int,default=24);p.add_argument('--offline',action='store_true')
    p.add_argument('--retry-blocked',action='store_true');p.add_argument('--vision',action='store_true')
    a=p.parse_args(argv)
    if not 1<=a.rounds<=30 or not 1<=a.budget<=120:p.error('Budget hors limites')
    if engine.doctor()!=0:p.error('Installer Tesseract et le français avant la campagne')
    root=Path(a.root).resolve()
    try:
        with campaign_lock(root):
            campaign(root,a.rounds,a.budget,a.offline,a.retry_blocked,a.vision)
    except BlockingIOError:p.error('Une autre campagne est déjà en cours.')
    return 0

if __name__=='__main__':raise SystemExit(main())
,p.path):continue
        if p.username or p.password or p.port not in (None,443):continue
        label=' '.join(a.get_text(' ',strip=True).split())
        if len(label)>5:links[u]={'url':u,'title':label[:300],'kind':'metadata'}
    return list(links.values())[:20]

def discover_parents(root, tree, report):
    """Détecte des mentions explicites dans un original ou sa transcription liée.
    Une mention est un candidat de recherche, pas une personne résolue.
    N'interroge jamais les parents possibles d'un enfant né après 1906.
    """
    eligible=[p for p in tree['people'] if not p.get('living') and (year_of(p.get('b')) or 9999)<=1906 and exact_dates(p.get('b',''))]
    people={p['id']:p for p in tree['people']}
    related={}
    for r in tree.get('relations',[]):
        related.setdefault(r['child'],[]).append(people[r['parent']]['n'])
    units=[]
    for p in (root/'preuves/moteur/extractions').glob('*.json'):
        doc=read_json(p,{})
        s=doc.get('source',{})
        if s.get('kind')!='original':continue
        try:
            if sha(inside(root,s['path']).read_bytes())!=s['sha256']:continue
        except (OSError,ValueError,KeyError):continue
        for u in doc.get('units',[]):
            if u.get('method')=='ocr' and (u.get('confidence') or 0)<75:continue
            units.append((s,u))
    for tr in read_json(root/'config/transcriptions.json',[]) or []:
        s=next((x for x in report.get('documents',[]) if x.get('path')==tr['path'] and x.get('sha256')==tr['sha256'] and x.get('kind')=='original'),None)
        if s and sha(inside(root,s['path']).read_bytes())==s['sha256']:
            units.append((s,{'text':tr['text'],'page':tr.get('page',1),'method':'transcription'}))
    # Strict patterns: two or three named tokens; reject bracketed or implicit names.
    named=r"[A-ZÀ-ÖØ-Þ][A-Za-zÀ-ÖØ-öø-ÿ'’-]+(?:[ \t]+[A-ZÀ-ÖØ-Þ][A-Za-zÀ-ÖØ-öø-ÿ'’-]+){1,3}"
    pattern=re.compile(r'\b(?:fils|fille)\s+de\s+('+named+r')\s+et\s+de\s+('+named+r')(?=[,.;\n]|$)')
    result={}
    for s,u in units:
        text=u.get('text','')
        for m in pattern.finditer(text):
            segment=text[max(0,m.start()-250):min(len(text),m.end()+80)]
            for child in eligible:
                if not exact_dates(child['b']) & exact_dates(segment) or not name_match(child['n'],segment):continue
                for name in m.groups():
                    if name_match(name,child['n']) or any(name_match(name,n) for n in related.get(child['id'],[])):continue
                    ident=sha((child['id']+'|'+norm(name)+'|'+s['sha256']+'|'+str(u['page'])).encode())[:24]
                    result[ident]={'id':ident,'child':child['id'],'parent_mention':name,
                        'status':'hypothese_a_verifier','place_hint':locality(child.get('place')),
                        'source':s['path'],'sha256':s['sha256'],'page':u['page'],
                        'method':u['method'],'excerpt':segment}
    return list(result.values())

def candidate_tasks(candidates):
    out=[]
    for c in candidates:
        # Only the historical parent mention is queried; no inferred date or identity.
        for provider in ('archives','gallica'):
            out.append(task(provider,[c['parent_mention'],c['place_hint']],c['id']))
    return out

def save_report(base,state):
    tasks=list(state['tasks'].values()); counts={}
    for t in tasks:counts[t['status']]=counts.get(t['status'],0)+1
    summary={'updated':now(),'counts':counts,'candidates':list(state['candidates'].values()),
             'tasks':tasks,'history':state['history'],'seed_errors':state.get('seed_errors',[])}
    write_json(base/'auto-resultats.json',summary)
    rows=''.join('<tr><td>'+escape(t['provider'])+'</td><td>'+escape(' / '.join(t['terms']))+'</td><td>'+escape(t['status'])+'</td><td>'+escape(t.get('error',''))+'</td><td>'+str(len(t.get('results',[])))+'</td></tr>' for t in tasks)
    candidates=''.join('<li>'+escape(c['parent_mention'])+' — '+escape(c['source'])+' (page '+str(c['page'])+')<pre>'+escape(c['excerpt'])+'</pre></li>' for c in summary['candidates'])
    links=''.join('<li><a href="'+escape(r['url'],quote=True)+'">'+escape(r.get('title') or r['url'])+'</a></li>' for t in tasks for r in t.get('results',[]) if urlparse(r.get('url','')).scheme=='https' and urlparse(r.get('url','')).hostname in ('gallica.bnf.fr','francearchives.gouv.fr','www.francearchives.gouv.fr'))
    (base/'auto.html').write_text('<!doctype html><meta charset="utf-8"><title>Recherche autonome</title><style>body{font:16px system-ui;max-width:1200px;margin:2em auto}td,th{padding:.5em;border-bottom:1px solid #ccc;text-align:left}pre{white-space:pre-wrap}</style><h1>Recherche autonome</h1><p>Mentions et notices à vérifier, jamais filiations certifiées.</p><p><a href="index.html">Rapport documentaire et annotations</a></p><p>'+escape(str(counts))+'</p><h2>Parents candidats</h2><ul>'+candidates+'</ul><h2>Notices repérées</h2><ul>'+links+'</ul><h2>Journal des recherches</h2><table><tr><th>Agent</th><th>Requête</th><th>Statut</th><th>Incident</th><th>Notices</th></tr>'+rows+'</table>',encoding='utf-8')
    return counts

def analyse(root):
    args=['--root',str(root),'run','--offline','--all-views','--ocr-timeout','90','--max-annotations','200','--input','preuves/a_analyser']
    if engine.main(args)!=0:raise RuntimeError('Analyse documentaire interrompue')
    return read_json(root/'preuves/moteur/resultats.json',{})

def execute(collector,t,cfg):
    before=len(collector.errors)
    if t['provider']=='gallica':
        hits=collector.search([{'terms':t['terms'],'target':','.join(t['targets'])}],3,2,True)
    elif t['provider']=='archives':
        hits=research_archives(collector,t)
    elif t['provider']=='mariages':
        forms=[{**f,'queries':[t['terms']]} for f in cfg.get('forms',[]) if f.get('enabled')]
        if not forms:raise ValueError('Aucun formulaire public configuré')
        prior=set(collector.manifest)
        collector.search_forms(forms)
        hits=[{'url':s['url'],'title':s['title'],'kind':'releve','path':s['path']} for k,s in collector.manifest.items() if k not in prior]
    else:raise ValueError('Agent inconnu')
    errors=collector.errors[before:]
    if errors:
        t['error']=' ; '.join(e['error'] for e in errors)[:1000]
        t['status']='blocked' if any('403' in e['error'] or 'robots.txt' in e['error'] or '401' in e['error'] for e in errors) else 'retry'
    else:
        t['status']='done' if hits else 'no_hits_or_unindexed'
        t.pop('error',None)
    t['results']=hits

def campaign(root, rounds, budget, offline, retry_blocked=False):
    base=root/'preuves/moteur';base.mkdir(parents=True,exist_ok=True)
    state_path=base/'auto-state.json'
    state=read_json(state_path,{'tasks':{},'candidates':{},'history':[]})
    tree=read_json(root/'data/genealogie.json');cfg=read_json(root/'config/sources.json',{})
    if not tree:raise ValueError('Arbre absent')
    if retry_blocked:
        state['seeds_attempted']=False
        for t in state['tasks'].values():
            if t['status']=='blocked':t['status']='pending';t['attempts']=0
    report=analyse(root)
    collector=Collector(root)
    if not offline and not state.get('seeds_attempted'):
        collector.collect_seeds(cfg.get('seeds',[]))
        state['seeds_attempted']=True
        state['seed_errors']=collector.errors[:]
        write_json(state_path,state)
    # Collecte réseau sérialisée : un seul manifeste et respect des limites des hôtes.
    # Les agents locaux de planification et de découverte travaillent en parallèle.
    for number in range(rounds):
        with ThreadPoolExecutor(max_workers=2) as pool:
            p=pool.submit(plan,tree,report);d=pool.submit(discover_parents,root,tree,report)
            enqueue(state,p.result())
            candidates=d.result()
        for c in candidates:state['candidates'][c['id']]=c
        enqueue(state,candidate_tasks(candidates))
        write_json(state_path,state)
        pending=[t for t in state['tasks'].values() if t['status'] in ('pending','retry') and t['attempts']<2]
        # New documentary discoveries go first; do not starve them behind the initial tree.
        pending.sort(key=lambda t:(not any(x in state['candidates'] for x in t['targets']),t['attempts']))
        if offline or not pending or budget<=0:break
        # Interleave the agents so one provider cannot consume every round.
        selected=[]
        while pending and len(selected)<min(6,budget):
            for provider in ('archives','gallica','mariages'):
                t=next((x for x in pending if x['provider']==provider),None)
                if t is not None and len(selected)<min(6,budget):
                    pending.remove(t);selected.append(t)
            if not any(t['provider'] in ('archives','gallica','mariages') for t in pending):break
        for t in selected:
            if collector.calls>=150 or collector.total_bytes>=collector.budget:break
            print('Agent',t['provider'],':',' / '.join(t['terms']),flush=True)
            t['attempts']+=1
            try:execute(collector,t,cfg)
            except Exception as e:
                t['error']=str(e);t['status']='blocked' if isinstance(e,PermissionError) else 'retry'
            t['updated']=now()
            if t['status']=='retry' and t['attempts']>=2:t['status']='exhausted'
            budget-=1;write_json(state_path,state)
        report=analyse(root)
        state['history'].append({'at':now(),'round':number+1,'assertions':report.get('counts',{}),'documents':len(report.get('documents',[])),'annotations':report.get('annotations',0),'network_errors':collector.errors[:]})
        write_json(state_path,state);save_report(base,state)
        if collector.calls>=150 or collector.total_bytes>=collector.budget:break
    # Last-round discoveries are persisted even if the network budget is exhausted.
    for c in discover_parents(root,tree,report):state['candidates'][c['id']]=c;enqueue(state,candidate_tasks([c]))
    write_json(state_path,state)
    print(json.dumps(save_report(base,state),ensure_ascii=False))
    print('Rapport autonome :',base/'auto.html')

def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root',default='.');p.add_argument('--rounds',type=int,default=5)
    p.add_argument('--budget',type=int,default=24);p.add_argument('--offline',action='store_true')
    p.add_argument('--retry-blocked',action='store_true')
    a=p.parse_args(argv)
    if not 1<=a.rounds<=30 or not 1<=a.budget<=120:p.error('Budget hors limites')
    if engine.doctor()!=0:p.error('Installer Tesseract et le français avant la campagne')
    root=Path(a.root).resolve()
    # Exclusive lock prevents simultaneous writes; after an abnormal termination,
    # remove this lock manually only after ensuring the other process has stopped.
    lock=root/'preuves/moteur/auto.lock';lock.parent.mkdir(parents=True,exist_ok=True)
    try:
        with lock.open('x') as f:f.write(now())
    except FileExistsError:p.error('Campagne déjà en cours ou verrou résiduel : '+str(lock))
    try:campaign(root,a.rounds,a.budget,a.offline,a.retry_blocked)
    finally:lock.unlink(missing_ok=True)
    return 0

if __name__=='__main__':raise SystemExit(main())
