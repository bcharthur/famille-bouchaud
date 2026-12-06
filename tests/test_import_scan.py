from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from genealogie.import_scan import import_scan
from genealogie.model import read_json, write_json
from genealogie.investigate import campaign
from test_investigation import tree, claim, pdf

class ImportTests(TestCase):
    def test_import_offline_and_resume(self):
        with TemporaryDirectory() as d:
            root=Path(d);write_json(root/'data/genealogie.json',tree())
            p=root/'preuves/a_importer/acte.pdf';p.parent.mkdir(parents=True)
            p.write_bytes(pdf());cid=claim()['id']
            args=(root,'preuves/a_importer/acte.pdf','https://archives-deux-sevres-vienne.fr/ark:/fixture','Registre de test','COTE TEST vue 1',[cid])
            import_scan(*args);import_scan(*args)
            r=read_json(root/'preuves/investigation/state.json')
            self.assertEqual(len(r['assets']),1);self.assertEqual(len(r['links']),1)
            self.assertEqual(next(iter(r['assets'].values()))['kind'],'import_declare_non_verifie')
            with patch('genealogie.investigate.search_web') as search:
                campaign(root,rounds=2,budget=1,offline=True,vision=False,retry_blocked=False,target=cid)
                search.assert_not_called()
            self.assertEqual(read_json(root/'preuves/investigation/resultats.json')['counts']['candidats'],1)

    def test_reject_outside_inbox(self):
        with TemporaryDirectory() as d:
            root=Path(d);write_json(root/'data/genealogie.json',tree())
            p=root/'acte.pdf';p.write_bytes(pdf())
            with self.assertRaises(ValueError):
                import_scan(root,'acte.pdf','https://archives-deux-sevres-vienne.fr/ark:/fixture','Registre','COTE TEST',[claim()['id']])
