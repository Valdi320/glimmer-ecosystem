import hashlib,json,os,pathlib,tempfile,unittest
from unittest.mock import patch
from glimmer_core import skill_recipes as s,adopted_skills as a
class Recipes(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=pathlib.Path(self.temp.name);self.binary=self.root/"fixture";self.binary.write_bytes(b"fixture");self.binary.chmod(0o700);self.sha=hashlib.sha256(b"fixture").hexdigest()
    def test_six_recipes_nine_operations(self):
        rows=s.list_recipes()
        self.assertEqual(len(rows),6);self.assertEqual(sum(len(x["operations"]) for x in rows),9)
        for row in rows:
            result=s.manifest(row["id"],str(self.binary),self.sha);self.assertFalse(result["execution_performed"]);self.assertFalse(result["adoption_performed"])
            self.assertFalse(result["matches_tested_executable"]);self.assertEqual(result["manifest"]["runtime"]["sha256"],self.sha)
    def test_wrong_hash_and_unknown_refused(self):
        for id,sha in (("lua","0"*64),("not-known",self.sha)):
            with self.assertRaises(ValueError):s.manifest(id,str(self.binary),sha)
    def test_independent_smoke_contents(self):
        c=s.catalog()
        self.assertEqual(json.loads(c["jq-json"]["operations"]["normalizar"]["smoke_output"]),{"a":1,"z":2})
        self.assertEqual(c["lua"]["operations"]["run"]["smoke_output"],"hola\n")
        self.assertEqual(len(c["cargo-mutants"]["operations"]["enumerar"]["smoke_output"].splitlines()),5)
        self.assertIn("No syntactic changes.",c["difftastic"]["operations"]["comparar-rust"]["smoke_output"])
        scan=json.loads(c["rattle-guard"]["operations"]["auditar"]["smoke_output"])
        self.assertEqual([x["rule_id"] for x in scan["findings"]],["RG001","RG001"])
        self.assertIn("2 let several answers through",c["rattle-guard"]["operations"]["contraejemplos"]["smoke_output"])

@unittest.skipUnless(os.environ.get("GLIMMER_RECIPES_REAL")=="1","Optional actual adopted executables")
class ActualRecipes(unittest.TestCase):
    def test_all_nine_exact_and_negatives(self):
        root=pathlib.Path(os.environ["GLIMMER_RECIPES_ROOT"])
        paths={"cargo-mutants":root/"cargo-mutants/cargo-mutants","difftastic":root/"difftastic/difft","html-markdown":root/"html-markdown/html-to-markdown",
               "jq-json":pathlib.Path("/usr/bin/jq"),"lua":root/"lua/lua-5.4.7/src/lua","rattle-guard":root/"rattle-guard/rattle-guard"}
        with tempfile.TemporaryDirectory() as d:
            registry=a.Registry(pathlib.Path(d)/"registry");registry.initialize();manifest_shas={}
            for name,p in paths.items():
                m=s.manifest(name,str(p),hashlib.sha256(p.read_bytes()).hexdigest())["manifest"]
                receipt=registry.adopt(m,registry.preview(m)["approval"],confirm=True)
                self.assertEqual(receipt["exact_smoke"],{k:True for k in m["runtime"]["operations"]})
                manifest_shas[name]=receipt["manifest_sha256"]
            # Formatting-only and semantic changes must remain distinct.
            def run(n,op,source):return registry.run(n,op,source,expected_manifest_sha=manifest_shas[n],confirm=True)["result"]
            source=s.catalog()["difftastic"]["operations"]["comparar-rust"]["smoke_input"]
            diff=run("difftastic","comparar-rust",source.replace(" x*2"," x*3"))
            self.assertTrue(diff["ok"]);self.assertNotIn("No syntactic changes.",diff["untrusted_output"])
            self.assertFalse(run("jq-json","normalizar","{invalid")["ok"])
            self.assertFalse(run("lua","run","print(")["ok"])
            weak=s.catalog()["rattle-guard"]["operations"]["auditar"]["smoke_input"]
            strong=weak.replace("result ≡ 0 ⊎ ⊤","result ≡ available - spend").replace("result ≡ true ⊎ ⊤","(result ≡ true) ↔ (price ≤ available)")
            audit=run("rattle-guard","auditar",strong)
            self.assertTrue(audit["ok"]);self.assertNotIn("RG001",audit["untrusted_output"])
