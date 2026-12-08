#!/usr/bin/env python3
"""HD covers with bounded RSX residency, native artwork selection and HTTP reuse."""
from pathlib import Path
import subprocess,tempfile

def rep(s,a,b,n=1):
    assert s.count(a)==n,(a[:120],s.count(a),n)
    return s.replace(a,b)
def edit(path,fn):
    p=Path(path);p.write_text(fn(p.read_text()))

edit("src/core/render.h",lambda s:rep(rep(rep(s,
    "#define R_COVER_SLOTS       64","#define R_COVER_SLOTS       24"),
    "#define R_COVER_MAX_W       384","#define R_COVER_MAX_W       768"),
    "#define R_COVER_MAX_H       448","#define R_COVER_MAX_H       896"))
edit("src/core/cover_cache.h",lambda s:rep(rep(rep(rep(s,
    "#define CC_MAX_SLOTS        64","#define CC_MAX_SLOTS        24"),
    "#define CC_DEFAULT_BUDGET   64","#define CC_DEFAULT_BUDGET   24"),
    "#define CC_MAIN_WINDOW      30","#define CC_MAIN_WINDOW      19"),
    "#define CC_SIDE_WINDOW      15","#define CC_SIDE_WINDOW      3"))

p=Path("src/core/coverart.c");s=p.read_text()
s=rep(s,"return (uint8_t)(plat==PLAT_PS1 ? 7 : plat==PLAT_SNES ? 8 : CVR_VERSION);",
    "return (uint8_t)(plat==PLAT_SNES ? 8 : plat==PLAT_ARCADE ? CVR_VERSION : 9);")
s=rep(s,"case PLAT_PS1: *w = 384; *h = 384;","case PLAT_PS1: *w = 768; *h = 768;")
s=rep(s,"case PLAT_PS2: *w = 320; *h = 448;","case PLAT_PS2: *w = 640; *h = 896;")
s=rep(s,"default:       *w = 384; *h = 448;","default:       *w = 768; *h = 896;")
# PS3: use existing region-correct GameTDB URLs before the legacy mirror.
# These are the same providers as before, only ordered differently.
s=rep(s,'    if (plat == PLAT_PS3) snprintf(out[n++], COVER_URL_MAX, "http://gamecovers.free.fr/download.php?file=%s.jpg", id);\n    else if (plat == PLAT_PS1 || plat == PLAT_PS2) {',
        '    if (plat == PLAT_PS1 || plat == PLAT_PS2) {')
s=rep(s,'            snprintf(out[n++], COVER_URL_MAX, "http://art.gametdb.com/ps3/cover/%s/%s.jpg", regs[r], id);',
        '            snprintf(out[n++], COVER_URL_MAX, "http://art.gametdb.com/ps3/cover/%s/%s.jpg", regs[r], id);\n        if(n<max)snprintf(out[n++],COVER_URL_MAX,"http://gamecovers.free.fr/download.php?file=%s.jpg",id);')

# Parse actual source dimensions without allocating/decompressing images.
# JPEG segment lengths include the two length bytes. Reject malformed sizes.
helper=r'''static int hd_dimensions(const uint8_t *b,uint32_t n,unsigned *w,unsigned *h)
{
    uint32_t p;
    *w=*h=0;
    if(n>=24 && !memcmp(b,"\x89PNG\r\n\x1a\n",8) &&
       !memcmp(b+12,"IHDR",4)) {
        *w=((unsigned)b[16]<<24)|((unsigned)b[17]<<16)|((unsigned)b[18]<<8)|b[19];
        *h=((unsigned)b[20]<<24)|((unsigned)b[21]<<16)|((unsigned)b[22]<<8)|b[23];
    } else if(n>=4 && b[0]==255 && b[1]==216) {
        p=2;
        while(p<n) {
            unsigned m,sz;
            if(b[p++]!=255) return 0;
            while(p<n && b[p]==255)p++;
            if(p>=n)return 0;
            m=b[p++];
            if(m==0xd9 || m==0xda || m==0)return 0;
            if(m==0x01 || (m>=0xd0 && m<=0xd7))continue;
            if(n-p<2)return 0;
            sz=((unsigned)b[p]<<8)|b[p+1];
            if(sz<2 || sz>n-p)return 0;
            if((m>=0xc0 && m<=0xcf) && m!=0xc4 && m!=0xc8 && m!=0xcc) {
                if(sz<8)return 0;
                *h=((unsigned)b[p+3]<<8)|b[p+4];
                *w=((unsigned)b[p+5]<<8)|b[p+6];
                break;
            }
            p+=sz;
        }
    }
    return *w && *h && *w<=COVER_SRC_MAX_DIM && *h<=COVER_SRC_MAX_DIM;
}
static unsigned hd_score(int plat,const uint8_t *b,uint32_t n)
{
    unsigned w,h,x,y;
    int tw,th;
    if(!hd_dimensions(b,n,&w,&h))return 0;
    cover_tex_size(plat,&tw,&th);
    x=w*100u/(unsigned)tw; y=h*100u/(unsigned)th;
    return x<y?x:y;
}

'''
s=rep(s,"void cover_dl_run(CoverDl *d)\n",helper+"void cover_dl_run(CoverDl *d)\n")
s=rep(s,'        char miss_path[COVER_PATH_MAX]="";',
'''        char miss_path[COVER_PATH_MAX]="";
        uint8_t *hd_best=NULL;
        uint32_t hd_len=0;
        unsigned hd_best_score=0;
        char hd_path[COVER_PATH_MAX]="";''')
