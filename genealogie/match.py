"""Rapprochement conservateur : une cooccurrence est un indice, pas un acte."""
from __future__ import annotations
import re
from collections import defaultdict
from .model import norm,tokens,name_match,exact_dates,year_of,name_tokens,sha

MARKERS={'naissance':r'\b(?:ne|nee|naissance|bapteme|baptise|baptisee|date naissance)\b','deces':r'\b(?:deces|decede|decedee|mort|morte|sepulture|inhume|inhumee|date deces)\b','mariage':r'\b(?:mariage|marie|mariee|epouse|epoux|union|contracte mariage)\b','filiation':r'\b(?:fils de|fille de|enfant de|parents|pere|mere|filiation)\b'}
NON_PROOF={'contexte','rapport','inconnu','releve','index','metadata'}

def windows(text):
    # For long pages, inspect local spans around each marker/name, not the entire register.
    lines=text.splitlines() or [text]
    if len(lines)==1:
        for i in range(0,len(text),400):yield text[max(0,i-250):i+600]
    else:
        for i in range(len(lines)):
            yield '\n'.join(lines[max(0,i-2):i+3])[:1000]

def typed_csv(c,row):
    rr={norm(k).replace(' ','_'):v for k,v in row.items()}; name=' '.join((rr.get('prenom',''),rr.get('nom','')))
    if c['kind'] not in ('naissance','deces') or not name_match(c['names'][0],name):return None
    field='date_naissance' if c['kind']=='naissance' else 'date_deces';place=rr.get('lieu_naissance' if c['kind']=='naissance' else 'lieu_deces','')
    found=exact_dates(rr.get(field,''));wanted=exact_dates(c['date'])
    if not found or not wanted:return None
    # Verify both birth and death identities against known other date when available in caller, not just surname.
    if wanted&found:return {'score':80,'status':'candidat_fort','reason':'Nom, prénom et date exacte dans une colonne dédiée ; index, pas acte.', 'extract':name+' | '+field+': '+rr.get(field,'')+' | '+place,'dates':sorted(found),'signals':['nom','date_exacte','colonne_evenement']}
    return None

