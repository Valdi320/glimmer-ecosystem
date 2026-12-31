"""Generate basic editable documents and inspect bounded existing documents."""
import argparse,hashlib,io,json,os,pathlib,re,sys,tempfile,zipfile,zlib,xml.etree.ElementTree as ET
from . import document_formats as formats,secure_files,session_transfer,project_capabilities as caps,model_profiles,code_qa

MAX_DOC=4*1024*1024
MAX_INPUT=8*1024*1024
SUFFIXES=(".docx",".xlsx",".pdf")
def path_of(value):
    if not isinstance(value,str) or not 1<=len(value)<=4096:raise ValueError("Explicit local document path required.")
    p=pathlib.Path(value)
    if not p.is_absolute() or str(p)!=value or p.suffix.lower() not in SUFFIXES or not caps.safe_name(p.name):raise ValueError("Explicit absolute safe document target required.")
    return p

def raw_of(value):
    p=path_of(value)
    with secure_files.directory_fd(p.parent) as fd:
        raw,st=secure_files.read_at(fd,p.name,MAX_INPUT,with_stat=True)
        if st.st_nlink!=1:raise ValueError("Hardlinked input refused.")
    return raw

def office_text(raw,extension):
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        entries=z.infolist()
        if len(entries)>512 or len(set(i.filename for i in entries))!=len(entries) or sum(i.file_size for i in entries)>16*1024*1024:raise ValueError("Oversized or ambiguous office archive.")
        for i in entries:
            if i.flag_bits&1 or i.file_size>8*1024*1024:raise ValueError("Encrypted or oversized office entry.")
        text=formats._office_text(z,extension)
    if not text.strip():raise ValueError("No readable office text.")
    capped=len(text)>formats.EXTRACT_LIMIT
    if text.startswith("[EXTRACCIÓN INCOMPLETA."):capped=True
    return text[:formats.EXTRACT_LIMIT],capped

def pdf_create(value,runner=code_qa.run_isolated):
    # Pango can start threads. Keep the parent process and other workers clean.
    encoded=json.dumps(value,ensure_ascii=True,separators=(",",":")).encode()
    if len(encoded)>1_000_000:raise ValueError("PDF request exceeds bound.")
    trusted=pathlib.Path(formats.__file__).read_bytes()
    if len(trusted)>100000:raise ValueError("Document format source exceeds bound.")
    code_qa.check_dependencies()
    with tempfile.TemporaryDirectory(prefix="glimmer-doc-generate-") as directory:
        w=pathlib.Path(directory)
        for name,raw in (("formats.py",trusted),("request.json",encoded)):
            p=w/name;p.write_bytes(raw);p.chmod(0o600)
        pre=runner(w,["/usr/bin/python3","-I","-B","-c",code_qa.PREFLIGHT,os.readlink("/proc/self/ns/net"),os.readlink("/proc/self/ns/pid")],timeout=5,system_fonts=True,label="pdf-create-preflight")
        if pre["returncode"] or pre["timeout"] or pre["output_incomplete"] or pre["output"].strip()!="GLIMMER_SANDBOX_OK":raise ValueError("PDF generation sandbox unavailable.")
        program="import json,pathlib,runpy; f=runpy.run_path('/work/formats.py'); req=json.loads(pathlib.Path('/work/request.json').read_text()); pathlib.Path('/work/out.pdf').write_bytes(f['pdf_bytes'](**req))"
        r=runner(w,["/usr/bin/python3","-I","-B","-c",program],timeout=20,writable=True,system_fonts=True,label="pdf-create")
        if r["returncode"] or r["timeout"] or r["output_incomplete"]:raise ValueError("PDF generation refused or incomplete.")
        with secure_files.directory_fd(w) as fd:
            raw,st=secure_files.read_at(fd,"out.pdf",MAX_DOC,with_stat=True)
            if st.st_nlink!=1 or secure_files.read_at(fd,"formats.py",100000)!=trusted or secure_files.read_at(fd,"request.json",1_000_000)!=encoded:raise ValueError("PDF temporary data changed.")
        return raw

def page_range(start,end):
    if start is None and end is None:return None
    if type(start) is not int or type(end) is not int or not 1<=start<=end<=100000 or end-start>=10:
        raise ValueError("Select both PDF page bounds, one to ten pages.")
    return [start,end]

def pdf_extract(raw,runner=code_qa.run_isolated,*,page_start=None,page_end=None):
    selected=page_range(page_start,page_end)
    if not isinstance(raw,bytes) or len(raw)>MAX_INPUT or not raw.startswith(b"%PDF-"):raise ValueError("Invalid or oversized PDF.")
    if not (code_qa.SYSTEM/"pdftotext").is_file() or not (code_qa.SYSTEM/"pdfinfo").is_file():raise RuntimeError("Install trusted system Poppler separately.")
    code_qa.check_dependencies()
    with tempfile.TemporaryDirectory(prefix="glimmer-doc-pdf-") as directory:
        w=pathlib.Path(directory);p=w/"document.pdf";p.write_bytes(raw);p.chmod(0o600)
        pre=runner(w,["/usr/bin/python3","-I","-B","-c",code_qa.PREFLIGHT,os.readlink("/proc/self/ns/net"),os.readlink("/proc/self/ns/pid")],timeout=5,label="pdf-preflight")
        if pre["returncode"] or pre["timeout"] or pre["output_incomplete"] or pre["output"].strip()!="GLIMMER_SANDBOX_OK":raise ValueError("PDF sandbox unavailable.")
        info=runner(w,["/usr/bin/pdfinfo","/work/document.pdf"],timeout=8,label="pdfinfo")
        if info["returncode"] or info["timeout"] or info["output_incomplete"]:raise ValueError("PDF metadata incomplete.")
        match=re.search(r"^Pages:\s*(\d+)\s*$",info["output"],re.M)
        if not match or int(match.group(1))<1:raise ValueError("PDF page count unavailable.")
        pages=int(match.group(1))
        bounds=selected if selected is not None else [1,min(10,pages)]
        if bounds[1]>pages:raise ValueError("Requested range exceeds PDF page count.")
        r=runner(w,["/usr/bin/pdftotext","-f",str(bounds[0]),"-l",str(bounds[1]),"-layout","/work/document.pdf","-"],timeout=12,label="pdf-text")
        if r["returncode"] or r["timeout"] or not r["output"].strip():raise ValueError("PDF text unavailable or incomplete.")
        with secure_files.directory_fd(w) as fd:
            if secure_files.read_at(fd,p.name,MAX_INPUT)!=raw:raise ValueError("PDF input changed.")
        return r["output"],bool(r["output_incomplete"]),pages,bounds

