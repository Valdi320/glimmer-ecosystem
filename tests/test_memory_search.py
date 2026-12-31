import os
import pathlib
import tempfile
import unittest
from unittest.mock import patch
from glimmer_core.session_store import Store
from glimmer_core import memory_search as m
from glimmer_core.memory_view import history_view
from glimmer_core.session_text import plain

def u(s):return {"role":"user","content":s}
def a(s):return {"role":"assistant","content":s}

class Memory(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.store=Store(pathlib.Path(self.temp.name)/"store")
        self.store.initialize()
    def tearDown(self):
        self.temp.cleanup()
    def new(self,*messages):
        return self.store.create(list(messages))["id"]
    def query(self,q,**kw):
        return m.search(self.store,q,all_sessions=True,**kw)
    def test_empty(self):
        self.assertEqual(self.query("nothing")["hits"],[])
    def test_accent_and_unicode_source(self):
        sid=self.new(u("CAFÉ, caFe\u0301 y Straße"))
        for q in ("cafe","strasse"):
            hit=self.query(q,exact=True)["hits"][0]
            self.assertEqual(hit["ref"],sid+":0")
            source=m.source(self.store,hit["ref"],hit["sha256"])
            self.assertEqual(source["text"],"CAFÉ, caFe\u0301 y Straße")
        self.assertEqual(m.fold("éb CaFe\u0301 Straße")[0],plain("éb CaFe\u0301 Straße"))
    def test_literal_boundaries(self):
        sid=self.new(u("MENTA-7500"),u("MENTA-750"))
        self.assertEqual([x["ref"] for x in self.query("MENTA-750",exact=True)["hits"]],[sid+":1"])
        self.assertEqual([x["ref"] for x in self.query("MENTA-750")["hits"]],[sid+":1"])
    def test_all_words_not_any(self):
        sid=self.new(u("fictional apple"),a("fictional pear"),u("apple and pear"))
        self.assertEqual([x["ref"] for x in self.query("pear apple")["hits"]],[sid+":2"])
        self.assertEqual(self.query("apple pear",exact=True)["hits"],[])
    def test_no_invented_semantic_match(self):
        self.new(u("fictional bicycle"))
        self.assertEqual(self.query("automobile")["hits"],[])
    def test_scope_and_roles(self):
        one=self.new(u("shared term"),a("shared term"))
        two=self.new(u("shared term"))
        self.assertEqual(len(self.query("shared")["hits"]),3)
        self.assertEqual([x["ref"] for x in m.search(self.store,"shared",session=one,role="assistant")["hits"]],[one+":1"])
        self.assertEqual([x["ref"] for x in m.search(self.store,"shared",session=two)["hits"]],[two+":0"])
        for kw in ({},{'session':one,'all_sessions':True}):
            with self.assertRaises(ValueError):m.search(self.store,"shared",**kw)
    def test_limit_no_misleading_empty(self):
        sid=self.new(u("shared"),u("shared"),u("shared"))
        result=self.query("shared",limit=1)
        self.assertEqual(result["matches_in_valid_sessions"],3)
        self.assertTrue(result["limited"])
        self.assertEqual(result["hits"][0]["ref"],sid+":2")
    def test_privacy_and_sticky_assistant(self):
        sid=self.new(u("normal visible"),a("normal assistant"),
                     u("Recuerda la nota ficticia musgo sin memorizarla"),
                     a("musgo repeated"),u("normal later"),a("musgo later"),
                     u("keep this private violet"),a("violet"),u("normal again"))
        for word in ("musgo","violet"):
            self.assertFalse(self.query(word)["hits"])
        self.assertEqual(len(self.query("normal")["hits"]),4)
        # Ordinary get is explicitly full dialogue; memory views must not expose it.
        hidden=self.store.get(sid)["messages"][2]["content"]
        with self.assertRaises(ValueError):m.source(self.store,sid+":2",m.digest(hidden))
        self.assertNotIn("musgo",str(m.topics(self.store,sid)))
    def test_secret_filter(self):
        secret="password"+"="+"FAKEVALUE123"
        sid=self.new(u(secret),a("fictional echo FAKEVALUE123"),u("normal"))
        self.assertFalse(self.query("FAKEVALUE123")["hits"])
        with self.assertRaises(ValueError):self.query(secret)
        with self.assertRaises(ValueError):m.source(self.store,sid+":0",m.digest(secret))
    def test_private_explicit_thread(self):
        self.new(u("save this only in this chat jasper"),a("jasper repeated"),
                 u("Recuerda esto solo en este hilo laton"),a("laton repeated"))
        for q in ("jasper","laton"):self.assertFalse(self.query(q)["hits"])
    def test_corruption_and_no_previous_scan(self):
        sid=self.new(u("old signal"))
        self.store.append(sid,[a("new signal")],1)
        (self.store.path/(sid+".json")).write_bytes(b"bad")
        good=self.new(u("good signal"))
        result=self.query("signal")
        self.assertEqual(result["invalid_sessions"],[sid])
        self.assertFalse(result["complete_scan"])
        self.assertEqual([x["ref"] for x in result["hits"]],[good+":0"])
        with self.assertRaises(ValueError):m.source(self.store,sid+":0",m.digest("old signal"))
    def test_no_symlink_traversal(self):
        src=self.new(u("synthetic"))
        fake="f"*32
        (self.store.path/(fake+".json")).symlink_to(self.store.path/(src+".json"))
        self.assertEqual(self.query("synthetic")["invalid_sessions"],[fake])
    def test_global_limits_and_single_session_fallback(self):
        one=self.new(u("match"))
        self.new(u("match"))
        with patch.object(m,"MAX_SESSIONS",1):
            with self.assertRaises(ValueError):self.query("match")
            self.assertEqual(len(m.search(self.store,"match",session=one)["hits"]),1)
        with patch.object(m,"MAX_BYTES",1):
            with self.assertRaises(ValueError):self.query("match")
        with patch.object(m,"MAX_ENTRIES",1):
            with self.assertRaises(ValueError):self.query("match")
    def test_reference_hash_and_paging(self):
        text="a"*2000+" keyword "+"b"*2000
        sid=self.new(u(text))
        hit=self.query("keyword")["hits"][0]
        self.assertIn("keyword",hit["excerpt"])
        self.assertFalse(hit["complete_message"])
        self.assertEqual(hit["excerpt"],text[hit["excerpt_start"]:hit["excerpt_start"]+len(hit["excerpt"])])
        page=m.source(self.store,hit["ref"],hit["sha256"],start=1998,length=12)
        self.assertEqual(page["text"],text[1998:2010])
        self.assertEqual(page["next"],2010)
        with self.assertRaises(ValueError):m.source(self.store,hit["ref"],"0"*64)
        self.store.append(sid,[a("extra")],1)
        self.assertEqual(m.source(self.store,hit["ref"],hit["sha256"],length=1)["text"],"a")
    def test_distant_words_not_claimed_in_excerpt(self):
        self.new(u("first "+("x "*800)+"second"))
        hit=self.query("first second")["hits"][0]
        self.assertFalse(hit["all_matches_in_excerpt"])
    def test_topics_are_real_user_labels(self):
        sid=self.new(u("fictional apple orchard"),a("answer"),u("apple orchard plans"),u("moon geology"))
        result=m.topics(self.store,sid)["topics"]
        self.assertEqual(result[0]["label"],"fictional apple orchard")
        self.assertEqual(result[0]["user_turns"],[0,2])
        self.assertEqual(result[1]["label"],"moon geology")
        self.assertEqual(result,m.topics(self.store,sid)["topics"])
    def test_bad_queries(self):
        for q in ("", " "*15, "!"*5, "a"*241," ".join(str(x) for x in range(19))):
            with self.assertRaises(ValueError):self.query(q)

if __name__=="__main__":unittest.main()
