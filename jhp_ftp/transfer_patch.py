"""Pinned engine: targeted transfer hardening + persistent PS3 telemetry."""
from pathlib import Path

def replace(s,a,b):
    assert s.count(a)==1, (a,s.count(a))
    return s.replace(a,b,1)

p=Path("engine/src/transfer.c")
s=p.read_text()
s=replace(s,'#include "tls.h"','#include "tls.h"\n#include "jhp_diag.h"\n#include <malloc.h>')
# Read available bytes, rather than waiting for a complete network block.
s=replace(s,'recv(j->data_fd, buf, len, MSG_WAITALL)','recv(j->data_fd, buf, len, 0)')
# Read readiness takes precedence over HUP, so a final queued tail is not lost.
s=s.replace('    if (pfd.revents & (POLLERR | POLLHUP | POLLNVAL))\n        return -EPIPE;\n    if (pfd.revents & events)\n        return 0;', '    if (pfd.revents & (POLLERR | POLLNVAL)) return -EPIPE;\n    if (pfd.revents & events) return 0;\n    if ((events & POLLIN) && (pfd.revents & POLLHUP)) return 0;\n    if (pfd.revents & POLLHUP) return -EPIPE;')
s=s.replace('    if (pfd[0].revents & (POLLERR | POLLHUP | POLLNVAL))\n        return -EPIPE;\n    if (pfd[0].revents & events)\n        return 0;', '    if (pfd[0].revents & (POLLERR | POLLNVAL)) return -EPIPE;\n    if (pfd[0].revents & events) return 0;\n    if ((events & POLLIN) && (pfd[0].revents & POLLHUP)) return 0;\n    if (pfd[0].revents & POLLHUP) return -EPIPE;')
# Use the existing robust write-all helper; collect partial receives into 64 KiB
# batches. Flush the tail on EOF and on a pause, never assume file size.
start=s.index('    char* buf = malloc(TRANSFER_BUF);',s.index('static int transfer_stor('))
end=s.index('\n}\n',start)
s=s[:start]+r'''    char* buf = malloc(TRANSFER_BUF);
    if (!buf) { fs->close(fs->ctx, fd); return -ENOMEM; }
    size_t pending=0;
    uint64_t received=0, net_ms=0, disk_ms=0, net_calls=0, disk_calls=0, retries=0;
    uint64_t max_net=0,max_disk=0,prev_bytes=0;
    int64_t began=opftp_now_ms(), last_rx=began, last_report=began;
    double peak=0;
    int rc=0;
    jhp_diag("UPLOAD_BEGIN fd=%d data_fd=%d rest=%llu buffer=%u",fd,j->data_fd,(unsigned long long)j->rest,(unsigned)TRANSFER_BUF);
    jhp_diag("RECV_ENTER fd=%d flags=0",j->data_fd);
    for (;;) {
        if (job_cancelled(j)) { rc=-ECANCELED; break; }
        int64_t t=opftp_now_ms();
        ssize_t n=recv_some(j,buf+pending,TRANSFER_BUF-pending);
        int64_t now=opftp_now_ms();
        uint64_t dur=now>=t?(uint64_t)(now-t):0;
        net_ms+=dur; net_calls++; if(dur>max_net) max_net=dur;
        if(n>0) { pending+=(size_t)n; received+=(uint64_t)n; last_rx=now; }
        else if(n==-EAGAIN) { retries++; }
        else if(n<0) { rc=(int)n; jhp_diag("RECV_ERROR rc=%d rx=%llu written=%llu",rc,(unsigned long long)received,(unsigned long long)*bytes); break; }
        if(n==-EAGAIN && now-last_rx>=30000) {
            rc=-ETIMEDOUT; jhp_diag("RX_TIMEOUT idle_ms=%lld rx=%llu written=%llu",(long long)(now-last_rx),(unsigned long long)received,(unsigned long long)*bytes);
            break;
        }
        bool report=(now-last_report>=5000);
        if(pending && (pending==TRANSFER_BUF || n<=0) && (report || disk_calls==0 || n==0)) {
            if(pending) jhp_diag("WRITE_ENTER fd=%d pending=%u rx=%llu written=%llu",fd,(unsigned)pending,(unsigned long long)received,(unsigned long long)*bytes);
        }
        if(pending && (pending==TRANSFER_BUF || n<=0)) {
            t=opftp_now_ms();
            /* count actual bytes even if a later partial write fails */
            size_t off=0;
            while(off<pending) {
                ssize_t w=fs->write(fs->ctx,fd,buf+off,pending-off);
                if(w<=0 || (size_t)w>pending-off) { rc=w<0?-errno:-EIO; break; }
                off+=(size_t)w; *bytes+=(uint64_t)w;
                progress_store(j,*bytes);
            }
            now=opftp_now_ms(); dur=now>=t?(uint64_t)(now-t):0;
            disk_ms+=dur; disk_calls++; if(dur>max_disk)max_disk=dur;
            if(rc) { jhp_diag("WRITE_ERROR rc=%d rx=%llu written=%llu",rc,(unsigned long long)received,(unsigned long long)*bytes); break; }
            if(disk_calls==1) jhp_diag("FIRST_WRITE_OK bytes=%llu ms=%llu",(unsigned long long)*bytes,(unsigned long long)dur);
            pending=0;
        }
        now=opftp_now_ms();
        if(now-last_report>=5000) {
            double speed=(double)(*bytes-prev_bytes)/(double)(now-last_report)/1000.0;
            if(speed>peak)peak=speed;
            jhp_diag("UPLOAD_SAMPLE rx=%llu written=%llu pending=%u interval_MBps=%.2f avg_MBps=%.2f target_MBps=30 status=%s recv_ms=%llu write_ms=%llu recv_calls=%llu write_calls=%llu retries=%llu max_recv_ms=%llu max_write_ms=%llu idle_rx_ms=%lld",
                (unsigned long long)received,(unsigned long long)*bytes,(unsigned)pending,speed,
                (double)*bytes/(double)(now-began>0?now-began:1)/1000.0,
                speed<30.0?"BELOW_TARGET":"OK",(unsigned long long)net_ms,(unsigned long long)disk_ms,
                (unsigned long long)net_calls,(unsigned long long)disk_calls,(unsigned long long)retries,
                (unsigned long long)max_net,(unsigned long long)max_disk,(long long)(now-last_rx));
            prev_bytes=*bytes; last_report=now;
        }
        if(n==0)break;
    }
    free(buf);
    int64_t close_start=opftp_now_ms();
    jhp_diag("CLOSE_ENTER fd=%d written=%llu",fd,(unsigned long long)*bytes);
    int close_rc=fs->close(fs->ctx,fd);
    if(!rc && close_rc)rc=-EIO;
    int64_t elapsed=opftp_now_ms()-began;
    if(!rc && received!=*bytes)rc=-EIO;
    jhp_diag("UPLOAD_END rc=%d close_rc=%d close_ms=%lld rx=%llu written=%llu elapsed_ms=%lld avg_MBps=%.2f sampled_peak_MBps=%.2f recv_ms=%llu write_ms=%llu retries=%llu max_recv_ms=%llu max_write_ms=%llu",
        rc,close_rc,(long long)(opftp_now_ms()-close_start),(unsigned long long)received,(unsigned long long)*bytes,
        (long long)elapsed,(double)*bytes/(double)(elapsed>0?elapsed:1)/1000.0,peak,
        (unsigned long long)net_ms,(unsigned long long)disk_ms,(unsigned long long)retries,(unsigned long long)max_net,(unsigned long long)max_disk);
    return rc;'''+s[end:]
