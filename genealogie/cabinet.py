"""Cabinet local : hypothèses sourcées, missions et collecte ciblée de relevés.
Les arbres collaborateurs, relevés et notices ne deviennent jamais des preuves originales.
"""
from __future__ import annotations
import argparse, re
from collections import defaultdict
from html import escape
from pathlib import Path
from urllib.parse import urlparse, parse_qs, urlencode
from .model import norm, sha, read_json, write_json, year_of, now
from .auto import campaign_lock

SOURCE='https://gw.geneanet.org/pchargelegue?m=LIST_IND&sz=500&pg=32'
VARIANTS={'bouchaud','bouchault','bouchaut','bouchau','boucheau'}

def namekey(s):
    n=norm(s)
    return ' '.join(sorted('bouchaud' if x in VARIANTS else x for x in n.split()))

def parse_list(text):
    out=[]
    for i,line in enumerate(text.splitlines(),1):
        m=re.search(r'\[(BOUCHAUD [^\]]+)\]\((https://gw\.geneanet\.org/pchargelegue\?[^)]+)\)(.*)',line)
        if not m:continue
        label,url,rest=m.groups()
        url=url.replace(r'\&','&')
        q=parse_qs(urlparse(url).query)
        # Exact profile identity, including occurrence, not merely a name.
        if not q.get('p') or q.get('n')!=['bouchaud']:continue
        ident='gn-'+sha(urlencode({'n':q['n'][0],'p':q['p'][0],'oc':q.get('oc',['0'])[0]}).encode())[:16]
        rest=rest.replace(r'\~','~').strip().strip(',.')
        dates=re.match(r'(~?\d{4})-(\d{4})?',rest)
        birth=int(dates[1].lstrip('~')) if dates else None
        death=int(dates[2]) if dates and dates[2] else None
        parents=[]
        pm=re.search(r'(?:fils|fille)\s+d[eu’\']\s*(.+?)(?=,\s*(?:mari|avec|relation)|$)',rest)
        if pm:
            parents=[x.strip() for x in re.split(r'\s+et\s+',pm[1],maxsplit=1) if '?' not in x]
        unions=[]
        for um in re.finditer(r'mari(?:é|ée)\s+(?:en|vers)\s+(\d{4})\s+avec\s+([^,]+)',rest):
            if '?' not in um[2]:unions.append({'year':int(um[1]),'spouse':um[2].strip(),'approx':'vers '+um[1] in um[0]})
        if not unions:
            u=re.search(r'(?:^|,\s*)avec\s+([^,]+)',rest)
            if u and '?' not in u[1]:unions.append({'year':None,'spouse':u[1].strip(),'approx':True})
        out.append({'id':ident,'name':label,'birth':birth,'death':death,'approx_birth':bool(dates and dates[1].startswith('~')),'parents':parents,'unions':unions,'url':url,'line':i,'status':'hypothese_collaborative','source_excerpt':rest})
    return out

