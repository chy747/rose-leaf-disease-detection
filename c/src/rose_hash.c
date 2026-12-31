#include "rose_hash.h"

#include <stdlib.h>
#include <string.h>

size_t rose_hash_default(uint32_t key, size_t bucket_count) {
    uint32_t z = key + 0x9e3779b9u;
    z = (z ^ (z >> 16)) * 0x85ebca6bu;
    z = (z ^ (z >> 13)) * 0xc2b2ae35u;
    z = z ^ (z >> 16);
    if (bucket_count == 0) {
        return 0;
    }
    return (size_t)(z % (uint32_t)(bucket_count & 0xffffffffu));
}

int hash_init(SampleHashIndex *ht, size_t bucket_count, RoseHashFn hash_fn) {
    if (ht == NULL) {
        return ROSE_ERR_INVALID_ARG;
    }
    memset(ht, 0, sizeof(*ht));
    if (bucket_count == 0) {
        bucket_count = ROSE_HASH_DEFAULT_BUCKETS;
    }
    if (bucket_count > SIZE_MAX / sizeof(HashNode *)) {
        return ROSE_ERR_INVALID_ARG;
    }
    ht->buckets = (HashNode **)calloc(bucket_count, sizeof(HashNode *));
    if (ht->buckets == NULL) {
        return ROSE_ERR_OUT_OF_MEMORY;
    }
    ht->bucket_count = bucket_count;
    ht->hash_fn = (hash_fn != NULL) ? hash_fn : rose_hash_default;
    ht->size = 0;
    ht->collision_count = 0;
    ht->max_chain_len = 0;
    return ROSE_OK;
}

void hash_free(SampleHashIndex *ht) {
    size_t i;
    if (ht == NULL) {
        return;
    }
    if (ht->buckets != NULL) {
        for (i = 0; i < ht->bucket_count; ++i) {
            HashNode *node = ht->buckets[i];
            while (node != NULL) {
                HashNode *next = node->next;
                free(node);
                node = next;
            }
        }
        free(ht->buckets);
    }
    memset(ht, 0, sizeof(*ht));
}

static uint32_t hash_chain_length(const SampleHashIndex *ht, size_t bucket) {
    uint32_t len = 0;
    const HashNode *node = ht->buckets[bucket];
    while (node != NULL) {
        ++len;
        node = node->next;
    }
    return len;
}

static void hash_recompute_max_chain(SampleHashIndex *ht) {
    size_t i;
    uint32_t max_len = 0;
    for (i = 0; i < ht->bucket_count; ++i) {
        uint32_t len = hash_chain_length(ht, i);
        if (len > max_len) {
            max_len = len;
        }
    }
    ht->max_chain_len = max_len;
}

int hash_rehash(SampleHashIndex *ht, size_t new_bucket_count) {
    HashNode **new_buckets;
    size_t i;
    uint32_t max_len = 0;
    if (ht == NULL || ht->buckets == NULL) {
        return ROSE_ERR_INVALID_ARG;
    }
    if (new_bucket_count == 0) {
        new_bucket_count = ht->bucket_count * 2u;
    }
    if (new_bucket_count == 0) {
        return ROSE_ERR_INVALID_ARG;
    }
    new_buckets = (HashNode **)calloc(new_bucket_count, sizeof(HashNode *));
    if (new_buckets == NULL) {
        return ROSE_ERR_OUT_OF_MEMORY;
    }
    for (i = 0; i < ht->bucket_count; ++i) {
        HashNode *node = ht->buckets[i];
        while (node != NULL) {
            HashNode *next = node->next;
            size_t b = ht->hash_fn(node->sample_id, new_bucket_count);
            node->next = new_buckets[b];
            new_buckets[b] = node;
            node = next;
        }
    }
    free(ht->buckets);
    ht->buckets = new_buckets;
    ht->bucket_count = new_bucket_count;
    hash_recompute_max_chain(ht);
    max_len = ht->max_chain_len;
    (void)max_len;
    return ROSE_OK;
}