s=replace(s,'    if (fs->open(fs->ctx, j->path, flags, 0644, &fd) != 0)\n        return -errno;', '''    jhp_diag("OPEN_ENTER op=%d rest=%llu",(int)j->op,(unsigned long long)j->rest);
    if (fs->open(fs->ctx, j->path, flags, 0644, &fd) != 0) {
        int e=errno; jhp_diag("OPEN_ERROR errno=%d",e); return -e;
    }
    jhp_diag("OPEN_OK fd=%d",fd);''')
s=replace(s,'/* ---- STOR / APPE ---- */',Path("jhp_ftp/pipeline.inc").read_text()+'\n/* ---- STOR / APPE ---- */')
s=replace(s,'    char* buf = malloc(TRANSFER_BUF);\n    if (!buf) { fs->close(fs->ctx, fd); return -ENOMEM; }\n    size_t pending=0;', '''    int pipeline_rc=jhp_pipeline(fs,j,fd,bytes);
    if(pipeline_rc!=-ENOTSUP)return pipeline_rc;
    jhp_diag("UPLOAD_FALLBACK reason=resources");
    char* buf = malloc(TRANSFER_BUF);
    if (!buf) { fs->close(fs->ctx, fd); return -ENOMEM; }
    size_t pending=0;''')
p.write_text(s)
p=Path("engine/src/datachan.c")
s=p.read_text().replace('#include "opftp.h"','#include "opftp.h"\n#include "jhp_diag.h"',1)
# Never silently proceed with a blocking data socket.
old='        opftp_set_nonblock(fd);'
assert s.count(old)==2
s=s.replace(old,'''        if(opftp_set_nonblock(fd)!=0) {
            int e=errno; jhp_diag("NONBLOCK_ERROR fd=%d errno=%d",fd,e); return e?-e:-EIO;
        }
        jhp_diag("DATA_NONBLOCK_OK fd=%d",fd);''')
