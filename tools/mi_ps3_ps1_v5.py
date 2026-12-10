#!/usr/bin/env python3
"""PS1-only catalog and source failover; V4 case and launch engines unchanged."""
from pathlib import Path
import urllib.request,re,json,subprocess,tempfile
from collections import defaultdict

def rep(s,a,b,n=1):
    assert s.count(a)==n,(a[:140],s.count(a),n)
    return s.replace(a,b)
def get(url,cap):
    req=urllib.request.Request(url,headers={"User-Agent":"MI PS3 PS1 metadata verification"})
    with urllib.request.urlopen(req,timeout=40) as f: b=f.read(cap+1)
    assert len(b)<=cap
    return b
# Use actual Libretro PSXDataCenter metadata; retain exact title, region,
# serial, including all distinct releases. No per-game hard-coded mappings.
url="https://raw.githubusercontent.com/libretro/libretro-database/master/metadat/Sony%20-%20PlayStation.dat"
raw=get(url,16*1024*1024).decode("utf-8-sig")+"\n"+get("https://raw.githubusercontent.com/libretro/libretro-database/master/metadat/redump/Sony%20-%20PlayStation.dat",16*1024*1024).decode("utf-8-sig")
rows=defaultdict(set)
for block in re.split(r"(?m)^game\s*\(",raw)[1:]:
    n=re.search(r'(?m)^\s*name "([^"\r\n]+)"',block)
    serial=re.search(r'(?m)^\s*serial "([A-Z]{4})[-_ ]?([0-9]{5})"',block)
    if not n or not serial:continue
    names=[n.group(1)]
    # Exact Redump file labels and source metadata aliases.
    # Add rom names from catalogue (not guesses); discard track numbers.
    for rn in re.findall(r'(?m)\bname "([^"\r\n]+)\.(?:cue|bin|iso|chd|pbp)"',block):
        names.append(re.sub(r'\s*\(Track \d+\)
assert len(rows)>2500,len(rows)
# For exact title duplicates preserve a deterministic bounded set of IDs.
# The native matcher chooses regional name first, not arbitrary serial.
items=sorted(rows)
with Path("src/core/ps1_v5_index.inc").open("w") as f:
    f.write("static const char ps1_v5_names[] =\n")
    # UTF-8 bytes emitted as fixed-width octal, no compiler locale dependency.
    def cstr(x):
        return '"'+''.join(chr(b) if 32<=b<127 and b not in (34,92) else '\\%03o'%b for b in x.encode())+'"'
    for name in items:f.write(cstr(name+"\n")+"\n")
    f.write(";\nstatic const struct {const char *name,*serial;} ps1_v5_ids[]={\n")
    for name in items:
        for serial in sorted(rows[name]):
            f.write("{"+cstr(name)+","+cstr(serial)+"},\n")
    f.write("{0,0}};\n")
print("PS1 V5 catalogue titles",len(rows),"serial mappings",sum(map(len,rows.values())))

p=Path("src/core/coverart.c");s=p.read_text()
s=rep(s,"plat==PLAT_PS1 ? 14","plat==PLAT_PS1 ? 15")
# Correct NTFS and extension normalization before metadata lookup, not the
# game library or scanner. Never modify the game file or launcher serial.
helper=r'''
#include "ps1_v5_index.inc"
static int ps1_v5_infer_serial(const char *path,char *id,size_t cap)
{
    char name[COVER_PATH_MAX],match[256];
    const char *leaf=strrchr(path,'/');
    size_t i;const char *found=NULL;
    sf_strlcpy(name,leaf?leaf+1:path,sizeof(name));
    while(strip_one_ext(name)){}
    if(!ps1_name_catalog_match(name,ps1_v5_names,sizeof(ps1_v5_names)-1,match,sizeof(match)))return 0;
    for(i=0;ps1_v5_ids[i].name;i++)if(!strcmp(match,ps1_v5_ids[i].name)){
        /* The regional title and disc have already been selected by the
           matcher. Multiple pressings of that exact release may differ
           in serial. This representative is for COVER lookup only. */
        if(!found)found=ps1_v5_ids[i].serial;
    }
    if(!found)return 0;
    sf_strlcpy(id,found,cap);
    return 1;
}
static int ps1_v5_raw_fallback(const char *cdn,char *out,size_t cap)
{
    static const char old[]="https://thumbnails.libretro.com/Sony%20-%20PlayStation/Named_Boxarts/";
    static const char raw[]="https://raw.githubusercontent.com/libretro-thumbnails/Sony_-_PlayStation/master/Named_Boxarts/";
    if(strncmp(cdn,old,sizeof(old)-1))return 0;
    return snprintf(out,cap,"%s%s",raw,cdn+sizeof(old)-1)<(int)cap;
}
'''
s=rep(s,"static int ps1_dc_front(",helper+"\nstatic int ps1_dc_front(")
# Real ID retained whenever available; only fill the download worker's
# private copy when disc reading failed. Covers remain path-keyed.
s=rep(s,"        valid_serial=id_ok(it->id);",
'''        valid_serial=id_ok(it->id);
        if(it->plat==PLAT_PS1 && !valid_serial && !cover_name_is_custom(it->path) &&
           ps1_v5_infer_serial(it->path,it->id,sizeof(it->id))){
            valid_serial=id_ok(it->id);
            log_printf("covers: ps1 SERIAL_FROM_CATALOG %s path=%s",it->id,it->path);
        }''')
# Filename search after .ntfs wrapper removed. Preserve actual paths.
s=rep(s,"            char real_cover_name[256];",
'''            char real_cover_name[256],ps1_clean[COVER_PATH_MAX];
            sf_strlcpy(ps1_clean,it->path,sizeof(ps1_clean));
            while(strip_one_ext(ps1_clean)){}''')
s=rep(s,"ps1_name_catalog_match(it->path,ps1_catalog,ps1_catalog_len,","ps1_name_catalog_match(ps1_clean,ps1_catalog,ps1_catalog_len,")
s=rep(s,"cover_dl_ps1_title_url(it->path,urls[nu],COVER_URL_MAX)","cover_dl_ps1_title_url(ps1_clean,urls[nu],COVER_URL_MAX)")
# Use raw GitHub mirror if CDN 404s. Independent serial sources used
# even when matching by name. Keep bounded list and special hack behavior.
s=rep(s,'            log_printf("covers: ps1 SEARCH serial=%s title_catalog=%d sources=%d path=%s",',
'''            if(!ps1_special && ps1_title_url_index>=0 && nu<COVER_DL_URLS &&
               ps1_v5_raw_fallback(urls[ps1_title_url_index],urls[nu],COVER_URL_MAX))nu++;
            log_printf("covers: ps1 SEARCH serial=%s title_catalog=%d sources=%d path=%s",''')
# The failed old code bypassed all search for legacy 768px images. Only
# skip if highest allowed native quality; keep existing valid fallback.
s=rep(s,"return rank>=ps1_native_rank(768,768);","return rank>=ps1_native_rank(2048,2048);")
# No quality search before obtaining a usable cover: use the reliable
# xlenore serial source first, then HD front, CDN and alternatives.
s=rep(s,"                memmove(urls+1,urls,(size_t)nu*sizeof(*urls));\n                sf_strlcpy(urls[0],hq,COVER_URL_MAX);nu++;",
'''                sf_strlcpy(urls[nu++],hq,COVER_URL_MAX);''')
# Persist each better valid image as soon as it decodes. Do not delete
# legacy originals; ps1_publish preserves managed prior file on failure.
a=s.index("        snprintf(nextbest,sizeof(nextbest)",s.index("static int ps1_fetch_native("))
b=s.index("    return failed?-1:0;",a)
s=s[:a]+r'''        snprintf(dest,sizeof(dest),"%s.%s",base,png?"png":"jpg");
        if(ps1_publish(io,tmp,dest,base,png)!=0){
            io->remove(io->ctx,tmp);failed=1;continue;
        }
        {
            char alt[COVER_PATH_MAX+24];
            snprintf(alt,sizeof(alt),"%s.%s",base,png?"jpg":"png");
            (void)io->remove(io->ctx,alt);
            snprintf(alt,sizeof(alt),"%s.backup.%s",base,png?"jpg":"png");
            (void)io->remove(io->ctx,alt);
        }
        bestq=q;
        best[0]=1;
        ps1_drop_processed(io,it);
        log_printf("covers: ps1 VERIFIED_NATIVE_SAVED %s %ux%u",dest,w,h);
    }
    if(best[0])return 1;
'''+s[b:]
s=rep(s,"        char nextbest[COVER_PATH_MAX+24];\n","")
# First attempt uses exact native sources; PSXDataCenter front HTML
# parser handles actual case-insensitive front href and .jpg paths.
# Fix relative redirect whitelist exact length (avoid off-by-one).
s=rep(s,'!strncmp(loc,"https://psxdatacenter.com/",25)','!strncmp(loc,"https://psxdatacenter.com/",sizeof("https://psxdatacenter.com/")-1)')
s=rep(s,'!strncmp(loc,"https://www.psxdatacenter.com/",29)','!strncmp(loc,"https://www.psxdatacenter.com/",sizeof("https://www.psxdatacenter.com/")-1)')
p.write_text(s)
# Matcher: exact title with region-aware existing rules; remove .ntfs
# suffix and image extension only in PS1-specific matcher. Region markers
# and game number preserved. Existing explicitly named special hacks remain.
p=Path("src/core/ps1_name_match.c");m=p.read_text()
m=rep(m,"    finish=strlen(base);","    finish=strlen(base);\n    if(finish>13 && sf_ends_with_i(base,\".ntfs[PSXISO]\"))finish-=13;")
# suffix comparison must work on bounded prefix rather than trailing NTFS.
m=rep(m,'!sf_stricmp(base+finish-4,".cue")','!sf_strnicmp(base+finish-4,".cue",4)')
for ext in ("bin","png","iso","chd","pbp"):
    m=rep(m,'!sf_stricmp(base+finish-4,".'+ext+'")','!sf_strnicmp(base+finish-4,".'+ext+'",4)')
p.write_text(m)
# Compile and exercise the REAL matcher and real compiled database with
# diverse title/region cases, including the customer's 404 regression.
art=Path("src/core/coverart.c").read_text()
func=art[art.index('#include "ps1_v5_index.inc"'):art.index("static int ps1_dc_front(")]
strip=art[art.index("static int strip_one_ext("):art.index("static int add(",art.index("static int strip_one_ext("))]
with tempfile.TemporaryDirectory() as td:
    c=Path(td)/"test.c";exe=Path(td)/"test"
    c.write_text('#include "util.h"\n#include "ps1_name_match.h"\n#include <stdio.h>\n#include <string.h>\n#include <assert.h>\n#define COVER_PATH_MAX 512\n'+strip+func+r'''
int main(void){
 char id[16],u[512];
 const char *samples[]={"Ace Combat 3.cue","Tekken 3 (USA).bin","Metal Gear Solid (USA) (Disc 1).cue","Crash Bandicoot (USA).iso","Resident Evil 2 (USA) (Disc 1).cue","Gran Turismo (USA).chd","Final Fantasy VII (USA) (Disc 1).pbp","Castlevania - Symphony of the Night (USA).bin.ntfs[PSXISO]"};
 int matched=0,i;
 for(i=0;i<8;i++){
   if(ps1_v5_infer_serial(samples[i],id,sizeof id)){printf("MATCH %s -> %s\n",samples[i],id);matched++;}else printf("UNMATCHED %s\n",samples[i]); fflush(stdout);
 }
 assert(ps1_v5_infer_serial(samples[0],id,sizeof id) && !strcmp(id,"SLUS00972"));
 assert(ps1_v5_infer_serial(samples[1],id,sizeof id) && !strcmp(id,"SLUS00402"));
 assert(ps1_v5_infer_serial(samples[3],id,sizeof id) && !strcmp(id,"SCUS94900"));
 assert(matched>=7);
 assert(!ps1_v5_infer_serial("Completely Nonexistent 99999.cue",id,sizeof id));
 assert(ps1_v5_raw_fallback("https://thumbnails.libretro.com/Sony%20-%20PlayStation/Named_Boxarts/Ace%20Combat.png",u,sizeof u));
 assert(!strcmp(u,"https://raw.githubusercontent.com/libretro-thumbnails/Sony_-_PlayStation/master/Named_Boxarts/Ace%20Combat.png"));
 assert(!ps1_v5_raw_fallback("https://wrong.invalid/a.png",u,sizeof u));
 return 0;
}
''')
    subprocess.run(["cc","-std=c99","-I","src/core",str(c),"src/core/ps1_name_match.c","src/core/util.c","-o",str(exe)],check=True)
    subprocess.run([str(exe)],check=True)
# Verify exact front source using REAL network bytes, independent of
# CDN fallback. Fail build if no genuine image was verified.
from PIL import Image
import io
ok=0
for sid in ("SLUS-00972","SCUS-94900","SLUS-00402","SLUS-00594"):
    try:
        page=get("https://psxdatacenter.com/games/"+sid+".html",3*1024*1024).decode("latin1")
        match=re.search(r'images/hires/[A-Za-z0-9_/-]+/'+sid+r'-F-ALL\.html',page,re.I)
        if not match:continue
        imgurl="https://psxdatacenter.com/"+match.group(0)[:-5]+".jpg"
        im=Image.open(io.BytesIO(get(imgurl,3*1024*1024)));im.load()
        print("LIVE PS1 HQ",sid,im.size,imgurl)
        if min(im.size)>=768 and max(im.size)<=2048:ok+=1
    except Exception as e:print("LIVE PS1 HQ unavailable",sid,repr(e))
assert ok>0,"No genuine native PS1 HD image verified"
print("V5: verified serial catalogue, multiple-source fallback, immediate native publication, unchanged PS1 case")
,'',rn,flags=re.I))
    for name in names:
        name=name+".png"
        if len(name.encode())<240:rows[name].add(serial.group(1)+serial.group(2))
