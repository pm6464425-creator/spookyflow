#ifndef JHP_BOOT_CONFIG_H
#define JHP_BOOT_CONFIG_H
#include <stddef.h>
#include <string.h>
#define JHP_PATH "/dev_hdd0/game/JHPFT0002/USRDIR/jhp_ftp_turbo.sprx"
#define JHP_CONFIG_CAP 16384
/* Preserve every other byte, including CRLF, comments and blank lines. */
static int own_line(const char* s,size_t n){
    while(n&&(s[n-1]=='\r'||s[n-1]==' '||s[n-1]=='\t'))n--;
    while(n&&(*s==' '||*s=='\t')){s++;n--;}
    return n==sizeof(JHP_PATH)-1&&!memcmp(s,JHP_PATH,n);
}
static unsigned boot_count_own(const char* s,size_t n){
    unsigned count=0;
    for(size_t a=0;a<n;){
        size_t b=a;while(b<n&&s[b]!='\n')b++;
        if(own_line(s+a,b-a))count++;
        a=b+(b<n);
    }
    return count;
}
static int boot_transform(const char* in,size_t n,int enable,char* out,size_t cap,size_t* used){
    if(n>=JHP_CONFIG_CAP||memchr(in,0,n))return -1;
    size_t off=0;unsigned others=0;
    for(size_t a=0;a<n;){
        size_t b=a;while(b<n&&in[b]!='\n')b++;
        size_t end=b+(b<n);
        if(!own_line(in+a,b-a)){
            size_t k=a;while(k<b&&(in[k]==' '||in[k]=='\t'||in[k]=='\r'))k++;
            if(k<b)others++; /* conservative count: no guessed comment semantics */
            if(end-a>cap-off)return -1;
            memcpy(out+off,in+a,end-a);off+=end-a;
        }
        a=end;
    }
    if(enable){
        if(others>=6)return -2;
        if(off&&out[off-1]!='\n'){
            if(off==cap)return -1;out[off++]='\n';
        }
        if(sizeof(JHP_PATH)>cap-off)return -1;
        memcpy(out+off,JHP_PATH,sizeof(JHP_PATH)-1);off+=sizeof(JHP_PATH)-1;out[off++]='\n';
    }
    *used=off;return 0;
}
#endif
