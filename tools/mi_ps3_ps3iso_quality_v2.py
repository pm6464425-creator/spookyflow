#!/usr/bin/env python3
"""PS3 ISO-only coverage/quality upgrade, applied AFTER existing HD patch.
Keep all legacy art and all other platforms. No changes to render pool or engines."""
from pathlib import Path
import json, re, urllib.request, tempfile, zipfile, xml.etree.ElementTree as ET
from collections import defaultdict
from urllib.parse import quote
import subprocess

def one(s,a,b):
    assert s.count(a)==1,(a[:100],s.count(a))
    return s.replace(a,b,1)

# Compile a compact, exact-title, platform-filtered LaunchBox front-art index
# into EBOOT. No scraping on console, no API key, no new installed resources.
# The build must not rely on this external optional index to compile.
def get(url,limit):
    req=urllib.request.Request(url,headers={"User-Agent":"MI PS3 cover index builder"})
    with urllib.request.urlopen(req,timeout=45) as r:
        data=r.read(limit+1)
    if len(data)>limit: raise ValueError("oversized metadata")
    return data

def key(s):
    return re.sub(r"[^a-z0-9]","",s.lower())

def build_index():
    titles=defaultdict(set); games=defaultdict(set); images=defaultdict(list)
    raw=get("https://raw.githubusercontent.com/aldostools/Resources/main/titleid.txt",8*1024*1024)
    for line in raw.decode("utf-8-sig",errors="replace").splitlines():
        m=re.match(r"^([BN][A-Z]{3}[0-9]{5})\s+(.+)$",line)
        if m: titles[key(m[2])].add(m[1])
    with tempfile.TemporaryDirectory() as d:
        zpath=Path(d)/"metadata.zip"
        zpath.write_bytes(get("https://gamesdb.launchbox-app.com/Metadata.zip",256*1024*1024))
        with zipfile.ZipFile(zpath) as z:
            name=next(n for n in z.namelist() if n.lower().endswith("metadata.xml"))
            if z.getinfo(name).file_size>1024*1024*1024: raise ValueError("XML too large")
            def records():
                with z.open(name) as fp:
                    context=ET.iterparse(fp,events=("start","end"))
                    _,root=next(context)
                    for event,e in context:
                        if event=="end" and e.tag in ("Game","GameImage","AlternateName"):
                            yield e
                            e.clear();root.clear()
            for e in records():
                if e.tag=="Game" and (e.findtext("Platform") or "").lower()=="sony playstation 3":
                    ident=e.findtext("DatabaseID") or e.findtext("DatabaseId")
                    title=e.findtext("Name") or ""
                    if ident and key(title): games[key(title)].add(ident)
            ids={i for v in games.values() for i in v}
            for e in records():
                if e.tag!="GameImage":continue
                ident=e.findtext("DatabaseID") or e.findtext("DatabaseId")
                if ident not in ids or e.findtext("Type")!="Box - Front":continue
                f=e.findtext("FileName") or ""
                if not re.fullmatch(r"[A-Za-z0-9_. /-]+\.(?:jpg|jpeg|png)",f,re.I) or ".." in f or f.startswith("/"):continue
                region=(e.findtext("Region") or "").lower()
                rank={"north america":0,"united states":0,"europe":1,"spain":2,"world":3,"japan":4}.get(region,5)
                images[ident].append((rank,quote(f,safe="/")))
    rows={}
    for title,ids in games.items():
        if len(ids)!=1:continue
        opts=sorted(set(images[next(iter(ids))]))
        if not opts:continue
        # Two different front-art files; the console verifies actual dimensions.
        files=list(dict.fromkeys(f for _,f in opts))[:2]
        for ident in titles.get(title,set()): rows[ident]=files
        rows["T:"+title]=files
    return rows

try:
    rows=build_index()
    print("LaunchBox exact PS3 index rows",len(rows))
except Exception as ex:
    print("Optional LaunchBox metadata unavailable:",repr(ex))
    rows={}
