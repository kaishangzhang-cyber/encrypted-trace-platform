/* Local manifest is trusted configuration; request input never becomes a path. */
#ifndef SITE_REPO_H
#define SITE_REPO_H
#include "demo_net.h"
typedef struct { char site[8], path[128]; unsigned page, bytes, delay_min, delay_max; } site_page;
static site_page pages[256];
static unsigned page_count;
static int load_sites(void) {
    FILE *f=fopen("site_repo/manifest.csv","r");
    char line[512], name[64];
    unsigned low,high,i;
    if(!f) return -1;
    if(!fgets(line,sizeof(line),f)) { fclose(f); return -1; }
    while(fgets(line,sizeof(line),f)) {
        site_page p; int used=0;
        if(page_count==256 || sscanf(line,"%7[^,],%63[^,],%u,%127[^,],%u,%u,%u%n",p.site,name,&p.page,p.path,&p.bytes,&low,&high,&used)!=7
           || strspn(line+used,"\r\n")!=strlen(line+used)
           || strlen(p.site)!=7 || strncmp(p.site,"site_0",6)!=0 || p.site[6]<'1' || p.site[6]>'5'
           || p.page>65535 || p.bytes>=TRACE_MAX_FRAME || low>high || high>=30000
           || strstr(p.path,"..") || strchr(p.path,':') || strchr(p.path,'\\') || p.path[0]=='/'
           || strncmp(p.path,p.site,7)!=0 || p.path[7]!='/') { fclose(f); return -1; }
        for(i=0;i<page_count;i++) if(strcmp(pages[i].site,p.site)==0 && pages[i].page==p.page) { fclose(f); return -1; }
        p.delay_min=low; p.delay_max=high;
        pages[page_count++]=p;
    }
    if(ferror(f)) { fclose(f); return -1; }
    fclose(f);
    return page_count ? 0 : -1;
}
/* Parse exact ASCII grammar, including no embedded NUL or leading zero. */
static inline int parse_request(const unsigned char *p,unsigned n,char site[8],unsigned *page) {
    unsigned i,value=0;
    if(n<13 || n>17 || memcmp(p,"GET ",4)!=0 || memcmp(p+4,"site_",5)!=0 || p[9]<'0' || p[9]>'9' || p[10]<'0' || p[10]>'9' || p[11]!=' ') return -1;
    if(n>13 && p[12]=='0') return -1;
    for(i=12;i<n;i++) { if(p[i]<'0'||p[i]>'9') return -1; value=value*10+(unsigned)(p[i]-'0'); }
    if(value>65535) return -1;
    memcpy(site,p+4,7); site[7]=0; *page=value; return 0;
}
static inline unsigned char *page_response(const site_page *p,unsigned *length,unsigned char *code) {
    char path[160]; FILE *f; unsigned char *data; long size;
    *code=6;
    snprintf(path,sizeof(path),"site_repo/%s",p->path);
    f=fopen(path,"rb"); if(!f) return NULL;
    if(fseek(f,0,SEEK_END)!=0 || (size=ftell(f))<0) { fclose(f); return NULL; }
    if((unsigned long)size>=TRACE_MAX_FRAME) { *code=5; fclose(f); return NULL; }
    if((unsigned long)size!=p->bytes || fseek(f,0,SEEK_SET)!=0) { fclose(f); return NULL; }
    data=malloc((size_t)size+1); if(!data) { fclose(f); return NULL; }
    data[0]=0;
    if(fread(data+1,1,(size_t)size,f)!=(size_t)size || ferror(f)) { free(data); fclose(f); return NULL; }
    fclose(f); *length=(unsigned)size+1; *code=0; return data;
}
#endif
