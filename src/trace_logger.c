#ifdef _WIN32
#ifndef _WIN32_WINNT
#define _WIN32_WINNT 0x0600
#endif
#else
#define _POSIX_C_SOURCE 200809L
#endif
#include "trace_logger.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdarg.h>
#ifdef _WIN32
#include <windows.h>
typedef CRITICAL_SECTION lg_lock;
static void lg_lock_init(lg_lock *m){ InitializeCriticalSection(m); }
static void lg_lock_get(lg_lock *m){ EnterCriticalSection(m); }
static void lg_lock_rel(lg_lock *m){ LeaveCriticalSection(m); }
static void lg_lock_free(lg_lock *m){ DeleteCriticalSection(m); }
static long long lg_now_ns(void){
    LARGE_INTEGER freq;
    QueryPerformanceFrequency(&freq);
    LARGE_INTEGER c; QueryPerformanceCounter(&c);
    return (long long)((c.QuadPart/freq.QuadPart)*1000000000LL + (long long)((long double)(c.QuadPart%freq.QuadPart)*1000000000.0L/freq.QuadPart));
}
#else
#include <pthread.h>
#include <time.h>
typedef pthread_mutex_t lg_lock;
static void lg_lock_init(lg_lock *m){ pthread_mutex_init(m,NULL); }
static void lg_lock_get(lg_lock *m){ pthread_mutex_lock(m); }
static void lg_lock_rel(lg_lock *m){ pthread_mutex_unlock(m); }
static void lg_lock_free(lg_lock *m){ pthread_mutex_destroy(m); }
static long long lg_now_ns(void){
    struct timespec t; clock_gettime(CLOCK_MONOTONIC,&t);
    return (long long)t.tv_sec*1000000000LL+t.tv_nsec;
}
#endif

struct trace_logger {
    FILE *fp;
    FILE *diag;
    lg_lock mtx;
    long long t0;
    unsigned conn_id;
    char site[64];
    unsigned seq;
    char diag_path[260];
};

trace_logger_t *trace_logger_open(const char *csv_path, unsigned conn_id, const char *site_id){
    trace_logger_t *lg;
    long long started=lg_now_ns();
    if(!csv_path || strlen(csv_path)+sizeof(".diag.log")>260) return NULL;
    lg=(trace_logger_t *)calloc(1,sizeof(*lg));
    if(!lg) return NULL;
    lg_lock_init(&lg->mtx);
    lg->fp=fopen(csv_path,"w");
    if(!lg->fp){ lg_lock_free(&lg->mtx); free(lg); return NULL; }
    if(fputs("ts_ns,conn_id,site_id,direction,size,seq\n",lg->fp)<0 || fflush(lg->fp)!=0){
        fclose(lg->fp); lg_lock_free(&lg->mtx); free(lg); return NULL;
    }
    {
        size_t n=strlen(csv_path);
        if(n>=sizeof(lg->diag_path)) n=sizeof(lg->diag_path)-1;
        memcpy(lg->diag_path,csv_path,n);
        strcpy(lg->diag_path+n,".diag.log");
    }
    lg->diag=fopen(lg->diag_path,"a");
    if(!lg->diag){ fclose(lg->fp); lg_lock_free(&lg->mtx); free(lg); return NULL; }
    lg->conn_id=conn_id;
    if(!site_id || !site_id[0]) site_id="unknown";
    strncpy(lg->site,site_id,sizeof(lg->site)-1);
    lg->seq=0;
    lg->t0=started;
    return lg;
}

void trace_logger_set_site(trace_logger_t *lg, const char *site_id){
    if(!lg || !site_id) return;
    lg_lock_get(&lg->mtx);
    strncpy(lg->site,site_id,sizeof(lg->site)-1);
    lg->site[sizeof(lg->site)-1]='\0';
    lg_lock_rel(&lg->mtx);
}

int trace_logger_record(trace_logger_t *lg, char direction, unsigned long long size){
    long long ts;
    if(!lg || !lg->fp) return -1;
    if(direction!='U' && direction!='D') return -2;
    lg_lock_get(&lg->mtx);
    ts=lg_now_ns()-lg->t0;
    if(fprintf(lg->fp,"%lld,%u,%s,%c,%llu,%u\n",ts,lg->conn_id,lg->site,direction,size,lg->seq+1)<0 || fflush(lg->fp)!=0){
        lg_lock_rel(&lg->mtx); return -3;
    }
    lg->seq++;
    lg_lock_rel(&lg->mtx);
    return 0;
}

void trace_logger_close(trace_logger_t *lg){
    if(!lg) return;
    lg_lock_get(&lg->mtx);
    if(lg->fp){ fflush(lg->fp); fclose(lg->fp); lg->fp=NULL; }
    if(lg->diag){ fflush(lg->diag); fclose(lg->diag); lg->diag=NULL; }
    lg_lock_rel(&lg->mtx);
    lg_lock_free(&lg->mtx);
    free(lg);
}

void trace_logger_diag(trace_logger_t *lg, const char *fmt, ...){
    va_list ap;
    if(!lg || !fmt) return;
    lg_lock_get(&lg->mtx);
    if(lg->diag){
        long long ts=lg_now_ns()-lg->t0;
        fprintf(lg->diag,"[t+%lldns conn=%u seq=%u] ",ts,lg->conn_id,lg->seq);
        va_start(ap,fmt);
        vfprintf(lg->diag,fmt,ap);
        va_end(ap);
        fputc('\n',lg->diag);
        fflush(lg->diag);
    }
    lg_lock_rel(&lg->mtx);
}
