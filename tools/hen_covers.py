"""Apply after the HEN v15.79 integration, before the PPU build."""
from pathlib import Path
def edit(path):
    global file,s
    file=Path(path)
    s=file.read_text()
def sub(a,b,n=1):
    global s
    assert s.count(a)==n,(file,a[:60],s.count(a))
    s=s.replace(a,b)
def save():
    file.write_text(s)

edit('sfo.xml')
sub('01.10','01.19',2)
save()
edit('src/ps3/ps3_fs.c')
sub('    sysFsMkdir(SF_DATA_DIR, 0777);','''    sysFsMkdir(SF_DATA_DIR, 0777);
    sysFsMkdir("/dev_hdd0/tmp/spookyflow",0777);
    sysFsMkdir("/dev_hdd0/tmp/spookyflow/downloaded",0777);
    sysFsMkdir("/dev_hdd0/GAMES",0777);
    sysFsMkdir("/dev_hdd0/GAMEZ",0777);
    sysFsMkdir("/dev_hdd0/PS3ISO",0777);
    sysFsMkdir("/dev_hdd0/PS2ISO",0777);
    sysFsMkdir("/dev_hdd0/PSXISO",0777);''')
save()
edit('src/core/app.h')
sub('int   auto_covers_started;', 'int cover_launch_retries; double cover_retry_at;\n    int   auto_covers_started;')
save()
edit('src/core/app.c')
a=s.index('    /* V15.37: include PS1')
b=s.index('    for (t = 0;',a)
s=s[:a]+'''    /* All six existing tabs. BDISO uses the separate locked movie callback. */
'''+s[b:]
sub('if (automatic && t != PLAT_SNES && t != PLAT_PS1 && t != PLAT_ARCADE) continue;', '/* Same eligibility for counting and filling. */',2)
sub('    d->io = &a->host.covers->io;', '''    /* Prioritize the visible disc without reordering the game library. */
    if (automatic && a->tab>=PLAT_PS1 && a->tab<=PLAT_BDISO) {
        int selected=a->view[a->tab].sel;
        GameList *list=&a->lib->tab[a->tab];
        if(selected>=0 && selected<list->count){
            const char *path=lib_path(a->lib,&list->games[selected]);
            for(i=0;i<d->n;i++) if(d->item[i].plat==a->tab && !strcmp(path,d->item[i].path)){
                CoverDlItem first=d->item[i];
                memmove(d->item+1,d->item,(size_t)i*sizeof(first));
                d->item[0]=first;
                break;
            }
        }
    }
    d->io = &a->host.covers->io;''')
sub('        a->auto_covers_started = 0;', '        a->cover_launch_retries=0; a->cover_retry_at=0;\n        a->auto_covers_started = 0;')
sub('!a->auto_covers_started &&','!a->auto_covers_started && a->time>=a->cover_retry_at &&')
sub('        log_printf("covers: auto scan skipped', '''        if(a->cover_launch_retries<3){
            a->cover_retry_at=a->time+2.0*(++a->cover_launch_retries);
            a->auto_covers_started=0;
        }
        log_printf("covers: auto scan skipped''')
save()

edit('src/ps3/sf_bdiso_art.c')
for name,label in [('poster_es','TMDB-ES'),('poster','TMDB-default')]:
    a='        snprintf(url,sizeof(url),"https://image.tmdb.org/t/p/w500%s",'+name+');'
    sub(a,a.replace('w500','w780')+'\n        movie_candidate(candidates,&count,MOVIE_CAND_MAX,url,"'+label+'-HD");\n'+a)
