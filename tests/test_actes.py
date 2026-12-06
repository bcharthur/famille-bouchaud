import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
import pymupdf
from PIL import Image
from io import BytesIO
from genealogie.actes import selected, select_tasks, write_document, historic, tasks_from
from genealogie.model import write_json

class ActesTests(unittest.TestCase):
    def test_action_is_observed_integer_only(self):
        for a in [-1, 4, '0', True, None, {'url':'https://example.com'}]:
            self.assertIsNone(selected({'action':a},4))
        self.assertEqual(selected({'action':2},4),2)

    def test_historical_only(self):
        self.assertFalse(historic(2003))
        self.assertFalse(historic(1800,living=True))
        self.assertTrue(historic(1700))
        self.assertTrue(historic(None,1815))

    def test_each_person_all_four_types_and_homonyms(self):
        with TemporaryDirectory() as d:
            root=Path(d)
            write_json(root/'data/genealogie.json',{'root':'a','people':[{'id':'a','n':'Jean BOUCHAUD','b':'1742','d':'1815','place':'Sanxay'},{'id':'b','n':'Jean BOUCHAUD','b':'1779','d':'1856','place':'Ménigoute'}],'relations':[{'child':'b','parent':'a'}],'unions':[]})
            (root/'config').mkdir()
            (root/'config/pchargelegue-bouchaud.md').write_text('',encoding='utf-8')
            profiles,tasks=tasks_from(root)
            self.assertEqual(len(profiles),2)
            self.assertEqual(len(tasks),8)
            self.assertEqual(len([t for t in tasks.values() if t['status']=='pending']),4)
            self.assertEqual(len([t for t in tasks.values() if t['kind']=='contrat']),2)

    def test_actual_pdf_not_html(self):
        with TemporaryDirectory() as d:
            root=Path(d)
            with self.assertRaises(ValueError):write_document(root,b'<html>fake</html>','https://example.com','notice',{'id':'t'})
            im=Image.new('RGB',(800,600),'white');buf=BytesIO();im.save(buf,format='PNG');raw=buf.getvalue()
            a=write_document(root,raw,'https://example.com','source',{'id':'t'})
            self.assertEqual((root/a['file']).read_bytes(),raw)
            with pymupdf.open(root/a['pdf']) as pdf:self.assertEqual(len(pdf),1)
            self.assertEqual(a['status'],'document_collecte_a_identifier')

    def test_fair_resume(self):
        tasks={'a':{'id':'a','status':'pending','priority':0,'year':1700},'b':{'id':'b','status':'pending','priority':1,'year':1800}}
        self.assertEqual(select_tasks(tasks,{'a':{'attempts':1}},1)[0]['id'],'b')

    def test_explicit_retry_and_wave_exclusion(self):
        tasks={'a':{'id':'a','status':'pending','priority':0,'year':1700}}
        self.assertEqual(select_tasks(tasks,{'a':{'attempts':1}},1),[])
        self.assertEqual(select_tasks(tasks,{'a':{'attempts':1}},1,retry=True)[0]['id'],'a')
        self.assertEqual(select_tasks(tasks,{},1,exclude={'a'}),[])
