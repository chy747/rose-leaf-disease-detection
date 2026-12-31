#include "rose_bank.h"

#include <stdlib.h>
#include <string.h>

#include "rose_util.h"

uint32_t bank_expected_dim(uint32_t track_id) {
    switch (track_id) {
        case ROSE_TRACK_TRADITIONAL:
            return 64u;
        case ROSE_TRACK_DEEP_FROZEN:
            return 768u;
        case ROSE_TRACK_DEEP_TRAINED:
            return 256u;
        default:
            return 0u;
    }
}

static uint32_t rd_u32(const uint8_t *p) {
    return (uint32_t)p[0] | ((uint32_t)p[1] << 8) | ((uint32_t)p[2] << 16) | ((uint32_t)p[3] << 24);
}

int bank_load(FeatureBank *bank, const char *path) {
    uint8_t *raw = NULL;
    size_t size = 0;
    RoseStatus st;
    uint32_t version;
    uint32_t track_id;
    uint32_t n;
    uint32_t d;
    uint32_t dtype;
    size_t expected;
    size_t off;

    if (bank == NULL || path == NULL) {
        return ROSE_ERR_INVALID_ARG;
    }
    memset(bank, 0, sizeof(*bank));
    st = rose_read_file(path, &raw, &size);
    if (st != ROSE_OK) {
        return (int)st;
    }
    if (size < ROSE_BANK_HEADER_BYTES || memcmp(raw, "ROSEFEAT", 8) != 0) {
        free(raw);
        return ROSE_ERR_BAD_FORMAT;
    }
    version = rd_u32(raw + 8);
    track_id = rd_u32(raw + 12);
    n = rd_u32(raw + 16);
    d = rd_u32(raw + 20);
    dtype = rd_u32(raw + 24);
    if (version != ROSE_BANK_VERSION) {
        free(raw);
        return ROSE_ERR_BAD_FORMAT;
    }
    if (dtype != ROSE_BANK_DTYPE_FLOAT32) {
        free(raw);
        return ROSE_ERR_BAD_FORMAT;
    }
    if (n == 0 || d == 0 || d > ROSE_MAX_DIM) {
        free(raw);
        return ROSE_ERR_BAD_FORMAT;
    }
    if (bank_expected_dim(track_id) == 0u || bank_expected_dim(track_id) != d) {
        free(raw);
        return ROSE_ERR_BAD_FORMAT;
    }
    {
        /* Overflow-safe expected size (uint64_t arithmetic; mirrors data_io.c guards). */
        uint64_t expected64 = (uint64_t)ROSE_BANK_HEADER_BYTES + (uint64_t)n * 4u +
                              (uint64_t)n * (uint64_t)d * 4u + (uint64_t)n * 2u;
        if (expected64 > (uint64_t)SIZE_MAX) {
            free(raw);
            return ROSE_ERR_BAD_FORMAT;
        }
        expected = (size_t)expected64;
    }
    if (size != expected) {
        free(raw);
        return ROSE_ERR_BAD_FORMAT;
    }
    bank->track_id = track_id;
    bank->num_samples = n;
    bank->feat_dim = d;
    bank->dtype = dtype;
    bank->sample_ids = (uint32_t *)malloc((size_t)n * sizeof(uint32_t));
    bank->features = (float *)malloc((size_t)n * (size_t)d * sizeof(float));
    bank->labels = (int8_t *)malloc((size_t)n * sizeof(int8_t));
    bank->splits = (uint8_t *)malloc((size_t)n * sizeof(uint8_t));
    if (bank->sample_ids == NULL || bank->features == NULL || bank->labels == NULL || bank->splits == NULL) {
        bank_free(bank);
        free(raw);
        return ROSE_ERR_OUT_OF_MEMORY;
    }
    off = ROSE_BANK_HEADER_BYTES;
    memcpy(bank->sample_ids, raw + off, (size_t)n * sizeof(uint32_t));
    off += (size_t)n * sizeof(uint32_t);
    memcpy(bank->features, raw + off, (size_t)n * (size_t)d * sizeof(float));
    off += (size_t)n * (size_t)d * sizeof(float);
    memcpy(bank->labels, raw + off, (size_t)n * sizeof(int8_t));
    off += (size_t)n * sizeof(int8_t);
    memcpy(bank->splits, raw + off, (size_t)n * sizeof(uint8_t));
    off += (size_t)n * sizeof(uint8_t);
    (void)off;
    free(raw);
    return ROSE_OK;
}