sub('if(y>=1920 && y<=2035)',"if(strspn(word,\"0123456789\")==4 && y>=1920 && y<=2035 && (o || clean[i]))")
save()
edit('src/core/coverart.c')
a=s.index('    /* 0.9.4: first the server',s.index('int cover_dl_urls('))
b=s.index('    return n;\n}',s.index('/* GameTDB',a))
s=s[:a]+r'''    if (plat!=PLAT_PS1 && plat!=PLAT_PS2 && plat!=PLAT_PS3) return 0;
    if (strlen(id)!=9) return 0;
    char serial[16],cnf[16],pre[5];
    snprintf(serial,sizeof serial,"%.4s-%.5s",id,id+4);
    snprintf(cnf,sizeof cnf,"%.4s_%.3s.%.2s",id,id+4,id+7);
    snprintf(pre,sizeof pre,"%.4s",id);
    for(r=0;serial[r];r++)serial[r]=(char)sf_toupper(serial[r]);
    for(r=0;cnf[r];r++)cnf[r]=(char)sf_toupper(cnf[r]);
    for(r=0;pre[r];r++)pre[r]=(char)sf_toupper(pre[r]);
#define HEN_URL(...) do { if(n<max){ int z=snprintf(out[n],COVER_URL_MAX,__VA_ARGS__); if(z>0 && z<COVER_URL_MAX)n++; } } while(0)
    if(plat==PLAT_PS3){
        char c=pre[2];
        const char *reg=c=='E'?"EN":c=='J'?"JA":c=='K'?"KO":(c=='A'||c=='H')?"ZH":"US";
        const char *alt=!strcmp(reg,"US")?"EN":"US";
        HEN_URL("https://art.gametdb.com/ps3/coverHQ/%s/%s.jpg",reg,id);
        HEN_URL("https://raw.githubusercontent.com/st-alves/ps3-covers/main/covers/default/%s.jpg",serial);
        HEN_URL("https://raw.githubusercontent.com/SvenGDK/PSMT-Covers/main/PS3/%s.JPG",id);
        HEN_URL("https://art.gametdb.com/ps3/coverHQ/%s/%s.jpg",alt,id);
        HEN_URL("https://raw.githubusercontent.com/aldostools/Resources/main/COV/%s.JPG",id);
        HEN_URL("https://art.gametdb.com/ps3/cover/%s/%s.jpg",reg,id);
        HEN_URL("https://art.gametdb.com/ps3/cover/%s/%s.jpg",alt,id);
        HEN_URL("http://gamecovers.free.fr/download.php?file=%s.jpg",id);
    }else{
        const char *sys=plat==PLAT_PS1?"ps1":"ps2";
        HEN_URL("https://raw.githubusercontent.com/xlenore/%s/main/covers/default/%s.jpg",plat==PLAT_PS1?"psx-covers":"ps2-covers",serial);
        HEN_URL("https://rpdbs3.gerbilsoft.com/%s/cover/%s/%s.jpg",sys,pre,serial);
        HEN_URL("http://gamecovers.free.fr/download.php?file=%s.jpg",cnf);
    }
#undef HEN_URL
''' +s[b:]
# Do not change the serial of a game in the library. Resolve filenames only for cover lookup.
a=s.index('void cover_dl_run(')
s=s[:a]+r'''
static int hen_serial(const char *path,char out[16],int plat){
    const char *p=strrchr(path,'/');
    p=p?p+1:path;
    for(;*p;p++){
        int i,j=0;
        char id[10];
        if(p!=path && (sf_isalpha(p[-1])||sf_isdigit(p[-1])))continue;
        for(i=0;i<4 && sf_isalpha(p[j]);i++,j++)id[i]=sf_toupper(p[j]);
        if(i!=4)continue;
        if(plat==PLAT_PS3){
            if(!strchr("BNMS",id[0]) || !strchr("CLP",id[1]))continue;
        }else if(id[0]!='S' || !strchr("CL",id[1]))continue;
        if(p[j]=='-'||p[j]=='_'||p[j]==' ')j++;
        for(;i<9;i++){
            if(i==7 && p[j]=='.')j++;
            if(!sf_isdigit(p[j]))break;
            id[i]=p[j++];
        }
        if(i==9 && !sf_isdigit(p[j]) && !sf_isalpha(p[j])){
            id[9]=0; memcpy(out,id,10);return 1;
        }
    }
    return 0;
}
static int hen_dimensions(const uint8_t *b,uint32_t n,int png,unsigned *w,unsigned *h){
    unsigned p=2;
    *w=*h=0;
    if(n<64)return 0;
    if(png){
        if(memcmp(b+12,"IHDR",4)||memcmp(b+n-8,"IEND",4)||b[16]||b[17]||b[20]||b[21])return 0;
        *w=256u*b[18]+b[19];*h=256u*b[22]+b[23];
    }else{
        if(b[n-2]!=255 || b[n-1]!=217)return 0;
        while(p+9<n && b[p]==255){
            unsigned m=b[p+1],l=b[p+2]*256u+b[p+3];
            if(m==255){p++;continue;}
            if(l<2 || p+2+l>n || m==218)break;
            if((m==192||m==193||m==194)&&l>=8){
                *w=256u*b[p+7]+b[p+8];*h=256u*b[p+5]+b[p+6];break;
            }
            p+=l+2;
        }
    }
    return *w>=96 && *h>=96 && *w<=2048 && *h<=2048 && *w*10<=*h*13;
}
static void hen_report(const CoverIO *io,const CoverDl *d,int last,int hd,int writes){
    char t[400];
    int n=snprintf(t,sizeof t,"MI PS3 HEN 01.19\nTotal=%d\nProcesados=%d\nNuevas=%d\nExistentes=%d\nSinID=%d\nNoEncontradas=%d\nErrores=%d\nUltimoHTTPJuegos=%d\nJuegos1080oMas=%d\nFallosEscrituraJuegos=%d\n",d->n,d->pos,d->n_got,d->n_have,d->n_noid,d->n_missing,d->n_error,last,hd,writes);
    if(io->write_file && n>0 && n<(int)sizeof t)
        io->write_file(io->ctx,COVER_DL_DIR "/estado_119.txt",t,n,"",0);
}
''' +s[a:]
sub('    int i, streak = 0, logged_tls = 0, odd = 0;', '''    int i, streak = 0, logged_tls = 0, odd = 0;
    int last_http=0,hd=0,writes=0,backoff[4]={0};''')
sub('    if (io->mkdir) io->mkdir(io->ctx, COVER_DL_DIR);','''    if (io->mkdir) io->mkdir(io->ctx, COVER_DL_DIR);
    hen_report(io,d,0,0,0);''')
sub('        int ps1_title_url_index=-1,','''        int sony=it->plat==PLAT_PS1 || it->plat==PLAT_PS2 || it->plat==PLAT_PS3;
        int title_mirror=-1;
        int ps1_title_url_index=-1,''')
sub('        valid_serial=id_ok(it->id);','''        valid_serial=id_ok(it->id);
        if(sony && (!valid_serial || strlen(it->id)!=9)){
            it->id[0]=0;
            valid_serial=hen_serial(it->path,it->id,it->plat);
        }''')
