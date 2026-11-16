/* D1 fixed-content demo; sequential connections, loopback only. */
#include "demo_net.h"
int main(int argc, char **argv) {
    trace_socket listener=BAD_SOCKET, peer=BAD_SOCKET;
    struct sockaddr_in address=demo_address();
    int result=1, once=argc==2 && strcmp(argv[1],"--once")==0;
    if (argc>2 || (argc==2 && !once)) { fprintf(stderr,"Usage: trace_server [--once]\n"); return 1; }
    if (net_start()!=0) return 1;
    listener=socket(AF_INET,SOCK_STREAM,0);
    if (listener==BAD_SOCKET || bind(listener,(struct sockaddr *)&address,sizeof(address))!=0 || listen(listener,4)!=0) {
        fprintf(stderr,"Cannot listen on 127.0.0.1:%d\n",DEMO_PORT); goto cleanup;
    }
    printf("READY 127.0.0.1:%d (fixed site_01 page 0)\n",DEMO_PORT); fflush(stdout);
    do {
        peer=accept(listener,NULL,NULL);
        if (peer==BAD_SOCKET) { fprintf(stderr,"accept failed\n"); goto cleanup; }
        if (trace_io_init(peer)!=IO_OK) goto cleanup;
        for (;;) {
            unsigned char *request=NULL;
            uint32_t length=0;
            io_status status=recv_frame(peer,&request,&length,TRACE_TIMEOUT_MS);
            const unsigned char ok[]="\x00" DEMO_BODY;
            const unsigned char bad[]="\x01" "BAD_REQUEST";
            const unsigned char *response;
            uint32_t response_length;
            if (status==IO_EOF) { puts("Peer closed at frame boundary"); break; }
            if (status!=IO_OK) { fprintf(stderr,"recv: %s\n",io_status_string(status)); break; }
            if (length==sizeof(DEMO_REQUEST)-1 && memcmp(request,DEMO_REQUEST,length)==0) {
                response=ok; response_length=sizeof(ok)-1;
            } else { response=bad; response_length=sizeof(bad)-1; }
            printf("Received complete request: %u bytes\n",(unsigned)length);
            free(request);
            status=send_frame(peer,response,response_length,TRACE_TIMEOUT_MS);
            if (status!=IO_OK) { fprintf(stderr,"send: %s\n",io_status_string(status)); break; }
            printf("Sent complete response: %u bytes\n",(unsigned)response_length); fflush(stdout);
        }
        close_socket(peer); peer=BAD_SOCKET;
    } while (!once);
    result=0;
cleanup:
    if (peer!=BAD_SOCKET) close_socket(peer);
    if (listener!=BAD_SOCKET) close_socket(listener);
    net_stop(); return result;
}