# Use direct serial providers regardless of optional catalogue availability.
# Include zero sentinel; exact keys only. Generated C uses ASCII-escaped JSON.
with Path("src/core/ps3_cover_index.inc").open("w") as f:
    for k,files in sorted(rows.items()):
        if len(k)>250 or any(len(p)>350 for p in files):continue
        f.write("{"+json.dumps(k)+","+json.dumps(files[0])+","+json.dumps(files[1] if len(files)>1 else "")+"},\n")
    f.write("{NULL,NULL,NULL}\n")

p=Path("src/core/coverart.c");s=p.read_text()
# Preserve previously downloaded originals; V2 output is a separate namespace.
s=one(s,'#define PS3_ISO_HD_DIR COVER_DL_DIR "/ps3iso_hd"','#define PS3_ISO_HD_DIR COVER_DL_DIR "/ps3iso_hd"\n#define PS3_ISO_V2_DIR COVER_DL_DIR "/ps3iso_hd_v2"')
s=one(s,'    snprintf(out,cap,"%s/%s",PS3_ISO_HD_DIR,last?last+1:key);','    snprintf(out,cap,"%s/%s",PS3_ISO_HD_DIR,last?last+1:key);')
# Above assertion pins old path; insert lookup before old one.
s=one(s,'    ps3_iso_hd_base(path,base,sizeof(base));\n    snprintf(out,cap,"%s.jpg",base);',
'''    ps3_iso_hd_base(path,base,sizeof(base));
    {
        char v2[COVER_PATH_MAX];
        const char *leaf=strrchr(base,'/');
        snprintf(v2,sizeof(v2),"%s/%s",PS3_ISO_V2_DIR,leaf?leaf+1:base);
        snprintf(out,cap,"%s.jpg",v2);
        if(io->is_file(io->ctx,out))return 1;
        snprintf(out,cap,"%s.png",v2);
        if(io->is_file(io->ctx,out))return 1;
    }
    snprintf(out,cap,"%s.jpg",base);''')
# Loader: use the actual selected path and fingerprint the source header.
# Stale legacy processed textures cannot mask new files. No global cache wipe.
s=one(s,'        if(iso_hd)sf_strlcat(stem,".iso_hd",sizeof(stem));',
'''        if(iso_hd){
            unsigned char hdr[4096];unsigned hash=2166136261u;int nr=0,z;
            char suffix[32];
            if(L->io.read_at)nr=L->io.read_at(L->io.ctx,iso_hd_file,0,hdr,sizeof(hdr));
            for(z=0;z<nr && z<(int)sizeof(hdr);z++)hash=(hash^hdr[z])*16777619u;
            snprintf(suffix,sizeof(suffix),".iso_v2_%08x",hash);
            sf_strlcat(stem,suffix,sizeof(stem));
        }''')
s=one(s,'        ps3_iso_hd_base(j->path,base,sizeof(base));',
'''        size_t bn=strlen(iso_hd_file);
        sf_strlcpy(base,iso_hd_file,sizeof(base));
        if(bn>4 && bn<sizeof(base))base[bn-4]=0;''')
