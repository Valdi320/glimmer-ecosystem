import copy
import hashlib
import json
import pathlib
import struct
import tempfile
import unittest
from unittest.mock import patch
from glimmer_core import bob_asset as b,code_qa

def triangle_glb(external=False):
    data=struct.pack("<9f3H",0,0,0,1,0,0,0,1,0,0,1,2);data+=b"\0"*((-len(data))%4)
    g={"asset":{"version":"2.0"},"buffers":[{"byteLength":len(data)}],"bufferViews":[{"buffer":0,"byteOffset":0,"byteLength":36,"target":34962},{"buffer":0,"byteOffset":36,"byteLength":6,"target":34963}],"accessors":[{"bufferView":0,"componentType":5126,"count":3,"type":"VEC3","min":[0,0,0],"max":[1,1,0]},{"bufferView":1,"componentType":5123,"count":3,"type":"SCALAR"}],"meshes":[{"name":"triangle","primitives":[{"attributes":{"POSITION":0},"indices":1}]}],"nodes":[{"mesh":0}],"scenes":[{"nodes":[0]}],"scene":0}
    if external:g["buffers"][0]["uri"]="other.bin"
    raw=json.dumps(g,separators=(",",":")).encode();raw+=b" "*((-len(raw))%4)
    chunks=struct.pack("<I4s",len(raw),b"JSON")+raw+struct.pack("<I4s",len(data),b"BIN\0")+data
    return struct.pack("<4sII",b"glTF",2,12+len(chunks))+chunks
METRICS={"ok":True,"parts":{"triangle":{"faces":1,"watertight":False,"components":1,"genus":0,"volume":0,"bbox_min":[0,0,0],"bbox_max":[1,0,1],"verts":3,"tris":1,"surface_area":.5,"material":"default","boundary_edges":3,"non_manifold_edges":0,"open_at":[.5,0,0]}}}
def receipt(output,**kw):return {"returncode":0,"timeout":False,"output_incomplete":False,"output":output}|kw
class BobAsset(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.asset=pathlib.Path(self.temp.name)/"triangle.glb";self.raw=triangle_glb();self.asset.write_bytes(self.raw)
    def inspect(self,runner=None,approval=True):
        if runner is None:
            runner=lambda work,args,**kw:receipt("GLIMMER_SANDBOX_OK" if kw["label"]=="bob-preflight" else "bob 1.4\n" if kw["label"]=="bob-version" else json.dumps(METRICS))
        with patch.object(b,"trusted_bob",return_value="/fiction/bob"),patch.object(code_qa,"check_dependencies"):
            return b.inspect(str(self.asset),bob="dummy",confirm_trusted_runtime=approval,runner=runner)
    def test_header_and_external_uri(self):
        self.assertEqual(b.validate_glb(self.raw)["glb_version"],2)
        for data in (b"",self.raw[:-1],b"bad!"+self.raw[4:],triangle_glb(True)):
            with self.assertRaises((ValueError,TypeError)):b.validate_glb(data)
    def test_inspection(self):
        d=self.inspect();self.assertEqual(d["asset_sha256"],hashlib.sha256(self.raw).hexdigest())
        self.assertEqual(d["parts"][0]["boundary_edges"],3);self.assertFalse(d["parts"][0]["watertight"])
        self.assertFalse(d["visual_quality_certified"]);self.assertFalse(d["all_openings_are_defects"]);self.assertEqual(self.asset.read_bytes(),self.raw)
    def test_bad_metrics(self):
        for k,v in (("faces",True),("volume","bad"),("watertight","true"),("bbox_min",[2,0,0]),("boundary_edges",-1)):
            data=copy.deepcopy(METRICS);data["parts"]["triangle"][k]=v
            with self.assertRaises((ValueError,TypeError)):b.normalize(json.dumps(data))
    def test_permission_and_preflight(self):
        with self.assertRaises(ValueError):self.inspect(approval=False)
        calls=[]
        def runner(*a,**kw):calls.append(kw);return receipt("wrong")
        with self.assertRaises(ValueError):self.inspect(runner=runner)
        self.assertEqual(len(calls),1)
    def test_version(self):
        def runner(*a,**kw):return receipt("GLIMMER_SANDBOX_OK" if kw["label"]=="bob-preflight" else "bob 9.9")
        with self.assertRaises(ValueError):self.inspect(runner=runner)
    def test_links(self):
        link=self.asset.parent/"link.glb";link.symlink_to(self.asset)
        with self.assertRaises((ValueError,OSError)):b.read_asset(str(link))
        import os
        os.link(self.asset,self.asset.parent/"hard.glb")
        with self.assertRaises(ValueError):b.read_asset(str(self.asset))
    def test_changed_source(self):
        def fake(work,args,**kw):
            if kw["label"]=="bob-preflight":return receipt("GLIMMER_SANDBOX_OK")
            if kw["label"]=="bob-version":return receipt("bob 1.4")
            self.asset.write_bytes(self.raw+b"x");return receipt(json.dumps(METRICS))
        with self.assertRaises(ValueError):self.inspect(runner=fake)
    def test_mount_is_readonly(self):
        cmd=code_qa.isolated_command(pathlib.Path("/tmp/fiction"),"fixture.scope",["/opt/bob"],bob="/fiction/bob")
        i=cmd.index("/opt/bob");self.assertEqual(cmd[i-2:i+1],["--ro-bind","/fiction/bob","/opt/bob"])
        self.assertIn("--unshare-all",cmd)
if __name__=="__main__":unittest.main()
