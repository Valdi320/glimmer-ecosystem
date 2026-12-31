import os,pathlib,tempfile,unittest
from glimmer_core import documents_qa as d
@unittest.skipUnless(os.environ.get("GLIMMER_DOC_PDF_REAL")=="1","Explicit system Cairo/Pango/Poppler opt-in.")
class RealDocuments(unittest.TestCase):
    def test_actual_pdf(self):
        with tempfile.TemporaryDirectory() as td:
            p=pathlib.Path(td)/"test.pdf";r=d.generate({"title":"Título ñ","paragraphs":["Texto con símbolos & < >.","Segunda línea."]},candidate=str(p),confirm_create=True)
            data=d.inspect(str(p),confirm_read=True)
            self.assertEqual(data["pdf_pages"],1);self.assertFalse(data["partial"])
            self.assertIn("Título ñ",data["text"]);self.assertIn("Texto con símbolos & < >.",data["text"]);self.assertIn("Segunda línea.",data["text"])
            self.assertEqual(data["sha256"],r["sha256"])
