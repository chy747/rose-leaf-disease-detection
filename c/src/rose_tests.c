#include "rose_tests.h"

#include <math.h>
#include <stdlib.h>
#include <string.h>

#include "rose_bank.h"
#include "rose_balltree.h"
#include "rose_engine.h"
#include "rose_graph.h"
#include "rose_hash.h"
#include "rose_heap.h"
#include "rose_scaler.h"
#include "rose_seqlist.h"
#include "rose_types.h"
#include "rose_util.h"

/* ------------------------------------------------------------------------- */
/* Tiny test framework                                                      */
/* ------------------------------------------------------------------------- */
typedef struct {
    FILE *out;
    int total;
    int passed;
    int failed;
    int first;
} TestCtx;

static void t_record(TestCtx *ctx, const char *group, const char *name, int ok, const char *detail) {
    ctx->total += 1;
    if (ok) {
        ctx->passed += 1;
    } else {
        ctx->failed += 1;
    }
    if (!ctx->first) {
        fputc(',', ctx->out);
    }
    ctx->first = 0;
    fputs("{\"group\":", ctx->out);
    rose_json_write_string(ctx->out, group);
    fputs(",\"name\":", ctx->out);
    rose_json_write_string(ctx->out, name);
    fprintf(ctx->out, ",\"passed\":%s,\"detail\":", ok ? "true" : "false");
    rose_json_write_string(ctx->out, detail != NULL ? detail : "");
    fputc('}', ctx->out);
}

static char *read_stream_to_string(FILE *fp) {
    long sz;
    char *buf;
    fflush(fp);
    fseek(fp, 0, SEEK_END);
    sz = ftell(fp);
    fseek(fp, 0, SEEK_SET);
    if (sz < 0) {
        return NULL;
    }
    buf = (char *)malloc((size_t)sz + 1u);
    if (buf == NULL) {
        return NULL;
    }
    if (sz > 0 && fread(buf, 1, (size_t)sz, fp) != (size_t)sz) {
        free(buf);
        return NULL;
    }
    buf[sz] = '\0';
    return buf;
}

static uint32_t lcg_next(uint32_t *state) {
    *state = (*state) * 1664525u + 1013904223u;
    return *state;
}

static double lcg_uniform(uint32_t *state, double lo, double hi) {
    uint32_t r = lcg_next(state);
    double u = (double)(r >> 8) / (double)(1u << 24);
    return lo + (hi - lo) * u;
}

static void put_u32_le(uint8_t *p, uint32_t v) {
    p[0] = (uint8_t)(v & 0xffu);
    p[1] = (uint8_t)((v >> 8) & 0xffu);
    p[2] = (uint8_t)((v >> 16) & 0xffu);
    p[3] = (uint8_t)((v >> 24) & 0xffu);
}

static int write_test_bank_file(const char *path, uint32_t track_id, uint32_t n, uint32_t dim,
                                 const uint32_t *ids, const float *feats, const int8_t *labels,
                                 const uint8_t *splits) {
    uint8_t header[64];
    FILE *f;
    memset(header, 0, sizeof(header));
    memcpy(header, "ROSEFEAT", 8);
    put_u32_le(header + 8, 2u);
    put_u32_le(header + 12, track_id);
    put_u32_le(header + 16, n);
    put_u32_le(header + 20, dim);
    put_u32_le(header + 24, 1u);
    f = fopen(path, "wb");
    if (f == NULL) {
        return 0;
    }
    if (fwrite(header, 1, sizeof(header), f) != sizeof(header) ||
        fwrite(ids, sizeof(uint32_t), n, f) != n ||
        fwrite(feats, sizeof(float), (size_t)n * dim, f) != (size_t)n * dim ||
        fwrite(labels, sizeof(int8_t), n, f) != n ||
        fwrite(splits, sizeof(uint8_t), n, f) != n) {
        fclose(f);
        return 0;
    }
    fclose(f);
    return 1;
}

/* Run one A-E heap simulation. */
static int ae_run_case(uint32_t k, double e_dist, HeapItem after_rounds[5][3], uint32_t after_sizes[5],
                        HeapItem sorted_out[5], uint32_t *sorted_n, RosePredictResult *res) {
    TopKMaxHeap h;
    float coords[5][2];
    uint32_t ids[5] = {1001u, 1002u, 1003u, 1004u, 1005u};
    uint8_t labels[5] = {0u, 1u, 3u, 1u, 0u};
    float query[2] = {0.0f, 0.0f};
    int i;
    if (heap_init(&h, k) != ROSE_OK) {
        return 0;
    }
    coords[0][0] = 4.0f;
    coords[0][1] = 0.0f;
    coords[1][0] = 0.0f;
    coords[1][1] = 2.0f;
    coords[2][0] = 1.0f;
    coords[2][1] = 0.0f;
    coords[3][0] = 0.0f;
    coords[3][1] = -1.0f;
    coords[4][0] = (float)e_dist;
    coords[4][1] = 0.0f;
    for (i = 0; i < 5; ++i) {
        HeapItem item;
        uint32_t j;
        item.sample_id = ids[i];
        item.row_idx = (uint32_t)i;
        item.label = labels[i];
        item.dist = rose_l2_distance(coords[i], query, 2, NULL);
        (void)heap_offer(&h, &item, NULL);
        after_sizes[i] = h.size;
        for (j = 0; j < h.size && j < 3u; ++j) {
            after_rounds[i][j] = h.items[j];
        }
    }
    {
        int got = heap_extract_sorted(&h, sorted_out, NULL);
        if (got < 0) {
            heap_free(&h);
            return 0;
        }
        *sorted_n = (uint32_t)got;
    }
    if (rose_classify_equal_vote(sorted_out, *sorted_n, res) != ROSE_OK) {
        heap_free(&h);
        return 0;
    }
    heap_free(&h);
    return 1;
}

static int heap_array_matches(const HeapItem *arr, uint32_t size, const uint32_t *exp_ids,
                               const double *exp_dists, uint32_t exp_size) {
    uint32_t i;
    if (size != exp_size) {
        return 0;
    }
    for (i = 0; i < size; ++i) {
        if (arr[i].sample_id != exp_ids[i]) {
            return 0;
        }
        if (fabs(arr[i].dist - exp_dists[i]) > 1e-9) {
            return 0;
        }
    }
    return 1;
}

/* Reference linear top-K used by ball-tree equivalence tests. */
static int topk_linear_ref(const float *feats, const uint32_t *ids, const uint8_t *labels, uint32_t n,
                            uint16_t dim, const float *q, uint32_t k, HeapItem *out, uint32_t *out_n) {
    TopKMaxHeap h;
    uint32_t i;
    int got;
    if (heap_init(&h, k) != ROSE_OK) {
        return 0;
    }
    for (i = 0; i < n; ++i) {
        HeapItem item;
        item.sample_id = ids[i];
        item.row_idx = i;
        item.label = labels[i];
        item.dist = rose_l2_distance(q, feats + (size_t)i * dim, dim, NULL);
        (void)heap_offer(&h, &item, NULL);
    }
    got = heap_extract_sorted(&h, out, NULL);
    heap_free(&h);
    if (got < 0) {
        return 0;
    }
    *out_n = (uint32_t)got;
    return 1;
}

static int heap_results_equal(const HeapItem *a, uint32_t na, const HeapItem *b, uint32_t nb) {
    uint32_t i;
    if (na != nb) {
        return 0;
    }
    for (i = 0; i < na; ++i) {
        if (a[i].sample_id != b[i].sample_id) {
            return 0;
        }
        if (fabs(a[i].dist - b[i].dist) > 1e-12) {
            return 0;
        }
    }
    return 1;
}

/* ------------------------------------------------------------------------- */
/* Tests: label_map                                                         */
/* ------------------------------------------------------------------------- */
static void run_label_map_tests(TestCtx *ctx) {
    int ok = 1;
    ok = ok && strcmp(label_en(0), "Black Spot") == 0;
    ok = ok && strcmp(label_en(1), "Downy Mildew") == 0;
    ok = ok && strcmp(label_en(2), "Dry Leaf") == 0;
    ok = ok && strcmp(label_en(3), "Healthy Leaf") == 0;
    ok = ok && strcmp(label_en(4), "Insect Hole") == 0;
    ok = ok && strcmp(label_en(-1), "UNKNOWN") == 0;
    ok = ok && strcmp(label_en(5), "UNKNOWN") == 0;
    ok = ok && strcmp(label_cn(0), "黑斑病") == 0;
    ok = ok && strcmp(label_cn(1), "霜霉病") == 0;
    ok = ok && strcmp(label_cn(2), "干叶") == 0;
    ok = ok && strcmp(label_cn(3), "健康叶") == 0;
    ok = ok && strcmp(label_cn(4), "虫孔") == 0;
    ok = ok && strcmp(label_cn(-1), "未知") == 0;
    ok = ok && strcmp(label_cn(99), "未知") == 0;
    t_record(ctx, "label_map", "label_map_normal_and_out_of_range", ok,
             "0..4 EN/CN correct; -1/5/99 -> UNKNOWN/未知");

    ok = 1;
    ok = ok && label_from_en("Black Spot") == 0;
    ok = ok && label_from_en("black spot") == 0;
    ok = ok && label_from_en("  Black   Sport  ") == 0;
    ok = ok && label_from_en("BLACK SPORT") == 0;
    ok = ok && label_from_en("Downy Mildew") == 1;
    ok = ok && label_from_en("dry_leaf") == 2;
    ok = ok && label_from_en("Healthy-Leaf") == 3;
    ok = ok && label_from_en("Insect Hole") == 4;
    ok = ok && label_from_en("Unknown Weed") == -1;
    ok = ok && label_from_en(NULL) == -1;
    t_record(ctx, "label_map", "label_from_en_alias", ok,
             "Black Sport/black spot/dry_leaf/Healthy-Leaf etc mapped; unknown -> -1");
}

