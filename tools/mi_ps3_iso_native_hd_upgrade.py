#!/usr/bin/env python3
"""Strictly PS3 ISO native HD front cover upgrade; preserve legacy shared art."""
from pathlib import Path
import subprocess,tempfile
def rep(s,a,b,n=1):
    assert s.count(a)==n,(a[:100],s.count(a),n)
    return s.replace(a,b)
def edit(path,fn):
    p=Path(path);p.write_text(fn(p.read_text()))

edit("src/core/coverart.h",lambda s:rep(rep(s,
    "    int (*remove)(void *ctx, const char *path);",
    "    int (*remove)(void *ctx, const char *path);\n    /* Publish a validated PS3 ISO HD cover from a staging file. */\n    int (*publish_iso_cover)(void *ctx,const char *from,const char *to);"),
    "    volatile int state;          /* DL_* */",
    "    int iso_hd_replaced;         /* only an improved PS3 ISO cover */\n    volatile int state;          /* DL_* */"))
edit("src/ps3/ps3_covers.c",lambda s:rep(rep(s,
    "static int io_remove(void *ctx,",
    '''static int io_publish_iso_cover(void *ctx,const char *from,const char *to)
{
    (void)ctx;
    /* Same internal volume, a single atomic rename; legacy art is untouched. */
    return sysLv2FsRename(from,to);
}
static int io_remove(void *ctx,'''),
    "    io.remove = io_remove;","    io.remove = io_remove;\n    io.publish_iso_cover = io_publish_iso_cover;"))

p=Path("src/core/coverart.c");s=p.read_text()
# Key per ISO path, not shared TITLE_ID or a manually named artwork file.
# New cache namespace prevents a concurrently running old load from
# recreating a stale processed texture after the upgrade.
helper=r'''
#define PS3_ISO_HD_DIR COVER_DL_DIR "/ps3iso_hd"
static int ps3_iso_only(int plat,int is_dir,const char *path)
{
    return plat==PLAT_PS3 && !is_dir && path &&
           (sf_ends_with_i(path,".iso") || sf_ends_with_i(path,".iso.0") ||
            sf_ends_with_i(path,".ntfs[PS3ISO]"));
}
static void ps3_iso_hd_base(const char *path,char *out,size_t cap)
{
    char key[COVER_PATH_MAX];
    const char *last;
    cover_cache_stem("",PLAT_PS3,path,0,key,sizeof(key));
    last=strrchr(key,'/');
    snprintf(out,cap,"%s/%s",PS3_ISO_HD_DIR,last?last+1:key);
}
static int ps3_iso_hd_existing(const CoverIO *io,const char *path,char *out,size_t cap)
{
    char base[COVER_PATH_MAX];
    if(!io->is_file)return 0;
    ps3_iso_hd_base(path,base,sizeof(base));
    snprintf(out,cap,"%s.jpg",base);
    if(io->is_file(io->ctx,out))return 1;
    snprintf(out,cap,"%s.png",base);
    if(io->is_file(io->ctx,out))return 1;
    out[0]=0;
    return 0;
}
'''
anchor="/* ------------------------------------------------------------------ */\n/* Image processing"
assert s.count(anchor)==1
s=s.replace(anchor,helper+"\n"+anchor)
s=rep(s,"    int nc, c, e, pass, ok = 0, had_movie_art = 0;",
    "    int nc, c, e, pass, ok = 0, had_movie_art = 0;\n    char iso_hd_file[COVER_PATH_MAX]=\"\";\n    int iso_hd=ps3_iso_only(j->plat,j->is_dir,j->path) &&\n        ps3_iso_hd_existing(&L->io,j->path,iso_hd_file,sizeof(iso_hd_file));")
s=rep(s,"        cover_cache_stem(L->io.cache_dir, j->plat, j->path, j->size, stem, sizeof(stem));",
    "        cover_cache_stem(L->io.cache_dir, j->plat, j->path, j->size, stem, sizeof(stem));\n        if(iso_hd)sf_strlcat(stem,\".iso_hd\",sizeof(stem));")
# Add preferred candidate only in loader, never global cover_candidates.
# Explicit low-quality legacy image remains as fallback and is never deleted.
s=rep(s,"    nc = cover_candidates(j->plat, j->path, j->is_dir, id, L->dir_ok, cand, COVER_MAX_CANDS);",
    '''    nc = cover_candidates(j->plat, j->path, j->is_dir, id, L->dir_ok, cand, COVER_MAX_CANDS);
    if(iso_hd && nc<COVER_MAX_CANDS) {
        char base[COVER_PATH_MAX];
        ps3_iso_hd_base(j->path,base,sizeof(base));
        memmove(cand+1,cand,(size_t)nc*sizeof(*cand));
        sf_strlcpy(cand[0].base,base,sizeof(cand[0].base));
        nc++;
    }''')
