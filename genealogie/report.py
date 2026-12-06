"""Rapport auditable : PDF de travail, extraits, scans annotés distincts et index HTML."""
from __future__ import annotations
import html, json, os, re, textwrap
from pathlib import Path
from collections import Counter
from urllib.parse import quote
import pymupdf as fitz
from PIL import Image, ImageOps
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.enums import TA_LEFT
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, KeepTogether
from reportlab.lib.pagesizes import A4
from .model import norm, tokens, inside, write_json, read_json

LABELS={'candidat_fort':'Candidat fort (non validé)','a_verifier':'À vérifier','recoupement_a_verifier':'Recoupement à vérifier','contradiction_a_verifier':'Contradiction possible','contradiction_possible':'Contradiction possible','contexte':'Contexte seulement','sans_resultat':'Sans résultat','valide_manuellement':'Validé par revue humaine','rejete_manuellement':'Rejeté par revue humaine'}

def annotated(root,s,u,candidate,claim):
    root=Path(root); path=inside(root,s['path']);ext=path.suffix.lower();dst=root/'preuves/moteur/annotations'/f"{candidate['id']}.pdf";dst.parent.mkdir(parents=True,exist_ok=True)
    if ext not in ('.pdf','.jpg','.jpeg','.png','.webp','.tif','.tiff') or not u.get('boxes'):return None
    # Mark matched name tokens and dates only. Coordinate geometry follows the source page.
    words=set(t for n in claim['names'] for t in tokens(n));words.update(tokens(claim.get('date','')))
    doc=fitz.open()
    try:
        if ext=='.pdf':
            with fitz.open(path) as orig:doc.insert_pdf(orig,from_page=u['page']-1,to_page=u['page']-1)
        else:
            with Image.open(path) as im:
                im.seek(u['page']-1);im=ImageOps.exif_transpose(im).convert('RGB');im.thumbnail((2200,2200));import io
                buf=io.BytesIO();im.save(buf,format='JPEG',quality=87);page=doc.new_page(width=im.width,height=im.height);page.insert_image(page.rect,stream=buf.getvalue())
        page=doc[0];r=page.rect
        for b in u['boxes']:
            if not set(tokens(b['word']))&words:continue
            x0,y0,x1,y1=b['box'];rect=fitz.Rect(r.x0+x0*r.width,r.y0+y0*r.height,r.x0+x1*r.width,r.y0+y1*r.height)
            if rect.is_empty or rect.is_infinite:continue
            try:
                a=page.add_rect_annot(rect);a.set_colors(stroke=(.8,.47,.02),fill=(1,.9,.16));a.set_opacity(.26);a.set_border(width=.6);a.update()
            except Exception:continue
        doc.set_metadata({'title':'Copie annotée automatique — '+candidate['id'],'subject':'Surbrillance des mots détectés, non preuve validée. Source '+s.get('url','')});doc.save(dst,garbage=4,deflate=True)
    finally:doc.close()
    return str(dst.relative_to(root)).replace('\\','/')

def apply_reviews(results,reviews):
    by={r['candidate_id']:r for r in reviews if r.get('candidate_id') and r.get('reviewer') and r.get('reason') and r.get('decision') in ('accepter','rejeter')}
    for c in results:
        for m in c['matches']:
            if m['id'] in by and by[m['id']].get('source_sha256')==m['sha256'] and by[m['id']].get('page')==m['page']:
                m['review']=by[m['id']];m['status_review']='valide_manuellement' if by[m['id']]['decision']=='accepter' else 'rejete_manuellement'
        # Do not silently downgrade a possible contradiction or upgrade a whole family edge.
        c['reviews']=[m['review'] for m in c['matches'] if 'review' in m]