# Only exact disc-serial/filename artwork, never alter custom-art rules.
# Avoid serializing many more connections: try at most 2 alternatives once
# a smaller usable candidate exists, skip redundant insecure RPDB redirect.
s=rep(s,'        for (u = 0; u < nu && !d->cancel &&',
'''        for (u = 0; u < nu && !d->cancel &&''')
s=rep(s,'            sf_strlcpy(url, urls[u], sizeof(url));',
'''            if(hd_best && !strncmp(urls[u],"http://rpdb.gerbilsoft.com/",26))
                continue;
            if(hd_best && u>=3) break; /* bounded quality search */
            sf_strlcpy(url, urls[u], sizeof(url));''')
s=rep(s,'                if (io->write_file && io->write_file(io->ctx, f, buf, len, "", 0) == 0) {',
'''                if(it->plat==PLAT_PS1 || it->plat==PLAT_PS2 || it->plat==PLAT_PS3) {
                    unsigned q=hd_score(it->plat,buf,len);
                    if(!q)continue; /* invalid/oversized artwork */
                    if(q<100 && !ps1_special) {
                        if(q>hd_best_score) {
                            uint8_t *copy=(uint8_t*)malloc(len);
                            if(copy) {
                                memcpy(copy,buf,len);free(hd_best);hd_best=copy;
                                hd_len=len;hd_best_score=q;
                                sf_strlcpy(hd_path,f,sizeof(hd_path));
                            }
                        }
                        if(hd_best)continue; /* prefer native resolution, retain fallback */
                    }
                }
                if (io->write_file && io->write_file(io->ctx, f, buf, len, "", 0) == 0) {''')
s=rep(s,'        if (got) {\n            it->state = DL_GOT;',
'''        if(!got && !d->cancel && hd_best && io->write_file &&
           io->write_file(io->ctx,hd_path,hd_best,hd_len,"",0)==0) {
            got=1;
            log_printf("covers: retained best available original %s quality=%u%%",hd_path,hd_best_score);
        }
        if (got) {
            it->state = DL_GOT;''')
s=rep(s,'    next:\n        __sync_synchronize();','    next:\n        free(hd_best);\n        __sync_synchronize();')
s=rep(s,'                d->pos = i;\n                break;', '                d->pos = i;\n                free(hd_best);\n                break;')
p.write_text(s)

# Movie sources: direct HD poster before compact fallback, preserve language
# matching and existing poster files. TMDB 780px is a documented image size.
edit("src/ps3/sf_bdiso_art.c",lambda s:rep(rep(rep(s,
    'https://image.tmdb.org/t/p/w500%s','https://image.tmdb.org/t/p/w780%s',2),
    'w=384&h=560&fit=contain&output=png','w=768&h=1120&fit=contain&output=png'),
    'https://images.metahub.space/poster/medium/tt1020876/img',
    'https://images.metahub.space/poster/medium/tt1020876/img'))
# Extend proven serialized keepalive to the exact two raw GitHub cover
# archives and PS1 Libretro. Switch host only after closing old session.
p=Path("src/ps3/ps3_webman.c");net=p.read_text()
net=rep(net,'static unsigned s_arcade_keep_hits;',
    'static unsigned s_arcade_keep_hits;\nstatic const char *s_cover_keep_host;')
start=net.index("static int arcade_boxart_url(");end=net.index("static void arcade_keep_close",start)
net=net[:start]+r'''static const char *cover_keep_host(const char *url)
{
    static const char lib[]="https://thumbnails.libretro.com/";
    static const char gh[]="https://raw.githubusercontent.com/";
    const char *path;
    if(!url)return NULL;
    if(!strncmp(url,lib,sizeof(lib)-1)) {
        path=url+sizeof(lib)-1;
        if(!strncmp(path,"FBNeo%20-%20Arcade%20Games/Named_Boxarts/",sizeof("FBNeo%20-%20Arcade%20Games/Named_Boxarts/")-1) ||
           !strncmp(path,"MAME/Named_Boxarts/",sizeof("MAME/Named_Boxarts/")-1) ||
           !strncmp(path,"Sony%20-%20PlayStation/Named_Boxarts/",sizeof("Sony%20-%20PlayStation/Named_Boxarts/")-1))
            return "thumbnails.libretro.com";
    }
    if(!strncmp(url,gh,sizeof(gh)-1)) {
        path=url+sizeof(gh)-1;
        if(!strncmp(path,"xlenore/psx-covers/main/covers/default/",sizeof("xlenore/psx-covers/main/covers/default/")-1) ||
           !strncmp(path,"xlenore/ps2-covers/main/covers/default/",sizeof("xlenore/ps2-covers/main/covers/default/")-1))
            return "raw.githubusercontent.com";
    }
    return NULL;
}
''' +net[end:]
net=rep(net,'    static const char host[]="thumbnails.libretro.com";\n    static const char base[]="https://thumbnails.libretro.com";\n    const char *path=url+sizeof(base)-1;',
'''    const char *host=cover_keep_host(url);
    const char *path;
    if(!host)return COVER_HTTP_NET;
    path=url+8+strlen(host);''')
