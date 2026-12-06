from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch, Mock
import pymupdf
from genealogie.investigate import (
    targets, queries, rank, allowed, links_from_html, iiif_links,
    doc_type, save_asset, qualify, campaign, index_rows, surname, prioritize, new_parent_mentions, archive_references, location_catalogues
)
from genealogie.model import sha, read_json, write_json

def tree():
    return {'root':'root','people':[
      {'id':'root','n':'Personne VIVANTE','b':'2003','living':True,'gen':1},
      {'id':'child','n':'Jean BOUCHAUD','b':'1870-01-02','d':'1945','place':'Ménigoute','gen':2},
      {'id':'father','n':'Pierre BOUCHAUD','b':'1840','d':'1900','gen':3},
      {'id':'sibling','n':'Louis BOUCHAUD','b':'1871','d':'1940','place':'Ménigoute','gen':2}],
      'relations':[{'child':'root','parent':'child','status':'familial'},
                   {'child':'child','parent':'father','status':'hypothese'}],'unions':[]}

def claim():
    return next(c for c in targets(tree(),{}) if c['kind']=='filiation')

def pdf():
    with pymupdf.open() as d:
        page=d.new_page()
        page.insert_text((40,60),'Jean BOUCHAUD ne le 2 janvier 1870, fils de Pierre BOUCHAUD.')
        return d.tobytes()

