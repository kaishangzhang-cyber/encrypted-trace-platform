/* TraceLogger (member B): per-frame application-layer metadata to CSV.
 * CSV columns: ts_ns,conn_id,site_id,direction,size,seq  (project table 3)
 * Only call trace_logger_record after send_frame/recv_frame returns IO_OK.
 * Framing/truncation/timeouts go to the .diag.log side file, never to CSV.
 * Portable: Windows (QPC + CRITICAL_SECTION) / POSIX (clock_gettime + pthread). */
#ifndef TRACE_LOGGER_H
#define TRACE_LOGGER_H
#include <stddef.h>
typedef struct trace_logger trace_logger_t;
/* Open (create/overwrite) csv_path and write the header. t0 is frozen now,
 * i.e. the local connection-establish moment (server=accept, client=connect).
 * site_id may be NULL/"unknown" and bound later on the server side. */
trace_logger_t *trace_logger_open(const char *csv_path, unsigned conn_id, const char *site_id);
/* Server: bind the site label after the first valid request is parsed. */
void trace_logger_set_site(trace_logger_t *lg, const char *site_id);
/* Record one complete frame. direction is client-relative: 'U'=request, 'D'=response.
 * size = payload length L (4-byte prefix excluded; response includes status byte).
 * Thread-safe; returns 0 on success. */
int trace_logger_record(trace_logger_t *lg, char direction, unsigned long long size);
/* Flush buffered rows and close. Safe on NULL. */
void trace_logger_close(trace_logger_t *lg);
/* Diagnostics: truncated frames, timeouts, IO failures. printf-style, thread-safe. */
void trace_logger_diag(trace_logger_t *lg, const char *fmt, ...);
#endif
