from pathlib import Path
p=Path("engine/src/fs_ps3.c");s=p.read_text()
assert s.count('        ps3_io_init();')==1
s=s.replace('        ps3_io_init();','        /* Do not replace VSH default container. */')
a=s.index('    if(acc==OPFTP_O_RDONLY) {');b=s.index('    *fd = f;',a)
s=s[:a]+'    jhp_diag("RESIDENT_DIRECT_IO fd=%d acc=%d",f,acc);\n'+s[b:]
p.write_text(s)
p=Path("engine/src/thread.c");s=p.read_text()
s=s.replace('#include <sys/thread.h>', '#include <sys/ppu_thread.h>\n#include <sys/thread.h>')
s=s.replace('    sysThreadExit(0);','    sys_ppu_thread_exit(0);',1)
a=s.index('sysThreadCreate(&wt->t,');b=s.index(' != 0)',a)
s=s[:a]+'''sys_ppu_thread_create(&wt->t, ps3_thread_entry,
                        (uint64_t)(uintptr_t)sa, 1001, 128 * 1024,
                        SYS_PPU_THREAD_CREATE_JOINABLE, "opftp")'''+s[b:]
p.write_text(s)
p=Path("engine/src/pollset.c");s=p.read_text()
old='''    struct pollfd* nf = realloc(p->fds, ncap * sizeof(*nf));
    void** nu = realloc(p->users, ncap * sizeof(*nu));
    if (!nf || !nu) { free(nf); free(nu); return -1; }
    p->fds = nf;
    p->users = nu;'''
new='''    struct pollfd* nf = realloc(p->fds, ncap * sizeof(*nf));
    if (!nf) return -1;
    p->fds = nf;
    void** nu = realloc(p->users, ncap * sizeof(*nu));
    if (!nu) return -1;
    p->users = nu;'''
assert old in s
p.write_text(s.replace(old,new))

# Identify the resident service independently from other FTP servers.
p=Path("engine/src/server.c");s=p.read_text();assert "OpenPS3FTP ready." in s;p.write_text(s.replace("OpenPS3FTP ready.","JHP FTP TURBO 2.0 ready."))