int hash_put(SampleHashIndex *ht, uint32_t sample_id, uint32_t row_idx, OpsCounter *ops) {
    size_t bucket;
    HashNode *node;
    int st;
    if (ht == NULL || ht->buckets == NULL) {
        return ROSE_ERR_INVALID_ARG;
    }
    bucket = ht->hash_fn(sample_id, ht->bucket_count);
    node = ht->buckets[bucket];
    while (node != NULL) {
        if (ops != NULL) {
            ops->comparisons += 1u;
        }
        if (node->sample_id == sample_id) {
            return ROSE_ERR_DUPLICATE_KEY;
        }
        node = node->next;
    }
    node = (HashNode *)malloc(sizeof(HashNode));
    if (node == NULL) {
        return ROSE_ERR_OUT_OF_MEMORY;
    }
    node->sample_id = sample_id;
    node->row_idx = row_idx;
    if (ht->buckets[bucket] != NULL) {
        ht->collision_count += 1u;
    }
    node->next = ht->buckets[bucket];
    ht->buckets[bucket] = node;
    ht->size += 1u;
    {
        uint32_t len = hash_chain_length(ht, bucket);
        if (len > ht->max_chain_len) {
            ht->max_chain_len = len;
        }
    }
    if (ht->bucket_count > 0 && ((double)ht->size / (double)ht->bucket_count) > 0.75) {
        st = hash_rehash(ht, ht->bucket_count * 2u);
        if (st != ROSE_OK) {
            return st;
        }
    }
    return ROSE_OK;
}

int hash_get(const SampleHashIndex *ht, uint32_t sample_id, uint32_t *out_row_idx, OpsCounter *ops) {
    size_t bucket;
    const HashNode *node;
    if (ht == NULL || ht->buckets == NULL) {
        return ROSE_ERR_INVALID_ARG;
    }
    if (ht->size == 0) {
        return ROSE_ERR_NOT_FOUND;
    }
    bucket = ht->hash_fn(sample_id, ht->bucket_count);
    node = ht->buckets[bucket];
    while (node != NULL) {
        if (ops != NULL) {
            ops->comparisons += 1u;
        }
        if (node->sample_id == sample_id) {
            if (out_row_idx != NULL) {
                *out_row_idx = node->row_idx;
            }
            return ROSE_OK;
        }
        node = node->next;
    }
    return ROSE_ERR_NOT_FOUND;
}

int hash_delete(SampleHashIndex *ht, uint32_t sample_id, OpsCounter *ops) {
    size_t bucket;
    HashNode *prev = NULL;
    HashNode *node;
    if (ht == NULL || ht->buckets == NULL) {
        return ROSE_ERR_INVALID_ARG;
    }
    bucket = ht->hash_fn(sample_id, ht->bucket_count);
    node = ht->buckets[bucket];
    while (node != NULL) {
        if (ops != NULL) {
            ops->comparisons += 1u;
        }
        if (node->sample_id == sample_id) {
            if (prev == NULL) {
                ht->buckets[bucket] = node->next;
            } else {
                prev->next = node->next;
            }
            free(node);
            ht->size -= 1u;
            {
                uint32_t len = hash_chain_length(ht, bucket);
                if (len < ht->max_chain_len) {
                    hash_recompute_max_chain(ht);
                }
            }
            return ROSE_OK;
        }
        prev = node;
        node = node->next;
    }
    return ROSE_ERR_NOT_FOUND;
}

double hash_load_factor(const SampleHashIndex *ht) {
    if (ht == NULL || ht->bucket_count == 0) {
        return 0.0;
    }
    return (double)ht->size / (double)ht->bucket_count;
}

size_t hash_extra_bytes(const SampleHashIndex *ht) {
    if (ht == NULL) {
        return 0;
    }
    return ht->bucket_count * sizeof(HashNode *) + ht->size * sizeof(HashNode);
}

void hash_dump_buckets_json(const SampleHashIndex *ht, FILE *out) {
    size_t i;
    int first = 1;
    size_t non_empty = 0;
    if (ht == NULL || out == NULL) {
        return;
    }
    fprintf(out, "{\"bucket_count\":%llu,\"size\":%llu,\"load_factor\":%.12g,\"collision_count\":%llu,\"max_chain_len\":%u,\"buckets\":[",
            (unsigned long long)ht->bucket_count,
            (unsigned long long)ht->size,
            hash_load_factor(ht),
            (unsigned long long)ht->collision_count,
            ht->max_chain_len);
    for (i = 0; i < ht->bucket_count; ++i) {
        const HashNode *node = ht->buckets[i];
        if (node == NULL) {
            continue;
        }
        ++non_empty;
        if (!first) {
            fputc(',', out);
        }
        first = 0;
        fprintf(out, "{\"bucket\":%llu,\"chain\":[", (unsigned long long)i);
        while (node != NULL) {
            fprintf(out, "{\"sample_id\":%u,\"row_idx\":%u}", node->sample_id, node->row_idx);
            if (node->next != NULL) {
                fputc(',', out);
            }
            node = node->next;
        }
        fputs("]}", out);
    }
    fprintf(out, "],\"non_empty_buckets\":%llu}", (unsigned long long)non_empty);
}
