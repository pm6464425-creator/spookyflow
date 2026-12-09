"""Generate separate resident/manager files without altering standalone source."""
from pathlib import Path
for name in ("diag.h","diag.c","disk.c"):
    s=Path("jhp_ftp",name).read_text().replace("JHPFT0001","JHPFT0002")
    Path("jhp_resident",name).write_text(s)
Path("engine/src/jhp_diag.h").write_text(Path("jhp_resident/diag.h").read_text())
p=Path("jhp_resident/disk.c")
s=p.read_text()+r'''
/* Binary profile stored only under our own title. Validated before use. */
#define PROFILE DIR "JHP_PROFILE.bin"
int jhp_profile_load(void){
    sysFSStat st;
    if(sysFsStat(PROFILE,&st)||st.st_size!=16)return -1;
    s32 fd=-1;u64 n=0;uint32_t v[4]={0};
    if(sysFsOpen(PROFILE,SYS_O_RDONLY,&fd,NULL,0))return -1;
    int r=sysFsRead(fd,v,sizeof(v),&n);int c=sysFsClose(fd);
    if(r||c||n!=16||v[0]!=0x4a485032||v[3]!=(v[0]^v[1]^v[2]))return -1;
    if(v[1]!=65536&&v[1]!=131072&&v[1]!=262144&&v[1]!=524288&&v[1]!=1048576)return -1;
    if(v[2]>1||(v[2]&&v[1]!=1048576))return -1;
    selected_block=v[1];selected_lv2=(int)v[2];return 0;
}
int jhp_profile_save(void){
    uint32_t v[4]={0x4a485032,selected_block,(uint32_t)selected_lv2,0};
    v[3]=v[0]^v[1]^v[2];
    const char* tmp=PROFILE ".new";s32 fd=-1;u64 n=0;
    if(sysLv2FsOpen(tmp,SYS_O_WRONLY|SYS_O_CREAT|SYS_O_EXCL,&fd,0600,NULL,0))return -1;
    int r=sysFsWrite(fd,v,sizeof(v),&n);
    if(!r&&n==16)r=sysLv2FsFsync(fd);
    int c=sysFsClose(fd);
    if(!r&&!c&&n==16)r=sysLv2FsRename(tmp,PROFILE);
    else r=-1;
    if(r)sysLv2FsUnlink(tmp);
    return r?-1:0;
}
'''
p.write_text(s)
