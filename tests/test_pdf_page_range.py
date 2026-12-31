import os,pathlib,tempfile,unittest,subprocess,sys,json
from unittest.mock import patch
from glimmer_core import documents_qa as d

def minimal_pdf(n):
    # Synthetic text-only pages with independently recognizable labels.
    objects=[b"<< /Type /Catalog /Pages 2 0 R >>",b"",b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
    kids=[]
    for i in range(1,n+1):
        p=len(objects)+1;c=p+1;kids.append(f"{p} 0 R")
        stream=f"BT /F1 14 Tf 50 750 Td (FIXTURE_PAGE_{i:02d}) Tj ET\n".encode()
        objects.append(f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /Font << /F1 3 0 R >> >> /Contents {c} 0 R >>".encode())
        objects.append(f"<< /Length {len(stream)} >>\nstream\n".encode()+stream+b"endstream")
    objects[1]=f"<< /Type /Pages /Count {n} /Kids [{' '.join(kids)}] >>".encode()
    data=bytearray(b"%PDF-1.4\n");offsets=[]
    for i,obj in enumerate(objects,1):
        offsets.append(len(data));data.extend(f"{i} 0 obj\n".encode()+obj+b"\nendobj\n")
    xref=len(data);data.extend(f"xref\n0 {len(objects)+1}\n0000000000 65535 f \n".encode())
    for p in offsets:data.extend(f"{p:010d} 00000 n \n".encode())
    data.extend(f"trailer\n<< /Size {len(objects)+1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode())
    return bytes(data)

class PageRange(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup);self.root=pathlib.Path(self.temp.name)
        for t in ("pdfinfo","pdftotext"):(self.root/t).touch()
        self.patches=[patch.object(d.code_qa,"SYSTEM",self.root),patch.object(d.code_qa,"check_dependencies")]
        for p in self.patches:p.start();self.addCleanup(p.stop)
        self.calls=[]
    def runner(self,w,argv,**kw):
        self.calls.append(argv)
        outputs=["GLIMMER_SANDBOX_OK","Pages: 12\n","TEXTO SELECCIONADO"]
        return {"returncode":0,"timeout":False,"output_incomplete":False,"output":outputs[len(self.calls)-1]}
    def test_explicit_bounds_in_fixed_argv(self):
        text,clipped,pages,bounds=d.pdf_extract(minimal_pdf(12),self.runner,page_start=11,page_end=12)
        self.assertEqual(self.calls[-1],["/usr/bin/pdftotext","-f","11","-l","12","-layout","/work/document.pdf","-"])
        self.assertEqual((text,clipped,pages,bounds),("TEXTO SELECCIONADO",False,12,[11,12]))
    def test_default_still_first_ten(self):
        d.pdf_text(minimal_pdf(12),self.runner)
        self.assertEqual(self.calls[-1][1:5],["-f","1","-l","10"])
    def test_invalid_ranges_refused_before_sandbox(self):
        for a,b in [(None,2),(1,None),(0,1),(3,2),(1,11),(True,2),(100001,100001)]:
            with self.assertRaises(ValueError):d.pdf_extract(minimal_pdf(12),self.runner,page_start=a,page_end=b)
        self.assertFalse(self.calls)
    def test_out_of_document_refused_after_page_count(self):
        with self.assertRaises(ValueError):d.pdf_extract(minimal_pdf(12),self.runner,page_start=12,page_end=13)
        self.assertEqual(len(self.calls),2)
    def test_inspect_partial_and_range_complete_are_distinct(self):
        p=self.root/"file.pdf";p.write_bytes(minimal_pdf(12))
        with patch.object(d,"pdf_extract",return_value=("text",False,12,[11,12])):
            r=d.inspect(str(p),confirm_read=True,page_start=11,page_end=12)
        self.assertTrue(r["partial"]);self.assertTrue(r["selected_range_complete"]);self.assertEqual(r["pdf_range"],[11,12])
        with patch.object(d,"pdf_extract",return_value=("text",True,12,[11,12])):
            self.assertFalse(d.inspect(str(p),confirm_read=True,page_start=11,page_end=12)["selected_range_complete"])
    def test_office_and_create_refuse_page_options(self):
        p=self.root/"file.docx";p.write_bytes(b"fixture")
        with self.assertRaises(ValueError):d.inspect(str(p),confirm_read=True,page_start=1,page_end=1)
        r=subprocess.run([sys.executable,"-B","-m","glimmer_core","documents","create","--path",str(self.root/"x.docx"),"--confirm-create","--page-start","1","--page-end","1"],input=b'{"title":"x","paragraphs":["y"]}',capture_output=True,timeout=5)
        self.assertNotEqual(r.returncode,0);self.assertFalse((self.root/"x.docx").exists())
    def test_explicit_read_consent(self):
        with self.assertRaises(ValueError):d.inspect(str(self.root/"none.pdf"),page_start=1,page_end=1)

@unittest.skipUnless(os.environ.get("GLIMMER_DOC_PDF_REAL")=="1","Explicit trusted Poppler isolated opt-in.")
class RealPageRange(unittest.TestCase):
    def test_real_pdf_last_two_and_legacy_first_ten(self):
        with tempfile.TemporaryDirectory() as td:
            p=pathlib.Path(td)/"test.pdf";p.write_bytes(minimal_pdf(12))
            before=p.read_bytes()
            r=d.inspect(str(p),confirm_read=True)
            self.assertTrue(r["partial"]);self.assertIn("FIXTURE_PAGE_10",r["text"]);self.assertNotIn("FIXTURE_PAGE_12",r["text"])
            result=d.inspect(str(p),confirm_read=True,page_start=11,page_end=12)
            self.assertTrue(result["partial"]);self.assertTrue(result["selected_range_complete"])
            self.assertEqual(result["pdf_range"],[11,12]);self.assertEqual(result["pdf_pages"],12)
            self.assertIn("FIXTURE_PAGE_11",result["text"]);self.assertIn("FIXTURE_PAGE_12",result["text"])
            self.assertNotIn("FIXTURE_PAGE_10",result["text"]);self.assertEqual(p.read_bytes(),before)
            with self.assertRaises(ValueError):d.inspect(str(p),confirm_read=True,page_start=12,page_end=13)