sub('if (d->auto_mode && it->plat!=PLAT_PS1 &&','if (d->auto_mode && !sony &&')
sub('if (not_found_only && miss_path[0]', 'if (!sony && not_found_only && miss_path[0]')
sub('        if(it->plat==PLAT_SNES) {\n            char real_names',r'''        if(it->plat==PLAT_PS1 && !ps1_special && ps1_title_url_index>=0 && nu<COVER_DL_URLS){
            const char *tail=strstr(urls[ps1_title_url_index],"/Named_Boxarts/");
            if(tail){
                int z=snprintf(urls[nu],COVER_URL_MAX,"https://raw.githubusercontent.com/libretro-thumbnails/Sony_-_PlayStation/master%s",tail);
                if(z>0 && z<COVER_URL_MAX){
                    title_mirror=nu++;
                    char tmp[COVER_URL_MAX];
                    sf_strlcpy(tmp,urls[title_mirror],sizeof tmp);
                    sf_strlcpy(urls[title_mirror],urls[ps1_title_url_index],COVER_URL_MAX);
                    sf_strlcpy(urls[ps1_title_url_index],tmp,COVER_URL_MAX);
                }
            }
        }
        if(it->plat==PLAT_PS1 && valid_serial && !ps1_special && nu<COVER_DL_URLS &&
           (!strncmp(it->id,"SLUS",4)||!strncmp(it->id,"SCUS",4))){
            const char *name=strrchr(it->path,'/');
            name=name?name+1:it->path;
            if(sf_isalpha(*name)){
                memmove(urls+1,urls,(size_t)nu*sizeof *urls);
                if(ps1_title_url_index>=0)ps1_title_url_index++;
                if(title_mirror>=0)title_mirror++;
                snprintf(urls[0],COVER_URL_MAX,"https://psxdatacenter.com/images/hires/U/%c/%.4s-%.5s/%.4s-%.5s-F-ALL.jpg",
                    sf_toupper(*name),it->id,it->id+4,it->id,it->id+4);
                nu++;
            }
        }
        if(it->plat==PLAT_SNES) {
            char real_names''')
sub('it->plat==PLAT_PS1 && u==ps1_title_url_index','it->plat==PLAT_PS1 && (u==ps1_title_url_index || u==title_mirror)')
sub('            sf_strlcpy(url, urls[u], sizeof(url));','''            unsigned iw=0,ih=0;
            int site=strstr(urls[u],"art.gametdb.com/")?0:strstr(urls[u],"raw.githubusercontent.com/")?1:
                     strstr(urls[u],"psxdatacenter.com/")?2:strstr(urls[u],"rpdbs3.gerbilsoft.com/")?3:-1;
            if(sony && !ps1_special && site>=0 && backoff[site]>i && u+1<nu)continue;
            sf_strlcpy(url, urls[u], sizeof(url));''')
sub('            if (st != 404) not_found_only = 0;', '''            if(sony){
                last_http=st;
                if(site>=0 && (st==COVER_HTTP_DNS || st==COVER_HTTP_NET || st==429 || st>=500))
                    backoff[site]=i+3;
                if(st==200 && (!is_image(buf,len,&png)||!hen_dimensions(buf,len,png,&iw,&ih))){
                    not_found_only=0;offline=0;continue;
                }
            }
            if (st != 404) not_found_only = 0;''')
sub('                    got = 1;\n                    log_printf("covers: downloaded', '''                    got = 1;
                    if(sony && ih>=1080)hd++;
                    log_printf("covers: downloaded''')
sub('                    log_printf("covers: could not write %s", f);','''                    if(sony){writes++;writeerr=1;break;}
                    log_printf("covers: could not write %s", f);''')
sub('} else if (writeerr && (it->plat==PLAT_SNES','} else if(sony && writeerr){ it->state=DL_ERROR;d->n_error++;\n        } else if (writeerr && (it->plat==PLAT_SNES')
sub('        d->pos = i + 1;', '''        d->pos = i + 1;
        if(sony && (i<3 || (i%32)==0))hen_report(io,d,last_http,hd,writes);''')
sub('    arcade_boxart_index_free(&arcade_boxart);','    hen_report(io,d,last_http,hd,writes);\n    arcade_boxart_index_free(&arcade_boxart);')
save()
# Match the loader and negative-cache probe to the same fallback ID as the downloader.
sub('int cover_candidates(int plat,','static int hen_serial(const char *path,char out[16],int plat);\nint cover_candidates(int plat,')
sub("    slash = strrchr(game_path, '/');", """    char fallback[16];
    if(plat>=PLAT_PS1 && plat<=PLAT_PS3 && (!id || strlen(id)!=9) &&
       hen_serial(game_path,fallback,plat)) id=fallback;
    slash = strrchr(game_path, '/');""")
# A .BIN.ENC without a serial can still have an exact regional PS2 boxart.
sub('it->plat!=PLAT_PS1 && it->plat!=PLAT_SNES && it->plat!=PLAT_ARCADE) {\n            it->state=DL_NOID;', 'it->plat!=PLAT_PS1 && it->plat!=PLAT_PS2 && it->plat!=PLAT_SNES && it->plat!=PLAT_ARCADE) {\n            it->state=DL_NOID;')
sub('        if(it->plat==PLAT_PS1 && !ps1_special && ps1_title_url_index',r'''        if(it->plat==PLAT_PS2 && nu<COVER_DL_URLS){
            char exact[COVER_URL_MAX];
            if(cover_dl_ps1_title_url(it->path,exact,sizeof exact)){
                const char *tail=strstr(exact,"/Named_Boxarts/");
                if(tail){
                    int z=snprintf(urls[nu],COVER_URL_MAX,"https://raw.githubusercontent.com/libretro-thumbnails/Sony_-_PlayStation_2/master%s",tail);
                    if(z>0 && z<COVER_URL_MAX)title_mirror=nu++;
                }
            }
        }
        if(it->plat==PLAT_PS1 && !ps1_special && ps1_title_url_index''')
