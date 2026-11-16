#ifdef _WIN32
#ifndef _WIN32_WINNT
#define _WIN32_WINNT 0x0600
#endif
#else
#define _POSIX_C_SOURCE 200809L
#endif
#include "trace_io.h"
#include <stdlib.h>
#include <limits.h>
#ifdef _WIN32
#include <windows.h>
static uint64_t now_ms(void) { return GetTickCount64(); }
static int interrupted(void) { return WSAGetLastError() == WSAEINTR; }
static int would_block(void) { return WSAGetLastError() == WSAEWOULDBLOCK; }
#else
#include <sys/socket.h>
#include <sys/select.h>
#include <arpa/inet.h>
#include <fcntl.h>
#include <errno.h>
#include <time.h>
static uint64_t now_ms(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return (uint64_t)t.tv_sec*1000+t.tv_nsec/1000000; }
static int interrupted(void) { return errno == EINTR; }
static int would_block(void) { return errno == EAGAIN || errno == EWOULDBLOCK; }
#endif
io_status trace_io_init(trace_socket s) {
#ifdef _WIN32
    u_long mode = 1;
    return ioctlsocket(s, FIONBIO, &mode) == 0 ? IO_OK : IO_SYSTEM_ERROR;
#else
    int flags = fcntl(s, F_GETFL, 0);
    return flags >= 0 && fcntl(s, F_SETFL, flags | O_NONBLOCK) == 0 ? IO_OK : IO_SYSTEM_ERROR;
#endif
}
static io_status wait_ready(trace_socket s, int writing, uint64_t deadline) {
    for (;;) {
        uint64_t now = now_ms(), left;
        struct timeval tv;
        fd_set set;
        int n;
        if (now >= deadline) return IO_TIMEOUT;
        left = deadline - now;
        tv.tv_sec = (long)(left/1000); tv.tv_usec = (long)(left%1000)*1000;
        FD_ZERO(&set);
#ifndef _WIN32
        if (s < 0 || s >= FD_SETSIZE) return IO_BAD_ARGUMENT;
#endif
        FD_SET(s, &set);
#ifdef _WIN32
        n = select(0, writing ? NULL : &set, writing ? &set : NULL, NULL, &tv);
#else
        n = select(s+1, writing ? NULL : &set, writing ? &set : NULL, NULL, &tv);
#endif
        if (n > 0) return IO_OK;
        if (n == 0) continue;
        if (!interrupted()) return IO_SYSTEM_ERROR;
    }
}
static io_status transfer(trace_socket s, void *data, size_t length, int writing,
                          uint32_t timeout, uint64_t *deadline) {
    size_t done = 0;
    if ((!data && length) || !timeout) return IO_BAD_ARGUMENT;
    while (done < length) {
        int n, chunk = length-done > INT_MAX ? INT_MAX : (int)(length-done);
        io_status status = wait_ready(s, writing, *deadline);
        if (status != IO_OK) return status;
        if (writing) {
            int flags = 0;
#ifdef MSG_NOSIGNAL
            flags = MSG_NOSIGNAL;
#endif
            n = (int)send(s, (const char *)data+done, chunk, flags);
        } else n = (int)recv(s, (char *)data+done, chunk, 0);
        if (n > 0) { done += (size_t)n; *deadline = now_ms()+timeout; }
        else if (n == 0) return writing ? IO_SYSTEM_ERROR : (done ? IO_TRUNCATED : IO_EOF);
        else if (!interrupted() && !would_block()) return IO_SYSTEM_ERROR;
    }
    return IO_OK;
}
io_status send_all(trace_socket s, const void *p, size_t n, uint32_t timeout) {
    uint64_t deadline = now_ms()+timeout;
    return transfer(s, (void *)p, n, 1, timeout, &deadline);
}
io_status recv_exact(trace_socket s, void *p, size_t n, uint32_t timeout) {
    uint64_t deadline = now_ms()+timeout;
    return transfer(s, p, n, 0, timeout, &deadline);
}
io_status send_frame(trace_socket s, const void *p, uint32_t n, uint32_t timeout) {
    uint32_t header;
    uint64_t deadline = now_ms()+timeout;
    io_status status;
    if (!n || n > TRACE_MAX_FRAME) return IO_INVALID_LENGTH;
    if (!p || !timeout) return IO_BAD_ARGUMENT;
    header = htonl(n);
    status = transfer(s, &header, 4, 1, timeout, &deadline);
    return status == IO_OK ? transfer(s, (void *)p, n, 1, timeout, &deadline) : status;
}
io_status recv_frame(trace_socket s, unsigned char **p, uint32_t *n, uint32_t timeout) {
    uint32_t header, length;
    unsigned char *buffer;
    uint64_t deadline = now_ms()+timeout;
    io_status status;
    if (!p || !n) return IO_BAD_ARGUMENT;
    *p = NULL; *n = 0;
    status = transfer(s, &header, 4, 0, timeout, &deadline);
    if (status != IO_OK) return status;
    length = ntohl(header);
    if (!length || length > TRACE_MAX_FRAME) return IO_INVALID_LENGTH;
    buffer = malloc(length);
    if (!buffer) return IO_NO_MEMORY;
    status = transfer(s, buffer, length, 0, timeout, &deadline);
    if (status != IO_OK) { free(buffer); return status == IO_EOF ? IO_TRUNCATED : status; }
    *p = buffer; *n = length;
    return IO_OK;
}
const char *io_status_string(io_status status) {
    static const char *names[] = {"ok", "eof", "truncated frame", "timeout", "invalid length", "socket error", "out of memory", "bad argument"};
    return (unsigned)status < sizeof(names)/sizeof(names[0]) ? names[status] : "unknown";
}
