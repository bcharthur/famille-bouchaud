"""Chromium headless: navigation publique bornée, résultats locaux, aucune preuve automatique."""
from __future__ import annotations
import argparse, json, os, re, signal, time
from html import escape
from pathlib import Path
from urllib.parse import urlparse, urljoin, urldefrag
from .investigate import targets, Fetcher, allowed, public_url, secondary_document, rank, surname, full_name, archive_references
from .model import read_json, write_json, norm, sha, now, name_match
from .auto import campaign_lock

DIRECTORY="https://www.relevesdu79.fr/php/affipat2.php?let=B"
FORMS="https://www.relevesdu79.fr/php/afficher.php"
HOSTS={"relevesdu79.fr","www.relevesdu79.fr","archives-deux-sevres-vienne.fr",
       "www.archives-deux-sevres-vienne.fr","francearchives.gouv.fr","www.francearchives.gouv.fr",
       "www.genea86.org","gallica.bnf.fr"}
VARIANTS=("BOUCHAUD","BOUCHAULT","BOUCHAUT","BOUCHAU")
CHALLENGE=re.compile(r"access denied|just a moment|verify you are human|verifiez que vous etes humain|captcha|attention required|acces refuse",re.I)
STOP=False

def stop(*_):
    global STOP
    STOP=True

def permitted(url):
    return public_url(url) and urlparse(url).hostname in HOSTS and not secondary_document({'url':url})

def safe_link(base,href):
    if not href:return None
    u=urldefrag(urljoin(base,href))[0]
    return u if permitted(u) else None

def claim_rows(rows,c):
    """Keep actual historical table rows as clues, never promote to original."""
    out=[]
    wanted=norm(surname(c['names'][0]))
    names=set(VARIANTS) if wanted in {norm(v) for v in VARIANTS} else {surname(c['names'][0])}
    for row in rows:
        t=row.get('text','').strip()
        n=norm(t)
        if not t or len(t)>2500:continue
        if not any(re.search(r'\b'+re.escape(norm(v))+r'\b',n) for v in names):continue
        years=[int(y) for y in re.findall(r'\b(1[5-9]\d{2}|20[0-2]\d)\b',n)]
        if not years or any(y>1926 for y in years) or not any(abs(y-c['year'])<=25 for y in years):continue
        # A surname + year is only a weak clue; require locality or given name.
        if norm(c['commune']) not in n and not name_match(c['names'][0],t):continue
        out.append({'claim':c['id'],'excerpt':t,'cotes':archive_references(t),
                    'links':row.get('links',[])[:8],'status':'indice_releve_non_original'})
    return out[:60]

def add_job(state,url,claim,mode="page",depth=0,term=""):
    if not permitted(url) or depth>3:return
    key=sha((url+'|'+claim+'|'+mode+'|'+term).encode())[:24]
    state['jobs'].setdefault(key,{'url':url,'claim':claim,'mode':mode,'depth':depth,'term':term,'status':'pending','attempts':0})

def plan(root,state,selected):
    tree=read_json(root/'data/genealogie.json')
    old=read_json(root/'preuves/moteur/resultats.json',{}) or {}
    cs=targets(tree,old)
    hints=read_json(root/'config/investigation-hints.json',{}) or {}
    for c in cs:
        for h in hints.get('locations',[]):
            if c['persons'][0]==h['person'] and c['kind'] in h['kinds']:
                from .model import year_of
                c.update(commune=h['commune'],date=h['date'],year=year_of(h['date']))
    if selected:
        cs=[c for c in cs if c['id']==selected]
        if not cs:raise ValueError('Cible historique inconnue : '+selected)
    else:cs=cs[:6]
    for c in cs:
        n=surname(c['names'][0]).upper()
        if n in VARIANTS:
            for v in VARIANTS:add_job(state,FORMS,c['id'],'surname',term=v)
            add_job(state,DIRECTORY,c['id'],'directory')
        for h in hints.get('catalogues',[]):
            if norm(h['commune'])==norm(c['commune']) and h['start']<=c['year']<=h['end']:
                if urlparse(h['url']).path!='/php/afficher.php':add_job(state,h['url'],c['id'])
        # Public result observed independently, not evidence of kinship.
        if n in VARIANTS and norm(c['commune'])=='menigoute' and 1780<=c['year']<=1876:
            add_job(state,'https://www.relevesdu79.fr/php/affiactv3.php?limite=200088',c['id'])
        # Public portal entry already present in repository configuration.
        add_job(state,"https://archives-deux-sevres-vienne.fr/archive/resultats/etatcivil/n:100",c['id'])
    return {c['id']:c for c in cs}

