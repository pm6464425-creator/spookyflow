#!/usr/bin/env python3
"""PS1 exclusive V4: independently scheduled background jobs, real native HD
front source, cache generations and a newly drawn frontal jewel case."""
from pathlib import Path
import re,io,math,hashlib,subprocess,tempfile
from PIL import Image,ImageDraw

def rep(s,a,b,n=1):
    assert s.count(a)==n,(a[:130],s.count(a),n)
    return s.replace(a,b)
def edit(path,fn):
    p=Path(path);p.write_text(fn(p.read_text()))
# A new callback is exclusively used by the PS1 automatic pass. Existing
# shared scan, size, other downloads and launch functions stay unchanged.
edit("src/core/app.h",lambda s:rep(rep(s,
    "    int (*run_async)(void (*fn)(void *), void *arg);",
    "    int (*run_async)(void (*fn)(void *), void *arg);\n    int (*run_ps1_cover_async)(void (*fn)(void *), void *arg);"),
    "    int   auto_covers_started;",
    "    int ps1_auto_attempts,ps1_auto_pending;\n    float ps1_auto_wait;\n    int   auto_covers_started;"))
p=Path("src/ps3/main.c");s=p.read_text()
s=rep(s,"/* Clean power off:",r'''/* PS1-only job: own descriptor, not the legacy shared g_job. */
static void ps1_cover_async_entry(void *p)
{
    AsyncJob j=*(AsyncJob *)p;
    free(p);
    j.fn(j.arg);
    sysThreadExit(0);
}
static int run_ps1_cover_async(void (*fn)(void *),void *arg)
{
    sys_ppu_thread_t tid;
    AsyncJob *j=(AsyncJob *)malloc(sizeof(*j));
    if(!j)return -1;
    j->fn=fn;j->arg=arg;
    if(sysThreadCreate(&tid,ps1_cover_async_entry,j,1550,256*1024,0,
                      (char *)"sf_ps1_covers")!=0){free(j);return -1;}
    return 0;
}

/* Clean power off:''')
s=rep(s,"    host.run_async = run_async;","    host.run_async = run_async;\n    host.run_ps1_cover_async = run_ps1_cover_async;")
p.write_text(s)
p=Path("src/core/app.c");s=p.read_text()
a=s.index("static void download_start(");b=s.index("static void download_poll(",a)
part=s[a:b]
# Mode 2 only PS1; mode 1 retains all previously eligible OTHER platforms.
rule="if (automatic && t != PLAT_SNES && t != PLAT_PS1 && t != PLAT_ARCADE && t != PLAT_PS2 && t != PLAT_PS3) continue;"
# Prior build may format this exact eligibility differently; assert old rule
# contains each original platform and preserve the original condition.
oldrules=re.findall(r"if \(automatic && t != PLAT_SNES[^\n]+continue;",part)
assert len(oldrules)==2 and oldrules[0]==oldrules[1] and "PLAT_PS1" in oldrules[0]
old=oldrules[0]
part=rep(part,old,"if (automatic==2 ? t!=PLAT_PS1 : (automatic && t==PLAT_PS1)) continue;\n        "+old,2)
part=rep(part,"    d->auto_mode = !!automatic;","    d->auto_mode = automatic;")
part=rep(part,"    if (a->host.run_async && a->host.run_async(dl_worker, d) == 0) return;",
'''    if(automatic==2 && a->host.run_ps1_cover_async &&
       a->host.run_ps1_cover_async(dl_worker,d)==0){
        log_printf("covers: ps1 AUTO_STARTED games=%d attempt=%d",d->n,a->ps1_auto_attempts);
        return;
    }
    if(automatic!=2 && a->host.run_async && a->host.run_async(dl_worker,d)==0)return;''')