def graph(rows,tree):
    by=defaultdict(list)
    for r in rows:by[namekey(r['name'])].append(r)
    base=defaultdict(list)
    for p in tree.get('people',[]):
        if p.get('living') or not year_of(p.get('b')) or year_of(p.get('b'))>1926:continue
        for n in p['n'].split(' / '):base[namekey(n)].append(p)
    for r in rows:
        possible=[p['id'] for p in base[namekey(r['name'])] if r['birth'] and abs(year_of(p.get('b'))-r['birth'])<=1]
        r['tree_candidates']=list(dict.fromkeys(possible))
    relations=[];missions=[]
    for r in rows:
        historical=bool(r['birth'] and r['birth']<=1926)
        for i,parent in enumerate(r['parents']):
            other=next((x for x in r['parents'] if x!=parent),None)
            candidates=[]
            for p in by[namekey(parent)]:
                if p['id']==r['id']:continue
                if r['birth'] and p['birth'] and not 12<=r['birth']-p['birth']<=75:continue
                if other and not any(namekey(u['spouse'])==namekey(other) for u in p['unions']):continue
                candidates.append(p['id'])
            rid=sha((r['id']+'|parent|'+str(i)).encode())[:20]
            relations.append({'id':rid,'child':r['id'],'parent_label':parent,'parent_candidates':candidates,'status':'hypothese_collaborative','source':r['url']})
            if historical:missions.append({'id':rid,'person_id':r['id'],'kind':'filiation','year':r['birth'],'names':[r['name'],parent],'strategy':['naissance ou baptême','mariage de la personne','actes de fratrie'],'priority':0 if r['tree_candidates'] else 2,'status':'original_a_trouver'})
        for u in r['unions']:
            if not u['year'] or u['year']>1926:continue
            mid=sha((r['id']+'|union|'+str(u['year'])+'|'+u['spouse']).encode())[:20]
            missions.append({'id':mid,'person_id':r['id'],'kind':'mariage','year':u['year'],'names':[r['name'],u['spouse']],'strategy':['acte de mariage','contrat notarié'],'priority':0 if r['tree_candidates'] else 2,'status':'original_a_trouver'})
        for kind,year in [('naissance',r['birth']),('deces',r['death'])]:
            if historical and year and year<=1926:
                missions.append({'id':sha((r['id']+'|'+kind).encode())[:20],'person_id':r['id'],'kind':kind,'year':year,'names':[r['name']],'strategy':['registre paroissial ou état civil'],'priority':1 if r['tree_candidates'] else 3,'status':'original_a_trouver'})
    return {'people':rows,'relations':relations,'missions':sorted(missions,key=lambda m:(m['priority'],m['year'],m['id']))}

def connect_clues(graph,known):
    for clue in known['items']:
        match=[p for p in graph['people'] if namekey(p['name'])==namekey(clue['person']) and p['birth']==clue['birth']]
        if len(match)!=1:continue
        p=match[0]
        clue['person_id']=p['id']
        clue['id']=sha((clue['url']+'|'+clue['date']+'|'+clue['person']).encode())[:20]
        clue['status']='releve_observe_non_original'
        for m in graph['missions']:
            if m['person_id']==p['id'] and m['kind']=='mariage' and m['year']==clue['year'] and namekey(m['names'][1])==namekey(clue['spouse']):
                m['clue_id']=clue['id'];m['status']='releve_identifie_original_manquant';m['priority']=-1
        # A collateral contract is a potential parent corroboration, not a proof.
        for rel in graph['relations']:
            if rel['child']==p['id']:
                rel.setdefault('pistes',[]).append(clue['id'])
    graph['clues']=known['items'];graph['catalogue']=known['catalogue']
    graph['missions'].sort(key=lambda m:(m['priority'],m['year'],m['id']))
    return graph