# Do not cache a fallback under the new namespace if the HD file failed
# to decode. This preserves a valid old image without poisoning HD cache.
s=rep(s,"        if (ok) {\n            snprintf(f, sizeof(f), \"%s.cvr\", stem);",
    "        if (ok && (!iso_hd || !strncmp(src,iso_hd_file,strlen(iso_hd_file)))) {\n            snprintf(f, sizeof(f), \"%s.cvr\", stem);")
s=rep(s,"        } else {\n            unsigned char y[3];",
    "        } else if(!iso_hd) {\n            unsigned char y[3];")
# Use HQ front cover endpoint, no full wrap/3D, no synthetic enlargement.
upgrade=r'''
static int ps3_native_hd(unsigned w,unsigned h)
{
    return w>=640 && h>=850 && w<=COVER_SRC_MAX_DIM && h<=COVER_SRC_MAX_DIM &&
           w*100u>=h*55u && w*100u<=h*95u;
}
static unsigned ps3_iso_quality(unsigned w,unsigned h)
{
    unsigned a=w*100u/640u,b=h*100u/850u;
    return a<b?a:b;
}
static int ps3_iso_hq_urls(const char *id,char out[][COVER_URL_MAX],int max)
{
    const char *r[3];char norm[16];int n=0,k=0,i;
    if(!title_normalize_id(id,strlen(id),norm,sizeof(norm)))return 0;
    switch(norm[2]) {
    case 'E':r[k++]="EN";r[k++]="ES";r[k++]="US";break;
    case 'J':r[k++]="JA";r[k++]="US";break;
    case 'K':r[k++]="KO";r[k++]="US";break;
    case 'A':case 'H':r[k++]="ZH";r[k++]="US";break;
    default:r[k++]="US";r[k++]="EN";break;
    }
    for(i=0;i<k && n<max;i++)
        snprintf(out[n++],COVER_URL_MAX,"https://art.gametdb.com/ps3/coverHQ/%s/%s.jpg",r[i],norm);
    return n;
}
/* Return 1 only after a real higher-resolution decoded cover is published.
 * Missing or unreadable legacy artwork does not block a valid HQ image.
 * An existing manually modified game is never matched to vanilla art. */
static int ps3_iso_try_hd(CoverDl *d,CoverDlItem *it,uint8_t *buf)
{
    const CoverIO *io=d->io;
    CoverCand cand[3];char f[COVER_PATH_MAX+16],base[COVER_PATH_MAX],temp[COVER_PATH_MAX+16];
    char urls[3][COVER_URL_MAX],loc[COVER_URL_MAX],url[COVER_URL_MAX];
    unsigned oldw=0,oldh=0,w,h,oldq=0;
    uint32_t len=0;int nc,c,e,n,u,st,hops,png,have=0;
    if(!ps3_iso_only(it->plat,it->is_dir,it->path) || !io->read_at ||
       !io->is_file || !io->write_file || !io->remove || !io->mkdir ||
       !io->decode || !io->publish_iso_cover || !id_ok(it->id) ||
       cover_name_is_custom(it->path) || d->cancel)return 0;
    /* An already validated per-ISO replacement is reused across launches. */
    if(ps3_iso_hd_existing(io,it->path,f,sizeof(f)))return 0;
    nc=cover_candidates(it->plat,it->path,it->is_dir,it->id,NULL,cand,3);
    for(c=0;c<nc && !have;c++)for(e=0;e<SF_ARRAY_LEN(k_exts);e++){
        int nr;
        snprintf(f,sizeof(f),"%s%s",cand[c].base,k_exts[e]);
        if(!io->is_file(io->ctx,f))continue;
        nr=io->read_at(io->ctx,f,0,buf,COVER_DL_MAX_BYTES);
        if(nr>0 && hd_dimensions(buf,(uint32_t)nr,&oldw,&oldh)) {
            oldq=ps3_iso_quality(oldw,oldh);have=1;break;
        }
    }
    if(have && ps3_native_hd(oldw,oldh))return 0;
    n=ps3_iso_hq_urls(it->id,urls,3);
    for(u=0;u<n && !d->cancel;u++){
        uint8_t *rgba=NULL;int dw=0,dh=0,rc;
        sf_strlcpy(url,urls[u],sizeof(url));
        len=0;st=0;
        for(hops=0;hops<3 && !d->cancel;hops++){
            loc[0]=0;
            st=d->http(d->http_ctx,url,buf,COVER_DL_MAX_BYTES,&len,loc,sizeof(loc));
            if((st==301||st==302||st==303||st==307||st==308) &&
                !strncmp(loc,"https://",8)){sf_strlcpy(url,loc,sizeof(url));continue;}
            break;
        }
        if(st!=200 || len<=64 || len>COVER_DL_MAX_BYTES || !is_image(buf,len,&png) ||
           !hd_dimensions(buf,len,&w,&h) || !ps3_native_hd(w,h) ||
           ps3_iso_quality(w,h)<=oldq || d->cancel)continue;
        io->mkdir(io->ctx,PS3_ISO_HD_DIR);
        ps3_iso_hd_base(it->path,base,sizeof(base));
        snprintf(f,sizeof(f),"%s.%s",base,png?"png":"jpg");
        snprintf(temp,sizeof(temp),"%s.stage.%s",base,png?"png":"jpg");
        if(io->write_file(io->ctx,temp,buf,len,"",0)!=0){io->remove(io->ctx,temp);continue;}
        rc=io->decode(io->ctx,temp,&dw,&dh,&rgba);
        if(!rgba)rc=-1;
        free(rgba);
        if(rc || dw<=0 || dh<=0 || !ps3_native_hd((unsigned)dw,(unsigned)dh) || d->cancel ||
           io->publish_iso_cover(io->ctx,temp,f)!=0){
            io->remove(io->ctx,temp);continue;
        }
        it->iso_hd_replaced=1;
        log_printf("covers: PS3 ISO HD %s old=%ux%u new=%ux%u path=%s",
                   it->id,oldw,oldh,w,h,f);
        return 1;
    }
    return 0;
}
'''
s=rep(s,"void cover_dl_run(CoverDl *d)\n",upgrade+"\nvoid cover_dl_run(CoverDl *d)\n")
anchor="        /* A name-matched manual cover counts even when a CUE has no ID."
s=rep(s,anchor,'''        if(ps3_iso_only(it->plat,it->is_dir,it->path)) {
            char hd[COVER_PATH_MAX];
            if(ps3_iso_hd_existing(io,it->path,hd,sizeof(hd))) {
                it->state=DL_HAVE;d->n_have++;goto next;
            }
            if(ps3_iso_try_hd(d,it,buf)) {
                it->state=DL_GOT;d->n_got++;streak=0;goto next;
            }
        }
'''+anchor)
# Do not invalidate another platform or an unrelated folder game's cache.
p.write_text(s)