assert len(rows)>2500,len(rows)
# For exact title duplicates preserve a deterministic bounded set of IDs.
# The native matcher chooses regional name first, not arbitrary serial.
items=sorted(rows)
with Path("src/core/ps1_v5_index.inc").open("w") as f:
    f.write("static const char ps1_v5_names[] =\n")
    # UTF-8 bytes emitted as fixed-width octal, no compiler locale dependency.
    def cstr(x):
        return '"'+''.join(chr(b) if 32<=b<127 and b not in (34,92) else '\\%03o'%b for b in x.encode())+'"'
    for name in items:f.write(cstr(name+"\n")+"\n")
    f.write(";\nstatic const struct {const char *name,*serial;} ps1_v5_ids[]={\n")
    for name in items:
        for serial in sorted(rows[name]):
            f.write("{"+cstr(name)+","+cstr(serial)+"},\n")
    f.write("{0,0}};\n")
print("PS1 V5 catalogue titles",len(rows),"serial mappings",sum(map(len,rows.values())))

p=Path("src/core/coverart.c");s=p.read_text()
s=rep(s,"plat==PLAT_PS1 ? 14","plat==PLAT_PS1 ? 15")
# Correct NTFS and extension normalization before metadata lookup, not the
# game library or scanner. Never modify the game file or launcher serial.
helper=r'''
#include "ps1_v5_index.inc"
static int ps1_v5_infer_serial(const char *path,char *id,size_t cap)
{
    char name[COVER_PATH_MAX],match[256];
    const char *leaf=strrchr(path,'/');
    size_t i;const char *found=NULL;
    sf_strlcpy(name,leaf?leaf+1:path,sizeof(name));
    while(strip_one_ext(name)){}
    if(!ps1_name_catalog_match(name,ps1_v5_names,sizeof(ps1_v5_names)-1,match,sizeof(match)))return 0;
    for(i=0;ps1_v5_ids[i].name;i++)if(!strcmp(match,ps1_v5_ids[i].name)){
        /* The regional title and disc have already been selected by the
           matcher. Multiple pressings of that exact release may differ
           in serial. This representative is for COVER lookup only. */
        if(!found)found=ps1_v5_ids[i].serial;
    }
    if(!found)return 0;
    sf_strlcpy(id,found,cap);
    return 1;
}
static int ps1_v5_raw_fallback(const char *cdn,char *out,size_t cap)
{
    static const char old[]="https://thumbnails.libretro.com/Sony%20-%20PlayStation/Named_Boxarts/";
    static const char raw[]="https://raw.githubusercontent.com/libretro-thumbnails/Sony_-_PlayStation/master/Named_Boxarts/";
    if(strncmp(cdn,old,sizeof(old)-1))return 0;
    return snprintf(out,cap,"%s%s",raw,cdn+sizeof(old)-1)<(int)cap;
}
'''
s=rep(s,"static int ps1_dc_front(",helper+"\nstatic int ps1_dc_front(")
# Real ID retained whenever available; only fill the download worker's
# private copy when disc reading failed. Covers remain path-keyed.
s=rep(s,"        valid_serial=id_ok(it->id);",
'''        valid_serial=id_ok(it->id);
        if(it->plat==PLAT_PS1 && !valid_serial && !cover_name_is_custom(it->path) &&
           ps1_v5_infer_serial(it->path,it->id,sizeof(it->id))){
            valid_serial=id_ok(it->id);
            log_printf("covers: ps1 SERIAL_FROM_CATALOG %s path=%s",it->id,it->path);
        }''')
