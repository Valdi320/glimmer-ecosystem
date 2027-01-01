"""Bounded PNG lettering pixel preservation; no filesystem or subprocess actions."""
import io,struct,zlib

SIGNATURE=b"\x89PNG\r\n\x1a\n"
MAX_BYTES=24*1024*1024
MAX_PIXELS=4_194_304
METADATA={b"sRGB":1,b"gAMA":4,b"cHRM":32,b"pHYs":9}

def chunk(tag,data):
    return struct.pack(">I",len(data))+tag+data+struct.pack(">I",zlib.crc32(tag+data)&0xffffffff)

def structure(raw):
    if not isinstance(raw,bytes) or not 33<=len(raw)<=MAX_BYTES or not raw.startswith(SIGNATURE):
        raise ValueError("Bounded real PNG required.")
    off=8; header=None; metadata=[]; seen=set(); compressed=[]; chunks=0; finished=False
    while off+12<=len(raw):
        n=struct.unpack_from(">I",raw,off)[0];tag=raw[off+4:off+8];end=off+12+n
        if end>len(raw) or chunks>=4096:raise ValueError("Invalid PNG chunk.")
        data=raw[off+8:end-4]
        if zlib.crc32(tag+data)&0xffffffff!=struct.unpack_from(">I",raw,end-4)[0]:
            raise ValueError("PNG CRC mismatch.")
        chunks+=1;off=end
        if header is None:
            if tag!=b"IHDR" or n!=13:raise ValueError("PNG header required.")
            w,h,depth,color,comp,filt,inter=struct.unpack(">IIBBBBB",data)
            if not (0<w<=4096 and 0<h<=4096 and w*h<=MAX_PIXELS and depth==8 and color in (2,6) and comp==filt==inter==0):
                raise ValueError("Only bounded non-interlaced RGB/RGBA PNG supported.")
            header=(w,h,3 if color==2 else 4,data)
        elif tag in METADATA:
            if compressed or tag in seen or n!=METADATA[tag]:
                raise ValueError("Invalid PNG metadata.")
            if tag==b"sRGB" and data[0]>3 or tag==b"gAMA" and not int.from_bytes(data,"big") or tag==b"pHYs" and data[-1]>1:
                raise ValueError("Invalid PNG metadata value.")
            seen.add(tag);metadata.append((tag,data))
        elif tag==b"IDAT":
            compressed.append(data)
        elif tag==b"IEND":
            if n or off!=len(raw) or not compressed:raise ValueError("Invalid PNG ending.")
            finished=True;break
        else:raise ValueError("Unsupported PNG chunk; no silent metadata removal.")
    if not finished:raise ValueError("Truncated PNG.")
    w,h,c,_=header;stride=w*c+1;limit=h*stride
    decoder=zlib.decompressobj()
    try:decoded=decoder.decompress(b"".join(compressed),limit+1)
    except zlib.error as exc:raise ValueError("Invalid PNG data.") from exc
    if len(decoded)!=limit or not decoder.eof or decoder.unused_data or decoder.unconsumed_tail or any(decoded[i]>4 for i in range(0,limit,stride)):
        raise ValueError("Invalid bounded PNG scanlines.")
    return header,metadata

def decode(raw):
    try:from PIL import Image
    except ImportError as exc:raise RuntimeError("Optional installed Pillow required.") from exc
    header,metadata=structure(raw);w,h,c,_=header;mode="RGB" if c==3 else "RGBA"
    with Image.open(io.BytesIO(raw)) as im:
        if im.format!="PNG" or im.mode!=mode or im.size!=(w,h) or getattr(im,"n_frames",1)!=1:
            raise ValueError("PNG structural mismatch.")
        im.verify()
    with Image.open(io.BytesIO(raw)) as im:
        im.load(); pixels=im.tobytes()
    if len(pixels)!=w*h*c:raise ValueError("Incomplete PNG pixels.")
    return header,metadata,pixels

def encode(header,metadata,pixels):
    w,h,c,ihdr=header;stride=w*c
    if len(pixels)!=h*stride:raise ValueError("Invalid pixel buffer.")
    data=b"".join(b"\0"+pixels[i:i+stride] for i in range(0,len(pixels),stride))
    raw=SIGNATURE+chunk(b"IHDR",ihdr)+b"".join(chunk(t,d) for t,d in metadata)+chunk(b"IDAT",zlib.compress(data,6))+chunk(b"IEND",b"")
    if len(raw)>MAX_BYTES:raise ValueError("PNG output too large.")
    return raw

def rgb(color):return bytes.fromhex(color[1:])
def inside(rect,w,h):
    if not isinstance(rect,(tuple,list)) or len(rect)!=4 or any(type(a) is not int for a in rect):raise ValueError("Explicit rectangle required.")
    x,y,rw,rh=rect
    if x<0 or y<0 or rw<1 or rh<1 or x+rw>w or y+rh>h:raise ValueError("Rectangle outside image.")
    return x,y,rw,rh

def compose(source,tile,rect,background,foreground):
    header,meta,pixels=decode(source);w,h,c,_=header
    th,tm,tpx=decode(tile);tw,tt,tc,_=th
    x,y,rw,rh=inside(rect,w,h)
    if tc!=3 or tw>rw or tt>rh:raise ValueError("Opaque RGB lettering does not fit.")
    bg=rgb(background);fg=rgb(foreground)
    if bg==fg or len(bg)!=3 or len(fg)!=3:raise ValueError("Distinct RGB colors required.")
    # Glyph evidence, not proof of semantic correctness or artistic quality.
    if not any(tpx[i:i+3]!=bg for i in range(0,len(tpx),3)):raise ValueError("No visible lettering.")
    result=bytearray(pixels);fill=bg+(b"\xff" if c==4 else b"")
    for row in range(y,y+rh):
        start=(row*w+x)*c;result[start:start+rw*c]=fill*rw
    xo=x+(rw-tw)//2;yo=y+(rh-tt)//2
    for row in range(tt):
        segment=tpx[row*tw*3:(row+1)*tw*3]
        if c==4:segment=b"".join(segment[i:i+3]+b"\xff" for i in range(0,len(segment),3))
        start=((yo+row)*w+xo)*c;result[start:start+tw*c]=segment
    raw=encode(header,meta,bytes(result))
    final_header,final_meta,final=decode(raw)
    if final_header!=header or final_meta!=meta or final!=bytes(result):
        raise ValueError("Output pixel or metadata mismatch.")
    for row in range(h):
        start=row*w*c;end=start+w*c
        if not y<=row<y+rh:
            if final[start:end]!=pixels[start:end]:raise ValueError("Outside rectangle changed.")
        elif final[start:start+x*c]!=pixels[start:start+x*c] or final[start+(x+rw)*c:end]!=pixels[start+(x+rw)*c:end]:
            raise ValueError("Outside rectangle changed.")
    if final==pixels:raise ValueError("No changed pixels.")
    return raw,{"width":w,"height":h,"channels":c,"outside_pixels":w*h-rw*rh,"outside_pixels_changed":0,"tile_width":tw,"tile_height":tt,"color_metadata_preserved":True}