class InvestigationTests(unittest.TestCase):
    def test_only_direct_historical_targets(self):
        cs=targets(tree(),{})
        self.assertTrue(cs)
        self.assertFalse(any('sibling' in c['persons'] or 'root' in c['persons'] for c in cs))
        self.assertEqual(cs[0]['kind'],'filiation')
        self.assertEqual(surname('Germaine / Germanie Angèle BIGOT'),'BIGOT')

    def test_register_without_name_can_be_relevant(self):
        c=claim();q=list(queries(c))
        self.assertTrue(any('recensement 1872' in v for v in q))
        good={'url':'https://francearchives.gouv.fr/fr/facomponent/test','title':'Ménigoute, naissances 1860 - 1880','excerpt':'registre'}
        bad={'url':'https://example.com','title':'Famille Bouchaud, histoire','excerpt':'patronyme'}
        self.assertGreater(rank(good,c),0);self.assertEqual(rank(bad,c),0)

    def test_catalogue_and_commercial_filter(self):
        c=claim()
        site={'title':'Acte de naissance à Ménigoute 1870','url':'https://www.acte-de-naissance.fr/acte-de-naissance-menigoute','excerpt':'registre'}
        self.assertEqual(rank(site,c),0)
        site={'title':'Ménigoute : état civil et registres paroissiaux','url':'https://francearchives.gouv.fr/fr/location/123','excerpt':'Archives des Deux-Sèvres'}
        self.assertGreater(rank(site,c),0)
        site={'title':'Ménigoute : baptêmes 1667-1952','url':'https://francearchives.gouv.fr/fr/facomponent/test','excerpt':'registre paroissial'}
        self.assertGreater(rank(site,c),0)
        raw='url;libelle;geonames\nhttps://francearchives.gouv.fr/fr/location/123;Ménigoute (Deux-Sèvres, France);https://www.geonames.org/123\nhttps://francearchives.gouv.fr/fr/location/456;Ménigoute (Autre département, France);https://www.geonames.org/456\n'.encode()
        found=location_catalogues(raw,['Ménigoute'])
        self.assertEqual([x['url'] for x in found['Ménigoute']],['https://francearchives.gouv.fr/fr/location/123'])

    def test_allowlist_and_challenges(self):
        self.assertFalse(allowed('https://www.geneanet.org/registres/view/1120454'))
        self.assertFalse(allowed('http://francearchives.gouv.fr'))
        self.assertFalse(allowed('https://localhost/a.pdf'))
        self.assertFalse(allowed('https://francearchives.gouv.fr@evil.example/a.pdf'))
        self.assertTrue(allowed('https://francearchives.gouv.fr/fr/facomponent/test'))
        with self.assertRaises(PermissionError):
            links_from_html(b'<title>Access Denied</title>','https://francearchives.gouv.fr/',claim())

    def test_extract_real_link_not_thumbnails(self):
        raw=b'<title>Menigoute registre naissances 1870</title><p>Menigoute naissances 1870 <a href="/scan.pdf">Telecharger PDF</a><img src="/logo.png"></p>'
        hits=links_from_html(raw,'https://francearchives.gouv.fr/fr/facomponent/test',claim())
        self.assertEqual([x['url'] for x in hits],['https://francearchives.gouv.fr/scan.pdf'])

    def test_iiif_explicit_rights(self):
        data={'rights':'https://creativecommons.org/publicdomain/mark/1.0/',
              'items':[{'items':[{'items':[{'body':{'type':'Image','id':'https://gallica.bnf.fr/new.jpg'}}]}]}]}
        self.assertEqual(iiif_links(data,'https://gallica.bnf.fr/manifest')[0]['page_hint'],1)
        with self.assertRaises(PermissionError):iiif_links({'items':data['items']},'https://gallica.bnf.fr/manifest')

    def test_never_count_html_or_duplicate(self):
        with TemporaryDirectory() as d:
            root=Path(d);state={'assets':{}};raw=pdf();h=sha(raw);c=claim()
            with self.assertRaises(ValueError):save_asset(root,state,set(),b'<html>search</html>','https://francearchives.gouv.fr/',{},c)
            self.assertIsNone(save_asset(root,state,{h},raw,'https://francearchives.gouv.fr/x.pdf',{},c))
            a=save_asset(root,state,set(),raw,'https://francearchives.gouv.fr/x.pdf',{},c)
            self.assertEqual(a['sha256'],h)
            self.assertEqual(save_asset(root,state,set(),raw,'https://francearchives.gouv.fr/y.pdf',{},c),a)
            self.assertEqual(len(state['assets']),1)

    def test_role_required(self):
        c=claim();u={'page':1,'method':'pdf_text','text':'Jean BOUCHAUD ne le 2 janvier 1870, fils de Pierre BOUCHAUD.'}
        m=qualify(c,u);self.assertTrue(m['date_exacte'])
        self.assertEqual(m['status'],'candidat_a_verifier')
        self.assertIsNone(qualify(c,{**u,'text':'Jean BOUCHAUD et Pierre BOUCHAUD, 1870.'}))
        self.assertIsNone(qualify(c,{**u,'text':'Jean BOUCHAUD ne le 2 janvier 1870, fils de Louis BOUCHAUD.'}))

    def test_new_parent_hypothesis_and_cote(self):
        c=claim()
        u={'page':1,'method':'pdf_text','text':'Jean BOUCHAUD ne le 2 janvier 1870, fils de Pierre BOUCHAUD et de Marie DUPONT.'}
        found=new_parent_mentions(c,u,['Pierre BOUCHAUD'])
        self.assertEqual([x['parent'] for x in found],['Marie DUPONT'])
        self.assertEqual(found[0]['status'],'nouvelle_hypothese_non_validee')
        self.assertEqual(new_parent_mentions(c,{**u,'text':u['text'].replace('1870','1871')},[]),[])
        self.assertEqual(archive_references('Recensement cote 6 M 233 et 3 Q 19/482'),['6 M 233','3 Q 19/482'])

    def test_ai_cannot_invent_result(self):
        hits=[{'title':'A','url':'https://francearchives.gouv.fr/a'},{'title':'B','url':'https://francearchives.gouv.fr/b'}]
        with patch('genealogie.investigate.ask_local',return_value={'ordre':[1,1,99,'0']}):
            self.assertEqual(prioritize(claim(),hits),[hits[1],hits[0]])

    def test_new_web_document_pipeline_and_resume(self):
        with TemporaryDirectory() as d:
            root=Path(d);write_json(root/'data/genealogie.json',tree())
            source='https://francearchives.gouv.fr/fr/facomponent/fixture'
            hit={'url':source,'title':'Ménigoute, naissances 1870','excerpt':'registre'}
            html=b'<title>Menigoute registre naissances 1870</title><p>Menigoute naissances 1870 <a href="/scan.pdf">Telecharger PDF</a></p>'
            f=Mock();f.calls=0
            f.fetch.side_effect=[(html,'text/html',source),(pdf(),'application/pdf','https://francearchives.gouv.fr/scan.pdf')]
            with patch.dict('os.environ',{'TAVILY_API_KEY':'test-key'}),patch('genealogie.investigate.search_web',return_value=[hit]) as search,patch('genealogie.investigate.Fetcher',return_value=f):
                campaign(root,rounds=2,budget=1,offline=False,vision=False,retry_blocked=False)
                search.assert_called_once()
            r=read_json(root/'preuves/investigation/resultats.json')
            self.assertEqual(r['counts']['nouveaux_pdf_images'],1)
            self.assertEqual(r['counts']['pieces_avec_candidat'],1)
            self.assertEqual(r['counts']['candidats'],1)
            self.assertEqual(len(list((root/'preuves/investigation/documents').glob('*'))),1)
            self.assertTrue(next(iter(r['matches'].values())).get('annotation'))
            with patch('genealogie.investigate.search_web') as search,patch('genealogie.investigate.Fetcher',return_value=f):
                campaign(root,rounds=2,budget=1,offline=True,vision=False,retry_blocked=False)
                search.assert_not_called()
            self.assertEqual(read_json(root/'preuves/investigation/resultats.json')['counts']['nouveaux_pdf_images'],1)

if __name__=='__main__':unittest.main()