# Filename search after .ntfs wrapper removed. Preserve actual paths.
s=rep(s,"            char real_cover_name[256];",
'''            char real_cover_name[256],ps1_clean[COVER_PATH_MAX];
            sf_strlcpy(ps1_clean,it->path,sizeof(ps1_clean));
            while(strip_one_ext(ps1_clean)){}''')
s=rep(s,"ps1_name_catalog_match(it->path,ps1_catalog,ps1_catalog_len,","ps1_name_catalog_match(ps1_clean,ps1_catalog,ps1_catalog_len,")
s=rep(s,"cover_dl_ps1_title_url(it->path,urls[nu],COVER_URL_MAX)","cover_dl_ps1_title_url(ps1_clean,urls[nu],COVER_URL_MAX)")
# Use raw GitHub mirror if CDN 404s. Independent serial sources used
# even when matching by name. Keep bounded list and special hack behavior.
s=rep(s,'            log_printf("covers: ps1 SEARCH serial=%s title_catalog=%d sources=%d path=%s",',
'''            if(!ps1_special && ps1_title_url_index>=0 && nu<COVER_DL_URLS &&
               ps1_v5_raw_fallback(urls[ps1_title_url_index],urls[nu],COVER_URL_MAX))nu++;
            log_printf("covers: ps1 SEARCH serial=%s title_catalog=%d sources=%d path=%s",''')