void bank_free(FeatureBank *bank) {
    if (bank == NULL) {
        return;
    }
    free(bank->sample_ids);
    free(bank->features);
    free(bank->labels);
    free(bank->splits);
    memset(bank, 0, sizeof(*bank));
}

size_t bank_shared_base_bytes(const FeatureBank *bank) {
    if (bank == NULL) {
        return 0;
    }
    return (size_t)ROSE_BANK_HEADER_BYTES + (size_t)bank->num_samples * sizeof(uint32_t) +
           (size_t)bank->num_samples * (size_t)bank->feat_dim * sizeof(float) +
           (size_t)bank->num_samples * sizeof(int8_t) + (size_t)bank->num_samples * sizeof(uint8_t);
}

int query_vec_to_bytes(const float *vec, uint32_t dim, uint8_t **out_bytes, size_t *out_size) {
    size_t total;
    uint8_t *buf;
    if (vec == NULL || out_bytes == NULL || out_size == NULL || dim == 0 || dim > ROSE_MAX_DIM) {
        return ROSE_ERR_INVALID_ARG;
    }
    total = (size_t)ROSE_QUERY_HEADER_BYTES + (size_t)dim * sizeof(float);
    buf = (uint8_t *)malloc(total);
    if (buf == NULL) {
        return ROSE_ERR_OUT_OF_MEMORY;
    }
    memset(buf, 0, ROSE_QUERY_HEADER_BYTES);
    memcpy(buf, "ROSEQRY1", 8);
    buf[8] = (uint8_t)(dim & 0xffu);
    buf[9] = (uint8_t)((dim >> 8) & 0xffu);
    buf[10] = (uint8_t)((dim >> 16) & 0xffu);
    buf[11] = (uint8_t)((dim >> 24) & 0xffu);
    buf[12] = 1u; /* dtype float32 */
    buf[13] = 0u;
    buf[14] = 0u;
    buf[15] = 0u;
    memcpy(buf + ROSE_QUERY_HEADER_BYTES, vec, (size_t)dim * sizeof(float));
    *out_bytes = buf;
    *out_size = total;
    return ROSE_OK;
}

int query_vec_write(const char *path, const float *vec, uint32_t dim) {
    uint8_t *bytes = NULL;
    size_t size = 0;
    FILE *f;
    int st = query_vec_to_bytes(vec, dim, &bytes, &size);
    if (st != ROSE_OK) {
        return st;
    }
    f = fopen(path, "wb");
    if (f == NULL) {
        free(bytes);
        return ROSE_ERR_IO;
    }
    if (fwrite(bytes, 1, size, f) != size) {
        fclose(f);
        free(bytes);
        return ROSE_ERR_IO;
    }
    fclose(f);
    free(bytes);
    return ROSE_OK;
}

int query_vec_read_stream(FILE *stream, float **out_vec, uint32_t *out_dim) {
    uint8_t header[ROSE_QUERY_HEADER_BYTES];
    uint32_t dim;
    uint32_t dtype;
    float *vec;
    if (stream == NULL || out_vec == NULL || out_dim == NULL) {
        return ROSE_ERR_INVALID_ARG;
    }
    if (fread(header, 1, sizeof(header), stream) != sizeof(header)) {
        return ROSE_ERR_BAD_FORMAT;
    }
    if (memcmp(header, "ROSEQRY1", 8) != 0) {
        return ROSE_ERR_BAD_FORMAT;
    }
    dim = rd_u32(header + 8);
    dtype = rd_u32(header + 12);
    if (dtype != 1u || dim == 0 || dim > ROSE_MAX_DIM) {
        return ROSE_ERR_BAD_FORMAT;
    }
    vec = (float *)malloc((size_t)dim * sizeof(float));
    if (vec == NULL) {
        return ROSE_ERR_OUT_OF_MEMORY;
    }
    if (fread(vec, sizeof(float), dim, stream) != dim) {
        free(vec);
        return ROSE_ERR_BAD_FORMAT;
    }
    *out_vec = vec;
    *out_dim = dim;
    return ROSE_OK;
}

int query_vec_read(const char *path, float **out_vec, uint32_t *out_dim) {
    FILE *f;
    int st;
    if (path == NULL) {
        return ROSE_ERR_INVALID_ARG;
    }
    if (strcmp(path, "-") == 0) {
        return query_vec_read_stream(stdin, out_vec, out_dim);
    }
    f = fopen(path, "rb");
    if (f == NULL) {
        return ROSE_ERR_IO;
    }
    st = query_vec_read_stream(f, out_vec, out_dim);
    fclose(f);
    return st;
}
