#include "boot_config.h"
#include <assert.h>
#include <stdio.h>
int main(void){
    char out[JHP_CONFIG_CAP];size_t n=0;
    const char* original="/dev_hdd0/plugins/webman.sprx\r\n\n/dev_hdd0/plugins/other.sprx";
    assert(!boot_transform(original,strlen(original),1,out,sizeof(out),&n));
    assert(!memcmp(out,original,strlen(original)));
    assert(boot_count_own(out,n)==1);
    char again[JHP_CONFIG_CAP];size_t m=0;
    assert(!boot_transform(out,n,1,again,sizeof(again),&m)&&m==n&&!memcmp(again,out,n));
    assert(!boot_transform(out,n,0,again,sizeof(again),&m));
    assert(m==strlen(original)+1&&!memcmp(again,original,strlen(original)));
    const char* dup=JHP_PATH "\r\n" JHP_PATH "\n/other.sprx\n";
    assert(!boot_transform(dup,strlen(dup),0,again,sizeof(again),&m));
    assert(m==strlen("/other.sprx\n")&&!memcmp(again,"/other.sprx\n",m));
    const char* full="/a\n/b\n/c\n/d\n/e\n/f\n";
    assert(boot_transform(full,strlen(full),1,out,sizeof(out),&n)==-2);
    assert(boot_transform("a\0b",3,1,out,sizeof(out),&n)==-1);
    assert(!boot_transform("",0,1,out,sizeof(out),&n)&&boot_count_own(out,n)==1);
    assert(boot_transform(original,strlen(original),1,out,4,&n)<0);
    puts("PASS boot configuration preservation, capacity, duplicate, disable, malformed and size tests");
}