def render_html(root,results,inventory,errors,discoveries):
    root=Path(root);base=root/'preuves/moteur';base.mkdir(parents=True,exist_ok=True)
    e=html.escape; rel=lambda p:os.path.relpath(root/p,base).replace('\\','/')
    def href(path):return quote(rel(path),safe='/..')
    counts=Counter(c['classification'] for c in results)
    cards=[]
    for c in results:
        matches=[]
        for m in c['matches']:
            url=m.get('source_url','');url_link=f'<a href="{e(url,quote=True)}" target="_blank" rel="noopener noreferrer">Source en ligne</a>' if url.startswith('https://') else ''
            link=f'<a href="{e(href(m["source_path"]),quote=True)}">Document local</a>'
            if m.get('annotation'):link+=f' · <a href="{e(href(m["annotation"]),quote=True)}">PDF surligné</a>'
            review=m.get('review');review_text=f'<p class="muted">Revue : {e(review["decision"])} — {e(review["reason"])}</p>' if review else ''
            matches.append(f'<section class="match"><strong>{e(LABELS.get(m["status"],m["status"]))}</strong> · {e(m["source_kind"])} · page/unité {m["page"]} · {e(m["method"])}<p>{e(m["reason"])}</p><pre>{e(m["extract"])}</pre><p>{link} {url_link}</p><small>Groupe : {e(m["source_group"])} · SHA-256 : {e(m["sha256"])}<br>ID candidat : {e(m["id"])}</small>{review_text}</section>')
        title=' × '.join(c['names']);status=c['classification'];cards.append(f'<article data-status="{e(status)}" data-kind="{e(c["kind"])}"><span class="tag">{e(LABELS.get(status,status))}</span><h2>{e(c["kind"].capitalize())} · {e(title)}</h2><p>{e(c["date"] or "Date inconnue")} · {e(c["place"])} · état initial : {e(c["initial_status"])}</p>{"".join(matches) or "<p>Aucune preuve détectée par ce corpus.</p>"}</article>')
    docrows=''.join(f'<li><a href="{e(href(s["path"]),quote=True)}">{e(s.get("title") or s["path"])}</a> — {e(s["kind"])} · {e(s["group"])}</li>' for s in inventory)
    errrows=''.join(f'<li>{e(str(x.get("source","")))} : {e(str(x.get("error","")))}</li>' for x in errors)
    discoveries_html=''.join(f'<li><a href="{e(d["url"],quote=True)}" rel="noopener noreferrer">{e(d["title"] or d["ark"])}</a> — {e(d.get("query",""))} · {e(d.get("rights",""))}</li>' for d in discoveries if d.get('url','').startswith('https://'))
    stats=''.join(f'<span><b>{v}</b> {e(LABELS.get(k,k))}</span>' for k,v in sorted(counts.items()))
    content='''<!doctype html><html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="robots" content="noindex,nofollow"><title>Moteur de preuves · Famille Bouchaud</title><style>
body{font:15px/1.6 system-ui,sans-serif;background:#f5f2ea;color:#26332c;margin:0}header{background:#19392e;color:white;padding:25px max(5vw,16px)}header a{color:white}main{max-width:1100px;margin:auto;padding:20px}h1,h2{font-family:Georgia,serif}h2{font-size:21px}article,details{background:#fffdf8;border:1px solid #d9d4c7;padding:15px 20px;margin:12px 0;border-radius:8px}.match{border-left:3px solid #ab8750;padding-left:13px;margin:17px 0}pre{white-space:pre-wrap;overflow-wrap:anywhere;background:#f0ede3;padding:10px;font:14px/1.5 system-ui}.tag,.stats span{display:inline-block;background:#e8e1cd;padding:4px 9px;border-radius:5px;margin:4px}small,.muted{color:#657065;overflow-wrap:anywhere}input,select{font:inherit;padding:9px;max-width:100%;margin:5px}a{color:#285143}.notice{border-left:3px solid #ab8750;padding:10px;background:#eee7d8}article[hidden]{display:none}</style></head><body><header><a href="../../index.html">← Portail familial</a><h1>Analyse documentaire</h1><p>Résultats automatiques · vérification humaine indispensable</p></header><main><p class="notice">Le score est un outil de tri, pas une probabilité ni une certification. Un rapport généré ne prouve pas sa propre conclusion. Les dates, rôles, homonymes et OCR doivent être contrôlés sur l’acte.</p>'''
    content+=f'<div class="stats">{stats}</div><p><a href="rapport.pdf">Rapport PDF</a> · <a href="pistes_externes.pdf">Nouvelles pistes vérifiées (PDF)</a> · <a href="resultats.json">Résultats JSON</a> · <a href="plan.json">Plan de recherche</a></p><details><summary>Corpus ({len(inventory)} documents)</summary><ul>{docrows}</ul></details><details><summary>Découvertes Gallica ({len(discoveries)})</summary><ul>{discoveries_html}</ul></details><details><summary>Échecs et limites ({len(errors)})</summary><ul>{errrows}</ul></details>'
    options=''.join(f'<option value="{e(k)}">{e(v)}</option>' for k,v in LABELS.items() if k in counts)
    content+=f'<input id="q" placeholder="Nom, date, lieu…" aria-label="Recherche"><select id="status"><option value="">Tous niveaux</option>{options}</select><select id="kind"><option value="">Tous événements</option><option>naissance</option><option>deces</option><option>mariage</option><option>filiation</option></select><p id="count"></p>'+''.join(cards)
    content+='''</main><script>const q=document.getElementById('q'),s=document.getElementById('status'),k=document.getElementById('kind'),norm=x=>x.toLowerCase().normalize('NFD').replace(/[\\u0300-\\u036f]/g,'');function filter(){let n=0;document.querySelectorAll('article').forEach(a=>{a.hidden=!!((s.value&&a.dataset.status!==s.value)||(k.value&&a.dataset.kind!==k.value)||!norm(a.textContent).includes(norm(q.value)));if(!a.hidden)n++});document.getElementById('count').textContent=n+' assertions';}q.oninput=s.onchange=k.onchange=filter;filter()</script></body></html>'''
    (base/'index.html').write_text(content,encoding='utf-8')