/* ------------------------------------------------------------------------- */
/* Tests: confusion_matrix                                                  */
/* ------------------------------------------------------------------------- */
static void run_cm_tests(TestCtx *ctx) {
    int cm[ROSE_NUM_CLASSES][ROSE_NUM_CLASSES];
    int ok = 1;
    int st;
    double acc;
    cm_zero(cm);
    ok = ok && cm_total(cm) == 0 && cm_correct(cm) == 0 && cm_accuracy(cm) == 0.0;
    st = cm_add(cm, 0, 0);
    ok = ok && st == ROSE_OK;
    st = cm_add(cm, 0, 1);
    ok = ok && st == ROSE_OK;
    st = cm_add(cm, 2, 2);
    ok = ok && st == ROSE_OK;
    st = cm_add(cm, 4, 4);
    ok = ok && st == ROSE_OK;
    st = cm_add(cm, 5, 0);
    ok = ok && st == ROSE_ERR_INVALID_ARG;
    st = cm_add(cm, -1, 0);
    ok = ok && st == ROSE_ERR_INVALID_ARG;
    st = cm_add(cm, 0, 9);
    ok = ok && st == ROSE_ERR_INVALID_ARG;
    ok = ok && cm_total(cm) == 4 && cm_correct(cm) == 3;
    acc = cm_accuracy(cm);
    ok = ok && fabs(acc - 0.75) < 1e-12;
    {
        char detail[256];
        snprintf(detail, sizeof(detail), "total=%d correct=%d accuracy=%.6f invalid_add_rejected=%d",
                 cm_total(cm), cm_correct(cm), acc, st == ROSE_ERR_INVALID_ARG);
        t_record(ctx, "confusion_matrix", "cm_zero_add_bounds_accuracy", ok, detail);
    }

    /* CSV export + read back */
    {
        const char *tmp = "rose_test_cm_tmp.csv";
        int file_ok = 1;
        FILE *f = fopen(tmp, "wb");
        ok = (cm_export_csv(cm, tmp) == ROSE_OK);
        if (ok && f != NULL) {
            char line[512];
            fclose(f);
            f = fopen(tmp, "rb");
            if (f != NULL) {
                if (fgets(line, sizeof(line), f) == NULL || strstr(line, "true_label") == NULL) {
                    file_ok = 0;
                }
                if (fgets(line, sizeof(line), f) == NULL || strstr(line, "0,Black Spot,黑斑病,1,1,0,0,0,2") == NULL) {
                    file_ok = 0;
                }
                fclose(f);
            } else {
                file_ok = 0;
            }
        } else {
            file_ok = 0;
        }
        remove(tmp);

        /* filter pair printing */
        {
            uint32_t ids[4] = {101u, 102u, 103u, 104u};
            int8_t tl[4] = {0, 0, 2, 0};
            int8_t pl[4] = {1, 0, 1, 1};
            FILE *tf = rose_tmpfile();
            char *dump = NULL;
            int filter_ok = 0;
            if (tf != NULL) {
                filter_ok = (cm_filter_pair_print(cm, 0, 1, ids, tl, pl, 4u, tf) == ROSE_OK);
                dump = read_stream_to_string(tf);
                fclose(tf);
            }
            if (dump == NULL || strstr(dump, "101") == NULL || strstr(dump, "104") == NULL ||
                strstr(dump, "matched = 2") == NULL) {
                filter_ok = 0;
            }
            if (dump != NULL && strstr(dump, "102") != NULL) {
                filter_ok = 0;
            }
            free(dump);
            ok = ok && file_ok && filter_ok;
            t_record(ctx, "confusion_matrix", "cm_csv_export_and_filter_pair", ok,
                     "exported 6 CSV lines; filter pair (0,1) matched sample ids 101, 104 only");
        }
    }
}

/* ------------------------------------------------------------------------- */
/* Tests: SampleSeqList                                                     */
/* ------------------------------------------------------------------------- */
static void run_seqlist_tests(TestCtx *ctx) {
    SampleSeqList sl;
    int st = sl_init(&sl);
    int ok = (st == ROSE_OK);
    uint32_t i;
    uint32_t idx = 0;
    OpsCounter ops;
    memset(&ops, 0, sizeof(ops));
    ok = ok && sl.capacity == ROSE_SEQLIST_INIT_CAPACITY && sl.size == 0;
    for (i = 0; i < 100u; ++i) {
        SampleRecord rec;
        rec.sample_id = i + 1u;
        rec.feat_row = i;
        rec.feat_dim = 256u;
        rec.split_id = (i % 2u == 0u) ? (uint8_t)ROSE_SPLIT_TRAIN_ORIG : (uint8_t)ROSE_SPLIT_TRAIN_AUG;
        rec.true_label = (int8_t)(i % 5u);
        if (sl_push(&sl, rec) != ROSE_OK) {
            ok = 0;
        }
    }
    ok = ok && sl.size == 100u && sl.capacity >= 128u;
    ok = ok && sl.class_counts_orig[0] == 10u && sl.class_counts_aug[0] == 10u;
    ok = ok && sl_verify(&sl) == 1;
    ok = ok && sl_find_linear(&sl, 50u, &idx, &ops) == ROSE_OK && idx == 49u && ops.comparisons == 50u;
    memset(&ops, 0, sizeof(ops));
    ok = ok && sl_find_linear(&sl, 999u, &idx, &ops) == ROSE_ERR_NOT_FOUND && ops.comparisons == 100u;
    {
        SampleRecord out;
        ok = ok && sl_get(&sl, 10u, &out) == ROSE_OK && out.sample_id == 11u;
        ok = ok && sl_get(&sl, 100u, &out) == ROSE_ERR_NOT_FOUND;
    }
    {
        char detail[256];
        snprintf(detail, sizeof(detail), "size=%u capacity=%u orig0=%u aug0=%u find50_cmp=%u",
                 sl.size, sl.capacity, sl.class_counts_orig[0], sl.class_counts_aug[0], 50u);
        t_record(ctx, "SampleSeqList", "seqlist_growth_linear_find_counts", ok, detail);
    }
    sl_free(&sl);
}

/* ------------------------------------------------------------------------- */
/* Tests: distance                                                          */
/* ------------------------------------------------------------------------- */
static void run_distance_tests(TestCtx *ctx) {
    float a[2] = {0.0f, 0.0f};
    float b[2] = {3.0f, 4.0f};
    OpsCounter ops;
    double d;
    memset(&ops, 0, sizeof(ops));
    d = rose_l2_distance(a, b, 2, &ops);
    t_record(ctx, "distance", "rose_l2_distance_exact_sqrt",
             fabs(d - 5.0) < 1e-12 && ops.dist_calcs == 1u,
             "d((0,0),(3,4)) = 5.0, ops.dist_calcs = 1");
}

