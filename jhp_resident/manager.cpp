/* Native installer for a separately installed resident service.
 * No auto boot registration until the user manually tests and confirms it.
 * Never modify other plugins or flash. */
#include <stdio.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <malloc.h>
#include <ppu-lv2.h>
#include <sys/file.h>
#include <sys/systime.h>
#include <sysutil/msg.h>
#include <sysutil/sysutil.h>
#include <io/pad.h>
#include "rsxutil.h"
#include "boot_config.h"
#define JHP_NATIVE_APP 1
#include "diag.h"
extern "C" int jhp_profile_load(void);
extern "C" int jhp_profile_save(void);
extern u32 color_pitch;
extern u32* color_buffer[2];
static const char* boot="/dev_hdd0/boot_plugins.txt";
static const char* state="/dev_hdd0/game/JHPFT0002/USRDIR/RESIDENT_OK";
static volatile int quit=0,answered=0,answer=0;
static char original[JHP_CONFIG_CAP],changed[JHP_CONFIG_CAP],checkbuf[JHP_CONFIG_CAP];
static void cb(u64 status,u64,void*){if(status==SYSUTIL_EXIT_GAME)quit=1;}
static void dlg(msgButton b,void*){answer=(int)b;answered=1;}
static void frame(){sysUtilCheckCallback();flip();}
static bool ask(const char* msg,bool yn=true){
    answered=0;answer=0;
    int rc=msgDialogOpen2((msgType)(MSG_DIALOG_NORMAL|(yn?MSG_DIALOG_BTN_TYPE_YESNO:MSG_DIALOG_BTN_TYPE_OK)),msg,dlg,NULL,NULL);
    if(rc)return false;
    while(!quit&&!answered)frame();
    msgDialogAbort();for(int i=0;i<8&&!quit;i++)frame();
    return !quit&&answer==MSG_DIALOG_BTN_YES;
}
static bool missing(int rc){return (uint32_t)rc==0x80010006u||rc==2||rc==-2;}
static int read_file(const char* path,char* out,size_t cap,size_t* n,int* exists){
    sysFSStat st;int r=sysFsStat(path,&st);
    if(missing(r)){*exists=0;*n=0;return 0;}
    if(r||st.st_size>=cap)return -1;
    *exists=1;*n=(size_t)st.st_size;
    s32 fd=-1;if(sysFsOpen(path,SYS_O_RDONLY,&fd,NULL,0))return -1;
    size_t off=0;
    while(off<*n){
        u64 got=0;if(sysFsRead(fd,out+off,*n-off,&got)||!got||got>*n-off){sysFsClose(fd);return -1;}
        off+=(size_t)got;
    }
    return sysFsClose(fd)?-1:0;
}
static int write_new(const char* path,const char* data,size_t n){
    s32 fd=-1;
    if(sysLv2FsOpen(path,SYS_O_WRONLY|SYS_O_CREAT|SYS_O_EXCL,&fd,0600,NULL,0))return -1;
    size_t off=0;int rc=0;
    while(off<n){
        u64 got=0;if(sysFsWrite(fd,data+off,n-off,&got)||!got||got>n-off){rc=-1;break;}
        off+=(size_t)got;
    }
    if(!rc&&sysLv2FsFsync(fd))rc=-1;
    if(sysFsClose(fd))rc=-1;
    if(rc)sysLv2FsUnlink(path); /* only our exclusive file */
    return rc;
}
static int modify_boot(int enable){
    size_t n=0,m=0,k=0;int present=0,exists=0;
    if(read_file(boot,original,sizeof(original),&n,&present))return -1;
    int rc=boot_transform(original,n,enable,changed,sizeof(changed),&m);
    if(rc)return rc;
    if(m==n&&!memcmp(original,changed,n))return 0;
    u64 sec=0,ns=0;sysGetCurrentTime(&sec,&ns);
    char backup[180],temp[128];
    snprintf(backup,sizeof(backup),"/dev_hdd0/game/JHPFT0002/USRDIR/BOOT_BACKUP_%llu_%llu.txt",(unsigned long long)sec,(unsigned long long)ns);
    snprintf(temp,sizeof(temp),"/dev_hdd0/.jhp_boot_%llu_%llu.tmp",(unsigned long long)sec,(unsigned long long)ns);
    if(present&&write_new(backup,original,n))return -1;
    if(write_new(temp,changed,m))return -1;
    if(read_file(boot,checkbuf,sizeof(checkbuf),&k,&exists)||present!=exists||n!=k||memcmp(original,checkbuf,n)){
        sysLv2FsUnlink(temp);return -1;
    }
    /* Never delete or truncate the live boot file. Atomic rename or fail. */
    rc=sysLv2FsRename(temp,boot);
    if(rc){sysLv2FsUnlink(temp);return -1;}
    if(read_file(boot,checkbuf,sizeof(checkbuf),&k,&exists)||!exists||k!=m||memcmp(changed,checkbuf,m))return -1;
    return 0;
}
static int slot_info(unsigned i,char* name,char* path){
    memset(name,0,64);memset(path,0,512);
    lv2syscall5(8,0x7777,0x0047,i,(u64)(uintptr_t)name,(u64)(uintptr_t)path);
    name[63]=0;path[511]=0;return (int)p1;
}
static int load_own(unsigned i){
    lv2syscall5(8,0x1EE7,i,(u64)(uintptr_t)JHP_PATH,0,0);
    return (int)p1;
}
static int unload_own(unsigned i){
    char name[64],path[512];if(slot_info(i,name,path)||strcmp(path,JHP_PATH))return -1;
    lv2syscall2(8,0x364F,i);return (int)p1;
}
static int find_slots(int* own,int* free_slot){
    *own=*free_slot=-1;
    for(unsigned i=1;i<=6;i++){
        char name[64],path[512];int rc=slot_info(i,name,path);
        if(!rc&&!strcmp(path,JHP_PATH))*own=(int)i;
        else if(missing(rc)&&*free_slot<0)*free_slot=(int)i;
        else if(rc&&!missing(rc))return -1;
    }
    return 0;
}
static bool ready(){
    char s[32];size_t n=0;int exists=0;
    return !read_file(state,s,sizeof(s),&n,&exists)&&exists&&n==8&&!memcmp(s,"JHP_OK\n",7)&&s[7]=='\0';
}
static bool calibrate(){
    if(jhp_profile_load()==0)return true;
    if(jhp_diag_start()!=0)return false;
    if(jhp_disk_start()==0){
        answered=0;
        int dr=msgDialogOpen2((msgType)(MSG_DIALOG_NORMAL|MSG_DIALOG_SINGLE_PROGRESSBAR|MSG_DIALOG_DISABLE_CANCEL_ON),
            "JHP FTP TURBO 2.0\nCalibrando escritura del HDD una sola vez.\nNo se modifican juegos.",dlg,NULL,NULL);
        unsigned last=0;
        while(!jhp_disk_finished()){
            frame();if(quit)jhp_disk_cancel();
            unsigned p=(unsigned)jhp_disk_progress();
            if(!dr&&p!=last){msgDialogProgressBarReset(0);msgDialogProgressBarInc(0,p);last=p;}
        }
        jhp_disk_join();
        if(!dr){msgDialogAbort();for(int i=0;i<8&&!quit;i++)frame();}
    }
    int rc=quit?-1:jhp_profile_save();
    jhp_diag_stop();return rc==0&&!quit;
}
static void run(){
    sysFSStat st;if(sysFsStat(JHP_PATH,&st)||st.st_size<4096){ask("Modulo JHP ausente. Reinstala el PKG.",false);return;}
    size_t n=0;int exists=0;
    if(read_file(boot,original,sizeof(original),&n,&exists)||memchr(original,0,n)){ask("No se pudo leer boot_plugins.txt de forma segura. No se ha modificado.",false);return;}
    bool enabled=boot_count_own(original,n)!=0;
    int own=-1,slot=-1;
    if(find_slots(&own,&slot)){ask("Cobra/PS3MAPI no disponible. No se ha modificado nada.",false);return;}
    if(enabled){
        if(!ask("JHP FTP TURBO 2.0\nInicio automatico ACTIVADO.\nSi: quitar solo JHP del arranque y detenerlo.\nNo: conservar y salir."))return;
        if(modify_boot(0)){ask("No se pudo guardar el archivo de arranque. Conservado el respaldo.",false);return;}
        int rc=own>=0?unload_own((unsigned)own):0;
        ask(rc?"Inicio automatico desactivado. Reinicia para detener el plugin.":"JHP desactivado. Los otros plugins siguen intactos.",false);return;
    }
    if(own>=0){
        if(!ready()){
            if(ask("JHP cargado, pero servidor no confirmado. Puerto 21 ocupado o fallo de inicio.\nSi: descargar solo JHP.\nNo: salir."))unload_own((unsigned)own);
            return;
        }
        if(!ask("JHP FTP TURBO 2.0\nServidor residente iniciado.\nConfirma que ya probaste una transferencia correcta desde el XMB.\nSi: activar inicio automatico.\nNo: salir sin activar."))return;
        int rc=modify_boot(1);
        ask(rc==-2?"No hay espacio en la lista de arranque de Cobra. No se modifico.":rc?"No se pudo guardar el inicio automatico. No se borraron otros plugins.":"Inicio automatico ACTIVADO. JHP iniciara con Cobra al encender la PS3.",false);
        return;
    }
    if(slot<0){ask("No hay un slot libre de Cobra. No se modificaron otros plugins.",false);return;}
    if(!ask("JHP FTP TURBO 2.0\nProbar servidor residente en esta sesion.\nSi: cargar JHP sin tocar el arranque.\nNo: salir."))return;
    if(!calibrate()){if(!quit)ask("Calibracion no guardada. No se cargo el plugin.",false);return;}
    sysLv2FsUnlink(state);
    /* Re-check slot immediately before load, never unload another plugin. */
    if(find_slots(&own,&slot)||own>=0||slot<0){ask("No hay slot disponible. No se ha modificado nada.",false);return;}
    int rc=load_own((unsigned)slot);
    if(rc){ask("Cobra no pudo cargar el modulo JHP. No se activo el arranque.",false);return;}
    ask("Solicitud de carga enviada. Regresa al XMB y prueba FileZilla, puerto 21.\nLuego abre este instalador para activar el inicio automatico.",false);
}
int main(){
    void* host=memalign(1024*1024,HOST_SIZE);if(!host)return 1;
    init_screen(host,HOST_SIZE);ioPadInit(1);sysUtilRegisterCallback(SYSUTIL_EVENT_SLOT0,cb,NULL);
    memset(color_buffer[0],0x18,display_height*color_pitch);memset(color_buffer[1],0x18,display_height*color_pitch);frame();
    run();
    sysUtilUnregisterCallback(SYSUTIL_EVENT_SLOT0);ioPadEnd();
    gcmSetWaitFlip(context);rsxFinish(context,1);free(host);return 0;
}