sub('it->plat==PLAT_PS1 && (u==ps1_title_url_index || u==title_mirror)','(it->plat==PLAT_PS1 || it->plat==PLAT_PS2) && (u==ps1_title_url_index || u==title_mirror)')
save()
# Look inside the ISO for disc builds without the optional 0x810 serial.
# Cover-only reader, leaving mounting and boot logic unchanged.
sub('#include "coverart.h"','#include "coverart.h"\n#include "sfo.h"')
sub('static int load_job(',r'''static uint32_t hen_le(const unsigned char *p){
    return p[0]|(p[1]<<8)|(p[2]<<16)|((uint32_t)p[3]<<24);
}
static int hen_sfo_id(const CoverIO *io,const char *path,char *out){
    unsigned char b[2048];
    uint32_t lba,size;
    const char *names[2]={"PS3_GAME","PARAM.SFO"};
    if(!io->read_at || !sf_ends_with_i(path,".iso"))return 0;
    if(io->read_at(io->ctx,path,32768,b,2048)!=2048 || b[0]!=1 ||
        memcmp(b+1,"CD001",5) || b[156]<34 || b[128]!=0 || b[129]!=8)return 0;
    lba=hen_le(b+158);size=hen_le(b+166);
    for(int k=0;k<2;k++){
        int found=0;
        unsigned n=strlen(names[k]);
        for(unsigned off=0;off<size && off<65536 && !found;off+=2048){
            if(io->read_at(io->ctx,path,(uint64_t)lba*2048+off,b,2048)!=2048)return 0;
            for(unsigned t=0;t+34<=2048 && b[t];t+=b[t]){
                unsigned len=b[t],z=b[t+32];
                if(len<34 || t+len>2048 || 33+z>len)return 0;
                if((z==n || (z==n+2 && !memcmp(b+t+33+n,";1",2))) &&
                   !memcmp(b+t+33,names[k],n) && (!!(b[t+25]&2)==(k==0))){
                    lba=hen_le(b+t+2);size=hen_le(b+t+10);found=1;break;
                }
            }
        }
        if(!found)return 0;
    }
    if(size<20 || size>65536)return 0;
    unsigned char *data=malloc(size);char id[64];int ok=0;
    if(!data)return 0;
    if(io->read_at(io->ctx,path,(uint64_t)lba*2048,data,size)==(int)size &&
       sfo_get_str(data,size,"TITLE_ID",id,sizeof id)==0)
        ok=title_normalize_id(id,strlen(id),out,16);
    free(data);return ok;
}
static int load_job(''')
sub('                if(cover_has_art(&L->io,j->plat,','                if(j->plat==PLAT_PS3 && !checkid[0])hen_sfo_id(&L->io,j->path,checkid);\n                if(cover_has_art(&L->io,j->plat,')
sub('    *year = 0;                     /* no release-year','    if(j->plat==PLAT_PS3 && !id[0])hen_sfo_id(&L->io,j->path,id);\n    *year = 0;                     /* no release-year')
sub('        valid_serial=id_ok(it->id);','        if(it->plat==PLAT_PS3 && !it->id[0])hen_sfo_id(io,it->path,it->id);\n        valid_serial=id_ok(it->id);')
sub('    int last_http=0,','    int startup_retry=0;\n    int last_http=0,')
sub('                if ((st == 301', '''                if(sony && !startup_retry && !d->cancel && d->n_got==0 &&
                   (st==COVER_HTTP_NET||st==COVER_HTTP_DNS) && io->sleep_ms){
                    startup_retry=1;
                    io->sleep_ms(io->ctx,450);
                    if(!d->cancel){len=0;loc[0]=0;
                        st=d->http(d->http_ctx,url,buf,COVER_DL_MAX_BYTES,&len,loc,sizeof loc);}
                }
                if ((st == 301''')
save()
# V1.17: preserve all original files. Separate paths per quality tier and platform.
edit('src/ps3/render_tiny3d.c')
sub('int ps3_render_init_covers(void)', '''static u32 cover_stride=R_COVER_SLOT_BYTES;
int sf_hd_slots(void){return cover_stride>R_COVER_SLOT_BYTES;}
int ps3_render_init_covers(void)''')
sub('    u8 *mem = (u8 *)tiny3d_AllocTexture((u32)R_COVER_SLOTS * (u32)R_COVER_SLOT_BYTES);','''    cover_stride=768u*896u*2u;
    u8 *mem=(u8 *)tiny3d_AllocTexture(R_COVER_SLOTS*cover_stride);
    if(!mem){
        cover_stride=R_COVER_SLOT_BYTES;
        mem=(u8 *)tiny3d_AllocTexture(R_COVER_SLOTS*cover_stride);
    }''')
sub('(size_t)i * R_COVER_SLOT_BYTES','(size_t)i * cover_stride')
sub('memset(g_cover_mem[i], 0, R_COVER_SLOT_BYTES)','memset(g_cover_mem[i], 0, cover_stride)')
sub('w * h * 2 > R_COVER_SLOT_BYTES','w * h * 2 > cover_stride')
save()
edit('src/core/cover_cache.c')
sub('cc->slot[i].state != CC_FAILED && tab != PLAT_BDISO','''cc->slot[i].state != CC_FAILED && tab != PLAT_BDISO &&
        !(tab>=PLAT_PS1 && tab<=PLAT_PS3 && cc->slot[i].state==CC_READY)''')
save()
edit('src/core/coverart.c')
sub('    return (uint8_t)(plat==PLAT_PS1 ? 7 :','    if(plat>=PLAT_PS1 && plat<=PLAT_PS3)return 9;\n    return (uint8_t)(plat==PLAT_PS1 ? 7 :')
sub('void cover_tex_size(int plat, int *w, int *h)\n{','''extern int sf_hd_slots(void) __attribute__((weak));
static int large_slots(void){return sf_hd_slots && sf_hd_slots();}
void cover_tex_size(int plat, int *w, int *h)
{
    if(plat>=PLAT_PS1 && plat<=PLAT_PS3 && large_slots()){
        *w=plat==PLAT_PS2?640:768;*h=plat==PLAT_PS1?768:896;
        return;
    }''')
sub('malloc(R_COVER_SLOT_BYTES)','malloc(large_slots()?768u*896u*2u:R_COVER_SLOT_BYTES)')
sub('int cover_candidates(int plat,',r'''static void quality_base(int plat,const char *path,int full,char *out,size_t cap){
    char stem[COVER_PATH_MAX];
    cover_cache_stem(COVER_DL_DIR,plat,path,0,stem,sizeof stem);
    snprintf(out,cap,"%s/%s/%s_%s",COVER_DL_DIR,full?"FHD":"HD",
             k_plat_dir[plat],strrchr(stem,'/')+1);
}
int cover_candidates(int plat,''')
sub('    if (name[0]) n = add(out, n, max, COVER_DL_DIR, "/", name);','''    if(plat>=PLAT_PS1 && plat<=PLAT_PS3){
        if(n<max)quality_base(plat,game_path,1,out[n++].base,COVER_PATH_MAX);
        if(n<max)quality_base(plat,game_path,0,out[n++].base,COVER_PATH_MAX);
    }
    if (name[0]) n = add(out, n, max, COVER_DL_DIR, "/", name);''')
