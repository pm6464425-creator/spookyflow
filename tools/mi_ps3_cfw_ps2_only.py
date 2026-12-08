#!/usr/bin/env python3
"""Apply the PS2-only CFW launch change after the V15.79 integration."""
from pathlib import Path
import subprocess
import tempfile

def once(s, old, new):
    assert s.count(old) == 1, (old[:100], s.count(old))
    return s.replace(old, new, 1)

def cut(s, start, end, replacement=""):
    assert s.count(start)==1, (start,s.count(start))
    a=s.index(start)
    assert s.count(end,a+len(start))==1, (end,s.count(end,a+len(start)))
    b=s.index(end,a+len(start))
    return s[:a]+replacement+s[b:]

def patch_app(s):
    s=cut(s, "/* V15.21: Optional auto-start of installed PS2 Classics from XMB.",
          "static void launch_disc(App *a, int disc)")
    s=once(s,"    if (a->tab == PLAT_PS2 && a->host.launch_ps2) {",
        """    if (a->tab == PLAT_PS2) {
        if (!a->host.launch_ps2 || !a->host.ps2_preflight) {
            app_show_toast(a, "PS2: Cobra no disponible");
            return;
        }""")
    s=once(s,"        int result = a->host.ps2_preflight ? a->host.ps2_preflight(path) : -1;",
             "        int result = a->host.ps2_preflight(path);")
    s=cut(s,"            if (result == -41) {",
           "            else if (result == -42)",
           """            if (result == -41)
                app_show_toast(a, "PS2 ISO: requiere CFW con Cobra activo");
""")
    s=cut(s,"    if (a->ps2_hen_busy && a->host.ps2_hen_poll) {",
          "    /* Existing size scan also uses the host background-thread launcher.")
    s=once(s,"    if (a->tab == PLAT_PS2 && a->host.launch)\n        ps2cfg_apply(a, path, lib_str(a->lib, d ? d->id : g->id), c.ps2cfg);\n","")
    assert "PS2U10000" not in s and "ps2_hen_start" not in s and "ps2_hen_poll" not in s
    return s

def patch_main(s):
    s=once(s,'#include "sf_ps2_hen.h"\n','')
    s=cut(s,"static int s_ps2_video_hen_last_poll;","static Library g_lib;")
    s=once(s,"        sf_ps2_hen_cancel(); /* abort any in-progress encrypted temporary file */\n","")
    s=once(s,"    host.ps2_hen_start = ps2_video_hen_start;\n","")
    s=once(s,"    host.ps2_hen_poll = ps2_video_hen_poll;\n","")
    assert "sf_ps2_hen_" not in s and "ps2_video_hen_" not in s
    assert "host.launch_ps2 = ps2_video_cobra_mount;" in s
    assert "host.ps2_preflight = ps2_video_preflight;" in s
    return s

app=Path("src/core/app.c")
main=Path("src/ps3/main.c")
app_old=app.read_text()
main_old=main.read_text()
app_new=patch_app(app_old)
main_new=patch_main(main_old)
# Review 1: native mount implementation and other platform blocks unchanged.
anchor="    /* V15.23 PS1:"
tail="    /* Existing size scan also uses the host background-thread launcher."
assert app_new[app_new.index(anchor):app_new.index(tail)] == (
    app_old[app_old.index(anchor):app_old.index(tail)]
    .replace("    if (a->tab == PLAT_PS2 && a->host.launch)\n        ps2cfg_apply(a, path, lib_str(a->lib, d ? d->id : g->id), c.ps2cfg);\n","")
    .split("    if (a->ps2_hen_busy && a->host.ps2_hen_poll) {")[0])
