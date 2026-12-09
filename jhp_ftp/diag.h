#ifndef JHP_DIAG_H
#define JHP_DIAG_H
#include <stdint.h>
#define JHP_DIAG_PATH "/dev_hdd0/game/JHPFT0001/USRDIR/DIAGNOSTICO.txt"
#if defined(OPFTP_PS3) || defined(JHP_NATIVE_APP)
#ifdef __cplusplus
extern "C" {
#endif
int jhp_diag_start(void);
void jhp_diag_stop(void);
void jhp_diag(const char* fmt,...);
unsigned jhp_disk_block(void);
int jhp_disk_lv2(void);
int jhp_disk_write(int fd,const void* buf,uint64_t n,uint64_t* out);
int jhp_disk_start(void);
int jhp_disk_progress(void);
int jhp_disk_finished(void);
void jhp_disk_cancel(void);
void jhp_disk_join(void);
void jhp_disk_writer_priority(void);
#ifdef __cplusplus
}
#endif
#else
static inline void jhp_diag(const char* fmt,...) {(void)fmt;}
#endif
#endif