def save(root,state):
    base=root/'preuves/navigation';base.mkdir(parents=True,exist_ok=True)
    write_json(base/'state.json',state)
    def e(v):return escape(str(v),quote=True)
    def link(url,label):
        return '<a rel="noreferrer" href="'+e(url)+'">'+e(label)+'</a>' if permitted(url) else e(label)
    jobs=list(state['jobs'].values())
    rows=''.join('<tr><td>'+e(j['status'])+'</td><td>'+e(j['claim'])+'</td><td>'+link(j['url'],j['term'] or j['url'])+'</td><td>'+e(j.get('error',''))+'</td></tr>' for j in jobs)
    clues=''.join('<article><b>'+e(v['claim'])+'</b><p>'+e(v['excerpt'])+'</p><p>Cotes : '+e(', '.join(v['cotes']))+'</p>'+link(v['url'],'Relevé observé')+' '+ ' '.join(link(u,'Détail') for u in v['links'])+'</article>' for v in state['clues'].values())
    visits=''.join('<li>'+link(v['url'],v.get('title') or v['url'])+' — '+e(v.get('status'))+(' · <a href="'+e(v['capture'])+'">Capture de consultation</a>' if v.get('capture') else '')+'</li>' for v in state['visits'][-100:])
    counts={k:sum(j['status']==k for j in jobs) for k in ('pending','done','blocked','error')}
    html='<!doctype html><meta charset="utf-8"><meta http-equiv="refresh" content="20"><title>Navigation généalogique</title><style>body{font:16px system-ui;max-width:1100px;margin:2em auto;padding:0 1em}table{border-collapse:collapse;width:100%}td,th{border-bottom:1px solid #ccc;padding:.6em;overflow-wrap:anywhere}article{border:1px solid #ccc;padding:1em;margin:1em 0}</style><h1>Chromium — recherche documentaire</h1><p>'+e(state.get('status','initialisation'))+' · '+e(now())+'</p><p>'+e(counts)+' ; indices : '+e(len(state['clues']))+' ; actes originaux validés : 0</p><p>Les relevés, captures et notices ne sont pas des preuves originales. Actualisation toutes les 20 secondes.</p><h2>Indices historiques</h2>'+clues+'<h2>Pages observées</h2><ul>'+visits+'</ul><h2>File persistante</h2><table><tr><th>État</th><th>Cible</th><th>Source</th><th>Incident</th></tr>'+rows+'</table>'
    tmp=base/'index.tmp';tmp.write_text(html,encoding='utf-8');tmp.replace(base/'index.html')