sub('    if (io->mkdir) io->mkdir(io->ctx, COVER_DL_DIR);','''    if(io->mkdir){
        io->mkdir(io->ctx,COVER_DL_DIR);
        io->mkdir(io->ctx,COVER_DL_DIR "/FHD");
        io->mkdir(io->ctx,COVER_DL_DIR "/HD");
    }''')
sub('static int hen_dimensions(const uint8_t *b,uint32_t n,int png,unsigned *w,unsigned *h){',
    'static int hen_header(const uint8_t *b,uint32_t n,int png,unsigned *w,unsigned *h,int complete){')
sub('||memcmp(b+n-8,"IEND",4)','||(complete && memcmp(b+n-8,"IEND",4))')
sub('if(b[n-2]!=255 || b[n-1]!=217)','if(complete && (b[n-2]!=255 || b[n-1]!=217))')
sub('static void hen_report(',r'''static int hen_dimensions(const uint8_t *b,uint32_t n,int png,unsigned *w,unsigned *h){
    return hen_header(b,n,png,w,h,1);
}
static unsigned quality(int plat,unsigned w,unsigned h){
    if(h<720 || w<480 || w*10<h*6 || w*10>h*12)return 0;
    if(plat==PLAT_PS1 && w*10<h*8)return 0;
    unsigned full=h>=1080 && w>=(plat==PLAT_PS1?960u:plat==PLAT_PS2?700u:780u);
    return full*10000000u+w*h;
}
static unsigned local_quality(const CoverIO *io,CoverDlItem *it,uint8_t *buf){
    CoverCand c[6]; char file[COVER_PATH_MAX+16]; int png=0;
    unsigned w,h,best=0;
    if(!io->read_at || !io->is_file)return 20000000u;
    int n=cover_candidates(it->plat,it->path,it->is_dir,it->id,NULL,c,6);
    for(int j=0;j<n;j++)for(int e=0;e<SF_ARRAY_LEN(k_exts);e++){
        snprintf(file,sizeof file,"%s%s",c[j].base,k_exts[e]);
        if(!io->is_file(io->ctx,file))continue;
        int len=io->read_at(io->ctx,file,0,buf,65536);
        if(len<64 || !is_image(buf,len,&png) || !hen_header(buf,len,png,&w,&h,0))continue;
        unsigned q=quality(it->plat,w,h);
        if(q>best)best=q;
        if(best>=10000000u)return best;
    }
    return best;
}
static void hen_report(''')
sub('        int title_mirror=-1;', '''        int title_mirror=-1,had_old=0,best_png=0;
        unsigned previous=0,best_q=0,best_len=0;
        uint8_t *best_data=NULL;''')
sub('        if (cover_has_art(io,it->plat,it->path,it->is_dir,it->size,\n                          ps1_special?"":it->id)) {','''        had_old=cover_has_art(io,it->plat,it->path,it->is_dir,it->size,ps1_special?"":it->id);
        if(sony && had_old)previous=local_quality(io,it,buf);
        if (had_old && (!sony || previous>=10000000u || (cover_name_is_custom(it->path) && !ps1_special))) {''')
sub('                if(it->plat==PLAT_ARCADE) {\n                    uint8_t *jpeg=NULL;', '''                if(sony){
                    unsigned q=quality(it->plat,iw,ih);
                    if(q<=previous || q<=best_q)continue;
                    if(q>=10000000u){
                        free(best_data);best_data=NULL;
                        best_png=png;best_q=q;best_len=len;
                        break;
                    }
                    uint8_t *tmp=realloc(best_data,len);
                    if(tmp){
                        best_data=tmp;memcpy(best_data,buf,len);
                        best_png=png;best_q=q;best_len=len;
                    }
                    continue;
                }
                if(it->plat==PLAT_ARCADE) {
                    uint8_t *jpeg=NULL;''')
sub('        if (got) {\n            it->state = DL_GOT;',r'''        if(sony && best_q && !d->cancel){
            char base[COVER_PATH_MAX],dest[COVER_PATH_MAX+8];
            quality_base(it->plat,it->path,best_q>=10000000u,base,sizeof base);
            snprintf(dest,sizeof dest,"%s.%s",base,best_png?"png":"jpg");
            if(io->write_file && !io->write_file(io->ctx,dest,best_data?best_data:buf,best_len,"",0)){
                got=1;
                if(best_q>=10000000u)hd++;
                if(io->cache_dir && io->remove){
                    cover_cache_stem(io->cache_dir,it->plat,it->path,it->size,base,sizeof base);
                    snprintf(dest,sizeof dest,"%s.cvr",base);
                    io->remove(io->ctx,dest);
                }
            }else{writes++;writeerr=1;}
        }
        free(best_data);
        if(sony && had_old && !got && !writeerr && !neterr){
            it->state=DL_HAVE;d->n_have++;goto next;
        }
        if (got) {
            it->state = DL_GOT;''')
save()
# HD downloads from a completed sweep can be checked again manually.
# Legacy originals are never removed, including user-provided images.
sub('static unsigned local_quality(const CoverIO *io,CoverDlItem *it,uint8_t *buf)', 'static unsigned local_quality(const CoverIO *io,CoverDlItem *it,uint8_t *buf,int automatic)')
sub('        if(q>best)best=q;', '''        if(j==1 && q && automatic)return 20000000u;
        if(q>best)best=q;''')
