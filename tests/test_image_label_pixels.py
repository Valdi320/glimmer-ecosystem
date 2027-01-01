import io,struct,unittest,zlib
from glimmer_core import image_label_pixels as p

def fixture(w=40,h=25,c=4,metadata=(),params=None):
    raw=bytes(v for y in range(h) for x in range(w) for v in ((x*7+y)%256,(x+3*y)%256,(2*x+y*5)%256,(x+y)%256)[:c])
    ihdr=struct.pack(">IIBBBBB",w,h,8,2 if c==3 else 6,0,0,0)
    header=(w,h,c,ihdr)
    return p.encode(header,metadata,raw),raw

def tile(w=15,h=7,blank=False):
    ihdr=struct.pack(">IIBBBBB",w,h,8,2,0,0,0)
    raw=b"\xfa\xdd\xa1"*(w*h)
    if not blank:raw=raw[:12]+b"\x11\x22\x33"*4+raw[24:]
    return p.encode((w,h,3,ihdr),[],raw)
class Pixels(unittest.TestCase):
    def setUp(self):
        try:import PIL
        except ImportError:self.skipTest("Optional Pillow")
    def test_exact_rgb_rgba_with_transparent_hidden_rgb(self):
        for c in (3,4):
            with self.subTest(channels=c):
                src,old=fixture(c=c);rect=(4,3,30,18)
                out,report=p.compose(src,tile(),rect,"#FADDA1","#112233")
                self.assertEqual(report["outside_pixels_changed"],0)
                final=p.decode(out)[2]
                for y in range(25):
                    for x in range(40):
                        i=(y*40+x)*c
                        if not (4<=x<34 and 3<=y<21):
                            self.assertEqual(old[i:i+c],final[i:i+c])
                        elif c==4:self.assertEqual(final[i+3],255)
                self.assertNotEqual(old,final)
    def test_exact_metadata(self):
        m=[(b"sRGB",b"\0"),(b"gAMA",struct.pack(">I",45455)),(b"pHYs",struct.pack(">IIB",3780,3780,1))]
        src,_=fixture(metadata=m)
        out,_=p.compose(src,tile(),(1,1,30,20),"#FADDA1","#112233")
        self.assertEqual(p.structure(out)[1],m)
    def test_too_large_and_invalid_type_rectangle(self):
        src,_=fixture()
        for rect in ((0,0,5,5),(0,0,41,20),(-1,0,20,20),(True,0,20,20)):
            with self.subTest(rect=rect),self.assertRaises(ValueError):
                p.compose(src,tile(),rect,"#FADDA1","#112233")
    def test_no_visible_tile(self):
        src,_=fixture()
        with self.assertRaises(ValueError):p.compose(src,tile(blank=True),(0,0,30,20),"#FADDA1","#112233")
    def test_invalid_crc_trailing_unknown_and_animation(self):
        src,_=fixture();bad=bytearray(src);bad[30]^=1
        for raw in (bytes(bad),src+b"x",src[:33]+p.chunk(b"tEXt",b"note\0hello")+src[33:],src[:33]+p.chunk(b"acTL",b"\0"*8)+src[33:]):
            with self.subTest(),self.assertRaises(ValueError):p.structure(raw)
    def test_bounded_inflate(self):
        hdr=struct.pack(">IIBBBBB",1,1,8,2,0,0,0)
        raw=p.SIGNATURE+p.chunk(b"IHDR",hdr)+p.chunk(b"IDAT",zlib.compress(b"\0"*10000))+p.chunk(b"IEND",b"")
        with self.assertRaises(ValueError):p.structure(raw)
    def test_rgba_alpha_zero_hidden_exact(self):
        hdr=struct.pack(">IIBBBBB",40,25,8,6,0,0,0);old=bytes.fromhex("cafe1200")*(40*25)
        src=p.encode((40,25,4,hdr),[],old)
        out,_=p.compose(src,tile(),(10,8,20,10),"#FADDA1","#112233")
        self.assertEqual(p.decode(out)[2][:40*8*4],old[:40*8*4])
if __name__=="__main__":unittest.main()
