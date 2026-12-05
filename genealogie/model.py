from __future__ import annotations
import hashlib, json, re, unicodedata
from pathlib import Path
from datetime import datetime, timezone

MONTHS = 'janvier fevrier mars avril mai juin juillet aout septembre octobre novembre decembre'.split()
VARIANTS = [{'bouchaud','bouchault','bouchaut','bouschault','bouschaull','bouchau'}, {'rouleau','roulleau'}, {'sinvet','sainvet','cesvet','saivet'}, {'germaine','germanie'}, {'manson','mauson','mansson'}]

def norm(value):
    s = ''.join(c for c in unicodedata.normalize('NFKD',str(value or '').casefold()) if not unicodedata.combining(c))
    return ' '.join(re.findall(r'[a-z0-9]+',s))

def canonical(word):
    return next((sorted(v)[0] for v in VARIANTS if word in v),word)

def tokens(value): return [canonical(w) for w in norm(value).split()]
def sha(data): return hashlib.sha256(data).hexdigest()
def now(): return datetime.now(timezone.utc).isoformat(timespec='seconds')
def read_json(path, default=None):
    p=Path(path)
    return json.loads(p.read_text(encoding='utf-8-sig')) if p.exists() else default

def write_json(path, data):
    p=Path(path); p.parent.mkdir(parents=True,exist_ok=True)
    tmp=p.with_suffix(p.suffix+'.tmp'); tmp.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf-8'); tmp.replace(p)

def inside(root, rel):
    root=Path(root).resolve(); p=(root/rel).resolve()
    if not p.is_relative_to(root): raise ValueError(f'Chemin hors projet: {rel}')
    return p

def exact_dates(text):
    s=''.join(c for c in unicodedata.normalize('NFKD',str(text).lower()) if not unicodedata.combining(c))
    result=set()
    def add(y,m,d):
        try: result.add(datetime(int(y),int(m),int(d)).date().isoformat())
        except ValueError: pass
    for y,m,d in re.findall(r'(?<!\d)([12]\d{3})[-/](\d{1,2})[-/](\d{1,2})(?!\d)',s): add(y,m,d)
    for d,m,y in re.findall(r'(?<!\d)(\d{1,2})[./-](\d{1,2})[./-]([12]\d{3})(?!\d)',s): add(y,m,d)
    for d,m,y in re.findall(r'(?<!\d)(\d{1,2})(?:er)?\s+('+'|'.join(MONTHS)+r')\s+([12]\d{3})(?!\d)',s): add(y,MONTHS.index(m)+1,d)
    return result

def year_of(s):
    y=re.search(r'\b(1\d{3}|20\d{2})\b',s or '')
    return int(y.group()) if y else None

def name_tokens(name):
    # The tree stores given names before surname; aliases separated by / are not additional given names.
    parts=name.split(' / ')
    if len(parts)>1 and len(parts[0].split())==1 and len(parts[-1].split())>1: return tokens(parts[-1])
    return tokens(parts[0])

def name_match(name, text):
    a=name_tokens(name); b=tokens(text)
    if len(a)<2: return False
    # Require first given name and surname close; never surname-only. For compound names
    # match full set in a short span, permitting surname-first document format.
    required=set(a)
    if len(required)<2: return False
    for i,w in enumerate(b):
        if w in required and required.issubset(set(b[max(0,i-5):i+6])): return True
    return False

def claim_id(kind,*ids): return kind+':'+':'.join(ids)

def claims_from_tree(tree):
    people={p['id']:p for p in tree['people']}; claims=[]
    # Deceased or born > 120 years ago only; no external query for living / unknown recent people.
    old={p['id'] for p in people.values() if not p.get('living') and (bool(p.get('d')) or ((year_of(p.get('b')) or 9999)<=1906))}
    # Unknown-date ancestors of historical persons are historical candidates, not proven identities.
    changed=True
    while changed:
        before=len(old)
        for r in tree.get('relations',[]):
            if r['child'] in old and not people[r['parent']].get('living'):old.add(r['parent'])
        changed=len(old)>before
    def historical(p):return p['id'] in old
    def add(kind, ids, date='',place='',status='non_verifie'):
        if any(not historical(people[i]) for i in ids): return
        names=[people[i]['n'] for i in ids]
        if any(len(name_tokens(n))<2 or 'inconn' in norm(n) for n in names):return
        claims.append({'id':claim_id(kind,*ids),'kind':kind,'persons':ids,'names':names,'date':date or '', 'place':place or '', 'initial_status':status})
    for p in people.values():
        # Dates only when an event is actually recorded. A place string may mix birth/death: do not infer roles.
        for k,field in [('naissance','b'),('deces','d')]:
            if p.get(field):add(k,[p['id']],p[field],p.get('place',''))
    for u in tree.get('unions',[]):add('mariage',[u['a'],u['b']],u.get('date'),u.get('place'),u.get('status'))
    for r in tree.get('relations',[]):
        child=people[r['child']]; add('filiation',[r['child'],r['parent']],child.get('b'),child.get('place'),r.get('status'))
    return claims