sub('previous=local_quality(io,it,buf);','previous=local_quality(io,it,buf,d->auto_mode);')
sub('        if(sony && best_q && !d->cancel){','''        if(sony && best_q && !d->cancel){''')
# Avoid returning a stale processed image when an upgrade races the image worker.
sub('        snprintf(f, sizeof(f), "%s.cvr", stem);\n        if(j->plat==PLAT_SNES)', '''        if(j->plat>=PLAT_PS1 && j->plat<=PLAT_PS3 && L->io.is_file){
            char hb[COVER_PATH_MAX];
            for(int full=1;full>=0;full--){
                quality_base(j->plat,j->path,full,hb,sizeof hb);
                snprintf(f,sizeof f,"%s.jpg",hb);
                int exists=L->io.is_file(L->io.ctx,f);
                if(!exists){snprintf(f,sizeof f,"%s.png",hb);exists=L->io.is_file(L->io.ctx,f);}
                if(exists){sf_strlcat(stem,full?"_fhd":"_hd",sizeof stem);break;}
            }
        }
        snprintf(f, sizeof(f), "%s.cvr", stem);
        if(j->plat==PLAT_SNES)''')
save()
# 1.19: never treat an HD file as a completed FHD download.
edit('src/core/coverart.c')
sub('        if(j==1 && q && automatic)return 20000000u;', '        (void)automatic;')
sub('if(!io->read_at || !io->is_file)return 20000000u;', 'if(!io->read_at || !io->is_file)return 0;')
sub('plat<=PLAT_PS3)return 9;', 'plat<=PLAT_PS3)return 11;')
sub('    if (!valid_serial && it->plat!=PLAT_PS1 && it->plat!=PLAT_PS2 && it->plat!=PLAT_SNES && it->plat!=PLAT_ARCADE) {','    if (!valid_serial && !sony && it->plat!=PLAT_SNES && it->plat!=PLAT_ARCADE) {')
sub('static void hen_report(',r'''
#define FRONT_INDEX "/dev_hdd0/game/SPKF00001/USRDIR/fronts.tsv"
#define FRONT_LIMIT (3u*1024u*1024u)
typedef struct {char *data; char **rows; int n;} FrontIndex;
static void fronts_open(FrontIndex *a,const CoverIO *io){
    if(!io->read_at || !io->is_file || !io->is_file(io->ctx,FRONT_INDEX))return;
    char *data=malloc(FRONT_LIMIT+1);
    if(!data)return;
    int n=io->read_at(io->ctx,FRONT_INDEX,0,data,FRONT_LIMIT);
    if(n<=0 || n>=(int)FRONT_LIMIT || data[n-1]!='\n'){free(data);return;}
    data[n]=0;
    int lines=0;
    for(int i=0;i<n;i++)if(data[i]=='\n')lines++;
    if(lines>90000 || !lines){free(data);return;}
    char **rows=malloc(sizeof(*rows)*lines);
    if(!rows){free(data);return;}
    int count=0;char *r=data;
    for(int i=0;i<n;i++)if(data[i]=='\n'){
        data[i]=0;
        if(strchr(r,'\t'))rows[count++]=r;
        r=data+i+1;
    }
    a->data=data;a->rows=rows;a->n=count;
}
static const char *front_find(const FrontIndex *a,const char *key){
    int lo=0,hi=a->n;size_t n=strlen(key);
    while(lo<hi){
        int mid=lo+(hi-lo)/2;
        const char *row=a->rows[mid];
        int c=strncmp(row,key,n);
        if(!c && row[n]=='\t')return row+n+1;
        if(c<0)lo=mid+1;else hi=mid;
    }
    return NULL;
}
static int front_urls(const FrontIndex *a,const CoverDlItem *it,char (*urls)[COVER_URL_MAX],int count){
    char key[160],title[COVER_PATH_MAX];const char *p=NULL;
    if(!a->n)return count;
    if(it->plat==PLAT_PS3 && it->id[0]){
        snprintf(key,sizeof key,"I:%s",it->id);p=front_find(a,key);
    }
    if(!p){
        const char *leaf=strrchr(it->path,'/');
        sf_strlcpy(title,leaf?leaf+1:it->path,sizeof title);
        while(strip_one_ext(title)){}
        char *br=strchr(title,'[');if(br)*br=0;
        const char *regions[]={" (USA)"," (Europe)"," (Japan)"," (Spain)"," (World)"};
        for(int i=0;i<SF_ARRAY_LEN(regions);i++){
            char *pos=strstr(title,regions[i]);if(pos)*pos=0;
        }
        int k=snprintf(key,sizeof key,"T:%d",it->plat+1);
        for(int i=0;title[i];i++){
            if(k>=(int)sizeof(key)-1)return count;
            if(sf_isalpha(title[i]))key[k++]=(char)(sf_toupper(title[i])+32);
            else if(sf_isdigit(title[i]))key[k++]=title[i];
        }
        key[k]=0;if(k>3)p=front_find(a,key);
    }
    int inserted=0;
    while(p && *p && inserted<2){
        size_t n=strcspn(p,"\t");
        if(n>4 && n<=180 && strspn(p,"abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_./%-")>=n && !strstr(p,"..")){
            int at=inserted;
            memmove(urls+at+1,urls+at,(count-at)*sizeof(*urls));
            snprintf(urls[at],COVER_URL_MAX,"https://images.launchbox-app.com/%.*s",(int)n,p);
            inserted++;count++;
        }
        p+=n;if(*p)p++;
    }
    return count;
}
static void hen_report(''')
sub('malloc((size_t)COVER_DL_URLS * COVER_URL_MAX)','malloc((size_t)(COVER_DL_URLS+2) * COVER_URL_MAX)')
sub('    hen_report(io,d,0,0,0);',r'''    hen_report(io,d,0,0,0);
    FrontIndex fronts={0};
    for(int x=0;x<d->n;x++)if(d->item[x].plat>=PLAT_PS1 && d->item[x].plat<=PLAT_PS3){fronts_open(&fronts,io);break;}
    size_t detail_cap=128u*1024u,used=0;
    char *details=malloc(detail_cap);
    if(details)used=snprintf(details,detail_cap,"MI PS3 HEN 1.19 | indice=%d | automatico=%d\nJuego | ID | local | solicitudes | ultimo HTTP | maxima altura recibida | guardada | estado\n",fronts.n,d->auto_mode);''')
