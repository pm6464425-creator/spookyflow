#!/usr/bin/env python3
"""PS2-only cover fixes, applied after the verified CFW and folder changes."""
from pathlib import Path
import subprocess, tempfile

def replace(s,a,b,n=1):
    assert s.count(a)==n,(a[:100],s.count(a),n)
    return s.replace(a,b)

ap=Path("src/core/app.c")
art=Path("src/core/coverart.c")
disc=Path("src/core/discid.c")
a=ap.read_text(); c=art.read_text(); d=disc.read_text()
# Both count and queue use the same automatic-platform inclusion rule.
old="automatic && t != PLAT_SNES && t != PLAT_PS1 && t != PLAT_ARCADE"
a=replace(a,old,old+" && t != PLAT_PS2",2)
a=replace(a,"serial / regional Libretro lookups. PS2, PS3 and BDISO stay offline\n     * automatically; manual Download Missing Covers still scans all tabs.",
          "serial / regional Libretro lookups. PS2 also retries missing covers.\n     * PS3 and BDISO remain manual; manual download scans all tabs.")
# Keep existing PS1/PS3 URLs and artwork policy unchanged.
anchor='    if (plat == PLAT_PS3) snprintf(out[n++], COVER_URL_MAX, "http://gamecovers.free.fr/download.php?file=%s.jpg", id);'
block=r'''    if (plat == PLAT_PS2) {
        char serial[16], pre[5], cnf[16];
        int i;
        /* Only exact 4-letter + 5-digit disc IDs, no guessed title art. */
        if (strlen(id)!=9) return 0;
        for(i=0;i<4;i++) if(!sf_isalpha(id[i])) return 0;
        for(i=4;i<9;i++) if(!sf_isdigit(id[i])) return 0;
        snprintf(serial,sizeof(serial),"%.4s-%.5s",id,id+4);
        for(i=0;serial[i];i++) serial[i]=(char)sf_toupper(serial[i]);
        snprintf(pre,sizeof(pre),"%.4s",serial);
        snprintf(cnf,sizeof(cnf),"%.4s_%.3s.%.2s",serial,serial+5,serial+8);
        if(n<max) snprintf(out[n++],COVER_URL_MAX,
            "https://raw.githubusercontent.com/xlenore/ps2-covers/main/covers/default/%s.jpg",serial);
        if(n<max) snprintf(out[n++],COVER_URL_MAX,
            "https://rpdbs3.gerbilsoft.com/ps2/cover/%s/%s.jpg",pre,serial);
        if(n<max) snprintf(out[n++],COVER_URL_MAX,
            "http://rpdb.gerbilsoft.com/ps2/cover/%s/%s.jpg",pre,serial);
        if(n<max) snprintf(out[n++],COVER_URL_MAX,
            "http://gamecovers.free.fr/download.php?file=%s.jpg",cnf);
        return n;
    }
'''
c=replace(c,anchor,block+anchor)
c=replace(c,"d->auto_mode && it->plat!=PLAT_PS1 &&","d->auto_mode && it->plat!=PLAT_PS1 && it->plat!=PLAT_PS2 &&")
# Retry known 404 entries after source change. Never replace existing artwork.
# Correctly report PS2 storage errors, rather than saying no artwork exists.
c=replace(c,'                    if(it->plat==PLAT_SNES) {\n                        writeerr=1;\n                        log_printf("snes: WRITE_ERROR',
            '                    if(it->plat==PLAT_PS2) writeerr=1;\n                    if(it->plat==PLAT_SNES) {\n                        writeerr=1;\n                        log_printf("snes: WRITE_ERROR')
c=replace(c,"writeerr && (it->plat==PLAT_SNES || it->plat==PLAT_ARCADE)",
            "writeerr && (it->plat==PLAT_SNES || it->plat==PLAT_ARCADE || it->plat==PLAT_PS2)")
