/* JHP resident C runtime. Do not run process CRT or process-exit handlers in VSH.
 * No heap or stdio used by the first-stage boot trace. */
#include <stdint.h>
#include <stddef.h>
#include <errno.h>
#include <reent.h>
#include <string.h>
#include <stdlib.h>
#include <stdio.h>
#include <sys/file.h>
#include <sys/memory.h>
#include <sys/ppu_thread.h>
#include <sys/timer.h>
#include <sys/syscalls.h>
#include "arena.h"
#define BOOT "/dev_hdd0/JHP_FTP_TURBO/ARRANQUE.txt"
#define HEAP_BYTES (8u*1024u*1024u)
static sys_mem_addr_t arena_base;
static size_t arena_used;
static int runtime_ready;
static int trace_lock;
static void lock(int *p){while(__atomic_exchange_n(p,1,__ATOMIC_ACQUIRE))sys_timer_usleep(100);}
static void unlock(int *p){__atomic_store_n(p,0,__ATOMIC_RELEASE);}
void jhp_boot_trace(const char *s,int rc){
    char line[112];unsigned n=0;const char *hex="0123456789abcdef";
    while(*s&&n<95)line[n++]=*s++;
    line[n++]=' ';line[n++]='0';line[n++]='x';
    for(int i=28;i>=0;i-=4)line[n++]=hex[((uint32_t)rc>>i)&15];
    line[n++]='\n';
    lock(&trace_lock);
    s32 fd=-1;u64 written=0;
    if(!sysLv2FsOpen(BOOT,SYS_O_WRONLY|SYS_O_CREAT|SYS_O_APPEND,&fd,0600,NULL,0)){
        sysLv2FsWrite(fd,line,n,&written);sysLv2FsFsync(fd);sysLv2FsClose(fd);
    }
    unlock(&trace_lock);
}
static caddr_t jhp_sbrk(struct _reent *r,ptrdiff_t delta){
    size_t old;
    if(!runtime_ready||arena_move(HEAP_BYTES,&arena_used,delta,&old)){
        r->_errno=ENOMEM;return (caddr_t)-1;
    }
    return (caddr_t)((uintptr_t)arena_base+old);
}
/* Wire the pinned SDK's actual POSIX wrappers explicitly. No process exit,
 * no CRT constructors, no process-level heap initializer. */
#define DECL(name) extern __typeof__(*__syscalls.name) __librt_##name
#define WIRE(name) __syscalls.name=__librt_##name
DECL(close_r);DECL(open_r);DECL(read_r);DECL(write_r);
DECL(lseek_r);DECL(lseek64_r);DECL(fstat_r);DECL(fstat64_r);
DECL(stat_r);DECL(stat64_r);DECL(isatty_r);
DECL(gettod_r);DECL(usleep_r);DECL(sleep_r);DECL(times_r);
DECL(sys_lwmutex_create_r);DECL(sys_lwmutex_destroy_r);
DECL(sys_lwmutex_lock_r);DECL(sys_lwmutex_trylock_r);DECL(sys_lwmutex_unlock_r);
/* Newlib's original 16-entry table never reclaims writer thread IDs. Give
 * each live JHP thread its own reentrancy record; reclaim on thread exit. */
#define SLOTS 32
struct slot {uint64_t tid;int used;struct _reent r;};
static struct slot slots[SLOTS];
static struct _reent fallback;
static int fallback_init,reent_lock;
struct _reent *__getreent(void){
    uint64_t tid=0;int rc=sys_ppu_thread_get_id(&tid);
    lock(&reent_lock);
    if(!rc){
        for(unsigned i=0;i<SLOTS;i++)if(slots[i].used&&slots[i].tid==tid){unlock(&reent_lock);return &slots[i].r;}
        for(unsigned i=0;i<SLOTS;i++)if(!slots[i].used){
            slots[i].tid=tid;_REENT_INIT_PTR(&slots[i].r);slots[i].used=1;
            unlock(&reent_lock);return &slots[i].r;
        }
    }
    if(!fallback_init){_REENT_INIT_PTR(&fallback);fallback_init=1;}
    unlock(&reent_lock);return &fallback;
}
void jhp_reent_release(void){
    uint64_t tid=0;if(sys_ppu_thread_get_id(&tid))return;
    /* _reclaim_reent may call back into __getreent; never hold the table lock. */
    lock(&reent_lock);struct slot *s=NULL;
    for(unsigned i=0;i<SLOTS;i++)if(slots[i].used&&slots[i].tid==tid){s=&slots[i];break;}
    unlock(&reent_lock);
    if(s){_reclaim_reent(&s->r);lock(&reent_lock);s->used=0;unlock(&reent_lock);}
}
int jhp_runtime_init(void){
    if(runtime_ready)return 0;
    int rc=sys_memory_allocate(HEAP_BYTES,SYS_MEMORY_PAGE_SIZE_1M,&arena_base);
    if(rc){jhp_boot_trace("HEAP_ALLOC_FAIL",rc);return rc;}
    arena_used=0;
    WIRE(close_r);WIRE(open_r);WIRE(read_r);WIRE(write_r);
    WIRE(lseek_r);WIRE(lseek64_r);WIRE(fstat_r);WIRE(fstat64_r);
    WIRE(stat_r);WIRE(stat64_r);WIRE(isatty_r);
    WIRE(gettod_r);WIRE(usleep_r);WIRE(sleep_r);WIRE(times_r);
    WIRE(sys_lwmutex_create_r);WIRE(sys_lwmutex_destroy_r);
    WIRE(sys_lwmutex_lock_r);WIRE(sys_lwmutex_trylock_r);WIRE(sys_lwmutex_unlock_r);
    __syscalls.sbrk_r=jhp_sbrk;
    runtime_ready=1;
    jhp_boot_trace("HEAP_AND_SYSCALLS_READY",0);
    /* Exercise the actual linked malloc, alignment, errno and formatting
     * before the FTP engine or asynchronous logger can start. */
    void *p=malloc(4096);
    if(!p){jhp_boot_trace("MALLOC_FAIL",errno);return -1;}
    memset(p,0x5a,4096);free(p);
    char b[40];int n=snprintf(b,sizeof(b),"%s %u %.2f","JHP",256u,22.5);
    if(n!=13||strcmp(b,"JHP 256 22.50")){jhp_boot_trace("FORMAT_FAIL",n);return -1;}
    jhp_boot_trace("RUNTIME_READY",0);return 0;
}
void jhp_runtime_finish(void){
    /* Only after the server and logger have stopped and all worker threads
     * joined. This image is not restarted without unloading it. */
    jhp_reent_release();
    if(runtime_ready){runtime_ready=0;int rc=sys_memory_free(arena_base);jhp_boot_trace("HEAP_RELEASE",rc);}
}
