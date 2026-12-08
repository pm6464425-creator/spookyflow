#!/usr/bin/env python3
"""PS3 cover recovery after CFW/HD patches. ISO reads only, no mount changes."""
from pathlib import Path
import subprocess,tempfile
def rep(s,a,b,n=1):
    assert s.count(a)==n,(a[:110],s.count(a),n)
    return s.replace(a,b)
p=Path("src/core/app.c");a=p.read_text()
old="automatic && t != PLAT_SNES && t != PLAT_PS1 && t != PLAT_ARCADE && t != PLAT_PS2"
a=rep(a,old,old+" && t != PLAT_PS3",2)
a=rep(a,"PS3 and BDISO remain manual; manual download scans all tabs.","PS3 also retries missing covers; BDISO manual download scans all tabs.")
p.write_text(a)

p=Path("src/core/discid.c");d=p.read_text()
start=d.index("static int ps3_iso_id(");end=d.index("static int ps3_folder_id(",start)
d=d[:start]+r'''/* Look up the real PS3_GAME/PARAM.SFO in ISO9660. All arithmetic and
 * allocations bounded; do not mount, decrypt, or modify the image. */
static int ps3_iso_find(const Iso *iso,unsigned char *buf,
                        uint32_t lba,uint32_t bytes,const char *name,int directory,
                        uint32_t *out_lba,uint32_t *out_size)
{
    uint32_t s,n=bytes/SECTOR+(bytes%SECTOR!=0);
    size_t want=strlen(name);
    if(!lba || !n || n>128 || lba>UINT32_MAX-n)return 0;
    for(s=0;s<n;s++) {
        uint32_t i=0,lim=bytes-s*SECTOR;
        if(lim>SECTOR)lim=SECTOR;
        if(read_sector(iso,lba+s,buf)!=0)return 0;
        while(i+34<=lim) {
            uint32_t rl=buf[i],nl;
            if(!rl)break;
            if(rl<34 || rl>lim-i)break;
            nl=buf[i+32];
            if(33u+nl<=rl && !!(buf[i+25]&2)==directory &&
               !(buf[i+25]&128) &&
               (nl==want || (nl>want && buf[i+33+want]==';')) &&
               !sf_strnicmp((const char*)buf+i+33,name,want)) {
                *out_lba=le32(buf+i+2);*out_size=le32(buf+i+10);
                return *out_lba!=0 && *out_size!=0;
            }
            i+=rl;
        }
    }
    return 0;
}

static int ps3_iso_id(ReadAtFn rd, void *ctx, const char *path, char *out, size_t cap)
{
    unsigned char b[16],*buf,*sfo=NULL;
    Iso iso;
    uint32_t root,root_size,game,game_size,lba,len;
    char id[64];
    int ok=0;
    if(rd(ctx,path,0x810,b,10)==10 &&
       title_normalize_id((const char*)b,10,out,cap))return 1;
    buf=(unsigned char*)malloc(SECTOR);
    if(!buf)return 0;
    iso.rd=rd;iso.ctx=ctx;iso.path=path;
    if(iso_open(&iso,buf)!=0)goto done;
    root=le32(buf+158);root_size=le32(buf+166);
    if(!ps3_iso_find(&iso,buf,root,root_size,"PS3_GAME",1,&game,&game_size) ||
       !ps3_iso_find(&iso,buf,game,game_size,"PARAM.SFO",0,&lba,&len) ||
       len>64u*1024u)goto done;
    sfo=(unsigned char*)malloc(len);
    if(!sfo)goto done;
    if(iso.pitch==SECTOR && iso.data_off==0 &&
       rd(ctx,path,(uint64_t)lba*SECTOR,sfo,len)==(int)len &&
       !sfo_get_str(sfo,len,"TITLE_ID",id,sizeof(id)))
        ok=title_normalize_id(id,strlen(id),out,cap);
done:
    free(sfo);free(buf);
    return ok;
}

''' +d[end:]
d=rep(d,"        if (!ok) out[0] = '\\0';\n        return ok;\n    }\n    if (is_dir)",
'''        if (!ok) ok=title_extract_id(path,out,cap);
        if (!ok) out[0] = '\\0';
        return ok;
    }
    if (is_dir)''')
# NTFS pointer filenames may carry an exact ID; never read them as ISO.
d=rep(d,'    if (strstr(path, ".ntfs[")) return 0;',
'''    if (strstr(path, ".ntfs[")) return plat==PLAT_PS3 ? title_extract_id(path,out,cap) : 0;''')
p.write_text(d)

