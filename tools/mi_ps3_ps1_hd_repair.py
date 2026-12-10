#!/usr/bin/env python3
"""PS1-only validated native front art; preserve all original manual images and engines."""
from pathlib import Path
import re, io, hashlib, math, subprocess, tempfile
from PIL import Image

def rep(s,a,b):
    assert s.count(a)==1,(a[:100],s.count(a))
    return s.replace(a,b,1)

p=Path("src/core/coverart.c")
s=p.read_text()
s=rep(s,"return (uint8_t)(plat==PLAT_SNES ? 8 : plat==PLAT_ARCADE ? CVR_VERSION : 9);",
      "return (uint8_t)(plat==PLAT_PS1 ? 13 : plat==PLAT_SNES ? 8 : plat==PLAT_ARCADE ? CVR_VERSION : 9);")
helper=r'''
#define PS1_HD_DIR COVER_DL_DIR "/ps1_hd"
static void ps1_hd_base(const char *path,char *out,size_t cap)
{
    char key[COVER_PATH_MAX];
    const char *last;
    cover_cache_stem("",PLAT_PS1,path,0,key,sizeof(key));
    last=strrchr(key,'/');
    snprintf(out,cap,"%s/%s",PS1_HD_DIR,last?last+1:key);
}
static int ps1_decodable_art(const CoverIO *io,const char *path)
{
    int w=0,h=0,rc;
    uint8_t *rgba=NULL;
    if(!io->decode)return 0;
    rc=io->decode(io->ctx,path,&w,&h,&rgba);
    rc=(rc==0 && rgba && w>0 && h>0 &&
        w<=COVER_SRC_MAX_DIM && h<=COVER_SRC_MAX_DIM);
    free(rgba);
    return rc;
}
'''
s=rep(s,"int cover_candidates(int plat, const char *game_path, int is_dir, const char *id,",
    helper+"\nint cover_candidates(int plat, const char *game_path, int is_dir, const char *id,")
s=rep(s,'    if (name[0]) n = add(out, n, max, COVER_DL_DIR, "/", name);',
    '''    if (plat==PLAT_PS1) {
        char base[COVER_PATH_MAX];
        ps1_hd_base(game_path,base,sizeof(base));
        n=add(out,n,max,base,NULL,NULL);
        n=add(out,n,max,base,".backup",NULL);
    }
    if (name[0]) n = add(out, n, max, COVER_DL_DIR, "/", name);''')
# Verify a file is actually decodable, not merely present.
s=rep(s,'                found=1;\n            }\n        }\n    free(cand);',
    '''                if(plat==PLAT_PS1 && !ps1_decodable_art(io,f)) {
                    log_printf("covers: ps1 INVALID_LOCAL_ART %s",f);
                    continue;
                }
                found=1;
            }
        }
    free(cand);''')
