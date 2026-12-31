#include "rose_engine.h"

#include <math.h>
#include <stdlib.h>
#include <string.h>

#include "rose_util.h"

struct RoseEngine {
    FeatureBank bank;
    FeatureScaler scaler;
    MetricBallTree tree;
    int tree_built;
    SampleHashIndex hash;
    SampleSeqList seq;
    uint32_t n_train;
    uint32_t *train_bank_rows;
    uint32_t *train_sample_ids;
    uint8_t *train_labels;
    float *train_features_scaled;
    uint32_t train_class_counts[ROSE_NUM_CLASSES];
    uint32_t feat_dim;
    uint32_t leaf_size;
    int include_aug;
    uint32_t n_orig;
    uint32_t aug_factor;
};

static int engine_build_train_arrays(RoseEngine *e) {
    uint32_t i;
    uint32_t n_train = 0;
    uint32_t pos = 0;
    for (i = 0; i < e->bank.num_samples; ++i) {
        uint8_t sp = e->bank.splits[i];
        if (sp == (uint8_t)ROSE_SPLIT_TRAIN_ORIG ||
            (e->include_aug && sp == (uint8_t)ROSE_SPLIT_TRAIN_AUG)) {
            n_train += 1u;
        }
    }
    if (n_train == 0) {
        return ROSE_ERR_EMPTY_INDEX;
    }
    e->n_train = n_train;
    e->train_bank_rows = (uint32_t *)malloc((size_t)n_train * sizeof(uint32_t));
    e->train_sample_ids = (uint32_t *)malloc((size_t)n_train * sizeof(uint32_t));
    e->train_labels = (uint8_t *)malloc((size_t)n_train * sizeof(uint8_t));
    e->train_features_scaled = (float *)malloc((size_t)n_train * (size_t)e->feat_dim * sizeof(float));
    if (e->train_bank_rows == NULL || e->train_sample_ids == NULL || e->train_labels == NULL ||
        e->train_features_scaled == NULL) {
        return ROSE_ERR_OUT_OF_MEMORY;
    }
    memset(e->train_class_counts, 0, sizeof(e->train_class_counts));
    for (i = 0; i < e->bank.num_samples; ++i) {
        uint8_t sp = e->bank.splits[i];
        int8_t lb = e->bank.labels[i];
        if (sp == (uint8_t)ROSE_SPLIT_TRAIN_ORIG ||
            (e->include_aug && sp == (uint8_t)ROSE_SPLIT_TRAIN_AUG)) {
            if (lb < 0 || lb >= (int8_t)ROSE_NUM_CLASSES) {
                return ROSE_ERR_INVALID_ARG;
            }
            e->train_bank_rows[pos] = i;
            e->train_sample_ids[pos] = e->bank.sample_ids[i];
            e->train_labels[pos] = (uint8_t)lb;
            e->train_class_counts[(unsigned)lb] += 1u;
            {
                int st = rose_scaler_transform_one(&e->scaler,
                                                    e->bank.features + (size_t)i * e->feat_dim,
                                                    e->train_features_scaled + (size_t)pos * e->feat_dim,
                                                    NULL);
                if (st != ROSE_OK) {
                    return st;
                }
            }
            pos += 1u;
        }
    }
    return ROSE_OK;
}

