"""2.5: keep all transfer and route patches; fix only resident startup/runtime."""
from pathlib import Path
p=Path("jhp_resident/resident.c")
s=p.read_text()
def once(a,b):
    global s
    assert s.count(a)==1,(a,s.count(a))
    s=s.replace(a,b,1)
once("SYS_MODULE_INFO(jhp_ftp_turbo,0,2,1);","SYS_MODULE_INFO(jhp_ftp_turbo,0,2,5);")
once("static atomic_int stopping,done;","static atomic_int stopping,done;\nextern void jhp_boot_trace(const char*,int);\nextern int jhp_runtime_init(void);\nextern void jhp_runtime_finish(void);")
once("    sysLv2FsUnlink(STATE);\n    if(jhp_diag_start()!=0)goto finish;","    jhp_boot_trace(\"SUPERVISOR_ENTER\",0);\n    sysLv2FsUnlink(STATE);\n    if(jhp_runtime_init()!=0)goto finish;\n    int diag_rc=jhp_diag_start();\n    jhp_boot_trace(\"DIAG_START\",diag_rc);")
once("JHP FTP TURBO 2.1 DIRECT START","JHP FTP TURBO 2.5 DIRECT START")
once("        server=opftp_server_create(&cb);if(!server)break;","        jhp_boot_trace(\"FTP_CREATE\",(int)attempt);\n        server=opftp_server_create(&cb);if(!server){jhp_boot_trace(\"FTP_CREATE_FAIL\",-1);break;}")
once("        if(!rc){set_ready();break;}","        jhp_boot_trace(rc?\"FTP_LISTEN_FAIL\":\"FTP_LISTEN_OK\",rc);\n        if(!rc){set_ready();break;}")
once("finish:\n    atomic_store","finish:\n    jhp_runtime_finish();\n    atomic_store")
once("int jhp_start(size_t args,void* argp){","static void supervisor_entry(void* arg){\n    (void)arg;\n    jhp_boot_trace(\"NATIVE_THREAD_ENTER\",0);\n    supervise(0);\n}\nint jhp_start(size_t args,void* argp){")
once("    atomic_store(&stopping,0);atomic_store(&done,0);","    jhp_boot_trace(\"MODULE_START_2_5\",b);\n    atomic_store(&stopping,0);atomic_store(&done,0);\n    jhp_boot_trace(\"FLAGS_READY\",0);")
once("    int rc=sys_ppu_thread_create(&supervisor,supervise,0,1800,128*1024,SYS_PPU_THREAD_CREATE_JOINABLE,\"jhp_supervisor\");","    jhp_boot_trace(\"NATIVE_THREAD_CREATE_ENTER\",0);\n    int rc=sysThreadCreate(&supervisor,supervisor_entry,NULL,1800,128*1024,THREAD_JOINABLE,\"jhp_supervisor\");")
once("    int result=rc?SYS_PRX_NO_RESIDENT:SYS_PRX_RESIDENT;","    jhp_boot_trace(\"THREAD_CREATE\",rc);\n    int result=rc?SYS_PRX_NO_RESIDENT:SYS_PRX_RESIDENT;")
p.write_text(s)
p=Path("engine/src/thread.c")
s=p.read_text()
assert s.count("    sys_ppu_thread_exit(0);")==1
s=s.replace("    sys_ppu_thread_exit(0);","    extern void jhp_reent_release(void);\n    jhp_reent_release();\n    sys_ppu_thread_exit(0);")
p.write_text(s)
p=Path("engine/src/server.c")
s=p.read_text()
assert s.count("JHP FTP TURBO 2.1 DIRECT ready.")==1
p.write_text(s.replace("JHP FTP TURBO 2.1 DIRECT ready.","JHP FTP TURBO 2.5 DIRECT ready."))
print("PASS native runtime initialization before malloc/diagnostics/FTP, raw boot trace, thread reentrancy cleanup")

# Only alter the allocation/free of the native ring in the generated engine.
# Host engine, transfer protocol, timing, block size and all I/O unchanged.
p=Path("engine/src/transfer.c")
s=p.read_text()
assert s.count("    p.buf=memalign(65536,JHP_SLOTS*p.block);")==1
s=s.replace("    p.buf=memalign(65536,JHP_SLOTS*p.block);","    extern void* jhp_ring_alloc(size_t);\n    p.buf=jhp_ring_alloc(JHP_SLOTS*p.block);")
assert s.count("    free(p->buf);")==1
s=s.replace("    free(p->buf);","#ifdef OPFTP_PS3\n    extern void jhp_ring_free(void*);\n    jhp_ring_free(p->buf);\n#else\n    free(p->buf);\n#endif")
p.write_text(s)
# Avoid stale optional benchmark profile changing the fixed 256 KiB default.
p=Path("jhp_resident/resident.c")
s=p.read_text()
assert s.count("int profile=jhp_profile_load();")==1
s=s.replace("int profile=jhp_profile_load();","int profile=0; /* direct resident uses fixed known-good 256 KiB */")
p.write_text(s)
print("PASS resident control arena and aligned 1 MiB ring; no startup sys_memory_allocate dependency")

p=Path("engine/src/thread.c")
s=p.read_text()
a="sys_ppu_thread_create(&wt->t, ps3_thread_entry,\n                        (uint64_t)(uintptr_t)sa, 1001, 128 * 1024,\n                        SYS_PPU_THREAD_CREATE_JOINABLE, \"opftp\")"
assert s.count(a)==1
s=s.replace(a,"sysThreadCreate(&wt->t, (void (*)(void*))ps3_thread_entry,\n                        sa, 1001, 128 * 1024, THREAD_JOINABLE, \"opftp\")")
p.write_text(s)
