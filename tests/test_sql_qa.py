import os
import unittest
from unittest.mock import patch
from glimmer_core import sql_qa as s

SETUP="CREATE TABLE sales(id INTEGER PRIMARY KEY, amount INTEGER); INSERT INTO sales VALUES(1,10),(2,20),(3,NULL);"
def spec(query="SELECT sum(amount) AS total FROM sales",rows=[[30]],columns=["total"],setup=SETUP):
    return {"setup":setup,"query":query,"expected":{"columns":columns,"rows":rows}}

class Validation(unittest.TestCase):
    def test_valid(self):self.assertEqual(s.validate(spec()),spec())
    def test_invalid_queries(self):
        for query in ("", "DELETE FROM sales", "PRAGMA query_only=OFF","ATTACH DATABASE '/tmp/a' AS b"):
            with self.assertRaises(ValueError):s.validate(spec(query))
    def test_shape(self):
        for rows in ([[True]],[[float("nan")]],[[1,2]],[[2**63]],[[{}]],[[1]]*501):
            with self.assertRaises(ValueError):s.validate(spec(rows=rows))
    def test_extra_fields(self):
        with self.assertRaises(ValueError):s.validate(dict(spec(),path="/tmp/other"))
    def test_limits(self):
        for x in (spec(setup="x"*50001),spec(query="SELECT "+"x"*30001),spec(rows=[["x"*4097]])):
            with self.assertRaises(ValueError):s.validate(x)
    @patch.object(s.q,"check_dependencies")
    @patch.object(s.q,"run_isolated")
    def test_no_fallback(self,run,dep):
        run.return_value={"returncode":1,"timeout":False,"output_incomplete":False,"output":"failure"}
        self.assertEqual(s.run(spec())["status"],"sandbox_unavailable");self.assertEqual(run.call_count,1)
    @patch.object(s.q,"check_dependencies")
    @patch.object(s.q,"run_isolated")
    def test_truncated_result(self,run,dep):
        run.side_effect=[{"returncode":0,"timeout":False,"output_incomplete":False,"output":"GLIMMER_SANDBOX_OK"},{"returncode":0,"timeout":False,"output_incomplete":True,"output":'{"columns":["total"],"rows":[[30]]}'}]
        self.assertEqual(s.run(spec())["status"],"query_refused_or_failed")
        self.assertTrue(all(c.kwargs["writable"] is False for c in run.call_args_list))

@unittest.skipUnless(os.environ.get("GLIMMER_SQL_REAL")=="1","Explicit real isolated SQLite QA")
class Real(unittest.TestCase):
    def test_sum(self):self.assertEqual(s.run(spec())["status"],"tests_pass")
    def test_join_index(self):
        r=s.run(spec("SELECT s.id, COALESCE(t.label, 'none') AS label FROM sales s LEFT JOIN tags t ON s.id=t.id ORDER BY s.id",[[1,"one"],[2,"none"],[3,"none"]],["id","label"],setup=SETUP+"CREATE TABLE tags(id INTEGER UNIQUE,label TEXT); INSERT INTO tags VALUES(1,'one'); CREATE INDEX sales_amount ON sales(amount);"))
        self.assertEqual(r["status"],"tests_pass",r)
    def test_count(self):
        self.assertEqual(s.run(spec("SELECT count(*) AS total FROM sales",[[3]]))["status"],"tests_pass")
    def test_cte(self):
        r=s.run(spec("WITH x AS (SELECT id,amount FROM sales WHERE amount>=10) SELECT id,amount FROM x ORDER BY id",[[1,10],[2,20]],["id","amount"]))
        self.assertEqual(r["status"],"tests_pass",r)
    def test_recursive_cte(self):
        r=s.run(spec("WITH RECURSIVE n(i) AS (SELECT 1 UNION ALL SELECT i+1 FROM n WHERE i<3) SELECT i FROM n ORDER BY i",[[1],[2],[3]],["i"],setup=""))
        self.assertEqual(r["status"],"tests_pass",r)
    def test_null(self):
        r=s.run(spec("SELECT amount FROM sales ORDER BY id",[[10],[20],[None]],["amount"]))
        self.assertEqual(r["status"],"tests_pass",r)
    def test_oracle(self):self.assertEqual(s.run(spec(rows=[[31]]))["status"],"oracle_mismatch")
    def test_types(self):self.assertEqual(s.run(spec(rows=[[30.0]]))["status"],"oracle_mismatch")
    def test_bad_sql(self):
        self.assertEqual(s.run(spec("SELECT from"))["status"],"query_refused_or_failed")
    def test_multi(self):
        self.assertEqual(s.run(spec("SELECT amount FROM sales; DELETE FROM sales"))["status"],"query_refused_or_failed")
    def test_cte_write(self):
        self.assertEqual(s.run(spec("WITH x AS (SELECT 1) DELETE FROM sales RETURNING id"))["status"],"query_refused_or_failed")
    def test_unsafe_setup(self):
        for setup in ("ATTACH DATABASE '/tmp/foo' AS other;","PRAGMA query_only=OFF;","CREATE VIRTUAL TABLE x USING fts5(y);","CREATE VIEW x AS SELECT 1;","CREATE TRIGGER x AFTER INSERT ON sales BEGIN SELECT 1; END;"):
            self.assertEqual(s.run(spec(setup=SETUP+setup))["status"],"query_refused_or_failed")
    def test_unsafe_functions(self):
        for query in ("SELECT load_extension('/tmp/x')","SELECT readfile('/etc/passwd')","SELECT * FROM pragma_database_list","SELECT * FROM sqlite_master"):
            self.assertEqual(s.run(spec(query))["status"],"query_refused_or_failed")
    def test_row_limit(self):
        r=s.run(spec("WITH RECURSIVE n(i) AS (SELECT 1 UNION ALL SELECT i+1 FROM n WHERE i<501) SELECT i FROM n"))
        self.assertEqual(r["status"],"query_refused_or_failed")
    def test_result_limit(self):
        r=s.run(spec("SELECT printf('%30000s','x')"))
        self.assertEqual(r["status"],"query_refused_or_failed")

if __name__=="__main__":unittest.main()