# The failed old code bypassed all search for legacy 768px images. Only
# skip if highest allowed native quality; keep existing valid fallback.
s=rep(s,"return rank>=ps1_native_rank(768,768);","return rank>=ps1_native_rank(2048,2048);")
# No quality search before obtaining a usable cover: use the reliable
# xlenore serial source first, then HD front, CDN and alternatives.
s=rep(s,"                memmove(urls+1,urls,(size_t)nu*sizeof(*urls));\n                sf_strlcpy(urls[0],hq,COVER_URL_MAX);nu++;",
'''                sf_strlcpy(urls[nu++],hq,COVER_URL_MAX);''')
# Persist each better valid image as soon as it decodes. Do not delete
# legacy originals; ps1_publish preserves managed prior file on failure.
a=s.index("        snprintf(nextbest,sizeof(nextbest)",s.index("static int ps1_fetch_native("))
b=s.index("    return failed?-1:0;",a)
s=s[:a]+r'''        snprintf(dest,sizeof(dest),"%s.%s",base,png?"png":"jpg");
        if(ps1_publish(io,tmp,dest,base,png)!=0){
            io->remove(io->ctx,tmp);failed=1;continue;
        }
        {
            char alt[COVER_PATH_MAX+24];
            snprintf(alt,sizeof(alt),"%s.%s",base,png?"jpg":"png");
            (void)io->remove(io->ctx,alt);
            snprintf(alt,sizeof(alt),"%s.backup.%s",base,png?"jpg":"png");
            (void)io->remove(io->ctx,alt);
        }
        bestq=q;
        best[0]=1;
        ps1_drop_processed(io,it);
        log_printf("covers: ps1 VERIFIED_NATIVE_SAVED %s %ux%u",dest,w,h);
    }
    if(best[0])return 1;
'''+s[b:]
s=rep(s,"        char nextbest[COVER_PATH_MAX+24];\n","")
# First attempt uses exact native sources; PSXDataCenter front HTML
# parser handles actual case-insensitive front href and .jpg paths.
# Fix relative redirect whitelist exact length (avoid off-by-one).
s=rep(s,'!strncmp(loc,"https://psxdatacenter.com/",25)','!strncmp(loc,"https://psxdatacenter.com/",sizeof("https://psxdatacenter.com/")-1)')
s=rep(s,'!strncmp(loc,"https://www.psxdatacenter.com/",29)','!strncmp(loc,"https://www.psxdatacenter.com/",sizeof("https://www.psxdatacenter.com/")-1)')
p.write_text(s)
# Matcher: exact title with region-aware existing rules; remove .ntfs
# suffix and image extension only in PS1-specific matcher. Region markers
# and game number preserved. Existing explicitly named special hacks remain.
p=Path("src/core/ps1_name_match.c");m=p.read_text()
m=rep(m,"    finish=strlen(base);","    finish=strlen(base);\n    if(finish>13 && sf_ends_with_i(base,\".ntfs[PSXISO]\"))finish-=13;")
# suffix comparison must work on bounded prefix rather than trailing NTFS.
m=rep(m,'!sf_stricmp(base+finish-4,".cue")','!sf_strnicmp(base+finish-4,".cue",4)')
for ext in ("bin","png","iso","chd","pbp"):
    m=rep(m,'!sf_stricmp(base+finish-4,".'+ext+'")','!sf_strnicmp(base+finish-4,".'+ext+'",4)')