class Navigator:
    def __init__(self,browser,root):
        self.root=root
        self.policy=Fetcher()
        self.context=browser.new_context(locale='fr-FR',user_agent=self.policy.session.headers['User-Agent'],
            accept_downloads=False,service_workers='block',viewport={'width':1366,'height':1000})
        self.context.route('**/*',self.guard)
        self.context.route_web_socket('**/*',lambda ws:ws.close())
        self.page=self.context.new_page()
        self.page.set_default_timeout(12000)
        self.post_url=None
        self.requests=0
        self.blocked=set()
        self.last=0

    def close(self):self.context.close();self.policy.session.close()

    def guard(self,route):
        req=route.request;u=req.url
        if self.requests>=180 or not permitted(u) or urlparse(u).hostname in self.blocked:
            route.abort();return
        if req.method not in ('GET','HEAD') and not (req.method=='POST' and u==self.post_url):
            route.abort();return
        if req.method=='POST':self.post_url=None
        if req.resource_type in ('media','font'):route.abort();return
        try:self.policy.check_robots(u)
        except Exception:route.abort();return
        self.requests+=1
        route.continue_()

    def inspect(self):
        u=self.page.url
        if not permitted(u):raise PermissionError('Navigation hors sources autorisées')
        self.policy.check_robots(u)
        text=self.page.locator('body').inner_text(timeout=12000)
        # Stop on protection/login screens, never solve them.
        title=self.page.title()
        if CHALLENGE.search(norm(title+' '+text[:1800])) or self.page.locator('input[type=password]').count():
            self.blocked.add(urlparse(u).hostname)
            raise PermissionError('Protection ou connexion détectée ; consultation manuelle')
        return title

    def navigate(self,url):
        if not permitted(url):raise PermissionError('Source non autorisée')
        if urlparse(url).hostname in self.blocked:raise PermissionError('Hôte bloqué dans cette session')
        self.policy.check_robots(url)
        time.sleep(max(0,2-(time.monotonic()-self.last)))
        self.last=time.monotonic()
        resp=self.page.goto(url,wait_until='domcontentloaded',timeout=30000)
        if resp and resp.status in (401,403,429):
            self.blocked.add(urlparse(url).hostname);raise PermissionError('HTTP '+str(resp.status))
        if resp and resp.status>=400:raise RuntimeError('HTTP '+str(resp.status))
        self.page.wait_for_timeout(900)
        return self.inspect()

    def surname_form(self,term):
        # Only the public patronym search, uniquely identified by its observed action.
        form=self.page.locator('form').filter(has=self.page.locator('input[type=text],input:not([type])'))
        choices=[]
        for i in range(form.count()):
            f=form.nth(i);action=safe_link(self.page.url,f.get_attribute('action'))
            if not action or not urlparse(action).path.endswith('/affiperv2.php'):continue
            if urlparse(action).hostname!=urlparse(self.page.url).hostname:continue
            fields=f.locator('input[type=text],input:not([type])')
            submit=f.locator('input[type=submit],button[type=submit],button:not([type])')
            if fields.count()==1 and submit.count()==1 and not f.locator('input[type=password],input[type=file]').count():
                choices.append((f,action,fields,submit))
        if len(choices)!=1:raise RuntimeError('Formulaire patronymique non identifié sans ambiguïté')
        f,action,fields,submit=choices[0]
        self.policy.check_robots(action)
        fields.first.fill(term)
        self.post_url=action
        try:
            with self.page.expect_navigation(wait_until='domcontentloaded',timeout=30000) as navigation:
                submit.first.click()
            response=navigation.value
            if response and response.status in (401,403,429):
                self.blocked.add(urlparse(self.page.url).hostname);raise PermissionError('HTTP '+str(response.status))
            if response and response.status>=400:raise RuntimeError('HTTP '+str(response.status))
            self.page.wait_for_timeout(700)
            return self.inspect()
        finally:self.post_url=None

    def observed(self,c,job):
        # Read the rendered DOM, not hidden API responses or guessed endpoints.
        url=self.page.url
        rows=self.page.locator('tr').evaluate_all("""els => els.slice(0,2000).map(e=>({text:e.innerText,links:Array.from(e.querySelectorAll('a[href]')).map(a=>a.href)}))""")
        for r in rows:r['links']=[u for u in r['links'] if permitted(u)]
        clues=claim_rows(rows,c)
        links=self.page.locator('a[href]').evaluate_all("""els => els.slice(0,10000).map(a=>({url:a.href,title:(a.innerText||a.getAttribute('title')||'').trim(),excerpt:(a.closest('tr,li,p')?.innerText||'').slice(0,500)}))""")
        next_links=[]
        for h in links:
            if not permitted(h['url']) or h['url']==url:continue
            if job['mode']=='directory':
                if norm(h['title']) in {norm(v) for v in VARIANTS}:next_links.append(h)
            elif any(h['url'] in r['links'] for r in clues) or rank(h,c)>0:
                # Do not automate download buttons or binary navigation in this worker.
                if not re.search(r'\.(pdf|jpg|jpeg|png|tif|tiff|zip)(?:$|\?)',h['url'],re.I):next_links.append(h)
        return clues,next_links[:8]

