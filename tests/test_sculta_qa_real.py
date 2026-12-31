"""Opt-in real Sculta critique: contact, gap and intersection."""
import os
import unittest
from glimmer_core import sculta_qa as s
from test_sculta_qa import ORACLE

@unittest.skipUnless(os.environ.get("GLIMMER_SCULTA_REAL")=="1","Explicit installed Sculta opt-in.")
class RealSculta(unittest.TestCase):
    def test_contacts(self):
        opts={"sculta":os.environ["GLIMMER_SCULTA_BINARY"],"confirm_trusted_runtime":True,"oracle":ORACLE}
        for z,expected,rc_expected in ((1.5,"FlushContact",0),(1.51,"Disjoint",3),(.9,"Intersecting",3)):
            source=f"a = box(1,1,1, at=(0,0,.5))\nb = box(1,1,1, at=(0,0,{z}))\n"
            r,rc=s.critique(source,**opts);self.assertEqual(rc,rc_expected,r)
            self.assertEqual(r["observations"]["contacts"][0]["kind"],expected)
            self.assertEqual(r["independent_criteria_passed"],rc_expected==0)
            if expected=="Disjoint":self.assertTrue(r["observations"]["clean"])
if __name__=="__main__":unittest.main()