def render_pdf(root,results,inventory,errors,discoveries):
    root=Path(root);path=root/'preuves/moteur/rapport.pdf';path.parent.mkdir(parents=True,exist_ok=True)
    styles=getSampleStyleSheet();styles.add(ParagraphStyle(name='SmallNote',parent=styles['BodyText'],fontSize=8,leading=10,textColor=colors.HexColor('#54645b')));styles['Heading1'].textColor=colors.HexColor('#19392e');styles['Heading2'].textColor=colors.HexColor('#19392e')
    esc=lambda s:html.escape(str(s or '')).replace('\n','<br/>');p=lambda s,style='BodyText':Paragraph(esc(s),styles[style])
    counts=Counter(c['classification'] for c in results);story=[p('Famille Bouchaud — rapport de recherche automatique','Title'),p('Ce document est un rapport de travail, pas une reproduction d’acte ni une certification.'),Spacer(1,10),p(f'{len(inventory)} documents | {len(results)} assertions | {len(discoveries)} pistes Gallica | {len(errors)} incidents'),Spacer(1,6)]
    for k,v in sorted(counts.items()):story.append(p(f'{LABELS.get(k,k)} : {v}'))
    story.extend([Spacer(1,12),p('Résultats retenus pour examen','Heading1')])
    selected=[c for c in results if c['matches'] and c['classification']!='contexte']
    for c in selected:
        story.append(p(c['kind'].capitalize()+' : '+' × '.join(c['names']),'Heading2'));story.append(p(f'{c["date"]} · {LABELS.get(c["classification"],c["classification"])}'))
        for m in c['matches'][:3]:
            story.extend([p(f'{m["source_kind"]} · page/unité {m["page"]} · {m["method"]} · {m["reason"]}','SmallNote'),p(m['extract']),p(f'{m["source_path"]} · {m.get("source_url","")} · ID {m["id"]}','SmallNote'),Spacer(1,5)])
    story.append(p('Documents et blocages','Heading1'))
    for s in inventory:story.append(p(f'{s["path"]} — {s["kind"]} — {s["sha256"]}','SmallNote'))
    for x in errors:story.append(p(f'{x.get("source","")} : {x.get("error","")}','SmallNote'))
    def page_footer(canvas,doc):canvas.saveState();canvas.setFont('Helvetica',8);canvas.setFillColor(colors.HexColor('#657065'));canvas.drawString(40,25,'Archives familiales privées · Rapport automatique');canvas.drawRightString(A4[0]-40,25,f'Page {doc.page}');canvas.restoreState()
    SimpleDocTemplate(str(path),pagesize=A4,leftMargin=40,rightMargin=40,topMargin=40,bottomMargin=40).build(story,onFirstPage=page_footer,onLaterPages=page_footer)