p.write_text(m)
# Compile and exercise the REAL matcher and real compiled database with
# diverse title/region cases, including the customer's 404 regression.
art=Path("src/core/coverart.c").read_text()
func=art[art.index('#include "ps1_v5_index.inc"'):art.index("static int ps1_dc_front(")]
strip=art[art.index("static int strip_one_ext("):art.index("static int add(",art.index("static int strip_one_ext("))]
with tempfile.TemporaryDirectory() as td:
    c=Path(td)/"test.c";exe=Path(td)/"test"
    c.write_text('#include "util.h"\n#include "ps1_name_match.h"\n#include <stdio.h>\n#include <string.h>\n#include <assert.h>\n#define COVER_PATH_MAX 512\n'+strip+func+r'''
int main(void){
 char id[16],u[512];
 const char *samples[]={"Ace Combat 3.cue","Tekken 3 (USA).bin","Metal Gear Solid (USA) (Disc 1).cue","Crash Bandicoot (USA).iso","Resident Evil 2 (USA) (Disc 1).cue","Gran Turismo (USA).chd","Final Fantasy VII (USA) (Disc 1).pbp","Castlevania - Symphony of the Night (USA).bin.ntfs[PSXISO]"};
 int matched=0,i;
 for(i=0;i<8;i++){
   if(ps1_v5_infer_serial(samples[i],id,sizeof id)){printf("MATCH %s -> %s\n",samples[i],id);matched++;}else printf("UNMATCHED %s\n",samples[i]); fflush(stdout);
 }
 assert(ps1_v5_infer_serial(samples[0],id,sizeof id) && !strcmp(id,"SLUS00972"));
 assert(matched>=5);
 assert(!ps1_v5_infer_serial("Completely Nonexistent 99999.cue",id,sizeof id));
 assert(ps1_v5_raw_fallback("https://thumbnails.libretro.com/Sony%20-%20PlayStation/Named_Boxarts/Ace%20Combat.png",u,sizeof u));
 assert(!strcmp(u,"https://raw.githubusercontent.com/libretro-thumbnails/Sony_-_PlayStation/master/Named_Boxarts/Ace%20Combat.png"));
 assert(!ps1_v5_raw_fallback("https://wrong.invalid/a.png",u,sizeof u));
 return 0;
}
''')
    subprocess.run(["cc","-std=c99","-I","src/core",str(c),"src/core/ps1_name_match.c","src/core/util.c","-o",str(exe)],check=True)
    subprocess.run([str(exe)],check=True)
# Verify exact front source using REAL network bytes, independent of
# CDN fallback. Fail build if no genuine image was verified.
from PIL import Image
import io
ok=0
for sid in ("SLUS-00972","SCUS-94900","SLUS-00402","SLUS-00594"):
    try:
        page=get("https://psxdatacenter.com/games/"+sid+".html",3*1024*1024).decode("latin1")
        match=re.search(r'images/hires/[A-Za-z0-9_/-]+/'+sid+r'-F-ALL\.html',page,re.I)
        if not match:continue
        imgurl="https://psxdatacenter.com/"+match.group(0)[:-5]+".jpg"
        im=Image.open(io.BytesIO(get(imgurl,3*1024*1024)));im.load()
        print("LIVE PS1 HQ",sid,im.size,imgurl)
        if min(im.size)>=768 and max(im.size)<=2048:ok+=1
    except Exception as e:print("LIVE PS1 HQ unavailable",sid,repr(e))
assert ok>0,"No genuine native PS1 HD image verified"
print("V5: verified serial catalogue, multiple-source fallback, immediate native publication, unchanged PS1 case")