# If a PS2 disc's SYSTEM.CNF cannot be read, allow an explicit serial in
# an ISO filename; no fallback for encrypted images or other platforms.
d=replace(d,"    if(!ok && plat==PLAT_PS1)\n        ok=ps1_filename_serial(path,out,cap);",
    '    if(!ok && (plat==PLAT_PS1 || (plat==PLAT_PS2 &&\n        (sf_ends_with_i(path,".iso") || sf_ends_with_i(path,".iso.0")))))\n        ok=ps1_filename_serial(path,out,cap);')
ap.write_text(a); art.write_text(c); disc.write_text(d)
# Exercise the real URL function from the changed source, using actual utilities.
start=c.index("static int id_ok(")
end=c.index("/* Libretro/RetroArch public PlayStation boxarts",start)
url_functions=c[start:end]
harness=r'''
#include <assert.h>
#include <stdio.h>
#include <string.h>
#include "util.h"
#include "layout.h"
#include "discid.h"
#define COVER_URL_MAX 512
''' + url_functions + r'''
static int unreadable(void* ctx,const char* p,uint64_t o,void* b,uint32_t n)
{(void)ctx;(void)p;(void)o;(void)b;(void)n;return -1;}
int main(void) {
 char urls[5][COVER_URL_MAX],id[32];
 assert(cover_dl_urls(PLAT_PS2,"SLUS21306",urls,5)==4);
 assert(!strcmp(urls[0],"https://raw.githubusercontent.com/xlenore/ps2-covers/main/covers/default/SLUS-21306.jpg"));
 assert(!strcmp(urls[1],"https://rpdbs3.gerbilsoft.com/ps2/cover/SLUS/SLUS-21306.jpg"));
 assert(strstr(urls[3],"SLUS_213.06.jpg"));
 assert(cover_dl_urls(PLAT_PS2,"sles53326",urls,1)==1);
 assert(strstr(urls[0],"SLES-53326.jpg"));
 assert(cover_dl_urls(PLAT_PS2,"SLUS213060",urls,5)==0);
 assert(cover_dl_urls(PLAT_PS2,"SLUS21A06",urls,5)==0);
 assert(cover_dl_urls(PLAT_PS2,"SLUS21306",urls,0)==0);
 assert(cover_dl_urls(PLAT_PS1,"SLUS00594",urls,5)==4);
 assert(strstr(urls[0],"psx-covers"));
 assert(cover_dl_urls(PLAT_PS3,"BLUS30177",urls,5)>0);
 assert(strstr(urls[0],"gamecovers.free.fr"));
 assert(cover_dl_urls(PLAT_BDISO,"SLUS21306",urls,5)==0);
 assert(discid_read(PLAT_PS2,"/dev_hdd0/PS2ISO/[SLUS_213.06] Test.iso",0,unreadable,0,id,sizeof(id)));
 assert(!strcmp(id,"SLUS21306"));
 assert(discid_read(PLAT_PS2,"/dev_hdd0/PS2ISO/Test [SLES-53326].iso.0",0,unreadable,0,id,sizeof(id)));
 assert(!strcmp(id,"SLES53326"));
 assert(!discid_read(PLAT_PS2,"/dev_hdd0/PS2ISO/Unknown.iso",0,unreadable,0,id,sizeof(id)));
 assert(!discid_read(PLAT_PS2,"/dev_hdd0/PS2ISO/SLUS21306.BIN.ENC",0,unreadable,0,id,sizeof(id)));
 puts("PASS PS2 serial and URL regressions; PS1, PS3, BDISO providers unchanged");
 return 0;
}
'''
with tempfile.TemporaryDirectory() as tmp:
 p=Path(tmp)/"test.c"; p.write_text(harness)
 exe=Path(tmp)/"test"
 subprocess.run(["cc","-std=c99","-Wall","-Wextra","-Werror","-fsanitize=undefined","-Isrc/core",str(p),"src/core/util.c","src/core/discid.c","src/core/title.c","src/core/sfo.c","-lm","-o",str(exe)],check=True)
 subprocess.run([str(exe)],check=True)
assert a.count(old+" && t != PLAT_PS2")==2
assert 'd->auto_mode && it->plat!=PLAT_PS1 && it->plat!=PLAT_PS2 &&' in c
assert "cover_has_art(io,it->plat,it->path" in c
print("PASS automatic count and queue, retry policy, existing art protection")