def write_report(root,g):
    folder=root/'preuves/cabinet';folder.mkdir(parents=True,exist_ok=True)
    write_json(folder/'graphe.json',g)
    def e(v):return escape(str(v),quote=True)
    def a(url,label):return '<a rel="noreferrer" href="'+e(url)+'">'+e(label)+'</a>'
    lookup={p['id']:p for p in g['people']}
    observations=read_json(folder/'observations.json',{}) or {}
    plan=read_json(folder/'plan-ia.json',{}) or {}
    discoveries=read_json(folder/'decouvertes.json',{}) or {}
    review=read_json(folder/'relecture.json',{}) or {}
    review_html='<p>Planification : '+e(plan.get('status','non exécutée'))+' · visites documentaires : '+e(len(discoveries))+' · fichiers IIIF obtenus : '+e(len(review.get('assets',[])))+'</p>'
    for x in review.get('assets',[]):
        review_html+='<article><b>'+e(x['title'])+'</b><p>'+e(x['status'])+'</p><p>'+a(x['url'],'Source')+' · <a href="'+e(x['relative_path'])+'">Document conservé</a></p><p>Droits : '+e(x['rights'])+' ; empreinte '+e(x['sha256'])+'</p><pre style="white-space:pre-wrap">'+e(x.get('excerpt',''))+'</pre></article>'
    for x in discoveries.values():
        review_html+='<article>'+a(x['url'],x.get('title') or x['url'])+' · '+e(x.get('status'))+'<p>'+e(x.get('error',''))+'</p></article>'
    for x in review.get('incidents',[]):
        review_html+='<p>Incident : '+e(x)+'</p>'
    cards=[]
    for c in g['clues']:
        ob=observations.get(c.get('id'),{})
        cap=ob.get('capture')
        detail=ob.get('detail',{})
        detail_html='<p>Détail : '+e(detail.get('status','non consulté'))+' '+e(detail.get('error',''))+'</p>'
        if detail.get('status')=='detail_capture_non_original':
            detail_html+='<p><a href="'+e(detail['capture'])+'">Capture de la fiche détaillée</a> · '+a(detail['url'],'Fiche source')+'</p><p>Cotes observées : '+e(', '.join(detail['cotes']) or 'aucune reconnue')+'</p><pre style="white-space:pre-wrap">'+e(detail['text'])+'</pre>'
            detail_html+=' '.join(a(h['url'],h['label']) for h in detail.get('links',[]))
        cards.append('<article><h3>'+e(c['person'])+' × '+e(c['spouse'])+'</h3><p>'+e(c['date'])+' · '+e(c['notary'])+'</p><p>'+a(c['url'],'Relevé public')+' · '+e(ob.get('status','relevé repéré ; capture locale non exécutée'))+'</p>'+('<p><a href="'+e(cap)+'">Capture de la ligne du relevé (non original)</a></p>' if cap else '') +detail_html+'<p>Original absent. '+e(g['catalogue']['reference'])+' : cote de la table, pas de la minute.</p></article>')
    rows=[]
    for r in g['relations']:
        p=lookup[r['child']]
        names='; '.join(lookup[x]['name']+' ('+str(lookup[x]['birth'] or '?')+')' for x in r['parent_candidates'])
        rows.append('<tr><td>'+a(p['url'],p['name'])+' '+e(p['birth'] or '?')+'</td><td>'+e(r['parent_label'])+'</td><td>'+e(names or 'identité non résolue')+'</td><td>hypothèse</td></tr>')
    missions=''.join('<tr><td>'+e(m['kind'])+'</td><td>'+e(' × '.join(m['names']))+'</td><td>'+e(m['year'])+'</td><td>'+e(m['status'])+'</td><td>'+e(' → '.join(m['strategy']))+'</td></tr>' for m in g['missions'])
    source_people=''.join('<tr><td>'+a(p['url'],p['name'])+'</td><td>'+e(p['birth'] or '?')+'</td><td>'+e(p['death'] or '?')+'</td><td>'+e(' / '.join(p['parents']))+'</td><td>'+e('; '.join(str(u['year'] or '?')+' '+u['spouse'] for u in p['unions']))+'</td></tr>' for p in g['people'])
    html='<!doctype html><meta charset="utf-8"><meta http-equiv="refresh" content="30"><title>Cabinet généalogique</title><style>body{font:15px system-ui;max-width:1250px;margin:2em auto;padding:0 1em;color:#20242a}table{width:100%;border-collapse:collapse}td,th{padding:.5em;border-bottom:1px solid #ddd;text-align:left}article{padding:1em;border:1px solid #ccc;margin:1em 0}h1,h2{color:#243b55}</style><h1>Cabinet généalogique — hypothèses et justificatifs</h1><p>'+e(len(g['people']))+' fiches · '+e(len(g['relations']))+' relations déclarées · '+e(len(g['missions']))+' missions · '+e(len(g['clues']))+' relevés identifiés · 0 originaux nouveaux validés</p><p>Source : '+a(SOURCE,'Liste Geneanet fournie')+'. Aucun arbre officiel modifié. Les homonymes gardent des identifiants distincts.</p><h2>Dossiers documentaires</h2>'+''.join(cards)+'<p>'+a(g['catalogue']['url'],'Inventaire FranceArchives')+' — '+a(g['catalogue']['observed_at'],'Référence de la table')+'</p><h2>Campagne IA : sources et documents</h2>'+review_html+'<h2>Missions de recherche</h2><table><tr><th>Acte</th><th>Personnes</th><th>Année</th><th>État</th><th>Stratégie</th></tr>'+missions+'</table><h2>Filiations hypothétiques</h2><table><tr><th>Enfant</th><th>Parent indiqué</th><th>Profils candidats</th><th>Statut</th></tr>'+''.join(rows)+'</table><h2>Fiches importées</h2><table><tr><th>Profil</th><th>Naissance</th><th>Décès</th><th>Parents</th><th>Unions</th></tr>'+source_people+'</table>'
    tmp=folder/'index.tmp';tmp.write_text(html,encoding='utf-8');tmp.replace(folder/'index.html')

