#ifndef ROSE_ENGINE_H
#define ROSE_ENGINE_H

#include <stdint.h>
#include <stdio.h>

#include "rose_bank.h"
#include "rose_balltree.h"
#include "rose_hash.h"
#include "rose_heap.h"
#include "rose_scaler.h"
#include "rose_seqlist.h"
#include "rose_types.h"

#ifdef __cplusplus
extern "C" {
#endif

typedef struct RoseEngine RoseEngine; /* opaque engine handle */

typedef struct {
    int pred_label;
    double score[ROSE_NUM_CLASSES];
    uint32_t votes[ROSE_NUM_CLASSES];
    double dist_sum[ROSE_NUM_CLASSES];
    int tie_break_level; /* 1 = score, 2 = dist_sum, 3 = label id */
    uint32_t k_requested;
    uint32_t k_used;
    double beta;
    uint16_t feat_dim;
    RoseRetrievalMode mode;
    OpsCounter ops;
} RosePredictResult;

typedef struct {
    void *user;
    void (*on_ballnode)(void *user, uint32_t node_id, double center_dist, double lb, double tau,
                         const char *action, uint32_t annular_pruned, uint32_t count, uint8_t is_leaf);
    void (*on_heap_change)(void *user, const HeapItem *item, int changed, uint32_t heap_size,
                            uint32_t capacity, const HeapItem *root);
} RoseTraceSink;

/* Load bank + scaler and assemble train index (ball tree is built lazily).
 * scaler_path == NULL -> fit in-memory scaler on TRAIN (Fisher enabled). */
int rose_engine_load(RoseEngine **out_engine, const char *bank_path, const char *scaler_path,
                      uint32_t leaf_size, int include_aug);
void rose_engine_free(RoseEngine *engine);

uint32_t rose_engine_feat_dim(const RoseEngine *engine);
uint32_t rose_engine_n_train(const RoseEngine *engine);
uint32_t rose_engine_n_bank(const RoseEngine *engine);
uint32_t rose_engine_n_orig(const RoseEngine *engine);
uint32_t rose_engine_aug_factor(const RoseEngine *engine);
uint32_t rose_engine_leaf_size(const RoseEngine *engine);
const FeatureBank *rose_engine_bank(const RoseEngine *engine);
const FeatureScaler *rose_engine_scaler(const RoseEngine *engine);
const MetricBallTree *rose_engine_tree(const RoseEngine *engine);
const uint32_t *rose_engine_train_rows(const RoseEngine *engine);
const uint32_t *rose_engine_train_sample_ids(const RoseEngine *engine);
const uint8_t *rose_engine_train_labels(const RoseEngine *engine);
const float *rose_engine_train_scaled(const RoseEngine *engine);
const uint32_t *rose_engine_train_class_counts(const RoseEngine *engine);
const SampleHashIndex *rose_engine_hash(const RoseEngine *engine);
const SampleSeqList *rose_engine_seq(const RoseEngine *engine);
int rose_engine_ensure_balltree(RoseEngine *engine, double *out_build_ms);
int rose_engine_lookup_sample(const RoseEngine *engine, uint32_t sample_id, uint32_t *out_bank_row);
int rose_engine_transform_one(const RoseEngine *engine, const float *raw_vec, float *out_vec);
int rose_engine_to_scaled_bank(RoseEngine *engine);

/* Core prediction contract.  No path, filename or true label is ever accepted here. */
int rose_engine_predict_vector(RoseEngine *engine, const float *raw_vec, uint16_t dim, uint32_t k,
                                double beta, RoseRetrievalMode mode, RosePredictResult *result,
                                HeapItem *neighbors, uint32_t cap);
int rose_engine_predict_vector_traced(RoseEngine *engine, const float *raw_vec, uint16_t dim, uint32_t k,
                                       double beta, RoseRetrievalMode mode, RosePredictResult *result,
                                       HeapItem *neighbors, uint32_t cap, RoseTraceSink *sink);

/* Shared FW-KkNN decision over a sorted neighbor list. */
int rose_classify_from_neighbors(const HeapItem *sorted, uint32_t count,
                                  const uint32_t class_counts[ROSE_NUM_CLASSES], uint32_t n_train,
                                  double beta, RosePredictResult *result);
/* Equal-weight voting used by the A-E hand-check acceptance. */
int rose_classify_equal_vote(const HeapItem *sorted, uint32_t count, RosePredictResult *result);

int rose_engine_verify_triangle_tree(RoseEngine *engine);

#ifdef __cplusplus
}
#endif

#endif /* ROSE_ENGINE_H */
