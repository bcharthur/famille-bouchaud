"""Extraction page/ligne, OCR local et conservation de la géométrie des mots."""
from __future__ import annotations
import csv, io, json, re, zipfile
from pathlib import Path
import pymupdf as fitz
from PIL import Image, ImageOps
import pytesseract
from bs4 import BeautifulSoup
from defusedxml import ElementTree as ET
from .model import sha, read_json, write_json, norm, inside

EXT={'.pdf','.jpg','.jpeg','.png','.webp','.tif','.tiff','.txt','.md','.csv','.tsv','.html','.htm','.json','.xml','.ged','.docx'}
MAX_FILE=65*1024*1024
Image.MAX_IMAGE_PIXELS=45_000_000

def ocr(image,lang='fra',timeout=45):
    im=ImageOps.autocontrast(ImageOps.grayscale(ImageOps.exif_transpose(image)))
    # Upscale small cropped scans; cap image size for bounded runtime. Boxes use processed image dimensions.
    if max(im.size)<1700: im=im.resize(tuple(int(v*1700/max(im.size)) for v in im.size),Image.Resampling.LANCZOS)
    im.thumbnail((3000,3000))
    data=pytesseract.image_to_data(im,lang=lang,config='--psm 6',output_type=pytesseract.Output.DICT,timeout=timeout)
    lines={};boxes=[]
    for i,word in enumerate(data['text']):
        if not word.strip():continue
        conf=float(data['conf'][i]); key=tuple(data[k][i] for k in ('block_num','par_num','line_num'))
        x,y,w,h=(data[k][i] for k in ('left','top','width','height'))
        lines.setdefault(key,[]).append(word);boxes.append({'word':word,'conf':conf,'box':[x/im.width,y/im.height,(x+w)/im.width,(y+h)/im.height]})
    confs=[b['conf'] for b in boxes if b['conf']>=0]
    return '\n'.join(' '.join(v) for v in lines.values()),boxes,round(sum(confs)/len(confs),1) if confs else 0

def unit(page,text,method,boxes=None,confidence=None,extra=None):
    return {'page':page,'text':text,'method':method,'boxes':boxes or [],'confidence':confidence,'extra':extra or {}}

def chunks(text, method, size=1600):
    # paragraphs and bounded overlapping windows; do not concatenate unrelated pages/records
    text=re.sub(r'\r\n?','\n',text); parts=[p.strip() for p in re.split(r'\n\s*\n',text) if p.strip()];out=[]
    for p in parts:
        for start in range(0,len(p),max(1,size-250)):
            out.append(unit(len(out)+1,p[start:start+size],method));
            if start+size>=len(p):break
    return out

