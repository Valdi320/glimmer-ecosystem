"""Preserve literal memory sizes/rates even when the unit is attached."""
import hashlib
import json
import pathlib
import tempfile
import unittest

from glimmer_core import fact_audit as audit
from glimmer_core import research_evidence as web
from glimmer_core import research_pdf as pdf

A="Equipo A: 32GB de RAM y 16MiB de caché."
B="Equipo B: 64MB de caché y 32Gb/s."
U1="https://example.com/a"
U2="https://example.org/b"

def claim(text, a=A, b=B):
    return {"kind":"attributed","text":text,"evidence":[
        {"source_id":"S1","excerpt":a},{"source_id":"S2","excerpt":b}]}

def review(a=A,b=B):
    return json.dumps({"checks":[{"claim":1,"verdict":"supported","reason":"Comprobación de fuente.",
        "evidence":[{"source_id":"S1","quote":a},{"source_id":"S2","quote":b}]}]})

class Model:
    def __init__(self,*responses):
        self.responses=iter(responses)
        self.calls=[]
    def ask(self,messages,effort):
        self.calls.append(messages)
        return next(self.responses)

def report(c):
    return json.dumps({"claims":[c],"limitations":"Solo fuentes seleccionadas."})

def fetch(url,**kwargs):
    text={U1:A,U2:B}[url]
    return {"status":"public_evidence","url":url,"sha256":hashlib.sha256(text.encode()).hexdigest(),
            "untrusted_text":text,"text_truncated":False}

class LiteralMemoryAmounts(unittest.TestCase):
    def assert_rejected(self, text, a=A,b=B):
        c=claim(text,a,b)
        with self.assertRaises(ValueError):audit.check_numbers([c])
        with self.assertRaises(ValueError):audit.validate_review(review(a,b),[c])

    def assert_accepted(self, text, a=A,b=B):
        c=claim(text,a,b)
        audit.check_numbers([c])
        self.assertEqual(audit.validate_review(review(a,b),[c])[0]["verdict"],"supported")

    def test_compact_wrong_amount(self):
        self.assert_rejected("Equipo A: 128GB de RAM.")

    def test_recombined_amount_and_unit(self):
        self.assert_rejected("Equipo A: 64GB de RAM.")

    def test_same_amount_different_unit(self):
        for text in ("32MB", "32GiB", "32Gb", "32GB/s", "32TB"):
            with self.subTest(text=text):
                self.assert_rejected(text)

    def test_wrong_rate_versus_capacity(self):
        self.assert_rejected("Equipo B: 32Gb.",A,B)

    def test_spaces_exact_units(self):
        for text in ("32GB", "32 GB", "32\u00a0GB", "32\u202fGB", "64 MB", "16 MiB", "32 Gb/s"):
            with self.subTest(text=text):
                self.assert_accepted(text)

    def test_decimal_and_grouped_spacing(self):
        for compact,spaced,wrong in [("0.5GiB","0.5 GiB","0.7GiB"),("1,200MB","1,200 MB","1,201MB")]:
            with self.subTest(compact=compact):
                self.assert_accepted(compact,spaced,B)
                self.assert_accepted(spaced,compact,B)
                self.assert_rejected(wrong,compact,B)

    def test_no_conversion_or_case_equivalence(self):
        self.assert_rejected("1GiB","1024MiB",B)
        self.assert_rejected("32GB","32Gb",B)

    def test_review_quotes_must_include_literal_amount_unit(self):
        a="Equipo A: 32GB de RAM. Otros valores: 32 y GB."
        c=claim("Equipo A: 32 GB de RAM.",a,B)
        audit.check_numbers([c])
        with self.assertRaises(ValueError):
            audit.validate_review(review("Otros valores: 32 y GB.",B),[c])
        self.assertEqual(audit.validate_review(review("Equipo A: 32GB de RAM.",B),[c])[0]["verdict"],"supported")

    def test_no_partial_decimal_and_no_identifier(self):
        self.assertEqual(audit.numbers("0.5GiB"), {"0.5","0.5GiB"})
        self.assertNotIn("2GB",audit.numbers("v1.2GB"))
        self.assertNotIn("1GB",audit.numbers("S1GB"))
        self.assertNotIn("32GB",audit.numbers("32GB/s"))

    def test_web_research_rejects_recombined_size(self):
        m=Model(report(claim("Equipo A: 64GB de RAM.")),review())
        result,rc=web.research(m,{"question":"¿Cuánta RAM?","urls":[U1,U2]},
            confirm_public_fetch=True,confirm_local_disclosure=True,fetcher=fetch,review_claims=True)
        self.assertEqual(rc,3,result)
        self.assertEqual(len(m.calls),1)
        self.assertNotIn("claims",result)

    def test_web_research_accepts_size_spacing(self):
        m=Model(report(claim("Equipo A: 32 GB de RAM.")),review())
        result,rc=web.research(m,{"question":"¿Cuánta RAM?","urls":[U1,U2]},
            confirm_public_fetch=True,confirm_local_disclosure=True,fetcher=fetch,review_claims=True)
        self.assertEqual(rc,0,result)
        self.assertEqual(len(m.calls),2)
        self.assertFalse(result["truth_verified"])

    def test_pdf_research_rejects_recombined_size(self):
        with tempfile.TemporaryDirectory() as d:
            p=pathlib.Path(d)/"fixture.pdf"
            raw=b"%PDF-1.4 fixture"
            p.write_bytes(raw)
            req={"question":"¿Cuánta RAM?","documents":[{"path":str(p),
                "sha256":hashlib.sha256(raw).hexdigest(),"ranges":[[1,1],[2,2]]}]}
            def reader(raw,*,page_start,page_end):
                return A if page_start==1 else B,False,2,[page_start,page_end]
            c={"kind":"attributed","text":"Equipo A: 64GB de RAM.","evidence":[
                {"source_id":"D1","window_id":"W1","excerpt":A},
                {"source_id":"D1","window_id":"W2","excerpt":B}]}
            favorable=json.dumps({"checks":[{"claim":1,"verdict":"supported",
                "reason":"Comprobación de fuente.","evidence":[
                    {"source_id":"W1","quote":A},{"source_id":"W2","quote":B}]}]})
            m=Model(report(c),favorable)
            result,rc=pdf.research(m,req,confirm_read=True,confirm_local_disclosure=True,reader=reader)
            self.assertEqual(rc,3,result)
            self.assertEqual(len(m.calls),1)
            self.assertNotIn("claims",result)
            self.assertEqual(p.read_bytes(),raw)

if __name__=="__main__":
    unittest.main()