p=Path("src/core/coverart.c");c=p.read_text()
start=c.index("    if (plat == PLAT_PS3) {",c.index("int cover_dl_urls("))
end=c.index("    } else if (plat == PLAT_PS1 || plat == PLAT_PS2)",start)
c=c[:start]+r'''    if (plat == PLAT_PS3) {
        const char *regs[3];
        char serial[16],norm[16];
        int nr=0,i;
        if(!title_normalize_id(id,strlen(id),norm,sizeof(norm)))return 0;
        if(norm[2]=='E') {regs[nr++]="EN";regs[nr++]="US";}
        else if(norm[2]=='J') {regs[nr++]="JA";regs[nr++]="US";}
        else if(norm[2]=='K') {regs[nr++]="KO";regs[nr++]="US";}
        else if(norm[2]=='A'||norm[2]=='H') {regs[nr++]="ZH";regs[nr++]="US";regs[nr++]="EN";}
        else {regs[nr++]="US";regs[nr++]="EN";}
        /* Full front covers first, then a separate serial-keyed repository,
         * then medium front artwork. Never use 3D or full-wrap artwork. */
        for(r=0;r<nr && n<max;r++)
            snprintf(out[n++],COVER_URL_MAX,"https://art.gametdb.com/ps3/cover/%s/%s.jpg",regs[r],norm);
        snprintf(serial,sizeof(serial),"%.4s-%.5s",norm,norm+4);
        if(n<max)snprintf(out[n++],COVER_URL_MAX,
            "https://raw.githubusercontent.com/st-alves/ps3-covers/refs/heads/main/covers/default/%s.jpg",serial);
        for(i=0;i<nr && n<max;i++)
            snprintf(out[n++],COVER_URL_MAX,"https://art.gametdb.com/ps3/coverM/%s/%s.jpg",regs[i],norm);
        if(n<max)snprintf(out[n++],COVER_URL_MAX,"http://gamecovers.free.fr/download.php?file=%s.jpg",norm);
''' +c[end:]
c=rep(c,"d->auto_mode && it->plat!=PLAT_PS1 && it->plat!=PLAT_PS2 &&",
        "d->auto_mode && it->plat!=PLAT_PS1 && it->plat!=PLAT_PS2 && it->plat!=PLAT_PS3 &&")
# Do not cut the PS3 search before its verified medium-art fallback;
# if a smaller image exists, 3 attempts remain the quality bound.
# Record write failure rather than mark missing.
c=rep(c,"if(it->plat==PLAT_PS2) writeerr=1;",
        "if(it->plat==PLAT_PS2 || it->plat==PLAT_PS3) writeerr=1;")
c=rep(c,"writeerr && (it->plat==PLAT_SNES || it->plat==PLAT_ARCADE || it->plat==PLAT_PS2)",
        "writeerr && (it->plat==PLAT_SNES || it->plat==PLAT_ARCADE || it->plat==PLAT_PS2 || it->plat==PLAT_PS3)")
c=rep(c,'            if(it->plat==PLAT_PS1)\n                log_printf("covers: ps1 SOURCE',
'''            if(it->plat==PLAT_PS3)
                log_printf("covers: ps3 SOURCE id=%s provider=%d/%d status=%d bytes=%u",
                           it->id,u+1,nu,st,(unsigned)len);
            if(it->plat==PLAT_PS1)
                log_printf("covers: ps1 SOURCE''')
c=rep(c,'        valid_serial=id_ok(it->id);','''        valid_serial=id_ok(it->id);
        if(it->plat==PLAT_PS3)
            log_printf("covers: ps3 GAME path=%s id=%s",it->path,valid_serial?it->id:"NONE");''')
p.write_text(c)
# Reuse the existing serialized HTTP session for the known PS3 front sources.
p=Path("src/ps3/ps3_webman.c");net=p.read_text()
net=rep(net,'    static const char gh[]="https://raw.githubusercontent.com/";',
'''    static const char gh[]="https://raw.githubusercontent.com/";
    static const char gt[]="https://art.gametdb.com/";''')
net=rep(net,'    if(!strncmp(url,gh,sizeof(gh)-1)) {',
'''    if(!strncmp(url,gt,sizeof(gt)-1)) {
        path=url+sizeof(gt)-1;
        if(!strncmp(path,"ps3/cover/",10) || !strncmp(path,"ps3/coverM/",11))
            return "art.gametdb.com";
    }
    if(!strncmp(url,gh,sizeof(gh)-1)) {''')
net=rep(net,'!strncmp(path,"xlenore/ps2-covers/main/covers/default/",sizeof("xlenore/ps2-covers/main/covers/default/")-1))',
'''!strncmp(path,"xlenore/ps2-covers/main/covers/default/",sizeof("xlenore/ps2-covers/main/covers/default/")-1) ||
           !strncmp(path,"st-alves/ps3-covers/refs/heads/main/covers/default/",sizeof("st-alves/ps3-covers/refs/heads/main/covers/default/")-1))''')