def matches_row(text,clue):
    n=norm(text)
    if not re.search(r'\b'+str(clue['year'])+r'\b',n) or 'contrat' not in n:return False
    if not all(x in n.split() for x in ('pelisson','pierre','joseph')):return False
    given=norm(clue['person']).split()[0]
    if not re.search(r'\b'+re.escape(given)+r'\b',n):return False
    if not any(re.search(r'\b'+re.escape(norm(v))+r'\b',n) for v in clue['variants']):return False
    return any(all(x in n.split() for x in norm(v).split()) for v in clue.get('spouse_variants',[clue['spouse']]))

def matches_detail(text,clue):
    """Reject same-year homonyms and list pages masquerading as detail."""
    n=norm(text)
    given=norm(clue['person']).split()[0]
    if not any(re.search(r'\b(?:'+re.escape(norm(v))+r' '+re.escape(given)+r'|'+re.escape(given)+r' '+re.escape(norm(v))+r')\b',n) for v in clue['variants']):return False
    if not any(all(x in n.split() for x in norm(v).split()) for v in clue.get('spouse_variants',[clue['spouse']])):return False
    year,month,day=map(int,clue['date'].split('-'))
    months=('janvier','fevrier','mars','avril','mai','juin','juillet','aout','septembre','octobre','novembre','decembre')
    return bool(re.search(r'\b0?'+str(day)+r' (?:0?'+str(month)+'|'+months[month-1]+r') '+str(year)+r'\b',n)
                or re.search(r'\b'+str(year)+r' 0?'+str(month)+r' 0?'+str(day)+r'\b',n))