int rose_engine_load(RoseEngine **out_engine, const char *bank_path, const char *scaler_path,
                      uint32_t leaf_size, int include_aug) {
    RoseEngine *e;
    int st;
    uint32_t i;
    uint32_t bucket_count = 1;
    uint32_t n_aug = 0;

    if (out_engine == NULL || bank_path == NULL) {
        return ROSE_ERR_INVALID_ARG;
    }
    *out_engine = NULL;
    e = (RoseEngine *)calloc(1, sizeof(RoseEngine));
    if (e == NULL) {
        return ROSE_ERR_OUT_OF_MEMORY;
    }
    st = bank_load(&e->bank, bank_path);
    if (st != ROSE_OK) {
        rose_engine_free(e);
        return st;
    }
    e->feat_dim = e->bank.feat_dim;
    e->include_aug = include_aug ? 1 : 0;
    e->leaf_size = leaf_size == 0 ? ROSE_DEFAULT_LEAF_SIZE : leaf_size;

    if (scaler_path != NULL) {
        st = rose_scaler_load(&e->scaler, scaler_path);
        if (st != ROSE_OK) {
            rose_engine_free(e);
            return st;
        }
        if (e->scaler.dim != e->feat_dim) {
            rose_engine_free(e);
            return ROSE_ERR_DIM_MISMATCH;
        }
    } else {
        st = rose_scaler_fit(&e->scaler, e->bank.features, e->bank.labels, e->bank.splits,
                              e->bank.num_samples, (uint16_t)e->bank.feat_dim, e->include_aug, 1);
        if (st != ROSE_OK) {
            rose_engine_free(e);
            return st;
        }
    }

    st = sl_init(&e->seq);
    if (st != ROSE_OK) {
        rose_engine_free(e);
        return st;
    }
    for (i = 0; i < e->bank.num_samples; ++i) {
        SampleRecord rec;
        rec.sample_id = e->bank.sample_ids[i];
        rec.feat_row = i;
        rec.feat_dim = (uint16_t)e->bank.feat_dim;
        rec.split_id = e->bank.splits[i];
        rec.true_label = e->bank.labels[i];
        st = sl_push(&e->seq, rec);
        if (st != ROSE_OK) {
            rose_engine_free(e);
            return st;
        }
    }

    {
        /* 64-bit need + doubling overflow guard (bucket_count is uint32_t). */
        uint64_t need = (uint64_t)e->bank.num_samples * 2u + 1u;
        while ((uint64_t)bucket_count < need) {
            if (bucket_count > UINT32_MAX / 2u) {
                rose_engine_free(e);
                return ROSE_ERR_OUT_OF_MEMORY;
            }
            bucket_count *= 2u;
        }
    }
    if (bucket_count < ROSE_HASH_DEFAULT_BUCKETS) {
        bucket_count = ROSE_HASH_DEFAULT_BUCKETS;
    }
    st = hash_init(&e->hash, bucket_count, NULL);
    if (st != ROSE_OK) {
        rose_engine_free(e);
        return st;
    }
    for (i = 0; i < e->bank.num_samples; ++i) {
        st = hash_put(&e->hash, e->bank.sample_ids[i], i, NULL);
        if (st != ROSE_OK) {
            if (st == ROSE_ERR_DUPLICATE_KEY) {
                st = ROSE_ERR_DUPLICATE_KEY;
            }
            rose_engine_free(e);
            return st;
        }
    }

    for (i = 0; i < e->bank.num_samples; ++i) {
        if (e->bank.splits[i] == (uint8_t)ROSE_SPLIT_TRAIN_AUG) {
            n_aug += 1u;
        }
    }
    e->n_orig = e->bank.num_samples - n_aug;
    if (e->n_orig > 0 && n_aug > 0 && (n_aug % e->n_orig) == 0u) {
        e->aug_factor = 1u + n_aug / e->n_orig;
    } else {
        e->aug_factor = 1u;
    }

    st = engine_build_train_arrays(e);
    if (st != ROSE_OK) {
        rose_engine_free(e);
        return st;
    }
    e->tree_built = 0;
    *out_engine = e;
    return ROSE_OK;
}

void rose_engine_free(RoseEngine *engine) {
    if (engine == NULL) {
        return;
    }
    bank_free(&engine->bank);
    rose_scaler_free(&engine->scaler);
    bt_free(&engine->tree);
    hash_free(&engine->hash);
    sl_free(&engine->seq);
    free(engine->train_bank_rows);
    free(engine->train_sample_ids);
    free(engine->train_labels);
    free(engine->train_features_scaled);
    free(engine);
}

