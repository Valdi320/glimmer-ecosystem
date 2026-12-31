import json
import unittest
from glimmer_core import local_search as s
from test_local_search import RAW,ENDPOINT

class MultilingualSearch(unittest.TestCase):
    def test_explicit_filters(self):
        calls=[]
        for language in ("es","en","ja","zh-CN","all"):
            r=s.search("DFlash benchmark",ENDPOINT,confirm_public_query=True,language=language,page=2,time_range="day",sender=lambda *a:(calls.append(a),RAW)[1])
            self.assertEqual(r["requested_filters"],{"language":language,"pageno":"2","time_range":"day"})
            self.assertFalse(r["provider_filters_honored_verified"]);self.assertFalse(r["search_completeness_verified"])
        self.assertEqual(len(calls),5)
        self.assertEqual(calls[-1][-1],{"language":"all","pageno":"2","time_range":"day"})
    def test_invalid_filters_precede_network(self):
        def fail(*a):self.fail("Unexpected sender")
        for kwargs in ({"language":"en&engines=private"},{"language":"en_US"},{"language":"EN"},{"language":True},{"page":True},{"page":0},{"page":6},{"time_range":"week"},{"time_range":[]},):
            with self.assertRaises(ValueError):s.search("public",ENDPOINT,confirm_public_query=True,sender=fail,**kwargs)
    def test_default_unchanged(self):
        calls=[]
        r=s.search("public",ENDPOINT,confirm_public_query=True,sender=lambda *a:(calls.append(a),RAW)[1])
        self.assertEqual(calls,[("127.0.0.1",8080,"public")]);self.assertEqual(r["requested_filters"],{})
    def test_visible_cap(self):
        raw=json.dumps({"results":[{"url":"https://example.com/doc"+str(i),"title":"Test"} for i in range(20)],"unresponsive_engines":[["demo","error"]]}).encode()
        r=s.normalize(raw);self.assertEqual(len(r["results"]),12)
        self.assertEqual(r["provider_result_count"],20);self.assertEqual(r["inspected_candidate_count"],12)
        self.assertEqual(r["unexamined_candidate_count"],8);self.assertEqual(r["reported_engine_failure_count"],1)
    def test_no_consent(self):
        with self.assertRaises(ValueError):s.search("public",ENDPOINT,language="es",sender=lambda *a:self.fail("Unexpected sender"))
if __name__=="__main__":unittest.main()
