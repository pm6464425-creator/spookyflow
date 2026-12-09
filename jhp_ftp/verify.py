from pathlib import Path
import hashlib,struct,sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"tests"))
from verify_compiled_pkg import decrypt_debug_pkg,parse_sfo
p=Path(sys.argv[1]); b=p.read_bytes()
assert b[:8]==b"\x7fPKG\x00\x00\x00\x01"
assert struct.unpack_from(">Q",b,24)[0]==len(b)
assert b[48:96].startswith(b"UP0001-JHPFT0001_00-")
plain=decrypt_debug_pkg(b); count=struct.unpack_from(">I",b,20)[0]; files={}
assert 3<=count<=10
for i in range(count):
    no,nl,fo,fl,ty,_=struct.unpack_from(">IIQQII",plain,i*32)
    assert no>=32*count and no+nl<=len(plain) and fo+fl<=len(plain)
    n=bytes(plain[no:no+nl]).decode("ascii")
    assert n not in files
    if fl: files[n]=bytes(plain[fo:fo+fl])
assert set(files)=={"ICON0.PNG","PARAM.SFO","USRDIR/EBOOT.BIN"}
assert files["USRDIR/EBOOT.BIN"]==Path(sys.argv[2]).read_bytes()
assert files["USRDIR/EBOOT.BIN"][:4]==b"SCE\x00"
s=parse_sfo(files["PARAM.SFO"])
assert s["TITLE"]=="JHP FTP TURBO" and s["TITLE_ID"]=="JHPFT0001" and s["BOOTABLE"]==1
assert files["ICON0.PNG"][:8]==b"\x89PNG\r\n\x1a\n"
print("PASS PKG header, bounds, file inventory, EBOOT byte match, SFO, icon:",len(b),hashlib.sha256(b).hexdigest())
