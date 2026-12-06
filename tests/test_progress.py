from unittest import TestCase
from unittest.mock import patch, Mock
from genealogie.investigate import Fetcher, secondary_document, rank
from genealogie.vision import literal_image
from test_investigation import claim

class ProgressTests(TestCase):
    def test_review_not_a_register(self):
        hit={'url':'https://www.genea79.fr/images/cercle-genea/Revues/Genea79_101.pdf',
             'title':"Assemblée générale", 'excerpt':'Ménigoute 1870 naissance registre'}
        self.assertTrue(secondary_document(hit))
        self.assertEqual(rank(hit,claim()),0)

    def test_wrong_date_binary_rejected(self):
        hit={'url':'https://francearchives.gouv.fr/a.pdf','title':'Ménigoute naissances 1800','excerpt':'registre'}
        self.assertEqual(rank(hit,claim()),0)

    def test_robots_redirect_and_cache(self):
        f=Fetcher()
        f.raw=Mock(side_effect=[(None,'','https://www.francearchives.gouv.fr/robots.txt',301),
            (b'User-agent: *\nDisallow: /private','text/plain','https://www.francearchives.gouv.fr/robots.txt',200)])
        f.check_robots('https://francearchives.gouv.fr/a')
        with self.assertRaises(PermissionError):f.check_robots('https://francearchives.gouv.fr/private')
        self.assertEqual(f.raw.call_count,2)

    def test_robots_html_stays_blocked(self):
        f=Fetcher();f.raw=Mock(return_value=(b'<html>captcha</html>','text/html','https://francearchives.gouv.fr/robots.txt',200))
        for _ in range(2):
            with self.assertRaises(PermissionError):f.check_robots('https://francearchives.gouv.fr/a')
        self.assertEqual(f.raw.call_count,1)

    def test_truncated_vision_has_explicit_fallback(self):
        responses=[{'done_reason':'length','message':{'content':'{"texte":"incomplet'}},
                   {'done_reason':'stop','message':{'content':'Jean [illisible]'}}]
        with patch('genealogie.vision.request',side_effect=responses) as req:
            self.assertEqual(literal_image(Mock(),b'image'),'Jean [illisible]')
            self.assertEqual(req.call_count,2)
            self.assertNotIn('format',req.call_args.kwargs['json'])

    def test_truncated_fallback_is_not_evidence(self):
        responses=[{'done_reason':'length','message':{'content':'{"texte":"incomplet'}},
                   {'done_reason':'length','message':{'content':'incomplet'}}]
        with patch('genealogie.vision.request',side_effect=responses):
            with self.assertRaises(ValueError):literal_image(Mock(),b'image')