uint32_t rose_engine_feat_dim(const RoseEngine *engine) {
    return engine != NULL ? engine->feat_dim : 0u;
}
uint32_t rose_engine_n_train(const RoseEngine *engine) {
    return engine != NULL ? engine->n_train : 0u;
}
uint32_t rose_engine_n_bank(const RoseEngine *engine) {
    return engine != NULL ? engine->bank.num_samples : 0u;
}
uint32_t rose_engine_n_orig(const RoseEngine *engine) {
    return engine != NULL ? engine->n_orig : 0u;
}
uint32_t rose_engine_aug_factor(const RoseEngine *engine) {
    return engine != NULL ? engine->aug_factor : 0u;
}
uint32_t rose_engine_leaf_size(const RoseEngine *engine) {
    return engine != NULL ? engine->leaf_size : 0u;
}
const FeatureBank *rose_engine_bank(const RoseEngine *engine) {
    return engine != NULL ? &engine->bank : NULL;
}
const FeatureScaler *rose_engine_scaler(const RoseEngine *engine) {
    return engine != NULL ? &engine->scaler : NULL;
}
const MetricBallTree *rose_engine_tree(const RoseEngine *engine) {
    return engine != NULL ? &engine->tree : NULL;
}
const uint32_t *rose_engine_train_rows(const RoseEngine *engine) {
    return engine != NULL ? engine->train_bank_rows : NULL;
}
const uint32_t *rose_engine_train_sample_ids(const RoseEngine *engine) {
    return engine != NULL ? engine->train_sample_ids : NULL;
}
const uint8_t *rose_engine_train_labels(const RoseEngine *engine) {
    return engine != NULL ? engine->train_labels : NULL;
}
const float *rose_engine_train_scaled(const RoseEngine *engine) {
    return engine != NULL ? engine->train_features_scaled : NULL;
}
const uint32_t *rose_engine_train_class_counts(const RoseEngine *engine) {
    return engine != NULL ? engine->train_class_counts : NULL;
}
const SampleHashIndex *rose_engine_hash(const RoseEngine *engine) {
    return engine != NULL ? &engine->hash : NULL;
}
const SampleSeqList *rose_engine_seq(const RoseEngine *engine) {
    return engine != NULL ? &engine->seq : NULL;
}

int rose_engine_lookup_sample(const RoseEngine *engine, uint32_t sample_id, uint32_t *out_bank_row) {
    if (engine == NULL) {
        return ROSE_ERR_INVALID_ARG;
    }
    return hash_get(&engine->hash, sample_id, out_bank_row, NULL);
}

int rose_engine_transform_one(const RoseEngine *engine, const float *raw_vec, float *out_vec) {
    if (engine == NULL) {
        return ROSE_ERR_INVALID_ARG;
    }
    return rose_scaler_transform_one(&engine->scaler, raw_vec, out_vec, NULL);
}

int rose_engine_ensure_balltree(RoseEngine *engine, double *out_build_ms) {
    int st;
    double t0;
    if (engine == NULL) {
        return ROSE_ERR_INVALID_ARG;
    }
    if (engine->tree_built) {
        if (out_build_ms != NULL) {
            *out_build_ms = 0.0;
        }
        return ROSE_OK;
    }
    t0 = rose_monotonic_ms();
    st = bt_build(&engine->tree, engine->train_features_scaled, engine->train_sample_ids,
                   engine->train_labels, engine->n_train, (uint16_t)engine->feat_dim, engine->leaf_size);
    if (st != ROSE_OK) {
        return st;
    }
    /* Remap tree perm entries from train-array index to bank row index so neighbor
     * HeapItem.row_idx is consistent across every retrieval backend. */
    {
        uint32_t i;
        for (i = 0; i < engine->tree.n_samples; ++i) {
            uint32_t ti = engine->tree.perm[i];
            if (ti < engine->n_train) {
                engine->tree.perm[i] = engine->train_bank_rows[ti];
            }
        }
    }
    engine->tree_built = 1;
    if (out_build_ms != NULL) {
        *out_build_ms = rose_monotonic_ms() - t0;
    }
    return ROSE_OK;
}

int rose_engine_verify_triangle_tree(RoseEngine *engine) {
    int st;
    if (engine == NULL) {
        return ROSE_ERR_INVALID_ARG;
    }
    st = rose_engine_ensure_balltree(engine, NULL);
    if (st != ROSE_OK) {
        return st;
    }
    return bt_verify_invariants(&engine->tree) ? ROSE_OK : ROSE_ERR_INVARIANT;
}

int rose_engine_to_scaled_bank(RoseEngine *engine) {
    /* placeholder for symmetry: features in bank itself are not overwritten */
    if (engine == NULL) {
        return ROSE_ERR_INVALID_ARG;
    }
    return ROSE_OK;
}