s=s[:a]+part+s[b:]
# Preserve a failed or partially completed pass as retryable.
s=rep(s,"        int was_auto = d->auto_mode;",
'''        int was_auto = d->auto_mode;
        if(was_auto==2){
            log_printf("covers: ps1 AUTO_FINISHED total=%d examined=%d added=%d existing=%d failed=%d missing=%d",
                       d->n,d->pos,d->n_got,d->n_have,d->n_error,d->n_missing);
            if(!d->cancel && a->ps1_auto_attempts<3 &&
               (d->n_error || d->pos<d->n || d->note[0])){
                a->ps1_auto_pending=1;a->ps1_auto_wait=25.0f;
            }
        }''')
s=rep(s,"        a->auto_covers_started = 0;",
    "        a->auto_covers_started = 0;\n        a->ps1_auto_attempts=0;a->ps1_auto_pending=1;a->ps1_auto_wait=0.0f;")
# Distinct source scheduling after library completion, not after slow sizes.
# No other platform is ever passed to mode 2; normal pass still runs.
s=rep(s,"    /* Existing size scan also uses the host background-thread launcher.",
'''    if(a->mode==MODE_FLOW && !a->exiting && a->ps1_auto_pending){
        if(a->ps1_auto_wait>0.0f)a->ps1_auto_wait-=dt;
        if(!a->dl && !a->dl_orphan && a->ps1_auto_wait<=0.0f){
            int k,real=0;
            for(k=0;k<a->lib->tab[PLAT_PS1].count;k++)
                if(!(a->lib->tab[PLAT_PS1].games[k].flags & GAME_DEMO))real++;
            a->ps1_auto_pending=0;
            if(real && a->ps1_auto_attempts<3 && a->host.run_ps1_cover_async){
                a->ps1_auto_attempts++;
                download_start(a,2);
                if(!a->dl && a->ps1_auto_attempts<3){
                    a->ps1_auto_pending=1;a->ps1_auto_wait=5.0f;
                    log_printf("covers: ps1 AUTO_START_FAILED retry=%d",a->ps1_auto_attempts);
                }
            }
        }
    }

    /* Existing size scan also uses the host background-thread launcher.''')
# Avoid overlap with an orphan PS1 worker after a rescan.
s=rep(s,"        !app_sizes_busy(a) && !a->dl) {","        !app_sizes_busy(a) && !a->dl && !a->dl_orphan) {")
# Keep the existing fence, but extend only the PS1 successful-download path.
s=rep(s,"if(it->iso_hd_replaced && it->plat==PLAT_PS3) {",
    "if((it->iso_hd_replaced && it->plat==PLAT_PS3) || it->plat==PLAT_PS1) {")
