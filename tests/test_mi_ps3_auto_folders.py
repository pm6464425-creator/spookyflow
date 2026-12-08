#!/usr/bin/env python3
"""Compile the actual startup mkdir routine against a simulated LV2 filesystem."""
from pathlib import Path
import re
import subprocess
import tempfile

src = Path("src/ps3/ps3_fs.c").read_text()
scanner = Path("src/core/scanner.c").read_text()
main = Path("src/ps3/main.c").read_text()
start = src.index("void ps3_fs_mkdirs(void)")
end = src.index("\n/* V15.18", start)
routine = src[start:end]
roots = re.findall(r'"(/dev_hdd0/[^"]+)"', routine)
expected = set(re.findall(r'"(/dev_hdd0/[^"]+)"', scanner[scanner.index("static const ScanRoot k_roots"):scanner.index("/* Scratch buffers")]))
assert set(roots) == expected | {"/dev_hdd0/tmp", "/dev_hdd0/ARCADE/COVERS"}
assert main.index("ps3_fs_mkdirs();") < main.index("app_init(")
assert not any(x in routine for x in ("sysFsUnlink", "sysFsRename", "sysFsRmdir", "fopen", "/dev_usb"))
harness = r"""
#include <assert.h>
#include <stdio.h>
#include <string.h>
#include <stdarg.h>
#define SF_S_IFMT 0170000
#define SF_S_IFDIR 0040000
#define SF_DATA_DIR "/dev_hdd0/tmp/spookyflow"
#define SF_TABS_DIR SF_DATA_DIR "/TABS"
#define SF_SOUNDS_DIR SF_DATA_DIR "/SOUNDS"
#define SF_MUSIC_DIR SF_DATA_DIR "/MUSIC"
#define SF_BG_DIR SF_DATA_DIR "/BG"
#define SF_CASES_DIR SF_DATA_DIR "/CASES"
#define SF_COVERS_DIR SF_DATA_DIR "/COVERS"
typedef struct { int st_mode; } sysFSStat;
static const char *const paths[] = {
    "/dev_hdd0/GAMES", "/dev_hdd0/GAMEZ", "/dev_hdd0/PS3ISO",
    "/dev_hdd0/PS2ISO", "/dev_hdd0/PSXISO", "/dev_hdd0/PSXGAMES",
    "/dev_hdd0/BDISO", "/dev_hdd0/SNES", "/dev_hdd0/ARCADE",
    "/dev_hdd0/ARCADE/COVERS"
};
enum { N = sizeof(paths)/sizeof(paths[0]) };
static int mode[N], writes[N], fail_index=-1, messages;
static int lookup(const char *p) {
    int i;
    for(i=0;i<N;i++) if(!strcmp(p,paths[i])) return i;
    assert(!strncmp(p,"/dev_hdd0/tmp",13));
    return -1;
}
static int sysFsStat(const char *p,sysFSStat *st) {
    int i=lookup(p);
    if(i<0 || !mode[i]) return -1;
    st->st_mode=mode[i]; return 0;
}
static int sysFsMkdir(const char *p,int permission) {
    int i=lookup(p); assert(permission==0777);
    if(i<0) return 0;
    ++writes[i];
    if(mode[i] || i==fail_index || (i==9 && mode[8]!=SF_S_IFDIR)) return -1;
    mode[i]=SF_S_IFDIR; return 0;
}
static void log_printf(const char *fmt,...) { assert(fmt); ++messages; }
""" + routine + r"""
int main(void) {
    int i;
    /* Clean drive: all ten directories appear, including child after parent. */
    ps3_fs_mkdirs();
    for(i=0;i<N;i++) assert(mode[i]==SF_S_IFDIR && writes[i]==1);
    assert(messages==0);
    /* Repeated startup: existing paths are not modified. */
    ps3_fs_mkdirs();
    for(i=0;i<N;i++) assert(mode[i]==SF_S_IFDIR && writes[i]==1);
    assert(messages==0);
    /* One missing folder is repaired without touching the others. */
    mode[3]=0; ps3_fs_mkdirs();
    for(i=0;i<N;i++) assert(mode[i]==SF_S_IFDIR && writes[i]==(i==3?2:1));
    /* A file occupying a folder name is preserved. Others are still created. */
    memset(mode,0,sizeof mode); memset(writes,0,sizeof writes);
    mode[0]=0100000; messages=0; ps3_fs_mkdirs();
    assert(mode[0]==0100000 && writes[0]==0 && messages==1);
    for(i=1;i<N;i++) assert(mode[i]==SF_S_IFDIR && writes[i]==1);
    /* Failure on one path does not prevent creation of remaining directories. */
    memset(mode,0,sizeof mode); memset(writes,0,sizeof writes);
    fail_index=2; messages=0; ps3_fs_mkdirs();
    assert(!mode[2] && writes[2]==1 && messages==1);
    for(i=0;i<N;i++) if(i!=2) assert(mode[i]==SF_S_IFDIR && writes[i]==1);
    /* Failed creation can be retried on a later startup. */
    fail_index=-1; ps3_fs_mkdirs();
    for(i=0;i<N;i++) assert(mode[i]==SF_S_IFDIR);
    assert(writes[2]==2 && messages==1);
    puts("PASS 6 startup scenarios; 10 folders; no writes to existing library paths");
    return 0;
}
"""
with tempfile.TemporaryDirectory() as d:
    f=Path(d)/"folders.c"; f.write_text(harness)
    exe=Path(d)/"folders"
    subprocess.run(["cc","-std=c99","-Wall","-Wextra","-Werror","-fsanitize=undefined",str(f),"-o",str(exe)],check=True)
    subprocess.run([str(exe)],check=True)
print("PASS scanner roots and startup order match; internal HDD only")