int rose_classify_from_neighbors(const HeapItem *sorted, uint32_t count,
                                  const uint32_t class_counts[ROSE_NUM_CLASSES], uint32_t n_train,
                                  double beta, RosePredictResult *result) {
    uint32_t c;
    uint32_t r;
    double pi[ROSE_NUM_CLASSES];
    double max_score = -1.0;
    int cand[ROSE_NUM_CLASSES];
    int ncand = 0;
    double min_dsum = 0.0;
    int cand2[ROSE_NUM_CLASSES];
    int ncand2 = 0;
    int winner = -1;

    if (sorted == NULL || class_counts == NULL || result == NULL || count == 0 || n_train == 0) {
        return ROSE_ERR_INVALID_ARG;
    }
    for (c = 0; c < ROSE_NUM_CLASSES; ++c) {
        result->score[c] = 0.0;
        result->votes[c] = 0u;
        result->dist_sum[c] = 0.0;
        if (class_counts[c] > 0) {
            double ratio = (double)n_train / (5.0 * (double)class_counts[c]);
            pi[c] = (beta == 0.0) ? 1.0 : pow(ratio, beta);
        } else {
            pi[c] = 1.0;
        }
    }
    for (r = 0; r < count; ++r) {
        uint32_t y = (uint32_t)sorted[r].label;
        double d = sorted[r].dist;
        if (y >= ROSE_NUM_CLASSES) {
            return ROSE_ERR_INVALID_ARG;
        }
        result->score[y] += pi[y] / (d * d + 1e-6);
        result->votes[y] += 1u;
        result->dist_sum[y] += d; /* true Euclidean distance, never squared sum */
    }
    for (c = 0; c < ROSE_NUM_CLASSES; ++c) {
        if (result->votes[c] > 0u && result->score[c] > max_score) {
            max_score = result->score[c];
        }
    }
    for (c = 0; c < ROSE_NUM_CLASSES; ++c) {
        if (result->votes[c] > 0u && result->score[c] >= max_score - ROSE_TIE_TOL) {
            cand[ncand++] = (int)c;
        }
    }
    if (ncand == 1) {
        winner = cand[0];
        result->tie_break_level = 1;
    } else {
        int i;
        min_dsum = result->dist_sum[cand[0]];
        for (i = 1; i < ncand; ++i) {
            if (result->dist_sum[cand[i]] < min_dsum) {
                min_dsum = result->dist_sum[cand[i]];
            }
        }
        for (i = 0; i < ncand; ++i) {
            if (result->dist_sum[cand[i]] <= min_dsum + ROSE_TIE_TOL) {
                cand2[ncand2++] = cand[i];
            }
        }
        if (ncand2 == 1) {
            winner = cand2[0];
            result->tie_break_level = 2;
        } else {
            winner = cand2[0];
            result->tie_break_level = 3;
        }
    }
    result->pred_label = winner;
    return ROSE_OK;
}

int rose_classify_equal_vote(const HeapItem *sorted, uint32_t count, RosePredictResult *result) {
    uint32_t c;
    uint32_t r;
    uint32_t max_votes = 0;
    int cand[ROSE_NUM_CLASSES];
    int ncand = 0;
    double min_dsum = 0.0;
    int cand2[ROSE_NUM_CLASSES];
    int ncand2 = 0;
    int winner = -1;
    if (sorted == NULL || result == NULL || count == 0) {
        return ROSE_ERR_INVALID_ARG;
    }
    for (c = 0; c < ROSE_NUM_CLASSES; ++c) {
        result->score[c] = 0.0;
        result->votes[c] = 0u;
        result->dist_sum[c] = 0.0;
    }
    for (r = 0; r < count; ++r) {
        uint32_t y = (uint32_t)sorted[r].label;
        if (y >= ROSE_NUM_CLASSES) {
            return ROSE_ERR_INVALID_ARG;
        }
        result->votes[y] += 1u;
        result->dist_sum[y] += sorted[r].dist;
        result->score[y] += 1.0;
    }
    for (c = 0; c < ROSE_NUM_CLASSES; ++c) {
        if (result->votes[c] > max_votes) {
            max_votes = result->votes[c];
        }
    }
    for (c = 0; c < ROSE_NUM_CLASSES; ++c) {
        if (result->votes[c] > 0u && result->votes[c] == max_votes) {
            cand[ncand++] = (int)c;
        }
    }
    if (ncand == 1) {
        winner = cand[0];
        result->tie_break_level = 1;
    } else {
        int i;
        min_dsum = result->dist_sum[cand[0]];
        for (i = 1; i < ncand; ++i) {
            if (result->dist_sum[cand[i]] < min_dsum) {
                min_dsum = result->dist_sum[cand[i]];
            }
        }
        for (i = 0; i < ncand; ++i) {
            if (result->dist_sum[cand[i]] <= min_dsum + ROSE_TIE_TOL) {
                cand2[ncand2++] = cand[i];
            }
        }
        if (ncand2 == 1) {
            winner = cand2[0];
            result->tie_break_level = 2;
        } else {
            winner = cand2[0];
            result->tie_break_level = 3;
        }
    }
    result->pred_label = winner;
    return ROSE_OK;
}

