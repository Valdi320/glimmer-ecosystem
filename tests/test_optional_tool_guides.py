import copy,json,pathlib,tempfile,unittest
from glimmer_core import adopted_skills as a

class OptionalToolGuides(unittest.TestCase):
    root=pathlib.Path(__file__).resolve().parents[1]/'examples'/'tool-guides'
    expected={'patina-110','game-assets-mcp','outprinted-cad','realistic-remaster','llama-130'}
    def manifest(self,id):
        return json.loads((self.root/(id+'.json')).read_text())
    def test_exact_catalog(self):
        self.assertEqual({p.stem for p in self.root.glob('*.json')},self.expected)
        for id in self.expected:
            with self.subTest(id=id):
                d=self.manifest(id);a.validate(d);self.assertEqual(d['id'],id);self.assertIsNone(d['runtime']);self.assertTrue(all(x.startswith('https://') for x in d['sources']))
    def test_independent_explicit_adoptions_and_execution_denial(self):
        with tempfile.TemporaryDirectory() as t:
            r=a.Registry(pathlib.Path(t)/'registry');r.initialize();self.assertEqual(r.list()['skills'],[])
            for id in sorted(self.expected):
                m=self.manifest(id);p=r.preview(m)
                with self.subTest(id=id):
                    with self.assertRaises(ValueError):r.adopt(m,p['approval'])
                    with self.assertRaises(ValueError):r.adopt(m|{'guide':m['guide']+' Changed.'},p['approval'],confirm=True)
                    rec=r.adopt(m,p['approval'],confirm=True);self.assertTrue(rec['guide_only']);self.assertEqual(r.read(id)['manifest'],m)
                    with self.assertRaises(ValueError):r.run(id,'not-authorized','input',expected_manifest_sha=rec['manifest_sha256'],confirm=True)
            self.assertEqual({x['id'] for x in r.list()['skills']},self.expected)