sub('        int title_mirror=-1,had_old=0,best_png=0;', '''        int title_mirror=-1,had_old=0,best_png=0;
        int tries=0,http=0;unsigned maxh=0,saved_h=0;''')
sub('        if(nu<=0) {','''        if(sony && !ps1_special)nu=front_urls(&fronts,it,urls,nu);
        if(nu<=0) {''')
sub('                last_http=st;','                tries++;http=last_http=st;')
sub('                    unsigned q=quality(it->plat,iw,ih);','''                    if(ih>maxh)maxh=ih;
                    unsigned q=quality(it->plat,iw,ih);''')
sub('best_png=png;best_q=q;best_len=len;', 'best_png=png;best_q=q;best_len=len;saved_h=ih;',2)
sub('                    snprintf(dest,sizeof dest,"%s.cvr",base);\n                    io->remove(io->ctx,dest);',r'''                    snprintf(dest,sizeof dest,"%s.cvr",base);
                    io->remove(io->ctx,dest);
                    snprintf(dest,sizeof dest,"%s_%s.cvr",base,best_q>=10000000u?"fhd":"hd");
                    io->remove(io->ctx,dest);''')
sub('    next:\n        __sync_synchronize();',r'''    next:
        if(sony && details && used+360<detail_cap){
            const char *name=strrchr(it->path,'/');
            const char *state=got?"ACTUALIZADA":writeerr?"ERROR_ESCRITURA":
                previous>=10000000u?"YA_1080":it->state==DL_NOID?"SIN_ID_O_COINCIDENCIA":
                neterr?"ERROR_RED":tries?"SIN_MEJORA":"OMITIDA";
            int z=snprintf(details+used,detail_cap-used,"%.130s | %.15s | %s | %d | %d | %u | %u | %s\n",
                name?name+1:it->path,it->id,!had_old?"sin foto":previous>=10000000u?"1080+":previous?"HD":"baja/ilegible",
                tries,http,maxh,got?saved_h:0,state);
            if(z>0 && (size_t)z<detail_cap-used)used+=z;
            if((i<3 || i%64==0) && io->write_file)io->write_file(io->ctx,COVER_DL_DIR "/detalle_119.txt",details,used,"",0);
        }
        __sync_synchronize();''')
sub('    arcade_boxart_index_free(&arcade_boxart);',r'''    if(details && io->write_file)io->write_file(io->ctx,COVER_DL_DIR "/detalle_119.txt",details,used,"",0);
    free(details);free(fronts.rows);free(fronts.data);
    arcade_boxart_index_free(&arcade_boxart);''')
save()
# Recheck local files on every start. Never request another network image for
# an intact FHD front. A failed upgrade is different from a network outage.
edit('src/core/coverart.c')
sub('#include <math.h>','#include <math.h>\n#include <time.h>')
sub('static unsigned local_quality(const CoverIO *io,CoverDlItem *it,uint8_t *buf,int automatic){',
    'static unsigned local_quality(const CoverIO *io,CoverDlItem *it,uint8_t *buf,int automatic,char *preferred,unsigned *actual){')
sub('        int len=io->read_at(io->ctx,file,0,buf,65536);\n        if(len<64 || !is_image(buf,len,&png) || !hen_header(buf,len,png,&w,&h,0))continue;', '''        int len=io->read_at(io->ctx,file,0,buf,COVER_DL_MAX_BYTES);
        if(len<64 || !is_image(buf,len,&png) || !hen_dimensions(buf,len,png,&w,&h))continue;''')
sub('        if(q>best)best=q;', '''        if(q>best || (!best && !preferred[0])){
            best=q;*actual=h;sf_strlcpy(preferred,file,COVER_PATH_MAX+16);
        }''')
sub('        if(best>=10000000u)return best;', '        if(best>=10000000u)return best;')
sub('static int load_job(','''static unsigned local_quality(const CoverIO*,CoverDlItem*,uint8_t*,int,char*,unsigned*);
static int load_job(''')
sub('    nc = cover_candidates(j->plat, j->path, j->is_dir, id, L->dir_ok, cand, COVER_MAX_CANDS);',r'''    nc = cover_candidates(j->plat, j->path, j->is_dir, id, L->dir_ok, cand, COVER_MAX_CANDS);
    char priority[COVER_PATH_MAX+16]="";
    if(j->plat>=PLAT_PS1 && j->plat<=PLAT_PS3 && L->io.read_at && L->io.is_file){
        CoverDlItem item={0};unsigned height=0;
        item.plat=j->plat;item.is_dir=j->is_dir;
        sf_strlcpy(item.path,j->path,sizeof item.path);sf_strlcpy(item.id,id,sizeof item.id);
        uint8_t *probe=malloc(COVER_DL_MAX_BYTES);
        if(probe){local_quality(&L->io,&item,probe,0,priority,&height);free(probe);}
    }''')
sub('        for (c = 0; c < nc && !ok; c++) {','        for (c = priority[0]?-1:0; c < nc && !ok; c++) {')
sub('                snprintf(f, sizeof(f), "%s%s", cand[c].base, k_exts[e]);','''                if(c<0){if(e)break;sf_strlcpy(f,priority,sizeof f);}
                else snprintf(f, sizeof(f), "%s%s", cand[c].base, k_exts[e]);''')
