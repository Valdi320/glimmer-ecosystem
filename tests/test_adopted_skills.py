import copy,pathlib,tempfile,unittest
from unittest.mock import patch
from glimmer_core import adopted_skills as a
def manifest(runtime=None):
    return {"id":"test-skill","name":"Fictional skill","version":"1","aliases":["test skill"],"purpose":"Test purpose","guide":"Reference text","sources":["https://example.com/"],"runtime":runtime}
def runtime():
    return {"executable":"/usr/bin/sort","sha256":"a"*64,"operations":{"sort-numeric":{"argv":["-n","{input}"],"extension":".txt","description":"Sort","smoke_input":"2\n1\n","smoke_output":"1\n2\n"}}}
class AdoptedSkills(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.r=a.Registry(pathlib.Path(self.temp.name)/"registry");self.r.initialize()
    def test_guide_only_and_list(self):
        m=manifest();p=self.r.preview(m);r=self.r.adopt(m,p["approval"],confirm=True)
        self.assertTrue(r["guide_only"]);self.assertEqual(self.r.list()["skills"][0]["id"],m["id"])
        self.assertEqual(self.r.read(m["id"])["manifest"],m)
        with self.assertRaises((ValueError,OSError)):self.r.adopt(m,p["approval"],confirm=True)
    def test_preview_binding_and_confirmation(self):
        m=manifest();p=self.r.preview(m)
        with self.assertRaises(ValueError):self.r.adopt(m,p["approval"])
        with self.assertRaises(ValueError):self.r.adopt(m|{"guide":"Different"},p["approval"],confirm=True)
    def test_invalid_urls_and_ids(self):
        for m in (manifest()|{"id":"../x"},manifest()|{"sources":["http://example.com/"]},manifest()|{"sources":["https://a:b@example.com/"]},manifest()|{"aliases":[[]]}):
            with self.subTest(m=m),self.assertRaises((ValueError,TypeError)):a.validate(m)
    def test_fixed_argv(self):
        for args in (["-n"],["{input}","{input}"],["/etc/passwd","{input}"],["{input}","foo/bar"],["{input}","--x\n"]):
            r=runtime();r["operations"]["sort-numeric"]["argv"]=args
            with patch.object(a,"trusted_binary",return_value=pathlib.Path("/usr/bin/sort")):
                with self.subTest(args=args),self.assertRaises(ValueError):a.validate(manifest(r))
    def test_smoke_must_be_exact(self):
        m=manifest(runtime())
        with patch.object(a,"trusted_binary",return_value=pathlib.Path("/usr/bin/sort")),patch.object(a,"observed_binary",return_value=pathlib.Path("/usr/bin/sort")):
            p=self.r.preview(m)
            with self.assertRaises(ValueError):self.r.adopt(m,p["approval"],confirm=True,executor=lambda *args:{"ok":True,"untrusted_output":"not expected\n1\n2\n"})
            self.assertEqual(self.r.list()["skills"],[])
    def test_guide_cannot_execute(self):
        m=manifest();p=self.r.preview(m);r=self.r.adopt(m,p["approval"],confirm=True)
        with self.assertRaises(ValueError):self.r.run(m["id"],"sort-numeric","1",expected_manifest_sha=r["manifest_sha256"],confirm=True)
