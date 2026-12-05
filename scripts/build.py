from pathlib import Path
import json
root=Path(__file__).resolve().parents[1]
p=root/'data/genealogie.json'
d=json.loads(p.read_text(encoding='utf-8'))
ids=[x['id'] for x in d['people']]
sids=[x['id'] for x in d['sources']]
assert len(ids)==len(set(ids)) and len(sids)==len(set(sids))
assert d['root'] in ids
parents={i:[] for i in ids}
for r in d['relations']:
    assert r['child'] in ids and r['parent'] in ids
    assert r['status'] in d['statuses']
    parents[r['child']].append(r['parent'])
for u in d['unions']:
    assert u['a'] in ids and u['b'] in ids and u['status'] in d['statuses']
for e in d['events']:
    assert set(e['persons'])<=set(ids)
for item in d['people']+d['relations']+d['unions']+d['events']+d['pistes']:
    assert set(item.get('src',[]))<=set(sids),item
def visit(n,path):
    assert n not in path, 'Cycle: '+n
    for x in parents[n]:visit(x,path|{n})
for n in ids:visit(n,set())
(root/'data/genealogie.js').write_text('window.GENEALOGIE = '+json.dumps(d,ensure_ascii=False,indent=2)+';\n',encoding='utf-8')
missing=[f for s in d['sources'] for f in (s.get('files') or []) if not (root/'preuves'/f).is_file()]
print(f'{len(ids)} personnes ; {len(d["relations"])} liens ; {len(sids)} sources ; {len(set(missing))} pièces absentes')
for f in sorted(set(missing)):print('À importer :',f)