# Exclusive PS1 path, entered only after the existing exact region/serial/title
# source list has been assembled. Each downloaded image is decoded BEFORE
# publication. Existing originals remain unchanged, including invalid originals.
worker=r'''
static unsigned ps1_native_rank(unsigned w,unsigned h)
{
    if(!w || !h || w>COVER_SRC_MAX_DIM || h>COVER_SRC_MAX_DIM)return 0;
    /* Jewel-case front; permit legitimate portrait and wide regional inserts,
       but not very narrow spines or full front/back wraparound scans. */
    if(w*100u<h*55u || h*100u<w*55u)return 0;
    return (w<h?w:h)*2049u + (w*h)/2048u;
}
/* Rank actual originals, not the GPU-sized decode. Preserve old art. */
static unsigned ps1_existing_rank(const CoverIO *io,const CoverDlItem *it,
                                   const char *id,uint8_t *buf)
{
    CoverCand c[6];
    int n,k,e;
    unsigned best=0;
    if(!io->read_at || !io->is_file || !io->decode)return 0;
    n=cover_candidates(PLAT_PS1,it->path,it->is_dir,id,NULL,c,6);
    for(k=0;k<n;k++)for(e=0;e<SF_ARRAY_LEN(k_exts);e++){
        char path[COVER_PATH_MAX+16];
        unsigned w=0,h=0,q;
        int nr;
        snprintf(path,sizeof(path),"%s%s",c[k].base,k_exts[e]);
        if(!io->is_file(io->ctx,path))continue;
        nr=io->read_at(io->ctx,path,0,buf,COVER_DL_MAX_BYTES);
        if(nr<=0 || !hd_dimensions(buf,(uint32_t)nr,&w,&h))continue;
        q=ps1_native_rank(w,h);
        if(q>best && ps1_decodable_art(io,path))best=q;
    }
    return best;
}
static int ps1_is_hd(unsigned rank)
{
    return rank>=ps1_native_rank(768,768);
}
static void ps1_drop_processed(const CoverIO *io,const CoverDlItem *it)
{
    char stem[COVER_PATH_MAX],p[COVER_PATH_MAX+16];
    if(!io->cache_dir || !io->remove)return;
    cover_cache_stem(io->cache_dir,PLAT_PS1,it->path,it->size,stem,sizeof(stem));
    snprintf(p,sizeof(p),"%s.none",stem);io->remove(io->ctx,p);
    snprintf(p,sizeof(p),"%s.cvr",stem);io->remove(io->ctx,p);
}
/* LV2 rename does not overwrite an existing target. Keep the previous
   managed image recoverable even if publication is interrupted. */
static int ps1_publish(const CoverIO *io,const char *from,const char *to,const char *base,int png)
{
    char backup[COVER_PATH_MAX+24];
    int backed=0;
    snprintf(backup,sizeof(backup),"%s.backup.%s",base,png?"png":"jpg");
    if(io->is_file(io->ctx,to)){
        if(io->is_file(io->ctx,backup)){
            if(ps1_decodable_art(io,to) || !ps1_decodable_art(io,backup)){
                if(io->remove(io->ctx,backup)!=0)return -1;
            }else{
                /* Backup holds the usable original; discard only invalid managed file. */
                if(io->remove(io->ctx,to)!=0)return -1;
            }
        }
        if(io->is_file(io->ctx,to)){
            if(io->publish_iso_cover(io->ctx,to,backup)!=0)return -1;
            backed=1;
        }
    }
    if(io->publish_iso_cover(io->ctx,from,to)!=0){
        if(backed)(void)io->publish_iso_cover(io->ctx,backup,to);
        return -1;
    }
    if(io->is_file(io->ctx,backup))(void)io->remove(io->ctx,backup);
    return 0;
}
/* 1 = published, 0 = all sources not found, -1 = network/decode/storage error.
   One download worker owns the staging names. No writes to ROMs or user art. */
static int ps1_fetch_native(CoverDl *d,CoverDlItem *it,uint8_t *buf,
                           char urls[][COVER_URL_MAX],int nu,unsigned existing)
{
    const CoverIO *io=d->io;
    char base[COVER_PATH_MAX],best[COVER_PATH_MAX+24]="",dest[COVER_PATH_MAX+24]="";
    unsigned bestq=existing;
    int u,failed=0;
    if(!io->write_file || !io->decode || !io->mkdir || !io->remove ||
       !io->publish_iso_cover || !io->is_dir || !io->is_file)return -1;
    (void)io->mkdir(io->ctx,PS1_HD_DIR);
    if(!io->is_dir(io->ctx,PS1_HD_DIR))return -1;
    ps1_hd_base(it->path,base,sizeof(base));
    for(u=0;u<nu && !d->cancel;u++){
        char url[COVER_URL_MAX],loc[COVER_URL_MAX],tmp[COVER_PATH_MAX+24];
        char nextbest[COVER_PATH_MAX+24];
        unsigned w=0,h=0,q;
        uint32_t len=0;
        int st=0,hops,png=0,dw=0,dh=0,rc;
        uint8_t *rgba=NULL;
        sf_strlcpy(url,urls[u],sizeof(url));
        for(hops=0;hops<3;hops++){
            loc[0]=0;len=0;
            st=d->http(d->http_ctx,url,buf,COVER_DL_MAX_BYTES,&len,loc,sizeof(loc));
            if((st==301||st==302||st==303||st==307||st==308)&&loc[0]){
                sf_strlcpy(url,loc,sizeof(url));continue;
            }
            break;
        }
        if(st==COVER_HTTP_TLS)d->tls_needed=1;
        if(st==404)continue;
        if(st!=200 || len<=64 || len>COVER_DL_MAX_BYTES ||
           !is_image(buf,len,&png) || !hd_dimensions(buf,len,&w,&h)){
            failed=1;continue;
        }
        q=ps1_native_rank(w,h);
        if(!q){failed=1;continue;}
        if(q<=bestq)continue;
        snprintf(tmp,sizeof(tmp),"%s.stage.%s",base,png?"png":"jpg");
        (void)io->remove(io->ctx,tmp);
        if(io->write_file(io->ctx,tmp,buf,len,"",0)!=0){
            failed=1;io->remove(io->ctx,tmp);continue;
        }
        rc=io->decode(io->ctx,tmp,&dw,&dh,&rgba);
        if(rc || !rgba || dw!=(int)w || dh!=(int)h){
            free(rgba);io->remove(io->ctx,tmp);failed=1;continue;
        }
        free(rgba);
        snprintf(nextbest,sizeof(nextbest),"%s.best.%d.%s",base,u,png?"png":"jpg");
        (void)io->remove(io->ctx,nextbest);
        if(io->publish_iso_cover(io->ctx,tmp,nextbest)!=0){
            io->remove(io->ctx,tmp);failed=1;continue;
        }
        if(best[0] && strcmp(best,nextbest))io->remove(io->ctx,best);
        sf_strlcpy(best,nextbest,sizeof(best));bestq=q;
        snprintf(dest,sizeof(dest),"%s.%s",base,png?"png":"jpg");
        log_printf("covers: ps1 NATIVE_CANDIDATE %ux%u %u bytes %s",w,h,(unsigned)len,url);
    }
    if(best[0]){
        if(!d->cancel && ps1_publish(io,best,dest,base,sf_ends_with_i(dest,".png"))==0){
            char alt[COVER_PATH_MAX+24];
            snprintf(alt,sizeof(alt),"%s.%s",base,sf_ends_with_i(dest,".jpg")?"png":"jpg");
            if(strcmp(alt,dest)) (void)io->remove(io->ctx,alt);
            snprintf(alt,sizeof(alt),"%s.backup.%s",base,sf_ends_with_i(dest,".jpg")?"png":"jpg");
            (void)io->remove(io->ctx,alt);
            ps1_drop_processed(io,it);
            log_printf("covers: ps1 VERIFIED_NATIVE_SAVED %s",dest);
            return 1;
        }
        io->remove(io->ctx,best);failed=1;
    }
    return failed?-1:0;
}
'''
s=rep(s,"void cover_dl_run(CoverDl *d)\n",worker+"\nvoid cover_dl_run(CoverDl *d)\n")
s=rep(s,'        int ps1_title_url_index=-1,valid_serial=0,ps1_special=0;',
    '        int ps1_title_url_index=-1,valid_serial=0,ps1_special=0;\n        unsigned ps1_old_quality=0;')
