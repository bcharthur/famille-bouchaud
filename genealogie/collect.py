"""Collection limitée, reproductible, via API documentées et liens publics déclarés."""
from __future__ import annotations
import json, re, time, urllib.robotparser
from pathlib import Path
from urllib.parse import urlparse, urljoin, urldefrag
import requests
from defusedxml import ElementTree as ET
from bs4 import BeautifulSoup
from .model import sha, now, norm, year_of, write_json, read_json, inside

UA='FamilleBouchaudRecherche/1.0 (recherche genealogique privee; requetes limitees)'
HOSTS={'gallica.bnf.fr','memoiredelouin.fr','www.memoiredelouin.fr','upload.wikimedia.org','www.geneanet.org','gw.geneanet.org','geneafrance.net','www.geneafrance.net','archives-deux-sevres-vienne.fr','www.archives-deux-sevres-vienne.fr','www.relevesdu79.fr','relevesdu79.fr','www.genea86.org','www.data.gouv.fr','static.data.gouv.fr','www.insee.fr','www.memoiredeshommes.sga.defense.gouv.fr','memoiredeshommes.defense.gouv.fr','francearchives.gouv.fr','www.francearchives.gouv.fr','www.museedelaresistanceenligne.org','stalags.org','www.acte-deces.fr'}
MAX_BYTES=60*1024*1024
class Collector:
    def __init__(self,root,delay=1.5,max_bytes=MAX_BYTES):
        self.root=Path(root);self.delay=max(1.0,delay);self.max_bytes=max_bytes;self.session=requests.Session();self.session.headers['User-Agent']=UA
        self.last=0;self.robots={};self.errors=[];self.manifest=read_json(self.root/'preuves/moteur/manifest.json',{}) or {};self.calls=0;self.total_bytes=0;self.budget=160*1024*1024
    def _pause(self):
        time.sleep(max(0,self.delay-(time.monotonic()-self.last))); self.last=time.monotonic()
    def _validate(self,url):
        u=urlparse(url)
        if u.scheme!='https' or u.hostname not in HOSTS or u.username or u.password or u.port not in (None,443):raise ValueError('URL hors domaines autorisés: '+url)
    def _raw(self,url,params=None,method="GET"):
        for i in range(5):
            self._validate(url);self._pause();self.calls+=1
            r=self.session.request(method,url,params=params if method=="GET" else None,data=params if method=="POST" else None,timeout=(8,35),stream=True,allow_redirects=False)
            if r.status_code in (301,302,303,307,308):
                new=urljoin(r.url,r.headers['Location']);status=r.status_code;r.close()
                if method=='POST' and urlparse(new).hostname!=urlparse(url).hostname:raise PermissionError('Redirection POST hors origine')
                url=new
                if status in (301,302,303):method='GET';params=None
                continue
            if r.status_code in (401,403,429):
                status=r.status_code;r.close();raise PermissionError(f'HTTP {status}: accès refusé ou limite, aucun contournement')
            try:
                r.raise_for_status(); n=0;chunks=[]
                if int(r.headers.get('Content-Length') or 0)>self.max_bytes:raise ValueError('Taille supérieure au budget')
                for block in r.iter_content(65536):
                    n+=len(block)
                    if n>self.max_bytes or self.total_bytes+n>self.budget:raise ValueError('Budget réseau dépassé')
                    chunks.append(block)
                self.total_bytes+=n;return b''.join(chunks),r.headers.get('Content-Type',''),r.url
            finally:r.close()
        raise ValueError('Trop de redirections')
    def _robots_allowed(self,url):
        u=urlparse(url);base=f'{u.scheme}://{u.netloc}'
        if base not in self.robots:
            rp=urllib.robotparser.RobotFileParser();rp.set_url(base+'/robots.txt')
            try: raw,_,_=self._raw(base+'/robots.txt');rp.parse(raw.decode('utf-8','replace').splitlines())
            except requests.HTTPError as e:
                if e.response is not None and e.response.status_code==404:rp.parse(['User-agent: *','Disallow:'])
                else:raise
            self.robots[base]=rp
        if not self.robots[base].can_fetch(UA,url):raise PermissionError('robots.txt interdit cette URL')
    def get(self,url,params=None,api=False,method="GET"):
        # Only documented Gallica machine endpoints skip robots check; other links respect robots.
        self._validate(url)
        if self.calls>=180:raise ValueError('Budget de 180 requêtes atteint')
        if not (api and urlparse(url).hostname=='gallica.bnf.fr'):self._robots_allowed(url)
        return self._raw(url,params,method)
    def _err(self,label,e):self.errors.append({'source':label,'error':str(e),'time':now()})
    def save(self,url,kind,group,title='',params=None,api=False,expected=None,meta=None,method="GET"):
        key=sha(json.dumps([url,params or {},method],sort_keys=True).encode())[:20]
        old=self.manifest.get(key)
        if old:
            p=inside(self.root,old['path'])
            if p.is_file() and sha(p.read_bytes())==old['sha256']:return old
        raw,ct,final=self.get(url,params,api,method)
        if raw.startswith(b'%PDF-'):ext='.pdf'
        elif raw.startswith(b'\xff\xd8\xff'):ext='.jpg'
        elif raw.startswith(b'\x89PNG\r\n\x1a\n'):ext='.png'
        elif 'xml' in ct or raw.lstrip().startswith(b'<?xml'):ext='.xml'
        elif 'json' in ct:ext='.json'
        elif 'html' in ct:ext='.html'
        elif 'text/plain' in ct or 'csv' in ct:ext='.txt' if 'csv' not in ct else '.csv'
        else:raise ValueError('Format inconnu: '+ct)
        if expected and ext not in expected:raise ValueError('Réponse inattendue (page login/erreur possible): '+ext)
        if ext=='.html' and re.search(rb'<title>[^<]*(?:captcha|access denied|connexion|sign in|just a moment)',raw[:100000],re.I):raise PermissionError('Page de connexion ou challenge, non conservée')
        path='preuves/moteur/documents/'+key+ext;p=inside(self.root,path);p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(raw)
        entry={'id':key,'path':path,'url':url,'final_url':final,'kind':kind,'group':group,'title':title,'sha256':sha(raw),'bytes':len(raw),'retrieved':now(),'meta':meta or {},'request_method':method,'request_params':params or {}}
        self.manifest[key]=entry;self.flush();return entry
    def flush(self):write_json(self.root/'preuves/moteur/manifest.json',self.manifest)
    def collect_seeds(self,seeds):
        for s in seeds:
            if not s.get('download',False):continue
            try:self.save(s['url'],s['kind'],s['group'],s.get('title',''),api=s.get('api',False),expected=s.get('expected'),meta=s.get('meta',{}))
            except Exception as e:self._err(s['url'],e)
    def search_forms(self, forms):
        """Use only explicitly configured public marriage search forms; fail closed if ambiguous."""
        for config in forms:
            if not config.get('enabled',False):continue
            try:
                raw,_,final=self.get(config['url']);action,method,fields,defaults=discover_marriage_form(raw,final,config.get('field_names'))
                for query in config.get('queries',[])[:5]:
                    # No credentials or hidden session tokens are copied to a form action.
                    params={**defaults,fields[0]:query[0],fields[1]:query[1]}
                    try:self.save(action,'releve',config['group'],f"Recherche mariage {query[0]} × {query[1]}",params=params,method=method,expected=['.html'],meta={'form_page':config['url'],'query':query})
                    except Exception as e:self._err(config['url']+' '+str(query),e)
            except Exception as e:self._err(config['url'],e)

    def sru(self,query,limit):
        params={'operation':'searchRetrieve','version':'1.2','query':query,'maximumRecords':min(limit,10),'startRecord':1}
        raw,_,_=self.get('https://gallica.bnf.fr/SRU',params,api=True)
        root=ET.fromstring(raw);records=[]
        for record in root.findall('.//{*}recordData'):
            ids=[e.text or '' for e in record.findall('.//{*}identifier')]
            arks=[m.group(1) for v in ids for m in re.finditer(r'ark:/12148/([a-z0-9]+)',v,re.I)]
            if not arks:continue
            vals=lambda k:[e.text or '' for e in record.findall('.//{*}'+k)]
            records.append({'ark':arks[0],'title':' | '.join(vals('title')),'rights':' | '.join(vals('rights')),'date':' | '.join(vals('date')),'query':query})
        return records
    def search(self,queries,max_records=3,max_pages=2,download_pages=True):
        discovered=[];seen=set()
        for q in queries:
            terms=[t.replace('"','').strip() for t in q['terms'] if t.strip()];query=' and '.join('gallica all "'+t+'"' for t in terms)
            if not terms:continue
            try: records=self.sru(query,max_records)
            except Exception as e:self._err(query,e);continue
            for rec in records:
                ark=rec['ark']; pair=(ark,terms[0])
                if pair in seen:continue
                seen.add(pair);rec['url']='https://gallica.bnf.fr/ark:/12148/'+ark;rec['target']=q.get('target','');discovered.append(rec)
                if not download_pages:continue
                # Only when metadata explicitly says public domain. The historic source is not an état civil act.
                if not any(x in norm(rec['rights']) for x in ('domaine public','public domain')):continue
                try:
                    raw,_,_=self.get('https://gallica.bnf.fr/services/ContentSearch',{'ark':ark,'query':terms[0]},api=True)
                    rr=ET.fromstring(raw);pages=[]
                    for el in rr.findall('.//{*}p_id'):
                        m=re.search(r'PAG_(\d+)',el.text or '')
                        if m and int(m.group(1))>0:pages.append(int(m.group(1)))
                    for page in list(dict.fromkeys(pages))[:max_pages]:
                        base='https://gallica.bnf.fr/iiif/ark:/12148/'+ark+'/f'+str(page)
                        self.save(base+'/full/!1800,1800/0/native.jpg','contexte','gallica:'+ark,rec['title'],api=True,expected=['.jpg','.png'],meta={'ark':ark,'page':page,'rights':rec['rights'],'source':'BnF Gallica'})
                        try:self.save('https://gallica.bnf.fr/RequestDigitalElement','contexte','gallica:'+ark,rec['title'],params={'O':ark,'E':'ALTO','Deb':page},api=True,expected=['.xml'],meta={'ark':ark,'page':page,'source':'BnF Gallica ALTO'})
                        except Exception as e:self._err(ark+':ALTO',e)
                except Exception as e:self._err(ark,e)
        write_json(self.root/'preuves/moteur/discoveries.json',discovered);return discovered

