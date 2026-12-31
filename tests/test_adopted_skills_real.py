import os,pathlib,shutil,tempfile,unittest
from glimmer_core import adopted_skills as a,proof_qa
@unittest.skipUnless(os.environ.get("GLIMMER_ADOPTED_SKILLS_REAL")=="1","Explicit trusted tool sandbox opt-in.")
class RealAdoptedSkills(unittest.TestCase):
    def test_real_sort_and_changed_binary(self):
        with tempfile.TemporaryDirectory() as td:
            root=pathlib.Path(td);b=root/"sort-fixture";shutil.copy2("/usr/bin/sort",b)
            r=a.Registry(root/"registry");r.initialize()
            m={"id":"numeric-sort","name":"Numeric sort","version":"system","aliases":["sort numbers"],"purpose":"Sort numeric text","guide":"Reference only.","sources":["https://www.gnu.org/software/coreutils/"],"runtime":{"executable":str(b),"sha256":proof_qa.file_hash(b),"operations":{"sort-numeric":{"argv":["-n","{input}"],"extension":".txt","description":"Sort numbers","smoke_input":"2\n1\n","smoke_output":"1\n2\n"}}}}
            p=r.preview(m);z=r.adopt(m,p["approval"],confirm=True)
            out=r.run("numeric-sort","sort-numeric","3\n-1\n",expected_manifest_sha=z["manifest_sha256"],confirm=True)
            self.assertEqual(out["result"]["untrusted_output"],"-1\n3\n")
            with b.open("ab") as f:f.write(b"x")
            with self.assertRaises(ValueError):r.run("numeric-sort","sort-numeric","3\n",expected_manifest_sha=z["manifest_sha256"],confirm=True)