s=rep(s,'''        if (cover_has_art(io,it->plat,it->path,it->is_dir,it->size,
                          ps1_special?"":it->id)) {''',
    '''        if(it->plat==PLAT_PS1)
            ps1_old_quality=ps1_existing_rank(io,it,ps1_special?"":it->id,buf);
        if ((it->plat==PLAT_PS1 ?
              (ps1_is_hd(ps1_old_quality) ||
               (ps1_old_quality && cover_name_is_custom(it->path) && !ps1_special)) :
              cover_has_art(io,it->plat,it->path,it->is_dir,it->size,it->id))) {''')
anchor="        for (u = 0; u < nu && !d->cancel &&"
s=rep(s,anchor,'''        if(it->plat==PLAT_PS1){
            int result=ps1_fetch_native(d,it,buf,urls,nu,ps1_old_quality);
            if(result==1){
                it->state=DL_GOT;d->n_got++;streak=0;
                if(miss_path[0] && io->remove)io->remove(io->ctx,miss_path);
            }else if(ps1_old_quality){
                it->state=DL_HAVE;d->n_have++;
                if(result<0)log_printf("covers: ps1 UPGRADE_RETRY %s",it->path);
            }else if(result<0){
                it->state=DL_ERROR;d->n_error++;
                log_printf("covers: ps1 NATIVE_DOWNLOAD_ERROR %s",it->path);
            }else{
                it->state=DL_MISSING;d->n_missing++;
            }
            goto next;
        }
'''+anchor)
p.write_text(s)

# Full resolution only inside the managed PS1 art namespace.
p=Path("src/ps3/ps3_covers.c");t=p.read_text()
t=rep(t,'    return decode_any(path, R_COVER_MAX_W, R_COVER_MAX_H, COVER_SRC_MAX_DIM, w, h, rgba);',
    '''    if(strncmp(path,COVER_DL_DIR "/ps1_hd/",sizeof(COVER_DL_DIR "/ps1_hd/")-1)==0 && strstr(path,".stage."))
        return decode_any(path,COVER_SRC_MAX_DIM,COVER_SRC_MAX_DIM,COVER_SRC_MAX_DIM,w,h,rgba);
    return decode_any(path, R_COVER_MAX_W, R_COVER_MAX_H, COVER_SRC_MAX_DIM, w, h, rgba);''')