def compare(c,u,source,people):
    if u['method']=='csv_row':
        if source['kind'] not in ('index','original'):return None
        row=u['extra'];res=typed_csv(c,row)
        if res:
            p=people[c['persons'][0]];other='date_deces' if c['kind']=='naissance' else 'date_naissance';expected=p.get('d' if c['kind']=='naissance' else 'b','');actual=exact_dates(row.get(other,''));known=exact_dates(expected)
            if actual and known and not actual&known:return None
            return res
        # Possible conflicting date only for a death/birth with the OTHER exact date matching identity.
        if c['kind'] in ('naissance','deces'):
            p=people[c['persons'][0]];name=' '.join((row.get('prenom',''),row.get('nom','')))
            field='date_naissance' if c['kind']=='naissance' else 'date_deces';other='date_deces' if c['kind']=='naissance' else 'date_naissance';known=exact_dates(p.get('d' if c['kind']=='naissance' else 'b',''));actual=exact_dates(row.get(other,''));found=exact_dates(row.get(field,''));target=exact_dates(c['date'])
            if name_match(c['names'][0],name) and known&actual and found and target and not found&target:
                return {'score':85,'status':'contradiction_possible','reason':'Identité appuyée par l’autre date exacte ; date divergente dans la colonne dédiée. Vérification humaine.','extract':u['text'][:600],'dates':sorted(found),'signals':['nom','autre_date_exacte','divergence']}
        return None
    # Reject illegible handwriting before matching. The OCR text remains in the cache.
    if u['method']=='ocr' and (u.get('confidence') or 0)<50:return None
    text=u['text'];wanted=exact_dates(c['date']);y=year_of(c['date']);best=None
    # Fast reject names absent from the complete unit.
    if not all(name_match(n,text) for n in c['names']):return None
    for w in windows(text):
        if not all(name_match(n,w) for n in c['names']):continue
        n=norm(w); marker=bool(re.search(MARKERS[c['kind']],n));dates=exact_dates(w);date_ok=bool(wanted&dates);year_ok=bool(y and str(y) in n.split());place_ok=any(norm(s.strip()) in n for s in re.split(r'[;,]',c.get('place','')) if len(norm(s.strip()))>=4)
        # Same name in two generations must occur separately; a single mention cannot satisfy both roles.
        if c['kind']=='filiation' and name_tokens(c['names'][0])==name_tokens(c['names'][1]):
            if tokens(w).count(name_tokens(c['names'][0])[0])<2:continue
        if not marker:continue
        if c['kind'] in ('naissance','deces') and c.get('date') and not (date_ok or year_ok):continue
        if c['kind']=='mariage' and c.get('date') and not (date_ok or year_ok):continue
        if c['kind'] in ('naissance','deces','mariage') and c.get('date') and not date_ok and wanted:continue
        # For unknown marriage date, require explicit wording and both spouses on one line.
        if c['kind']=='mariage' and not c.get('date') and not any(re.search(MARKERS['mariage'],norm(line)) and all(name_match(nm,line) for nm in c['names']) for line in w.splitlines()):continue
        # Unknown date, year-only or unclear role can be a clue, not a strong candidate.
        score=35+20*marker+25*date_ok+8*(year_ok and not date_ok)+7*place_ok
        status='candidat_fort' if date_ok and marker and score>=80 else 'a_verifier'
        if c['kind']=='filiation':
            # Parent/child role explicit but automated inference never distinguishes every historical form.
            status='a_verifier';score=min(score,75)
        if c['kind']=='mariage' and not date_ok:status='a_verifier'
        if source['kind'] in ('contexte','rapport','metadata','inconnu'):
            status='contexte';score=min(score,45)
        if source['kind'] in ('releve','index','transcription') and status=='candidat_fort':status='a_verifier';score=min(score,75)
        if u['method'] in ('ocr','alto'):
            # OCR handwriting is especially unreliable. Strong machine matches never certify.
            if u.get('confidence') is None or u['confidence']<75:status='a_verifier' if status!='contexte' else status;score=min(score,70)
        reason='Noms proches et vocabulaire de '+c['kind']+'. '+('Date exacte présente.' if date_ok else 'Date non confirmée.')+' Rôle et transcription à contrôler.'
        r={'score':score,'status':status,'reason':reason,'extract':w[:700],'dates':sorted(dates),'signals':['noms','vocabulaire']+(['date_exacte'] if date_ok else ['annee'] if year_ok else [])+(['lieu'] if place_ok else [])}
        if best is None or r['score']>best['score']:best=r
    return best

def match_all(claims,documents,people,max_per_claim=8):
    by=defaultdict(list)
    for s,units in documents:
        # Skip reports written by this project: otherwise generated conclusions would prove themselves.
        if s['kind'] in ('rapport','metadata'):continue
        for u in units:
            if not u['text'].strip():continue
            for c in claims:
                r=compare(c,u,s,people)
                if not r:continue
                id=sha((c['id']+'|'+s['sha256']+'|'+str(u['page'])+'|'+r['extract']).encode())[:24]
                by[c['id']].append({**r,'id':id,'claim':c['id'],'source':s['id'],'source_group':s['group'],'source_kind':s['kind'],'source_path':s['path'],'source_url':s.get('url',''),'sha256':s['sha256'],'page':u['page'],'method':u['method'],'ocr_confidence':u.get('confidence')})
    results=[]
    for c in claims:
        entries=sorted(by[c['id']],key=lambda r:(r['status']=='contradiction_possible',r['score']),reverse=True)
        seen=set();dedup=[]
        for r in entries:
            key=(r['sha256'],r['page']);
            if key in seen:continue
            seen.add(key);dedup.append(r)
            if len(dedup)>=max_per_claim:break
        independent={r['source_group'] for r in dedup if r['status'] in ('candidat_fort','a_verifier') and r['source_kind'] in ('original','index','releve','transcription')}
        if any(r['status']=='contradiction_possible' for r in dedup):status='contradiction_a_verifier'
        elif len(independent)>=2:status='recoupement_a_verifier'
        elif any(r['status']=='candidat_fort' for r in dedup):status='candidat_fort'
        elif any(r['status']=='a_verifier' for r in dedup):status='a_verifier'
        elif dedup:status='contexte'
        else:status='sans_resultat'
        results.append({**c,'classification':status,'independent_groups':sorted(independent),'matches':dedup})
    return results
