#include "demo_net.h"
int main(void) {
    trace_socket peer=BAD_SOCKET;
    struct sockaddr_in address=demo_address();
    unsigned char *response=NULL;
    uint32_t length=0;
    io_status status;
    int result=1;
    if (net_start()!=0) return 1;
    peer=socket(AF_INET,SOCK_STREAM,0);
    if (peer==BAD_SOCKET || connect(peer,(struct sockaddr *)&address,sizeof(address))!=0) {
        fprintf(stderr,"Cannot connect to 127.0.0.1:%d\n",DEMO_PORT); goto cleanup;
    }
    if (trace_io_init(peer)!=IO_OK) goto cleanup;
    status=send_frame(peer,DEMO_REQUEST,sizeof(DEMO_REQUEST)-1,TRACE_TIMEOUT_MS);
    if (status!=IO_OK) { fprintf(stderr,"send: %s\n",io_status_string(status)); goto cleanup; }
    status=recv_frame(peer,&response,&length,TRACE_TIMEOUT_MS);
    if (status!=IO_OK) { fprintf(stderr,"recv: %s\n",io_status_string(status)); goto cleanup; }
    if (response[0]!=0) { fprintf(stderr,"Server error: %u\n",response[0]); goto cleanup; }
    if (length!=sizeof(DEMO_BODY) || memcmp(response+1,DEMO_BODY,sizeof(DEMO_BODY)-1)!=0) {
        fprintf(stderr,"Response content mismatch\n"); goto cleanup;
    }
    printf("PASS: response status=0, body=%u bytes, exact byte match\n",(unsigned)(length-1));
    fwrite(response+1,1,length-1,stdout); result=0;
cleanup:
    free(response);
    if (peer!=BAD_SOCKET) close_socket(peer);
    net_stop(); return result;
}
