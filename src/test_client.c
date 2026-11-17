#include "demo_net.h"
#include "trace_logger.h"
int main(void) {
    trace_socket peer=BAD_SOCKET;
    struct sockaddr_in address=demo_address();
    unsigned char *response=NULL;
    uint32_t length=0;
    io_status status;
    int result=1;
    trace_logger_t *logger=NULL;
    if (net_start()!=0) return 1;
    peer=socket(AF_INET,SOCK_STREAM,0);
    if (peer==BAD_SOCKET || connect(peer,(struct sockaddr *)&address,sizeof(address))!=0) {
        fprintf(stderr,"Cannot connect to 127.0.0.1:%d\n",DEMO_PORT); goto cleanup;
    }
    logger=trace_logger_open("client_trace.csv",1,"site_01");
    if (!logger) goto cleanup;
    if (trace_io_init(peer)!=IO_OK) goto cleanup;
    status=send_frame(peer,DEMO_REQUEST,sizeof(DEMO_REQUEST)-1,TRACE_TIMEOUT_MS);
    if (status!=IO_OK) { fprintf(stderr,"send: %s\n",io_status_string(status)); goto cleanup; }
    if (trace_logger_record(logger,'U',sizeof(DEMO_REQUEST)-1)!=0) goto cleanup;
    status=recv_frame(peer,&response,&length,TRACE_TIMEOUT_MS);
    if (status!=IO_OK) { fprintf(stderr,"recv: %s\n",io_status_string(status)); goto cleanup; }
    if (trace_logger_record(logger,'D',length)!=0) goto cleanup;
    if (response[0]!=0) { fprintf(stderr,"Server error: %u\n",response[0]); goto cleanup; }
    FILE *expected=fopen("site_repo/site_01/page_000.html","rb");
    unsigned char body[2048];
    if (!expected) goto cleanup;
    size_t got=fread(body,1,sizeof(body),expected);
    int extra=fgetc(expected); fclose(expected);
    if (got!=sizeof(body) || extra!=EOF || length!=sizeof(body)+1 || memcmp(response+1,body,sizeof(body))!=0) {
        fprintf(stderr,"Response content mismatch\n"); goto cleanup;
    }
    printf("PASS: response status=0, body=%u bytes, exact byte match\n",(unsigned)(length-1));
    result=0;
cleanup:
    if(result) trace_logger_diag(logger,"client failed");
    trace_logger_close(logger);
    free(response);
    if (peer!=BAD_SOCKET) close_socket(peer);
    net_stop(); return result;
}