def build_queries(claims,limit):
    # Prioritize the oldest gaps; use names and a commune only when the tree records one.
    ranking=sorted((c for c in claims if c['kind'] in ('filiation','mariage') and c['initial_status'] in ('hypothese','collaboratif') and c.get('date')),key=lambda c:year_of(c['date']) or 9999)
    result=[];seen=set()
    for c in ranking:
        names=c['names']; name=names[0].split(' / ')[0].split(); surname=name[-1]; place=re.split(r'[;(/,]',c.get('place',''))[0].strip()
        if not place or len(place)>45:continue
        terms=[surname,place]; k=tuple(terms)
        if k not in seen:result.append({'terms':terms,'target':c['id']});seen.add(k)
        if len(result)>=limit:break
    return result[:limit]


def discover_marriage_form(raw,url,field_names=None):
    soup=BeautifulSoup(raw,'html.parser');candidates=[]
    for form in soup.find_all('form'):
        if form.find('input',attrs={'type':'password'}):continue
        action=urljoin(url,form.get('action') or url);u=urlparse(action)
        if u.scheme!='https' or u.hostname!=urlparse(url).hostname or not re.search(r'recher|union|mari|result|affich',u.path,re.I):continue
        method=form.get('method','get').upper()
        if method not in ('GET','POST'):continue
        fields=[i for i in form.find_all('input') if i.get('name') and i.get('type','text').lower() in ('text','search') and not i.has_attr('disabled')]
        names=[i['name'] for i in fields]
        if field_names:
            if not all(n in names for n in field_names) or len(field_names)!=2:continue
            chosen=field_names
        else:
            # Exact two-field public marriage search form is the documented Genea86 layout.
            if len(names)==2 and re.search(r'union|mari',u.path+' '+urlparse(url).path,re.I):chosen=names
            else:
                husbands=[n for n in names if norm(n).replace(' ','') in ('nom','nom1','nomepoux','patronyme','patronyme1','epoux')]
                wives=[n for n in names if norm(n).replace(' ','') in ('nom2','nomconjoint','nomepouse','patronyme2','epouse','nomcjt')]
                if len(husbands)!=1 or len(wives)!=1:continue
                chosen=[husbands[0],wives[0]]
        if chosen[0]==chosen[1]:continue
        defaults={}
        # Only non-secret, harmless search controls. Never copy credentials/tokens/cookies.
        for inp in form.find_all('input'):
            n=inp.get('name','');typ=inp.get('type','text').lower()
            if not n or re.search(r'csrf|token|password|session|auth|login|email|secret',n,re.I):continue
            if typ=='hidden' and re.search(r'type|action|mode|tri|recherche|submit',n,re.I):defaults[n]=inp.get('value','')
            if typ=='submit' and re.search(r'recherch|chercher|valider',inp.get('value',''),re.I):defaults[n]=inp.get('value','')
        candidates.append((action,method,chosen,defaults))
    if len(candidates)!=1:raise ValueError('Formulaire public non identifiable sans ambiguïté ; consulter le portail manuellement')
    return candidates[0]
