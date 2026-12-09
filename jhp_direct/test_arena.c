#include "arena.h"
#include <assert.h>
#include <stdio.h>
int main(void){
 size_t used=0,old=99;
 assert(!arena_move(1024,&used,512,&old)&&used==512&&old==0);
 assert(!arena_move(1024,&used,512,&old)&&used==1024&&old==512);
 assert(arena_move(1024,&used,1,&old)&&used==1024);
 assert(arena_move(1024,&used,PTRDIFF_MIN,&old)&&used==1024);
 assert(!arena_move(1024,&used,-1024,&old)&&!used&&old==1024);
 assert(arena_move(1024,&used,-1,&old)&&!used);
 assert(!arena_move(1024,&used,0,&old)&&!used&&old==0);
 puts("PASS bounded private arena: grow, shrink, exhaustion, overflow and zero");
}