/* ------------------------------------------------------------------------- */
/* Tests: FeatureScaler                                                     */
/* ------------------------------------------------------------------------- */
static void run_scaler_tests(TestCtx *ctx) {
    /* 3 dims: dim0 informative, dim1 informative, dim2 constant (zero variance) */
    enum { N = 8, D = 3 };
    float feats[N][D] = {
        {1.0f, 1.0f, 7.0f}, {2.0f, 1.5f, 7.0f}, /* TRAIN_ORIG label 0 */
        {5.0f, 2.0f, 7.0f}, {6.0f, 2.5f, 7.0f}, /* TRAIN_ORIG label 1 */
        {1.5f, 1.2f, 7.0f},                      /* TRAIN_AUG  label 0 */
        {5.5f, 2.2f, 7.0f},                      /* TRAIN_AUG  label 1 */
        {100.0f, -50.0f, 7.0f},                  /* VAL label 0 */
        {-200.0f, 300.0f, 7.0f}                  /* TEST label 1 */
    };
    int8_t labels[N] = {0, 0, 1, 1, 0, 1, 0, 1};
    uint8_t splits[N] = {(uint8_t)ROSE_SPLIT_TRAIN_ORIG, (uint8_t)ROSE_SPLIT_TRAIN_ORIG,
                           (uint8_t)ROSE_SPLIT_TRAIN_ORIG, (uint8_t)ROSE_SPLIT_TRAIN_ORIG,
                           (uint8_t)ROSE_SPLIT_TRAIN_AUG, (uint8_t)ROSE_SPLIT_TRAIN_AUG,
                           (uint8_t)ROSE_SPLIT_VAL, (uint8_t)ROSE_SPLIT_TEST};
    FeatureScaler s;
    FeatureScaler s2;
    int ok = 1;
    int st;
    float in[3] = {1.0f, 1.0f, 1234.0f};
    float out[3] = {0, 0, 0};
    double norm;

    st = rose_scaler_fit(&s, &feats[0][0], labels, splits, N, D, 0, 1);
    ok = ok && st == ROSE_OK;
    ok = ok && s.train_class_counts[0] == 2u && s.train_class_counts[1] == 2u &&
         s.train_class_counts[2] == 0u;
    ok = ok && fabs(s.mean[0] - 3.5) < 1e-9 && fabs(s.mean[1] - 1.75) < 1e-9;
    ok = ok && fabs(s.inv_std[0] - (1.0 / sqrt(4.25))) < 1e-9;

    /* Change VAL/TEST only -> fitted parameters must be bit-identical */
    feats[6][0] = -999.0f;
    feats[7][1] = 999.0f;
    st = rose_scaler_fit(&s2, &feats[0][0], labels, splits, N, D, 0, 1);
    ok = ok && st == ROSE_OK && memcmp(s.mean, s2.mean, D * sizeof(double)) == 0 &&
         memcmp(s.inv_std, s2.inv_std, D * sizeof(double)) == 0 &&
         memcmp(s.fisher_weight, s2.fisher_weight, D * sizeof(double)) == 0;
    rose_scaler_free(&s2);
    t_record(ctx, "FeatureScaler", "scaler_fit_uses_only_train_rows", ok,
             "counts orig [2,2,0]; changing VAL/TEST leaves mean/inv_std/fisher_weight bit-identical");

    /* Zero-variance guard */
    ok = 1;
    ok = ok && s.inv_std[2] == 0.0;
    st = rose_scaler_transform_one(&s, in, out, NULL);
    ok = ok && st == ROSE_OK && out[2] == 0.0f;
    {
        float in2[3] = {-50.0f, 77.0f, -9999.0f};
        float out2[3] = {0, 0, 0};
        ok = ok && rose_scaler_transform_one(&s, in2, out2, NULL) == ROSE_OK && out2[2] == 0.0f;
    }
    t_record(ctx, "FeatureScaler", "scaler_zero_variance_guard", ok,
             "constant dim2: inv_std=0.0, z=0.0 for inputs 1234.0 and -9999.0");

    /* Fisher weights positive, arithmetic mean 1.0, L2 norm 1.0 */
    ok = 1;
    {
        double wsq_sum = 0.0;
        int j;
        for (j = 0; j < D; ++j) {
            ok = ok && (s.fisher_weight[j] > 0.0);
            wsq_sum += s.fisher_weight[j] * s.fisher_weight[j];
        }
        ok = ok && fabs(wsq_sum / D - 1.0) < 1e-9;
        norm = 0.0;
        for (j = 0; j < D; ++j) {
            norm += (double)out[j] * (double)out[j];
        }
        norm = sqrt(norm);
        ok = ok && fabs(norm - 1.0) < 1e-5;
    }
    {
        char detail[256];
        snprintf(detail, sizeof(detail), "weights=[%.6f,%.6f,%.6f] mean=1.0 out_norm=%.6f",
                 s.fisher_weight[0], s.fisher_weight[1], s.fisher_weight[2], norm);
        t_record(ctx, "FeatureScaler", "scaler_fisher_positive_mean1_and_l2_norm", ok, detail);
    }

    /* Save / load roundtrip */
    {
        const char *tmp = "rose_test_scaler_tmp.bin";
        FeatureScaler loaded;
        float out_loaded[3] = {0, 0, 0};
        ok = (rose_scaler_save(&s, tmp) == ROSE_OK);
        ok = ok && rose_scaler_load(&loaded, tmp) == ROSE_OK;
        ok = ok && loaded.dim == D && loaded.enable_fisher == 1u && loaded.l2_norm == 1u;
        ok = ok && loaded.train_class_counts[0] == 2u && loaded.train_class_counts[1] == 2u;
        ok = ok && rose_scaler_transform_one(&loaded, in, out_loaded, NULL) == ROSE_OK;
        ok = ok && memcmp(out, out_loaded, sizeof(float) * D) == 0;
        ok = ok && memcmp(loaded.mean, s.mean, D * sizeof(double)) == 0 &&
             memcmp(loaded.inv_std, s.inv_std, D * sizeof(double)) == 0 &&
             memcmp(loaded.fisher_weight, s.fisher_weight, D * sizeof(double)) == 0;
        rose_scaler_free(&loaded);
        remove(tmp);
        t_record(ctx, "FeatureScaler", "scaler_save_load_roundtrip", ok,
                 "ROSESCAL v2 header + arrays roundtrip; transform byte-identical");
    }
    rose_scaler_free(&s);
}

/* ------------------------------------------------------------------------- */
/* Tests: SampleHashIndex                                                   */
/* ------------------------------------------------------------------------- */
static size_t const_hash(uint32_t key, size_t bucket_count) {
    (void)key;
    (void)bucket_count;
    return 0;
}

static void run_hash_tests(TestCtx *ctx) {
    SampleHashIndex ht;
    uint32_t row = 0;
    OpsCounter ops;
    int ok = 1;
    memset(&ops, 0, sizeof(ops));

    ok = ok && hash_init(&ht, 8, NULL) == ROSE_OK;
    ok = ok && hash_get(&ht, 1u, &row, &ops) == ROSE_ERR_NOT_FOUND;
    ok = ok && hash_put(&ht, 10u, 0u, &ops) == ROSE_OK;
    ok = ok && hash_put(&ht, 11u, 1u, &ops) == ROSE_OK;
    ok = ok && hash_get(&ht, 10u, &row, &ops) == ROSE_OK && row == 0u;
    ok = ok && hash_get(&ht, 11u, &row, &ops) == ROSE_OK && row == 1u;
    ok = ok && hash_put(&ht, 10u, 99u, &ops) == ROSE_ERR_DUPLICATE_KEY;
    ok = ok && hash_get(&ht, 10u, &row, &ops) == ROSE_OK && row == 0u;
    ok = ok && hash_get(&ht, 99u, &row, &ops) == ROSE_ERR_NOT_FOUND;
    t_record(ctx, "SampleHashIndex", "hash_put_get_duplicate_missing", ok,
             "put 10/11, get hits, duplicate 10 -> ROSE_ERR_DUPLICATE_KEY, missing -> ROSE_ERR_NOT_FOUND");

    hash_free(&ht);
    ok = 1;
    ok = ok && hash_init(&ht, 8, const_hash) == ROSE_OK;
    ok = ok && hash_put(&ht, 1u, 100u, &ops) == ROSE_OK;
    ok = ok && hash_put(&ht, 2u, 200u, &ops) == ROSE_OK;
    ok = ok && hash_put(&ht, 3u, 300u, &ops) == ROSE_OK;
    ok = ok && ht.collision_count == 2u && ht.max_chain_len == 3u;
    ok = ok && hash_get(&ht, 1u, &row, &ops) == ROSE_OK && row == 100u;
    ok = ok && hash_get(&ht, 2u, &row, &ops) == ROSE_OK && row == 200u;
    ok = ok && hash_get(&ht, 3u, &row, &ops) == ROSE_OK && row == 300u;
    {
        char detail[256];
        snprintf(detail, sizeof(detail), "const_hash: bucket_count=%llu collision_count=%llu max_chain_len=%u",
                 (unsigned long long)ht.bucket_count, (unsigned long long)ht.collision_count, ht.max_chain_len);
        t_record(ctx, "SampleHashIndex", "hash_injected_const_collision_chain", ok, detail);
    }

    /* Deletion cases: chain order is 3 -> 2 -> 1 (prepend) */
    ok = 1;
    ok = ok && hash_delete(&ht, 3u, &ops) == ROSE_OK; /* head */
    ok = ok && hash_get(&ht, 3u, &row, &ops) == ROSE_ERR_NOT_FOUND;
    ok = ok && hash_get(&ht, 2u, &row, &ops) == ROSE_OK && row == 200u;
    ok = ok && hash_delete(&ht, 2u, &ops) == ROSE_OK; /* middle */
    ok = ok && hash_get(&ht, 2u, &row, &ops) == ROSE_ERR_NOT_FOUND;
    ok = ok && hash_get(&ht, 1u, &row, &ops) == ROSE_OK && row == 100u;
    ok = ok && hash_delete(&ht, 1u, &ops) == ROSE_OK; /* tail */
    ok = ok && hash_get(&ht, 1u, &row, &ops) == ROSE_ERR_NOT_FOUND;
    ok = ok && hash_delete(&ht, 77u, &ops) == ROSE_ERR_NOT_FOUND;
    ok = ok && ht.size == 0u;
    t_record(ctx, "SampleHashIndex", "hash_delete_head_middle_tail_missing", ok,
             "deleted head 3, middle 2, tail 1 from injected chain; remaining lookups correct; missing -> NOT_FOUND");
    hash_free(&ht);

    /* Rehash at load factor > 0.75 */
    ok = 1;
    ok = ok && hash_init(&ht, 4, NULL) == ROSE_OK;
    {
        uint32_t i;
        for (i = 1; i <= 20u; ++i) {
            if (hash_put(&ht, i, i * 10u, NULL) != ROSE_OK) {
                ok = 0;
            }
            if (hash_load_factor(&ht) > 0.75 && ht.bucket_count < 8u) {
                ok = 0;
            }
        }
        ok = ok && ht.size == 20u && ht.bucket_count >= 32u;
        for (i = 1; i <= 20u; ++i) {
            if (hash_get(&ht, i, &row, NULL) != ROSE_OK || row != i * 10u) {
                ok = 0;
            }
        }
    }
    {
        char detail[256];
        snprintf(detail, sizeof(detail), "20 keys from 4 buckets: bucket_count=%llu load=%.4f max_chain=%u",
                 (unsigned long long)ht.bucket_count, hash_load_factor(&ht), ht.max_chain_len);
        t_record(ctx, "SampleHashIndex", "hash_rehash_growth_all_hits", ok, detail);
    }
    hash_free(&ht);
}

