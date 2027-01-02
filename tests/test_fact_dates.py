"""Literal dates in reviewed web/PDF source synthesis."""
import hashlib
import json
import pathlib
import tempfile
import unittest

from glimmer_core import fact_audit as audit
from glimmer_core import research_evidence as web
from glimmer_core import research_pdf as pdf

A="Aviso A: apertura 2027-02-14."
B="Aviso B: apertura 2026-03-15."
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

class LiteralDates(unittest.TestCase):
    def test_iso_cross_source(self):
        for text in ("Apertura 2027-03-15.","Apertura 2026-02-14."):
            with self.subTest(text=text):
                c=claim(text)
                with self.assertRaises(ValueError):audit.check_numbers([c])
                with self.assertRaises(ValueError):audit.validate_review(review(),[c])

    def test_both_original_dates(self):
        c=claim("Apertura 2027-02-14 y 2026-03-15.")
        audit.check_numbers([c])
        self.assertEqual(audit.validate_review(review(),[c])[0]["verdict"],"supported")

    def test_slash_mixed(self):
        a,b="Aviso 14/2/2027.","Aviso 15/3/2026."
        c=claim("Apertura 15/3/2027.",a,b)
        with self.assertRaises(ValueError):audit.check_numbers([c])
        with self.assertRaises(ValueError):audit.validate_review(review(a,b),[c])
        c=claim("Aperturas 14/2/2027 y 15/3/2026.",a,b)
        audit.check_numbers([c])
        self.assertEqual(audit.validate_review(review(a,b),[c])[0]["verdict"],"supported")

    def test_exact_quote_not_numbers_only(self):
        a="Apertura 2027-03-15. Otras cifras: 2027, 03 y 15."
        c=claim("Apertura 2027-03-15.",a,B)
        audit.check_numbers([c])
        with self.assertRaises(ValueError):
            audit.validate_review(review("Otras cifras: 2027, 03 y 15.",B),[c])
        self.assertEqual(audit.validate_review(review("Apertura 2027-03-15.",B),[c])[0]["verdict"],"supported")

    def test_exact_iso_date_in_timestamp(self):
        c=claim("Apertura 2027-02-14.","Apertura 2027-02-14T09:00:00Z.",B)
        audit.check_numbers([c])
        self.assertEqual(audit.validate_review(review("Apertura 2027-02-14T09:00:00Z.",B),[c])[0]["verdict"],"supported")

    def test_web_research_rejects_recombined_date(self):
        m=Model(report(claim("Apertura 2027-03-15.")),review())
        result,rc=web.research(m,{"question":"¿Cuándo abre?","urls":[U1,U2]},
            confirm_public_fetch=True,confirm_local_disclosure=True,fetcher=fetch,review_claims=True)
        self.assertEqual(rc,3,result)
        self.assertEqual(len(m.calls),1)
        self.assertNotIn("claims",result)

    def test_web_research_accepts_literal_dates(self):
        m=Model(report(claim("Aperturas 2027-02-14 y 2026-03-15.")),review())
        result,rc=web.research(m,{"question":"¿Cuándo abre?","urls":[U1,U2]},
            confirm_public_fetch=True,confirm_local_disclosure=True,fetcher=fetch,review_claims=True)
        self.assertEqual(rc,0,result)
        self.assertEqual(len(m.calls),2)
        self.assertFalse(result["truth_verified"])

    def test_pdf_research_rejects_recombined_date(self):
        with tempfile.TemporaryDirectory() as d:
            p=pathlib.Path(d)/"fixture.pdf"
            raw=b"%PDF-1.4 fixture"
            p.write_bytes(raw)
            req={"question":"¿Cuándo abre?","documents":[{"path":str(p),
                "sha256":hashlib.sha256(raw).hexdigest(),"ranges":[[1,1],[2,2]]}]}
            def reader(raw,*,page_start,page_end):
                return A if page_start==1 else B,False,2,[page_start,page_end]
            c={"kind":"attributed","text":"Apertura 2027-03-15.","evidence":[
                {"source_id":"D1","window_id":"W1","excerpt":A},
                {"source_id":"D1","window_id":"W2","excerpt":B}]}
            m=Model(report(c))
            result,rc=pdf.research(m,req,confirm_read=True,confirm_local_disclosure=True,reader=reader)
            self.assertEqual(rc,3,result)
            self.assertEqual(len(m.calls),1)
            self.assertNotIn("claims",result)
            self.assertEqual(p.read_bytes(),raw)

if __name__=="__main__":
    unittest.main()
