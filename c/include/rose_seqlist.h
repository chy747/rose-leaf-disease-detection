#ifndef ROSE_SEQLIST_H
#define ROSE_SEQLIST_H

#include <stdint.h>

#include "rose_types.h"

#ifdef __cplusplus
extern "C" {
#endif

#define ROSE_SEQLIST_INIT_CAPACITY 64u

typedef struct {
    SampleRecord *data;
    uint32_t size;
    uint32_t capacity;
    uint32_t class_counts_orig[ROSE_NUM_CLASSES];
    uint32_t class_counts_aug[ROSE_NUM_CLASSES];
} SampleSeqList;

int sl_init(SampleSeqList *sl);
void sl_free(SampleSeqList *sl);
int sl_push(SampleSeqList *sl, SampleRecord rec);
int sl_find_linear(const SampleSeqList *sl, uint32_t sample_id, uint32_t *out_index, OpsCounter *ops);
int sl_get(const SampleSeqList *sl, uint32_t index, SampleRecord *out);
int sl_verify(const SampleSeqList *sl);

#ifdef __cplusplus
}
#endif

#endif /* ROSE_SEQLIST_H */