assert main_new.count("rc=sf_ps2_mount(iso_path,emulator);")==1
backend=Path("src/ps3/sf_ps2_mount.c").read_text()
assert "if (raw_hen()==0x1337) return -41;" in backend
assert "cobra_mount_ps2_disc_image(parts,n,tracks,1)" in backend
assert "cobra_send_fake_disc_insert_event()" in backend
print("REVIEW 1: native backend and non-PS2 launch paths preserved")
# Review 2: compile and exercise the exact changed dispatch block, no duplicate logic.
block=app_new[app_new.index("    if (a->tab == PLAT_PS2) {\n        if (!a->host.launch_ps2"):app_new.index(anchor)]
harness=r"""
#include <assert.h>
#include <stdio.h>
#include <string.h>
#define PLAT_PS2 2
#define PS2CFG_AUTO 0
#define SND_CONFIRM 1
typedef struct {int (*launch_ps2)(const char*,int); int (*ps2_preflight)(const char*);} Host;
typedef struct {int tab,launched; Host host; char last_launch[100]; void *lib;} App;
typedef struct {int ps2cfg,emulator;} GameCfg;
typedef struct {int id;} Game;
typedef Game Disc;
static int pre_rc, mount_rc, pre_calls, mount_calls, configs, autos, exits, sounds, toasts;
static int pre(const char*p){assert(p);++pre_calls;return pre_rc;}
static int mount(const char*p,int e){assert(p&&e==1);++mount_calls;return mount_rc;}
static void app_show_toast(App*a,const char*s){(void)a;assert(s);++toasts;}
#define log_printf(...) ((void)0)
static const char* lib_str(void*l,int id){(void)l;(void)id;return "SLUS12345";}
static void ps2cfg_apply(App*a,const char*p,const char*i,int c){(void)a;(void)p;(void)i;(void)c;++configs;}
static void ps2cfg_auto_cobra(App*a,const char*p,const char*i){(void)a;(void)p;(void)i;++autos;}
static void sound_play(int s){assert(s==SND_CONFIRM);++sounds;}
static void sf_strlcpy(char*d,const char*s,size_t n){snprintf(d,n,"%s",s);}
static void app_request_exit(App*a,const char*s){assert(a->launched&&s);++exits;}
static void run(App*a,const char*path,GameCfg c){
    const char *name="PS2 test";Game game={1};const Game*g=&game;const Disc*d=NULL;
""" + block + r"""
}
static void reset(void){pre_rc=mount_rc=pre_calls=mount_calls=configs=autos=exits=sounds=toasts=0;}
int main(void){
    const char*path="/dev_hdd0/PS2ISO/Test.iso"; GameCfg c={0,1}; App a;
    const int errors[]={-41,-42,-43,-44,-45,-46,-47,-48,-49,-50,-51,-52};
    size_t i;
    for(i=0;i<sizeof(errors)/sizeof(errors[0]);i++){
        reset();memset(&a,0,sizeof a);a.tab=PLAT_PS2;a.host.launch_ps2=mount;a.host.ps2_preflight=pre;
        pre_rc=errors[i];run(&a,path,c);
        assert(pre_calls==1&&!mount_calls&&!configs&&!autos&&!exits&&!a.launched&&toasts==1);
    }
    reset();memset(&a,0,sizeof a);a.tab=PLAT_PS2;run(&a,path,c);
    assert(!pre_calls&&!mount_calls&&!a.launched&&toasts==1);
    reset();a.host.launch_ps2=mount;run(&a,path,c);
    assert(!pre_calls&&!mount_calls&&!a.launched&&toasts==1);
    reset();a.host.ps2_preflight=pre;mount_rc=-50;run(&a,path,c);
    assert(pre_calls==1&&mount_calls==1&&configs==1&&autos==1&&!exits&&!a.launched&&toasts==1);
    reset();run(&a,path,c);
    assert(pre_calls==1&&mount_calls==1&&configs==1&&autos==1&&exits==1&&sounds==1&&a.launched&&!toasts);
    reset();a.launched=0;c.ps2cfg=2;run(&a,path,c);
    assert(pre_calls==1&&mount_calls==1&&configs==1&&!autos&&exits==1&&a.launched);
    reset();a.launched=0;a.tab=1;run(&a,path,c);
    assert(!pre_calls&&!mount_calls&&!configs&&!exits&&!a.launched);
    puts("18 PS2 dispatch scenarios passed");
    return 0;
}
"""
with tempfile.TemporaryDirectory() as td:
    p=Path(td)/"route.c"; p.write_text(harness)
    exe=Path(td)/"route"
    subprocess.run(["cc","-std=c99","-Wall","-Wextra","-Werror","-fsanitize=undefined",str(p),"-o",str(exe)],check=True)
    subprocess.run([str(exe)],check=True)
print("REVIEW 2: PS2 dispatch tests passed")
# Review 3: original native ISO path and split-file safety suite.
Path("build-host").mkdir(exist_ok=True)
subprocess.run(["cc","-std=c99","-Wall","-Wextra","-Werror","-fsanitize=undefined","-Isrc/core","src/core/ps2_mount_plan.c","tests/test_ps2_mount_plan.c","-o","build-host/test_cfw_ps2_paths"],check=True)
subprocess.run(["build-host/test_cfw_ps2_paths"],check=True)
print("REVIEW 3: native ISO path tests passed")
# The HEN guard remains in the native backend; remove only the unreachable
# worker from the PS3 build. Keep its source and old config assets untouched.
mk=Path("Makefile")
old=mk.read_text()
new=once(old,"CFILES   := $(foreach dir,$(SOURCES),$(notdir $(wildcard $(dir)/*.c)))",
             "CFILES   := $(filter-out sf_ps2_hen.c,$(foreach dir,$(SOURCES),$(notdir $(wildcard $(dir)/*.c))))")
app.write_text(app_new)
main.write_text(main_new)
mk.write_text(new)
print("CFW PS2 patch applied: no PS2 Classics launch or worker linked")
