#if !defined(_WIN32)
#ifndef _POSIX_C_SOURCE
#define _POSIX_C_SOURCE 200809L
#endif
#endif

#include "rose_util.h"

#include <ctype.h>
#include <stdarg.h>
#include <stdlib.h>
#include <string.h>

#if !defined(_WIN32)
#include <time.h>
#include <unistd.h>
#else
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#include <fcntl.h>
#include <io.h>
#include <process.h>
#include <sys/stat.h>
#include <windows.h>
#endif

double rose_monotonic_ms(void) {
#if defined(_WIN32)
    static LARGE_INTEGER freq;
    static int freq_ready = 0;
    LARGE_INTEGER counter;
    if (!freq_ready) {
        QueryPerformanceFrequency(&freq);
        freq_ready = 1;
    }
    QueryPerformanceCounter(&counter);
    return (double)counter.QuadPart * 1000.0 / (double)freq.QuadPart;
#else
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return (double)ts.tv_sec * 1000.0 + (double)ts.tv_nsec / 1e6;
#endif
}

FILE *rose_tmpfile(void) {
#if defined(_WIN32)
    char dir[MAX_PATH + 1];
    DWORD dlen;
    unsigned attempt;
    static unsigned counter = 0;
    int pid = _getpid();

    dir[0] = '\0';
    dlen = GetTempPathA((DWORD)sizeof(dir), dir);
    if (dlen == 0 || dlen >= (DWORD)sizeof(dir)) {
        dir[0] = '.';
        dir[1] = '\\';
        dir[2] = '\0';
        dlen = 2;
    } else if (dir[dlen - 1] != '\\' && dir[dlen - 1] != '/') {
        if (dlen + 1 < (DWORD)sizeof(dir)) {
            dir[dlen] = '\\';
            dir[dlen + 1] = '\0';
        }
    }
    for (attempt = 0; attempt < 128u; ++attempt) {
        char path[MAX_PATH + 96];
        int fd;
        FILE *fp;
        counter += 1u;
        (void)snprintf(path, sizeof(path), "%srosetmp_%d_%lu_%u.tmp",
                        dir, pid, (unsigned long)GetTickCount(), counter);
        fd = _open(path,
                   _O_RDWR | _O_CREAT | _O_EXCL | _O_BINARY | _O_TEMPORARY,
                   _S_IREAD | _S_IWRITE);
        if (fd < 0) {
            continue;
        }
        fp = _fdopen(fd, "w+b");
        if (fp != NULL) {
            return fp;
        }
        _close(fd);
        return NULL;
    }
    return NULL;
#else
    const char *dir = getenv("TMPDIR");
    char tmpl[512];
    int fd;
    FILE *fp;

    if (dir == NULL || dir[0] == '\0') {
        dir = "/tmp";
    }
    if (snprintf(tmpl, sizeof(tmpl), "%s/rose_tmp_XXXXXX", dir) < 0) {
        return NULL;
    }
    fd = mkstemp(tmpl);
    if (fd < 0) {
        return NULL;
    }
    fp = fdopen(fd, "w+b");
    if (fp == NULL) {
        close(fd);
        (void)unlink(tmpl);
        return NULL;
    }
    /* Unlink immediately: the open descriptor keeps the data alive until fclose. */
    (void)unlink(tmpl);
    return fp;
#endif
}

RoseStatus rose_read_file(const char *path, uint8_t **out_data, size_t *out_size) {
    FILE *f;
    long sz;
    uint8_t *buf;
    size_t got;

    if (path == NULL || out_data == NULL || out_size == NULL) {
        return ROSE_ERR_INVALID_ARG;
    }
    *out_data = NULL;
    *out_size = 0;
    f = fopen(path, "rb");
    if (f == NULL) {
        return ROSE_ERR_IO;
    }
    if (fseek(f, 0, SEEK_END) != 0) {
        fclose(f);
        return ROSE_ERR_IO;
    }
    sz = ftell(f);
    if (sz < 0) {
        fclose(f);
        return ROSE_ERR_IO;
    }
    if (fseek(f, 0, SEEK_SET) != 0) {
        fclose(f);
        return ROSE_ERR_IO;
    }
    buf = (uint8_t *)malloc((size_t)sz + 1u);
    if (buf == NULL) {
        fclose(f);
        return ROSE_ERR_OUT_OF_MEMORY;
    }
    got = (sz > 0) ? fread(buf, 1u, (size_t)sz, f) : 0u;
    if (got != (size_t)sz) {
        free(buf);
        fclose(f);
        return ROSE_ERR_IO;
    }
    buf[got] = 0u;
    fclose(f);
    *out_data = buf;
    *out_size = got;
    return ROSE_OK;
}

void rose_json_write_string(FILE *out, const char *s) {
    const unsigned char *p = (const unsigned char *)(s != NULL ? s : "");
    fputc('"', out);
    for (; *p != '\0'; ++p) {
        unsigned char c = *p;
        switch (c) {
            case '"':
                fputs("\\\"", out);
                break;
            case '\\':
                fputs("\\\\", out);
                break;
            case '\b':
                fputs("\\b", out);
                break;
            case '\f':
                fputs("\\f", out);
                break;
            case '\n':
                fputs("\\n", out);
                break;
            case '\r':
                fputs("\\r", out);
                break;
            case '\t':
                fputs("\\t", out);
                break;
            default:
                if (c < 0x20u) {
                    fprintf(out, "\\u%04x", (unsigned)c);
                } else {
                    fputc((int)c, out);
                }
                break;
        }
    }
    fputc('"', out);
}

