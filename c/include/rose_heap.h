#ifndef ROSE_HEAP_H
#define ROSE_HEAP_H

#include <stdint.h>
#include <stdio.h>

#include "rose_types.h"

#ifdef __cplusplus
extern "C" {
#endif

typedef struct {
    uint32_t sample_id; /* unique sample id (tie-break key) */
    uint32_t row_idx;   /* feature matrix row index */
    uint8_t label;      /* training sample class 0..4 */
    double dist;        /* true Euclidean distance sqrt(sum (x-y)^2) */
} HeapItem;

typedef struct {
    HeapItem *items;    /* 0-indexed array-encoded complete binary tree */
    uint32_t size;      /* 0 <= size <= capacity */
    uint32_t capacity;  /* fixed capacity K */
} TopKMaxHeap;

int heap_init(TopKMaxHeap *h, uint32_t k);
void heap_free(TopKMaxHeap *h);
void heap_reset(TopKMaxHeap *h);

/* Strict total order: larger is "worse".  Returns 1 if a is worse than b.
 *   if |a.dist - b.dist| > 1e-12 : a.dist > b.dist
 *   else                          : a.sample_id > b.sample_id
 * Always increments ops->comparisons when ops != NULL. */
int heap_item_worse(const HeapItem *a, const HeapItem *b, OpsCounter *ops);
int heap_item_better(const HeapItem *a, const HeapItem *b, OpsCounter *ops);

void heap_sift_up(TopKMaxHeap *h, uint32_t idx, OpsCounter *ops);
void heap_sift_down(TopKMaxHeap *h, uint32_t idx, OpsCounter *ops);
int heap_offer(TopKMaxHeap *h, const HeapItem *item, OpsCounter *ops);
double heap_top_dist(const TopKMaxHeap *h);
int heap_extract_sorted(const TopKMaxHeap *h, HeapItem *out, OpsCounter *ops);
int heap_verify_invariant(const TopKMaxHeap *h);
int heap_dump_state_json(const TopKMaxHeap *h, FILE *out);
size_t heap_extra_bytes(const TopKMaxHeap *h);

/* Hand-written merge sort over HeapItem, reusing the exact heap_item_worse comparator. */
void merge_sort_items(HeapItem *items, HeapItem *tmp, uint32_t n, OpsCounter *ops);
/* Full-sort Top-K reference: returns number copied into out (>=0) or negative RoseStatus. */
int topk_full_sort(const HeapItem *all, uint32_t n, uint32_t k, HeapItem *out, OpsCounter *ops);

#ifdef __cplusplus
}
#endif

#endif /* ROSE_HEAP_H */
