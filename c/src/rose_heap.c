#include "rose_heap.h"

#include <math.h>
#include <stdlib.h>
#include <string.h>

#include "rose_util.h"

int heap_init(TopKMaxHeap *h, uint32_t k) {
    if (h == NULL || k == 0) {
        return ROSE_ERR_INVALID_ARG;
    }
    h->items = (HeapItem *)calloc(k, sizeof(HeapItem));
    if (h->items == NULL) {
        h->size = 0;
        h->capacity = 0;
        return ROSE_ERR_OUT_OF_MEMORY;
    }
    h->size = 0;
    h->capacity = k;
    return ROSE_OK;
}

void heap_free(TopKMaxHeap *h) {
    if (h == NULL) {
        return;
    }
    free(h->items);
    h->items = NULL;
    h->size = 0;
    h->capacity = 0;
}

void heap_reset(TopKMaxHeap *h) {
    if (h != NULL) {
        h->size = 0;
    }
}

int heap_item_worse(const HeapItem *a, const HeapItem *b, OpsCounter *ops) {
    double diff;
    if (a == NULL || b == NULL) {
        return 0;
    }
    if (ops != NULL) {
        ops->comparisons += 1u;
    }
    diff = a->dist - b->dist;
    if (diff > ROSE_DIST_EPS) {
        return 1;
    }
    if (diff < -ROSE_DIST_EPS) {
        return 0;
    }
    return a->sample_id > b->sample_id ? 1 : 0;
}

int heap_item_better(const HeapItem *a, const HeapItem *b, OpsCounter *ops) {
    return heap_item_worse(b, a, ops);
}

void heap_sift_up(TopKMaxHeap *h, uint32_t idx, OpsCounter *ops) {
    if (h == NULL || h->items == NULL) {
        return;
    }
    while (idx > 0) {
        uint32_t parent = (idx - 1u) / 2u;
        HeapItem tmp;
        if (!heap_item_worse(&h->items[idx], &h->items[parent], ops)) {
            break;
        }
        tmp = h->items[idx];
        h->items[idx] = h->items[parent];
        h->items[parent] = tmp;
        if (ops != NULL) {
            ops->swaps_or_moves += 1u;
        }
        idx = parent;
    }
}

void heap_sift_down(TopKMaxHeap *h, uint32_t idx, OpsCounter *ops) {
    if (h == NULL || h->items == NULL) {
        return;
    }
    for (;;) {
        uint32_t left = idx * 2u + 1u;
        uint32_t right = left + 1u;
        uint32_t largest = idx;
        HeapItem tmp;
        if (left >= h->size) {
            break;
        }
        if (heap_item_worse(&h->items[left], &h->items[largest], ops)) {
            largest = left;
        }
        if (right < h->size && heap_item_worse(&h->items[right], &h->items[largest], ops)) {
            largest = right;
        }
        if (largest == idx) {
            break;
        }
        tmp = h->items[idx];
        h->items[idx] = h->items[largest];
        h->items[largest] = tmp;
        if (ops != NULL) {
            ops->swaps_or_moves += 1u;
        }
        idx = largest;
    }
}

int heap_offer(TopKMaxHeap *h, const HeapItem *item, OpsCounter *ops) {
    if (h == NULL || h->items == NULL || item == NULL) {
        return ROSE_ERR_INVALID_ARG;
    }
    if (h->capacity == 0) {
        return ROSE_ERR_INVALID_ARG;
    }
    if (h->size < h->capacity) {
        h->items[h->size] = *item;
        h->size += 1u;
        if (ops != NULL) {
            ops->swaps_or_moves += 1u;
        }
        heap_sift_up(h, h->size - 1u, ops);
        return 1;
    }
    /* Full: only replace the root when the new item is strictly better than the worst item. */
    if (heap_item_worse(&h->items[0], item, ops)) {
        h->items[0] = *item;
        if (ops != NULL) {
            ops->swaps_or_moves += 1u;
        }
        heap_sift_down(h, 0u, ops);
        return 1;
    }
    return 0;
}

double heap_top_dist(const TopKMaxHeap *h) {
    if (h == NULL || h->items == NULL || h->size == 0) {
        return 0.0;
    }
    return h->items[0].dist;
}

int heap_extract_sorted(const TopKMaxHeap *h, HeapItem *out, OpsCounter *ops) {
    uint32_t i;
    TopKMaxHeap view;
    if (h == NULL || out == NULL) {
        return ROSE_ERR_INVALID_ARG;
    }
    if (h->size == 0) {
        return 0;
    }
    for (i = 0; i < h->size; ++i) {
        out[i] = h->items[i];
        if (ops != NULL) {
            ops->swaps_or_moves += 1u;
        }
    }
    /* Extract max repeatedly into the tail -> ascending order in out[0..size-1]. */
    view.items = out;
    view.capacity = h->size;
    view.size = h->size;
    for (i = h->size; i > 1u; --i) {
        HeapItem tmp = out[0];
        out[0] = out[i - 1u];
        out[i - 1u] = tmp;
        view.size = i - 1u;
        if (ops != NULL) {
            ops->swaps_or_moves += 1u;
        }
        heap_sift_down(&view, 0u, ops);
    }
    return (int)h->size;
}

