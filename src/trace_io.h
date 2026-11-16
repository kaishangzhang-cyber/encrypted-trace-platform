#ifndef TRACE_IO_H
#define TRACE_IO_H
#include <stdint.h>
#include <stddef.h>
#ifdef _WIN32
#include <winsock2.h>
typedef SOCKET trace_socket;
#else
typedef int trace_socket;
#endif
#define TRACE_MAX_FRAME 1048576u
#define TRACE_TIMEOUT_MS 30000u
typedef enum { IO_OK, IO_EOF, IO_TRUNCATED, IO_TIMEOUT, IO_INVALID_LENGTH,
               IO_SYSTEM_ERROR, IO_NO_MEMORY, IO_BAD_ARGUMENT } io_status;
/* Call once after connect/accept. Socket must remain nonblocking afterwards.
 * Caller owns socket and Winsock startup/cleanup; no concurrent frame writers.
 * Close the connection after any frame error (except local bad arguments).
 * timeout_ms is an inactivity timeout, reset only by actual byte progress.
 */
io_status trace_io_init(trace_socket socket);
io_status send_all(trace_socket socket, const void *data, size_t length, uint32_t timeout_ms);
io_status recv_exact(trace_socket socket, void *data, size_t length, uint32_t timeout_ms);
io_status send_frame(trace_socket socket, const void *data, uint32_t length, uint32_t timeout_ms);
/* On success caller must free(*data). On failure outputs are NULL and 0.
 * IO_EOF means EOF before any prefix byte; EOF within a frame is TRUNCATED.
 */
io_status recv_frame(trace_socket socket, unsigned char **data, uint32_t *length, uint32_t timeout_ms);
const char *io_status_string(io_status status);
#endif
