"""Integration regression: exact file destinations, multiple sessions, nested
directories, relative/absolute operations and rooted escape handling."""
import ftplib,io,os,subprocess,tempfile,sys,hashlib
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
with tempfile.TemporaryDirectory() as d:
    root=Path(d,"dev_hdd0");root.mkdir()
    for name in ("PS3ISO","PS2ISO","ARCADE","PS3ISO/sub","dev_hdd0"):
        (root/name).mkdir()
    proc=subprocess.Popen([sys.argv[1],str(root),"0","2"],stdout=subprocess.PIPE,text=True)
    def connect():
        f=ftplib.FTP();f.connect("127.0.0.1",int(port),timeout=20);f.login();return f
    def upload(folder,name,data):
        with connect() as f:
            f.cwd(folder);assert f.pwd()==folder
            f.storbinary("STOR "+name,io.BytesIO(data))
            assert (root/folder.lstrip("/")/name).read_bytes()==data
            assert not (root/name).exists()
    try:
        port=proc.stdout.readline().split()[1]
        with ThreadPoolExecutor(max_workers=2) as pool:
            list(pool.map(lambda v:upload(*v),[("/PS3ISO","Game One.iso",os.urandom(1048593)),("/PS2ISO","Game Two.iso",os.urandom(262145))]))
        print("PASS independent CWD/STOR sessions, no root leakage")
        with connect() as f:
            f.cwd("/PS3ISO")
            assert "Game One.iso" in f.nlst()
            assert "Game Two.iso" not in f.nlst()
            f.cwd("sub");assert f.pwd()=="/PS3ISO/sub"
            f.storbinary("STOR nested.iso",io.BytesIO(b"nested"))
            assert (root/"PS3ISO/sub/nested.iso").read_bytes()==b"nested"
            f.storbinary("APPE nested.iso",io.BytesIO(b"tail"))
            got=bytearray();f.retrbinary("RETR nested.iso",got.extend);assert got==b"nestedtail"
            f.rename("nested.iso","renamed.iso")
            assert (root/"PS3ISO/sub/renamed.iso").read_bytes()==b"nestedtail"
            f.delete("renamed.iso");assert not (root/"PS3ISO/sub/renamed.iso").exists()
            f.cwd("..");assert f.pwd()=="/PS3ISO"
            f.storbinary("STOR /ARCADE/absolute.bin",io.BytesIO(b"absolute"))
            assert (root/"ARCADE/absolute.bin").read_bytes()==b"absolute"
            f.cwd("/dev_hdd0");f.storbinary("STOR exact.bin",io.BytesIO(b"literal"))
            assert (root/"dev_hdd0/exact.bin").read_bytes()==b"literal"
            f.cwd("../../../../");assert f.pwd()=="/"
            assert not (root/"nested.iso").exists() and not (root/"exact.bin").exists()
            try:
                f.storbinary("STOR missing/bad.iso",io.BytesIO(b"bad"))
                raise AssertionError("missing directory accepted")
            except ftplib.error_perm: pass
            assert not (root/"bad.iso").exists()
        with connect() as f:
            assert f.pwd()=="/"
            f.cwd("/PS3ISO");assert "Game One.iso" in f.nlst()
        print("PASS nested relative/absolute STOR, APPE, RETR, RNFR/RNTO, DELE, CDUP, root clamp, missing parent, reconnect")
    finally:
        proc.terminate();proc.wait(timeout=20)
