import io,pathlib,tempfile,unittest,zipfile,xml.etree.ElementTree as ET
from glimmer_core import documents_qa as d,document_formats as f
class DocumentsQA(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup);self.root=pathlib.Path(self.temp.name)
    def test_docx_roundtrip(self):
        p=self.root/"doc.docx";req={"title":"Tildes ñ & < >","paragraphs":["Primero.","Segundo."]}
        r=d.generate(req,candidate=str(p),confirm_create=True);obs=d.inspect(str(p),confirm_read=True)
        self.assertEqual(obs["text"],"Tildes ñ & < >\nPrimero.\nSegundo.");self.assertEqual(r["sha256"],obs["sha256"]);self.assertFalse(obs["partial"])
        self.assertEqual(f.docx_bytes(**req),f.docx_bytes(**req))
    def test_xlsx_literals(self):
        p=self.root/"sheet.xlsx";r=d.generate({"rows":[["=1+1",12.5,True,None],["á","text"]]},candidate=str(p),confirm_create=True)
        with zipfile.ZipFile(p) as z:
            xml=z.read("xl/worksheets/sheet1.xml")
            root=ET.fromstring(xml);ns={"m":"http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
            self.assertFalse(root.findall(".//m:f",ns));self.assertEqual(root.find(".//m:c[@r='A1']",ns).get("t"),"inlineStr")
        obs=d.inspect(str(p),confirm_read=True);self.assertIn("A1: =1+1",obs["text"]);self.assertEqual(obs["sha256"],r["sha256"])
    def test_no_overwrite_and_approval(self):
        p=self.root/"old.docx";p.write_bytes(b"old")
        with self.assertRaises((ValueError,OSError)):d.generate({"title":"x","paragraphs":["y"]},candidate=str(p),confirm_create=True)
        self.assertEqual(p.read_bytes(),b"old")
        with self.assertRaises(ValueError):d.inspect(str(p))
        with self.assertRaises(ValueError):d.generate({"title":"x","paragraphs":["y"]},candidate=str(self.root/"x.docx"))
    def test_invalid_unicode_or_big_number(self):
        for req in ({"title":"\ud800","paragraphs":["x"]},{"title":"x","paragraphs":["\x00"]}):
            with self.assertRaises(ValueError):f.docx_bytes(**req)
        with self.assertRaises((ValueError,OverflowError)):f.xlsx_bytes([[10**100]])
        with self.assertRaises(ValueError):f.xlsx_bytes([["x"*2000]*50]*2)
    def test_duplicate_entries(self):
        b=io.BytesIO()
        with zipfile.ZipFile(b,"w") as z:
            z.writestr("word/document.xml","<a/>")
            import warnings
            with warnings.catch_warnings():
                warnings.simplefilter("ignore");z.writestr("word/document.xml","<b/>")
        with self.assertRaises(ValueError):d.office_text(b.getvalue(),".docx")
    def test_xml_entity_refused(self):
        for raw in ('<!DOCTYPE x [<!ENTITY x "x">]><x>&x;</x>'.encode(),'<x>hello</x>'.encode("utf-16")):
            b=io.BytesIO()
            with zipfile.ZipFile(b,"w") as z:z.writestr("word/document.xml",raw)
            with self.assertRaises((ValueError,UnicodeError)):d.office_text(b.getvalue(),".docx")
    def test_read_hardlink_refused(self):
        p=self.root/"a.docx";p.write_bytes(f.docx_bytes("title",["text"]));q=self.root/"b.docx";q.hardlink_to(p)
        with self.assertRaises(ValueError):d.inspect(str(q),confirm_read=True)
    def test_sheet_partial_report(self):
        p=self.root/"long.xlsx";d.generate({"rows":[[i] for i in range(101)]},candidate=str(p),confirm_create=True)
        self.assertTrue(d.inspect(str(p),confirm_read=True)["partial"])