# Reuse the existing cover-cache GPU fence. Wait for an in-flight load
# of this game to finish before discarding it. Do not drop any other slot.
edit("src/core/cover_cache.h",lambda s:rep(s,
    "void cc_forget(CoverCache *cc, int tab, int index);",
    "void cc_forget(CoverCache *cc, int tab, int index);\nint cc_refresh_iso_hd(CoverCache *cc,int tab,int index);"))
edit("src/core/cover_cache.c",lambda s:rep(s,
    "int cc_lookup(CoverCache *cc, int tab, int index)",
    '''int cc_refresh_iso_hd(CoverCache *cc,int tab,int index)
{
    int i;
    if(tab!=PLAT_PS3)return 1;
    i=find(cc,tab,index);
    if(i<0)return 1;
    if(cc->slot[i].state==CC_LOADING)return 0;
    cc->slot[i].state=CC_EMPTY;
    cc->slot[i].tab=-1;cc->slot[i].index=-1;cc->slot[i].tex=-1;
    /* free_at deliberately preserved */
    return 1;
}

int cc_lookup(CoverCache *cc, int tab, int index)'''))
edit("src/core/app.c",lambda s:rep(s,
    '''            for (k = 0; k < gl->count; k++)
                if (strcmp(lib_path(a->lib, &gl->games[k]), it->path) == 0) { cc_forget(&a->covers, it->plat, k); break; }''',
    '''            for (k = 0; k < gl->count; k++)
                if (strcmp(lib_path(a->lib, &gl->games[k]), it->path) == 0) {
                    if(it->iso_hd_replaced && it->plat==PLAT_PS3) {
                        if(!cc_refresh_iso_hd(&a->covers,it->plat,k))return;
                    } else cc_forget(&a->covers,it->plat,k);
                    break;
                }'''))