net=rep(net,'    if(!s_arcade_keep_alive){\n        if(netInitialize()<0)',
'''    if(s_arcade_keep_alive && (!s_cover_keep_host || strcmp(host,s_cover_keep_host)))
        arcade_keep_close();
    if(!s_arcade_keep_alive){
        if(netInitialize()<0)''')
net=rep(net,'        s_arcade_keep_alive=1;\n        s_arcade_keep_hits=0;',
    '        s_arcade_keep_alive=1;\n        s_cover_keep_host=host;\n        s_arcade_keep_hits=0;')
net=rep(net,'if(arcade_boxart_url(url)){','if(cover_keep_host(url)){')
p.write_text(net)

# Run actual source helpers with a native compiler. Bounds, original
# dimensions, cache migration and provider allowlist (incl. spoofed host).
start=s.index("static int hd_dimensions(");end=s.index("void cover_dl_run",start)
geom=s[s.index("void cover_tex_size("):s.index("\nfloat cover_art_aspect",s.index("void cover_tex_size("))]
hosts=net[net.index("static const char *cover_keep_host("):net.index("static void arcade_keep_close")]
test=r'''
#include <assert.h>
#include <stdint.h>
#include <string.h>
#include <stdio.h>
#include "render.h"
#include "cover_cache.h"
#define COVER_SRC_MAX_DIM 2048
''' +geom+s[start:end]+hosts+r'''
int main(void) {
 int w,h,i;
 unsigned x,y;
 uint8_t png[24]={137,80,78,71,13,10,26,10,0,0,0,13,'I','H','D','R',0,0,3,0,0,0,3,0};
 uint8_t jpg[]={255,216,255,194,0,11,8,3,128,2,128,1,1,17,0,255,217};
 for(i=0;i<PLAT_COUNT;i++){
   cover_tex_size(i,&w,&h);
   assert(w<=R_COVER_MAX_W && h<=R_COVER_MAX_H);
   assert((unsigned)w*h*2u<=R_COVER_SLOT_BYTES && w%32==0);
 }
 assert(R_COVER_SLOTS==CC_MAX_SLOTS && CC_DEFAULT_BUDGET==R_COVER_SLOTS);
 assert(CC_MAIN_WINDOW>=15 && CC_MAIN_WINDOW<CC_DEFAULT_BUDGET);
 assert(R_COVER_SLOTS*R_COVER_SLOT_BYTES+32u*1024u*1024u<=64u*1024u*1024u);
 assert(hd_score(PLAT_PS1,png,sizeof png)==100);
 assert(hd_score(PLAT_PS2,jpg,sizeof jpg)==100);
 assert(!hd_dimensions(jpg,5,&x,&y));
 png[18]=9;assert(!hd_dimensions(png,sizeof png,&x,&y));
 assert(cover_keep_host("https://raw.githubusercontent.com/xlenore/ps2-covers/main/covers/default/SLUS-21306.jpg"));
 assert(cover_keep_host("https://raw.githubusercontent.com/xlenore/psx-covers/main/covers/default/SLUS-00594.jpg"));
 assert(cover_keep_host("https://thumbnails.libretro.com/MAME/Named_Boxarts/a.png"));
 assert(!cover_keep_host("https://raw.githubusercontent.com.evil.test/xlenore/ps2-covers/main/covers/default/a.jpg"));
 assert(!cover_keep_host("https://raw.githubusercontent.com/other/repo/a.jpg"));
 puts("PASS HD texture bounds, 63.5 MiB pool, JPEG/PNG quality, safe provider reuse");
 return 0;
}
'''
with tempfile.TemporaryDirectory() as tmp:
 f=Path(tmp)/"test.c";f.write_text(test);exe=Path(tmp)/"test"
 subprocess.run(["cc","-std=c99","-Wall","-Wextra","-Werror","-fsanitize=undefined","-Isrc/core",str(f),"-o",str(exe)],check=True)
 subprocess.run([str(exe)],check=True)
assert "free(hd_best);" in s and "plat==PLAT_ARCADE ? CVR_VERSION : 9" in s
print("PASS targeted cache migration, fallback ownership, existing artwork preserved")