/* ------------------------------------------------------------------------- */
/* Tests: TopKMaxHeap + A-E                                                 */
/* ------------------------------------------------------------------------- */
static void run_heap_tests(TestCtx *ctx) {
    TopKMaxHeap h;
    HeapItem items[5];
    HeapItem out[5];
    int ok = 1;
    int got;
    uint32_t i;

    ok = ok && heap_init(&h, 0) == ROSE_ERR_INVALID_ARG;
    ok = ok && heap_init(&h, 3) == ROSE_OK;
    /* A: dist 1 id 5 */
    items[0].dist = 1.0;
    items[0].sample_id = 5u;
    items[1].dist = 1.0;
    items[1].sample_id = 3u;
    items[2].dist = 1.0;
    items[2].sample_id = 7u;
    for (i = 0; i < 3u; ++i) {
        items[i].row_idx = i;
        items[i].label = 0u;
        ok = ok && heap_offer(&h, &items[i], NULL) == 1;
    }
    ok = ok && heap_verify_invariant(&h) == 1 && h.size == 3u;
    /* top/worst should be id 7 (equal dist, largest id) */
    ok = ok && h.items[0].sample_id == 7u;
    /* new equal-dist id 4 replaces 7 */
    items[3].dist = 1.0;
    items[3].sample_id = 4u;
    items[3].row_idx = 3;
    items[3].label = 0u;
    ok = ok && heap_offer(&h, &items[3], NULL) == 1;
    ok = ok && heap_verify_invariant(&h) == 1 && h.items[0].sample_id == 5u;
    /* new equal-dist id 6 rejected */
    items[4].dist = 1.0;
    items[4].sample_id = 6u;
    items[4].row_idx = 4;
    items[4].label = 0u;
    ok = ok && heap_offer(&h, &items[4], NULL) == 0;
    got = heap_extract_sorted(&h, out, NULL);
    ok = ok && got == 3;
    ok = ok && out[0].sample_id == 3u && out[1].sample_id == 4u && out[2].sample_id == 5u;
    t_record(ctx, "TopKMaxHeap", "heap_tie_order_and_extract_sorted", ok,
             "K=0 rejected; equal-dist keeps smaller ids [3,4,5]; sorted export asc; invariant ok");
    heap_free(&h);

    /* A-E standard e-dist = 2.0, K = 3 */
    {
        HeapItem rounds[5][3];
        uint32_t sizes[5];
        HeapItem sorted[5];
        uint32_t sn = 0;
        RosePredictResult res;
        memset(rounds, 0, sizeof(rounds));
        memset(&res, 0, sizeof(res));
        ok = ae_run_case(3u, 2.0, rounds, sizes, sorted, &sn, &res);
        {
            const uint32_t exp_ids[5][3] = {
                {1001u, 0u, 0u}, {1001u, 1002u, 0u}, {1001u, 1002u, 1003u},
                {1002u, 1004u, 1003u}, {1002u, 1004u, 1003u}};
            const double exp_d[5][3] = {
                {4.0, 0.0, 0.0}, {4.0, 2.0, 0.0}, {4.0, 2.0, 1.0},
                {2.0, 1.0, 1.0}, {2.0, 1.0, 1.0}};
            const uint32_t exp_sizes[5] = {1u, 2u, 3u, 3u, 3u};
            for (i = 0; i < 5u; ++i) {
                if (!heap_array_matches(rounds[i], sizes[i], exp_ids[i], exp_d[i], exp_sizes[i])) {
                    ok = 0;
                }
            }
        }
        ok = ok && sn == 3u;
        ok = ok && sorted[0].sample_id == 1003u && fabs(sorted[0].dist - 1.0) < 1e-12;
        ok = ok && sorted[1].sample_id == 1004u && fabs(sorted[1].dist - 1.0) < 1e-12;
        ok = ok && sorted[2].sample_id == 1002u && fabs(sorted[2].dist - 2.0) < 1e-12;
        ok = ok && res.votes[1] == 2u && res.votes[3] == 1u;
        ok = ok && res.pred_label == 1 && res.tie_break_level == 1;
        /* K = 1 */
        ok = ok && ae_run_case(1u, 2.0, rounds, sizes, sorted, &sn, &res);
        ok = ok && sn == 1u && sorted[0].sample_id == 1003u && res.pred_label == 3 &&
             res.tie_break_level == 1;
        t_record(ctx, "TopKMaxHeap", "heap_ae_standard_edist2_k3_and_k1", ok,
                 "K=3 heap round arrays match hand table; sorted C(1003,1),D(1004,1),B(1002,2) -> 1 霜霉病; K=1 -> 3 健康叶");
    }

    /* A-E variant e-dist = 1.5, K = 3 */
    {
        HeapItem rounds[5][3];
        uint32_t sizes[5];
        HeapItem sorted[5];
        uint32_t sn = 0;
        RosePredictResult res;
        memset(rounds, 0, sizeof(rounds));
        memset(&res, 0, sizeof(res));
        ok = ae_run_case(3u, 1.5, rounds, sizes, sorted, &sn, &res);
        {
            const uint32_t exp_ids[3] = {1005u, 1004u, 1003u};
            const double exp_d[3] = {1.5, 1.0, 1.0};
            ok = ok && heap_array_matches(rounds[4], sizes[4], exp_ids, exp_d, 3u);
        }
        ok = ok && sn == 3u;
        ok = ok && sorted[0].sample_id == 1003u && sorted[1].sample_id == 1004u &&
             sorted[2].sample_id == 1005u;
        ok = ok && res.votes[0] == 1u && res.votes[1] == 1u && res.votes[3] == 1u;
        ok = ok && fabs(res.dist_sum[0] - 1.5) < 1e-12 && fabs(res.dist_sum[1] - 1.0) < 1e-12 &&
             fabs(res.dist_sum[3] - 1.0) < 1e-12;
        ok = ok && res.pred_label == 1 && res.tie_break_level == 3;
        t_record(ctx, "TopKMaxHeap", "heap_ae_variant_edist1_5_tie_break", ok,
                 "E(1.5) replaces B; votes 0/1/3 each 1; dist_sum 1.5/1.0/1.0 -> label 1 (smaller id), level=3");
    }

    /* Full sort vs heap equivalence with ties */
    {
        enum { NN = 200 };
        HeapItem all[NN];
        HeapItem hout[NN];
        HeapItem fout[NN];
        uint32_t rng = 987654321u;
        uint32_t ks[4] = {1u, 5u, 50u, 200u};
        int t;
        ok = 1;
        for (i = 0; i < NN; ++i) {
            all[i].sample_id = i + 1u;
            all[i].row_idx = i;
            all[i].label = (uint8_t)(i % 5u);
            all[i].dist = (double)((lcg_next(&rng) >> 16) % 20u) / 4.0; /* many ties */
        }
        for (t = 0; t < 4; ++t) {
            uint32_t kk = ks[t];
            TopKMaxHeap hh;
            uint32_t hn = 0;
            uint32_t fn;
            ok = ok && heap_init(&hh, kk) == ROSE_OK;
            for (i = 0; i < NN; ++i) {
                (void)heap_offer(&hh, &all[i], NULL);
            }
            hn = (uint32_t)heap_extract_sorted(&hh, hout, NULL);
            heap_free(&hh);
            fn = (uint32_t)topk_full_sort(all, NN, kk, fout, NULL);
            ok = ok && heap_results_equal(hout, hn, fout, fn);
        }
        t_record(ctx, "TopKMaxHeap", "heap_vs_merge_sort_equivalence_with_ties", ok,
                 "200 items with many equal distances; K in {1,5,50,200}: identical order (dist, sample_id)");
    }
}