# Known HQ front path only. Existing connection lock and fallback stay unchanged.
edit("src/ps3/ps3_webman.c",lambda s:rep(s,
    'if(!strncmp(path,"ps3/cover/",10) || !strncmp(path,"ps3/coverM/",11))',
    'if(!strncmp(path,"ps3/cover/",10) || !strncmp(path,"ps3/coverM/",11) || !strncmp(path,"ps3/coverHQ/",12))'))

# Native tests use the real scoped predicates, quality checks and cache
# refresh implementation. Compile the whole new downloader in full build.
start=s.index("static int ps3_native_hd(");end=s.index("/* Return 1 only after",start)
scope=s[s.index("static int ps3_iso_only("):s.index("static void ps3_iso_hd_base(")]
test=r'''
#include <assert.h>
#include <stdio.h>
#include <string.h>
#include "coverart.h"
#include "cover_cache.h"
#include "util.h"
#include "title.h"
''' +scope+s[start:end]+r'''
int main(void) {
    CoverCache cc;char u[3][COVER_URL_MAX];CcSlot *slot;
    assert(ps3_iso_only(PLAT_PS3,0,"/dev_hdd0/PS3ISO/A.iso"));
    assert(ps3_iso_only(PLAT_PS3,0,"/dev_usb000/PS3ISO/A.ISO.0"));
    assert(ps3_iso_only(PLAT_PS3,0,"/dev_hdd0/tmp/wmtmp/A.ntfs[PS3ISO]"));
    assert(!ps3_iso_only(PLAT_PS3,1,"/dev_hdd0/GAMES/A.iso"));
    assert(!ps3_iso_only(PLAT_PS3,0,"/dev_hdd0/GAMES/A"));
    assert(!ps3_iso_only(PLAT_PS2,0,"A.iso"));
    assert(!ps3_iso_only(PLAT_PS1,0,"A.iso"));
    assert(!ps3_iso_only(PLAT_BDISO,0,"A.iso"));
    assert(!ps3_iso_only(PLAT_SNES,0,"A.iso"));
    assert(!ps3_iso_only(PLAT_ARCADE,0,"A.iso"));
    assert(ps3_native_hd(640,900));assert(ps3_native_hd(768,1100));
    assert(!ps3_native_hd(320,448));assert(!ps3_native_hd(1600,1000));
    assert(!ps3_native_hd(4096,4096));
    assert(ps3_iso_quality(768,1100)>ps3_iso_quality(320,448));
    assert(ps3_iso_hq_urls("BLUS30480",u,3)==2 && strstr(u[0],"/coverHQ/US/"));
    assert(ps3_iso_hq_urls("BLES01807",u,3)==3 && strstr(u[1],"/coverHQ/ES/"));
    cc_init(&cc,24,NULL,NULL);
    slot=&cc.slot[0];slot->state=CC_LOADING;slot->tab=PLAT_PS3;slot->index=4;slot->free_at=18;
    assert(!cc_refresh_iso_hd(&cc,PLAT_PS3,4));assert(slot->state==CC_LOADING);
    slot->state=CC_READY;assert(cc_refresh_iso_hd(&cc,PLAT_PS3,4));
    assert(slot->state==CC_EMPTY && slot->free_at==18);
    slot->state=CC_READY;slot->tab=PLAT_PS2;slot->index=4;
    assert(cc_refresh_iso_hd(&cc,PLAT_PS2,4)&&slot->state==CC_READY);
    puts("PASS ISO scope, native dimensions, HQ source, GPU-safe targeted refresh");
    return 0;
}
'''
with tempfile.TemporaryDirectory() as tmp:
 f=Path(tmp)/"test.c";f.write_text(test);exe=Path(tmp)/"test"
 subprocess.run(["cc","-std=c99","-Wall","-Wextra","-Werror","-fsanitize=undefined","-Isrc/core",str(f),"src/core/util.c","src/core/title.c","src/core/cover_cache.c","-lm","-o",str(exe)],check=True)
 subprocess.run([str(exe)],check=True)
assert 'io->publish_iso_cover(io->ctx,temp,f)' in s
assert 'sf_strlcat(stem,".iso_hd"' in s
assert 'ps3_iso_try_hd(d,it,buf)' in s
print("PASS isolated per-ISO source and processed-cache namespaces; old artwork retained")