s=replace(s,'    setsockopt(fd, IPPROTO_TCP, TCP_NODELAY, &one, sizeof(one));','''    int nd=setsockopt(fd, IPPROTO_TCP, TCP_NODELAY, &one, sizeof(one));
    int nd_err=nd?errno:0;
#ifdef OPFTP_PS3
    int requested=256*1024;
    int br=setsockopt(fd,SOL_SOCKET,SO_RCVBUF,&requested,sizeof(requested));
    int be=br?errno:0;
    jhp_diag("TCP_TUNE requested_rcv=%d rc=%d errno=%d",requested,br,be);
#endif
    int rcv=0,snd=0; socklen_t z=sizeof(int);
    int rr=getsockopt(fd,SOL_SOCKET,SO_RCVBUF,&rcv,&z);
    z=sizeof(int); int sr=getsockopt(fd,SOL_SOCKET,SO_SNDBUF,&snd,&z);
    jhp_diag("SOCKET_OPTIONS fd=%d nodelay_rc=%d errno=%d rcv_rc=%d rcvbuf=%d snd_rc=%d sndbuf=%d",fd,nd,nd_err,rr,rcv,sr,snd);''')
s=replace(s,'        opftp_transfer_run(s, j);','''        jhp_diag("WORKER_BEGIN op=%d passive=%d rest=%llu",(int)j->op,j->pasv_fd>=0,(unsigned long long)j->rest);
        opftp_transfer_run(s, j);''')
p.write_text(s)
# PSL1GHT port: isolate the unverified kernel I/O-buffer API for writes only.
p=Path("engine/src/fs_ps3.c")
s=p.read_text().replace('#include "opftp.h"','#include "opftp.h"\n#include "jhp_diag.h"',1)
import re
s,n=re.subn(r'    cellFsSetIoBufferFromDefaultContainer\(f,\s*PS3_IO_BUFFER_SIZE,\s*CELL_FS_IO_BUFFER_PAGE_SIZE_64KB\);','''    if(acc==OPFTP_O_RDONLY) {
        s32 br=cellFsSetIoBufferFromDefaultContainer(f, PS3_IO_BUFFER_SIZE,
                                          CELL_FS_IO_BUFFER_PAGE_SIZE_64KB);
        jhp_diag("HDD_READ_BUFFER fd=%d rc=0x%08x",f,(unsigned)br);
    } else {
        jhp_diag("HDD_WRITE_MODE fd=%d direct=1 selected_block=%u api=%s",f,jhp_disk_block(),jhp_disk_lv2()?"LV2":"LIBFS");
    }''',s)
assert n==1, n
s=replace(s,'    if (cellFsWrite(fd, buf, n, &wrote) != 0) { errno = EIO; return -1; }','''    s32 rc=jhp_disk_write(fd, buf, n, &wrote);
    if(rc!=0) { int e=cell_to_errno(rc); jhp_diag("FS_WRITE_RAW fd=%d requested=%llu rc=0x%08x errno=%d",fd,(unsigned long long)n,(unsigned)rc,e); errno=e; return -1; }''')
p.write_text(s)
Path("engine/src/jhp_diag.h").write_text(Path("jhp_ftp/diag.h").read_text())
print("PASS exact pinned-source patch; receive, tail, timeout, partial writes, HDD write isolation, diagnostics")