/* ------------------------------------------------------------------------- */
/* Tests: MetricBallTree                                                    */
/* ------------------------------------------------------------------------- */
static void run_balltree_tests(TestCtx *ctx) {
    int ok = 1;

    /* Empty / invalid */
    {
        MetricBallTree t;
        float dummy = 0.0f;
        uint32_t sid = 1u;
        uint8_t lb = 0u;
        ok = bt_build(&t, &dummy, &sid, &lb, 0u, 2u, 4u) == ROSE_ERR_EMPTY_INDEX;
        ok = ok && bt_build(&t, &dummy, &sid, &lb, 1u, 0u, 4u) == ROSE_ERR_INVALID_ARG;
        t_record(ctx, "MetricBallTree", "bt_empty_and_invalid_args", ok,
                 "n=0 -> ROSE_ERR_EMPTY_INDEX; dim=0 -> ROSE_ERR_INVALID_ARG");
    }

    /* 2-D clustered equivalence */
    {
        enum { N2 = 160, D2 = 2 };
        float feats[N2 * D2];
        uint32_t ids[N2];
        uint8_t labels[N2];
        uint32_t rng = 20240101u;
        uint32_t c, p, idx = 0;
        MetricBallTree tree;
        ok = 1;
        for (c = 0; c < 4u; ++c) {
            for (p = 0; p < 40u; ++p) {
                feats[idx * 2u] = (float)(c * 10.0 + lcg_uniform(&rng, -1.0, 1.0));
                feats[idx * 2u + 1u] = (float)(c * 5.0 + lcg_uniform(&rng, -1.0, 1.0));
                ids[idx] = idx + 1u;
                labels[idx] = (uint8_t)c;
                ++idx;
            }
        }
        ok = ok && bt_build(&tree, feats, ids, labels, N2, D2, 4u) == ROSE_OK;
        ok = ok && bt_verify_invariants(&tree) == 1;
        {
            const uint32_t ks[5] = {1u, 3u, 5u, 10u, 100u};
            uint32_t qi, ki;
            for (qi = 0; qi < 20u; ++qi) {
                float q[2];
                if (qi < 5u) {
                    q[0] = feats[qi * 7u * 2u];
                    q[1] = feats[qi * 7u * 2u + 1u];
                } else {
                    q[0] = (float)lcg_uniform(&rng, -2.0, 32.0);
                    q[1] = (float)lcg_uniform(&rng, -2.0, 17.0);
                }
                for (ki = 0; ki < 5u; ++ki) {
                    uint32_t kk = ks[ki];
                    TopKMaxHeap hb;
                    HeapItem ob[200];
                    HeapItem ol[200];
                    uint32_t nb = 0;
                    uint32_t nl = 0;
                    int gb;
                    ok = ok && heap_init(&hb, kk) == ROSE_OK;
                    ok = ok && bt_knn_search(&tree, q, kk, &hb, NULL) == ROSE_OK;
                    gb = heap_extract_sorted(&hb, ob, NULL);
                    heap_free(&hb);
                    if (gb < 0) {
                        ok = 0;
                    } else {
                        nb = (uint32_t)gb;
                    }
                    ok = ok && topk_linear_ref(feats, ids, labels, N2, D2, q, kk, ol, &nl);
                    ok = ok && heap_results_equal(ob, nb, ol, nl);
                }
            }
        }
        {
            char detail[256];
            snprintf(detail, sizeof(detail),
                     "n=%u dim=%u leaf=%u nodes=%u; 20 queries x K{1,3,5,10,100} exact match; invariants=%d",
                     (unsigned)N2, (unsigned)D2, 4u, tree.node_count, bt_verify_invariants(&tree));
            t_record(ctx, "MetricBallTree", "bt_2d_clustered_topk_equivalence", ok, detail);
        }
        bt_free(&tree);
    }

    /* 256-D clustered equivalence */
    {
        enum { N5 = 300, D5 = 256 };
        float *feats = (float *)calloc((size_t)N5 * D5, sizeof(float));
        uint32_t ids[N5];
        uint8_t labels[N5];
        uint32_t rng = 777777u;
        uint32_t c, p, d, idx = 0;
        MetricBallTree tree;
        ok = (feats != NULL);
        if (feats != NULL) {
            for (c = 0; c < 5u; ++c) {
                for (p = 0; p < 60u; ++p) {
                    for (d = 0; d < D5; ++d) {
                        double v = lcg_uniform(&rng, -0.15, 0.15);
                        if (d < 5u && d == c) {
                            v += 3.0;
                        }
                        feats[(size_t)idx * D5 + d] = (float)v;
                    }
                    ids[idx] = idx + 1u;
                    labels[idx] = (uint8_t)c;
                    ++idx;
                }
            }
            ok = ok && bt_build(&tree, feats, ids, labels, N5, D5, 8u) == ROSE_OK;
            ok = ok && bt_verify_invariants(&tree) == 1;
            {
                uint32_t qi;
                for (qi = 0; qi < 10u; ++qi) {
                    float q[256];
                    TopKMaxHeap hb;
                    HeapItem ob[10];
                    HeapItem ol[10];
                    uint32_t nb = 0;
                    uint32_t nl = 0;
                    int gb;
                    for (d = 0; d < D5; ++d) {
                        q[d] = (float)lcg_uniform(&rng, -0.5, 3.5);
                    }
                    ok = ok && heap_init(&hb, 5u) == ROSE_OK;
                    ok = ok && bt_knn_search(&tree, q, 5u, &hb, NULL) == ROSE_OK;
                    gb = heap_extract_sorted(&hb, ob, NULL);
                    heap_free(&hb);
                    if (gb < 0) {
                        ok = 0;
                    } else {
                        nb = (uint32_t)gb;
                    }
                    ok = ok && topk_linear_ref(feats, ids, labels, N5, D5, q, 5u, ol, &nl);
                    ok = ok && heap_results_equal(ob, nb, ol, nl);
                }
            }
            {
                char detail[256];
                snprintf(detail, sizeof(detail),
                         "n=%u dim=%u leaf=8 nodes=%u; 10 queries K=5 exact match; invariants=%d",
                         (unsigned)N5, (unsigned)D5, tree.node_count, bt_verify_invariants(&tree));
                t_record(ctx, "MetricBallTree", "bt_256d_clustered_topk_equivalence", ok, detail);
            }
            bt_free(&tree);
            free(feats);
        }
    }

    /* Degenerate coincident points + K > N */
    {
        enum { ND = 20 };
        float feats[ND * 2];
        uint32_t ids[ND];
        uint8_t labels[ND];
        uint32_t i;
        MetricBallTree tree;
        TopKMaxHeap h;
        HeapItem out[100];
        int got;
        for (i = 0; i < ND; ++i) {
            feats[i * 2u] = 3.25f;
            feats[i * 2u + 1u] = -1.5f;
            ids[i] = i + 1u;
            labels[i] = (uint8_t)(i % 5u);
        }
        ok = bt_build(&tree, feats, ids, labels, ND, 2u, 4u) == ROSE_OK;
        ok = ok && bt_verify_invariants(&tree) == 1;
        ok = ok && tree.node_count == 1u && tree.nodes[0].is_leaf == 1u;
        ok = ok && heap_init(&h, 5u) == ROSE_OK;
        ok = ok && bt_knn_search(&tree, feats, 5u, &h, NULL) == ROSE_OK;
        got = heap_extract_sorted(&h, out, NULL);
        ok = ok && got == 5;
        {
            int allzero = 1;
            for (i = 0; i < 5u; ++i) {
                if (fabs(out[i].dist) > 1e-12) {
                    allzero = 0;
                }
            }
            ok = ok && allzero;
        }
        heap_free(&h);
        ok = ok && heap_init(&h, 100u) == ROSE_OK;
        ok = ok && bt_knn_search(&tree, feats, 100u, &h, NULL) == ROSE_OK;
        got = heap_extract_sorted(&h, out, NULL);
        ok = ok && got == (int)ND;
        heap_free(&h);
        t_record(ctx, "MetricBallTree", "bt_degenerate_zero_spread_and_k_gt_n", 
                 ok && tree.node_count == 1u,
                 "20 coincident points -> single leaf (count=20 > leaf_size allowed for r_max=0); K=5 all d=0; K=100 truncates to 20");
        bt_free(&tree);
    }

    /* Dynamic insert + leaf split */
    {
        enum { NI = 6, DI = 2 };
        float feats[9][2] = {{0.0f, 0.0f}, {0.5f, 0.2f}, {5.0f, 0.0f}, {5.5f, 0.1f},
                              {10.0f, 0.0f}, {10.4f, 0.3f}, {2.0f, 1.0f}, {7.0f, 2.0f},
                              {0.2f, 3.0f}};
        uint32_t ids[9] = {1, 2, 3, 4, 5, 6, 7, 8, 9};
        uint8_t labels[9] = {0, 0, 1, 1, 2, 2, 0, 1, 2};
        MetricBallTree tree;
        uint32_t old_nodes;
        uint32_t i;
        ok = bt_build(&tree, &feats[0][0], ids, labels, NI, DI, 2u) == ROSE_OK;
        ok = ok && bt_verify_invariants(&tree) == 1;
        old_nodes = tree.node_count;
        for (i = NI; i < 9u; ++i) {
            ok = ok && bt_insert(&tree, feats[i], ids[i], labels[i]) == ROSE_OK;
            ok = ok && bt_verify_invariants(&tree) == 1;
        }
        ok = ok && tree.n_samples == 9u && tree.node_count > old_nodes;
        /* compare top-3 with linear reference for 5 queries */
        {
            uint32_t qi;
            uint32_t rng = 13579u;
            for (qi = 0; qi < 5u; ++qi) {
                float q[2];
                TopKMaxHeap hb;
                HeapItem ob[10];
                HeapItem ol[10];
                uint32_t nb = 0, nl = 0;
                int gb;
                q[0] = (float)lcg_uniform(&rng, -1.0, 11.0);
                q[1] = (float)lcg_uniform(&rng, -1.0, 4.0);
                ok = ok && heap_init(&hb, 3u) == ROSE_OK;
                ok = ok && bt_knn_search(&tree, q, 3u, &hb, NULL) == ROSE_OK;
                gb = heap_extract_sorted(&hb, ob, NULL);
                heap_free(&hb);
                if (gb < 0) {
                    ok = 0;
                } else {
                    nb = (uint32_t)gb;
                }
                ok = ok && topk_linear_ref(&feats[0][0], ids, labels, 9u, DI, q, 3u, ol, &nl);
                ok = ok && heap_results_equal(ob, nb, ol, nl);
            }
        }
        {
            char detail[256];
            snprintf(detail, sizeof(detail),
                     "leaf_size=2; inserted 3 points; nodes %u -> %u; invariants=1; KNN matches linear for 5 queries",
                     old_nodes, tree.node_count);
            t_record(ctx, "MetricBallTree", "bt_insert_and_leaf_split", ok, detail);
        }
        bt_free(&tree);
    }

    /* Boundary |d - tau| ~ 1e-12 must not be mis-pruned */
    {
        float feats[3][2] = {{1.0f, 0.0f}, {-1.0f + 5e-13f, 0.0f}, {5.0f, 0.0f}};
        uint32_t ids[3] = {2u, 1u, 3u};
        uint8_t labels[3] = {0u, 1u, 2u};
        float q[2] = {0.0f, 0.0f};
        MetricBallTree tree;
        TopKMaxHeap hb;
        HeapItem ob[5];
        HeapItem ol[5];
        uint32_t nb = 0, nl = 0;
        int gb;
        ok = bt_build(&tree, &feats[0][0], ids, labels, 3u, 2u, 1u) == ROSE_OK;
        ok = ok && bt_verify_invariants(&tree) == 1;
        ok = ok && heap_init(&hb, 1u) == ROSE_OK;
        ok = ok && bt_knn_search(&tree, q, 1u, &hb, NULL) == ROSE_OK;
        gb = heap_extract_sorted(&hb, ob, NULL);
        heap_free(&hb);
        if (gb < 0) {
            ok = 0;
        } else {
            nb = (uint32_t)gb;
        }
        ok = ok && topk_linear_ref(&feats[0][0], ids, labels, 3u, 2u, q, 1u, ol, &nl);
        ok = ok && heap_results_equal(ob, nb, ol, nl);
        ok = ok && nb == 1u && ob[0].sample_id == 1u;
        {
            char detail[256];
            snprintf(detail, sizeof(detail),
                     "query=(0,0), K=1; candidates d=1.0 (id2) vs d=1.0-5e-13 (id1); balltree pred id=%u d=%.15f equals linear",
                     nb > 0 ? ob[0].sample_id : 0u, nb > 0 ? ob[0].dist : -1.0);
            t_record(ctx, "MetricBallTree", "bt_boundary_within_dist_eps_not_mispruned", ok, detail);
        }
        bt_free(&tree);
    }
}