def extract(path,lang='fra',max_pages=80,force_ocr=False,ocr_enabled=True,timeout=45,selected_pages=None,find_terms=None):
    path=Path(path); ext=path.suffix.lower(); units=[]; errors=[]
    if path.stat().st_size>MAX_FILE:raise ValueError('Fichier > 65 Mio, découper le document')
    if ext=='.pdf':
        with fitz.open(path) as doc:
            if doc.needs_pass:raise ValueError('PDF chiffré, accès autorisé requis')
            if selected_pages:
                indexes=[n-1 for n in selected_pages if isinstance(n,int) and 1<=n<=len(doc)][:max_pages]
                if not indexes:errors.append('Aucune page cible valide')
            elif find_terms:
                indexes=[]
                for i,page in enumerate(doc):
                    t=norm(page.get_text());
                    if any(norm(term) in t for term in find_terms):indexes.append(i)
                    if len(indexes)>=max_pages:break
                if not indexes:errors.append('Aucun terme détecté dans le texte embarqué ; OCR exhaustif non effectué')
            else:
                indexes=list(range(min(len(doc),max_pages)))
                if len(doc)>max_pages:errors.append(f'Pages limitées à {max_pages}/{len(doc)}')
            for i in indexes:
                page=doc[i]
                text=page.get_text(sort=True); words=page.get_text('words',sort=True);rect=page.rect
                boxes=[{'word':w[4],'conf':None,'box':[(w[0]-rect.x0)/rect.width,(w[1]-rect.y0)/rect.height,(w[2]-rect.x0)/rect.width,(w[3]-rect.y0)/rect.height]} for w in words]
                if ocr_enabled and (force_ocr or len(re.findall(r'\w',text))<45):
                    try:
                        pix=page.get_pixmap(matrix=fitz.Matrix(min(2.5,3000/max(rect.width,rect.height)),min(2.5,3000/max(rect.width,rect.height))),alpha=False)
                        image=Image.frombytes('RGB',(pix.width,pix.height),pix.samples); t,b,c=ocr(image,lang,timeout)
                        units.append(unit(i+1,t,'ocr',b,c));continue
                    except Exception as e:errors.append(f'Page {i+1}: OCR: {e}')
                units.append(unit(i+1,text,'pdf_text',boxes))
    elif ext in {'.jpg','.jpeg','.png','.webp','.tif','.tiff'}:
        if not ocr_enabled:return [],['OCR désactivé : image non analysée']
        with Image.open(path) as im:
            count=min(getattr(im,'n_frames',1),max_pages)
            for i in range(count):
                try:im.seek(i);t,b,c=ocr(im,lang,timeout);units.append(unit(i+1,t,'ocr',b,c))
                except Exception as e:errors.append(f'Image {i+1}: {e}')
    elif ext in {'.csv','.tsv'}:
        data=path.read_text(encoding='utf-8-sig',errors='replace')
        try:dialect=csv.Sniffer().sniff(data[:8192],delimiters=',;\t')
        except csv.Error:dialect=csv.excel_tab if ext=='.tsv' else csv.excel
        for i,row in enumerate(csv.DictReader(io.StringIO(data),dialect=dialect)):
            if i>=200000:errors.append('CSV limité à 200000 lignes');break
            row={str(k):str(v or '') for k,v in row.items() if k is not None};units.append(unit(i+2,'\n'.join(f'{k}: {v}' for k,v in row.items()),'csv_row',extra=row))
    elif ext in {'.html','.htm'}:
        soup=BeautifulSoup(path.read_text(encoding='utf-8',errors='replace'),'html.parser')
        for el in soup(['script','style','noscript','nav','footer','header','form']):el.decompose()
        for el in soup.select('.obfuscated,[hidden]'):el.decompose()
        # Preserve table rows to avoid joining unrelated individuals.
        for table in soup.find_all('table'):
            for row in table.find_all('tr'):
                cells=[cell.get_text(' ',strip=True) for cell in row.find_all(['td','th'],recursive=False)]
                if cells:units.append(unit(len(units)+1,' | '.join(cells),'html_row'))
            table.decompose()
        units.extend(chunks(soup.get_text('\n',strip=True),'html'))
        for i,u in enumerate(units):u['page']=i+1
    elif ext=='.xml':
        xml=ET.parse(path).getroot()
        if xml.tag.rsplit('}',1)[-1].lower()=='alto':
            for i,p in enumerate(xml.findall('.//{*}Page')):
                width=float(p.attrib.get('WIDTH',0));height=float(p.attrib.get('HEIGHT',0));b=[];lines=[]
                for line in p.findall('.//{*}TextLine'):
                    words=[]
                    for el in line.findall('.//{*}String'):
                        a=el.attrib;word=a.get('CONTENT','');words.append(word)
                        if width and height and all(k in a for k in ('HPOS','VPOS','WIDTH','HEIGHT')):
                            x,y,w,h=map(float,(a['HPOS'],a['VPOS'],a['WIDTH'],a['HEIGHT']));b.append({'word':word,'conf':float(a['WC'])*100 if 'WC' in a else None,'box':[x/width,y/height,(x+w)/width,(y+h)/height]})
                    lines.append(' '.join(words))
                units.append(unit(i+1,'\n'.join(lines),'alto',b))
        else:units=chunks(' '.join(t.strip() for t in xml.itertext() if t.strip()),'xml')
    elif ext=='.docx':
        with zipfile.ZipFile(path) as z:
            info=z.getinfo('word/document.xml')
            if info.file_size>MAX_FILE:raise ValueError('DOCX XML trop grand')
            root=ET.fromstring(z.read(info));text='\n\n'.join(''.join(n.text or '' for n in p.findall('.//{*}t')) for p in root.findall('.//{*}p'))
            units=chunks(text,'docx')
    elif ext=='.json':
        data=json.loads(path.read_text(encoding='utf-8-sig'));rows=data if isinstance(data,list) else [data];units=[]
        for i,row in enumerate(rows[:200000]):units.extend(chunks(json.dumps(row,ensure_ascii=False),'json'))
        # preserve unique logical unit numbers
        for i,u in enumerate(units):u['page']=i+1
    else:units=chunks(path.read_text(encoding='utf-8-sig',errors='replace'),'text')
    return units,errors

def inventory(root,manifest,local_sources,extra_dirs=()):
    root=Path(root);result=[];seen=set()
    def add(s):
        p=inside(root,s['path'])
        if not p.is_file() or p.suffix.lower() not in EXT or p.resolve() in seen:return
        raw=p.read_bytes();h=sha(raw);seen.add(p.resolve());result.append({**s,'sha256':h,'bytes':len(raw),'id':s.get('id',h[:20]),'group':s.get('group','unknown:'+h)})
    for s in manifest.values():add(s)
    for s in local_sources:add(s)
    for directory in extra_dirs:
        p=inside(root,directory)
        if p.is_file():files=[p]
        else:files=sorted(p.rglob('*')) if p.is_dir() else []
        for f in files:
            if not f.is_file() or f.suffix.lower() not in EXT:continue
            # Unclassified input is never automatically treated as an independent original.
            add({'path':str(f.relative_to(root)).replace('\\','/'),'kind':'inconnu','title':f.name,'url':''})
    return result

def extract_cached(root,source,options):
    root=Path(root);key=sha((source['sha256']+json.dumps(options,sort_keys=True)+'extract-v2').encode());path=root/'preuves/moteur/cache'/f'{key}.json'
    data=read_json(path)
    if data and not data.get('errors') and data.get('units'):return data
    units,errors=extract(inside(root,source['path']),**options)
    data={'units':units,'errors':errors}
    # Never cache transient OCR failures, missing language packs or partial extraction.
    if not errors and units:write_json(path,data)
    else:path.unlink(missing_ok=True)
    return data
