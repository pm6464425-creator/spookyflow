#ifndef JHP_ARENA_H
#define JHP_ARENA_H
#include <stddef.h>
#include <stdint.h>
/* Called under the C allocator's lock. Never wraps on PTRDIFF_MIN. */
static inline int arena_move(size_t capacity,size_t *used,ptrdiff_t delta,size_t *old){
    if(*used>capacity)return -1;
    size_t n=*used;
    if(delta>=0){if((size_t)delta>capacity-n)return -1;n+=(size_t)delta;}
    else {size_t dec=(size_t)(-(delta+1))+1;if(dec>n)return -1;n-=dec;}
    *old=*used;*used=n;return 0;
}
#endif