# A cached negative entry for existing per-ISO art must never hide it.
s=one(s,'                if(cover_has_art(&L->io,j->plat,j->path,j->is_dir,',
'                if(iso_hd || cover_has_art(&L->io,j->plat,j->path,j->is_dir,')
# Own downloader for ISO only. Existing PS3 folder and other platform logic stays.
start=s.index("static int ps3_iso_try_hd(")
end=s.index("\nvoid cover_dl_run(",start)
# Keep existing tested quality and HQ helper functions (also used in prior tests).
s=s[:start]+r'''
typedef struct {const char *key,*a,*b;} Ps3Front;
static const Ps3Front ps3_front_index[]={
#include "ps3_cover_index.inc"
};
static void ps3_front_key(const char *path,char *out,size_t cap)
{
    const char *p=strrchr(path,'/');size_t n=2,k;
    char name[COVER_PATH_MAX];p=p?p+1:path;
    sf_strlcpy(name,p,sizeof(name));strip_one_ext(name);
    if(cap<3)return;
    out[0]='T';out[1]=':';
    for(k=0;name[k] && n+1<cap;k++){
        unsigned char ch=(unsigned char)name[k];
        if(ch>127){out[0]=0;return;}
        if(sf_isalpha(ch)||sf_isdigit(ch))out[n++]=(char)sf_tolower(ch);
    }
    out[n]=0;
}
static unsigned ps3_v2_quality(unsigned w,unsigned h)
{
    if(w<160 || h<200 || w>COVER_SRC_MAX_DIM || h>COVER_SRC_MAX_DIM ||
       w*100u<h*55u || w*100u>h*95u)return 0;
    return ps3_iso_quality(w,h);
}
static unsigned ps3_v2_local(const CoverIO *io,const char *f)
{
    uint8_t *rgba=NULL;int w=0,h=0;unsigned q=0;
    if(io->decode(io->ctx,f,&w,&h,&rgba)==0 && rgba && w>0 && h>0)
        q=ps3_v2_quality((unsigned)w,(unsigned)h);
    free(rgba);return q;
}
#define PS3_V2_URLS 32
static int ps3_v2_urls(const CoverDlItem *it,char u[][COVER_URL_MAX])
{
    static const char *const extra[]={"ES","FR","DE","IT","PT","JA","KO","ZH"};
    char id[16],key[COVER_PATH_MAX],serial[16];int n=0,i,j;
    const Ps3Front *e;
    if(title_normalize_id(it->id,strlen(it->id),id,sizeof(id))){
        n=ps3_iso_hq_urls(id,u,PS3_V2_URLS);
        for(i=0;i<(int)SF_ARRAY_LEN(extra);i++){
            char tmp[COVER_URL_MAX];
            snprintf(tmp,sizeof(tmp),"https://art.gametdb.com/ps3/coverHQ/%s/%s.jpg",extra[i],id);
            for(j=0;j<n;j++)if(!strcmp(tmp,u[j]))break;
            if(j==n)sf_strlcpy(u[n++],tmp,COVER_URL_MAX);
        }
        sf_strlcpy(key,id,sizeof(key));
    }else{id[0]=0;ps3_front_key(it->path,key,sizeof(key));}
    for(e=ps3_front_index;e->key;e++)if(!strcmp(e->key,key)){
        if(e->a[0])snprintf(u[n++],COVER_URL_MAX,"https://images.launchbox-app.com/%s",e->a);
        if(e->b[0])snprintf(u[n++],COVER_URL_MAX,"https://images.launchbox-app.com/%s",e->b);
        break;
    }
    if(id[0]){
        snprintf(serial,sizeof(serial),"%.4s-%.5s",id,id+4);
        snprintf(u[n++],COVER_URL_MAX,"https://raw.githubusercontent.com/st-alves/ps3-covers/refs/heads/main/covers/default/%s.jpg",serial);
        snprintf(u[n++],COVER_URL_MAX,"https://raw.githubusercontent.com/SvenGDK/PSMT-Covers/main/PS3/%s.JPG",id);
        snprintf(u[n++],COVER_URL_MAX,"https://raw.githubusercontent.com/aldostools/Resources/main/COV/%s.JPG",id);
        n+=cover_dl_urls(PLAT_PS3,id,u+n,PS3_V2_URLS-n);
    }
    return n;
}
/* Return: 1 improved, 2 valid existing, 0 not found, -1 network/storage,
 * -2 no verified ID/title. Per-ISO staging and atomic publication only.
 * No "missing" marker for a transient network error. */
static int ps3_iso_try_hd(CoverDl *d,CoverDlItem *it,uint8_t *buf)
{
    const CoverIO *io=d->io;
    CoverCand cand[4];char f[COVER_PATH_MAX+16],base[COVER_PATH_MAX],temp[COVER_PATH_MAX+16];
    char best[COVER_PATH_MAX+16]="",dest[COVER_PATH_MAX+16]="",loc[COVER_URL_MAX],url[COVER_URL_MAX];
    char (*urls)[COVER_URL_MAX]=NULL;
    unsigned oldq=0,bestq=0,w,h,q;uint32_t len;
    int c,e,nc,n,u,st,hops,png,failed=0,have=0;
    if(!io->read_at || !io->is_file || !io->write_file || !io->remove ||
       !io->mkdir || !io->decode || !io->publish_iso_cover)return -1;
    if(ps3_iso_hd_existing(io,it->path,f,sizeof(f)))oldq=ps3_v2_local(io,f);
    if(!oldq){
        nc=cover_candidates(it->plat,it->path,it->is_dir,it->id,NULL,cand,4);
        for(c=0;c<nc && !oldq;c++)for(e=0;e<SF_ARRAY_LEN(k_exts);e++){
            snprintf(f,sizeof(f),"%s%s",cand[c].base,k_exts[e]);
            if(io->is_file(io->ctx,f) && (oldq=ps3_v2_local(io,f)))break;
        }
    }
    have=oldq>0;
    if(cover_name_is_custom(it->path))return have?2:0;
    /* Native 1080-high artwork already usable: do not redownload on startup.
     * Manual scan can still compare sources for an even better original. */
    if(d->auto_mode && oldq>=125)return 2;
    urls=malloc(PS3_V2_URLS*COVER_URL_MAX);if(!urls)return -1;
    n=ps3_v2_urls(it,urls);
    if(!n){free(urls);return have?2:-2;}
    io->mkdir(io->ctx,PS3_ISO_V2_DIR);
    ps3_iso_hd_base(it->path,base,sizeof(base));
    {char b[COVER_PATH_MAX];const char *leaf=strrchr(base,'/');
     snprintf(b,sizeof(b),"%s/%s",PS3_ISO_V2_DIR,leaf?leaf+1:base);
     sf_strlcpy(base,b,sizeof(base));}
    bestq=oldq;
    for(u=0;u<n && !d->cancel;u++){
        uint8_t *rgba=NULL;int dw=0,dh=0,rc;
        sf_strlcpy(url,urls[u],sizeof(url));len=0;st=0;
        for(hops=0;hops<3 && !d->cancel;hops++){
            loc[0]=0;
            st=d->http(d->http_ctx,url,buf,COVER_DL_MAX_BYTES,&len,loc,sizeof(loc));
            if((st==301||st==302||st==303||st==307||st==308) &&
                !strncmp(loc,"https://",8)){sf_strlcpy(url,loc,sizeof(url));continue;}
            break;
        }
        if(st!=200){if(st!=404 && st!=410)failed=1;continue;}
        if(len<=64 || len>COVER_DL_MAX_BYTES || !is_image(buf,len,&png) ||
           !hd_dimensions(buf,len,&w,&h))continue;
        q=ps3_v2_quality(w,h);
        log_printf("covers: PS3ISO V2 id=%s source=%d/%d original=%ux%u score=%u",it->id,u+1,n,w,h,q);
        if(q<=bestq)continue;
        snprintf(temp,sizeof(temp),"%s.candidate.%s",base,png?"png":"jpg");
        if(io->write_file(io->ctx,temp,buf,len,"",0)!=0){failed=1;io->remove(io->ctx,temp);continue;}
        rc=io->decode(io->ctx,temp,&dw,&dh,&rgba);
        if(rc || !rgba || dw!=(int)w || dh!=(int)h){free(rgba);io->remove(io->ctx,temp);continue;}
        free(rgba);
        /* Stage best original; preserve previous candidate until next verified file. */
        snprintf(f,sizeof(f),"%s.best.%s",base,png?"png":"jpg");
        if(io->publish_iso_cover(io->ctx,temp,f)!=0){failed=1;io->remove(io->ctx,temp);continue;}
        if(best[0] && strcmp(best,f))io->remove(io->ctx,best);
        sf_strlcpy(best,f,sizeof(best));bestq=q;
        snprintf(dest,sizeof(dest),"%s.%s",base,png?"png":"jpg");
        /* Native source >= 1440 px high (within decoder limits) is sufficient
         * for the existing 768x896 GPU texture. Avoid needless requests. */
        if(bestq>=169)break;
    }
    free(urls);
    if(best[0]){
        if(!d->cancel && io->publish_iso_cover(io->ctx,best,dest)==0){
            char other[COVER_PATH_MAX+16];
            /* Only remove our own obsolete V2 alternate extension, not legacy/manual art. */
            snprintf(other,sizeof(other),"%s.%s",base,sf_ends_with_i(dest,".jpg")?"png":"jpg");
            if(io->is_file(io->ctx,other))io->remove(io->ctx,other);
            it->iso_hd_replaced=1;
            log_printf("covers: PS3ISO V2 saved id=%s score=%u -> %u path=%s",it->id,oldq,bestq,dest);
            return 1;
        }
        io->remove(io->ctx,best);failed=1;
    }
    return have?2:failed?-1:0;
}
''' +s[end:]
s=one(s,'''        if(ps3_iso_only(it->plat,it->is_dir,it->path)) {
            char hd[COVER_PATH_MAX];
            if(ps3_iso_hd_existing(io,it->path,hd,sizeof(hd))) {
                it->state=DL_HAVE;d->n_have++;goto next;
            }
            if(ps3_iso_try_hd(d,it,buf)) {
                it->state=DL_GOT;d->n_got++;streak=0;goto next;
            }
        }''','''        if(ps3_iso_only(it->plat,it->is_dir,it->path)) {
            int r=ps3_iso_try_hd(d,it,buf);
            if(r==1){it->state=DL_GOT;d->n_got++;streak=0;}
            else if(r==2){it->state=DL_HAVE;d->n_have++;}
            else if(r==-2){it->state=DL_NOID;d->n_noid++;}
            else if(r<0){it->state=DL_ERROR;d->n_error++;}
            else{it->state=DL_MISSING;d->n_missing++;}
            log_printf("covers: PS3ISO V2 result=%d id=%s path=%s",r,it->id,it->path);
            goto next;
        }''')
