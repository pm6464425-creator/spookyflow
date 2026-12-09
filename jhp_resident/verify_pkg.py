from pathlib import Path
import hashlib,struct,sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"tests"))
from verify_compiled_pkg import decrypt_debug_pkg,parse_sfo
p=Path(sys.argv[1]); b=p.read_bytes()
assert b[:8]==b"\x7fPKG\x00\x00\x00\x01"
assert struct.unpack_from(">Q",b,24)[0]==len(b)
assert b[48:96].startswith(b"UP0001-JHPFT0002_00-")
plain=decrypt_debug_pkg(b); count=struct.unpack_from(">I",b,20)[0]; files={}
assert 3<=count<=10
for i in range(count):
    no,nl,fo,fl,ty,_=struct.unpack_from(">IIQQII",plain,i*32)
    assert no>=32*count and no+nl<=len(plain) and fo+fl<=len(plain)
    n=bytes(plain[no:no+nl]).decode("ascii")
    assert n not in files
    if fl: files[n]=bytes(plain[fo:fo+fl])
assert set(files)=={"ICON0.PNG","PARAM.SFO","USRDIR/EBOOT.BIN","USRDIR/jhp_ftp_turbo.sprx"}
assert files["USRDIR/jhp_ftp_turbo.sprx"]==Path(sys.argv[2]).with_name("jhp_ftp_turbo.sprx").read_bytes()
assert files["USRDIR/jhp_ftp_turbo.sprx"][:4]==b"SCE\x00"
print("PASS exact genuine resident SPRX bytes")
# PSL1GHT pkg.c deliberately rewrites the NPDRM control block during packing.
# Independently reconstruct the exact expected bytes; reject any other change.
original=Path(sys.argv[2]).read_bytes()
expected=bytearray(original)
assert original[:4]==b"SCE\x00"
app_off=struct.unpack_from(">Q",original,40)[0]
assert struct.unpack_from(">I",original,app_off+12)[0]==8
off=struct.unpack_from(">Q",original,88)[0]
for _ in range(16):
    typ,size,nxt=struct.unpack_from(">IIQ",original,off)
    assert size>=16 and off+size<=len(original)
    if typ==3:
        assert size>=144
        off+=16
        break
    assert nxt==1
    off+=size
else:
    raise AssertionError("NPDRM control block missing")
meta=bytearray(128)
struct.pack_into(">4I",meta,0,0x4e504400,1,3,1)
cid=b"UP0001-JHPFT0002_00-0000000000000000"
meta[16:16+len(cid)]=cid
digest=hashlib.sha1(original).digest()[:16]
meta[64:80]=digest
meta[80:96]=bytes(x^255 for x in digest)
meta[96:112]=bytes(x^0xaa^(1 if i==15 else 0) for i,x in enumerate(meta[80:96]))
if original[:9]==b"SCE\x00\x00\x00\x00\x02\x80":
    expected[off:off+128]=meta
# pkg.c rounds NPDRM SELF size up to a 64-byte boundary plus 0x30.
reported=((len(original)-0x30+63)&~63)+0x30
expected.extend(bytes(reported-len(expected)))
actual=files["USRDIR/EBOOT.BIN"]
assert actual==expected, ("Unexpected EBOOT modification",len(original),len(actual),len(expected),[(i,a,b) for i,(a,b) in enumerate(zip(actual,expected)) if a!=b][:20])
assert files["ICON0.PNG"]==Path(sys.argv[2]).parents[1].joinpath("ICON0.PNG").read_bytes()
assert files["PARAM.SFO"]==Path(sys.argv[2]).parents[1].joinpath("PARAM.SFO").read_bytes()
assert files["ICON0.PNG"][16:24]==struct.pack(">II",320,176)
print("PASS exact EBOOT including documented NPDRM metadata rewrite")
assert files["USRDIR/EBOOT.BIN"][:4]==b"SCE\x00"
s=parse_sfo(files["PARAM.SFO"])
assert s["TITLE"]=="JHP FTP TURBO BG" and s["TITLE_ID"]=="JHPFT0002" and s["BOOTABLE"]==1
assert files["ICON0.PNG"][:8]==b"\x89PNG\r\n\x1a\n"
print("PASS PKG header, bounds, file inventory, EBOOT byte match, SFO, icon:",len(b),hashlib.sha256(b).hexdigest())