/* ------------------------------------------------------------------------- */
/* Tests: ConfusionGraph                                                    */
/* ------------------------------------------------------------------------- */
static void run_graph_tests(TestCtx *ctx) {
    int cm[ROSE_NUM_CLASSES][ROSE_NUM_CLASSES];
    ConfusionGraph g;
    int ok = 1;
    cm_zero(cm);
    cm[0][0] = 5;
    cm[0][2] = 3;
    cm[2][2] = 2;
    cm[2][4] = 1;
    ok = ok && cg_build_from_cm(&g, cm) == ROSE_OK;
    ok = ok && g.num_edges == 2 && g.total_misclassified == 4;
    ok = ok && g.out_degree[0] == 1 && g.in_degree[2] == 1 && g.out_weight[0] == 3 &&
         g.in_weight[4] == 1;
    ok = ok && g.vertex_correct[0] == 5 && g.vertex_correct[2] == 2;
    ok = ok && cg_verify_conservation(&g, 11) == 1;
    ok = ok && cg_verify_conservation(&g, 12) == 0;
    {
        CgEdgeRecord top[5];
        int nt = cg_top_edges(&g, top, 5);
        ok = ok && nt == 2 && top[0].from == 0 && top[0].to == 2 && top[0].weight == 3;
        ok = ok && top[1].from == 2 && top[1].to == 4 && top[1].weight == 1;
    }
    t_record(ctx, "ConfusionGraph", "cg_build_conservation_top_edges", ok,
             "0->2(3), 2->4(1), diag={0:5,2:2}: conservation(11)=1, conservation(12)=0, top=[0->2(3), 2->4(1)]");

    /* BFS / DFS */
    {
        int hop[5];
        int parent[5];
        CgPath paths[32];
        int np;
        ok = cg_bfs_reachability(&g, 0, hop, parent) == ROSE_OK;
        ok = ok && hop[0] == 0 && hop[2] == 1 && hop[4] == 2 && hop[1] == -1 && hop[3] == -1;
        ok = ok && parent[2] == 0 && parent[4] == 2 && parent[0] == -1;
        np = cg_dfs_all_simple_paths(&g, 0, paths, 32);
        ok = ok && np == 2;
        ok = ok && paths[0].len == 2 && paths[0].path[0] == 0 && paths[0].path[1] == 2;
        ok = ok && paths[1].len == 3 && paths[1].path[2] == 4 && paths[1].weight == 4;
        t_record(ctx, "ConfusionGraph", "cg_bfs_hops_parents_and_dfs_paths", ok,
                 "BFS from 0: hop[2]=1 hop[4]=2 hop[1]=hop[3]=-1; DFS simple paths [0,2],[0,2,4] weight 4");
    }
    cg_free(&g);

    /* Bidirectional cycle */
    {
        int cm2[ROSE_NUM_CLASSES][ROSE_NUM_CLASSES];
        int hop[5];
        int parent[5];
        CgPath paths[32];
        CgMutualPair pairs[4];
        int np;
        int nmp;
        cm_zero(cm2);
        cm2[0][2] = 2;
        cm2[2][0] = 3;
        ok = cg_build_from_cm(&g, cm2) == ROSE_OK;
        ok = ok && cg_verify_conservation(&g, 5) == 1;
        np = cg_dfs_all_simple_paths(&g, 0, paths, 32);
        ok = ok && np == 1 && paths[0].len == 2 && paths[0].path[1] == 2;
        np = cg_dfs_all_simple_paths(&g, 2, paths, 32);
        ok = ok && np == 1 && paths[0].path[0] == 2 && paths[0].path[1] == 0;
        ok = ok && cg_bfs_reachability(&g, 0, hop, parent) == ROSE_OK && hop[2] == 1 &&
             hop[0] == 0 && parent[2] == 0;
        nmp = cg_mutual_pairs(&g, pairs, 4);
        ok = ok && nmp == 1 && pairs[0].u == 0 && pairs[0].v == 2 && pairs[0].weight_uv == 2 &&
             pairs[0].weight_vu == 3;
        t_record(ctx, "ConfusionGraph", "cg_bidirectional_cycle_terminates_and_mutual_pair", ok,
                 "0<->2: DFS terminates in 1 path per source; mutual pair {0,2} weights 2/3; BFS hop[2]=1");
        cg_free(&g);
    }

    /* All-diagonal zero-error matrix */
    {
        int cm3[ROSE_NUM_CLASSES][ROSE_NUM_CLASSES];
        FILE *tf;
        char *dump = NULL;
        cm_zero(cm3);
        cm3[0][0] = 3;
        cm3[4][4] = 2;
        ok = cg_build_from_cm(&g, cm3) == ROSE_OK;
        ok = ok && g.num_edges == 0 && g.total_misclassified == 0;
        ok = ok && cg_verify_conservation(&g, 5) == 1;
        tf = rose_tmpfile();
        ok = tf != NULL && cg_dump_json(&g, tf, 5) == ROSE_OK;
        dump = tf != NULL ? read_stream_to_string(tf) : NULL;
        if (tf != NULL) {
            fclose(tf);
        }
        ok = ok && dump != NULL && strstr(dump, "\"conservation_ok\":true") != NULL &&
             strstr(dump, "\"num_edges\":0") != NULL;
        free(dump);
        t_record(ctx, "ConfusionGraph", "cg_zero_error_matrix_and_json", ok,
                 "diagonal-only cm: num_edges=0, conservation_ok=true, JSON dumped");
        cg_free(&g);
    }
}

