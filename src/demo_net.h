#ifndef DEMO_NET_H
#define DEMO_NET_H
#include "trace_io.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#ifdef _WIN32
#define close_socket closesocket
#define BAD_SOCKET INVALID_SOCKET
static int net_start(void) { WSADATA w; return WSAStartup(MAKEWORD(2,2), &w); }
#define net_stop WSACleanup
#else
#include <unistd.h>
#include <arpa/inet.h>
#define close_socket close
#define BAD_SOCKET (-1)
static int net_start(void) { return 0; }
static void net_stop(void) {}
#endif
#define DEMO_PORT 19090
#define DEMO_REQUEST "GET site_01 0"
#define DEMO_BODY "Hello from site_01 page_0!\n"
static struct sockaddr_in demo_address(void) {
    struct sockaddr_in a;
    memset(&a,0,sizeof(a)); a.sin_family=AF_INET;
    a.sin_port=htons(DEMO_PORT); a.sin_addr.s_addr=htonl(INADDR_LOOPBACK);
    return a;
}
#endif