def detail_one(nav,c,caps):
    """Follow only an observed, unique public detail control, no guessed endpoint."""
    from .browser import safe_link, permitted
    from .investigate import archive_references
    nav.navigate(c['url'])
    page=nav.page
    rows=page.locator('tr')
    candidates=[i for i,t in enumerate(rows.all_inner_texts()) if matches_row(t,c) and matches_detail(t,c) and rows.nth(i).locator('tr').count()==0]
    if len(candidates)!=1:raise ValueError('Ligne exacte du contrat absente ou ambiguë')
    row=rows.nth(candidates[0])
    controls=row.locator('a,button,input[type=image],input[type=submit],img[onclick]')
    choices=[]
    for i in range(controls.count()):
        el=controls.nth(i)
        label=el.evaluate("""e=>[e.innerText,e.getAttribute('title'),e.getAttribute('alt'),e.getAttribute('value'),e.getAttribute('src'),...Array.from(e.querySelectorAll('img')).map(i=>[i.alt,i.title,i.src].join(' '))].filter(Boolean).join(' ')""")
        if 'detail' in norm(label) and el.is_visible():choices.append(el)
        elif re.search(r'/detail\.(jpg|png|gif)',label,re.I) and el.is_visible():choices.append(el)
    if len(choices)!=1:raise ValueError('Bouton Détails non identifié sans ambiguïté')
    control=choices[0]
    # The existing route guard still enforces the allowlist, robots and safe methods.
    # A POST is only enabled for the observed public read-only "affi..." form,
    # same host, no password/upload, with the selected detail submit button.
    form=control.evaluate("""e=>{const f=e.form||e.closest('form'); if(!f)return null;return {method:(e.getAttribute('formmethod')||f.method||'get').toLowerCase(),action:e.getAttribute('formaction')||f.action,unsafe:!!f.querySelector('input[type=password],input[type=file]')}}""")
    if form and form['method']=='post':
        action=safe_link(page.url,form['action'])
        if form['unsafe'] or not action or urlparse(action).hostname!=urlparse(page.url).hostname or not re.fullmatch(r'/php/affi[a-z0-9]+\.php',urlparse(action).path,re.I):
            raise PermissionError('Formulaire Détails non reconnu comme consultation publique')
        nav.policy.check_robots(action)
        nav.post_url=action
    before=page.locator('body').inner_text(timeout=12000)
    pages=set(nav.context.pages)
    detail=page
    try:
        control.click(timeout=10000)
        page.wait_for_timeout(1200)
        new=[p for p in nav.context.pages if p not in pages]
        if len(new)>1:raise ValueError('Plusieurs fenêtres Détails ouvertes')
        if new:detail=new[0]
        detail.wait_for_load_state('domcontentloaded',timeout=15000)
        nav.page=detail
        nav.inspect()
        text=detail.locator('body').inner_text(timeout=12000)
        if text==before or not matches_detail(text,c):raise ValueError('Détail non retrouvé ou identité/date non concordante')
        # Refuse results that still contain multiple contract rows, i.e. a list.
        act_rows=[t for t in detail.locator('tr').all_inner_texts() if len(t)<1500 and 'contrat de mariage' in norm(t)]
        if len(act_rows)>2:raise ValueError('Page de liste, pas une fiche individuelle')
        if len(text)>12000:raise ValueError('Fiche trop étendue : relecture manuelle')
        fn=c['id']+'-detail.png'
        detail.screenshot(path=str(caps/fn),full_page=True,timeout=12000)
        links=detail.locator('a[href]').evaluate_all("""els=>els.slice(0,80).map(a=>({url:a.href,label:a.innerText.trim()}))""")
        links=[h for h in links if permitted(h['url']) and h['label'] and re.search(r'archive|acte|vue|transcription|registre',norm(h['label']))][:12]
        return {'status':'detail_capture_non_original','url':detail.url,'capture':'captures/'+fn,'sha256':sha((caps/fn).read_bytes()),'text':text,'cotes':archive_references(text),'links':links,'at':now(),'original':False}
    finally:
        nav.post_url=None
        nav.page=page
        if detail!=page:detail.close()

