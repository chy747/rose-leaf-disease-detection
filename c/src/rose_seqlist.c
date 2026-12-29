#include "rose_seqlist.h"

#include <stdlib.h>
#include <string.h>

int sl_init(SampleSeqList *sl) {
    if (sl == NULL) {
        return ROSE_ERR_INVALID_ARG;
    }
    memset(sl, 0, sizeof(*sl));
    sl->data = (SampleRecord *)malloc(sizeof(SampleRecord) * ROSE_SEQLIST_INIT_CAPACITY);
    if (sl->data == NULL) {
        return ROSE_ERR_OUT_OF_MEMORY;
    }
    sl->capacity = ROSE_SEQLIST_INIT_CAPACITY;
    sl->size = 0;
    return ROSE_OK;
}

void sl_free(SampleSeqList *sl) {
    if (sl == NULL) {
        return;
    }
    free(sl->data);
    memset(sl, 0, sizeof(*sl));
}

int sl_push(SampleSeqList *sl, SampleRecord rec) {
    if (sl == NULL) {
        return ROSE_ERR_INVALID_ARG;
    }
    if (sl->size >= sl->capacity) {
        uint32_t new_cap = sl->capacity == 0 ? ROSE_SEQLIST_INIT_CAPACITY : sl->capacity * 2u;
        SampleRecord *new_data = (SampleRecord *)realloc(sl->data, sizeof(SampleRecord) * (size_t)new_cap);
        if (new_data == NULL) {
            return ROSE_ERR_OUT_OF_MEMORY;
        }
        sl->data = new_data;
        sl->capacity = new_cap;
    }
    sl->data[sl->size] = rec;
    sl->size += 1u;
    if (rec.true_label >= 0 && (unsigned)rec.true_label < ROSE_NUM_CLASSES) {
        if (rec.split_id == (uint8_t)ROSE_SPLIT_TRAIN_ORIG) {
            sl->class_counts_orig[(unsigned)rec.true_label] += 1u;
        } else if (rec.split_id == (uint8_t)ROSE_SPLIT_TRAIN_AUG) {
            sl->class_counts_aug[(unsigned)rec.true_label] += 1u;
        }
    }
    return ROSE_OK;
}

int sl_find_linear(const SampleSeqList *sl, uint32_t sample_id, uint32_t *out_index, OpsCounter *ops) {
    uint32_t i;
    if (sl == NULL) {
        return ROSE_ERR_INVALID_ARG;
    }
    if (sl->size == 0) {
        return ROSE_ERR_NOT_FOUND;
    }
    for (i = 0; i < sl->size; ++i) {
        if (ops != NULL) {
            ops->comparisons += 1u;
        }
        if (sl->data[i].sample_id == sample_id) {
            if (out_index != NULL) {
                *out_index = i;
            }
            return ROSE_OK;
        }
    }
    return ROSE_ERR_NOT_FOUND;
}

int sl_get(const SampleSeqList *sl, uint32_t index, SampleRecord *out) {
    if (sl == NULL || out == NULL) {
        return ROSE_ERR_INVALID_ARG;
    }
    if (index >= sl->size) {
        return ROSE_ERR_NOT_FOUND;
    }
    *out = sl->data[index];
    return ROSE_OK;
}

int sl_verify(const SampleSeqList *sl) {
    uint32_t i;
    uint32_t orig[ROSE_NUM_CLASSES] = {0, 0, 0, 0, 0};
    uint32_t aug[ROSE_NUM_CLASSES] = {0, 0, 0, 0, 0};
    if (sl == NULL) {
        return 0;
    }
    if (sl->size > sl->capacity) {
        return 0;
    }
    for (i = 0; i < sl->size; ++i) {
        const SampleRecord *r = &sl->data[i];
        if (r->true_label >= 0 && (unsigned)r->true_label < ROSE_NUM_CLASSES) {
            if (r->split_id == (uint8_t)ROSE_SPLIT_TRAIN_ORIG) {
                orig[(unsigned)r->true_label] += 1u;
            } else if (r->split_id == (uint8_t)ROSE_SPLIT_TRAIN_AUG) {
                aug[(unsigned)r->true_label] += 1u;
            }
        }
    }
    for (i = 0; i < ROSE_NUM_CLASSES; ++i) {
        if (orig[i] != sl->class_counts_orig[i] || aug[i] != sl->class_counts_aug[i]) {
            return 0;
        }
    }
    return 1;
}