def pdf_text(raw,runner=code_qa.run_isolated):
    text,clipped,pages,bounds=pdf_extract(raw,runner)
    return text,bool(clipped or bounds!=[1,pages]),pages

def inspect(value,*,confirm_read=False,page_start=None,page_end=None):
    if confirm_read is not True:raise ValueError("Explicit local file read required.")
    p=path_of(value);suffix=p.suffix.lower();selected=page_range(page_start,page_end)
    if selected is not None and suffix!=".pdf":raise ValueError("Page selection is only valid for PDF reads.")
    raw=raw_of(value);d=hashlib.sha256(raw).hexdigest();extra={}
    if suffix==".pdf":
        if selected is None:text,partial,pages=pdf_text(raw)
        else:
            text,clipped,pages,bounds=pdf_extract(raw,page_start=page_start,page_end=page_end)
            partial=bool(clipped or bounds!=[1,pages])
            extra={"pdf_range":bounds,"selected_range_complete":not clipped}
    else:text,partial=office_text(raw,suffix);pages=None
    if hashlib.sha256(raw_of(value)).hexdigest()!=d:raise ValueError("Document changed during extraction.")
    return {"format":suffix[1:],"sha256":d,"text":text,"partial":partial,"pdf_pages":pages,"formulas_evaluated":False,"untrusted_content":True,**extra}

def generate(value,*,candidate,confirm_create=False):
    if confirm_create is not True:raise ValueError("Explicit new document creation required.")
    p=path_of(candidate);suffix=p.suffix.lower()
    with secure_files.directory_fd(p.parent) as parent:
        identity=session_transfer.destination_identity(parent)
        secure_files.patch_require_absent(parent,p.name)
        if suffix==".xlsx":
            if not isinstance(value,dict) or set(value)!={"rows"}:raise ValueError("Spreadsheet requires rows.")
            raw=formats.xlsx_bytes(value["rows"])
        else:
            if not isinstance(value,dict) or set(value)!={"title","paragraphs"}:raise ValueError("Document requires title and paragraphs.")
            raw=formats.docx_bytes(value["title"],value["paragraphs"]) if suffix==".docx" else pdf_create(value)
        if not 1<=len(raw)<=MAX_DOC:raise ValueError("Generated document exceeds bound.")
        if suffix==".pdf":text,partial,pages=pdf_text(raw)
        else:text,partial=office_text(raw,suffix);pages=None
        def verify():
            with secure_files.directory_fd(p.parent) as current:
                if session_transfer.destination_identity(current)!=identity:raise ValueError("Document parent changed.")
        gid=os.fstat(parent).st_gid if os.fstat(parent).st_mode&0o2000 else os.getegid()
        secure_files.patch_create_at(parent,p.name,raw,gid,MAX_DOC,verify)
        check,st=secure_files.read_at(parent,p.name,MAX_DOC,private=True,with_stat=True)
        if check!=raw or st.st_nlink!=1:raise ValueError("Document creation not verified.")
        verify()
    return {"status":"new_document_created","format":suffix[1:],"candidate":str(p),"sha256":hashlib.sha256(raw).hexdigest(),"bytes":len(raw),"extracted_text_partial":partial,"pdf_pages":pages,"visual_quality_certified":False,"production_files_replaced":False}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action",choices=("create","read"));parser.add_argument("--path",required=True)
    parser.add_argument("--confirm-create",action="store_true");parser.add_argument("--confirm-read",action="store_true")
    parser.add_argument("--page-start",type=int);parser.add_argument("--page-end",type=int)
    a=parser.parse_args()
    try:
        if a.action=="read":
            if a.confirm_create:raise ValueError("Read does not create.")
            r=inspect(a.path,confirm_read=a.confirm_read,page_start=a.page_start,page_end=a.page_end)
        else:
            if a.confirm_read or a.page_start is not None or a.page_end is not None:raise ValueError("Create does not read other files or select pages.")
            raw=sys.stdin.buffer.read(1_000_001)
            if len(raw)>1_000_000:raise ValueError("Oversized request.")
            r=generate(model_profiles.parse_arguments(raw.decode("utf-8")),candidate=a.path,confirm_create=a.confirm_create)
        print(json.dumps(r,ensure_ascii=True));return 0
    except (ValueError,OSError,RuntimeError,TypeError,UnicodeError,KeyError,OverflowError,RecursionError,zipfile.BadZipFile,ET.ParseError,zlib.error):
        print("Document refused or incomplete; no existing file replaced.",file=sys.stderr);return 2

if __name__=="__main__":sys.exit(main())
