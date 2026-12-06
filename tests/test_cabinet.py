import unittest
from genealogie.cabinet import parse_list,graph, matches_row
class CabinetTests(unittest.TestCase):
    def test_homonyms_and_parent_pair(self):
        def row(n,p,oc,rest):
            return f'- [BOUCHAUD {n}](https://gw.geneanet.org/pchargelegue?lang=fr\\&n=bouchaud\\&p={p}\\&oc={oc}) {rest}'
        rows=parse_list('\n'.join([
            row('Jean','jean',0,'1742-1815, marié en 1774 avec Jeanne SINVET.'),
            row('Jean','jean',1,'1779-1856, fils de Jean BOUCHAUD et Jeanne SINVET, marié en 1809 avec Radegonde ARTAULT.'),
            row('Jean','jean',2,'1721-1793, marié en 1751 avec Jeanne RAVEAU.'),
            row('Adeline','adeline',0,'1897-1898, fille de Firmin BOUCHAUD et Louise PARAULT.'),
        ]))
        self.assertEqual(len({x['id'] for x in rows}),4)
        g=graph(rows,{'people':[]})
        rel=next(x for x in g['relations'] if x['child']==rows[1]['id'] and x['parent_label']=='Jean BOUCHAUD')
        self.assertEqual(rel['parent_candidates'],[rows[0]['id']])
        self.assertEqual(rel['status'],'hypothese_collaborative')
    def test_unknown_birth_not_filiation_web_task(self):
        rows=parse_list('- [BOUCHAUD Jean](https://gw.geneanet.org/pchargelegue?n=bouchaud&p=jean), fils de Pierre BOUCHAUD et Marie TEST.')
        self.assertEqual(graph(rows,{'people':[]})['missions'],[])
    def test_exact_couple_not_surname(self):
        c={'person':'Jean BOUCHAUD','year':1809,'variants':['BOUCHAUD','BOUCHAULT'],'spouse':'Radegonde Victoire ARTAULT'}
        self.assertTrue(matches_row('Contrat de Mariage PELISSON Pierre Joseph 14 10 1809 BOUCHAULT Jean ARTAULT Radégonde Victoire',c))
        self.assertFalse(matches_row('Contrat de Mariage PELISSON Pierre Joseph 14 10 1809 BOUCHAULT Pierre ARTAULT Radégonde Victoire',c))

    def test_model_plan_cannot_invent_jobs(self):
        from genealogie.cabinet_ai import valid_order
        self.assertEqual(valid_order({'ordre':[2,2,999,-1,'1',True]},4),[2,0,1,3])

    def test_detail_requires_exact_date_and_couple(self):
        from genealogie.cabinet import matches_detail
        c={'person':'Jean BOUCHAUD','date':'1809-10-14','variants':['BOUCHAUD','BOUCHAULT'],'spouse':'Radegonde Victoire ARTAULT'}
        self.assertTrue(matches_detail('14 octobre 1809 BOUCHAULT Jean ARTAULT Radégonde Victoire',c))
        self.assertFalse(matches_detail('15 octobre 1809 BOUCHAULT Jean ARTAULT Radégonde Victoire',c))
        self.assertFalse(matches_detail('14 octobre 1809 BOUCHAULT Pierre ARTAULT Radégonde Victoire',c))
