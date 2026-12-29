#ifndef ROSE_HASH_H
#define ROSE_HASH_H

#include <stddef.h>
#include <stdint.h>
#include <stdio.h>

#include "rose_types.h"

#ifdef __cplusplus
extern "C" {
#endif

#define ROSE_HASH_DEFAULT_BUCKETS 16384u
#define ROSE_HASH_DEFAULT_BUCKETS_SMALL 19997u

typedef size_t (*RoseHashFn)(uint32_t key, size_t bucket_count);

typedef struct HashNode {
    uint32_t sample_id;
    uint32_t row_idx;
    struct HashNode *next;
} HashNode;

typedef struct {
    HashNode **buckets;
    size_t bucket_count;    /* default >= 2*n prime or power of two (e.g. 19997 / 16384) */
    size_t size;
    uint64_t collision_count; /* insertions whose target bucket was already non-empty */
    uint32_t max_chain_len;
    RoseHashFn hash_fn;      /* NULL -> default SplitMix32 */
} SampleHashIndex;

size_t rose_hash_default(uint32_t key, size_t bucket_count);

int hash_init(SampleHashIndex *ht, size_t bucket_count, RoseHashFn hash_fn);
void hash_free(SampleHashIndex *ht);
int hash_put(SampleHashIndex *ht, uint32_t sample_id, uint32_t row_idx, OpsCounter *ops);
int hash_get(const SampleHashIndex *ht, uint32_t sample_id, uint32_t *out_row_idx, OpsCounter *ops);
int hash_delete(SampleHashIndex *ht, uint32_t sample_id, OpsCounter *ops);
double hash_load_factor(const SampleHashIndex *ht);
size_t hash_extra_bytes(const SampleHashIndex *ht);
int hash_rehash(SampleHashIndex *ht, size_t new_bucket_count);
void hash_dump_buckets_json(const SampleHashIndex *ht, FILE *out);

#ifdef __cplusplus
}
#endif

#endif /* ROSE_HASH_H */
