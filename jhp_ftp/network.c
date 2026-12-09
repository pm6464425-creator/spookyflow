#include <stdio.h>
#include <string.h>
#include <net/net.h>
#include <net/netctl.h>
#define JHP_NATIVE_APP 1
#include "diag.h"
static int net_ready=0,ctl_ready=0;
int jhp_net_start(void) {
    int rc=netInitialize();
    if(rc!=0) return rc;
    net_ready=1;
    rc=netCtlInit();
    if(rc!=0){netDeinitialize();net_ready=0;return rc;}
    ctl_ready=1;
    union net_ctl_info info;
    int r=netCtlGetInfo(NET_CTL_INFO_DEVICE,&info); jhp_diag("NET_DEVICE rc=%d type=%u",r,r?999u:info.device);
    r=netCtlGetInfo(NET_CTL_INFO_LINK_TYPE,&info); jhp_diag("NET_LINK_TYPE rc=%d type=%u (6=1000_FULL,4=100_FULL)",r,r?999u:info.link_type);
    r=netCtlGetInfo(NET_CTL_INFO_MTU,&info); jhp_diag("NET_MTU rc=%d mtu=%u",r,r?0u:info.mtu);
    return 0;
}
int jhp_get_ip(char* out,size_t cap) {
    union net_ctl_info info;
    memset(&info,0,sizeof(info));
    if(!out||cap<16) return -1;
    out[0]=0;
    int rc=netCtlGetInfo(NET_CTL_INFO_IP_ADDRESS,&info);
    if(rc!=0||!info.ip_address[0]||!strcmp(info.ip_address,"0.0.0.0")) return -1;
    snprintf(out,cap,"%s",info.ip_address);
    return 0;
}
void jhp_net_stop(void) {
    if(ctl_ready)netCtlTerm();
    if(net_ready)netDeinitialize();
    net_ready=ctl_ready=0;
}
