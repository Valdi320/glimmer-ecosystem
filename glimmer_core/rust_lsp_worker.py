"""Fixed worker copied into an offline read-only Rust source laboratory."""
import json
import pathlib
import subprocess
import sys
import tempfile
import time
sys.path.insert(0,"/work")
from lsp_worker import RPC

CONFIG={"cargo":{"offline":True,"buildScripts":{"enable":False},"autoreload":False},
        "procMacro":{"enable":False},"checkOnSave":False,"cachePriming":{"enable":False,"numThreads":1},
        "numThreads":1,"diagnostics":{"enable":False}}

def main():
    spec=json.loads(pathlib.Path("/work/request.json").read_text())
    with tempfile.TemporaryFile() as logs:
        p=subprocess.Popen(["/opt/rust-analyzer"],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=logs,bufsize=0)
        answer=None
        try:
            rpc=RPC(p,seconds=16)
            init=rpc.request(1,"initialize",{"processId":None,"rootUri":"file:///work",
                "capabilities":{"general":{"positionEncodings":["utf-16"]}},
                "workspaceFolders":[{"uri":"file:///work","name":"lab"}],"initializationOptions":CONFIG})
            if not isinstance(init,dict) or init.get("capabilities",{}).get("positionEncoding","utf-16")!="utf-16":
                raise ValueError("Unsupported position encoding.")
            rpc.notify("initialized",{})
            for name in spec["files"]:
                text=pathlib.Path("/work",name).read_text(encoding="utf-8")
                rpc.notify("textDocument/didOpen",{"textDocument":{"uri":"file:///work/"+name,"languageId":"rust","version":1,"text":text}})
            # Rust Analyzer loads the explicit crate graph asynchronously. Retry
            # only this read-only request, with a fixed global RPC deadline.
            time.sleep(2)
            result=None
            for i in range(5):
                result=rpc.request(2+i,"textDocument/"+spec["operation"],{"textDocument":{"uri":"file:///work/"+spec["file"]},
                      "position":{"line":spec["line"],"character":spec["character"]}})
                if result:break
                if i<4:time.sleep(1)
            answer={"status":"response","result":result}
            rpc.request(20,"shutdown",None)
            rpc.notify("exit",{})
        except (ValueError,RuntimeError,TimeoutError,EOFError,OSError,TypeError,KeyError):
            answer=None
        finally:
            if p.poll() is None:p.kill()
            p.wait(timeout=2)
        logs.seek(0)
        data=logs.read(32769)
        if len(data)>32768 or b"failed to get rustc cfgs" in data or b"panicked" in data or b"ERROR" in data:
            answer=None
        encoded=json.dumps(answer or {"status":"unconfirmed"},ensure_ascii=True,separators=(",",":"))
        print(encoded if len(encoded)<=24000 else '{"status":"unconfirmed"}',flush=True)

if __name__=="__main__":main()