typedef struct {
    RoseTraceSink *sink;
    const HeapItem *last_item;
    int changed;
    uint32_t heap_size;
    uint32_t capacity;
    HeapItem root;
} HeapTraceContext;

static void heap_trace_callback(void *user, const HeapItem *item, int changed, uint32_t heap_size,
                                 uint32_t capacity, const HeapItem *root) {
    HeapTraceContext *ctx = (HeapTraceContext *)user;
    if (ctx != NULL && ctx->sink != NULL && ctx->sink->on_heap_change != NULL) {
        ctx->sink->on_heap_change(ctx->sink->user, item, changed, heap_size, capacity, root);
    }
}

typedef struct {
    RoseTraceSink *sink;
} BtTraceBridge;

static void bt_trace_callback(void *user, uint32_t node_id, double center_dist, double lower_bound, double tau,
                               const char *action, uint32_t annular_pruned, uint32_t count, uint8_t is_leaf) {
    BtTraceBridge *br = (BtTraceBridge *)user;
    if (br != NULL && br->sink != NULL && br->sink->on_ballnode != NULL) {
        br->sink->on_ballnode(br->sink->user, node_id, center_dist, lower_bound, tau, action, annular_pruned,
                               count, is_leaf);
    }
}

int rose_engine_predict_vector_traced(RoseEngine *engine, const float *raw_vec, uint16_t dim, uint32_t k,
                                       double beta, RoseRetrievalMode mode, RosePredictResult *result,
                                       HeapItem *neighbors, uint32_t cap, RoseTraceSink *sink) {
    int st = ROSE_OK;
    OpsCounter ops;
    float *q_scaled = NULL;
    TopKMaxHeap heap;
    HeapItem *sorted = NULL;
    uint32_t k_eff;
    uint32_t i;

    if (engine == NULL || raw_vec == NULL || result == NULL) {
        return ROSE_ERR_INVALID_ARG;
    }
    memset(result, 0, sizeof(*result));
    if (dim != (uint16_t)engine->feat_dim) {
        return ROSE_ERR_DIM_MISMATCH;
    }
    if (k == 0) {
        return ROSE_ERR_INVALID_ARG;
    }
    memset(&ops, 0, sizeof(ops));
    q_scaled = (float *)malloc((size_t)engine->feat_dim * sizeof(float));
    if (q_scaled == NULL) {
        return ROSE_ERR_OUT_OF_MEMORY;
    }
    st = rose_scaler_transform_one(&engine->scaler, raw_vec, q_scaled, &ops);
    if (st != ROSE_OK) {
        free(q_scaled);
        return st;
    }
    k_eff = k < engine->n_train ? k : engine->n_train;
    st = heap_init(&heap, k_eff);
    if (st != ROSE_OK) {
        free(q_scaled);
        return st;
    }
    sorted = (HeapItem *)malloc((size_t)k_eff * sizeof(HeapItem));
    if (sorted == NULL) {
        heap_free(&heap);
        free(q_scaled);
        return ROSE_ERR_OUT_OF_MEMORY;
    }

    if (mode == RETRIEVAL_LINEAR_HEAP) {
        HeapTraceContext tctx;
        memset(&tctx, 0, sizeof(tctx));
        tctx.sink = sink;
        for (i = 0; i < engine->n_train; ++i) {
            HeapItem item;
            int changed;
            item.sample_id = engine->train_sample_ids[i];
            item.row_idx = engine->train_bank_rows[i];
            item.label = engine->train_labels[i];
            item.dist = rose_l2_distance(q_scaled, engine->train_features_scaled + (size_t)i * engine->feat_dim,
                                          (uint16_t)engine->feat_dim, &ops);
            changed = heap_offer(&heap, &item, &ops);
            if (changed < 0) {
                st = changed;
                break;
            }
            if (sink != NULL && sink->on_heap_change != NULL && changed == 1) {
                if (heap.size > 0) {
                    tctx.root = heap.items[0];
                }
                heap_trace_callback(&tctx, &item, changed, heap.size, heap.capacity,
                                     heap.size > 0 ? &heap.items[0] : NULL);
            }
        }
    } else if (mode == RETRIEVAL_BALLTREE_HEAP) {
        BtTraceBridge br;
        BtTrace trace;
        st = rose_engine_ensure_balltree(engine, NULL);
        if (st == ROSE_OK) {
            br.sink = sink;
            memset(&trace, 0, sizeof(trace));
            trace.user = &br;
            trace.on_node = (sink != NULL) ? bt_trace_callback : NULL;
            st = bt_knn_search_traced(&engine->tree, q_scaled, k_eff, &heap, &ops, &trace);
        }
    } else if (mode == RETRIEVAL_LINEAR_FULLSORT) {
        HeapItem *all = (HeapItem *)malloc((size_t)engine->n_train * sizeof(HeapItem));
        if (all == NULL) {
            st = ROSE_ERR_OUT_OF_MEMORY;
        } else {
            for (i = 0; i < engine->n_train; ++i) {
                all[i].sample_id = engine->train_sample_ids[i];
                all[i].row_idx = engine->train_bank_rows[i];
                all[i].label = engine->train_labels[i];
                all[i].dist = rose_l2_distance(q_scaled,
                                                engine->train_features_scaled + (size_t)i * engine->feat_dim,
                                                (uint16_t)engine->feat_dim, &ops);
            }
            {
                int got = topk_full_sort(all, engine->n_train, k_eff, sorted, &ops);
                if (got < 0) {
                    st = got;
                } else {
                    heap.size = (uint32_t)got;
                    for (i = 0; i < (uint32_t)got; ++i) {
                        /* sorted is ascending (best first); reverse gives a valid max-heap (worst at root) */
                        heap.items[i] = sorted[(uint32_t)got - 1u - i];
                    }
                }
            }
            free(all);
        }
    } else {
        st = ROSE_ERR_INVALID_ARG;
    }

    if (st == ROSE_OK) {
        int got = heap_extract_sorted(&heap, sorted, &ops);
        if (got < 0) {
            st = got;
        } else {
            uint32_t count = (uint32_t)got;
            st = rose_classify_from_neighbors(sorted, count, engine->train_class_counts, engine->n_train, beta,
                                              result);
            if (st == ROSE_OK) {
                uint32_t ncopy = count < cap ? count : cap;
                if (neighbors != NULL && ncopy > 0) {
                    memcpy(neighbors, sorted, (size_t)ncopy * sizeof(HeapItem));
                }
                result->k_requested = k;
                result->k_used = count;
                result->beta = beta;
                result->feat_dim = dim;
                result->mode = mode;
                result->ops = ops;
                result->ops.extra_bytes = (size_t)k_eff * sizeof(HeapItem) * 2u;
            }
        }
    }
    free(sorted);
    heap_free(&heap);
    free(q_scaled);
    return st;
}

int rose_engine_predict_vector(RoseEngine *engine, const float *raw_vec, uint16_t dim, uint32_t k,
                                double beta, RoseRetrievalMode mode, RosePredictResult *result,
                                HeapItem *neighbors, uint32_t cap) {
    return rose_engine_predict_vector_traced(engine, raw_vec, dim, k, beta, mode, result, neighbors, cap, NULL);
}