p.write_text(s)
edit("src/core/cover_cache.c",lambda s:rep(s,"    if(tab!=PLAT_PS3)return 1;","    if(tab!=PLAT_PS3 && tab!=PLAT_PS1)return 1;"))
# Actual native cover source: a serial-indexed PSXDataCenter front scan.
# Strictly extract only a matching serial's F-ALL front URL, never page art.
p=Path("src/core/coverart.c");s=p.read_text()
s=rep(s,"plat==PLAT_PS1 ? 13","plat==PLAT_PS1 ? 14")
source=r'''
static int ps1_dc_front(const char *html,size_t len,const char *id,char *out,size_t cap)
{
    static const char marker[]="images/hires/";
    char serial[16],suffix[32];
    size_t i,j,n,k;
    if(!id || strlen(id)!=9)return 0;
    for(i=0;i<4;i++)if(!sf_isalpha(id[i]))return 0;
    for(i=4;i<9;i++)if(!sf_isdigit(id[i]))return 0;
    snprintf(serial,sizeof(serial),"%.4s-%.5s",id,id+4);
    for(i=0;serial[i];i++)serial[i]=(char)sf_toupper(serial[i]);
    snprintf(suffix,sizeof(suffix),"/%s-F-ALL.html",serial);
    n=strlen(suffix);
    for(i=0;i+sizeof(marker)-1<len;i++){
        if(memcmp(html+i,marker,sizeof(marker)-1))continue;
        for(j=i+sizeof(marker)-1;j<len && j-i<180;j++){
            char c=html[j];
            if(!sf_isalpha(c) && !sf_isdigit(c) && c!='/' && c!='-' && c!='_' && c!='.')break;
        }
        if(j-i<=n || memcmp(html+j-n,suffix,n))continue;
        /* The directory immediately before the image must be the exact ID. */
        k=j-n;
        if(k<i+strlen(serial)+1 || memcmp(html+k-strlen(serial),serial,strlen(serial)) ||
           html[k-strlen(serial)-1]!='/')continue;
        /* No traversal; strictly site-owned fixed host. */
        for(k=i;k+1<j;k++)if(html[k]=='.' && html[k+1]=='.')break;
        if(k+1<j)continue;
        if(snprintf(out,cap,"https://psxdatacenter.com/%.*s.jpg",(int)(j-i-5),html+i)>=(int)cap)return 0;
        return 1;
    }
    return 0;
}
static int ps1_dc_url(CoverDl *d,const char *id,uint8_t *buf,char *out,size_t cap)
{
    char url[COVER_URL_MAX],loc[COVER_URL_MAX],serial[16];
    uint32_t n=0;
    int i,st=0;
    if(!id || strlen(id)!=9)return 0;
    for(i=0;i<4;i++)if(!sf_isalpha(id[i]))return 0;
    for(i=4;i<9;i++)if(!sf_isdigit(id[i]))return 0;
    snprintf(serial,sizeof(serial),"%.4s-%.5s",id,id+4);
    for(i=0;serial[i];i++)serial[i]=(char)sf_toupper(serial[i]);
    snprintf(url,sizeof(url),"https://psxdatacenter.com/games/%s.html",serial);
    for(i=0;i<3 && !d->cancel;i++){
        loc[0]=0;n=0;
        st=d->http(d->http_ctx,url,buf,COVER_DL_MAX_BYTES,&n,loc,sizeof(loc));
        if(st==200 && n<=COVER_DL_MAX_BYTES)return ps1_dc_front((const char *)buf,n,id,out,cap);
        if(st!=301 && st!=302 && st!=303 && st!=307 && st!=308)break;
        if(!strncmp(loc,"https://psxdatacenter.com/",25) ||
           !strncmp(loc,"https://www.psxdatacenter.com/",29))
            sf_strlcpy(url,loc,sizeof(url));
        else if(loc[0]=='/' && loc[1]!='/')snprintf(url,sizeof(url),"https://psxdatacenter.com%.480s",loc);
        else break;
    }
    log_printf("covers: ps1 HQ_INDEX status=%d serial=%s",st,serial);
    return 0;
}
'''
s=rep(s,"static int ps1_fetch_native(CoverDl *d",source+"\nstatic int ps1_fetch_native(CoverDl *d")
s=rep(s,"            int result=ps1_fetch_native(d,it,buf,urls,nu,ps1_old_quality);",
'''            int result;
            char hq[COVER_URL_MAX];
            if(!ps1_special && valid_serial && nu<COVER_DL_URLS &&
               ps1_dc_url(d,it->id,buf,hq,sizeof(hq))){
                memmove(urls+1,urls,(size_t)nu*sizeof(*urls));
                sf_strlcpy(urls[0],hq,COVER_URL_MAX);nu++;
                log_printf("covers: ps1 HQ_FRONT %s",hq);
            }
            result=ps1_fetch_native(d,it,buf,urls,nu,ps1_old_quality);''')
# Each actual image HTTP result recorded even on failure, not just successes.
s=rep(s,"        if(st==COVER_HTTP_TLS)d->tls_needed=1;",
'''        log_printf("covers: ps1 HTTP status=%d bytes=%u source=%s",st,(unsigned)len,url);
        if(st==COVER_HTTP_TLS)d->tls_needed=1;''')
# Retry a failed quality upgrade in automatic pass without hiding prior cover.
s=rep(s,'                if(result<0)log_printf("covers: ps1 UPGRADE_RETRY %s",it->path);',
'''                if(result<0){
                    d->n_error++;
                    log_printf("covers: ps1 UPGRADE_RETRY %s",it->path);
                }''')
