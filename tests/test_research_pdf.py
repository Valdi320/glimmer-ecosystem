import json,pathlib,tempfile,unittest,hashlib
from glimmer_core import research_pdf as r,fact_audit

A="Cobalto: 2027, registros ficticios aprobados."
B="Cobalto: distancia recorrida 45 km."
C="Ámbar: distancia recorrida 90 km."
def claim(text="Cobalto recorrió 45 km en 2027.",evidence=None,kind="attributed"):
    if evidence is None:evidence=[{"source_id":"D1","window_id":"W1","excerpt":A},{"source_id":"D1","window_id":"W2","excerpt":B}]
    return {"text":text,"kind":kind,"evidence":evidence}
def report(claims):return json.dumps({"claims":claims,"limitations":"Solo respaldo documental seleccionado."})
def audit(verdict="supported",evidence=None):
    if evidence is None:evidence=[{"source_id":"W1","quote":A},{"source_id":"W2","quote":B}]
    return json.dumps({"checks":[{"claim":1,"verdict":verdict,"reason":"Comprobación de fuente.", "evidence":evidence}]})
class Model:
    def __init__(self,*responses):self.responses=iter(responses);self.calls=[]
    def ask(self,messages,effort):
        self.calls.append(messages);return next(self.responses)
class ResearchPDF(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=pathlib.Path(self.temp.name);self.p=self.root/"private-document.pdf";self.q=self.root/"other.pdf"
        self.p.write_bytes(b"%PDF-1.4 fixture A");self.q.write_bytes(b"%PDF-1.4 fixture B")
        self.raw=self.p.read_bytes();self.hash=hashlib.sha256(self.raw).hexdigest()
        self.req={"question":"¿Qué distancia recorrió Cobalto en 2027?","documents":[{"path":str(self.p),"sha256":self.hash,"ranges":[[1,1],[24,25]]}]}
        self.calls=[]
    def reader(self,raw,*,page_start,page_end):
        self.calls.append((raw,page_start,page_end))
        if raw==self.raw:txt=A if page_start==1 else B
        else:txt=C
        return txt,False,25,[page_start,page_end]
    def run_research(self,m,**kw):
        opts={"confirm_read":True,"confirm_local_disclosure":True,"reader":self.reader};opts.update(kw)
        return r.research(m,self.req,**opts)
    def test_selected_noncontiguous_windows_same_document(self):
        m=Model(report([claim()]),audit())
        result,rc=self.run_research(m)
        self.assertEqual(rc,0,result);self.assertEqual(result["status"],"reviewed_selected_pdf_synthesis")
        self.assertTrue(result["numeric_tokens_checked"]);self.assertFalse(result["truth_verified"]);self.assertFalse(result["semantic_support_verified"])
        self.assertEqual(result["claim_review"][0]["source_ids"],["D1"]);self.assertEqual(result["claim_review"][0]["window_ids"],["W1","W2"])
        self.assertEqual(len(m.calls),2);self.assertEqual(len(self.calls),2)
        for call in m.calls:
            self.assertNotIn(str(self.p),str(call));self.assertNotIn(self.p.name,str(call))
        self.assertNotIn(str(self.p),json.dumps(result));self.assertEqual(self.p.read_bytes(),self.raw)
    def test_wrong_source_window_refused(self):
        m=Model(report([claim(evidence=[{"source_id":"D2","window_id":"W2","excerpt":B}])]))
        result,rc=self.run_research(m);self.assertEqual(rc,3,result);self.assertEqual(len(m.calls),1)
    def test_invented_excerpt_or_number_refused(self):
        for c in [claim(text="Cobalto recorrió 90 km en 2027."),claim(evidence=[{"source_id":"D1","window_id":"W2","excerpt":"Cobalto: distancia 45 km."}])]:
            m=Model(report([c]));result,rc=self.run_research(m);self.assertEqual(rc,3,result)
            self.assertEqual(len(m.calls),1);self.assertNotIn("claims",result)
    def test_same_document_contradiction_refused(self):
        m=Model(report([claim(kind="contradiction")]))
        result,rc=self.run_research(m);self.assertEqual(rc,3,result)
    def test_distinct_documents_contradiction_review_needs_real_groups(self):
        self.req["documents"].append({"path":str(self.q),"sha256":hashlib.sha256(self.q.read_bytes()).hexdigest(),"ranges":[[1,1]]})
        c=claim("Comparación 45 y 90 km.",evidence=[{"source_id":"D1","window_id":"W1","excerpt":A},{"source_id":"D1","window_id":"W2","excerpt":B},{"source_id":"D2","window_id":"W3","excerpt":C}],kind="contradiction")
        # Two windows from D1 do not count as two document sources.
        m=Model(report([c]),audit())
        result,rc=self.run_research(m);self.assertEqual(rc,3,result)
        m=Model(report([c]),audit(evidence=[{"source_id":"W2","quote":B},{"source_id":"W3","quote":C}]))
        result,rc=self.run_research(m);self.assertEqual(rc,0,result)
        self.assertEqual(result["claim_review"][0]["source_ids"],["D1","D2"])
    def test_wrong_entity_can_be_rejected_even_with_matching_number(self):
        m=Model(report([claim("Ámbar recorrió 45 km en 2027.")]),audit(verdict="unsupported"))
        result,rc=self.run_research(m);self.assertEqual(rc,3,result);self.assertTrue(result["numeric_tokens_checked"])
        self.assertFalse(result["all_claims_supported_by_review"]);self.assertNotIn("claims",result)
    def test_consent_before_read_and_hash_mismatch(self):
        for kw in ({"confirm_read":False},{"confirm_local_disclosure":False}):
            with self.assertRaises(ValueError):self.run_research(Model(),**kw)
        self.assertFalse(self.calls)
        self.p.write_bytes(b"%PDF-1.4 changed")
        with self.assertRaises(ValueError):self.run_research(Model())
        self.assertFalse(self.calls)
    def test_race_after_first_call_refused(self):
        p=self.p
        class Racing(Model):
            def ask(self,*a,**kw):
                result=super().ask(*a,**kw);p.write_bytes(b"%PDF-1.4 changed");return result
        m=Racing(report([claim()]))
        result,rc=self.run_research(m);self.assertEqual(rc,3,result);self.assertEqual(len(m.calls),1)
    def test_race_after_second_call_refused(self):
        p=self.p
        class Racing(Model):
            def ask(self,*a,**kw):
                result=super().ask(*a,**kw)
                if len(self.calls)==2:p.write_bytes(b"%PDF-1.4 changed")
                return result
        m=Racing(report([claim()]),audit())
        result,rc=self.run_research(m);self.assertEqual(rc,3,result);self.assertNotIn("claims",result)
    def test_clipped_extraction_or_mismatched_page_range(self):
        for bad in [(A,True,25,[1,1]),(A,False,25,[2,2]),("x"*8001,False,25,[1,1])]:
            with self.assertRaises(ValueError):self.run_research(Model(),reader=lambda *a,**kw:bad)
    def test_path_or_duplicate_doc_scope_refused(self):
        self.req["question"]="Read "+str(self.p)
        with self.assertRaises(ValueError):self.run_research(Model())
        self.req["question"]="Question?"
        self.req["documents"].append(dict(self.req["documents"][0]))
        with self.assertRaises(ValueError):self.run_research(Model())
    def test_ranges_are_bounded_and_disjoint(self):
        for ranges in ([[1,10],[11,11]],[[1,2],[2,3]],[[2,1]],[[1,1],[3,3],[5,5],[7,7],[9,9],[11,11],[13,13]]):
            self.req["documents"][0]["ranges"]=ranges
            with self.assertRaises(ValueError):self.run_research(Model())
        self.assertFalse(self.calls)
    def test_normalization_and_control_refused(self):
        self.assertEqual(r.canonical_text(" heading\n \t value "), "heading value")
        with self.assertRaises(ValueError):r.canonical_text("text\x1b hidden")
