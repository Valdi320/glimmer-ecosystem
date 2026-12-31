import hashlib
import pathlib
import tempfile
import unittest
from unittest.mock import patch
from glimmer_core import web_evidence as w
URL="https://example.com/doc"
IP=w.public_ip("93.184.216.34")
def response(text=b"plain text",mime="text/plain",status="200",remote=str(IP),headers=b"Content-Type: text/plain\r\n"):
    return w.parse_response(URL,IP,(status+"\n"+mime+"\n"+remote+"\n").encode(),headers,text)
class Validation(unittest.TestCase):
    def test_explicit_url(self):
        self.assertEqual(w.validate_url("https://example.com:443/doc"),(URL,"example.com"))
    def test_unsafe_urls(self):
        for url in ("http://example.com","file:///etc/passwd","https://localhost","https://127.0.0.1","https://169.254.169.254","https://user:pass@example.com","https://example.com:444/","https://example.com/?token=x","https://example.com/#fragment","https://a.internal/x","https://example.com\\@a.com","https://example.com/%00","https://example.com/%xx"):
            with self.subTest(url=url),self.assertRaises(ValueError):w.validate_url(url)
    def test_dns_blocks_mixed(self):
        for ip in ("127.0.0.1","10.0.0.1","172.16.0.1","192.168.1.1","169.254.169.254","100.64.0.1","224.0.0.1","0.0.0.0","::1","fc00::1","fe80::1","fec0::1","::ffff:127.0.0.1","64:ff9b::7f00:1","64:ff9b:1::1"):
            with self.subTest(ip=ip),self.assertRaises(ValueError):w.select_ip(["93.184.216.34",ip])
    def test_dedup_and_pin(self):
        self.assertEqual(str(w.select_ip(["8.8.8.8","1.1.1.1","1.1.1.1"])),"1.1.1.1")
        with tempfile.TemporaryDirectory() as d:
            args=w.curl_args(URL,"example.com",IP,pathlib.Path(d))
            for flag in ("--disable","--noproxy","--resolve","--max-filesize","--max-redirs"):
                self.assertIn(flag,args)
            self.assertIn("example.com:443:93.184.216.34",args)
            self.assertNotIn("--location",args)
    def test_hash_and_status(self):
        raw=b"hello";r=response(raw);self.assertEqual(r["sha256"],hashlib.sha256(raw).hexdigest())
        self.assertFalse(r["instructions_authorized"]);self.assertFalse(r["truth_verified"])
    def test_html_script_stripped(self):
        r=response(b"<html><head><title>hidden</title></head><body><p>Visible</p><script>do not follow</script><style>hidden</style><div>More</div></body></html>","text/html")
        self.assertIn("Visible",r["untrusted_text"]);self.assertIn("More",r["untrusted_text"])
        self.assertNotIn("hidden",r["untrusted_text"]);self.assertNotIn("do not follow",r["untrusted_text"])
    def test_redirect_mismatch_media(self):
        for kwargs in ({"status":"302"},{"remote":"1.1.1.1"},{"mime":"application/octet-stream"},{"headers":b"Content-Encoding: gzip\r\n"},{"text":b"x"*(w.MAX_BYTES+1)}):
            with self.subTest(kwargs=list(kwargs)),self.assertRaises(ValueError):response(**kwargs)
    def test_truncation(self):
        r=response(b"a"*(w.MAX_TEXT+1));self.assertTrue(r["text_truncated"]);self.assertEqual(len(r["untrusted_text"]),w.MAX_TEXT)
    def test_explicit_consent(self):
        with patch.object(w,"resolve") as resolver:
            with self.assertRaises(ValueError):w.fetch(URL)
            resolver.assert_not_called()
    def test_no_fetch_if_dns_refused(self):
        with patch.object(w,"resolve",side_effect=ValueError("private")),patch.object(w,"curl_args") as call:
            with self.assertRaises(ValueError):w.fetch(URL,confirm_public_fetch=True)
            call.assert_not_called()
if __name__=="__main__":unittest.main()
