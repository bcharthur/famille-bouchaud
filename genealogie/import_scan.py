"""Import local de scans obtenus avec autorisation. Aucune requête réseau."""
import argparse
from pathlib import Path
from .auto import campaign_lock
from .investigate import targets, save_asset, enqueue, prior_hashes, report, public_url, secondary_document, MAX_BYTES
from .model import read_json, write_json, inside, now

def import_scan(root, path, url, title, cote, claims):
    if not public_url(url) or not cote.strip() or not title.strip():
        raise ValueError('URL HTTPS, titre et cote obligatoires')
    if secondary_document({'url':url,'title':title}):
        raise ValueError('Publication secondaire : ne pas importer comme acte')
    tree=read_json(root/'data/genealogie.json')
    old=read_json(root/'preuves/moteur/resultats.json',{}) or {}
    by={c['id']:c for c in targets(tree,old)}
    if not claims or any(c not in by for c in claims):
        raise ValueError('Cible historique inconnue ; utiliser missions pour les identifiants')
    file=inside(root,path)
    if not file.is_relative_to((root/'preuves/a_importer').resolve()):
        raise ValueError('Déposer le fichier dans preuves/a_importer')
    if not file.is_file() or file.stat().st_size>MAX_BYTES:
        raise ValueError('Fichier absent ou supérieur à 40 Mio')
    base=root/'preuves/investigation';sp=base/'state.json'
    with campaign_lock(root):
        state=read_json(sp,{'queries':{},'links':{},'assets':{},'matches':{},'notices':{},'errors':[],'monthly':{}})
        raw=file.read_bytes()
        from .model import sha
        h=sha(raw)
        a=state['assets'].get(h)
        if not a:
            a=save_asset(root,state,prior_hashes(root),raw,url,{'title':title,'via':url},by[claims[0]])
        if not a:raise ValueError('Fichier identique à une preuve du corpus initial ; aucune nouvelle collecte')
        if a.get('kind')=='contexte':raise ValueError('Fichier déjà classé contexte')
        # Declared provenance is not independently verified.
        a.setdefault('imports',[]).append({'url':url,'titre':title,'cote':cote,'at':now(),'status':'provenance_declaree_non_verifiee'})
        a['kind']='import_declare_non_verifie'
        for cid in claims:
            # Several legitimate scans can share one register URL.
            ident=sha(('import|'+cid+'|'+h).encode())[:24]
            t=state['links'].setdefault(ident,{'url':url,'title':title,'score':100,'claim':cid,'depth':0,'status':'pending','next_page':1})
            if t.get('asset')!=h:
                t.update({'asset':h,'status':'pending','next_page':1})
            elif t.get('status')!='analyse':
                t['status']='pending'
        write_json(sp,state);report(root,state)
    print('Import enregistré :',a['path'],'; provenance déclarée, aucune preuve validée.')

def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root',default='.')
    sub=p.add_subparsers(dest='command',required=True)
    sub.add_parser('missions')
    a=sub.add_parser('import')
    a.add_argument('--file',required=True)
    a.add_argument('--url',required=True)
    a.add_argument('--title',required=True)
    a.add_argument('--cote',required=True)
    a.add_argument('--claim',action='append',required=True)
    args=p.parse_args(argv);root=Path(args.root).resolve()
    try:
        if args.command=='missions':
            tree=read_json(root/'data/genealogie.json')
            old=read_json(root/'preuves/moteur/resultats.json',{}) or {}
            for c in targets(tree,old):
                print(c['id'],'|',c['commune'],c['year'],'|',' / '.join(c['names']))
        else:import_scan(root,args.file,args.url,args.title,args.cote,args.claim)
    except (ValueError,OSError) as exc:p.error(str(exc))
    return 0

if __name__=='__main__':raise SystemExit(main())
