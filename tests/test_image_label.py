import os,pathlib,tempfile,unittest
from unittest.mock import patch
from glimmer_core import image_label as m
from test_image_label_pixels import fixture,tile

class Label(unittest.TestCase):
    def setUp(self):
        try:import PIL
        except ImportError:self.skipTest("Optional Pillow")
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=pathlib.Path(self.tmp.name).resolve()
        self.source=self.root/"source.png";self.output=self.root/"result.png";self.data=fixture()[0];self.source.write_bytes(self.data)
        self.spec=dict(root=str(self.root),source="source.png",destination="result.png",rectangle=[4,3,30,18],text="Café, acción, ñ",pointsize=22,foreground="#112233",background="#FADDA1",engine_sha256="a"*64,font="/usr/share/fonts/test.ttf",font_sha256="b"*64)
        self.addCleanup(patch.stopall)
        patch.object(m,"dependencies",return_value={"engine":[1],"font":[2]}).start()
        patch.object(m,"render",return_value=tile()).start()
    def test_preview_then_apply_exact(self):
        rev=m.preview(self.spec)
        self.assertFalse(self.output.exists());self.assertEqual(self.source.read_bytes(),self.data)
        result=m.apply(self.spec,rev["approval"],confirm=True)
        self.assertEqual(result["status"],"label_created");self.assertEqual(m.f.sha(self.output.read_bytes()),rev["output_sha256"])
        self.assertEqual(self.source.read_bytes(),self.data)
        with self.assertRaises(FileExistsError):m.apply(self.spec,rev["approval"],confirm=True)
    def test_changed_text_rejected(self):
        rev=m.preview(self.spec);v=dict(self.spec,text="otra")
        with self.assertRaises(ValueError):m.apply(v,rev["approval"],confirm=True)
        self.assertFalse(self.output.exists())
    def test_changed_source_rejected(self):
        rev=m.preview(self.spec);self.source.write_bytes(fixture(c=3)[0])
        with self.assertRaises(ValueError):m.apply(self.spec,rev["approval"],confirm=True)
        self.assertFalse(self.output.exists())
    def test_approval_and_confirmation_required(self):
        rev=m.preview(self.spec)
        with self.assertRaises(ValueError):m.apply(self.spec,rev["approval"])
        with self.assertRaises(ValueError):m.apply(self.spec,"0"*64,confirm=True)
    def test_existing_destination_or_symlink(self):
        self.output.symlink_to(self.source)
        with self.assertRaises(FileExistsError):m.preview(self.spec)
        self.assertEqual(self.source.read_bytes(),self.data)
    def test_unsafe_label_and_font_refused(self):
        for v in (dict(self.spec,text="@file"),dict(self.spec,text="%[fx:1]"),dict(self.spec,text="a\u202eb"),dict(self.spec,font="/etc/passwd"),dict(self.spec,rectangle=[True,0,20,20])):
            with self.subTest(v=v),self.assertRaises(ValueError):m.validate(v)
    def test_only_exact_known_named_color_warning_is_admitted(self):
        step=dict(returncode=0,timeout=False,output_incomplete=False,output="GLIMMER_SANDBOX_OK\nmagick: unable to access configure file `colors.xml' @ warning/configure.c/GetConfigureOptions/722.\n")
        self.assertTrue(m.clean_render(step))
        self.assertFalse(m.clean_render(dict(step,returncode=1)))
        self.assertFalse(m.clean_render(dict(step,output=step["output"]+"other warning\n")))
        self.assertFalse(m.clean_render(dict(step,output_incomplete=True)))
    def test_render_refusal_does_not_write(self):
        m.render.side_effect=ValueError("sandbox unavailable")
        with self.assertRaises(ValueError):m.preview(self.spec)
        self.assertFalse(self.output.exists())
if __name__=="__main__":unittest.main()