p.write_text(net)

# Native test of actual disc reader + URL function. Construct a valid SFO
# inside a synthetic ISO9660 tree without a disc-info ID at offset 0x810.
urls=c[c.index("static int id_ok("):c.index("/* Libretro/RetroArch public PlayStation boxarts")]
test=r'''
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include "util.h"
#include "title.h"
#include "layout.h"
#include "discid.h"
#define COVER_URL_MAX 512
''' +urls+r'''
static unsigned char image[24*2048];
static void le(unsigned char *p,unsigned x){p[0]=x;p[1]=x>>8;p[2]=x>>16;p[3]=x>>24;}
static void record(unsigned char *p,unsigned lba,unsigned size,int dir,const char *name){
    unsigned n=strlen(name);
    p[0]=34+n+(n%2==0);le(p+2,lba);le(p+10,size);p[25]=dir?2:0;p[32]=n;memcpy(p+33,name,n);
}
static int rd(void *ctx,const char *path,uint64_t off,void *buf,uint32_t n){
    (void)ctx;(void)path;
    if(off>sizeof image || n>sizeof image-off)return -1;
    memcpy(buf,image+off,n);return n;
}
int main(void){
    char id[32],u[8][COVER_URL_MAX];unsigned char *s=image+22*2048;
    image[16*2048]=1;memcpy(image+16*2048+1,"CD001",5);
    record(image+16*2048+156,20,2048,1,"r");
    record(image+20*2048,21,2048,1,"PS3_GAME");
    record(image+21*2048,22,64,0,"PARAM.SFO;1");
    s[0]=0;s[1]='P';s[2]='S';s[3]='F';le(s+4,0x101);
    le(s+8,36);le(s+12,48);le(s+16,1);
    s[22]=4;s[23]=2;le(s+24,10);le(s+28,16);
    memcpy(s+36,"TITLE_ID",9);memcpy(s+48,"BLUS30480",10);
    assert(discid_read(PLAT_PS3,"Game.iso",0,rd,NULL,id,sizeof(id)));
    assert(!strcmp(id,"BLUS30480"));
    memcpy(image+0x810,"BLES-01807",10);
    assert(discid_read(PLAT_PS3,"Game.iso",0,rd,NULL,id,sizeof(id)));
    assert(!strcmp(id,"BLES01807"));
    memset(image,0,sizeof image);
    assert(discid_read(PLAT_PS3,"Game [BCUS98257].iso",0,rd,NULL,id,sizeof(id)));
    assert(!strcmp(id,"BCUS98257"));
    assert(!discid_read(PLAT_PS3,"Unknown.iso",0,rd,NULL,id,sizeof(id)));
    assert(discid_read(PLAT_PS3,"Game [BLUS30480].ntfs[PS3ISO]",0,rd,NULL,id,sizeof(id)));
    assert(cover_dl_urls(PLAT_PS3,"BLUS30480",u,8)==6);
    assert(strstr(u[0],"https://art.gametdb.com/ps3/cover/US/BLUS30480.jpg"));
    assert(strstr(u[2],"BLUS-30480.jpg"));
    assert(strstr(u[3],"coverM/US/BLUS30480.jpg"));
    assert(cover_dl_urls(PLAT_PS3,"BLES01807",u,8)==6 && strstr(u[0],"/EN/"));
    assert(cover_dl_urls(PLAT_PS3,"BLJM12345",u,8)==6 && strstr(u[0],"/JA/"));
    assert(cover_dl_urls(PLAT_PS3,"BLAS12345",u,8)==8 && strstr(u[0],"/ZH/"));
    assert(cover_dl_urls(PLAT_PS3,"BLUS30480",u,1)==1);
    assert(cover_dl_urls(PLAT_PS1,"SLUS00594",u,8)==4 && strstr(u[0],"psx-covers"));
    assert(cover_dl_urls(PLAT_PS2,"SLUS21306",u,8)==4 && strstr(u[0],"ps2-covers"));
    puts("PASS PS3 ISO SFO, fast ID, filename fallback, exact regional URLs, PS1/2 isolation");
    return 0;
}
'''
with tempfile.TemporaryDirectory() as tmp:
 f=Path(tmp)/"test.c";f.write_text(test);exe=Path(tmp)/"test"
 subprocess.run(["cc","-std=c99","-Wall","-Wextra","-Werror","-fsanitize=undefined","-Isrc/core",str(f),"src/core/util.c","src/core/discid.c","src/core/title.c","src/core/sfo.c","-lm","-o",str(exe)],check=True)
 subprocess.run([str(exe)],check=True)
assert a.count(old+" && t != PLAT_PS3")==2
print("PASS PS3 automatic queue and retry enabled; HD texture code unchanged")