def collect(root,g,details_only=False):
    from playwright.sync_api import sync_playwright
    from .browser import Navigator
    folder=root/'preuves/cabinet';caps=folder/'captures';caps.mkdir(exist_ok=True)
    observations=read_json(folder/'observations.json',{}) or {}
    with sync_playwright() as pw:
        browser=pw.chromium.launch(headless=True,chromium_sandbox=True)
        nav=Navigator(browser,root)
        try:
            groups=defaultdict(list)
            for c in g['clues']:
                if not details_only and c.get('id') and observations.get(c['id'],{}).get('status')!='releve_capture':groups[c['url']].append(c)
            for url,clues in groups.items():
                print('ARCHIVISTE :',url,flush=True)
                try:
                    nav.navigate(url)
                    rows=nav.page.locator('tr')
                    texts=rows.all_inner_texts()
                    for c in clues:
                        candidates=[i for i,t in enumerate(texts) if matches_row(t,c)]
                        # Only leaf table rows, never a containing table with multiple acts.
                        candidates=[i for i in candidates if rows.nth(i).locator('tr').count()==0]
                        if len(candidates)!=1:
                            observations[c['id']]={'status':'ligne absente ou ambiguë','matches':len(candidates),'at':now()}
                            continue
                        row=rows.nth(candidates[0]);fn=c['id']+'.png'
                        row.screenshot(path=str(caps/fn),timeout=12000)
                        observations[c['id']]={'status':'releve_capture','capture':'captures/'+fn,'url':nav.page.url,'sha256':sha((caps/fn).read_bytes()),'at':now(),'original':False}
                        print('RELEVE CAPTURE (non original) :',c['person'],c['date'],flush=True)
                except Exception as exc:
                    for c in clues:
                        if observations.get(c['id'],{}).get('status')!='releve_capture':
                            observations[c['id']]={'status':'acces impossible','error':str(exc)[:400],'at':now()}
                    print('INCIDENT :',str(exc)[:400],flush=True)
                write_json(folder/'observations.json',observations);write_report(root,g)
            # Keep previous row captures intact; separately attempt the actual detail.
            for c in g['clues']:
                if not c.get('id'):continue
                ob=observations.setdefault(c['id'],{})
                if ob.get('detail',{}).get('status')=='detail_capture_non_original':continue
                print('DETAIL CONTRAT :',c['person'],c['date'],flush=True)
                try:
                    ob['detail']=detail_one(nav,c,caps)
                    print('DETAIL CAPTURE :',c['person'],'cotes:',ob['detail']['cotes'],flush=True)
                except Exception as exc:
                    ob['detail']={'status':'detail_non_obtenu','error':str(exc)[:400],'at':now()}
                    print('DETAIL INCIDENT :',str(exc)[:400],flush=True)
                write_json(folder/'observations.json',observations);write_report(root,g)
            if details_only:return
            # Visit the actual sources selected by the planner; links are observed,
            # never fabricated by the model. No binary navigation here.
            from .browser import permitted
            from .investigate import links_from_html, rank
            plan=read_json(folder/'plan-ia.json',{}) or {}
            discovered=read_json(folder/'decouvertes.json',{}) or {}
            for job in plan.get('jobs',[])[:12]:
                url=job['url'];claim=job['claim']
                if not permitted(url):continue
                key=sha((url+'|'+claim['id']).encode())[:24]
                if key in discovered:continue
                record={'url':url,'claim':claim,'title':job['title'],'status':'notice_non_originale','at':now(),'manifests':[]}
                try:
                    print('AGENT ARCHIVISTE :',claim['id'],url,flush=True)
                    # Explicit manifest observed in actual search: the review worker
                    # independently checks its contents, policy and licence.
                    if 'manifest' in urlparse(url).path.lower() and 'iiif' in url.lower():
                        record['manifests']=[url]
                    else:
                        record['title']=nav.navigate(url)
                        rendered=nav.page.content().encode('utf-8')
                        hits=links_from_html(rendered,nav.page.url,claim)
                        record['manifests']=[h['url'] for h in hits if permitted(h['url']) and 'manifest' in urlparse(h['url']).path.lower() and 'iiif' in h['url'].lower()][:3]
                        record['links']=[h['url'] for h in hits if permitted(h['url'])][:10]
                        record['status']='notice_consultee_non_originale'
                except Exception as exc:
                    record.update(status='acces_impossible',error=str(exc)[:400])
                    print('INCIDENT :',str(exc)[:400],flush=True)
                discovered[key]=record
                write_json(folder/'decouvertes.json',discovered)
                write_report(root,g)
                if nav.requests>=180 or nav.policy.calls>=120:break
        finally:nav.close();browser.close()

def build_graph(root):
    rows=parse_list((root/'config/pchargelegue-bouchaud.md').read_text(encoding='utf-8'))
    return connect_clues(graph(rows,read_json(root/'data/genealogie.json')),read_json(root/'config/cabinet-clues.json'))

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root',default='.')
    p.add_argument('--collect',action='store_true')
    p.add_argument('--details-only',action='store_true',help='Ouvrir les trois fiches ciblées, sans Tavily ni Qwen')
    a=p.parse_args();root=Path(a.root).resolve()
    folder=root/'preuves/cabinet';folder.mkdir(parents=True,exist_ok=True)
    with campaign_lock(folder):
        g=build_graph(root)
        write_report(root,g)
        print('Cabinet:',len(g['people']),'fiches;',len(g['relations']),'filiations;',len(g['missions']),'missions;',len(g['clues']),'relevés',flush=True)
        if a.collect or a.details_only:collect(root,g,details_only=a.details_only)
        print('Rapport :',folder/'index.html',flush=True)

if __name__=='__main__':main()