/* ------------------------------------------------------------------------- */
/* Tests: feature bank binary + query vector                                */
/* ------------------------------------------------------------------------- */
static void run_bank_tests(TestCtx *ctx) {
    const char *tmp_bank = "rose_test_bank_tmp.bin";
    const char *tmp_bad = "rose_test_bank_bad_tmp.bin";
    enum { NB = 3, DB = 64 };
    uint32_t ids[NB] = {1u, 2u, 3u};
    float feats[NB * DB];
    int8_t labels[NB] = {0, 1, 4};
    uint8_t splits[NB] = {(uint8_t)ROSE_SPLIT_TRAIN_ORIG, (uint8_t)ROSE_SPLIT_VAL,
                           (uint8_t)ROSE_SPLIT_TEST};
    FeatureBank bank;
    uint32_t i, j;
    int ok = 1;
    for (i = 0; i < NB; ++i) {
        for (j = 0; j < DB; ++j) {
            feats[i * DB + j] = (float)(i * 100u + j) * 0.5f;
        }
    }
    ok = write_test_bank_file(tmp_bank, 1u, NB, DB, ids, feats, labels, splits);
    ok = ok && bank_load(&bank, tmp_bank) == ROSE_OK;
    ok = ok && bank.track_id == 1u && bank.num_samples == NB && bank.feat_dim == DB;
    ok = ok && bank.sample_ids[0] == 1u && bank.sample_ids[2] == 3u;
    ok = ok && bank.labels[2] == 4 && bank.splits[1] == (uint8_t)ROSE_SPLIT_VAL;
    ok = ok && fabs(bank.features[2 * DB + 5] - 102.5f) < 1e-6f;
    ok = ok && bank_shared_base_bytes(&bank) == 64u + 4u * NB + 4u * NB * DB + NB + NB;
    bank_free(&bank);
    remove(tmp_bank);

    /* Query vector roundtrip */
    {
        float v[4] = {0.1f, -0.2f, 0.3f, 0.4f};
        const char *tmp_q = "rose_test_query_tmp.bin";
        float *out_v = NULL;
        uint32_t out_dim = 0;
        ok = ok && query_vec_write(tmp_q, v, 4u) == ROSE_OK;
        ok = ok && query_vec_read(tmp_q, &out_v, &out_dim) == ROSE_OK;
        ok = ok && out_dim == 4u && fabs(out_v[2] - 0.3f) < 1e-6f;
        free(out_v);
        out_v = NULL;
        remove(tmp_q);
    }

    /* Corrupt header rejected */
    {
        FILE *f = fopen(tmp_bad, "wb");
        if (f != NULL) {
            fwrite("BADMAGIC", 1, 8, f);
            fwrite("0123456789abcdef0123456789abcdef", 1, 32, f);
            fclose(f);
        }
        ok = ok && bank_load(&bank, tmp_bad) == ROSE_ERR_BAD_FORMAT;
        remove(tmp_bad);
    }
    t_record(ctx, "FeatureBank", "feature_bank_and_query_vec_roundtrip",
             ok, "FEATURE_BANK_BIN header/fields roundtrip; QUERY_VEC_BIN roundtrip; bad magic rejected");
}

/* ------------------------------------------------------------------------- */
/* Tests: FW-KkNN tie-breaks                                                */
/* ------------------------------------------------------------------------- */
static void run_fwkknn_tests(TestCtx *ctx) {
    uint32_t counts[ROSE_NUM_CLASSES] = {10u, 10u, 10u, 10u, 10u};
    RosePredictResult res;
    int ok = 1;

    /* Basic score vs votes: 2 votes of class 0 far away vs 1 vote class 1 very close */
    {
        HeapItem items[3];
        items[0].sample_id = 1u;
        items[0].label = 1u;
        items[0].dist = 0.5;
        items[1].sample_id = 2u;
        items[1].label = 0u;
        items[1].dist = 5.0;
        items[2].sample_id = 3u;
        items[2].label = 0u;
        items[2].dist = 5.0;
        ok = rose_classify_from_neighbors(items, 3u, counts, 50u, 0.0, &res) == ROSE_OK;
        ok = ok && res.votes[0] == 2u && res.votes[1] == 1u;
        ok = ok && res.pred_label == 1 && res.tie_break_level == 1;
        ok = ok && fabs(res.dist_sum[0] - 10.0) < 1e-12 && fabs(res.dist_sum[1] - 0.5) < 1e-12;
    }
    t_record(ctx, "FW-KkNN", "fwkknn_score_priority_and_true_euclidean_dist_sum", ok,
             "2 far votes class0 vs 1 close class1: class1 wins by score; dist_sum uses true sqrt distances (0.5, 10.0)");

    /* Equal score & equal dist_sum -> smaller label wins, level 3 */
    ok = 1;
    {
        HeapItem items[2];
        items[0].sample_id = 1u;
        items[0].label = 3u;
        items[0].dist = 1.0;
        items[1].sample_id = 2u;
        items[1].label = 1u;
        items[1].dist = 1.0;
        ok = rose_classify_from_neighbors(items, 2u, counts, 50u, 0.0, &res) == ROSE_OK;
        ok = ok && fabs(res.score[1] - res.score[3]) < 1e-12;
        ok = ok && fabs(res.dist_sum[1] - res.dist_sum[3]) < 1e-12;
        ok = ok && res.pred_label == 1 && res.tie_break_level == 3;
    }
    t_record(ctx, "FW-KkNN", "fwkknn_equal_score_equal_dsum_smaller_label", ok,
             "label 1 vs label 3 equal score & equal dist_sum -> label 1, tie_break_level=3");

    /* Equal score, different dist_sum -> smaller dist_sum wins, level 2 */
    ok = 1;
    {
        HeapItem items[3];
        double score_a;
        double d3;
        items[0].sample_id = 1u;
        items[0].label = 1u;
        items[0].dist = 1.0;
        items[1].sample_id = 2u;
        items[1].label = 1u;
        items[1].dist = 3.0;
        score_a = 1.0 / (1.0 + 1e-6) + 1.0 / (9.0 + 1e-6);
        d3 = sqrt(1.0 / score_a - 1e-6);
        items[2].sample_id = 3u;
        items[2].label = 3u;
        items[2].dist = d3;
        ok = rose_classify_from_neighbors(items, 3u, counts, 50u, 0.0, &res) == ROSE_OK;
        ok = ok && fabs(res.score[1] - res.score[3]) < 1e-9;
        ok = ok && res.dist_sum[1] > res.dist_sum[3];
        ok = ok && res.pred_label == 3 && res.tie_break_level == 2;
    }
    t_record(ctx, "FW-KkNN", "fwkknn_score_tie_resolved_by_dist_sum", ok,
             "class1 d={1,3} score == class3 d=~0.9487 -> class3 wins by smaller dist_sum, level=2");

    /* Class-balanced prior */
    ok = 1;
    {
        uint32_t cnt2[ROSE_NUM_CLASSES] = {5u, 20u, 10u, 10u, 5u};
        HeapItem items[2];
        items[0].sample_id = 1u;
        items[0].label = 0u;
        items[0].dist = 1.0;
        items[1].sample_id = 2u;
        items[1].label = 1u;
        items[1].dist = 1.0;
        ok = rose_classify_from_neighbors(items, 2u, cnt2, 50u, 0.5, &res) == ROSE_OK;
        /* pi0 = (50/(5*5))^0.5 = sqrt(2); pi1 = (50/(5*20))^0.5 = sqrt(0.5) */
        ok = ok && fabs(res.score[0] - sqrt(2.0) / (1.0 + 1e-6)) < 1e-9;
        ok = ok && fabs(res.score[1] - sqrt(0.5) / (1.0 + 1e-6)) < 1e-9;
        ok = ok && res.pred_label == 0;
    }
    t_record(ctx, "FW-KkNN", "fwkknn_class_balance_prior_beta", ok,
             "beta=0.5 counts {5,20,...}: pi0=sqrt(2), pi1=sqrt(0.5), class0 wins");
}

