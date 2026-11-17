/* D1 fixed-content demo; sequential connections, loopback only. */
#include "demo_net.h"
#include "trace_logger.h"
#include "site_repo.h"
int main(int argc, char **argv) {
    trace_socket listener=BAD_SOCKET, peer=BAD_SOCKET;
    struct sockaddr_in address=demo_address();
    trace_logger_t *logger=NULL;
    unsigned conn_id=0;
    int result=1, once=argc==2 && strcmp(argv[1],"--once")==0;
    if (argc>2 || (argc==2 && !once)) { fprintf(stderr,"Usage: trace_server [--once]\n"); return 1; }
    if(load_sites()!=0) { fprintf(stderr,"Invalid or missing site_repo/manifest.csv\n"); return 1; }
    { unsigned i; for(i=0;i<page_count;i++) printf("SITE %s page=%u bytes=%u\n",pages[i].site,pages[i].page,pages[i].bytes); }
    if (net_start()!=0) return 1;
    listener=socket(AF_INET,SOCK_STREAM,0);
    if (listener==BAD_SOCKET || bind(listener,(struct sockaddr *)&address,sizeof(address))!=0 || listen(listener,4)!=0) {
        fprintf(stderr,"Cannot listen on 127.0.0.1:%d\n",DEMO_PORT); goto cleanup;
    }
    printf("READY 127.0.0.1:%d (manifest-backed pages)\n",DEMO_PORT); fflush(stdout);
    do {
        peer=accept(listener,NULL,NULL);
        if (peer==BAD_SOCKET) { fprintf(stderr,"accept failed\n"); goto cleanup; }
        char bound_site[8]="";
        logger=trace_logger_open("server_trace.csv",++conn_id,"unknown");
        if (!logger) goto cleanup;
        if (trace_io_init(peer)!=IO_OK) goto cleanup;
        for (;;) {
            unsigned char *request=NULL;
            uint32_t length=0;
            io_status status=recv_frame(peer,&request,&length,TRACE_TIMEOUT_MS);
            static const char *errors[]={"","BAD_REQUEST","SITE_NOT_FOUND","PAGE_NOT_FOUND","SITE_MISMATCH","PAGE_TOO_LARGE","INTERNAL_ERROR"};
            unsigned char *allocated=NULL, error_response[32], code=0;
            const unsigned char *response;
            unsigned response_length=0, page=0, i;
            char site[8];
            const site_page *found=NULL;
            int exists=0;
            if(status==IO_EOF) break;
            if(status!=IO_OK) { trace_logger_diag(logger,"recv: %s",io_status_string(status)); break; }
            if(parse_request(request,length,site,&page)!=0) code=1;
            else {
                for(i=0;i<page_count;i++) if(strcmp(pages[i].site,site)==0) { exists=1; if(pages[i].page==page) found=&pages[i]; }
                if(!exists) code=2;
                else if(bound_site[0] && strcmp(bound_site,site)!=0) code=4;
                else {
                    if(!bound_site[0]) { strcpy(bound_site,site); trace_logger_set_site(logger,site); }
                    if(!found) code=3;
                }
            }
            /* Record receipt before opening/reading the page file. */
            printf("Received complete request: %u bytes\n",(unsigned)length);
            if (trace_logger_record(logger,'U',length)!=0) { free(request); goto cleanup; }
            free(request);
            if(!code) allocated=page_response(found,&response_length,&code);
            if(code) { error_response[0]=code; memcpy(error_response+1,errors[code],strlen(errors[code])); response_length=(unsigned)strlen(errors[code])+1; response=error_response; }
            else response=allocated;
            status=send_frame(peer,response,response_length,TRACE_TIMEOUT_MS);
            free(allocated);
            if (status!=IO_OK) { trace_logger_diag(logger,"send: %s",io_status_string(status)); fprintf(stderr,"send: %s\n",io_status_string(status)); break; }
            if (trace_logger_record(logger,'D',response_length)!=0) goto cleanup;
            printf("Sent complete response: %u bytes\n",(unsigned)response_length); fflush(stdout);
        }
        trace_logger_close(logger); logger=NULL;
        close_socket(peer); peer=BAD_SOCKET;
    } while (!once);
    result=0;
cleanup:
    trace_logger_close(logger);
    if (peer!=BAD_SOCKET) close_socket(peer);
    if (listener!=BAD_SOCKET) close_socket(listener);
    net_stop(); return result;
}
