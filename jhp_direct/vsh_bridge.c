/* VSH imports match OpenPS3FTP v4.3a's resident allocator and stdc ABI.
 * Do not mix a native allocation with newlib's private heap. */
#include <stdint.h>
#include <stddef.h>
#include <stdarg.h>
#include <stdlib.h>
#include <stdio.h>
#include <errno.h>
#include <string.h>
#include <reent.h>
#include "vsh_bridge.h"
extern void *allocator_759E0635(size_t);
extern void allocator_77A602DD(void *);
extern void *allocator_A72A7595(size_t,size_t);
extern void *allocator_F7A14A22(void *,size_t);
extern void *allocator_6137D196(size_t,size_t);
extern int stdc_99A72146(char *,size_t,const char *,va_list);
void *jhp_native_malloc(size_t n){return allocator_759E0635(n?n:1);}
void jhp_native_free(void *p){if(p)allocator_77A602DD(p);}
void *_malloc_r(struct _reent *r,size_t n){
    void *p=jhp_native_malloc(n);if(!p&&r)r->_errno=ENOMEM;return p;
}
void _free_r(struct _reent *r,void *p){(void)r;jhp_native_free(p);}
void *_calloc_r(struct _reent *r,size_t n,size_t z){
    if(z&&n>SIZE_MAX/z){if(r)r->_errno=ENOMEM;return NULL;}
    void *p=(!n||!z)?allocator_A72A7595(1,1):allocator_A72A7595(n,z);
    if(!p&&r)r->_errno=ENOMEM;return p;
}
void *_realloc_r(struct _reent *r,void *p,size_t n){
    if(!p)return _malloc_r(r,n);
    if(!n){jhp_native_free(p);return NULL;}
    void *q=allocator_F7A14A22(p,n);if(!q&&r)r->_errno=ENOMEM;return q;
}
void *_memalign_r(struct _reent *r,size_t a,size_t n){
    if(a<sizeof(void*)||(a&(a-1))){if(r)r->_errno=EINVAL;return NULL;}
    void *p=allocator_6137D196(a,n?n:1);
    if(!p&&r)r->_errno=ENOMEM;return p;
}
void *malloc(size_t n){return _malloc_r(NULL,n);}
void free(void *p){jhp_native_free(p);}
void *calloc(size_t n,size_t z){return _calloc_r(NULL,n,z);}
void *realloc(void *p,size_t n){return _realloc_r(NULL,p,n);}
void *memalign(size_t a,size_t n){return _memalign_r(NULL,a,n);}
char *strdup(const char *s){
    size_t n=strlen(s)+1;char *p=malloc(n);if(p)memcpy(p,s,n);return p;
}
int vsnprintf(char *s,size_t n,const char *f,va_list a){
    int rc=stdc_99A72146(s,n,f,a);
    if(n&&s)s[n-1]=0;return rc;
}
int snprintf(char *s,size_t n,const char *f,...){
    va_list a;va_start(a,f);int rc=vsnprintf(s,n,f,a);va_end(a);return rc;
}
