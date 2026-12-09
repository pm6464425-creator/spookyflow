#ifndef JHP_DIAG_H
#define JHP_DIAG_H
#include <stdio.h>
#include <stdarg.h>
#include <errno.h>
#include <string.h>
#include <stdint.h>
#define JHP_DIAG_PATH "/dev_hdd0/game/JHPFT0001/USRDIR/DIAGNOSTICO.txt"
#if defined(OPFTP_PS3) || defined(JHP_NATIVE_APP)
#include <sys/systime.h>
#include <sys/file.h>
static inline void jhp_diag(const char* fmt, ...) {
    int saved=errno;
    char line[1024];
    uint64_t sec=0,ns=0; sysGetCurrentTime(&sec,&ns);
    int pre=snprintf(line,sizeof(line),"[%llu.%03llu] ",(unsigned long long)sec,(unsigned long long)(ns/1000000ULL));
    if(pre<0 || (size_t)pre>=sizeof(line)-2) {errno=saved;return;}
    va_list ap; va_start(ap,fmt);
    int n=vsnprintf(line+pre,sizeof(line)-(size_t)pre-1,fmt,ap);
    va_end(ap);
    if(n<0){errno=saved;return;}
    size_t len=(size_t)pre+(size_t)n;
    if(len>sizeof(line)-2)len=sizeof(line)-2;
    line[len++]='\n';
    s32 fd=-1;
    if(sysFsOpen(JHP_DIAG_PATH,SYS_O_WRONLY|SYS_O_CREAT|SYS_O_APPEND,&fd,NULL,0)==0) {
        sysFSStat st;
        if(sysFsFstat(fd,&st)==0 && st.st_size<4ULL*1024*1024) {
            u64 done=0; sysFsWrite(fd,line,len,&done);
        }
        sysFsClose(fd);
    }
    errno=saved;
}
#else
static inline void jhp_diag(const char* fmt, ...) {(void)fmt;}
#endif
#endif