# Give priority to already verified HD managed file, with a cache generation
# derived from its first 4 KiB. Old render workers cannot publish a stale
# lower-res CVR under the newly downloaded file's key.
gen=r'''
static void ps1_cache_generation(const CoverIO *io,const char *path,char *stem,size_t cap)
{
    char base[COVER_PATH_MAX],file[COVER_PATH_MAX+16],suffix[24];
    unsigned char head[4096];
    unsigned h=2166136261u;
    int i,n,k;
    if(!io->read_at || !io->is_file)return;
    ps1_hd_base(path,base,sizeof(base));
    for(k=0;k<2;k++){
        snprintf(file,sizeof(file),"%s.%s",base,k?"png":"jpg");
        if(!io->is_file(io->ctx,file))continue;
        n=io->read_at(io->ctx,file,0,head,sizeof(head));
        if(n<=0 || n>(int)sizeof(head))continue;
        for(i=0;i<n;i++)h=(h^head[i])*16777619u;
        snprintf(suffix,sizeof(suffix),".p1%08x",h);
        sf_strlcat(stem,suffix,cap);return;
    }
}
'''
s=rep(s,"static int ps1_decodable_art(",gen+"\nstatic int ps1_decodable_art(")
s=rep(s,"        cover_cache_stem(L->io.cache_dir, j->plat, j->path, j->size, stem, sizeof(stem));",
'''        cover_cache_stem(L->io.cache_dir, j->plat, j->path, j->size, stem, sizeof(stem));
        if(j->plat==PLAT_PS1)ps1_cache_generation(&L->io,j->path,stem,sizeof(stem));''')
# When a valid managed art is published, delete the corresponding stale
# negatives; old generations cannot be returned by the loader.
s=rep(s,'    snprintf(p,sizeof(p),"%s.cvr",stem);io->remove(io->ctx,p);',
'''    snprintf(p,sizeof(p),"%s.cvr",stem);io->remove(io->ctx,p);
    ps1_cache_generation(io,it->path,stem,sizeof(stem));
    snprintf(p,sizeof(p),"%s.none",stem);io->remove(io->ctx,p);
    snprintf(p,sizeof(p),"%s.cvr",stem);io->remove(io->ctx,p);''')
p.write_text(s)
# Bounded, exclusive report. Existing platform logs unchanged.
p=Path("src/core/log.c");s=p.read_text()
anchor='    while (__sync_lock_test_and_set(&g_lock, 1)) { }\n#if defined(SF_ARCADE_DIAG_ONLY)'
s=rep(s,anchor,r'''    while (__sync_lock_test_and_set(&g_lock, 1)) { }
    if(!strncmp(line+n,"covers: ps1 ",12)){
        FILE *f=fopen("/dev_hdd0/tmp/spookyflow/diagnostico_caratulas_ps1.txt","ab");
        if(f){
            long pos;
            (void)fseek(f,0,SEEK_END);pos=ftell(f);
            if(pos>240*1024 && !strncmp(line+n+12,"AUTO_STARTED",12)){
                fclose(f);f=fopen("/dev_hdd0/tmp/spookyflow/diagnostico_caratulas_ps1.txt","wb");
                pos=0;
            }
            if(f){if(pos>=0 && pos<256*1024){fputs(line,f);fputc('\n',f);}fclose(f);}
        }
    }
#if defined(SF_ARCADE_DIAG_ONLY)''')
p.write_text(s)
# Original dimensions exactly (275 x 250), original rectangular aperture
# (30,5,240,240). Rebuild material and alpha, not recolor old art.
p=Path("src/core/images_data.c");s=p.read_text()
m=re.search(r"static const unsigned char k_case_ps1\[(\d+)\] = \{(.*?)\n\};",s,re.S)
assert m
prev=bytes(map(int,re.findall(r"\d+",m.group(2))))
assert Image.open(io.BytesIO(prev)).size==(275,250)
S=4
W,H=275*S,250*S
case=Image.new("RGBA",(W,H))
d=ImageDraw.Draw(case)
def rect(x0,y0,x1,y1,c):
    d.rectangle(tuple(round(v*S) for v in (x0,y0,x1,y1)),fill=c)
