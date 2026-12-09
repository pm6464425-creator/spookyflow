"""Make a standalone direct plugin from the already qualified resident sources.
No tracked standalone or manager sources are changed."""
from pathlib import Path
old="/dev_hdd0/game/JHPFT0002/USRDIR/"
new="/dev_hdd0/JHP_FTP_TURBO/"
for p in [Path("jhp_resident",n) for n in ("resident.c","diag.h","diag.c","disk.c")]+[Path("engine/src/jhp_diag.h")]:
    s=p.read_text().replace(old,new)
    assert old not in s
    if p.name=="resident.c":
        s=s.replace("SYS_MODULE_INFO(jhp_ftp_turbo,0,2,0);","SYS_MODULE_INFO(jhp_ftp_turbo,0,2,1);")
        s=s.replace("JHP FTP TURBO 2.0 RESIDENT START","JHP FTP TURBO 2.1 DIRECT START")
        # Retain known-good default / optional validated profile; never
        # start disk benchmarks or write configuration at VSH startup.
        assert "jhp_disk_start(" not in s and "boot_plugins.txt" not in s
    if p.name=="diag.c":
        # Reset logger state on a repeated start; only this plugin owns it.
        a="    mu=opftp_mutex_create();if(!mu)return -1;"
        assert a in s
        s=s.replace(a,"    head=count=dropped=0;stopping=0;\n"+a)
    p.write_text(s)
p=Path("engine/src/server.c")
s=p.read_text()
assert "JHP FTP TURBO 2.0 ready." in s
p.write_text(s.replace("JHP FTP TURBO 2.0 ready.","JHP FTP TURBO 2.1 DIRECT ready."))
assert Path("jhp_direct/boot_plugins.txt").read_bytes()==(new+"JHP_FTP_TURBO.sprx\n").encode("ascii")
assert new+"DIAGNOSTICO.txt" in Path("jhp_resident/diag.h").read_text()
assert 'static unsigned selected_block=256*1024;' in Path("jhp_resident/disk.c").read_text()
assert 'static int selected_lv2=0;' in Path("jhp_resident/disk.c").read_text()
print("PASS direct plugin path, default aligned 256 KiB profile, no PKG dependency, no startup benchmark or boot config writes")
