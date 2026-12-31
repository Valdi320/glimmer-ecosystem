import os
import json
import unittest
from types import SimpleNamespace
from glimmer_core.lsp_worker import RPC

def frame(message):
    b=json.dumps(dict(jsonrpc="2.0",**message)).encode()
    return b"Content-Length: "+str(len(b)).encode()+b"\r\n\r\n"+b

class Protocol(unittest.TestCase):
    def make(self,payload):
        rd,wr=os.pipe();os.write(wr,payload);os.close(wr)
        ir,iw=os.pipe()
        reader=os.fdopen(rd,"rb",buffering=0);writer=os.fdopen(iw,"wb",buffering=0);input_reader=os.fdopen(ir,"rb",buffering=0)
        self.addCleanup(reader.close);self.addCleanup(writer.close);self.addCleanup(input_reader.close)
        return RPC(SimpleNamespace(stdout=reader,stdin=writer),seconds=1),input_reader
    def test_fragment_and_notification(self):
        rpc,_=self.make(frame({"method":"textDocument/publishDiagnostics","params":{}})+frame({"id":2,"result":None}))
        self.assertIsNone(rpc.request(2,"textDocument/definition",{}))
    def test_duplicate_header(self):
        rpc,_=self.make(b"Content-Length: 2\r\nContent-Length: 2\r\n\r\n{}")
        with self.assertRaises(ValueError):rpc.recv()
    def test_oversize_and_truncated(self):
        rpc,_=self.make(b"Content-Length: 999999\r\n\r\n")
        with self.assertRaises(ValueError):rpc.recv()
        rpc,_=self.make(b"Content-Length: 35\r\n\r\n{}")
        with self.assertRaises(EOFError):rpc.recv()
    def test_bad_json_fields(self):
        for body in (b'{"jsonrpc":"2.0","id":2,"id":3}',b'{"jsonrpc":"2.0","result":NaN}'):
            rpc,_=self.make(b"Content-Length: "+str(len(body)).encode()+b"\r\n\r\n"+body)
            with self.assertRaises(ValueError):rpc.recv()
    def test_server_edit_request_refused(self):
        rpc,read=self.make(frame({"id":99,"method":"workspace/applyEdit","params":{}})+frame({"id":2,"result":[]}))
        self.assertEqual(rpc.request(2,"textDocument/definition",{}),[])
        data=os.read(read.fileno(),4096)
        self.assertIn(b'"code":-32601',data)
        self.assertNotIn(b'"applied":true',data)
if __name__=="__main__":unittest.main()
