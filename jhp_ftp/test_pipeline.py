import ftplib,hashlib,io,os,subprocess,tempfile,sys
from pathlib import Path
with tempfile.TemporaryDirectory() as d:
    p=subprocess.Popen([sys.argv[1],d,"0","2"],stdout=subprocess.PIPE,text=True)
    try:
        port=int(p.stdout.readline().split()[1])
        with ftplib.FTP() as ftp:
            ftp.connect("127.0.0.1",port,timeout=30);ftp.login()
            for size in (0,1,65535,65536,262143,262144,262145,5*1024*1024+19,64*1024*1024+7):
                data=os.urandom(size)
                ftp.storbinary("STOR pipeline.bin",io.BytesIO(data),blocksize=131071)
                got=Path(d,"pipeline.bin").read_bytes()
                assert hashlib.sha256(got).digest()==hashlib.sha256(data).digest(),size
                print("PASS upload byte/hash",size)
            data=b"resume"*100003
            ftp.storbinary("STOR resume.bin",io.BytesIO(data[:100003]))
            ftp.storbinary("STOR resume.bin",io.BytesIO(data[100003:]),rest=100003)
            assert Path(d,"resume.bin").read_bytes()==data
            print("PASS REST pipeline resume")
            # a sparse >4 GiB offset checks 64-bit seek/write without sending 4 GiB
            offset=2**32+123
            ftp.storbinary("STOR large-offset.bin",io.BytesIO(b"JHP"),rest=offset)
            f=Path(d,"large-offset.bin")
            assert f.stat().st_size==offset+3
            with f.open("rb") as h:
                h.seek(offset);assert h.read()==b"JHP"
            print("PASS 64-bit offset")
    finally:
        p.terminate();p.wait(timeout=15)
