#define JHP_NATIVE_APP 1
#include "diag.h"
#include <stdio.h>
#include <stdarg.h>
#include <stdint.h>
#include <errno.h>
#include <unistd.h>
#include <string.h>
#include <sys/file.h>
#include <sys/systime.h>
extern void* opftp_mutex_create(void);
extern int opftp_mutex_lock(void*);
extern int opftp_mutex_unlock(void*);
extern int opftp_mutex_destroy(void*);
extern void* opftp_thread_create(void(*)(void*),void*);
extern void* opftp_thread_join(void*);
extern void opftp_thread_destroy(void*);
#define N 128
#define L 1024
static char ring[N][L];
static unsigned head,count,dropped;
static int stopping;
static void *mu,*thread;
static void logger(void* arg){
    (void)arg;
    char batch[8*L+128];
    for(;;){
        size_t len=0;unsigned taken=0,lost=0;
        opftp_mutex_lock(mu);
        lost=dropped;dropped=0;
        if(lost)len=(size_t)snprintf(batch,sizeof(batch),"DIAG_DROPPED %u\n",lost);
        while(count&&taken<8){
            size_t n=strlen(ring[head]);memcpy(batch+len,ring[head],n);len+=n;
            head=(head+1)%N;count--;taken++;
        }
        int done=stopping&&!count;
        opftp_mutex_unlock(mu);
        if(len){
            sysFSStat st;
            if(sysFsStat(JHP_DIAG_PATH,&st)==0&&st.st_size+len>4ULL*1024*1024){
                sysLv2FsUnlink(JHP_DIAG_PATH ".prev");
                sysLv2FsRename(JHP_DIAG_PATH,JHP_DIAG_PATH ".prev");
            }
            s32 fd=-1;int ok=0;
            if(sysFsOpen(JHP_DIAG_PATH,SYS_O_WRONLY|SYS_O_CREAT|SYS_O_APPEND,&fd,NULL,0)==0){
                size_t off=0;
                while(off<len){
                    u64 n=0;
                    if(sysFsWrite(fd,batch+off,len-off,&n)!=0||!n||n>len-off)break;
                    off+=(size_t)n;
                }
                int c=sysFsClose(fd);ok=(off==len&&c==0);
            }
            if(!ok&&!done){opftp_mutex_lock(mu);dropped+=taken+lost;opftp_mutex_unlock(mu);usleep(250000);}
        }
        if(done)break;
        usleep(50000);
    }
}
int jhp_diag_start(void){
    mu=opftp_mutex_create();if(!mu)return -1;
    sysLv2FsUnlink(JHP_DIAG_PATH ".prev");
    sysLv2FsRename(JHP_DIAG_PATH,JHP_DIAG_PATH ".prev");
    thread=opftp_thread_create(logger,NULL);
    if(!thread){opftp_mutex_destroy(mu);mu=NULL;return -1;}
    return 0;
}
void jhp_diag_stop(void){
    if(!mu)return;
    opftp_mutex_lock(mu);stopping=1;opftp_mutex_unlock(mu);
    opftp_thread_join(thread);opftp_thread_destroy(thread);
    /* all producers must have stopped before this call */
    opftp_mutex_destroy(mu);mu=NULL;
}
void jhp_diag(const char* fmt,...){
    if(!mu)return;
    int saved=errno;char line[L];
    uint64_t sec=0,ns=0;sysGetCurrentTime(&sec,&ns);
    int pre=snprintf(line,sizeof(line),"[%llu.%03llu] ",(unsigned long long)sec,(unsigned long long)(ns/1000000ULL));
    if(pre<0||pre>=L-2){errno=saved;return;}
    va_list ap;va_start(ap,fmt);int n=vsnprintf(line+pre,L-pre-1,fmt,ap);va_end(ap);
    if(n>=0){
        size_t len=(size_t)pre+(size_t)n;if(len>L-2)len=L-2;line[len++]='\n';line[len]=0;
        opftp_mutex_lock(mu);
        if(!stopping){
            if(count==N){head=(head+1)%N;count--;dropped++;}
            memcpy(ring[(head+count)%N],line,len+1);count++;
        }
        opftp_mutex_unlock(mu);
    }
    errno=saved;
}
