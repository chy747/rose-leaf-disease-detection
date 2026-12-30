#ifndef ROSE_UTIL_H
#define ROSE_UTIL_H

#include <stddef.h>
#include <stdint.h>
#include <stdio.h>

#include "rose_types.h"

#ifdef __cplusplus
extern "C" {
#endif

/* Cross-platform monotonic clock in milliseconds.
 *   Linux/POSIX : clock_gettime(CLOCK_MONOTONIC)
 *   Windows      : QueryPerformanceCounter / QueryPerformanceFrequency
 */
double rose_monotonic_ms(void);

/* Create an anonymous temporary file opened for binary read/write ("w+b").
 *   Linux/POSIX : mkstemp in $TMPDIR or /tmp, unlinked immediately.
 *   Windows      : _open(..., _O_TEMPORARY) in %TEMP% (or current dir fallback);
 *                  never uses the drive root, unlike MinGW tmpfile() which
 *                  creates C:\\tqNN and fails for non-administrator users.
 * The file is removed automatically when the stream is closed.
 * Returns NULL on failure (e.g. no writable temp directory).
 */
FILE *rose_tmpfile(void);

/* Read an entire file into a malloc'ed buffer.  Returns ROSE_OK / ROSE_ERR_IO / ROSE_ERR_OUT_OF_MEMORY. */
RoseStatus rose_read_file(const char *path, uint8_t **out_data, size_t *out_size);

/* Write a UTF-8 JSON string literal (with quotes and escapes) to a FILE. */
void rose_json_write_string(FILE *out, const char *s);

/* Minimal growable string buffer (for building JSON in memory). */
typedef struct {
    char *data;
    size_t len;
    size_t cap;
} RoseStrBuf;

void rsb_init(RoseStrBuf *sb);
int rsb_reserve(RoseStrBuf *sb, size_t extra);
int rsb_append_str(RoseStrBuf *sb, const char *s);
int rsb_append_char(RoseStrBuf *sb, char c);
int rsb_appendf(RoseStrBuf *sb, const char *fmt, ...);
void rsb_free(RoseStrBuf *sb);

/* Derive display id (R00000 / A00000_1) from sample_id/split without any path or manifest.
 * n_orig = number of non-TRAIN_AUG rows in the bank; aug_factor = 1 + (#aug rows / n_orig).
 * Falls back to R%05u / A%05u_0 when derivation is not possible.
 */
void rose_format_display_id(uint32_t sample_id, uint8_t split_id, uint32_t n_orig, uint32_t aug_factor,
                              char *buf, size_t buf_size);

/* CSV line splitter tolerant of \r\n; returns number of fields, fills fields[].
 * Modifies line in place.  fields must hold at least expected max fields.
 */
int rose_split_csv_line(char *line, char **fields, int max_fields);

#endif /* ROSE_UTIL_H */