sub('        int tries=0,http=0;unsigned maxh=0,saved_h=0;',r'''        int tries=0,http=0,deferred=0,temporary=0;unsigned maxh=0,saved_h=0,old_h=0;
        char preferred[COVER_PATH_MAX+16]="",stamp[COVER_PATH_MAX+12]="";''')
sub('        if(sony && had_old)previous=local_quality(io,it,buf,d->auto_mode);',r'''        if(sony && had_old)previous=local_quality(io,it,buf,d->auto_mode,preferred,&old_h);
        if(sony && previous<10000000u){
            char sb[COVER_PATH_MAX],rec[100];unsigned prior=0,ts=0,prior_h=0;
            quality_base(it->plat,it->path,1,sb,sizeof sb);
            snprintf(stamp,sizeof stamp,"%s.check119",sb);
            unsigned now=(unsigned)time(NULL);
            if(d->auto_mode && io->is_file && io->read_at && io->is_file(io->ctx,stamp)){
                int r=io->read_at(io->ctx,stamp,0,rec,sizeof rec-1);
                if(r>0 && r<(int)sizeof rec){
                    rec[r]=0;
                    if(sscanf(rec,"%u %u %u",&ts,&prior,&prior_h)==3 &&
                       now>=ts && ts>0 && now-ts<604800u && prior==previous && prior_h==old_h){
                        deferred=1;
                        if(had_old){it->state=DL_HAVE;d->n_have++;}
                        else{it->state=DL_MISSING;d->n_missing++;}
                        goto next;
                    }
                }
            }
        }''')
sub('            if(sony && !ps1_special && site>=0 && backoff[site]>i && u+1<nu)continue;', '            if(sony && !ps1_special && site>=0 && backoff[site]>i && u+1<nu){temporary=1;continue;}')
sub('                tries++;http=last_http=st;','''                tries++;http=last_http=st;
                if(st==429 || st>=500 || st==COVER_HTTP_DNS || st==COVER_HTTP_NET)temporary=1;''')
sub('        free(best_data);\n        if(sony && had_old',r'''        free(best_data);
        if(sony && stamp[0] && !d->cancel && !writeerr){
            if(got && best_q>=10000000u){
                if(io->remove && io->is_file && io->is_file(io->ctx,stamp))io->remove(io->ctx,stamp);
            }else if(io->write_file && tries && (!temporary || got || maxh>0)){
                char rec[96];
                int z=snprintf(rec,sizeof rec,"%u %u %u",(unsigned)time(NULL),got?best_q:previous,got?saved_h:old_h);
                if(z>0 && z<(int)sizeof rec)io->write_file(io->ctx,stamp,rec,z,"",0);
            }
        }
        if(sony && had_old''')
sub('const char *state=got?"ACTUALIZADA"', 'const char *state=deferred?"REVISADA_7_DIAS":got?"ACTUALIZADA"')
sub('ID | local | solicitudes', 'ID | alto local | solicitudes')
sub('%.130s | %.15s | %s | %d | %d | %u | %u | %s','%.130s | %.15s | %u | %d | %d | %u | %u | %s')
sub('!had_old?"sin foto":previous>=10000000u?"1080+":previous?"HD":"baja/ilegible"', 'old_h')
save()

# Same 47.25 MiB RSX ceiling as 1.18, 36 full-size slots instead of 64.
edit('src/core/render.h')
sub('#define R_COVER_SLOTS       64','#define R_COVER_SLOTS       36')
save()
edit('src/core/cover_cache.h')
sub('#define CC_MAX_SLOTS        64','#define CC_MAX_SLOTS        36')
sub('#define CC_DEFAULT_BUDGET   64','#define CC_DEFAULT_BUDGET   CC_MAX_SLOTS')
save()
# Explicit target size for Sony covers only. Other decoders stay unchanged.
edit('src/core/coverart.h')
sub('} CoverIO;', '''    int (*decode_game)(void *, const char *, int, int, int *, int *, uint8_t **);
} CoverIO;''')
save()
edit('src/ps3/ps3_covers.c')
sub('static int io_decode(','''static int io_decode_game(void *ctx,const char *path,int tw,int th,int *w,int *h,uint8_t **rgba)
{
    (void)ctx;
    return decode_any(path,tw,th,COVER_SRC_MAX_DIM,w,h,rgba);
}

static int io_decode(''')
sub('    io.decode = io_decode;', '    io.decode = io_decode;\n    io.decode_game = io_decode_game;')
save()
edit('src/core/coverart.c')
sub('int decode_rc=L->io.decode?', '''int decode_rc=(j->plat>=PLAT_PS1 && j->plat<=PLAT_PS3 && L->io.decode_game)
                        ? L->io.decode_game(L->io.ctx,f,tw,th,&w,&h,&rgba)
                        : L->io.decode?''')
save()

# Game covers: keep the separable filter and absolute dither coordinates.
# Limit the intermediate RGB plane to 32 columns (768 KiB at 2048 rows).
edit('src/core/coverart.c')
sub('    tmp = (float *)malloc((size_t)nrows * (size_t)tw * 3u * sizeof(float));','''    int stripe = (!cinema_fill && tw > 32) ? 32 : tw;
    tmp = (float *)malloc((size_t)nrows * (size_t)stripe * 3u * sizeof(float));''')
sub('    /* horizontal pass: composite over the backdrop, filter to tw columns */', '''    for (int left=0; left<tw; left+=stripe) {
    const int right=left+stripe<tw ? left+stripe : tw;
    /* Filter a strip, keeping all source rows and full image coordinates. */''')
sub('for (x = 0; x < tw; x++) {','for (x = left; x < right; x++) {',2)
sub(' * (size_t)tw + (size_t)x) * 3u;', ' * (size_t)stripe + (size_t)(x-left)) * 3u;',2)
sub('    free(tmp);\n}\n\n/* Original image fitting','    }\n    free(tmp);\n}\n\n/* Original image fitting')
save()
