import copy,json,unittest
from unittest.mock import patch
from glimmer_core import quality_guided as g,quality_dispatch as d

SRC="fn twice(x:u8)->u16 {(x as u16)*2}"
def request():
    return {"tool":"kani","objective":"Implement twice(x:u8)->u16, returning twice x.",
            "oracle":{"proofs":[{"parameters":[{"name":"x","type":"u8"}],"statement":"twice(x)==(x as u16)+(x as u16)"}]}}
class Model:
    def __init__(self,result=None,action=None):
        self.result=result or {"source":SRC};self.action=action;self.calls=[]
    def ask(self,messages,effort):
        self.calls.append(messages)
        if self.action:self.action()
        return json.dumps(self.result)

class Guided(unittest.TestCase):
    def draft(self,q,model):
        p=g.prepare(q);return g.propose(model,q,p["approval"],confirm_local_disclosure=True)
    def test_oracle_not_shared_and_stays_identical(self):
        q=request();before=copy.deepcopy(q);model=Model()
        with patch.object(d.kani_qa,"run") as run:
            r=self.draft(q,model);run.assert_not_called()
        self.assertEqual(q,before);self.assertEqual(r["spec"]["proofs"],q["oracle"]["proofs"])
        payload=json.loads(model.calls[0][1]["content"]);self.assertEqual(set(payload),{"objective","contract"})
        self.assertNotIn("twice(x)==",json.dumps(model.calls))
        self.assertFalse(r["execution_performed"]);self.assertFalse(r["verified"])
    def test_approval_and_disclosure(self):
        q=request();p=g.prepare(q);m=Model()
        with self.assertRaises(ValueError):g.propose(m,q,p["approval"])
        q["objective"]+=" changed"
        with self.assertRaises(ValueError):g.propose(m,q,p["approval"],confirm_local_disclosure=True)
        self.assertEqual(m.calls,[])
    def test_changed_during_model(self):
        q=request();m=Model(action=lambda:q["oracle"]["proofs"][0].update(statement="true"))
        with self.assertRaises(ValueError):self.draft(q,m)
    def test_extras_and_banned_code(self):
        for result in ({"source":SRC,"proofs":[]},{"source":SRC,"runtime":{}},{"source":"#[kani::proof] fn foo(){}"},{"source":"```rust\nfn foo(){}"},{"source":""}):
            with self.subTest(result=result),self.assertRaises(ValueError):self.draft(request(),Model(result))
    def test_invalid_oracles(self):
        for q in (dict(request(),tool="shell"),dict(request(),runtime={}),dict(request(),oracle={"source":SRC,"proofs":[]}),dict(request(),oracle={"proofs":[]}),dict(request(),oracle={"proofs":request()["oracle"]["proofs"],"argv":[]})):
            with self.subTest(q=q),self.assertRaises(ValueError):g.prepare(q)
    def test_proptest_fixed_oracle(self):
        q={"tool":"proptest","objective":"Square the input","oracle":{"expected":"x*x","minimum":-10,"maximum":10,"seed":1}}
        r=self.draft(q,Model({"source":"pub fn evaluate(x:i64)->i64 {x*x}"}))
        self.assertEqual({k:v for k,v in r["spec"].items() if k!="source"},q["oracle"])
    def test_criterion_fixed_oracle_and_baseline(self):
        q={"tool":"criterion","objective":"Double the input efficiently","oracle":{"baseline":"pub fn evaluate(x:i64)->i64 {x+x}","cases":[{"input":3,"expected":6}],"benchmark_input":3}}
        m=Model({"source":"pub fn evaluate(x:i64)->i64 {x*2}"});r=self.draft(q,m)
        self.assertEqual({k:v for k,v in r["spec"].items() if k!="candidate"},q["oracle"])
        self.assertNotIn(q["oracle"]["baseline"],json.dumps(m.calls))
    def test_dispatch_review_still_needed(self):
        r=self.draft(request(),Model())
        q={"tool":r["tool"],"spec":r["spec"],"runtime":{"root":"/tmp/fixture/kani","expected_sha":"0"*64,"rust_toolchain":"/tmp/fixture/rust"}}
        p=d.preview(q)
        self.assertNotEqual(p["approval"],r["proposal_sha256"])
        with patch.object(d.kani_qa,"run") as run:
            with self.assertRaises(ValueError):d.run(q,r["proposal_sha256"],confirm=True)
            run.assert_not_called()
