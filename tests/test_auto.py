from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch, Mock
from genealogie.auto import plan, task, enqueue, discover_parents, candidate_tasks, execute
from genealogie.model import sha, write_json
from genealogie.extract import extract_cached

def tree():
    return {'people':[
        {'id':'old','n':'Jean BOUCHAUD','b':'1870-01-02','d':'1945','place':'Ménigoute','gen':4},
        {'id':'father','n':'Pierre BOUCHAUD','b':'1840','d':'1900','gen':5},
        {'id':'living','n':'Personne VIVANTE','b':'2003-01-01','living':True,'gen':1}
    ],'relations':[{'child':'old','parent':'father','status':'hypothese'}],'unions':[]}

class AutoTests(unittest.TestCase):
    def test_planner_excludes_living_and_dedups(self):
        jobs=plan(tree(),{})
        self.assertTrue(jobs)
        self.assertFalse(any('VIVANTE' in ' '.join(j['terms']) for j in jobs))
        state={'tasks':{}}
        enqueue(state,jobs);n=len(state['tasks']);enqueue(state,jobs)
        self.assertEqual(len(state['tasks']),n)
        self.assertTrue(any(j['provider']=='archives' for j in jobs))
        self.assertTrue(any('Bouchault' in j['terms'] for j in jobs))

    def test_parent_discovery_requires_original_and_exact_date(self):
        with TemporaryDirectory() as d:
            root=Path(d);original=root/'acte.txt';original.write_text('fixture')
            s={'path':'acte.txt','kind':'original','sha256':sha(original.read_bytes())}
            u={'text':'Jean BOUCHAUD né le 2 janvier 1870, fils de Pierre BOUCHAUD et de Marie DUPONT.','page':1,'method':'pdf_text'}
            dest=root/'preuves/moteur/extractions/doc.json'
            write_json(dest,{'source':s,'units':[u]})
            candidates=discover_parents(root,tree(),{})
            self.assertEqual([x['parent_mention'] for x in candidates],['Marie DUPONT'])
            self.assertEqual(candidates[0]['status'],'hypothese_a_verifier')
            self.assertEqual(len(candidate_tasks(candidates)),2)
            write_json(dest,{'source':{**s,'kind':'releve'},'units':[u]})
            self.assertEqual(discover_parents(root,tree(),{}),[])
            write_json(dest,{'source':s,'units':[{**u,'text':u['text'].replace('1870','1871')}]})
            self.assertEqual(discover_parents(root,tree(),{}),[])

    def test_machine_transcript_never_proof(self):
        with TemporaryDirectory() as d:
            root=Path(d);p=root/'acte.txt';p.write_text('fixture')
            h=sha(p.read_bytes());s={'path':'acte.txt','kind':'original','sha256':h}
            write_json(root/'preuves/moteur/vision.json',{'documents':[{'source':'acte.txt','sha256':h,'page':1,'text':'Jean BOUCHAUD né le 2 janvier 1870, fils de Pierre BOUCHAUD et de Marie DUPONT.'}]})
            c=discover_parents(root,tree(),{'documents':[s]})
            self.assertEqual(c[0]['method'],'vision_locale')
            self.assertEqual(c[0]['status'],'hypothese_a_verifier')
            p.write_text('altered')
            self.assertEqual(discover_parents(root,tree(),{'documents':[s]}),[])

    def test_blocked_search_is_not_negative_result(self):
        collector=Mock();collector.errors=[]
        def search(*args):
            collector.errors.append({'error':'HTTP 403: accès refusé'});return []
        collector.search.side_effect=search
        t=task('gallica',['Jean BOUCHAUD'],'filiation:old:father')
        execute(collector,t,{})
        self.assertEqual(t['status'],'blocked')

    def test_failed_ocr_not_cached(self):
        with TemporaryDirectory() as d:
            root=Path(d);p=root/'a.txt';p.write_text('fixture')
            s={'path':'a.txt','sha256':sha(p.read_bytes())}
            with patch('genealogie.extract.extract',side_effect=[([],['OCR failed']),([{'text':'ok'}],[])]) as ex:
                self.assertTrue(extract_cached(root,s,{})['errors'])
                self.assertFalse(extract_cached(root,s,{})['errors'])
                self.assertFalse(extract_cached(root,s,{})['errors'])
                self.assertEqual(ex.call_count,2)

if __name__=='__main__':unittest.main()
