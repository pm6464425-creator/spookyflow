/* Bounded producer/consumer upload. Only writer touches file fd; only
 * producer touches network/TLS. Slots remain occupied until fully written. */
#define JHP_SLOTS 4
#define JHP_DEFAULT_BLOCK (256u*1024u)
#define JHP_MAX_BLOCK (1024u*1024u)
struct jhp_upload {
    const opftp_fs_t* fs;
    struct opftp_transfer_job* job;
    int fd;
    void *mutex,*cond;
    unsigned char *buf;
    size_t len[JHP_SLOTS],block;
    bool started;
    unsigned head,tail,count,highwater;
    bool done,abort;
    int error;
    uint64_t written,disk_ms,disk_calls,max_disk;
};
static void jhp_writer(void* arg) {
    struct jhp_upload* p=arg;
#ifdef OPFTP_PS3
    jhp_disk_writer_priority();
#endif
    for(;;) {
        opftp_mutex_lock(p->mutex);
        while((!p->started||!p->count)&&!p->done&&!p->abort)opftp_cond_wait(p->cond,p->mutex);
        if(p->abort||job_cancelled(p->job)||(!p->count&&p->done)) {
            if(job_cancelled(p->job)&&!p->error)p->error=-ECANCELED;
            opftp_cond_broadcast(p->cond);opftp_mutex_unlock(p->mutex);return;
        }
        unsigned slot=p->head;size_t n=p->len[slot];
        opftp_mutex_unlock(p->mutex);
        int64_t t=opftp_now_ms();
        size_t off=0;int err=0;
        while(off<n) {
            ssize_t w=p->fs->write(p->fs->ctx,p->fd,p->buf+slot*p->block+off,n-off);
            if(w<=0||(size_t)w>n-off){err=w<0&&errno?-errno:-EIO;break;}
            off+=(size_t)w;
        }
        int64_t d=opftp_now_ms()-t;uint64_t dur=d>0?(uint64_t)d:0;
        opftp_mutex_lock(p->mutex);
        p->written+=off;p->disk_ms+=dur;p->disk_calls++;
        if(dur>p->max_disk)p->max_disk=dur;
        progress_store(p->job,p->written);
        if(err){p->error=err;p->abort=true;}
        p->head=(slot+1)%JHP_SLOTS;p->count--;
        opftp_cond_broadcast(p->cond);opftp_mutex_unlock(p->mutex);
        if(err){jhp_diag("WRITE_ERROR rc=%d",err);return;}
    }
}
static void jhp_pipeline_free(struct jhp_upload* p){
    if(p->cond)opftp_cond_destroy(p->cond);
    if(p->mutex)opftp_mutex_destroy(p->mutex);
    free(p->buf);
}
/* returns -ENOTSUP only before consuming a single byte, allowing safe fallback */
static int jhp_pipeline(const opftp_fs_t* fs,struct opftp_transfer_job* j,int fd,uint64_t* bytes){
    struct jhp_upload p={0};
    p.fs=fs;p.job=j;p.fd=fd;
    p.block=JHP_DEFAULT_BLOCK;
#ifdef OPFTP_PS3
    p.block=jhp_disk_block();
#endif
    if(p.block<65536||p.block>JHP_MAX_BLOCK||p.block%65536)p.block=JHP_DEFAULT_BLOCK;
#ifdef OPFTP_PS3
    p.buf=memalign(65536,JHP_SLOTS*p.block);
#else
    void* aligned=NULL;
    if(posix_memalign(&aligned,65536,JHP_SLOTS*p.block)==0)p.buf=aligned;
#endif
    p.mutex=opftp_mutex_create();
    if(p.mutex)p.cond=opftp_cond_create(p.mutex);
    if(!p.buf||!p.mutex||!p.cond){jhp_pipeline_free(&p);return -ENOTSUP;}
    void* thread=opftp_thread_create(jhp_writer,&p);
    if(!thread){jhp_pipeline_free(&p);return -ENOTSUP;}
    uint64_t rx=0,recv_ms=0,recv_calls=0,max_recv=0,retries=0,queue_ms=0,prev=0;
    int64_t began=opftp_now_ms(),last_rx=began,last_report=began;
    double peak=0;
    int rc=0;size_t fill=0;bool eof=false;
    jhp_diag("UPLOAD_BEGIN mode=PIPELINE slots=%u block=%u aligned=%u rest=%llu",JHP_SLOTS,(unsigned)p.block,65536u,(unsigned long long)j->rest);
    bool burst_done=false;
    while(!eof&&!rc){
        if(job_cancelled(j)){rc=-ECANCELED;break;}
        opftp_mutex_lock(p.mutex);
        bool full=p.count==JHP_SLOTS;
        int err=p.error;
        unsigned slot=p.tail;
        opftp_mutex_unlock(p.mutex);
        if(err){rc=err;break;}
        if(full){
            int64_t t=opftp_now_ms();usleep(1000);
            int64_t d=opftp_now_ms()-t;if(d>0)queue_ms+=(uint64_t)d;
            /* time waiting on disk is not network inactivity */
            last_rx=opftp_now_ms();
        }else{
            int64_t t=opftp_now_ms();
            ssize_t n=recv_some(j,p.buf+slot*p.block+fill,p.block-fill);
            int64_t now=opftp_now_ms(),d=now-t;
            uint64_t dur=d>0?(uint64_t)d:0;
            recv_ms+=dur;recv_calls++;if(dur>max_recv)max_recv=dur;
            if(n>0){fill+=(size_t)n;rx+=(uint64_t)n;last_rx=now;}
            else if(n==0)eof=true;
            else if(n==-EAGAIN){retries++;if(now-last_rx>=30000)rc=-ETIMEDOUT;}
            else rc=(int)n;
            if(!rc&&fill&&(fill==p.block||n<=0)){
                opftp_mutex_lock(p.mutex);
                if(p.error)rc=p.error;
                else {
                    p.len[slot]=fill;p.tail=(slot+1)%JHP_SLOTS;p.count++;
                    if(p.count>p.highwater)p.highwater=p.count;
                    opftp_cond_signal(p.cond);fill=0;
                }
                opftp_mutex_unlock(p.mutex);
            }
        }
        int64_t now=opftp_now_ms();
        /* Fill the first bounded ring before allowing disk I/O. No bytes
           discarded; short transfers and a receive pause release the writer. */
        if(!burst_done){
            opftp_mutex_lock(p.mutex);
            if(p.count==JHP_SLOTS||eof||rc||now-last_rx>=200){
                p.started=true;burst_done=true;opftp_cond_broadcast(p.cond);
            }
            opftp_mutex_unlock(p.mutex);
            if(burst_done)jhp_diag("NET_BURST rx=%llu elapsed_ms=%lld MBps=%.2f note=short_prefill_not_sustained",
                (unsigned long long)rx,(long long)(now-began),
                (double)rx/(double)(now-began>0?now-began:1)/1000.0);
        }
        if(now-last_report>=5000){
            opftp_mutex_lock(p.mutex);
            uint64_t w=p.written,dm=p.disk_ms,dc=p.disk_calls,md=p.max_disk;
            unsigned q=p.count,hw=p.highwater;
            opftp_mutex_unlock(p.mutex);
            double speed=(double)(w-prev)/(double)(now-last_report)/1000.0;
            if(speed>peak)peak=speed;
            jhp_diag("UPLOAD_SAMPLE mode=PIPELINE rx=%llu written=%llu queued_slots=%u highwater=%u interval_MBps=%.2f avg_MBps=%.2f target_MBps=30 status=%s recv_ms=%llu write_ms=%llu queue_wait_ms=%llu recv_calls=%llu write_calls=%llu retries=%llu max_recv_ms=%llu max_write_ms=%llu",
                (unsigned long long)rx,(unsigned long long)w,q,hw,speed,
                (double)w/(double)(now-began>0?now-began:1)/1000.0,speed<30?"BELOW_TARGET":"OK",
                (unsigned long long)recv_ms,(unsigned long long)dm,(unsigned long long)queue_ms,
                (unsigned long long)recv_calls,(unsigned long long)dc,(unsigned long long)retries,
                (unsigned long long)max_recv,(unsigned long long)md);
            prev=w;last_report=now;
        }
    }
    opftp_mutex_lock(p.mutex);
    if(rc)p.abort=true;
    p.started=true;p.done=true;opftp_cond_broadcast(p.cond);
    opftp_mutex_unlock(p.mutex);
    opftp_thread_join(thread);opftp_thread_destroy(thread);
    if(!rc&&p.error)rc=p.error;
    if(!rc&&job_cancelled(j))rc=-ECANCELED;
    *bytes=p.written;
    if(!rc&&rx!=*bytes)rc=-EIO;
    int close_rc=fs->close(fs->ctx,fd);
    if(!rc&&close_rc)rc=-EIO;
    int64_t elapsed=opftp_now_ms()-began;
    jhp_diag("UPLOAD_END mode=PIPELINE rc=%d close_rc=%d rx=%llu written=%llu elapsed_ms=%lld avg_MBps=%.2f sampled_peak_MBps=%.2f recv_ms=%llu write_ms=%llu queue_wait_ms=%llu recv_calls=%llu write_calls=%llu retries=%llu max_recv_ms=%llu max_write_ms=%llu highwater=%u",
        rc,close_rc,(unsigned long long)rx,(unsigned long long)*bytes,(long long)elapsed,
        (double)*bytes/(double)(elapsed>0?elapsed:1)/1000.0,peak,
        (unsigned long long)recv_ms,(unsigned long long)p.disk_ms,(unsigned long long)queue_ms,
        (unsigned long long)recv_calls,(unsigned long long)p.disk_calls,(unsigned long long)retries,
        (unsigned long long)max_recv,(unsigned long long)p.max_disk,p.highwater);
    jhp_pipeline_free(&p);
    /* -ENOTSUP from an actual transfer must never select fallback */
    return rc==-ENOTSUP?-EIO:rc;
}
