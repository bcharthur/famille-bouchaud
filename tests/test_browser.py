import unittest
from genealogie.browser import permitted, safe_link, claim_rows, add_job
from test_investigation import claim

class BrowserTests(unittest.TestCase):
    def test_allowed_sources(self):
        self.assertTrue(permitted('https://www.relevesdu79.fr/php/afficher.php'))
        self.assertFalse(permitted('https://www.relevesdu79.fr@evil.example/a'))
        self.assertFalse(permitted('http://www.relevesdu79.fr/a'))
        self.assertIsNone(safe_link('https://www.relevesdu79.fr/', 'https://localhost/a'))

    def test_historical_clues_only(self):
        rows=[{'text':'Jean BOUCHAUD | Ménigoute | 1870 | cote 3 E 123','links':[]},
              {'text':'Jean BOUCHAUD | Ménigoute | 2024','links':[]},
              {'text':'Pierre MARTIN | Ménigoute | 1870','links':[]}]
        found=claim_rows(rows,claim())
        self.assertEqual(len(found),1)
        self.assertEqual(found[0]['status'],'indice_releve_non_original')

    def test_persistent_dedup(self):
        state={'jobs':{}}
        url='https://www.relevesdu79.fr/php/afficher.php'
        add_job(state,url,'claim','surname',term='BOUCHAUD')
        add_job(state,url,'claim','surname',term='BOUCHAUD')
        add_job(state,url,'claim','surname',term='BOUCHAULT')
        self.assertEqual(len(state['jobs']),2)
