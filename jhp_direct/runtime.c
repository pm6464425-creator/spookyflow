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
#include "vsh_bridge.h"
#define BOOT "/dev_hdd0/JHP_FTP_TURBO/ARRANQUE.txt"
#define RING_BYTES (1024u*1024u)
#define RING_ALIGN 65536u
/* Do not require a second process-memory allocation after Cobra loads us.
 * Use explicit padding instead of relying on the relocated segment base
 * preserving a large link-time alignment. */
static unsigned char transfer_arena[RING_BYTES+RING_ALIGN-1] __attribute__((aligned(16)));
static int ring_owned;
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
static uintptr_t align_address(uintptr_t p,uintptr_t alignment){
    return (p+alignment-1)&~(alignment-1);
}
static void *ring_address(void){
    return (void*)align_address((uintptr_t)transfer_arena,RING_ALIGN);
}
/* First 1 MiB ring is already reserved in the module. Additional concurrent
 * uploads try their own native pages; a failure preserves the engine's
 * pre-receive fallback. Never free module memory through the kernel. */
void *jhp_ring_alloc(size_t bytes){
    if(!bytes||bytes>4u*1024u*1024u||bytes%RING_ALIGN)return NULL;
    int expected=0;
    if(bytes<=RING_BYTES&&__atomic_compare_exchange_n(&ring_owned,&expected,1,0,__ATOMIC_ACQ_REL,__ATOMIC_ACQUIRE))
        return ring_address();
    sys_mem_addr_t addr=0;
    int rc=sys_memory_allocate((uint32_t)bytes,SYS_MEMORY_PAGE_SIZE_64K,&addr);
    if(rc||!addr)return NULL;
    if((uintptr_t)addr&(RING_ALIGN-1)){sys_memory_free(addr);return NULL;}
    return (void*)(uintptr_t)addr;
}
void jhp_ring_free(void *p){
    if(!p)return;
    if(p==ring_address()){__atomic_store_n(&ring_owned,0,__ATOMIC_RELEASE);return;}
    sys_memory_free((sys_mem_addr_t)(uintptr_t)p);
}
static caddr_t jhp_sbrk(struct _reent *r,ptrdiff_t delta){
    /* The resident never grows the executable/newlib process heap. */
    (void)delta;r->_errno=ENOMEM;return (caddr_t)-1;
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
    jhp_boot_trace("VSH_RUNTIME_BEGIN",0);
    jhp_boot_trace("RESIDENT_RING_BYTES",(int)RING_BYTES);
    WIRE(close_r);WIRE(open_r);WIRE(read_r);WIRE(write_r);
    WIRE(lseek_r);WIRE(lseek64_r);WIRE(fstat_r);WIRE(fstat64_r);
    WIRE(stat_r);WIRE(stat64_r);WIRE(isatty_r);
    WIRE(gettod_r);WIRE(usleep_r);WIRE(sleep_r);WIRE(times_r);
    WIRE(sys_lwmutex_create_r);WIRE(sys_lwmutex_destroy_r);
    WIRE(sys_lwmutex_lock_r);WIRE(sys_lwmutex_trylock_r);WIRE(sys_lwmutex_unlock_r);
    __syscalls.sbrk_r=jhp_sbrk;
    runtime_ready=1;
    jhp_boot_trace("VSH_ALLOC_ENTER",0);
    /* Test the exact resident allocator imported by the old working plugin,
     * before accessing any newlib reentrancy/TLS state. */
    void *p=jhp_native_malloc(4096);
    if(!p){jhp_boot_trace("VSH_ALLOC_FAIL",-1);return -1;}
    jhp_boot_trace("VSH_ALLOC_OK",0);
    volatile unsigned char *v=p;
    for(unsigned i=0;i<4096;i++)v[i]=(unsigned char)i;
    for(unsigned i=0;i<4096;i++)if(v[i]!=(unsigned char)i){
        jhp_native_free(p);jhp_boot_trace("VSH_ALLOC_VERIFY_FAIL",-1);return -1;
    }
    jhp_native_free(p);
    jhp_boot_trace("VSH_FREE_OK",0);
    char b[80];
    jhp_boot_trace("VSH_FORMAT_ENTER",0);
    int n=snprintf(b,sizeof(b),"%s %u %llu %.2f","JHP",256u,4294967297ULL,22.5);
    if(n!=24||strcmp(b,"JHP 256 4294967297 22.50")){
        jhp_boot_trace("VSH_FORMAT_FAIL",n);return -1;
    }
    jhp_boot_trace("VSH_FORMAT_OK",0);
    jhp_boot_trace("REENT_ENTER",0);
    struct _reent *r=__getreent();
    r->_errno=0;
    jhp_boot_trace("REENT_OK",0);
    void *ring=jhp_ring_alloc(RING_BYTES);
    if(!ring||((uintptr_t)ring&(RING_ALIGN-1))){
        jhp_ring_free(ring);jhp_boot_trace("RING_SELFTEST_FAIL",-1);return -1;
    }
    /* Touch each page to verify the full relocated data region is writable. */
    volatile unsigned char *q=ring;
    for(size_t i=0;i<RING_BYTES;i+=RING_ALIGN)q[i]=(unsigned char)(i/RING_ALIGN+1);
    for(size_t i=0;i<RING_BYTES;i+=RING_ALIGN)if(q[i]!=(unsigned char)(i/RING_ALIGN+1)){
        jhp_ring_free(ring);jhp_boot_trace("RING_SELFTEST_FAIL",-2);return -1;
    }
    jhp_ring_free(ring);
    jhp_boot_trace("RING_SELFTEST_OK",0);
    jhp_boot_trace("RUNTIME_READY",0);return 0;
}
void jhp_runtime_finish(void){
    /* Only after the server and logger have stopped and all worker threads
     * joined. This image is not restarted without unloading it. */
    jhp_reent_release();
    if(runtime_ready){runtime_ready=0;jhp_boot_trace("VSH_RUNTIME_STOP",0);}
}
