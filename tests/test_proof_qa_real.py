import os,unittest
from glimmer_core import proof_qa as p
REQ={"source":"print(int(input())*2)","mutant":"print(int(input())*3)","contract":{"language":"python","cases":[{"stdin":"3\n","expected_stdout":"6\n"},{"stdin":"5\n","expected_stdout":"10\n"}]}}
@unittest.skipUnless(os.environ.get("GLIMMER_PROOF_QA_REAL")=="1","Explicit trusted solver opt-in.")
class RealProofQA(unittest.TestCase):
    def run_req(self,req,**opts):
        opts={"solver":os.environ["GLIMMER_PROOF_SOLVER"],**opts}
        b=p.binding(req,**opts)
        return p.verify(req,expected_binding=b["binding_sha256"],confirm=True,**opts)
    def test_good_and_mutant_controls(self):
        r,rc=self.run_req(REQ);self.assertEqual(rc,0,r)
        self.assertTrue(r["admitted"]);self.assertEqual(r["observations"]["mutant"]["mismatches"],2)
        r,rc=self.run_req(REQ|{"mutant":"n=int(input()); print(n+n)"})
        self.assertEqual(rc,3,r);self.assertEqual(r["states"]["negative"],2)
        r,rc=self.run_req(REQ|{"mutant":"def invalid("})
        self.assertEqual(rc,3,r);self.assertFalse(r["observations"]["mutant"]["complete"])
    def test_rust(self):
        source='use std::io;fn main(){let mut x=String::new();io::stdin().read_line(&mut x).unwrap();let n:i32=x.trim().parse().unwrap();println!("{}",n*2);}'
        req={"source":source,"mutant":source.replace("n*2","n*3"),"contract":REQ["contract"]|{"language":"rust"}}
        r,rc=self.run_req(req,rust_toolchain=os.environ["GLIMMER_QA_RUST_TOOLCHAIN"]);self.assertEqual(rc,0,r)
        self.assertEqual(r["observations"]["mutant"]["mismatches"],2)
