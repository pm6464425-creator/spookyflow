/* Safe per-launch tuning. No existing file is opened for write.
 * Exclusive temporary file; verify contents and include fsync in score. */
#define JHP_NATIVE_APP 1
#include "diag.h"
#include <sys/file.h>
#include <sys/thread.h>
#include <sys/systime.h>
#include <stdint.h>
#include <stdatomic.h>
#include <malloc.h>
#include <stdlib.h>
#include <stdio.h>
#include <string.h>
#include <unistd.h>
extern void* opftp_thread_create(void(*)(void*),void*);
extern void* opftp_thread_join(void*);
extern void opftp_thread_destroy(void*);
#define MIB (1024u*1024u)
#define TOTAL (32u*MIB)
#define DIR "/dev_hdd0/game/JHPFT0001/USRDIR/"
struct profile {unsigned block; int lv2;};
static const struct profile profiles[]={
    {256*1024,0},{64*1024,0},{128*1024,0},{512*1024,0},{MIB,0},{MIB,1}
};
#define COUNT (sizeof(profiles)/sizeof(profiles[0]))
static unsigned selected_block=256*1024;
static int selected_lv2=0;
static atomic_int progress,finished,cancelled;
static void* worker;
unsigned jhp_disk_block(void){return selected_block;}
int jhp_disk_lv2(void){return selected_lv2;}
int jhp_disk_write(int fd,const void* buf,uint64_t n,uint64_t* out){
    return selected_lv2?sysLv2FsWrite(fd,buf,n,out):sysFsWrite(fd,buf,n,out);
}
static uint64_t now_us(void){return (uint64_t)sysGetSystemTime();}
static int stopped(void){return atomic_load(&cancelled);}
static void pattern(unsigned char* b,size_t n,uint64_t off){
    /* each 64 KiB region has a distinct deterministic 32-bit word */
    for(size_t i=0;i<n;i+=65536){
        uint32_t seed=(uint32_t)((off+i)/65536)*2654435761u+0x4a485033u;
        uint32_t* p=(uint32_t*)(b+i);
        size_t len=n-i<65536?n-i:65536;
        for(size_t j=0;j<len/4;j++)p[j]=seed^(uint32_t)(j*2246822519u);
    }
}
static int write_all(int fd,const void* b,size_t n,int lv2){
    size_t off=0;
    while(off<n&&!stopped()){
        u64 w=0;int rc=lv2?sysLv2FsWrite(fd,(const char*)b+off,n-off,&w):
                              sysFsWrite(fd,(const char*)b+off,n-off,&w);
        if(rc||!w||w>n-off){jhp_diag("BENCH_WRITE_ERROR rc=0x%08x bytes=%llu",(unsigned)rc,(unsigned long long)w);return -1;}
        off+=(size_t)w;
    }
    return off==n?0:-1;
}
static int read_all(int fd,void* b,size_t n){
    size_t off=0;
    while(off<n&&!stopped()){
        u64 got=0;int rc=sysFsRead(fd,(char*)b+off,n-off,&got);
        if(rc||!got||got>n-off)return -1;
        off+=(size_t)got;
    }
    return off==n?0:-1;
}
static double measure(const struct profile* p,unsigned index,unsigned char* data,unsigned char* verify){
    char path[180];s32 fd=-1;
    snprintf(path,sizeof(path),DIR "JHP_BENCH_%llu_%u.tmp",(unsigned long long)now_us(),index);
    int rc=sysLv2FsOpen(path,SYS_O_WRONLY|SYS_O_CREAT|SYS_O_EXCL,&fd,0600,NULL,0);
    if(rc){jhp_diag("BENCH_OPEN_ERROR rc=0x%08x",(unsigned)rc);return 0;}
    jhp_diag("BENCH_BEGIN block=%u api=%s bytes=%u",p->block,p->lv2?"LV2":"LIBFS",TOTAL);
    uint64_t write_us=0,begin=now_us();int ok=1;
    for(uint64_t off=0;off<TOTAL;off+=p->block){
        if(stopped()){ok=0;break;}
        pattern(data,p->block,off);
        uint64_t t=now_us();if(write_all(fd,data,p->block,p->lv2)){ok=0;break;}
        write_us+=now_us()-t;
    }
    uint64_t sync_start=now_us();
    int sr=ok?sysLv2FsFsync(fd):-1;
    uint64_t sync_us=now_us()-sync_start;
    int cr=sysFsClose(fd);fd=-1;
    uint64_t wall_us=now_us()-begin;
    if(sr||cr)ok=0;
    if(ok&&!stopped()){
        if(sysFsOpen(path,SYS_O_RDONLY,&fd,NULL,0)!=0)ok=0;
        if(ok){
            sysFSStat st;if(sysFsFstat(fd,&st)||st.st_size!=TOTAL)ok=0;
            for(uint64_t off=0;ok&&off<TOTAL;off+=p->block){
                pattern(data,p->block,off);
                if(read_all(fd,verify,p->block)||memcmp(data,verify,p->block))ok=0;
            }
            if(sysFsClose(fd))ok=0;fd=-1;
        }
    }else ok=0;
    int ur=sysLv2FsUnlink(path);
    /* Use actual write+sync time, excluding pattern generation/verification. */
    uint64_t service_us=write_us+sync_us;
    double score=ok&&service_us?(double)TOTAL/(double)service_us:0;
    jhp_diag("BENCH_RESULT block=%u api=%s verified=%d write_us=%llu sync_us=%llu wall_us=%llu MBps=%.2f fsync_rc=0x%08x close_rc=0x%08x unlink_rc=0x%08x",
        p->block,p->lv2?"LV2":"LIBFS",ok,(unsigned long long)write_us,(unsigned long long)sync_us,
        (unsigned long long)wall_us,score,(unsigned)sr,(unsigned)cr,(unsigned)ur);
    return score;
}
static void run(void* arg){
    (void)arg;
    u32 bs=0;u64 freeb=0;
    int rc=sysFsGetFreeSize("/dev_hdd0",&bs,&freeb);
    uint64_t available=(uint64_t)bs*freeb;
    jhp_diag("BENCH_FREE rc=0x%08x bytes=%llu",(unsigned)rc,(unsigned long long)available);
    if(rc||available<128ULL*MIB){jhp_diag("BENCH_SKIP reason=free_space_unknown_or_low");goto finish;}
    unsigned char* a=memalign(65536,MIB);
    unsigned char* b=memalign(65536,MIB);
    if(!a||!b){free(a);free(b);jhp_diag("BENCH_SKIP reason=memory");goto finish;}
    double baseline=0,best=0;unsigned winner=0;
    for(unsigned i=0;i<COUNT&&!stopped();i++){
        double score=measure(&profiles[i],i,a,b);
        if(i==0)baseline=score;
        if(score>best){best=score;winner=i;}
        atomic_store(&progress,(int)((i+1)*100/COUNT));
    }
    /* Retest the winning alternative before changing the known-good mode. */
    if(!stopped()&&baseline>0&&winner!=0&&best>=baseline*1.05){
        double again=measure(&profiles[winner],(unsigned)COUNT,a,b);
        if(again>=baseline*1.05){
            selected_block=profiles[winner].block;selected_lv2=profiles[winner].lv2;
        }
        jhp_diag("BENCH_RETEST candidate=%.2f repeat=%.2f baseline=%.2f",best,again,baseline);
    }
    jhp_diag("BENCH_SELECTED block=%u api=%s baseline_MBps=%.2f best_MBps=%.2f kernel_write_buffer=disabled",selected_block,selected_lv2?"LV2":"LIBFS",baseline,best);
    free(a);free(b);
finish:
    atomic_store(&progress,100);atomic_store(&finished,1);
}
int jhp_disk_start(void){
    atomic_store(&progress,0);atomic_store(&finished,0);atomic_store(&cancelled,0);
    worker=opftp_thread_create(run,NULL);
    if(!worker){atomic_store(&finished,1);jhp_diag("BENCH_SKIP reason=thread");return -1;}
    return 0;
}
int jhp_disk_progress(void){return atomic_load(&progress);}
int jhp_disk_finished(void){return atomic_load(&finished);}
void jhp_disk_cancel(void){atomic_store(&cancelled,1);}
void jhp_disk_join(void){if(worker){opftp_thread_join(worker);opftp_thread_destroy(worker);worker=NULL;}}
void jhp_disk_writer_priority(void){
    sys_ppu_thread_t tid=0;s32 before=0,after=0;
    int a=sysThreadGetId(&tid),b=-1,c=-1;
    if(!a)b=sysThreadGetPriority(tid,&before);
    /* Small, bounded boost only for disk worker; leave system threads alone. */
    if(!a&&!b&&before==1001)c=sysThreadSetPriority(tid,1000);
    if(!a)sysThreadGetPriority(tid,&after);
    jhp_diag("WRITER_PRIORITY before=%d after=%d get_rc=%d set_rc=%d",before,after,b,c);
}
