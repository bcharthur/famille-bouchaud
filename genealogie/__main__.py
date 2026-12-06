from __future__ import annotations
import argparse, json, sys, shutil, traceback
from collections import Counter
from pathlib import Path
from urllib.parse import urlencode
from .model import claims_from_tree, read_json, write_json, now, year_of, inside
from .collect import Collector, build_queries
from .extract import inventory, extract_cached
from .match import match_all
from .report import annotated, apply_reviews, render_html, render_pdf

def doctor():
    import pymupdf as fitz
    import PIL, requests, pytesseract
    print('Python',sys.version.split()[0]);print('PyMuPDF',fitz.VersionBind);print('Pillow',PIL.__version__);print('requests',requests.__version__)
    try:
        print('Tesseract',pytesseract.get_tesseract_version());langs=pytesseract.get_languages(config='');print('Langues disponibles:',', '.join(langs));return 0 if 'fra' in langs else 2
    except Exception as e:print('Tesseract absent ou inaccessible :',e);return 2

def make_plan(root,claims,limit):
    cfg=read_json(root/'config/sources.json',{})
    queries=build_queries(claims,max(0,limit//2));queries.extend(cfg.get('queries',[]));queries.extend(build_queries(claims,limit))
    unique=[];seen=set()
    for q in queries:
        k=tuple(q['terms'])
        if k not in seen:seen.add(k);unique.append(q)
    queries=unique[:limit]
    manual=[]
    for c in claims:
        if c['kind'] not in ('filiation','mariage','naissance','deces'):continue
        name=c['names'][0].split(' / ')[0].split();surname=name[-1];first=' '.join(name[:-1]);date=c['date'];place=c.get('place','')
        manual.append({'claim':c['id'],'event':c['kind'],'name':c['names'],'date':date,'place':place,'geneanet':'https://www.geneanet.org/fonds/individus/?'+urlencode({'go':1,'nom':surname,'prenom':first}),'archives':'https://archives-deux-sevres-vienne.fr/','francearchives':'https://francearchives.gouv.fr/fr/search?'+urlencode({'q':' '.join([c['names'][0],place,str(year_of(date) or '')])})})
    plan={'generated':now(),'queries':queries,'manual':manual,'seeds':cfg.get('seeds',[])};write_json(root/'preuves/moteur/plan.json',plan);return plan,cfg

def run(a):
    root=Path(a.root).resolve();tree=read_json(root/'data/genealogie.json')
    if not tree:raise ValueError('data/genealogie.json introuvable ; lancer depuis la racine du dépôt')
    claims=claims_from_tree(tree);plan,cfg=make_plan(root,claims,a.max_queries)
    if a.command=='plan':print(f'{len(claims)} assertions, {len(plan["queries"])} requêtes Gallica. Voir preuves/moteur/plan.json');return 0
    collector=Collector(root,delay=a.delay);discovered=read_json(root/'preuves/moteur/discoveries.json',[]) or []
    if not a.offline:
        print('Collecte des documents publics déclarés…',flush=True);collector.collect_seeds(plan['seeds'])
        if not a.seeds_only:
            if not a.no_forms:
                print('Recherche ciblée dans les formulaires publics…',flush=True);collector.search_forms(cfg.get('forms',[]))
            print('Recherche Gallica SRU + pages et ALTO…',flush=True);discovered=collector.search(plan['queries'],a.max_records,a.max_hit_pages,not a.metadata_only)
    else:print('Mode hors ligne : aucune requête réseau.',flush=True)
    sources=inventory(root,collector.manifest,[s for s in cfg.get('local_sources',[]) if a.all_views or not s.get('meta',{}).get('optional')],a.input)
    docs=[];errors=list(collector.errors);opts={'lang':a.lang,'max_pages':a.max_pages,'force_ocr':a.force_ocr,'ocr_enabled':not a.no_ocr,'timeout':a.ocr_timeout}
    print(f'{len(sources)} documents, {len(claims)} assertions à confronter.',flush=True)
    for s in sources:
        try:
            if s['kind']=='rapport':continue
            print('Analyser',s['path'],flush=True)
            options={**opts,'selected_pages':s.get('meta',{}).get('pages'),'find_terms':s.get('meta',{}).get('find_terms')}
            # Printed contextual works may be huge; cap pages independently. All manifests preserve original bytes.
            if s['kind']=='contexte' and not a.force_ocr:options['ocr_enabled']=False if s['path'].endswith('.pdf') else options['ocr_enabled']
            data=extract_cached(root,s,options);docs.append((s,data['units']))
            write_json(root/'preuves/moteur/extractions'/f"{s['id']}.json",{'source':s,'units':data['units'],'errors':data['errors']})
            errors.extend({'source':s['path'],'error':x} for x in data['errors'])
        except Exception as e:errors.append({'source':s['path'],'error':str(e)})
    # Transcriptions manuelles sont liées par empreinte au document original.
    from .extract import unit
    trans=read_json(root/'config/transcriptions.json',[]) or []
    for t in trans:
        src=next((x for x in sources if x['path']==t['path'] and x['sha256']==t['sha256']),None)
        if src:
            docs.append(({**src,'id':src['id']+'-transcription','kind':'transcription'},[unit(t.get('page',1),t['text'],'transcription',extra={'note':t.get('note','')})]))
        else:errors.append({'source':t['path'],'error':'Transcription non utilisée : original absent ou empreinte modifiée.'})
    # Optional local vision transcription: tied to the exact original bytes.
    # It is never an independent source and can only yield a candidate to review.
    vision=read_json(root/'preuves/moteur/vision.json',{}) or {}
    for v in vision.get('documents',[]):
        src=next((x for x in sources if x['path']==v.get('source') and x['sha256']==v.get('sha256') and x['kind']=='original'),None)
        if src and isinstance(v.get('text'),str) and isinstance(v.get('page'),int):
            docs.append(({**src,'id':src['id']+'-vision','kind':'transcription'},[unit(v['page'],v['text'],'vision_locale',extra={'note':'Transcription IA locale non vérifiée ; contrôler le scan original.'})]))
    results=match_all(claims,docs,{p['id']:p for p in tree['people']});by={(s['id'],u['page']):(s,u) for s,us in docs for u in us}
    reviews=read_json(root/'config/reviews.json',[]) or [];apply_reviews(results,reviews)
    n=0
    for c in results:
        for m in c['matches']:
            if n>=a.max_annotations:break
            if m['status']=='contexte' or m['method'] not in ('pdf_text','ocr'):continue
            s,u=by[(m['source'],m['page'])]
            try:
                out=annotated(root,s,u,m,c)
                if out:m['annotation']=out;n+=1
            except Exception as e:errors.append({'source':s['path'],'error':'Annotation : '+str(e)})
    counts=dict(Counter(c['classification'] for c in results));base=root/'preuves/moteur';report={'generated':now(),'mode':'offline' if a.offline else 'online','counts':counts,'documents':sources,'claims':results,'errors':errors,'discoveries':discovered,'annotations':n,'limitations':['OCR manuscrit non fiable, vérification humaine obligatoire.','Les relevés, les index et les rapports ne sont pas des actes originaux.','Les sources inaccessibles ne sont pas des résultats négatifs.','Aucune modification de data/genealogie.json.']}
    write_json(base/'resultats.json',report);write_json(base/'incidents.json',errors);render_html(root,results,sources,errors,discovered);render_pdf(root,results,sources,errors,discovered)
    print(json.dumps({'documents':len(sources),'assertions':len(results),'classifications':counts,'annotations':n,'incidents':len(errors),'decouvertes':len(discovered)},ensure_ascii=False,indent=2));print('Rapport :',base/'index.html');return 1 if a.strict and errors else 0

def review(a):
    root=Path(a.root).resolve();r=read_json(root/'preuves/moteur/resultats.json',{})
    allm={m['id']:m for c in r.get('claims',[]) for m in c['matches']}
    if a.candidate not in allm:raise ValueError('ID candidat inconnu : lancer une analyse')
    m=allm[a.candidate];p=root/'config/reviews.json';reviews=read_json(p,[]) or []
    reviews=[x for x in reviews if x.get('candidate_id')!=a.candidate];reviews.append({'candidate_id':a.candidate,'decision':a.decision,'reviewer':a.reviewer,'reason':a.reason,'source_sha256':m['sha256'],'page':m['page'],'date':now()});write_json(p,reviews);print('Revue enregistrée. Relancer run --offline pour la voir. Aucun arbre modifié.');return 0

def main(argv=None):
    parser=argparse.ArgumentParser(description='Recherche et qualification généalogique documentaire.');parser.add_argument('--root',default='.',help='Racine du dépôt');sub=parser.add_subparsers(dest='command',required=True)
    sub.add_parser('doctor',help='Vérifier Python et Tesseract')
    for command in ('plan','run'):
        p=sub.add_parser(command);p.add_argument('--max-queries',type=int,default=10)
        if command=='run':
            p.add_argument('--offline',action='store_true');p.add_argument('--seeds-only',action='store_true');p.add_argument('--no-forms',action='store_true');p.add_argument('--all-views',action='store_true',help='OCRiser aussi les autres vues conservées des mêmes actes');p.add_argument('--metadata-only',action='store_true');p.add_argument('--input',action='append',default=[],help='Fichier/dossier du projet (non classé par défaut)');p.add_argument('--lang',default='fra');p.add_argument('--no-ocr',action='store_true');p.add_argument('--force-ocr',action='store_true');p.add_argument('--ocr-timeout',type=int,default=45);p.add_argument('--max-pages',type=int,default=100);p.add_argument('--max-records',type=int,default=3);p.add_argument('--max-hit-pages',type=int,default=1);p.add_argument('--max-annotations',type=int,default=30);p.add_argument('--delay',type=float,default=1.5);p.add_argument('--strict',action='store_true')
    p=sub.add_parser('review');p.add_argument('candidate');p.add_argument('decision',choices=['accepter','rejeter']);p.add_argument('--reviewer',required=True);p.add_argument('--reason',required=True)
    a=parser.parse_args(argv)
    try:
        if a.command=='doctor':return doctor()
        if a.command=='review':return review(a)
        if not 0<=a.max_queries<=40:raise ValueError('--max-queries : entre 0 et 40')
        if a.command=='run' and not (1<=a.max_pages<=500 and 1<=a.max_records<=10 and 0<=a.max_hit_pages<=5 and 0<=a.max_annotations<=200 and 5<=a.ocr_timeout<=300):raise ValueError('Budgets hors limites')
        return run(a)
    except (ValueError,OSError) as e:print('Erreur :',e,file=sys.stderr);return 2
if __name__=='__main__':raise SystemExit(main())