/* ------------------------------------------------------------------------- */
/* Tests: RoseEngine end-to-end synthetic bank                              */
/* ------------------------------------------------------------------------- */
static void run_engine_tests(TestCtx *ctx) {
    const char *tmp_bank = "rose_test_engine_bank_tmp.bin";
    enum { NE = 50, DE = 64 };
    uint32_t ids[NE];
    float feats[NE * DE];
    int8_t labels[NE];
    uint8_t splits[NE];
    uint32_t rng = 424242u;
    uint32_t c, p, d, idx = 0;
    RoseEngine *eng = NULL;
    int ok = 1;

    for (c = 0; c < 5u; ++c) {
        for (p = 0; p < 10u; ++p) {
            for (d = 0; d < DE; ++d) {
                double v = lcg_uniform(&rng, -0.25, 0.25);
                if (d < 5u && d == c) {
                    v += 4.0;
                }
                feats[idx * DE + d] = (float)v;
            }
            ids[idx] = idx + 1u;
            labels[idx] = (int8_t)c;
            if (p < 6u) {
                splits[idx] = (uint8_t)ROSE_SPLIT_TRAIN_ORIG;
            } else if (p < 8u) {
                splits[idx] = (uint8_t)ROSE_SPLIT_VAL;
            } else {
                splits[idx] = (uint8_t)ROSE_SPLIT_TEST;
            }
            ++idx;
        }
    }
    ok = write_test_bank_file(tmp_bank, 1u, NE, DE, ids, feats, labels, splits);
    ok = ok && rose_engine_load(&eng, tmp_bank, NULL, 4u, 0) == ROSE_OK;
    ok = ok && eng != NULL;
    if (eng != NULL) {
        uint32_t i;
        const uint32_t *tcc;
        ok = ok && rose_engine_feat_dim(eng) == DE;
        ok = ok && rose_engine_n_train(eng) == 30u;
        ok = ok && rose_engine_n_bank(eng) == NE;
        tcc = rose_engine_train_class_counts(eng);
        for (c = 0; c < 5u; ++c) {
            if (tcc[c] != 6u) {
                ok = 0;
            }
        }
        ok = ok && rose_engine_verify_triangle_tree(eng) == ROSE_OK;
        /* transform consistency */
        {
            float qscaled[DE];
            const float *trained = rose_engine_train_scaled(eng);
            ok = ok && rose_engine_transform_one(eng, &feats[0], qscaled) == ROSE_OK;
            for (d = 0; d < DE; ++d) {
                if (fabs((double)qscaled[d] - (double)trained[d]) > 1e-6) {
                    ok = 0;
                }
            }
        }
        /* all 10 test samples across all 3 retrieval modes */
        for (i = 40u; i < 50u; ++i) {
            RosePredictResult r_lin, r_bt, r_fs;
            HeapItem nb_lin[5], nb_bt[5], nb_fs[5];
            int st;
            st = rose_engine_predict_vector(eng, &feats[i * DE], DE, 5u, 0.5,
                                             RETRIEVAL_LINEAR_HEAP, &r_lin, nb_lin, 5u);
            ok = ok && st == ROSE_OK;
            st = rose_engine_predict_vector(eng, &feats[i * DE], DE, 5u, 0.5,
                                             RETRIEVAL_BALLTREE_HEAP, &r_bt, nb_bt, 5u);
            ok = ok && st == ROSE_OK;
            st = rose_engine_predict_vector(eng, &feats[i * DE], DE, 5u, 0.5,
                                             RETRIEVAL_LINEAR_FULLSORT, &r_fs, nb_fs, 5u);
            ok = ok && st == ROSE_OK;
            ok = ok && r_lin.pred_label == r_bt.pred_label && r_lin.pred_label == r_fs.pred_label;
            ok = ok && r_lin.pred_label == (int)labels[i];
            ok = ok && heap_results_equal(nb_lin, 5u, nb_bt, 5u);
            ok = ok && heap_results_equal(nb_lin, 5u, nb_fs, 5u);
            {
                uint32_t q;
                for (q = 0; q < 5u; ++q) {
                    uint32_t bank_row = nb_lin[q].sample_id - 1u;
                    if (nb_lin[q].sample_id == 0u || bank_row >= NE ||
                        splits[bank_row] != (uint8_t)ROSE_SPLIT_TRAIN_ORIG) {
                        ok = 0;
                    }
                }
            }
            ok = ok && r_lin.ops.dist_calcs == 30u && r_bt.ops.dist_calcs > 0u &&
                 r_bt.ops.nodes_visited > 0u;
        }
        /* K > N truncation and invalid args */
        {
            RosePredictResult r;
            HeapItem nb[100];
            ok = ok && rose_engine_predict_vector(eng, &feats[40 * DE], DE, 100u, 0.5,
                                                   RETRIEVAL_BALLTREE_HEAP, &r, nb, 100u) == ROSE_OK;
            ok = ok && r.k_used == 30u && r.k_requested == 100u;
            ok = ok && rose_engine_predict_vector(eng, &feats[40 * DE], DE, 0u, 0.5,
                                                   RETRIEVAL_BALLTREE_HEAP, &r, nb, 100u) ==
                           ROSE_ERR_INVALID_ARG;
            ok = ok && rose_engine_predict_vector(eng, &feats[40 * DE], (uint16_t)(DE - 1u), 5u, 0.5,
                                                   RETRIEVAL_BALLTREE_HEAP, &r, nb, 100u) ==
                           ROSE_ERR_DIM_MISMATCH;
        }
        rose_engine_free(eng);
    }
    remove(tmp_bank);
    t_record(ctx, "RoseEngine", "engine_synthetic_5class_e2e_all_modes", ok,
             "5-class 64d synthetic bank: 30 train / 10 val / 10 test; all 10 test predictions correct and linear==balltree==fullsort; K=100 truncates to 30; invalid k/dim rejected");
}

/* ------------------------------------------------------------------------- */
/* Run test-ds                                                              */
/* ------------------------------------------------------------------------- */
int rose_run_test_ds(FILE *out) {
    FILE *tests_buf;
    TestCtx ctx;
    char *tests_json = NULL;
    char *s1_before = NULL;
    char *s1_after = NULL;
    char *s2_before = NULL;
    char *s2_after = NULL;
    int s1_failed = 0;
    int s2_failed = 0;
    int rc = 0;

    if (out == NULL) {
        return ROSE_ERR_IO;
    }
    tests_buf = rose_tmpfile();
    if (tests_buf == NULL) {
        return ROSE_ERR_IO;
    }
    ctx.out = tests_buf;
    ctx.total = 0;
    ctx.passed = 0;
    ctx.failed = 0;
    ctx.first = 1;

    run_label_map_tests(&ctx);
    run_cm_tests(&ctx);
    run_seqlist_tests(&ctx);
    run_distance_tests(&ctx);
    run_scaler_tests(&ctx);
    run_hash_tests(&ctx);
    run_heap_tests(&ctx);
    run_balltree_tests(&ctx);
    run_graph_tests(&ctx);
    run_bank_tests(&ctx);
    run_fwkknn_tests(&ctx);
    run_engine_tests(&ctx);

    /* S1 snapshot: ball tree before / after dynamic insert */
    {
        float f[6][2] = {{0.0f, 0.0f}, {0.5f, 0.2f}, {5.0f, 0.0f},
                          {5.5f, 0.1f}, {10.0f, 0.0f}, {10.4f, 0.3f}};
        uint32_t ids[6] = {1u, 2u, 3u, 4u, 5u, 6u};
        uint8_t lbs[6] = {0u, 0u, 1u, 1u, 2u, 2u};
        MetricBallTree tree;
        FILE *tf;
        if (bt_build(&tree, &f[0][0], ids, lbs, 6u, 2u, 2u) == ROSE_OK) {
            tf = rose_tmpfile();
            if (tf != NULL) {
                bt_dump_state_json(&tree, tf);
                s1_before = read_stream_to_string(tf);
                fclose(tf);
            }
            if (s1_before == NULL) {
                s1_failed = 1;
            }
            {
                float nf[2] = {2.0f, 1.0f};
                (void)bt_insert(&tree, nf, 7u, 0u);
            }
            tf = rose_tmpfile();
            if (tf != NULL) {
                bt_dump_state_json(&tree, tf);
                s1_after = read_stream_to_string(tf);
                fclose(tf);
            }
            if (s1_after == NULL) {
                s1_failed = 1;
            }
            bt_free(&tree);
        }
    }

    /* S2 snapshot: max-heap before / after root replacement + sift-down */
    {
        TopKMaxHeap h;
        HeapItem it;
        FILE *tf;
        if (heap_init(&h, 3u) == ROSE_OK) {
            it.sample_id = 1001u; it.row_idx = 0u; it.label = 0u; it.dist = 4.0;
            (void)heap_offer(&h, &it, NULL);
            it.sample_id = 1002u; it.row_idx = 1u; it.label = 1u; it.dist = 2.0;
            (void)heap_offer(&h, &it, NULL);
            it.sample_id = 1003u; it.row_idx = 2u; it.label = 3u; it.dist = 1.0;
            (void)heap_offer(&h, &it, NULL);
            tf = rose_tmpfile();
            if (tf != NULL) {
                heap_dump_state_json(&h, tf);
                s2_before = read_stream_to_string(tf);
                fclose(tf);
            }
            if (s2_before == NULL) {
                s2_failed = 1;
            }
            it.sample_id = 1004u; it.row_idx = 3u; it.label = 1u; it.dist = 1.0;
            (void)heap_offer(&h, &it, NULL);
            tf = rose_tmpfile();
            if (tf != NULL) {
                heap_dump_state_json(&h, tf);
                s2_after = read_stream_to_string(tf);
                fclose(tf);
            }
            if (s2_after == NULL) {
                s2_failed = 1;
            }
            heap_free(&h);
        }
    }

    if (s1_failed) {
        t_record(&ctx, "MetricBallTree", "s1_snapshot_tmpfile", 0,
                 "cannot create or read temporary file for S1 snapshot");
    }
    if (s2_failed) {
        t_record(&ctx, "TopKMaxHeap", "s2_snapshot_tmpfile", 0,
                 "cannot create or read temporary file for S2 snapshot");
    }
    tests_json = read_stream_to_string(tests_buf);
    fclose(tests_buf);

    fprintf(out, "{\"command\":\"test-ds\",\"ok\":%s,\"summary\":{\"total\":%d,\"passed\":%d,\"failed\":%d},\"tests\":[%s],\"snapshots\":{\"s1_balltree_before\":%s,\"s1_balltree_after_insert\":%s,\"s2_heap_before\":%s,\"s2_heap_after_replace\":%s}}\n",
            ctx.failed == 0 ? "true" : "false", ctx.total, ctx.passed, ctx.failed,
            tests_json != NULL ? tests_json : "",
            s1_before != NULL ? s1_before : "{}",
            s1_after != NULL ? s1_after : "{}",
            s2_before != NULL ? s2_before : "{}",
            s2_after != NULL ? s2_after : "{}");
    rc = (ctx.failed == 0) ? 0 : 1;
    free(tests_json);
    free(s1_before);
    free(s1_after);
    free(s2_before);
    free(s2_after);
    return rc;
}