/* ------------------------------------------------------------------------- */
/* RoseStrBuf                                                                */
/* ------------------------------------------------------------------------- */
void rsb_init(RoseStrBuf *sb) {
    if (sb == NULL) {
        return;
    }
    sb->data = NULL;
    sb->len = 0;
    sb->cap = 0;
}

int rsb_reserve(RoseStrBuf *sb, size_t extra) {
    size_t need;
    size_t new_cap;
    char *new_data;
    if (sb == NULL) {
        return ROSE_ERR_INVALID_ARG;
    }
    need = sb->len + extra + 1u;
    if (need <= sb->cap) {
        return ROSE_OK;
    }
    new_cap = sb->cap > 0 ? sb->cap : 256u;
    while (new_cap < need) {
        new_cap *= 2u;
    }
    new_data = (char *)realloc(sb->data, new_cap);
    if (new_data == NULL) {
        return ROSE_ERR_OUT_OF_MEMORY;
    }
    sb->data = new_data;
    sb->cap = new_cap;
    if (sb->len == 0) {
        sb->data[0] = '\0';
    }
    return ROSE_OK;
}

int rsb_append_str(RoseStrBuf *sb, const char *s) {
    size_t n;
    int st;
    if (s == NULL) {
        return ROSE_OK;
    }
    n = strlen(s);
    st = rsb_reserve(sb, n);
    if (st != ROSE_OK) {
        return st;
    }
    memcpy(sb->data + sb->len, s, n);
    sb->len += n;
    sb->data[sb->len] = '\0';
    return ROSE_OK;
}

int rsb_append_char(RoseStrBuf *sb, char c) {
    int st = rsb_reserve(sb, 1u);
    if (st != ROSE_OK) {
        return st;
    }
    sb->data[sb->len++] = c;
    sb->data[sb->len] = '\0';
    return ROSE_OK;
}

int rsb_appendf(RoseStrBuf *sb, const char *fmt, ...) {
    char tmp[512];
    int n;
    va_list ap;
    va_start(ap, fmt);
    n = vsnprintf(tmp, sizeof(tmp), fmt, ap);
    va_end(ap);
    if (n < 0) {
        return ROSE_ERR_INVALID_ARG;
    }
    if ((size_t)n < sizeof(tmp)) {
        return rsb_append_str(sb, tmp);
    }
    /* rare: long formatted text -> allocate exact */
    {
        char *big = (char *)malloc((size_t)n + 1u);
        int st;
        if (big == NULL) {
            return ROSE_ERR_OUT_OF_MEMORY;
        }
        va_start(ap, fmt);
        vsnprintf(big, (size_t)n + 1u, fmt, ap);
        va_end(ap);
        st = rsb_append_str(sb, big);
        free(big);
        return st;
    }
}

void rsb_free(RoseStrBuf *sb) {
    if (sb == NULL) {
        return;
    }
    free(sb->data);
    sb->data = NULL;
    sb->len = 0;
    sb->cap = 0;
}

void rose_format_display_id(uint32_t sample_id, uint8_t split_id, uint32_t n_orig, uint32_t aug_factor,
                              char *buf, size_t buf_size) {
    if (buf == NULL || buf_size == 0) {
        return;
    }
    if (split_id == (uint8_t)ROSE_SPLIT_TRAIN_AUG) {
        if (n_orig > 0 && aug_factor > 1 && sample_id > n_orig) {
            uint32_t aug_idx = sample_id - n_orig - 1u;
            uint32_t per_parent = aug_factor - 1u;
            uint32_t parent_idx = aug_idx / per_parent;
            uint32_t tag = aug_idx % per_parent + 1u;
            (void)snprintf(buf, buf_size, "A%05u_%u", parent_idx, tag);
        } else {
            (void)snprintf(buf, buf_size, "A%05u_0", sample_id);
        }
    } else {
        (void)snprintf(buf, buf_size, "R%05u", sample_id > 0 ? sample_id - 1u : 0u);
    }
}

int rose_split_csv_line(char *line, char **fields, int max_fields) {
    int count = 0;
    char *p = line;
    size_t len;
    if (line == NULL || fields == NULL || max_fields <= 0) {
        return 0;
    }
    len = strlen(line);
    while (len > 0 && (line[len - 1] == '\n' || line[len - 1] == '\r')) {
        line[--len] = '\0';
    }
    while (count < max_fields) {
        char *start = p;
        char *comma = strchr(p, ',');
        if (comma != NULL) {
            *comma = '\0';
        }
        /* trim surrounding whitespace */
        while (*start == ' ' || *start == '\t') {
            ++start;
        }
        {
            char *end = start + strlen(start);
            while (end > start && (end[-1] == ' ' || end[-1] == '\t')) {
                --end;
            }
            *end = '\0';
        }
        fields[count++] = start;
        if (comma == NULL) {
            break;
        }
        p = comma + 1;
    }
    return count;
}
