"""Fully fictitious ledger tests: equal payments and replay are different risks."""
import os
import unittest
from glimmer_core import sql_qa as s
SETUP="CREATE TABLE payout(stage INTEGER, contract_id INTEGER, units INTEGER, amount INTEGER); INSERT INTO payout VALUES(0,1,50,4),(0,2,50,7),(0,3,50,7),(1,1,50,4),(1,2,50,7),(1,3,50,7);"
QUERY="SELECT stage, COUNT(*) AS payments, SUM(units) AS units, 100+SUM(amount) AS balance FROM payout GROUP BY stage ORDER BY stage"
EXPECTED={"columns":["stage","payments","units","balance"],"rows":[[0,3,150,118],[1,3,150,118]]}
REPLAY="INSERT INTO payout VALUES(1,3,50,7);"
@unittest.skipUnless(os.environ.get("GLIMMER_SQL_REAL")=="1","Explicit real SQL fixture")
class Ledger(unittest.TestCase):
    def test_correct(self):
        r=s.run({"setup":SETUP,"query":QUERY,"expected":EXPECTED});self.assertEqual(r["status"],"tests_pass",r)
    def test_distinct_undercount(self):
        r=s.run({"setup":SETUP,"query":QUERY.replace("SUM(amount)","SUM(DISTINCT amount)"),"expected":EXPECTED})
        self.assertEqual(r["status"],"oracle_mismatch",r);self.assertEqual(r["actual"]["rows"],[[0,3,150,111],[1,3,150,111]])
    def test_replay_overcount(self):
        r=s.run({"setup":SETUP+REPLAY,"query":QUERY,"expected":EXPECTED})
        self.assertEqual(r["status"],"oracle_mismatch",r);self.assertEqual(r["actual"]["rows"],[[0,3,150,118],[1,4,200,125]])
    def test_contract_counts(self):
        query="SELECT stage,contract_id,COUNT(*) AS n FROM payout GROUP BY stage,contract_id ORDER BY stage,contract_id"
        expected={"columns":["stage","contract_id","n"],"rows":[[i,j,1] for i in (0,1) for j in (1,2,3)]}
        self.assertEqual(s.run({"setup":SETUP,"query":query,"expected":expected})["status"],"tests_pass")
        r=s.run({"setup":SETUP+REPLAY,"query":query,"expected":expected})
        self.assertEqual(r["status"],"oracle_mismatch",r);self.assertEqual(r["actual"]["rows"][-1],[1,3,2])
if __name__=="__main__":unittest.main()
