import os
import pathlib
import tempfile
import unittest
from glimmer_core import project_map as m,project_capabilities as caps
class Map(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();d=pathlib.Path(self.temp.name)
        self.root=d/"project";self.root.mkdir();(self.root/"src").mkdir()
        self.a=self.root/"src"/"a.py";self.a.write_text("from .b import f\nclass Foo:\n    def run(self):\n        return f()\n")
        self.b=self.root/"src"/"b.py";self.b.write_text("def f():\n    return 3\n")
        (self.root/"src"/"c.rs").write_text("pub fn f(){}")
        (self.root/"outside.py").write_text("def hidden():pass\n")
        self.registry=caps.Registry(d/"permissions");self.registry.initialize()
        self.registry.grant("map-grant",str(self.root),"src",["project_read"])
        self.addCleanup(self.temp.cleanup)
    def map(self,paths=None,grant="map-grant"):return m.snapshot(self.registry,grant,{"paths":["a.py","b.py","c.rs"] if paths is None else paths})
    def test_exact_facts(self):
        r=self.map();self.assertEqual(r,self.map(["c.rs","b.py","a.py"]))
        self.assertFalse(r["runtime_relationships_verified"])
        self.assertEqual([x["path"] for x in r["files"]],["a.py","b.py","c.rs"])
        self.assertEqual(r["files"][2]["analysis"],"digest_only")
        facts=r["files"][0]["facts"]
        self.assertEqual([x["name"] for x in facts],[".b","Foo","Foo.run"])
        self.assertNotIn(str(self.root),str(r))
    def test_absolute_import_candidate(self):
        self.a.write_text("import b\nimport nonexistent\n")
        r=self.map(["a.py","b.py"])
        facts=r["files"][0]["facts"]
        self.assertEqual(facts[0]["possible_local_targets"],["b.py"])
        self.assertEqual(facts[0]["resolution"],"syntactic_candidate_only")
        self.assertEqual(facts[1]["resolution"],"not_resolved")
    def test_changed_hash(self):
        r=self.map();self.b.write_text("def f():\n    return 4\n")
        self.assertNotEqual(r["snapshot_sha256"],self.map()["snapshot_sha256"])
    def test_permission_and_outside(self):
        for paths in (["../outside.py"],["/etc/passwd"],["a.py","a.py"],[".env"]):
            with self.subTest(paths=paths),self.assertRaises(ValueError):self.map(paths)
        self.registry.revoke("map-grant")
        with self.assertRaises(ValueError):self.map()
    def test_list_only(self):
        self.registry.grant("list-only",str(self.root),"src",["project_list"])
        with self.assertRaises(ValueError):self.map(grant="list-only")
    def test_no_execution(self):
        self.a.write_text("raise RuntimeError('not executed')\nimport b\n")
        r=self.map();self.assertEqual(r["files"][0]["analysis"],"python_ast_facts")
    def test_syntax_error(self):
        self.a.write_text("def broken(")
        self.assertEqual(self.map()["files"][0]["analysis"],"syntax_unconfirmed")
    def test_symlink(self):
        (self.root/"src"/"link.py").symlink_to(self.root/"outside.py")
        with self.assertRaises((ValueError,OSError)):self.map(["link.py"])
    def test_change_during_read(self):
        from unittest.mock import patch
        actual=caps.read_text
        def read(scope,path,**kw):
            returned=actual(scope,path,**kw)
            if path=="a.py":self.a.write_text("def changed(): pass\n")
            return returned
        with patch.object(caps,"read_text",side_effect=read):
            with self.assertRaises(ValueError):self.map()
    def test_relative_package_candidate(self):
        pkg=self.root/"src"/"pkg";pkg.mkdir()
        (pkg/"a.py").write_text("from .b import f\n");(pkg/"b.py").write_text("def f(): pass\n")
        r=self.map(["pkg/a.py","pkg/b.py"])
        self.assertEqual(r["files"][0]["facts"][0]["possible_local_targets"],["pkg/b.py"])
        self.assertEqual(r["files"][0]["facts"][0]["resolution"],"syntactic_candidate_only")
if __name__=="__main__":unittest.main()
