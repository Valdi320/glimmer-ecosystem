import concurrent.futures
import copy
import pathlib
import tempfile
import unittest
from unittest.mock import patch
from glimmer_core import languages as l

class Languages(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.registry=l.Registry(pathlib.Path(self.temp.name)/"registry")
        self.registry.initialize()
    def tearDown(self):self.temp.cleanup()
    def test_complete_ported_inventory(self):
        ids={row["id"] for row in l.catalog()}
        expected={"rust","c","cpp","csharp","go","typescript","javascript","python","sql-sqlite","lean4","idris2",
                  "roc","verse","flix","koka","bend2","rhai","exo2","lobster","blood","rattle","rattle-guard",
                  "gleam","zig","odin","lua","jq","bob-pipe"}
        self.assertEqual(ids,expected)
        self.assertEqual(len(ids),28)
    def test_empty_registry_denies_show(self):
        self.assertEqual(self.registry.status()["enabled"],{})
        with self.assertRaises(ValueError):self.registry.show("rust")
    def test_enable_exact_show_reopen_disable(self):
        first=self.registry.enable("rust")
        self.assertFalse(first["already_enabled"])
        self.assertTrue(self.registry.enable("rust")["already_enabled"])
        recreated=l.Registry(self.registry.base.path)
        result=recreated.show("rust")
        self.assertEqual(result["guide"]["id"],"rust")
        self.assertEqual(result["sha256"],first["sha256"])
        recreated.disable("rust")
        with self.assertRaises(ValueError):self.registry.show("rust")
    def test_no_fuzzy_auto_enable(self):
        for name in ("Rust","ru","rust please","../rust","shell","https://example.test"):
            with self.assertRaises(ValueError):self.registry.enable(name)
        self.assertEqual(self.registry.status()["enabled"],{})
    def test_changed_guide_requires_new_enable(self):
        self.registry.enable("blood")
        data=l.load_bundle()
        data["blood"]["guide"]+=" Synthetic change."
        with patch.object(l,"load_bundle",return_value=data):
            with self.assertRaises(ValueError):self.registry.show("blood")
            with self.assertRaises(ValueError):self.registry.enable("blood")
            self.registry.disable("blood")
            self.registry.enable("blood")
            self.assertIn("Synthetic change.",self.registry.show("blood")["guide"]["guide"])
    def test_no_execution_or_remote_source_fields(self):
        sample=l.load_bundle()["python"]
        for field in ("runtime","command","shell","executable","prompt"):
            bad=dict(sample,**{field:"fiction"})
            with self.assertRaises(ValueError):l.validate_guide(bad)
        for url in ("file:///etc/passwd","http://example.test","https://user:pass@example.test","https://example.test/?token=fiction"):
            bad=dict(sample,sources=[url])
            with self.assertRaises(ValueError):l.validate_guide(bad)
    def test_manifest_corruption_refused(self):
        self.registry.enable("rust")
        p=self.registry.base.path/l.REGISTRY_FILE
        p.write_text('{"format":1,"format":1}')
        with self.assertRaises(ValueError):self.registry.show("rust")
        with self.assertRaises(ValueError):self.registry.enable("python")
        self.assertEqual(p.read_text(),'{"format":1,"format":1}')
    def test_duplicate_bundle_id(self):
        guide=l.load_bundle()["rust"]
        with self.assertRaises(ValueError):l.validate_bundle({"format":1,"guides":[guide,guide]})
    def test_concurrent_enable(self):
        with concurrent.futures.ThreadPoolExecutor(4) as pool:
            result=list(pool.map(self.registry.enable,["rust"]*4))
        self.assertEqual(sum(not x["already_enabled"] for x in result),1)
        self.assertEqual(list(self.registry.status()["enabled"]),["rust"])
    def test_blood_correction_and_no_mastery_claim(self):
        self.registry.enable("blood")
        g=self.registry.show("blood")["guide"]
        self.assertIn("--trials 8 --timeout 20 --engine native",g["guide"])
        self.assertIn("BLOOD_TEST_TIMEOUT_MS=20000 blood --frozen test --seeds 0:32 --engine vm",g["guide"])
        self.assertNotIn("--seeds 0:32 --trials",g["guide"])
        self.assertIn("not model mastery",g["guide"])
        self.assertEqual(g["reference_version"],"0.0.30")
        for version in ("0.0.28","0.0.29","0.0.30"):
            self.assertIn("https://github.com/anomalyco/blood/releases/tag/v"+version,g["sources"])
        self.assertIn("never rewrite a real project automatically",g["guide"])
    def test_reference_only_disclosed(self):
        row=next(x for x in l.catalog() if x["id"]=="verse")
        self.assertEqual(row["kind"],"reference-only")
    def test_no_path_in_provenance(self):
        for g in l.load_bundle().values():
            for basis in g["provenance"]:
                self.assertNotIn("/",basis["source"])
                self.assertEqual(len(basis["sha256"]),64)

if __name__=="__main__":unittest.main()
