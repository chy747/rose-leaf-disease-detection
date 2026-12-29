#ifndef ROSE_BALLTREE_H
#define ROSE_BALLTREE_H

#include <stdint.h>
#include <stdio.h>

#include "rose_heap.h"
#include "rose_types.h"

#ifdef __cplusplus
extern "C" {
#endif

typedef struct {
    uint32_t node_id;       /* unique node pool array index */
    int32_t left_child;     /* left child index; -1 for leaf */
    int32_t right_child;    /* right child index; -1 for leaf */
    uint32_t start_idx;     /* start offset in perm / reordered_feats */
    uint32_t count;         /* total samples in this subtree */
    uint32_t center_offset; /* start offset in centers_pool (== node_id * dim) */
    double radius_max;      /* outer ball radius: max_{p in node} d(p, center) */
    double radius_min;      /* inner hollow radius: min_{p in node} d(p, center) */
    uint16_t depth;         /* root depth is 0 */
    uint8_t is_leaf;        /* 1 = leaf, 0 = internal */
} BallNode;

typedef struct {
    BallNode *nodes;           /* contiguous node pool */
    uint32_t node_count;
    uint32_t node_capacity;
    double *centers_pool;      /* contiguous centroid pool: node_capacity * dim */
    uint32_t *perm;            /* permutation of sample row indices (length n_samples) */
    uint32_t *sample_ids;      /* reordered sample_id (length n_samples) */
    uint8_t *labels;           /* reordered class labels (length n_samples) */
    float *reordered_feats;    /* leaf-contiguous reordered features: n_samples * dim */
    double *point_radii;       /* exact distance of each point to its leaf center */
    uint32_t n_samples;
    uint32_t sample_capacity;
    uint16_t dim;
    uint32_t leaf_size;        /* max leaf capacity, default 16 */
} MetricBallTree;

typedef struct {
    void *user;
    void (*on_node)(void *user, uint32_t node_id, double center_dist, double lower_bound, double tau,
                     const char *action, uint32_t annular_pruned, uint32_t count, uint8_t is_leaf);
} BtTrace;

void bt_init(MetricBallTree *tree);
void bt_free(MetricBallTree *tree);

int bt_build(MetricBallTree *tree, const float *feats, const uint32_t *sample_ids, const uint8_t *labels,
              uint32_t n_samples, uint16_t dim, uint32_t leaf_size);

int bt_insert(MetricBallTree *tree, const float *feat, uint32_t sample_id, uint8_t label);
int bt_split_leaf(MetricBallTree *tree, uint32_t leaf_node_id);

int bt_knn_search(const MetricBallTree *tree, const float *query, uint32_t k, TopKMaxHeap *heap,
                   OpsCounter *ops);
int bt_knn_search_traced(const MetricBallTree *tree, const float *query, uint32_t k, TopKMaxHeap *heap,
                          OpsCounter *ops, BtTrace *trace);

int bt_verify_invariants(const MetricBallTree *tree);
int bt_dump_state_json(const MetricBallTree *tree, FILE *out);
size_t bt_extra_bytes_meta(const MetricBallTree *tree);
size_t bt_extra_bytes_total(const MetricBallTree *tree);

#ifdef __cplusplus
}
#endif

#endif /* ROSE_BALLTREE_H */
