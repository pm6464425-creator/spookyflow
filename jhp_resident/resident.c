/* JHP resident qualification: no VSH network ownership, no boot writes. */
#include <stdint.h>
#include <stddef.h>
#include <stdatomic.h>
#include <sys/lv2_syscall.h>
#include <sys/moduleexport.h>
#include <sys/ppu_thread.h>
#include <sys/prx.h>
#include <sys/timer.h>
#include <sys/file.h>
#include <string.h>
#include <openps3ftp/openps3ftp.h>
#define JHP_NATIVE_APP 1
#include "diag.h"
SYS_MODULE_INFO(jhp_ftp_turbo,0,2,0);
SYS_MODULE_START(jhp_start);
SYS_MODULE_STOP(jhp_stop);
static atomic_int stopping,done;
extern int jhp_profile_load(void);
#define STATE "/dev_hdd0/game/JHPFT0002/USRDIR/RESIDENT_OK"
static void set_ready(void){s32 fd=-1;u64 n=0;const char marker[8]="JHP_OK\n";if(!sysLv2FsOpen(STATE,SYS_O_CREAT|SYS_O_WRONLY|SYS_O_TRUNC,&fd,0600,NULL,0)){sysFsWrite(fd,marker,sizeof(marker),&n);sysLv2FsFsync(fd);sysFsClose(fd);}}
static sys_ppu_thread_t supervisor;
static int bare(uint64_t lr){
    uint64_t tp;
    __asm__ __volatile__("mr %0, 13":"=r"(tp));
    return !lr||(lr&3)||(uint32_t)lr==0xBADADD00u||tp<0x7000ull||tp>0xffffffffull;
}
static void __attribute__((noreturn)) exit_bare(uint64_t rc){
    lv2syscall1(41,rc);__builtin_unreachable();
}
static void report_stop(int rc){
    uint64_t opt[5]={sizeof(opt),2,0,(uint64_t)rc,0};int32_t id;
    {lv2syscall1(461,(uint64_t)(uintptr_t)&stopping);id=(int32_t)p1;}
    if(id>=0){lv2syscall3(482,(uint64_t)(uint32_t)id,0,(uint64_t)(uintptr_t)&opt);}
}
static void engine_log(int level,const char* text){if(level<=1)jhp_diag("ENGINE level=%d %.500s",level,text);}
static void supervise(uint64_t unused){
    (void)unused;
    sysLv2FsUnlink(STATE);
    if(jhp_diag_start()!=0)goto finish;
    int profile=jhp_profile_load();jhp_diag("RESIDENT_PROFILE rc=%d block=%u api=%d",profile,jhp_disk_block(),jhp_disk_lv2());
    jhp_diag("JHP FTP TURBO 2.0 RESIDENT START scope=/dev_hdd0 port=21");
    opftp_server_t* server=NULL;
    static opftp_callbacks_t cb={0};cb.log=engine_log;cb.log_level=1;
    for(unsigned attempt=0;attempt<30&&!atomic_load(&stopping);attempt++){
        server=opftp_server_create(&cb);if(!server)break;
        opftp_server_set_port(server,21);
        opftp_server_set_root(server,"/dev_hdd0");
        opftp_server_set_workers(server,2);
        opftp_server_set_v4only(server,1);
        opftp_server_set_stop_timeout(server,10);
        int rc=opftp_server_start(server);
        jhp_diag("RESIDENT_SERVER_START attempt=%u rc=%d",attempt,rc);
        if(!rc){set_ready();break;}
        opftp_server_destroy(server);server=NULL;
        for(unsigned i=0;i<20&&!atomic_load(&stopping);i++)sys_timer_usleep(100000);
    }
    while(server&&!atomic_load(&stopping))sys_timer_usleep(100000);
    sysLv2FsUnlink(STATE);
    if(server){
        int rc;
        do{rc=opftp_server_stop(server);jhp_diag("RESIDENT_SERVER_STOP rc=%d",rc);
            if(rc)sys_timer_usleep(250000);
        }while(rc);
        opftp_server_destroy(server);
    }
    jhp_diag("RESIDENT_STOP_COMPLETE");jhp_diag_stop();
finish:
    atomic_store(&done,1);sys_ppu_thread_exit(0);
}
int jhp_start(size_t args,void* argp){
    (void)args;(void)argp;
    int b=bare((uint64_t)(uintptr_t)__builtin_return_address(0));
    atomic_store(&stopping,0);atomic_store(&done,0);
    int rc=sys_ppu_thread_create(&supervisor,supervise,0,1800,128*1024,SYS_PPU_THREAD_CREATE_JOINABLE,"jhp_supervisor");
    int result=rc?SYS_PRX_NO_RESIDENT:SYS_PRX_RESIDENT;
    if(b)exit_bare(result);return result;
}
int jhp_stop(size_t args,void* argp){
    (void)args;(void)argp;
    int b=bare((uint64_t)(uintptr_t)__builtin_return_address(0));
    atomic_store(&stopping,1);
    for(unsigned i=0;i<150&&!atomic_load(&done);i++)sys_timer_usleep(100000);
    int result=SYS_PRX_STOP_FAIL;
    if(atomic_load(&done)){uint64_t code=0;if(!sys_ppu_thread_join(supervisor,&code))result=SYS_PRX_STOP_OK;}
    if(b){report_stop(result);exit_bare(result);}return result;
}
