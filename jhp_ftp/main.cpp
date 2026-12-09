/* JHP FTP Turbo - standalone native PS3 front end for OpenPS3FTP.
 * The app owns the server lifecycle; no VSH plugin, no flash mount. */
#include <stdio.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <malloc.h>
#include <sysutil/msg.h>
#include <sysutil/sysutil.h>
#include <io/pad.h>
#include <sys/systime.h>
#include <openps3ftp/openps3ftp.h>
#include "rsxutil.h"
#define JHP_NATIVE_APP 1
#include "diag.h"
extern u32 color_pitch;
extern u32 *color_buffer[2];
extern "C" int jhp_net_start(void);
extern "C" int jhp_get_ip(char*, size_t);
extern "C" void jhp_net_stop(void);
static volatile int quit = 0;
static volatile int dialog_closed = 0;
static opftp_snapshot_t current, previous;
static char message[512], stats[160];
static void sys_cb(u64 status,u64,void*) {
    if(status == SYSUTIL_EXIT_GAME) quit=1;
}
static void dlg_cb(msgButton,void*) { dialog_closed=1; }
static uint64_t usec() {
    uint64_t s=0,n=0; sysGetCurrentTime(&s,&n);
    return s*1000000ULL+n/1000ULL;
}
static void log_cb(int level,const char* msg) {
    if(level<=1) { printf("JHP FTP: %s\n",msg); jhp_diag("ENGINE level=%d %s",level,msg); }
}
static void frame() { sysUtilCheckCallback(); flip(); }
static void alert(const char* text) {
    dialog_closed=0;
    if(msgDialogOpen2((msgType)(MSG_DIALOG_NORMAL|MSG_DIALOG_BTN_TYPE_OK),text,dlg_cb,NULL,NULL)==0) {
        while(!quit&&!dialog_closed) frame();
        msgDialogAbort();
    }
}
static unsigned long long delta(const opftp_snapshot_t* a,const opftp_snapshot_t* b,const char* op) {
    unsigned long long n=0;
    for(int i=0;i<a->num_clients && i<OPFTP_SNAPSHOT_MAX_CLIENTS;i++) {
        const opftp_snapshot_client_t* x=&a->clients[i];
        if(!x->xfer_active||strcmp(x->xfer_op,op)) continue;
        for(int j=0;j<b->num_clients && j<OPFTP_SNAPSHOT_MAX_CLIENTS;j++) {
            const opftp_snapshot_client_t* y=&b->clients[j];
            if(y->xfer_active && !strcmp(x->peer,y->peer) &&
               !strcmp(x->xfer_path,y->xfer_path) && !strcmp(x->xfer_op,y->xfer_op) &&
               x->xfer_bytes>=y->xfer_bytes) { n+=x->xfer_bytes-y->xfer_bytes; break; }
        }
    }
    return n;
}
int main() {
    int diag_ready=jhp_diag_start();
    jhp_diag("JHP FTP TURBO 1.3 START target_MBps=30 scope=/dev_hdd0");
    void* host=memalign(1024*1024,HOST_SIZE);
    if(!host) { jhp_diag_stop(); return 1; }
    init_screen(host,HOST_SIZE);
    ioPadInit(1);
    sysUtilRegisterCallback(SYSUTIL_EVENT_SLOT0,sys_cb,NULL);
    /* Produce a visible background before opening the system dialog. */
    memset(color_buffer[0],0x18,display_height*color_pitch);
    memset(color_buffer[1],0x18,display_height*color_pitch);
    frame();
    if(diag_ready!=0) alert("JHP FTP TURBO\nNo se pudo iniciar el registro de diagnostico.");
    if(jhp_net_start()!=0) { alert("JHP FTP TURBO\nError al iniciar la red. Revisa la conexion Ethernet."); goto finish; }
    {
        char ip[16]={0};
        for(int i=0;i<300&&!quit;i++) {
            if(jhp_get_ip(ip,sizeof(ip))==0) break;
            frame();
        }
        if(quit) goto net_finish;
        if(!ip[0]) { alert("JHP FTP TURBO\nNo se detecto una direccion IP. Revisa la conexion y abre de nuevo."); goto net_finish; }
        jhp_diag("NETWORK_READY ip=%s port=21",ip);
        if(jhp_disk_start()==0){
            dialog_closed=0;
            int dr=msgDialogOpen2((msgType)(MSG_DIALOG_NORMAL|MSG_DIALOG_SINGLE_PROGRESSBAR|MSG_DIALOG_DISABLE_CANCEL_ON),
                "JHP FTP TURBO 1.3\nCalibracion del disco interno.\nSolo archivos temporales de JHP; no modifica juegos.\nEl FTP inicia al finalizar la prueba.",dlg_cb,NULL,NULL);
            unsigned prev=0;
            while(!jhp_disk_finished()){
                frame();
                if(quit||dialog_closed)jhp_disk_cancel();
                unsigned p=(unsigned)jhp_disk_progress();
                if(dr==0&&p!=prev){msgDialogProgressBarReset(0);msgDialogProgressBarInc(0,p);prev=p;}
            }
            jhp_disk_join();
            if(dr==0){msgDialogAbort();for(int i=0;i<8&&!quit;i++)frame();}
        }
        if(quit)goto net_finish;
        jhp_diag("DISK_PROFILE block=%u api=%s",jhp_disk_block(),jhp_disk_lv2()?"LV2":"LIBFS");
        static opftp_callbacks_t cb={};
        cb.log=log_cb; cb.log_level=1;
        opftp_server_t* server=opftp_server_create(&cb);
        if(!server) { alert("JHP FTP TURBO\nMemoria insuficiente para iniciar el servidor."); goto net_finish; }
        opftp_server_set_port(server,21);
        opftp_server_set_root(server,"/dev_hdd0");
        opftp_server_set_workers(server,2);
        opftp_server_set_v4only(server,true);
        opftp_server_set_stop_timeout(server,10);
        int rc=opftp_server_start(server);
        jhp_diag("SERVER_START rc=%d",rc);
        if(rc!=0) {
            snprintf(message,sizeof(message),"JHP FTP TURBO\nNo se pudo iniciar el puerto 21 (error %d).\nDesactiva otros servidores FTP y vuelve a abrir.",rc);
            opftp_server_destroy(server); alert(message); goto net_finish;
        }
        snprintf(message,sizeof(message),"JHP FTP TURBO 1.3\nSERVIDOR FTP ACTIVO\nIP: %s   Puerto: 21\nFileZilla: FTP normal, acceso anonimo\nRaiz: disco interno /dev_hdd0\nISO: carpeta /PS3ISO\nMantener abierta esta aplicacion. Pulsa PS para salir.",ip);
        dialog_closed=0;
        rc=msgDialogOpen2((msgType)(MSG_DIALOG_NORMAL|MSG_DIALOG_SINGLE_PROGRESSBAR|MSG_DIALOG_DISABLE_CANCEL_ON),message,dlg_cb,NULL,NULL);
        if(rc==0) {
            uint64_t last=usec(), last_diag=last;
            unsigned activity=0;
            opftp_server_snapshot(server,&previous);
            msgDialogProgressBarSetMsg(0,"Esperando conexion...");
            while(!quit&&!dialog_closed) {
                frame();
                uint64_t now=usec();
                if(now-last<1000000ULL) continue;
                if(opftp_server_snapshot(server,&current)==0) {
                    unsigned long long up=delta(&current,&previous,"STOR")+delta(&current,&previous,"APPE");
                    unsigned long long down=delta(&current,&previous,"RETR");
                    double dt=(double)(now-last);
                    unsigned pct=0; bool known=false,active=false;
                    unsigned long long transferred=0;
                    for(int i=0;i<current.num_clients && i<OPFTP_SNAPSHOT_MAX_CLIENTS;i++){
                        const opftp_snapshot_client_t* x=&current.clients[i];
                        if(!x->xfer_active || (!strcmp(x->xfer_op,"LIST")))continue;
                        active=true;transferred+=x->xfer_bytes;
                        if(!known && x->xfer_total && !strcmp(x->xfer_op,"RETR")) {
                            double p=100.0*(double)x->xfer_bytes/(double)x->xfer_total;
                            pct=(unsigned)(p>100.0?100.0:p);known=true;
                        }
                    }
                    if(active && !known){
                        activity=(activity+13)%100;
                        pct=activity;
                        snprintf(stats,sizeof(stats),"Actividad | %.1f MB | Subida %.1f MB/s",(double)transferred/1000000.0,(double)up/dt);
                    }else if(active){
                        snprintf(stats,sizeof(stats),"%u%% | %.1f MB | Bajada %.1f MB/s",pct,(double)transferred/1000000.0,(double)down/dt);
                    }else{
                        activity=0;
                        snprintf(stats,sizeof(stats),"En espera | Clientes: %d",current.num_clients);
                    }
                    msgDialogProgressBarSetMsg(0,stats);
                    msgDialogProgressBarReset(0);
                    if(active)msgDialogProgressBarInc(0,pct);
                    if(now-last_diag>=5000000ULL) {
                        jhp_diag("HEARTBEAT clients=%d upload_MBps=%.2f download_MBps=%.2f",(int)current.num_clients,(double)up/dt,(double)down/dt);
                        for(int i=0;i<current.num_clients && i<OPFTP_SNAPSHOT_MAX_CLIENTS;i++) {
                            const opftp_snapshot_client_t* x=&current.clients[i];
                            if(x->xfer_active) jhp_diag("ACTIVE op=%s bytes=%llu total=%llu",x->xfer_op,(unsigned long long)x->xfer_bytes,(unsigned long long)x->xfer_total);
                        }
                        last_diag=now;
                    }
                    previous=current;
                }
                last=now;
            }
            msgDialogAbort();
        }
        /* Do not free a server while a worker is still active. */
        jhp_diag("SERVER_STOP_ENTER");
        rc=opftp_server_stop(server);
        jhp_diag("SERVER_STOP rc=%d",rc);
        if(rc==0) opftp_server_destroy(server);
        else { printf("JHP FTP: shutdown returned %d\n",rc); return 1; }
        if(!quit && rc!=0) alert("JHP FTP TURBO\nError de cierre.");
    }
net_finish:
    jhp_net_stop();
finish:
    sysUtilUnregisterCallback(SYSUTIL_EVENT_SLOT0);
    ioPadEnd();
    gcmSetWaitFlip(context); rsxFinish(context,1);
    free(host);
    jhp_diag_stop();
    return 0;
}