p.write_text(s)
# Ensure regional HQ and alternate providers remain restricted to ISO path.
assert s.count("ps3_iso_try_hd(d,it,buf)")==1
assert "ps3_iso_only(it->plat,it->is_dir,it->path)" in s
assert "PS3_ISO_V2_DIR" in s
# Compile pure quality helpers in a real C test (full PPU compilation follows).
a=s.index("static unsigned ps3_v2_quality(");b=s.index("#define PS3_V2_URLS",a)
q=s[s.index("static unsigned ps3_iso_quality("):s.index("static int ps3_iso_hq_urls(")]
with tempfile.TemporaryDirectory() as d:
    f=Path(d)/"test.c";exe=Path(d)/"test"
    f.write_text("#include <assert.h>\n#define COVER_SRC_MAX_DIM 2048\n"+q+s[a:b]+"""
int main(void){
assert(ps3_v2_quality(928,1080)>ps3_v2_quality(320,448));
assert(ps3_v2_quality(1526,1752)>ps3_v2_quality(928,1080));
assert(!ps3_v2_quality(1920,1080));
assert(!ps3_v2_quality(2500,3000));
assert(!ps3_v2_quality(100,150));return 0;}
""")
    # The selected span contains the local decode helper; only compile geometry.
    txt=f.read_text();x=txt.index("static unsigned ps3_v2_local(");y=txt.index("int main",x)
    f.write_text(txt[:x]+txt[y:])
    subprocess.run(["cc","-std=c99","-Wall","-Wextra","-Werror",str(f),"-o",str(exe)],check=True)
    subprocess.run([str(exe)],check=True)
print("PASS PS3ISO V2 native quality, front aspect, decoder bounds and isolated scope")
