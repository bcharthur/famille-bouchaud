import json, tempfile, unittest
from pathlib import Path
from genealogie.model import exact_dates, name_match, claims_from_tree, inside, sha
from genealogie.match import compare, match_all
from genealogie.extract import extract
from genealogie.collect import Collector, discover_marriage_form
from genealogie.report import apply_reviews
import fitz

P={'a':{'id':'a','n':'Ambroise BOUCHAUD','b':'1903-05-12','d':'1977-10-12','place':'Ménigoute'},'b':{'id':'b','n':'Ambroise BOUCHAUD','b':'1868-02-27','d':'1944-05-28','place':'Ménigoute'},'c':{'id':'c','n':'Germanie Angèle BIGOT','b':'1878-03-16','d':'avant 1944'},'d':{'id':'d','n':'Marguerite Ernestine MANSON','b':'1908-01-28','d':'2002-07-14'},'z':{'id':'z','n':'Personne Vivante','b':'2003-01-14','living':True}}
S={'id':'src','kind':'original','group':'same-act','path':'acte.txt','sha256':'a'*64,'url':'https://example.org'}
TREE={'people':list(P.values()),'relations':[{'child':'a','parent':'b','status':'documente'},{'child':'a','parent':'c','status':'documente'}],'unions':[{'a':'a','b':'d','date':'1926-10-29','place':'Ménigoute','status':'corrobore'}]}
C={c['id']:c for c in claims_from_tree(TREE)}
def u(text,method='text',extra=None,confidence=None):return {'page':1,'text':text,'method':method,'extra':extra or {},'confidence':confidence}
class EngineTests(unittest.TestCase):
 def test_dates(self):self.assertEqual(exact_dates('12 mai 1903; 27/02/1868; 1944-05-28; 31/02/1903'),{'1903-05-12','1868-02-27','1944-05-28'})
 def test_variants(self):self.assertTrue(name_match('Jean BOUCHAUD','Bouschault Jean'));self.assertFalse(name_match('Jean Pierre BOUCHAUD','Jean Bouchaud'));self.assertFalse(name_match('Jean BOUCHAUD','BOUCHAUD'));self.assertTrue(name_match('Germaine / Germanie Angèle BIGOT','Bigot Germanie Angèle'))
 def test_no_living(self):self.assertFalse(any('z' in c['persons'] for c in C.values()))
 def test_same_name_filiation(self):self.assertIsNone(compare(C['filiation:a:b'],u('Ambroise Bouchaud né le 12 mai 1903, fils de Pierre Durand.'),S,P))
 def test_parent_candidate_not_proof(self):
  x=compare(C['filiation:a:c'],u('Ambroise Bouchaud né le 12 mai 1903 fils de Ambroise et de Bigot Germanie Angèle'),S,P);self.assertEqual(x['status'],'a_verifier')
 def test_marriage_candidate(self):
  x=compare(C['mariage:a:d'],u('Mariage le 29 octobre 1926 de Ambroise Bouchaud et Marguerite Ernestine Manson à Ménigoute.'),S,P);self.assertEqual(x['status'],'candidat_fort')
 def test_no_marriage_without_two_names(self):self.assertIsNone(compare(C['mariage:a:d'],u('Mariage 29 octobre 1926 Ambroise Bouchaud et Jeanne Durand.'),S,P))
 def test_csv_homonym(self):
  row={'prenom':'Ambroise','nom':'BOUCHAUD','date_naissance':'1868-02-27','date_deces':'1944-05-28'};x=u('', 'csv_row',row);self.assertIsNone(compare(C['deces:a'],x,{**S,'kind':'index'},P));self.assertEqual(compare(C['deces:b'],x,{**S,'kind':'index'},P)['status'],'candidat_fort')
 def test_csv_conflict(self):
  row={'prenom':'Marguerite Ernestine','nom':'MANSON','date_naissance':'1908-01-28','date_deces':'2001-07-14'};self.assertEqual(compare(C['deces:d'],u('', 'csv_row',row),{**S,'kind':'index'},P)['status'],'contradiction_possible')
 def test_low_ocr(self):self.assertIsNone(compare(C['naissance:a'],u('Ambroise Bouchaud né le 12 mai 1903 à Ménigoute','ocr',confidence=30),S,P))
 def test_context_never_proof(self):self.assertEqual(compare(C['naissance:a'],u('Ambroise Bouchaud né le 12 mai 1903'),{**S,'kind':'contexte'},P)['status'],'contexte')
 def test_dedup(self):
  text='Ambroise Bouchaud né le 12 mai 1903 à Ménigoute';c=C['naissance:a'];r=match_all([c],[(S,[u(text)]),({**S,'id':'src2','sha256':'b'*64},[u(text)])],P)[0];self.assertEqual(r['independent_groups'],['same-act']);self.assertNotEqual(r['classification'],'recoupement_a_verifier')
 def test_generated_report_excluded(self):
  r=match_all([C['naissance:a']],[({**S,'kind':'rapport'},[u('Ambroise Bouchaud né le 12 mai 1903')])],P)[0];self.assertEqual(r['classification'],'sans_resultat')
 def test_review_no_upgrade(self):
  r=match_all([C['naissance:a']],[(S,[u('Ambroise Bouchaud né le 12 mai 1903')])],P);m=r[0]['matches'][0];apply_reviews(r,[{'candidate_id':m['id'],'reviewer':'test','reason':'original lu','decision':'accepter','source_sha256':m['sha256'],'page':m['page']}]);self.assertEqual(m['status_review'],'valide_manuellement');self.assertEqual(r[0]['classification'],'candidat_fort')
 def test_pdf_text(self):
  with tempfile.TemporaryDirectory() as d:
   f=Path(d)/'acte.pdf';doc=fitz.open();p=doc.new_page();p.insert_text((60,60),'Ambroise Bouchaud ne le 12 mai 1903');doc.save(f);doc.close();us,err=extract(f,ocr_enabled=False);self.assertEqual(us[0]['method'],'pdf_text');self.assertTrue(us[0]['boxes']);self.assertFalse(err)
 def test_html_obfuscation(self):
  with tempfile.TemporaryDirectory() as d:
   p=Path(d)/'test.html';p.write_text('<p>Ambroise Bouchaud</p><p class="obfuscated">FAKE SECRET</p><script>hidden</script>');us,_=extract(p);self.assertNotIn('FAKE SECRET',str(us));self.assertNotIn('hidden',str(us))
 def test_path_escape(self):
  with tempfile.TemporaryDirectory() as d:
   with self.assertRaises(ValueError):inside(d,'../elsewhere')
 def test_url_filter(self):
  c=Collector('.')
  for url in ('http://gallica.bnf.fr','https://gallica.bnf.fr.evil.invalid','https://evil.invalid','https://x@gallica.bnf.fr'):
   with self.assertRaises(ValueError):c._validate(url)
 def test_public_marriage_form(self):
  raw=b'<form action="cgp_resultat_unions.php" method="post"><input name="epoux"><input name="epouse"><input type="submit" name="recherche" value="Rechercher"></form>'
  a,m,f,d=discover_marriage_form(raw,'https://www.genea86.org/cgp_recherche_unions.php');self.assertEqual(m,'POST');self.assertEqual(f,['epoux','epouse']);self.assertEqual(d['recherche'],'Rechercher')
 def test_no_unknown_form(self):
  with self.assertRaises(ValueError):discover_marriage_form(b'<form action="/login"><input name="nom"><input type="password" name="password"></form>','https://www.genea86.org/cgp_recherche_unions.php')
if __name__=='__main__':unittest.main()
