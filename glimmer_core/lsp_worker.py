"""Fixed stdio LSP worker copied into an offline read-only lab."""
import json
import os
import pathlib
import select
import subprocess
import sys
import time

MAX_FRAME=262144
def strict_object(rows):
    obj={}
    for k,v in rows:
        if k in obj:raise ValueError("Duplicate LSP field")
        obj[k]=v
    return obj
def bad_constant(value):
    raise ValueError("Non-finite LSP value")

class RPC:
    def __init__(self, process, seconds=12):
        self.p=process
        self.deadline=time.monotonic()+seconds
        self.buffer=bytearray()
        self.frames=0
    def remaining(self):
        left=self.deadline-time.monotonic()
        if left<=0:raise TimeoutError("LSP deadline")
        return left
    def send(self,message):
        data=json.dumps(dict(jsonrpc="2.0",**message),ensure_ascii=True,separators=(",",":")).encode()
        if len(data)>MAX_FRAME:raise ValueError("Frame too large")
        data=b"Content-Length: "+str(len(data)).encode()+b"\r\n\r\n"+data
        fd=self.p.stdin.fileno()
        while data:
            if not select.select([], [fd], [], self.remaining())[1]:raise TimeoutError("LSP write")
            n=os.write(fd,data[:4096]);data=data[n:]
    def read_more(self):
        fd=self.p.stdout.fileno()
        if not select.select([fd],[],[],self.remaining())[0]:raise TimeoutError("LSP read")
        part=os.read(fd,4096)
        if not part:raise EOFError("LSP closed")
        self.buffer.extend(part)
        if len(self.buffer)>MAX_FRAME+8192:raise ValueError("LSP buffer")
    def recv(self):
        while b"\r\n\r\n" not in self.buffer:
            if len(self.buffer)>8192:raise ValueError("LSP header")
            self.read_more()
        i=self.buffer.index(b"\r\n\r\n")
        if i>8192:raise ValueError("LSP header")
        rows=self.buffer[:i].split(b"\r\n");del self.buffer[:i+4]
        lengths=[r.partition(b":")[2].strip() for r in rows if r.lower().startswith(b"content-length:")]
        if len(lengths)!=1 or not lengths[0].isdigit() or len(lengths[0])>7:raise ValueError("LSP size")
        n=int(lengths[0])
        if n>MAX_FRAME or n<2:raise ValueError("LSP size")
        while len(self.buffer)<n:self.read_more()
        obj=json.loads(bytes(self.buffer[:n]),object_pairs_hook=strict_object,parse_constant=bad_constant);del self.buffer[:n]
        self.frames+=1
        if self.frames>128 or not isinstance(obj,dict) or obj.get("jsonrpc")!="2.0":raise ValueError("LSP frame limit or invalid payload")
        return obj
    def request(self,number,method,params):
        self.send({"id":number,"method":method,"params":params})
        while True:
            data=self.recv()
            if "method" in data and "id" in data:
                # Reject all server-initiated requests; never apply edits, open
                # paths, query host configuration, or run a command.
                self.send({"id":data["id"],"error":{"code":-32601,"message":"Not supported"}})
            elif data.get("id")==number and "method" not in data:
                if "error" in data or "result" not in data:raise ValueError("LSP error")
                return data["result"]
    def notify(self,method,params):
        self.send({"method":method,"params":params})

def main():
    spec=json.loads(pathlib.Path("/work/request.json").read_text())
    path=spec["file"]
    uri="file:///work/"+path
    proc=subprocess.Popen(["/opt/clangd/bin/clangd","--background-index=false","--clang-tidy=false","--log=error","--enable-config=false","-j=1"],
                          stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,bufsize=0)
    try:
        rpc=RPC(proc)
        init=rpc.request(1,"initialize",{"processId":None,"rootUri":"file:///work","capabilities":{"general":{"positionEncodings":["utf-16"]}},"workspaceFolders":[{"uri":"file:///work","name":"lab"}]})
        if not isinstance(init,dict) or init.get("capabilities",{}).get("positionEncoding","utf-16")!="utf-16":raise ValueError("Unsupported position encoding")
        rpc.notify("initialized",{})
        for name in spec["files"]:
            source=pathlib.Path("/work",name).read_text(encoding="utf-8")
            lang="c" if name.endswith(".c") else "cpp"
            rpc.notify("textDocument/didOpen",{"textDocument":{"uri":"file:///work/"+name,"languageId":lang,"version":1,"text":source}})
        ans=rpc.request(2,"textDocument/"+spec["operation"],{"textDocument":{"uri":uri},"position":{"line":spec["line"],"character":spec["character"]}})
        # Return result from the isolated server only; caller validates scope.
        data=json.dumps({"status":"response","result":ans},ensure_ascii=True,separators=(",",":"))
        if len(data)>24000:raise ValueError("Response too large")
        print(data,flush=True)
        try:
            rpc.request(3,"shutdown",None)
            rpc.notify("exit",{})
        except (ValueError,TimeoutError,EOFError,OSError):pass
    except (ValueError,TimeoutError,EOFError,OSError,TypeError,KeyError):
        print('{"status":"unconfirmed"}',flush=True)
    finally:
        if proc.poll() is None:proc.kill()
        proc.wait(timeout=2)

if __name__=="__main__":main()