int heap_verify_invariant(const TopKMaxHeap *h) {
    uint32_t i;
    if (h == NULL || h->items == NULL) {
        return 0;
    }
    if (h->size > h->capacity) {
        return 0;
    }
    for (i = 1u; i < h->size; ++i) {
        uint32_t parent = (i - 1u) / 2u;
        if (heap_item_worse(&h->items[i], &h->items[parent], NULL)) {
            return 0;
        }
    }
    return 1;
}

size_t heap_extra_bytes(const TopKMaxHeap *h) {
    if (h == NULL) {
        return 0;
    }
    return (size_t)h->capacity * sizeof(HeapItem);
}

int heap_dump_state_json(const TopKMaxHeap *h, FILE *out) {
    uint32_t i;
    if (h == NULL || out == NULL) {
        return ROSE_ERR_INVALID_ARG;
    }
    fprintf(out, "{\"k\":%u,\"size\":%u,\"capacity\":%u,\"invariant_ok\":%s,\"extra_bytes\":%llu,\"items\":[",
            h->capacity, h->size, h->capacity, heap_verify_invariant(h) ? "true" : "false",
            (unsigned long long)heap_extra_bytes(h));
    for (i = 0; i < h->size; ++i) {
        if (i > 0) {
            fputc(',', out);
        }
        fprintf(out, "{\"sample_id\":%u,\"row_idx\":%u,\"label\":%u",
                h->items[i].sample_id, h->items[i].row_idx, (unsigned)h->items[i].label);
        fputs(",\"label_en\":", out);
        rose_json_write_string(out, label_en((int)h->items[i].label));
        fputs(",\"label_zh\":", out);
        rose_json_write_string(out, label_cn((int)h->items[i].label));
        fprintf(out, ",\"dist\":%.17g}", h->items[i].dist);
    }
    fputs("]}", out);
    return ROSE_OK;
}

static void merge_sort_rec(HeapItem *a, HeapItem *tmp, uint32_t lo, uint32_t hi, OpsCounter *ops) {
    uint32_t mid, i, j, k;
    if (hi - lo <= 1u) {
        return;
    }
    mid = lo + (hi - lo) / 2u;
    merge_sort_rec(a, tmp, lo, mid, ops);
    merge_sort_rec(a, tmp, mid, hi, ops);
    i = lo;
    j = mid;
    k = lo;
    while (i < mid && j < hi) {
        /* choose right only when left is strictly worse (larger key) than right */
        if (heap_item_worse(&a[i], &a[j], ops)) {
            tmp[k++] = a[j++];
        } else {
            tmp[k++] = a[i++];
        }
        if (ops != NULL) {
            ops->swaps_or_moves += 1u;
        }
    }
    while (i < mid) {
        tmp[k++] = a[i++];
        if (ops != NULL) {
            ops->swaps_or_moves += 1u;
        }
    }
    while (j < hi) {
        tmp[k++] = a[j++];
        if (ops != NULL) {
            ops->swaps_or_moves += 1u;
        }
    }
    for (k = lo; k < hi; ++k) {
        a[k] = tmp[k];
        if (ops != NULL) {
            ops->swaps_or_moves += 1u;
        }
    }
}

void merge_sort_items(HeapItem *items, HeapItem *tmp, uint32_t n, OpsCounter *ops) {
    if (items == NULL || tmp == NULL || n <= 1u) {
        return;
    }
    merge_sort_rec(items, tmp, 0u, n, ops);
}

int topk_full_sort(const HeapItem *all, uint32_t n, uint32_t k, HeapItem *out, OpsCounter *ops) {
    HeapItem *work = NULL;
    HeapItem *tmp = NULL;
    uint32_t take;
    uint32_t i;
    if (all == NULL || out == NULL || n == 0 || k == 0) {
        return ROSE_ERR_INVALID_ARG;
    }
    work = (HeapItem *)malloc((size_t)n * sizeof(HeapItem));
    tmp = (HeapItem *)malloc((size_t)n * sizeof(HeapItem));
    if (work == NULL || tmp == NULL) {
        free(work);
        free(tmp);
        return ROSE_ERR_OUT_OF_MEMORY;
    }
    for (i = 0; i < n; ++i) {
        work[i] = all[i];
        if (ops != NULL) {
            ops->swaps_or_moves += 1u;
        }
    }
    merge_sort_items(work, tmp, n, ops);
    take = (k < n) ? k : n;
    for (i = 0; i < take; ++i) {
        out[i] = work[i];
        if (ops != NULL) {
            ops->swaps_or_moves += 1u;
        }
    }
    free(work);
    free(tmp);
    return (int)take;
}
