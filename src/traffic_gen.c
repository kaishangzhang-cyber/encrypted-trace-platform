#ifndef _WIN32
#define _POSIX_C_SOURCE 200809L
#endif
#include "site_repo.h"
#include "trace_logger.h"
#include <errno.h>
#ifndef _WIN32
#include <time.h>
#endif
/* Specified LCG rather than platform-dependent rand(). Seed zero is valid. */
static uint32_t random_next(uint32_t *state) { *state=*state*1664525u+1013904223u; return *state; }
static int number(const char *s,uint32_t *out) {
    unsigned long long n; char *end;
    if(!s[0] || strspn(s,"0123456789")!=strlen(s)) return -1;
    errno=0; n=strtoull(s,&end,10);
    if(errno || *end || n>UINT32_MAX) return -1;
    *out=(uint32_t)n; return 0;
}
static void wait_ms(unsigned ms) {
#ifdef _WIN32
    Sleep(ms);
#else
    struct timespec t={(time_t)(ms/1000),(long)(ms%1000)*1000000};
    while(nanosleep(&t,&t)!=0 && errno==EINTR) {}
#endif
}
int main(int argc,char **argv) {
    trace_socket peer=BAD_SOCKET; struct sockaddr_in addr=demo_address();
    trace_logger_t *logger=NULL;
    unsigned selected[256],count=0,i,j; uint32_t seed=1,state;
    const char *output="traffic_trace.csv";
    int result=1;
    if(argc<2 || argc>4 || (argc>=3 && number(argv[2],&seed)!=0)) {
        fprintf(stderr,"Usage: traffic_gen site_01 [seed_uint32] [trace.csv]\n"); return 1;
    }
    if(argc==4) output=argv[3];
    if(load_sites()!=0) { fprintf(stderr,"Invalid manifest\n"); return 1; }
    for(i=0;i<page_count;i++) if(strcmp(pages[i].site,argv[1])==0) selected[count++]=i;
    if(!count) { fprintf(stderr,"Unknown site\n"); return 1; }
    for(i=0;i<count;i++) for(j=i+1;j<count;j++) if(pages[selected[j]].page<pages[selected[i]].page) { unsigned t=selected[i]; selected[i]=selected[j]; selected[j]=t; }
    if(net_start()!=0) return 1;
    peer=socket(AF_INET,SOCK_STREAM,0);
    if(peer==BAD_SOCKET || connect(peer,(struct sockaddr *)&addr,sizeof(addr))!=0) { fprintf(stderr,"Connect failed\n"); goto done; }
    logger=trace_logger_open(output,1,argv[1]);
    if(!logger || trace_io_init(peer)!=IO_OK) goto done;
    state=seed;
    printf("BROWSE site=%s seed=%u pages=%u\n",argv[1],(unsigned)seed,count);
    for(i=0;i<count;i++) {
        const site_page *p=&pages[selected[i]];
        char request[32]; unsigned char *response=NULL,*expected; uint32_t n=0;
        unsigned expected_length; unsigned char code;
        io_status status;
        int request_length=snprintf(request,sizeof(request),"GET %s %u",p->site,p->page);
        status=send_frame(peer,request,(uint32_t)request_length,TRACE_TIMEOUT_MS);
        if(status!=IO_OK) { trace_logger_diag(logger,"send: %s",io_status_string(status)); goto done; }
        if(trace_logger_record(logger,'U',(unsigned)request_length)!=0) goto done;
        status=recv_frame(peer,&response,&n,TRACE_TIMEOUT_MS);
        if(status!=IO_OK) { trace_logger_diag(logger,"recv: %s",io_status_string(status)); goto done; }
        if(trace_logger_record(logger,'D',n)!=0) { free(response); goto done; }
        expected=page_response(p,&expected_length,&code);
        if(!expected || n!=expected_length || memcmp(response,expected,n)!=0) {
            fprintf(stderr,"Page %u response mismatch or error\n",p->page); free(response); free(expected); goto done;
        }
        free(response); free(expected);
        printf("PAGE %u body_bytes=%u verified\n",p->page,p->bytes);
        if(i+1<count) {
            unsigned delay=p->delay_min+random_next(&state)%(p->delay_max-p->delay_min+1);
            printf("WAIT %u ms\n",delay); fflush(stdout); wait_ms(delay);
        }
    }
    printf("PASS: %u pages, %u trace rows, output=%s\n",count,count*2,output);
    result=0;
done:
    if(result) { fprintf(stderr,"Browse failed\n"); trace_logger_diag(logger,"browse failed"); }
    trace_logger_close(logger);
    if(peer!=BAD_SOCKET) close_socket(peer);
    net_stop(); return result;
}