def line(points,c,w=1):
    d.line([(round(x*S),round(y*S)) for x,y in points],fill=c,width=max(1,round(w*S)))
def rr(box,r,c,outline=None,width=1):
    d.rounded_rectangle(tuple(round(v*S) for v in box),radius=round(r*S),fill=c,outline=outline,width=round(width*S))
def ellipse(box,c):
    d.ellipse(tuple(round(v*S) for v in box),fill=c)
# Outer molded hard transparent shell; only a slim rim covers the paper.
rr((0.4,0.4,274.6,249.6),2.2,(180,191,200,210),(44,52,60,230),0.8)
rr((2,2,273,248),1.3,(65,74,83,150),(242,248,252,240),0.8)
rect(30,5,269.99,244.99,(255,255,255,0))
# Black ribbed hinge/tray with raised center rib, bevels and glass edge.
rect(2.5,5.2,27.8,244.8,(11,15,20,255))
for x in range(5,26,3):
    line([(x,6.2),(x,243.8)],(5,8,12,255),1.4)
    line([(x+0.9,6.2),(x+0.9,243.8)],(73,82,91,255),0.55)
rect(3,5.5,4.5,244.5,(100,112,122,225))
rect(26.8,5,29.5,245,(28,35,42,245))
line([(28.4,5),(28.4,244.8)],(232,242,249,205),0.85)
# Top/bottom and right refracting polished edge; layered inner chamfers.
for y,c in [(1.4,(255,255,255,240)),(3,(132,157,173,230)),(4.3,(231,241,247,215)),
            (245.4,(42,50,58,205)),(246.7,(225,235,242,235)),(248.2,(117,142,158,235))]:
    line([(2.4,y),(272.6,y)],c,0.75)
line([(270.1,5),(270.1,245)],(37,46,54,190),0.8)
line([(271.5,4.5),(271.5,245.5)],(247,252,255,225),1)
line([(273.3,3),(273.3,247)],(92,114,130,225),0.9)
# Molded tabs: two upper and two lower crescent-shaped translucent clips.
for x in (79,219):
    ellipse((x-8,0.8,x+8,13.8),(188,205,218,82))
    d.arc(tuple(round(v*S) for v in (x-8,0.8,x+8,13.8)),0,180,
          fill=(250,254,255,175),width=round(0.65*S))
    ellipse((x-8,236.2,x+8,249.2),(152,173,191,95))
    d.arc(tuple(round(v*S) for v in (x-8,236.2,x+8,249.2)),180,360,
          fill=(246,251,255,185),width=round(0.65*S))
# Small right-side locking lugs and sharp inner edge details.
for y in (40,170):
    rr((266.7,y,270.8,y+35),0.9,(177,198,211,87),(234,244,250,162),0.6)
    line([(268.8,y+2),(268.8,y+32)],(35,48,60,115),0.55)
# Subtle optical reflections over art. Transparent elsewhere.
gloss=Image.new("RGBA",(W,H)); gp=gloss.load()
for y in range(5*S,245*S):
    yy=y/S
    for x in range(30*S,270*S):
        xx=x/S
        q=xx+0.65*yy
        # two broad studio highlight bands, strongest near top left
        a=int(23*math.exp(-((q-105)/15)**2)*math.exp(-yy/140)+
              12*math.exp(-((q-150)/5)**2)*math.exp(-yy/155)+
              10*math.exp(-((yy-7)/2.2)**2))
        if a:gp[x,y]=(237,248,255,a)
