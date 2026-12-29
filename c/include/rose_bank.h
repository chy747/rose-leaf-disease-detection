#ifndef ROSE_BANK_H
#define ROSE_BANK_H

#include <stdint.h>
#include <stdio.h>

#include "rose_types.h"

#ifdef __cplusplus
extern "C" {
#endif

#define ROSE_BANK_HEADER_BYTES 64u
#define ROSE_QUERY_HEADER_BYTES 16u
#define ROSE_BANK_VERSION 2u
#define ROSE_BANK_DTYPE_FLOAT32 1u

#define ROSE_TRACK_TRADITIONAL 1u
#define ROSE_TRACK_DEEP_FROZEN 2u
#define ROSE_TRACK_DEEP_TRAINED 3u

typedef struct {
    uint32_t track_id;
    uint32_t num_samples;
    uint32_t feat_dim;
    uint32_t dtype;
    uint32_t *sample_ids;
    float *features;
    int8_t *labels;
    uint8_t *splits;
} FeatureBank;

int bank_load(FeatureBank *bank, const char *path);
void bank_free(FeatureBank *bank);
size_t bank_shared_base_bytes(const FeatureBank *bank);
uint32_t bank_expected_dim(uint32_t track_id);

int query_vec_write(const char *path, const float *vec, uint32_t dim);
int query_vec_to_bytes(const float *vec, uint32_t dim, uint8_t **out_bytes, size_t *out_size);
int query_vec_read(const char *path, float **out_vec, uint32_t *out_dim);
int query_vec_read_stream(FILE *stream, float **out_vec, uint32_t *out_dim);

#ifdef __cplusplus
}
#endif

#endif /* ROSE_BANK_H */