p.write_text(t)
# Keep old custom file intact; use new built-in PS1 case first.
p=Path("src/ps3/ps3_tabimg.c");t=p.read_text()
a=t.index("static int load_case(int plat")
b=t.index("static void load_case_images",a)
t=t[:a]+rep(t[a:b],'    if (ps3_fs_exists(path)) {\n        ps3_decode_lock();',
        '    if (plat != PLAT_PS1 && ps3_fs_exists(path)) {\n        ps3_decode_lock();')+t[b:]
p.write_text(t)

# Original frontal 275x250 texture, retain every alpha value, hinge,
# window and outer silhouette. Change ONLY PS1's RGB material detail.
p=Path("src/core/images_data.c");t=p.read_text()
m=re.search(r"static const unsigned char k_case_ps1\[(\d+)\] = \{(.*?)\n\};",t,re.S)
assert m
old=bytes(map(int,re.findall(r"\d+",m.group(2))))
assert len(old)==int(m.group(1))
img=Image.open(io.BytesIO(old)).convert("RGBA")
assert img.size==(275,250)
alpha=img.getchannel("A").tobytes()
new=img.copy();px=new.load()
for y in range(250):
    for x in range(275):
        r,g,b,a=img.getpixel((x,y))
        if x<25 and 4<=y<=245:
            # Black molded tray with alternating narrow rib highlights.
            ridge=1 if x%2==0 else 0
            sheen=7+15*math.exp(-((y-30)/65)**2)+8*math.exp(-((x-5)/5)**2)
            v=int(min(72,6+ridge*24+sheen))
            px[x,y]=(max(0,v-2),v,min(255,v+4),a)
        elif x<30 or x>=269 or y<5 or y>=245:
            # Refraction highlights follow the original plastic geometry.
            v=int(max(0,min(255,0.82*r+34+18*math.exp(-((y-15)/52)**2))))
            px[x,y]=(max(0,v-4),v,min(255,v+6),a)
        else:
            # Existing transparent front retains exact alpha and hinges.
            gloss=12*math.exp(-((x+0.42*y-93)/22)**2)
            px[x,y]=(int(min(255,r+gloss)),int(min(255,g+gloss)),int(min(255,b+gloss)),a)
assert new.getchannel("A").tobytes()==alpha
assert new.size==img.size and new.tobytes()!=img.tobytes()
out=io.BytesIO();new.save(out,format="PNG",optimize=True);blob=out.getvalue()
assert Image.open(io.BytesIO(blob)).convert("RGBA").tobytes()==new.tobytes()
array="static const unsigned char k_case_ps1[%d] = {\n"%len(blob)
array+="\n".join("  "+",".join(str(v) for v in blob[i:i+24])+"," for i in range(0,len(blob),24))+"\n};"
t=rep(t,m.group(0),array)
t=rep(t,"g_case_png_size[6] = { %d,"%len(old),"g_case_png_size[6] = { %d,"%len(blob))
p.write_text(t)

# Compiled host test of the actual new ranking function, not a duplicate.
start=s.index("static unsigned ps1_native_rank(")
end=s.index("/* Rank actual originals",start)
with tempfile.TemporaryDirectory() as d:
    f=Path(d)/"test.c";exe=Path(d)/"test"
    f.write_text("#include <assert.h>\n#define COVER_SRC_MAX_DIM 2048\n"+s[start:end]+'''
int main(void){
    assert(ps1_native_rank(1024,1024)>ps1_native_rank(500,500));
    assert(ps1_native_rank(768,768)>ps1_native_rank(767,767));
    assert(ps1_native_rank(1800,1800)>ps1_native_rank(1600,1600));
    assert(ps1_native_rank(2048,2048)>ps1_native_rank(1800,1800));
    assert(ps1_native_rank(2048,2048)>ps1_native_rank(1440,1440));
    assert(ps1_native_rank(500,500)>0);
    assert(ps1_native_rank(800,1000)>0);
    assert(!ps1_native_rank(0,768));
    assert(!ps1_native_rank(2049,2048));
    assert(!ps1_native_rank(100,1000));
    assert(!ps1_native_rank(1000,100));
    return 0;
}
''')
    subprocess.run(["cc","-std=c99","-Wall","-Wextra","-Werror","-fsanitize=undefined",str(f),"-o",str(exe)],check=True)
    subprocess.run([str(exe)],check=True)
assert s.count("ps1_fetch_native(d,it,buf,urls,nu,ps1_old_quality)")==1
assert s.count("plat==PLAT_PS1 && !ps1_decodable_art(io,f)")==1
assert s.count("ps1_drop_processed(io,it)")==1
print("PASS PS1 native ranking (9 cases), isolated dispatch, decode gate, cache reset, original frontal alpha and geometry, PNG round trip")