case=Image.alpha_composite(case,gloss)
case=case.resize((275,250),getattr(Image,"Resampling",Image).LANCZOS)
assert case.size==(275,250)
assert case.getpixel((150,150))[3]<20 and case.getpixel((12,125))[3]>245
out=io.BytesIO();case.save(out,format="PNG",optimize=True);blob=out.getvalue()
assert blob!=prev and Image.open(io.BytesIO(blob)).convert("RGBA").tobytes()==case.tobytes()
array="static const unsigned char k_case_ps1[%d] = {\n"%len(blob)
array+="\n".join("  "+",".join(map(str,blob[i:i+24]))+"," for i in range(0,len(blob),24))+"\n};"
s=rep(s,m.group(0),array)
s=rep(s,"g_case_png_size[6] = { %d,"%len(prev),"g_case_png_size[6] = { %d,"%len(blob))
p.write_text(s)
Path("ps1-v4-case.png").write_bytes(blob)
# Ensure PS1 built-in case remains active; do not change toggle on other tabs.
edit("src/core/layout.c",lambda s:rep(s,
    "(plat == PLAT_BDISO || plat == PLAT_SNES || plat == PLAT_ARCADE || g_cases_on)",
    "(plat == PLAT_PS1 || plat == PLAT_BDISO || plat == PLAT_SNES || plat == PLAT_ARCADE || g_cases_on)"))
# Actual parser compiled and tested, exact serial, false positives, traversal,
# truncated HTML, capacity, PAL and US and lower-case serial.
art=Path("src/core/coverart.c").read_text()
parser=art[art.index("static int ps1_dc_front("):art.index("static int ps1_dc_url(")]
with tempfile.TemporaryDirectory() as tmp:
    c=Path(tmp)/"test.c";exe=Path(tmp)/"test"
    c.write_text('#include <stdio.h>\n#include <string.h>\n#include <ctype.h>\n#include <assert.h>\n#define sf_isalpha isalpha\n#define sf_isdigit isdigit\n#define sf_toupper toupper\n'+parser+r'''
int main(void){
 char u[512];
 const char *ok="<a href='../../../images/hires/U/M/SLUS-00594/SLUS-00594-F-ALL.html'>";
 const char *wrong="images/hires/U/M/SLUS-00594/SLUS-00594-B-ALL.html";
 const char *bad="images/hires/../SLUS-00594/SLUS-00594-F-ALL.html";
 const char *wrongdir="images/hires/U/M/SLUS-99999/SLUS-00594-F-ALL.html";
 const char *pal="images/hires/P/M/SLES-01370/SLES-01370-F-ALL.html";
 assert(ps1_dc_front(ok,strlen(ok),"SLUS00594",u,sizeof u));
 assert(!strcmp(u,"https://psxdatacenter.com/images/hires/U/M/SLUS-00594/SLUS-00594-F-ALL.jpg"));
 assert(ps1_dc_front(ok,strlen(ok),"slus00594",u,sizeof u));
 assert(ps1_dc_front(pal,strlen(pal),"SLES01370",u,sizeof u));
 assert(!ps1_dc_front(wrong,strlen(wrong),"SLUS00594",u,sizeof u));
 assert(!ps1_dc_front(bad,strlen(bad),"SLUS00594",u,sizeof u));
 assert(!ps1_dc_front(wrongdir,strlen(wrongdir),"SLUS00594",u,sizeof u));
 assert(!ps1_dc_front(ok,strlen(ok)-10,"SLUS00594",u,sizeof u));
 assert(!ps1_dc_front(ok,strlen(ok),"SLUS00594",u,16));
 assert(!ps1_dc_front(ok,strlen(ok),"SLUS00000",u,sizeof u));
 assert(!ps1_dc_front(ok,strlen(ok),"SLUS0059X",u,sizeof u));
 return 0;
}''')
    subprocess.run(["cc","-std=c99","-Wall","-Wextra","-Werror","-fsanitize=undefined",str(c),"-o",str(exe)],check=True)
    subprocess.run([str(exe)],check=True)
print("REVIEW PS1: exact HQ parser 11 checks; independent scheduler; separate PS1 log; new cache generation; frontal 275x250 optical case")