def run(root,selected,max_pages,daemon,retry):
    from playwright.sync_api import sync_playwright
    base=root/'preuves/navigation';base.mkdir(parents=True,exist_ok=True)
    # Independent lock; no concurrent writers to investigation state.
    lockroot=base
    with campaign_lock(lockroot):
        state=read_json(base/'state.json',{'jobs':{},'clues':{},'visits':[]})
        by=plan(root,state,selected)
        if retry:
            for j in state['jobs'].values():
                if j['claim'] in by and j['status'] in ('blocked','error'):j['status']='pending'
        state['status']='initialisation Chromium';save(root,state)
        with sync_playwright() as p:
            browser=p.chromium.launch(headless=True,chromium_sandbox=True)
            print('Chromium réel :',browser.version,flush=True)
            n=Navigator(browser,root)
            try:
                processed=0
                while not STOP and processed<max_pages:
                    pending=[j for j in state['jobs'].values() if j['claim'] in by and j['status']=='pending']
                    if not pending:break
                    j=min(pending,key=lambda x:(x['depth'],x['attempts']))
                    # Reuse a single observed page for all selected claims sharing the same job.
                    group=[x for x in pending if (x['url'],x['mode'],x['term'])==(j['url'],j['mode'],j['term'])]
                    for x in group:x['attempts']+=1
                    state['status']='navigation : '+j['url'];save(root,state)
                    print('NAVIGATE',j['claim'],j['url'],j['term'],flush=True)
                    try:
                        title=n.navigate(j['url'])
                        if j['mode']=='surname':title=n.surname_form(j['term'])
                        clues=[];links=[]
                        for x in group:
                            found,follow=n.observed(by[x['claim']],x)
                            clues.extend(found);links.extend(follow)
                            for v in found:
                                v['url']=n.page.url
                                state['clues'][sha((v['claim']+'|'+v['url']+'|'+v['excerpt']).encode())[:24]]=v
                            for h in follow:add_job(state,h['url'],x['claim'],depth=x['depth']+1)
                            x['status']='done';x.pop('error',None)
                        # Screenshots are consultation traces only, never original acts.
                        capture=None
                        if clues:
                            fn=sha((n.page.url+'|'+j['claim']+'|'+j['term']).encode())[:24]+'.png'
                            folder=base/'captures';folder.mkdir(exist_ok=True)
                            try:
                                n.page.screenshot(path=str(folder/fn),full_page=False,timeout=12000)
                                capture='captures/'+fn
                            except Exception as exc:
                                print('Capture indisponible :',str(exc)[:200],flush=True)
                        state['visits'].append({'url':n.page.url,'title':title,'status':'notice ou relevé','capture':capture,'at':now(),'claim_ids':[x['claim'] for x in group]})
                        j['status']='done';j.pop('error',None)
                        print('OBSERVED',len(clues),'indices',len(links),'liens',flush=True)
                    except PermissionError as e:
                        for x in group:x.update(status='blocked',error=str(e))
                    except Exception as e:
                        for x in group:
                            if x['status']!='done':x.update(status='error',error=str(e)[:800])
                    processed+=1;save(root,state)
                    if n.requests>=180 or n.policy.calls>=120:break
            finally:n.close();browser.close()
        state['status']='budget atteint ou file épuisée ; aucune relance automatique des refus';save(root,state)
        print(state['status'],flush=True)
        if daemon:
            # Stay available in Docker without repeating requests or spending resources.
            while not STOP:time.sleep(2)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root',default='.')
    p.add_argument('--target',default=None)
    p.add_argument('--max-pages',type=int,default=30)
    p.add_argument('--daemon',action='store_true')
    p.add_argument('--retry-blocked',action='store_true')
    a=p.parse_args()
    if not 1<=a.max_pages<=60:p.error('1 à 60 pages par campagne')
    signal.signal(signal.SIGTERM,stop);signal.signal(signal.SIGINT,stop)
    run(Path(a.root).resolve(),a.target,a.max_pages,a.daemon,a.retry_blocked)

if __name__=='__main__':main()
