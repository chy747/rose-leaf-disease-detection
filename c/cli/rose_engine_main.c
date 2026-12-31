#include <errno.h>
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#ifdef _WIN32
#include <io.h>
#include <fcntl.h>
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#include <windows.h>
#endif

#include "rose_bank.h"
#include "rose_balltree.h"
#include "rose_cm_csv.h"
#include "rose_engine.h"
#include "rose_graph.h"
#include "rose_hash.h"
#include "rose_heap.h"
#include "rose_scaler.h"
#include "rose_seqlist.h"
#include "rose_tests.h"
#include "rose_types.h"
#include "rose_util.h"

/* ------------------------------------------------------------------------- */
/* Argument helpers                                                          */
/* ------------------------------------------------------------------------- */
static const char *get_arg(int argc, char **argv, const char *name, const char *def) {
    int i;
    for (i = 2; i < argc; ++i) {
        if (strcmp(argv[i], name) == 0 && i + 1 < argc) {
            return argv[i + 1];
        }
    }
    return def;
}

static char *read_tmpfile_string(FILE *fp) {
    long sz;
    char *buf;
    if (fp == NULL) {
        return NULL;
    }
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

static int has_flag(int argc, char **argv, const char *name) {
    int i;
    for (i = 2; i < argc; ++i) {
        if (strcmp(argv[i], name) == 0) {
            return 1;
        }
    }
    return 0;
}

static int parse_u32(const char *s, uint32_t *out) {
    const char *p;
    unsigned long long v = 0;
    if (s == NULL || *s == '\0') {
        return 0;
    }
    /* Strict decimal: digits only, no leading whitespace or '+', no overflow. */
    for (p = s; *p != '\0'; ++p) {
        if (*p < '0' || *p > '9') {
            return 0;
        }
        v = v * 10ull + (unsigned long long)(*p - '0');
        if (v > 0xffffffffull) {
            return 0;
        }
    }
    *out = (uint32_t)v;
    return 1;
}

static int parse_int(const char *s, int *out) {
    const char *p = s;
    long long v = 0;
    int neg = 0;
    if (s == NULL || *s == '\0') {
        return 0;
    }
    if (*p == '-') {
        neg = 1;
        ++p;
    }
    if (*p == '\0') {
        return 0;
    }
    for (; *p != '\0'; ++p) {
        if (*p < '0' || *p > '9') {
            return 0;
        }
        v = v * 10 + (long long)(*p - '0');
        if (v > 2147483648ll) {
            return 0;
        }
    }
    if (!neg && v > 2147483647ll) {
        return 0;
    }
    *out = (int)(neg ? -v : v);
    return 1;
}

static int parse_double_str(const char *s, double *out) {
    char *end = NULL;
    double v;
    const char *p;
    if (s == NULL || *s == '\0') {
        return 0;
    }
    /* Reject whitespace, hex floats (0x...) and a leading '+'. */
    if (*s == '+') {
        return 0;
    }
    for (p = s; *p != '\0'; ++p) {
        if (*p == ' ' || *p == '\t' || *p == '\n' || *p == '\r' || *p == 'x' || *p == 'X') {
            return 0;
        }
    }
    errno = 0;
    v = strtod(s, &end);
    if (errno != 0 || end == s || *end != '\0' || !isfinite(v)) {
        return 0;
    }
    *out = v;
    return 1;
}

static int parse_mode(const char *s, RoseRetrievalMode *out) {
    if (s == NULL) {
        return 0;
    }
    if (rose_strcasecmp(s, "linear") == 0 || rose_strcasecmp(s, "linear_heap") == 0) {
        *out = RETRIEVAL_LINEAR_HEAP;
        return 1;
    }
    if (rose_strcasecmp(s, "balltree") == 0 || rose_strcasecmp(s, "balltree_heap") == 0) {
        *out = RETRIEVAL_BALLTREE_HEAP;
        return 1;
    }
    if (rose_strcasecmp(s, "fullsort") == 0 || rose_strcasecmp(s, "linear_fullsort") == 0) {
        *out = RETRIEVAL_LINEAR_FULLSORT;
        return 1;
    }
    return 0;
}

/* returns split code, -1 unknown, -2 "all" */
static int parse_split_selector(const char *s) {
    if (s == NULL) {
        return (int)ROSE_SPLIT_TEST;
    }
    if (rose_strcasecmp(s, "all") == 0) {
        return -2;
    }
    if (rose_strcasecmp(s, "test") == 0) {
        return (int)ROSE_SPLIT_TEST;
    }
    if (rose_strcasecmp(s, "val") == 0) {
        return (int)ROSE_SPLIT_VAL;
    }
    if (rose_strcasecmp(s, "train_orig") == 0 || rose_strcasecmp(s, "train") == 0) {
        return (int)ROSE_SPLIT_TRAIN_ORIG;
    }
    if (rose_strcasecmp(s, "train_aug") == 0) {
        return (int)ROSE_SPLIT_TRAIN_AUG;
    }
    return -1;
}

/* ------------------------------------------------------------------------- */
/* Common JSON writers                                                       */
/* ------------------------------------------------------------------------- */
static int print_error(const char *command, int status, const char *message) {
    printf("{\"command\":");
    rose_json_write_string(stdout, command);
    printf(",\"ok\":false,\"status\":%d,\"status_name\":", status);
    rose_json_write_string(stdout, rose_status_name((RoseStatus)status));
    printf(",\"error\":");
    rose_json_write_string(stdout, message != NULL ? message : "");
    printf("}\n");
    fflush(stdout);
    fprintf(stderr, "rose_engine %s: %s (%s)\n", command, message != NULL ? message : "",
            rose_status_name((RoseStatus)status));
    return status;
}

static void print_ops_json(const OpsCounter *ops) {
    printf("{\"dist_calcs\":%llu,\"comparisons\":%llu,\"swaps_or_moves\":%llu,\"nodes_visited\":%llu,"
           "\"nodes_pruned\":%llu,\"points_pruned_annular\":%llu,\"extra_bytes\":%llu}",
           (unsigned long long)ops->dist_calcs, (unsigned long long)ops->comparisons,
           (unsigned long long)ops->swaps_or_moves, (unsigned long long)ops->nodes_visited,
           (unsigned long long)ops->nodes_pruned, (unsigned long long)ops->points_pruned_annular,
           (unsigned long long)ops->extra_bytes);
}

static void write_ops(FILE *f, const OpsCounter *ops) {
    fprintf(f,
            "{\"dist_calcs\":%llu,\"comparisons\":%llu,\"swaps_or_moves\":%llu,\"nodes_visited\":%llu,"
            "\"nodes_pruned\":%llu,\"points_pruned_annular\":%llu,\"extra_bytes\":%llu}",
            (unsigned long long)ops->dist_calcs, (unsigned long long)ops->comparisons,
            (unsigned long long)ops->swaps_or_moves, (unsigned long long)ops->nodes_visited,
            (unsigned long long)ops->nodes_pruned, (unsigned long long)ops->points_pruned_annular,
            (unsigned long long)ops->extra_bytes);
}

static void print_neighbor_json(const HeapItem *it, int rank) {
    printf("{\"rank\":%d,\"sample_id\":%u,\"row_idx\":%u,\"label\":%u,\"label_en\":", rank,
           it->sample_id, it->row_idx, (unsigned)it->label);
    rose_json_write_string(stdout, label_en((int)it->label));
    printf(",\"label_zh\":");
    rose_json_write_string(stdout, label_cn((int)it->label));
    printf(",\"dist\":%.17g}", it->dist);
}

static double median_of(const double *vals, int n) {
    double tmp[256];
    int i, j;
    if (n <= 0) {
        return 0.0;
    }
    if (n > 256) {
        n = 256;
    }
    for (i = 0; i < n; ++i) {
        tmp[i] = vals[i];
    }
    for (i = 1; i < n; ++i) {
        double key = tmp[i];
        j = i - 1;
        while (j >= 0 && tmp[j] > key) {
            tmp[j + 1] = tmp[j];
            --j;
        }
        tmp[j + 1] = key;
    }
    if (n % 2 == 1) {
        return tmp[n / 2];
    }
    return 0.5 * (tmp[n / 2 - 1] + tmp[n / 2]);
}

static double mean_of(const double *vals, int n) {
    double sum = 0.0;
    int i;
    if (n <= 0) {
        return 0.0;
    }
    for (i = 0; i < n; ++i) {
        sum += vals[i];
    }
    return sum / (double)n;
}

/* ------------------------------------------------------------------------- */
/* test-ds / test-ae                                                         */
/* ------------------------------------------------------------------------- */
static int cmd_test_ds(int argc, char **argv) {
    (void)argc;
    (void)argv;
    return rose_run_test_ds(stdout);
}

static int cmd_test_ae(int argc, char **argv) {
    double e_dist = 2.0;
    int trace = 0;
    const char *ed = get_arg(argc, argv, "--e-dist", "2.0");
    if (!parse_double_str(ed, &e_dist) || e_dist < 0.0) {
        return print_error("test-ae", ROSE_ERR_INVALID_ARG, "invalid --e-dist value");
    }
    trace = has_flag(argc, argv, "--trace");
    return rose_run_test_ae(stdout, e_dist, trace);
}

/* ------------------------------------------------------------------------- */
/* fit-scaler                                                                 */
/* ------------------------------------------------------------------------- */
static int cmd_fit_scaler(int argc, char **argv) {
    const char *bank_path = get_arg(argc, argv, "--train-bank", NULL);
    const char *out_path = get_arg(argc, argv, "--out", NULL);
    uint32_t include_aug = 1;
    uint32_t fisher = 1;
    FeatureBank bank;
    FeatureScaler scaler;
    int st;
    uint32_t i;
    uint32_t n_train = 0;
    uint32_t zero_var = 0;
    double wmin = 0.0, wmax = 0.0, wsum = 0.0;

    if (bank_path == NULL || out_path == NULL) {
        return print_error("fit-scaler", ROSE_ERR_INVALID_ARG,
                            "required: --train-bank <FEATURE_BANK_BIN> --out <SCALER_BIN>");
    }
    if (!parse_u32(get_arg(argc, argv, "--include-aug", "1"), &include_aug)) {
        return print_error("fit-scaler", ROSE_ERR_INVALID_ARG, "invalid --include-aug");
    }
    if (!parse_u32(get_arg(argc, argv, "--fisher", "1"), &fisher)) {
        return print_error("fit-scaler", ROSE_ERR_INVALID_ARG, "invalid --fisher");
    }
    st = bank_load(&bank, bank_path);
    if (st != ROSE_OK) {
        return print_error("fit-scaler", st, "failed to load feature bank");
    }
    memset(&scaler, 0, sizeof(scaler));
    st = rose_scaler_fit(&scaler, bank.features, bank.labels, bank.splits, bank.num_samples,
                          (uint16_t)bank.feat_dim, include_aug ? 1 : 0, fisher ? 1 : 0);
    if (st != ROSE_OK) {
        bank_free(&bank);
        return print_error("fit-scaler", st, "rose_scaler_fit failed");
    }
    st = rose_scaler_save(&scaler, out_path);
    if (st != ROSE_OK) {
        rose_scaler_free(&scaler);
        bank_free(&bank);
        return print_error("fit-scaler", st, "failed to save scaler");
    }
    for (i = 0; i < ROSE_NUM_CLASSES; ++i) {
        n_train += scaler.train_class_counts[i];
    }
    for (i = 0; i < scaler.dim; ++i) {
        if (scaler.inv_std[i] == 0.0) {
            zero_var += 1u;
        }
        if (i == 0 || scaler.fisher_weight[i] < wmin) {
            wmin = scaler.fisher_weight[i];
        }
        if (i == 0 || scaler.fisher_weight[i] > wmax) {
            wmax = scaler.fisher_weight[i];
        }
        wsum += scaler.fisher_weight[i];
    }
    printf("{\"command\":\"fit-scaler\",\"ok\":true,\"status\":0,\"feat_dim\":%u,\"num_samples_in_bank\":%u,"
           "\"n_train\":%u,\"include_aug\":%u,\"enable_fisher\":%u,\"train_class_counts\":[%u,%u,%u,%u,%u],"
           "\"zero_variance_dims\":%u,\"fisher_weight_min\":%.17g,\"fisher_weight_max\":%.17g,"
           "\"fisher_weight_mean\":%.17g,\"eps_std\":%.17g,\"fisher_gamma\":%.17g,\"out\":",
           scaler.dim, bank.num_samples, n_train, include_aug, fisher,
           scaler.train_class_counts[0], scaler.train_class_counts[1], scaler.train_class_counts[2],
           scaler.train_class_counts[3], scaler.train_class_counts[4], zero_var, wmin, wmax,
           scaler.dim > 0 ? wsum / scaler.dim : 0.0, scaler.eps_std, scaler.fisher_gamma);
    rose_json_write_string(stdout, out_path);
    printf("}\n");
    rose_scaler_free(&scaler);
    bank_free(&bank);
    return 0;
}

/* ------------------------------------------------------------------------- */
/* select-k                                                                   */
/* ------------------------------------------------------------------------- */
static int split_csv_u32(const char *s, uint32_t *out, int max_n) {
    const char *p = s;
    int n = 0;
    if (s == NULL || *s == '\0') {
        return -1;
    }
    for (;;) {
        const char *comma = strchr(p, ',');
        size_t len = comma != NULL ? (size_t)(comma - p) : strlen(p);
        char tok[32];
        uint32_t v;
        if (len == 0 || len >= sizeof(tok) || n >= max_n) {
            return -1; /* empty token, token too long or more than max_n items */
        }
        memcpy(tok, p, len);
        tok[len] = '\0';
        if (!parse_u32(tok, &v)) {
            return -1;
        }
        out[n++] = v;
        if (comma == NULL) {
            break;
        }
        p = comma + 1;
    }
    return n;
}

static int split_csv_double(const char *s, double *out, int max_n) {
    const char *p = s;
    int n = 0;
    if (s == NULL || *s == '\0') {
        return -1;
    }
    for (;;) {
        const char *comma = strchr(p, ',');
        size_t len = comma != NULL ? (size_t)(comma - p) : strlen(p);
        char tok[64];
        double v;
        if (len == 0 || len >= sizeof(tok) || n >= max_n) {
            return -1;
        }
        memcpy(tok, p, len);
        tok[len] = '\0';
        if (!parse_double_str(tok, &v)) {
            return -1;
        }
        out[n++] = v;
        if (comma == NULL) {
            break;
        }
        p = comma + 1;
    }
    return n;
}

static int cmd_select_k(int argc, char **argv) {
    const char *bank_path = get_arg(argc, argv, "--bank", NULL);
    const char *scaler_path = get_arg(argc, argv, "--scaler", NULL);
    const char *ks_str = get_arg(argc, argv, "--ks", "1,3,5,7,9,11,15");
    const char *betas_str = get_arg(argc, argv, "--betas", "0.0,0.5");
    const char *out_csv = get_arg(argc, argv, "--out-csv", NULL);
    uint32_t include_aug = 1;
    uint32_t ks[64];
    double betas[32];
    int nks, nbetas;
    RoseEngine *eng = NULL;
    const FeatureBank *bank;
    uint32_t *val_rows = NULL;
    uint32_t n_val = 0;
    uint32_t i;
    int st;
    int best_ki = -1;
    int best_bi = -1;
    double best_acc = -1.0;
    double best_macro = -1.0;
    uint32_t dim;
    HeapItem *nbuf = NULL;
    uint32_t ncap;

    if (bank_path == NULL) {
        return print_error("select-k", ROSE_ERR_INVALID_ARG, "required: --bank <FEATURE_BANK_BIN>");
    }
    if (!parse_u32(get_arg(argc, argv, "--include-aug", "1"), &include_aug)) {
        return print_error("select-k", ROSE_ERR_INVALID_ARG, "invalid --include-aug");
    }
    nks = split_csv_u32(ks_str, ks, 64);
    nbetas = split_csv_double(betas_str, betas, 32);
    if (nks <= 0 || nbetas <= 0) {
        return print_error("select-k", ROSE_ERR_INVALID_ARG, "invalid --ks or --betas");
    }
    st = rose_engine_load(&eng, bank_path, scaler_path, 16u, include_aug ? 1 : 0);
    if (st != ROSE_OK) {
        return print_error("select-k", st, "rose_engine_load failed");
    }
    bank = rose_engine_bank(eng);
    dim = rose_engine_feat_dim(eng);
    val_rows = (uint32_t *)malloc((size_t)bank->num_samples * sizeof(uint32_t));
    if (val_rows == NULL) {
        rose_engine_free(eng);
        return print_error("select-k", ROSE_ERR_OUT_OF_MEMORY, "out of memory");
    }
    for (i = 0; i < bank->num_samples; ++i) {
        if (bank->splits[i] == (uint8_t)ROSE_SPLIT_VAL) {
            val_rows[n_val++] = i;
        }
    }
    if (n_val == 0) {
        free(val_rows);
        rose_engine_free(eng);
        return print_error("select-k", ROSE_ERR_EMPTY_INDEX, "no VAL samples in bank");
    }
    {
        uint32_t maxk = 0;
        for (int a = 0; a < nks; ++a) {
            if (ks[a] > maxk) {
                maxk = ks[a];
            }
        }
        ncap = maxk < rose_engine_n_train(eng) ? maxk : rose_engine_n_train(eng);
        nbuf = (HeapItem *)malloc((size_t)(ncap > 0 ? ncap : 1u) * sizeof(HeapItem));
        if (nbuf == NULL) {
            free(val_rows);
            rose_engine_free(eng);
            return print_error("select-k", ROSE_ERR_OUT_OF_MEMORY, "out of memory");
        }
    }

    {
        /* store grid results */
        double *acc = (double *)calloc((size_t)nks * (size_t)nbetas, sizeof(double));
        double *macro = (double *)calloc((size_t)nks * (size_t)nbetas, sizeof(double));
        uint32_t *correct = (uint32_t *)calloc((size_t)nks * (size_t)nbetas, sizeof(uint32_t));
        double *rec = (double *)calloc((size_t)nks * (size_t)nbetas * 5u, sizeof(double));
        uint32_t support[ROSE_NUM_CLASSES] = {0, 0, 0, 0, 0};
        for (i = 0; i < n_val; ++i) {
            int8_t lb = bank->labels[val_rows[i]];
            if (lb >= 0 && lb < (int8_t)ROSE_NUM_CLASSES) {
                support[(unsigned)lb] += 1u;
            }
        }
        if (acc == NULL || macro == NULL || correct == NULL || rec == NULL) {
            free(acc);
            free(macro);
            free(correct);
            free(rec);
            free(nbuf);
            free(val_rows);
            rose_engine_free(eng);
            return print_error("select-k", ROSE_ERR_OUT_OF_MEMORY, "out of memory");
        }
        for (int ki = 0; ki < nks; ++ki) {
            for (int bi = 0; bi < nbetas; ++bi) {
                uint32_t corr = 0;
                uint32_t per_class_correct[ROSE_NUM_CLASSES] = {0, 0, 0, 0, 0};
                for (i = 0; i < n_val; ++i) {
                    RosePredictResult res;
                    uint32_t row = val_rows[i];
                    st = rose_engine_predict_vector(eng, bank->features + (size_t)row * dim, (uint16_t)dim,
                                                     ks[ki], betas[bi], RETRIEVAL_BALLTREE_HEAP, &res,
                                                     nbuf, ncap);
                    if (st != ROSE_OK) {
                        free(acc);
                        free(macro);
                        free(correct);
                        free(rec);
                        free(nbuf);
                        free(val_rows);
                        rose_engine_free(eng);
                        return print_error("select-k", st, "predict failed");
                    }
                    if (res.pred_label == (int)bank->labels[row]) {
                        corr += 1u;
                        if (bank->labels[row] >= 0 && bank->labels[row] < (int8_t)ROSE_NUM_CLASSES) {
                            per_class_correct[(unsigned)bank->labels[row]] += 1u;
                        }
                    }
                }
                {
                    size_t gi = (size_t)ki * (size_t)nbetas + (size_t)bi;
                    int present = 0;
                    double mr = 0.0;
                    correct[gi] = corr;
                    acc[gi] = (double)corr / (double)n_val;
                    for (int c = 0; c < (int)ROSE_NUM_CLASSES; ++c) {
                        if (support[c] > 0) {
                            rec[gi * 5u + (size_t)c] = (double)per_class_correct[c] / (double)support[c];
                            mr += rec[gi * 5u + (size_t)c];
                            present += 1;
                        } else {
                            rec[gi * 5u + (size_t)c] = 0.0;
                        }
                    }
                    macro[gi] = present > 0 ? mr / present : 0.0;
                }
            }
        }
        /* best: accuracy max -> macro recall max -> smaller K -> smaller beta */
        for (int ki = 0; ki < nks; ++ki) {
            for (int bi = 0; bi < nbetas; ++bi) {
                size_t gi = (size_t)ki * (size_t)nbetas + (size_t)bi;
                int better = 0;
                if (best_ki < 0) {
                    better = 1;
                } else if (acc[gi] > best_acc + 1e-12) {
                    better = 1;
                } else if (fabs(acc[gi] - best_acc) <= 1e-12 && macro[gi] > best_macro + 1e-12) {
                    better = 1;
                } else if (fabs(acc[gi] - best_acc) <= 1e-12 && fabs(macro[gi] - best_macro) <= 1e-12) {
                    size_t bgi = (size_t)best_ki * (size_t)nbetas + (size_t)best_bi;
                    if (ks[ki] < ks[best_ki] ||
                        (ks[ki] == ks[best_ki] && betas[bi] < betas[best_bi])) {
                        (void)bgi;
                        better = 1;
                    }
                }
                if (better) {
                    best_ki = ki;
                    best_bi = bi;
                    best_acc = acc[gi];
                    best_macro = macro[gi];
                }
            }
        }
        printf("{\"command\":\"select-k\",\"ok\":true,\"status\":0,\"feat_dim\":%u,\"n_train\":%u,\"n_val\":%u,"
               "\"include_aug\":%u,\"ks\":[",
               dim, rose_engine_n_train(eng), n_val, include_aug);
        for (int ki = 0; ki < nks; ++ki) {
            printf("%s%u", ki == 0 ? "" : ",", ks[ki]);
        }
        printf("],\"betas\":[");
        for (int bi = 0; bi < nbetas; ++bi) {
            printf("%s%.17g", bi == 0 ? "" : ",", betas[bi]);
        }
        printf("],\"grid\":[");
        for (int ki = 0; ki < nks; ++ki) {
            for (int bi = 0; bi < nbetas; ++bi) {
                size_t gi = (size_t)ki * (size_t)nbetas + (size_t)bi;
                if (!(ki == 0 && bi == 0)) {
                    printf(",");
                }
                printf("{\"k\":%u,\"beta\":%.17g,\"total\":%u,\"correct\":%u,\"accuracy\":%.17g,"
                       "\"macro_recall\":%.17g,\"per_class_recall\":[",
                       ks[ki], betas[bi], n_val, correct[gi], acc[gi], macro[gi]);
                for (int c = 0; c < (int)ROSE_NUM_CLASSES; ++c) {
                    printf("%s%.17g", c == 0 ? "" : ",", rec[gi * 5u + (size_t)c]);
                }
                printf("],\"per_class_support\":[%u,%u,%u,%u,%u],\"is_best\":%s}",
                       support[0], support[1], support[2], support[3], support[4],
                       (ki == best_ki && bi == best_bi) ? "true" : "false");
            }
        }
        printf("],\"best\":{\"k\":%u,\"beta\":%.17g,\"accuracy\":%.17g,\"macro_recall\":%.17g,"
               "\"selection_rule\":\"VAL accuracy max -> macro recall max -> smaller K -> smaller beta\"}",
               ks[best_ki], betas[best_bi], best_acc, best_macro);
        if (out_csv != NULL) {
            FILE *fc = fopen(out_csv, "wb");
            if (fc != NULL) {
                fprintf(fc, "k,beta,total,correct,accuracy,macro_recall,recall_0,recall_1,recall_2,recall_3,recall_4\n");
                for (int ki = 0; ki < nks; ++ki) {
                    for (int bi = 0; bi < nbetas; ++bi) {
                        size_t gi = (size_t)ki * (size_t)nbetas + (size_t)bi;
                        fprintf(fc, "%u,%.17g,%u,%u,%.17g,%.17g,%.17g,%.17g,%.17g,%.17g,%.17g\n",
                                ks[ki], betas[bi], n_val, correct[gi], acc[gi], macro[gi],
                                rec[gi * 5u + 0], rec[gi * 5u + 1], rec[gi * 5u + 2],
                                rec[gi * 5u + 3], rec[gi * 5u + 4]);
                    }
                }
                fclose(fc);
                printf(",\"out_csv\":");
                rose_json_write_string(stdout, out_csv);
            }
        }
        printf("}\n");
        free(acc);
        free(macro);
        free(correct);
        free(rec);
    }
    free(nbuf);
    free(val_rows);
    rose_engine_free(eng);
    return 0;
}

/* ------------------------------------------------------------------------- */
/* verify-equiv                                                               */
/* ------------------------------------------------------------------------- */
typedef struct {
    int pred;
    uint32_t k_used;
    HeapItem *neighbors;
} ModePrediction;

static int cmd_verify_equiv(int argc, char **argv) {
    const char *bank_path = get_arg(argc, argv, "--bank", NULL);
    const char *scaler_path = get_arg(argc, argv, "--scaler", NULL);
    const char *modes_str = get_arg(argc, argv, "--modes", "linear,balltree,fullsort");
    const char *split_str = get_arg(argc, argv, "--split", "test");
    uint32_t k = 5;
    double beta = 0.0;
    uint32_t include_aug = 1;
    RoseEngine *eng = NULL;
    const FeatureBank *bank;
    uint32_t dim;
    int st;
    RoseRetrievalMode modes[4];
    int nmodes = 0;
    int split_sel;
    uint32_t *query_rows = NULL;
    uint32_t nq = 0;
    uint32_t i, mi;
    ModePrediction **preds = NULL;

    if (bank_path == NULL) {
        return print_error("verify-equiv", ROSE_ERR_INVALID_ARG, "required: --bank <FEATURE_BANK_BIN>");
    }
    if (!parse_u32(get_arg(argc, argv, "--k", "5"), &k) || k == 0) {
        return print_error("verify-equiv", ROSE_ERR_INVALID_ARG, "invalid --k");
    }
    if (!parse_double_str(get_arg(argc, argv, "--beta", "0.0"), &beta)) {
        return print_error("verify-equiv", ROSE_ERR_INVALID_ARG, "invalid --beta");
    }
    if (!parse_u32(get_arg(argc, argv, "--include-aug", "1"), &include_aug)) {
        return print_error("verify-equiv", ROSE_ERR_INVALID_ARG, "invalid --include-aug");
    }
    split_sel = parse_split_selector(split_str);
    if (split_sel == -1) {
        return print_error("verify-equiv", ROSE_ERR_INVALID_ARG, "invalid --split");
    }
    {
        const char *p = modes_str;
        if (modes_str == NULL || *modes_str == '\0') {
            return print_error("verify-equiv", ROSE_ERR_INVALID_ARG, "invalid --modes list");
        }
        for (;;) {
            const char *comma = strchr(p, ',');
            size_t len = comma != NULL ? (size_t)(comma - p) : strlen(p);
            char tok[32];
            RoseRetrievalMode m;
            if (len == 0 || len >= sizeof(tok) || nmodes >= 4) {
                return print_error("verify-equiv", ROSE_ERR_INVALID_ARG, "invalid --modes list");
            }
            memcpy(tok, p, len);
            tok[len] = '\0';
            if (!parse_mode(tok, &m)) {
                return print_error("verify-equiv", ROSE_ERR_INVALID_ARG, "invalid --modes entry");
            }
            modes[nmodes++] = m;
            if (comma == NULL) {
                break;
            }
            p = comma + 1;
        }
    }
    if (nmodes < 2) {
        return print_error("verify-equiv", ROSE_ERR_INVALID_ARG, "need at least two modes to verify");
    }
    st = rose_engine_load(&eng, bank_path, scaler_path, 16u, include_aug ? 1 : 0);
    if (st != ROSE_OK) {
        return print_error("verify-equiv", st, "rose_engine_load failed");
    }
    bank = rose_engine_bank(eng);
    dim = rose_engine_feat_dim(eng);
    query_rows = (uint32_t *)malloc((size_t)bank->num_samples * sizeof(uint32_t));
    if (query_rows == NULL) {
        rose_engine_free(eng);
        return print_error("verify-equiv", ROSE_ERR_OUT_OF_MEMORY, "out of memory");
    }
    for (i = 0; i < bank->num_samples; ++i) {
        if (split_sel == -2 || (int)bank->splits[i] == split_sel) {
            query_rows[nq++] = i;
        }
    }
    if (nq == 0) {
        free(query_rows);
        rose_engine_free(eng);
        return print_error("verify-equiv", ROSE_ERR_EMPTY_INDEX, "no samples for requested split");
    }
    preds = (ModePrediction **)calloc((size_t)nmodes, sizeof(ModePrediction *));
    if (preds == NULL) {
        free(query_rows);
        rose_engine_free(eng);
        return print_error("verify-equiv", ROSE_ERR_OUT_OF_MEMORY, "out of memory");
    }
    for (mi = 0; mi < (uint32_t)nmodes; ++mi) {
        preds[mi] = (ModePrediction *)calloc(nq, sizeof(ModePrediction));
        if (preds[mi] == NULL) {
            for (uint32_t mj = 0; mj <= mi; ++mj) {
                if (preds[mj] == NULL) {
                    continue;
                }
                for (i = 0; i < nq; ++i) {
                    free(preds[mj][i].neighbors);
                }
                free(preds[mj]);
            }
            free(preds);
            free(query_rows);
            rose_engine_free(eng);
            return print_error("verify-equiv", ROSE_ERR_OUT_OF_MEMORY, "out of memory");
        }
        for (i = 0; i < nq; ++i) {
            preds[mi][i].neighbors = (HeapItem *)calloc(k, sizeof(HeapItem));
            if (preds[mi][i].neighbors == NULL) {
                for (uint32_t mj = 0; mj <= mi; ++mj) {
                    if (preds[mj] == NULL) {
                        continue;
                    }
                    for (uint32_t qj = 0; qj < nq; ++qj) {
                        free(preds[mj][qj].neighbors);
                    }
                    free(preds[mj]);
                }
                free(preds);
                free(query_rows);
                rose_engine_free(eng);
                return print_error("verify-equiv", ROSE_ERR_OUT_OF_MEMORY, "out of memory");
            }
        }
    }
    for (mi = 0; mi < (uint32_t)nmodes; ++mi) {
        for (i = 0; i < nq; ++i) {
            RosePredictResult res;
            uint32_t row = query_rows[i];
            st = rose_engine_predict_vector(eng, bank->features + (size_t)row * dim, (uint16_t)dim, k, beta,
                                             modes[mi], &res, preds[mi][i].neighbors, k);
            if (st != ROSE_OK) {
                break;
            }
            preds[mi][i].pred = res.pred_label;
            preds[mi][i].k_used = res.k_used;
        }
        if (st != ROSE_OK) {
            break;
        }
    }
    if (st != ROSE_OK) {
        for (mi = 0; mi < (uint32_t)nmodes; ++mi) {
            for (i = 0; i < nq; ++i) {
                free(preds[mi][i].neighbors);
            }
            free(preds[mi]);
        }
        free(preds);
        free(query_rows);
        rose_engine_free(eng);
        return print_error("verify-equiv", st, "predict failed");
    }
    {
        uint64_t pred_mismatch_total = 0;
        uint64_t topk_mismatch_total = 0;
        double max_dist_diff = 0.0;
        uint32_t q;
        int pi;
        for (int a = 0; a < nmodes; ++a) {
            for (int b = a + 1; b < nmodes; ++b) {
                for (q = 0; q < nq; ++q) {
                    uint32_t j;
                    if (preds[a][q].pred != preds[b][q].pred) {
                        pred_mismatch_total += 1u;
                    }
                    if (preds[a][q].k_used != preds[b][q].k_used) {
                        topk_mismatch_total += 1u;
                    }
                    for (j = 0; j < preds[a][q].k_used && j < preds[b][q].k_used; ++j) {
                        HeapItem x = preds[a][q].neighbors[j];
                        HeapItem y = preds[b][q].neighbors[j];
                        double diff = fabs(x.dist - y.dist);
                        if (diff > max_dist_diff) {
                            max_dist_diff = diff;
                        }
                        if (x.sample_id != y.sample_id) {
                            topk_mismatch_total += 1u;
                        }
                    }
                }
            }
        }
        /* seq vs hash lookup over the full bank */
        {
            uint32_t seq_mismatch = 0;
            uint32_t hash_mismatch = 0;
            uint64_t seq_cmp = 0;
            uint64_t hash_cmp = 0;
            uint32_t hits = 0;
            const SampleSeqList *seq = rose_engine_seq(eng);
            const SampleHashIndex *ht = rose_engine_hash(eng);
            for (q = 0; q < bank->num_samples; ++q) {
                uint32_t idx = 0;
                uint32_t row = 0;
                OpsCounter ops;
                memset(&ops, 0, sizeof(ops));
                if (sl_find_linear(seq, bank->sample_ids[q], &idx, &ops) == ROSE_OK && idx == q) {
                    hits += 1u;
                } else {
                    seq_mismatch += 1u;
                }
                seq_cmp += ops.comparisons;
                memset(&ops, 0, sizeof(ops));
                if (hash_get(ht, bank->sample_ids[q], &row, &ops) == ROSE_OK && row == q) {
                    /* hit */
                } else {
                    hash_mismatch += 1u;
                }
                hash_cmp += ops.comparisons;
            }
            printf("{\"command\":\"verify-equiv\",\"ok\":%s,\"status\":%d,\"k\":%u,\"beta\":%.17g,\"split\":",
                   (pred_mismatch_total == 0 && topk_mismatch_total == 0 && max_dist_diff <= 1e-9) ? "true" : "false",
                   (pred_mismatch_total == 0 && topk_mismatch_total == 0 && max_dist_diff <= 1e-9) ? 0
                                                                                                    : ROSE_ERR_EQUIVALENCE,
                   k, beta);
            rose_json_write_string(stdout, split_str);
            printf(",\"samples_checked\":%u,\"modes\":[", nq);
            for (pi = 0; pi < nmodes; ++pi) {
                printf("%s", pi == 0 ? "" : ",");
                rose_json_write_string(stdout, rose_mode_name(modes[pi]));
            }
            printf("],\"differences\":%llu,\"prediction_mismatches\":%llu,\"topk_mismatches\":%llu,"
                   "\"max_distance_diff\":%.17g,\"tolerance\":1e-9,\"pairwise\":[",
                   (unsigned long long)(pred_mismatch_total + topk_mismatch_total), (unsigned long long)pred_mismatch_total,
                   (unsigned long long)topk_mismatch_total, max_dist_diff);
            {
                int first = 1;
                for (int a = 0; a < nmodes; ++a) {
                    for (int b = a + 1; b < nmodes; ++b) {
                        uint64_t pm = 0, tm = 0;
                        double md = 0.0;
                        for (q = 0; q < nq; ++q) {
                            uint32_t j;
                            if (preds[a][q].pred != preds[b][q].pred) {
                                pm += 1u;
                            }
                            if (preds[a][q].k_used != preds[b][q].k_used) {
                                tm += 1u;
                            }
                            for (j = 0; j < preds[a][q].k_used && j < preds[b][q].k_used; ++j) {
                                double diff = fabs(preds[a][q].neighbors[j].dist - preds[b][q].neighbors[j].dist);
                                if (diff > md) {
                                    md = diff;
                                }
                                if (preds[a][q].neighbors[j].sample_id != preds[b][q].neighbors[j].sample_id) {
                                    tm += 1u;
                                }
                            }
                        }
                        if (!first) {
                            printf(",");
                        }
                        first = 0;
                        printf("{\"left\":");
                        rose_json_write_string(stdout, rose_mode_name(modes[a]));
                        printf(",\"right\":");
                        rose_json_write_string(stdout, rose_mode_name(modes[b]));
                        printf(",\"prediction_mismatches\":%llu,\"topk_mismatches\":%llu,\"max_distance_diff\":%.17g}",
                               (unsigned long long)pm, (unsigned long long)tm, md);
                    }
                }
            }
            printf("],\"lookup_check\":{\"samples_checked\":%u,\"seq_vs_hash_mismatches\":%u,"
                   "\"hash_mismatches\":%u,\"seq_comparisons\":%llu,\"hash_comparisons\":%llu,\"hits\":%u}}\n",
                   bank->num_samples, seq_mismatch, hash_mismatch, (unsigned long long)seq_cmp,
                   (unsigned long long)hash_cmp, hits);
            if (seq_mismatch != 0 || hash_mismatch != 0 || pred_mismatch_total != 0 ||
                topk_mismatch_total != 0 || max_dist_diff > 1e-9) {
                st = ROSE_ERR_EQUIVALENCE;
            } else {
                st = 0;
            }
        }
    }
    for (mi = 0; mi < (uint32_t)nmodes; ++mi) {
        for (i = 0; i < nq; ++i) {
            free(preds[mi][i].neighbors);
        }
        free(preds[mi]);
    }
    free(preds);
    free(query_rows);
    rose_engine_free(eng);
    return st;
}

/* ------------------------------------------------------------------------- */
/* predict-one                                                                */
/* ------------------------------------------------------------------------- */
static int cmd_predict_one(int argc, char **argv) {
    const char *bank_path = get_arg(argc, argv, "--train-bank", NULL);
    const char *scaler_path = get_arg(argc, argv, "--scaler", NULL);
    const char *query_bin = get_arg(argc, argv, "--query-bin", NULL);
    uint32_t k = 5;
    double beta = 0.0;
    RoseRetrievalMode mode = RETRIEVAL_BALLTREE_HEAP;
    int compare_modes = has_flag(argc, argv, "--compare-modes");
    uint32_t include_aug = 1;
    uint32_t leaf_size = ROSE_DEFAULT_LEAF_SIZE;
    RoseEngine *eng = NULL;
    float *qvec = NULL;
    uint32_t qdim = 0;
    int st;
    HeapItem *nbuf = NULL;
    RosePredictResult res;

    if (bank_path == NULL || query_bin == NULL) {
        return print_error("predict-one", ROSE_ERR_INVALID_ARG,
                            "required: --train-bank <BANK> --query-bin <QUERY_VEC_BIN|->");
    }
    if (!parse_u32(get_arg(argc, argv, "--k", "5"), &k) || k == 0) {
        return print_error("predict-one", ROSE_ERR_INVALID_ARG, "invalid --k");
    }
    if (!parse_double_str(get_arg(argc, argv, "--beta", "0.0"), &beta)) {
        return print_error("predict-one", ROSE_ERR_INVALID_ARG, "invalid --beta");
    }
    if (!parse_mode(get_arg(argc, argv, "--mode", "balltree"), &mode)) {
        return print_error("predict-one", ROSE_ERR_INVALID_ARG, "invalid --mode");
    }
    if (!parse_u32(get_arg(argc, argv, "--include-aug", "1"), &include_aug)) {
        return print_error("predict-one", ROSE_ERR_INVALID_ARG, "invalid --include-aug");
    }
    if (!parse_u32(get_arg(argc, argv, "--leaf-size", "16"), &leaf_size)) {
        return print_error("predict-one", ROSE_ERR_INVALID_ARG, "invalid --leaf-size");
    }
    st = query_vec_read(query_bin, &qvec, &qdim);
    if (st != ROSE_OK) {
        return print_error("predict-one", st, "failed to read query vector");
    }
    st = rose_engine_load(&eng, bank_path, scaler_path, leaf_size, include_aug ? 1 : 0);
    if (st != ROSE_OK) {
        free(qvec);
        return print_error("predict-one", st, "rose_engine_load failed");
    }
    if (qdim != rose_engine_feat_dim(eng)) {
        free(qvec);
        rose_engine_free(eng);
        return print_error("predict-one", ROSE_ERR_DIM_MISMATCH, "query vector dim != engine feat_dim");
    }
    nbuf = (HeapItem *)calloc((size_t)k, sizeof(HeapItem));
    if (nbuf == NULL) {
        free(qvec);
        rose_engine_free(eng);
        return print_error("predict-one", ROSE_ERR_OUT_OF_MEMORY, "out of memory");
    }
    st = rose_engine_predict_vector(eng, qvec, (uint16_t)qdim, k, beta, mode, &res, nbuf, k);
    if (st != ROSE_OK) {
        free(nbuf);
        free(qvec);
        rose_engine_free(eng);
        return print_error("predict-one", st, "prediction failed");
    }
    printf("{\"command\":\"predict-one\",\"ok\":true,\"status\":0,\"mode\":");
    rose_json_write_string(stdout, rose_mode_name(mode));
    printf(",\"k_requested\":%u,\"k_used\":%u,\"beta\":%.17g,\"feat_dim\":%u,\"pred_label\":%d,"
           "\"pred_en\":",
           res.k_requested, res.k_used, res.beta, (unsigned)res.feat_dim, res.pred_label);
    rose_json_write_string(stdout, label_en(res.pred_label));
    printf(",\"pred_zh\":");
    rose_json_write_string(stdout, label_cn(res.pred_label));
    printf(",\"scores\":[");
    for (int c = 0; c < (int)ROSE_NUM_CLASSES; ++c) {
        printf("%s%.17g", c == 0 ? "" : ",", res.score[c]);
    }
    printf("],\"votes\":[");
    for (int c = 0; c < (int)ROSE_NUM_CLASSES; ++c) {
        printf("%s%u", c == 0 ? "" : ",", res.votes[c]);
    }
    printf("],\"dist_sum\":[");
    for (int c = 0; c < (int)ROSE_NUM_CLASSES; ++c) {
        printf("%s%.17g", c == 0 ? "" : ",", res.dist_sum[c]);
    }
    printf("],\"tie_break_level\":%d,\"neighbors\":[", res.tie_break_level);
    for (uint32_t i = 0; i < res.k_used; ++i) {
        if (i > 0) {
            printf(",");
        }
        print_neighbor_json(&nbuf[i], (int)(i + 1u));
    }
    printf("],\"ops\":");
    print_ops_json(&res.ops);
    if (compare_modes) {
        RosePredictResult r_lin, r_bt;
        HeapItem *nb_lin = (HeapItem *)calloc((size_t)k, sizeof(HeapItem));
        HeapItem *nb_bt = (HeapItem *)calloc((size_t)k, sizeof(HeapItem));
        int eq_ok = 1;
        uint32_t diffs = 0;
        double max_diff = 0.0;
        if (nb_lin == NULL || nb_bt == NULL) {
            free(nb_lin);
            free(nb_bt);
            free(nbuf);
            free(qvec);
            rose_engine_free(eng);
            return print_error("predict-one", ROSE_ERR_OUT_OF_MEMORY, "out of memory");
        }
        st = rose_engine_predict_vector(eng, qvec, (uint16_t)qdim, k, beta, RETRIEVAL_LINEAR_HEAP, &r_lin,
                                         nb_lin, k);
        if (st == ROSE_OK) {
            st = rose_engine_predict_vector(eng, qvec, (uint16_t)qdim, k, beta, RETRIEVAL_BALLTREE_HEAP, &r_bt,
                                             nb_bt, k);
        }
        if (st != ROSE_OK) {
            free(nb_lin);
            free(nb_bt);
            free(nbuf);
            free(qvec);
            rose_engine_free(eng);
            return print_error("predict-one", st, "compare-modes prediction failed");
        }
        if (r_lin.pred_label != r_bt.pred_label) {
            eq_ok = 0;
            diffs += 1u;
        }
        if (r_lin.k_used != r_bt.k_used) {
            eq_ok = 0;
            diffs += 1u;
        }
        for (uint32_t i = 0; i < r_lin.k_used && i < r_bt.k_used; ++i) {
            double dd = fabs(nb_lin[i].dist - nb_bt[i].dist);
            if (dd > max_diff) {
                max_diff = dd;
            }
            if (nb_lin[i].sample_id != nb_bt[i].sample_id || dd > 1e-9) {
                eq_ok = 0;
                diffs += 1u;
            }
        }
        printf(",\"compare_modes\":{\"linear\":{\"pred_label\":%d,\"pred_en\":", r_lin.pred_label);
        rose_json_write_string(stdout, label_en(r_lin.pred_label));
        printf(",\"pred_zh\":");
        rose_json_write_string(stdout, label_cn(r_lin.pred_label));
        printf(",\"scores\":[");
        for (int c = 0; c < (int)ROSE_NUM_CLASSES; ++c) {
            printf("%s%.17g", c == 0 ? "" : ",", r_lin.score[c]);
        }
        printf("],\"votes\":[");
        for (int c = 0; c < (int)ROSE_NUM_CLASSES; ++c) {
            printf("%s%u", c == 0 ? "" : ",", r_lin.votes[c]);
        }
        printf("],\"dist_sum\":[");
        for (int c = 0; c < (int)ROSE_NUM_CLASSES; ++c) {
            printf("%s%.17g", c == 0 ? "" : ",", r_lin.dist_sum[c]);
        }
        printf("],\"tie_break_level\":%d,\"neighbors\":[", r_lin.tie_break_level);
        for (uint32_t i = 0; i < r_lin.k_used; ++i) {
            if (i > 0) {
                printf(",");
            }
            print_neighbor_json(&nb_lin[i], (int)(i + 1u));
        }
        printf("],\"ops\":");
        print_ops_json(&r_lin.ops);
        printf("},\"balltree\":{\"pred_label\":%d,\"pred_en\":", r_bt.pred_label);
        rose_json_write_string(stdout, label_en(r_bt.pred_label));
        printf(",\"pred_zh\":");
        rose_json_write_string(stdout, label_cn(r_bt.pred_label));
        printf(",\"scores\":[");
        for (int c = 0; c < (int)ROSE_NUM_CLASSES; ++c) {
            printf("%s%.17g", c == 0 ? "" : ",", r_bt.score[c]);
        }
        printf("],\"votes\":[");
        for (int c = 0; c < (int)ROSE_NUM_CLASSES; ++c) {
            printf("%s%u", c == 0 ? "" : ",", r_bt.votes[c]);
        }
        printf("],\"dist_sum\":[");
        for (int c = 0; c < (int)ROSE_NUM_CLASSES; ++c) {
            printf("%s%.17g", c == 0 ? "" : ",", r_bt.dist_sum[c]);
        }
        printf("],\"tie_break_level\":%d,\"neighbors\":[", r_bt.tie_break_level);
        for (uint32_t i = 0; i < r_bt.k_used; ++i) {
            if (i > 0) {
                printf(",");
            }
            print_neighbor_json(&nb_bt[i], (int)(i + 1u));
        }
        printf("],\"ops\":");
        print_ops_json(&r_bt.ops);
        printf("},\"equivalent\":%s,\"differences\":%u,\"max_distance_diff\":%.17g,"
               "\"equivalence\":\"%s (%u diffs)\"}",
               eq_ok ? "true" : "false", diffs, max_diff, eq_ok ? "PASS" : "FAIL", diffs);
        free(nb_lin);
        free(nb_bt);
    }
    printf("}\n");
    free(nbuf);
    free(qvec);
    rose_engine_free(eng);
    return 0;
}

/* ------------------------------------------------------------------------- */
/* predict-batch                                                              */
/* ------------------------------------------------------------------------- */
static int cmd_predict_batch(int argc, char **argv) {
    const char *bank_path = get_arg(argc, argv, "--bank", NULL);
    const char *scaler_path = get_arg(argc, argv, "--scaler", NULL);
    const char *split_str = get_arg(argc, argv, "--split", "test");
    const char *out_pred = get_arg(argc, argv, "--out-pred", NULL);
    const char *out_cm = get_arg(argc, argv, "--out-cm", NULL);
    const char *filter_str = get_arg(argc, argv, "--filter-pair", NULL);
    const char *out_pair = get_arg(argc, argv, "--out-pair", NULL);
    const char *out_errors = get_arg(argc, argv, "--out-errors", NULL);
    uint32_t k = 5;
    double beta = 0.0;
    uint32_t include_aug = 1;
    RoseRetrievalMode mode = RETRIEVAL_BALLTREE_HEAP;
    RoseEngine *eng = NULL;
    const FeatureBank *bank;
    uint32_t dim;
    int st;
    int split_sel;
    int filter_u = -1, filter_v = -1;
    uint32_t *query_rows = NULL;
    uint32_t nq = 0;
    HeapItem *nbuf = NULL;
    FILE *fp = NULL;
    FILE *fe = NULL;
    int cm[ROSE_NUM_CLASSES][ROSE_NUM_CLASSES];
    uint32_t *q_sample_ids = NULL;
    uint32_t *q_orig_order = NULL;
    char (*q_display)[32] = NULL;
    int8_t *q_true = NULL;
    int8_t *q_pred = NULL;
    OpsCounter ops_total;
    uint32_t correct_total = 0;

    if (bank_path == NULL || out_pred == NULL || out_cm == NULL) {
        return print_error("predict-batch", ROSE_ERR_INVALID_ARG,
                            "required: --bank <BANK> --out-pred <PRED_CSV> --out-cm <CM_CSV>");
    }
    if (!parse_u32(get_arg(argc, argv, "--k", "5"), &k) || k == 0) {
        return print_error("predict-batch", ROSE_ERR_INVALID_ARG, "invalid --k");
    }
    if (!parse_double_str(get_arg(argc, argv, "--beta", "0.0"), &beta)) {
        return print_error("predict-batch", ROSE_ERR_INVALID_ARG, "invalid --beta");
    }
    if (!parse_mode(get_arg(argc, argv, "--mode", "balltree"), &mode)) {
        return print_error("predict-batch", ROSE_ERR_INVALID_ARG, "invalid --mode");
    }
    if (!parse_u32(get_arg(argc, argv, "--include-aug", "1"), &include_aug)) {
        return print_error("predict-batch", ROSE_ERR_INVALID_ARG, "invalid --include-aug");
    }
    split_sel = parse_split_selector(split_str);
    if (split_sel == -1) {
        return print_error("predict-batch", ROSE_ERR_INVALID_ARG, "invalid --split");
    }
    if (filter_str != NULL) {
        char fbuf[64];
        char *comma;
        if (strlen(filter_str) >= sizeof(fbuf)) {
            return print_error("predict-batch", ROSE_ERR_INVALID_ARG, "invalid --filter-pair");
        }
        strcpy(fbuf, filter_str);
        comma = strchr(fbuf, ',');
        if (comma == NULL) {
            return print_error("predict-batch", ROSE_ERR_INVALID_ARG, "invalid --filter-pair (use u,v)");
        }
        *comma = '\0';
        if (!parse_int(fbuf, &filter_u) || !parse_int(comma + 1, &filter_v) ||
            filter_u < 0 || filter_u >= (int)ROSE_NUM_CLASSES || filter_v < 0 ||
            filter_v >= (int)ROSE_NUM_CLASSES) {
            return print_error("predict-batch", ROSE_ERR_INVALID_ARG, "invalid --filter-pair range");
        }
    }
    st = rose_engine_load(&eng, bank_path, scaler_path, 16u, include_aug ? 1 : 0);
    if (st != ROSE_OK) {
        return print_error("predict-batch", st, "rose_engine_load failed");
    }
    bank = rose_engine_bank(eng);
    dim = rose_engine_feat_dim(eng);
    query_rows = (uint32_t *)malloc((size_t)bank->num_samples * sizeof(uint32_t));
    if (query_rows == NULL) {
        rose_engine_free(eng);
        return print_error("predict-batch", ROSE_ERR_OUT_OF_MEMORY, "out of memory");
    }
    for (uint32_t i = 0; i < bank->num_samples; ++i) {
        if (split_sel == -2 || (int)bank->splits[i] == split_sel) {
            query_rows[nq++] = i;
        }
    }
    if (nq == 0) {
        free(query_rows);
        rose_engine_free(eng);
        return print_error("predict-batch", ROSE_ERR_EMPTY_INDEX, "no samples for requested split");
    }
    nbuf = (HeapItem *)calloc((size_t)k, sizeof(HeapItem));
    q_sample_ids = (uint32_t *)calloc(nq, sizeof(uint32_t));
    q_orig_order = (uint32_t *)calloc(nq, sizeof(uint32_t));
    q_display = (char (*)[32])calloc(nq, 32u);
    q_true = (int8_t *)calloc(nq, sizeof(int8_t));
    q_pred = (int8_t *)calloc(nq, sizeof(int8_t));
    if (nbuf == NULL || q_sample_ids == NULL || q_orig_order == NULL || q_display == NULL ||
        q_true == NULL || q_pred == NULL) {
        free(nbuf);
        free(q_sample_ids);
        free(q_orig_order);
        free(q_display);
        free(q_true);
        free(q_pred);
        free(query_rows);
        rose_engine_free(eng);
        return print_error("predict-batch", ROSE_ERR_OUT_OF_MEMORY, "out of memory");
    }
    cm_zero(cm);
    memset(&ops_total, 0, sizeof(ops_total));
    fp = fopen(out_pred, "wb");
    if (fp == NULL) {
        free(nbuf);
        free(query_rows);
        rose_engine_free(eng);
        return print_error("predict-batch", ROSE_ERR_IO, "cannot open --out-pred");
    }
    fprintf(fp, "sample_id,display_id,split,true_label,true_label_zh,pred_label,pred_label_zh,is_correct,"
                "k_used,beta_used,retrieval_mode,top1_neighbor_id,top1_dist,"
                "score_0,score_1,score_2,score_3,score_4,votes_0,votes_1,votes_2,votes_3,votes_4,"
                "tie_break_level,dist_evals\n");
    if (out_errors != NULL) {
        fe = fopen(out_errors, "wb");
        if (fe != NULL) {
            fprintf(fe, "sample_id,display_id,true_label,true_label_zh,pred_label,pred_label_zh,top1_neighbor_id,top1_dist\n");
        }
    }
    for (uint32_t qi = 0; qi < nq; ++qi) {
        uint32_t row = query_rows[qi];
        RosePredictResult res;
        HeapItem *nbrs;
        char disp[32];
        st = rose_engine_predict_vector(eng, bank->features + (size_t)row * dim, (uint16_t)dim, k, beta, mode,
                                         &res, nbuf, k);
        if (st != ROSE_OK) {
            fclose(fp);
            if (fe != NULL) {
                fclose(fe);
            }
            free(nbuf);
            free(query_rows);
            rose_engine_free(eng);
            return print_error("predict-batch", st, "predict failed");
        }
        rose_format_display_id(bank->sample_ids[row], bank->splits[row], rose_engine_n_orig(eng),
                                rose_engine_aug_factor(eng), disp, sizeof(disp));
        q_sample_ids[qi] = bank->sample_ids[row];
        q_orig_order[qi] = row;
        (void)snprintf(q_display[qi], 32u, "%s", disp);
        q_true[qi] = bank->labels[row];
        q_pred[qi] = (int8_t)res.pred_label;
        if (res.pred_label == (int)bank->labels[row]) {
            correct_total += 1u;
        }
        (void)cm_add(cm, (int)bank->labels[row], res.pred_label);
        ops_total.dist_calcs += res.ops.dist_calcs;
        ops_total.comparisons += res.ops.comparisons;
        ops_total.swaps_or_moves += res.ops.swaps_or_moves;
        ops_total.nodes_visited += res.ops.nodes_visited;
        ops_total.nodes_pruned += res.ops.nodes_pruned;
        ops_total.points_pruned_annular += res.ops.points_pruned_annular;
        ops_total.extra_bytes += res.ops.extra_bytes;
        nbrs = nbuf;
        fprintf(fp, "%u,%s,%s,%d,%s,%d,%s,%d,%u,%.17g,%s,", bank->sample_ids[row], disp,
                rose_split_name(bank->splits[row]), (int)bank->labels[row],
                label_cn((int)bank->labels[row]), res.pred_label, label_cn(res.pred_label),
                res.pred_label == (int)bank->labels[row] ? 1 : 0, res.k_used, beta,
                rose_mode_name(res.mode));
        if (res.k_used > 0) {
            fprintf(fp, "%u,%.17g,", nbrs[0].sample_id, nbrs[0].dist);
        } else {
            fprintf(fp, "0,0.0,");
        }
        for (int c = 0; c < (int)ROSE_NUM_CLASSES; ++c) {
            fprintf(fp, "%.17g,", res.score[c]);
        }
        for (int c = 0; c < (int)ROSE_NUM_CLASSES; ++c) {
            fprintf(fp, "%u,", res.votes[c]);
        }
        fprintf(fp, "%d,%llu\n", res.tie_break_level, (unsigned long long)res.ops.dist_calcs);
        if (fe != NULL && res.pred_label != (int)bank->labels[row]) {
            fprintf(fe, "%u,%s,%d,%s,%d,%s,%u,%.17g\n", bank->sample_ids[row], disp,
                    (int)bank->labels[row], label_cn((int)bank->labels[row]), res.pred_label,
                    label_cn(res.pred_label), res.k_used > 0 ? nbrs[0].sample_id : 0u,
                    res.k_used > 0 ? nbrs[0].dist : 0.0);
        }
    }
    fclose(fp);
    if (fe != NULL) {
        fclose(fe);
    }
    st = cm_export_csv(cm, out_cm);
    if (st != ROSE_OK) {
        free(nbuf);
        free(query_rows);
        rose_engine_free(eng);
        return print_error("predict-batch", st, "failed to write --out-cm");
    }
    {
        int row_totals[ROSE_NUM_CLASSES];
        double per_class_recall[ROSE_NUM_CLASSES];
        for (int c = 0; c < (int)ROSE_NUM_CLASSES; ++c) {
            int rt = 0;
            for (int j = 0; j < (int)ROSE_NUM_CLASSES; ++j) {
                rt += cm[c][j];
            }
            row_totals[c] = rt;
            per_class_recall[c] = rt > 0 ? (double)cm[c][c] / (double)rt : 0.0;
        }
        printf("{\"command\":\"predict-batch\",\"ok\":true,\"status\":0,\"split\":");
        rose_json_write_string(stdout, rose_split_name((uint8_t)(split_sel < 0 ? ROSE_SPLIT_TEST : split_sel)));
        printf(",\"k\":%u,\"beta\":%.17g,\"mode\":", k, beta);
        rose_json_write_string(stdout, rose_mode_name(mode));
        printf(",\"total\":%u,\"correct\":%u,\"accuracy\":%.17g,\"confusion_matrix\":[", nq, correct_total,
               nq > 0 ? (double)correct_total / (double)nq : 0.0);
        for (int r = 0; r < (int)ROSE_NUM_CLASSES; ++r) {
            if (r > 0) {
                printf(",");
            }
            printf("[%d,%d,%d,%d,%d]", cm[r][0], cm[r][1], cm[r][2], cm[r][3], cm[r][4]);
        }
        printf("],\"row_totals\":[%d,%d,%d,%d,%d],\"per_class_recall\":[%.17g,%.17g,%.17g,%.17g,%.17g],"
               "\"out_pred\":",
               row_totals[0], row_totals[1], row_totals[2], row_totals[3], row_totals[4],
               per_class_recall[0], per_class_recall[1], per_class_recall[2], per_class_recall[3],
               per_class_recall[4]);
        rose_json_write_string(stdout, out_pred);
        printf(",\"out_cm\":");
        rose_json_write_string(stdout, out_cm);
        printf(",\"out_errors\":");
        if (out_errors != NULL) {
            rose_json_write_string(stdout, out_errors);
        } else {
            printf("null");
        }
        printf(",\"filter_pair\":");
        if (filter_u >= 0 && filter_v >= 0) {
            uint32_t count = 0;
            for (uint32_t qi = 0; qi < nq; ++qi) {
                if ((int)q_true[qi] == filter_u && (int)q_pred[qi] == filter_v) {
                    count += 1u;
                }
            }
            printf("{\"true_label\":%d,\"pred_label\":%d,\"true_en\":", filter_u, filter_v);
            rose_json_write_string(stdout, label_en(filter_u));
            printf(",\"true_zh\":");
            rose_json_write_string(stdout, label_cn(filter_u));
            printf(",\"pred_en\":");
            rose_json_write_string(stdout, label_en(filter_v));
            printf(",\"pred_zh\":");
            rose_json_write_string(stdout, label_cn(filter_v));
            printf(",\"count\":%u,\"sample_ids\":[", count);
            {
                int first = 1;
                for (uint32_t qi = 0; qi < nq; ++qi) {
                    if ((int)q_true[qi] == filter_u && (int)q_pred[qi] == filter_v) {
                        printf("%s%u", first ? "" : ",", q_sample_ids[qi]);
                        first = 0;
                    }
                }
            }
            printf("],\"display_ids\":[");
            {
                int first = 1;
                for (uint32_t qi = 0; qi < nq; ++qi) {
                    if ((int)q_true[qi] == filter_u && (int)q_pred[qi] == filter_v) {
                        printf("%s\"%s\"", first ? "" : ",", q_display[qi]);
                        first = 0;
                    }
                }
            }
            printf("]}");
            if (out_pair != NULL) {
                FILE *fpp = fopen(out_pair, "wb");
                if (fpp != NULL) {
                    fprintf(fpp, "sample_id,display_id,true_label,pred_label\n");
                    for (uint32_t qi = 0; qi < nq; ++qi) {
                        if ((int)q_true[qi] == filter_u && (int)q_pred[qi] == filter_v) {
                            fprintf(fpp, "%u,%s,%d,%d\n", q_sample_ids[qi], q_display[qi],
                                    (int)q_true[qi], (int)q_pred[qi]);
                        }
                    }
                    fclose(fpp);
                }
            }
        } else {
            printf("null");
        }
        printf(",\"ops_totals\":");
        print_ops_json(&ops_total);
        printf("}\n");
    }
    free(nbuf);
    free(q_sample_ids);
    free(q_orig_order);
    free(q_display);
    free(q_true);
    free(q_pred);
    free(query_rows);
    rose_engine_free(eng);
    return 0;
}

/* ------------------------------------------------------------------------- */
/* bench                                                                       */
/* ------------------------------------------------------------------------- */
typedef struct {
    double trials[8];
    int nt;
    double median;
    OpsCounter ops;
} TimingResult;

static void time_predictions(RoseEngine *eng, const FeatureBank *bank, const uint32_t *rows, uint32_t nq,
                              uint32_t k, double beta, RoseRetrievalMode mode, int trials,
                              TimingResult *out) {
    int t;
    uint32_t i;
    HeapItem *nb = (HeapItem *)calloc((size_t)k, sizeof(HeapItem));
    memset(out, 0, sizeof(*out));
    out->nt = trials;
    for (t = 0; t < trials; ++t) {
        double t0 = rose_monotonic_ms();
        OpsCounter acc;
        memset(&acc, 0, sizeof(acc));
        for (i = 0; i < nq; ++i) {
            RosePredictResult res;
            uint32_t row = rows[i];
            (void)rose_engine_predict_vector(eng, bank->features + (size_t)row * bank->feat_dim,
                                              (uint16_t)bank->feat_dim, k, beta, mode, &res, nb, k);
            acc.dist_calcs += res.ops.dist_calcs;
            acc.comparisons += res.ops.comparisons;
            acc.swaps_or_moves += res.ops.swaps_or_moves;
            acc.nodes_visited += res.ops.nodes_visited;
            acc.nodes_pruned += res.ops.nodes_pruned;
            acc.points_pruned_annular += res.ops.points_pruned_annular;
        }
        out->trials[t] = rose_monotonic_ms() - t0;
        out->ops = acc;
    }
    out->median = median_of(out->trials, trials);
    free(nb);
}

static int cmd_bench(int argc, char **argv) {
    const char *bank_path = get_arg(argc, argv, "--bank", NULL);
    const char *scaler_path = get_arg(argc, argv, "--scaler", NULL);
    const char *out_path = get_arg(argc, argv, "--out", NULL);
    const char *sizes_str = get_arg(argc, argv, "--sizes", "500,1500,4000");
    uint32_t k = 5;
    double beta = 0.0;
    uint32_t leaf_size = 16;
    uint32_t trials = 3;
    uint32_t include_aug = 1;
    RoseEngine *eng = NULL;
    const FeatureBank *bank;
    uint32_t dim;
    int st;
    uint32_t *test_rows = NULL;
    uint32_t nq = 0;
    HeapItem *nbuf = NULL;
    TimingResult t_lin, t_bt, t_fs;
    double preprocess_trials[8];
    double build_trials[8];
    double preprocess_ms = 0.0;
    double build_ms = 0.0;

    if (bank_path == NULL || out_path == NULL) {
        return print_error("bench", ROSE_ERR_INVALID_ARG,
                            "required: --bank <BANK> --out <BENCH_JSON>");
    }
    if (!parse_u32(get_arg(argc, argv, "--k", "5"), &k) || k == 0) {
        return print_error("bench", ROSE_ERR_INVALID_ARG, "invalid --k");
    }
    if (!parse_double_str(get_arg(argc, argv, "--beta", "0.0"), &beta)) {
        return print_error("bench", ROSE_ERR_INVALID_ARG, "invalid --beta");
    }
    if (!parse_u32(get_arg(argc, argv, "--leaf-size", "16"), &leaf_size) || leaf_size == 0) {
        return print_error("bench", ROSE_ERR_INVALID_ARG, "invalid --leaf-size");
    }
    if (!parse_u32(get_arg(argc, argv, "--trials", "3"), &trials) || trials == 0 || trials > 8) {
        return print_error("bench", ROSE_ERR_INVALID_ARG, "invalid --trials (1..8)");
    }
    if (!parse_u32(get_arg(argc, argv, "--include-aug", "1"), &include_aug)) {
        return print_error("bench", ROSE_ERR_INVALID_ARG, "invalid --include-aug");
    }
    st = rose_engine_load(&eng, bank_path, scaler_path, leaf_size, include_aug ? 1 : 0);
    if (st != ROSE_OK) {
        return print_error("bench", st, "rose_engine_load failed");
    }
    bank = rose_engine_bank(eng);
    dim = rose_engine_feat_dim(eng);
    test_rows = (uint32_t *)malloc((size_t)bank->num_samples * sizeof(uint32_t));
    if (test_rows == NULL) {
        rose_engine_free(eng);
        return print_error("bench", ROSE_ERR_OUT_OF_MEMORY, "out of memory");
    }
    for (uint32_t i = 0; i < bank->num_samples; ++i) {
        if (bank->splits[i] == (uint8_t)ROSE_SPLIT_TEST) {
            test_rows[nq++] = i;
        }
    }
    if (nq == 0) {
        free(test_rows);
        rose_engine_free(eng);
        return print_error("bench", ROSE_ERR_EMPTY_INDEX, "no TEST samples in bank");
    }
    nbuf = (HeapItem *)calloc((size_t)k, sizeof(HeapItem));
    if (nbuf == NULL) {
        free(test_rows);
        rose_engine_free(eng);
        return print_error("bench", ROSE_ERR_OUT_OF_MEMORY, "out of memory");
    }
    /* 1) Equivalence gate (linear vs balltree vs fullsort) */
    {
        uint32_t i;
        uint64_t diffs = 0;
        double max_diff = 0.0;
        for (i = 0; i < nq; ++i) {
            uint32_t row = test_rows[i];
            RosePredictResult r1, r2, r3;
            HeapItem n1[64], n2[64], n3[64];
            uint32_t kk = k < 64u ? k : 64u;
            if (k > 64u) {
                free(nbuf);
                free(test_rows);
                rose_engine_free(eng);
                return print_error("bench", ROSE_ERR_INVALID_ARG, "bench supports k <= 64");
            }
            (void)rose_engine_predict_vector(eng, bank->features + (size_t)row * dim, (uint16_t)dim, k, beta,
                                              RETRIEVAL_LINEAR_HEAP, &r1, n1, kk);
            (void)rose_engine_predict_vector(eng, bank->features + (size_t)row * dim, (uint16_t)dim, k, beta,
                                              RETRIEVAL_BALLTREE_HEAP, &r2, n2, kk);
            (void)rose_engine_predict_vector(eng, bank->features + (size_t)row * dim, (uint16_t)dim, k, beta,
                                              RETRIEVAL_LINEAR_FULLSORT, &r3, n3, kk);
            if (r1.pred_label != r2.pred_label || r1.pred_label != r3.pred_label ||
                r1.k_used != r2.k_used || r1.k_used != r3.k_used) {
                diffs += 1u;
            }
            for (uint32_t j = 0; j < r1.k_used && j < r2.k_used && j < r3.k_used; ++j) {
                double d12 = fabs(n1[j].dist - n2[j].dist);
                double d13 = fabs(n1[j].dist - n3[j].dist);
                if (d12 > max_diff) {
                    max_diff = d12;
                }
                if (d13 > max_diff) {
                    max_diff = d13;
                }
                if (n1[j].sample_id != n2[j].sample_id || n1[j].sample_id != n3[j].sample_id ||
                    d12 > 1e-9 || d13 > 1e-9) {
                    diffs += 1u;
                }
            }
        }
        if (diffs != 0 || max_diff > 1e-9) {
            free(nbuf);
            free(test_rows);
            rose_engine_free(eng);
            return print_error("bench", ROSE_ERR_EQUIVALENCE,
                                "equivalence gate failed before timing (linear vs balltree vs fullsort)");
        }
    }
    /* 2) preprocess_ms: scaler transform all TEST rows */
    {
        float *qbuf = (float *)malloc((size_t)dim * sizeof(float));
        for (uint32_t t = 0; t < trials; ++t) {
            double t0 = rose_monotonic_ms();
            for (uint32_t i = 0; i < nq; ++i) {
                uint32_t row = test_rows[i];
                (void)rose_scaler_transform_one(rose_engine_scaler(eng), bank->features + (size_t)row * dim, qbuf,
                                                 NULL);
            }
            preprocess_trials[t] = rose_monotonic_ms() - t0;
        }
        free(qbuf);
        preprocess_ms = median_of(preprocess_trials, (int)trials);
    }
    /* 3) index_build_ms: fresh balltree build on the train scaled matrix, 3 trials */
    {
        for (uint32_t t = 0; t < trials; ++t) {
            MetricBallTree tmp;
            double t0 = rose_monotonic_ms();
            st = bt_build(&tmp, rose_engine_train_scaled(eng), rose_engine_train_sample_ids(eng),
                           rose_engine_train_labels(eng), rose_engine_n_train(eng), (uint16_t)dim, leaf_size);
            build_trials[t] = rose_monotonic_ms() - t0;
            if (st == ROSE_OK) {
                bt_free(&tmp);
            }
        }
        build_ms = median_of(build_trials, (int)trials);
    }
    /* ensure engine tree built */
    st = rose_engine_ensure_balltree(eng, NULL);
    if (st != ROSE_OK) {
        free(nbuf);
        free(test_rows);
        rose_engine_free(eng);
        return print_error("bench", st, "balltree build failed");
    }
    /* 4) Main timing: linear vs balltree vs fullsort */
    time_predictions(eng, bank, test_rows, nq, k, beta, RETRIEVAL_LINEAR_HEAP, (int)trials, &t_lin);
    time_predictions(eng, bank, test_rows, nq, k, beta, RETRIEVAL_BALLTREE_HEAP, (int)trials, &t_bt);
    time_predictions(eng, bank, test_rows, nq, k, beta, RETRIEVAL_LINEAR_FULLSORT, (int)trials, &t_fs);
    /* 5) Aux A: seq scan vs hash lookup over the whole bank */
    {
        const SampleSeqList *seq = rose_engine_seq(eng);
        const SampleHashIndex *ht = rose_engine_hash(eng);
        double seq_trials[8], hash_trials[8];
        uint64_t seq_cmp = 0, hash_cmp = 0;
        uint32_t seq_mis = 0, hash_mis = 0;
        for (uint32_t t = 0; t < trials; ++t) {
            double t0 = rose_monotonic_ms();
            OpsCounter ops;
            memset(&ops, 0, sizeof(ops));
            for (uint32_t i = 0; i < bank->num_samples; ++i) {
                uint32_t idx = 0;
                if (sl_find_linear(seq, bank->sample_ids[i], &idx, &ops) != ROSE_OK || idx != i) {
                    seq_mis += 1u;
                }
            }
            seq_trials[t] = rose_monotonic_ms() - t0;
            seq_cmp = ops.comparisons;
            t0 = rose_monotonic_ms();
            memset(&ops, 0, sizeof(ops));
            for (uint32_t i = 0; i < bank->num_samples; ++i) {
                uint32_t row = 0;
                if (hash_get(ht, bank->sample_ids[i], &row, &ops) != ROSE_OK || row != i) {
                    hash_mis += 1u;
                }
            }
            hash_trials[t] = rose_monotonic_ms() - t0;
            hash_cmp = ops.comparisons;
        }
        /* 6) Multi-scale scaling curve */
        {
            uint32_t sizes[64];
            int nsizes = split_csv_u32(sizes_str, sizes, 64);
            uint32_t n_train = rose_engine_n_train(eng);
            int has_full = 0;
            uint32_t valid_sizes[66];
            int nvalid = 0;
            const uint32_t *all_train_rows = rose_engine_train_rows(eng);
            const uint32_t *all_train_ids = rose_engine_train_sample_ids(eng);
            const uint8_t *all_train_labels = rose_engine_train_labels(eng);
            const float *all_train_scaled = rose_engine_train_scaled(eng);
            float *q_scaled = (float *)malloc((size_t)nq * dim * sizeof(float));
            for (int si = 0; si < nsizes; ++si) {
                if (sizes[si] > 0 && sizes[si] <= n_train) {
                    valid_sizes[nvalid++] = sizes[si];
                    if (sizes[si] == n_train) {
                        has_full = 1;
                    }
                }
            }
            if (!has_full && n_train > 0 && nvalid < 65) {
                valid_sizes[nvalid++] = n_train;
            }
            /* sort ascending */
            for (int a = 1; a < nvalid; ++a) {
                uint32_t key = valid_sizes[a];
                int b = a - 1;
                while (b >= 0 && valid_sizes[b] > key) {
                    valid_sizes[b + 1] = valid_sizes[b];
                    --b;
                }
                valid_sizes[b + 1] = key;
            }
            for (uint32_t i = 0; i < nq; ++i) {
                (void)rose_scaler_transform_one(rose_engine_scaler(eng),
                                                 bank->features + (size_t)test_rows[i] * dim,
                                                 q_scaled + (size_t)i * dim, NULL);
            }
            {
                FILE *fo = fopen(out_path, "wb");
                if (fo == NULL) {
                    free(q_scaled);
                    free(nbuf);
                    free(test_rows);
                    rose_engine_free(eng);
                    return print_error("bench", ROSE_ERR_IO, "cannot open --out");
                }
                fprintf(fo,
                        "{\"command\":\"bench\",\"ok\":true,\"status\":0,\"k\":%u,\"beta\":%.17g,"
                        "\"feat_dim\":%u,\"leaf_size\":%u,\"trials\":%u,\"n_train\":%u,"
                        "\"n_test_queries\":%u,\"preprocess_ms\":%.17g,\"index_build_ms\":%.17g,"
                        "\"index_build_ms_balltree\":%.17g,\"index_build_ms_linear\":0,"
                        "\"equivalence_gate\":{\"passed\":true,\"samples_checked\":%u,\"differences\":0,"
                        "\"max_distance_diff\":0.0,\"modes\":[\"linear\",\"balltree\",\"fullsort\"]},"
                        "\"main_experiment\":{",
                        k, beta, dim, leaf_size, trials, rose_engine_n_train(eng), nq, preprocess_ms, build_ms,
                        build_ms, nq);
                /* linear */
                fprintf(fo, "\"linear\":{\"trials_ms\":[");
                for (uint32_t t = 0; t < trials; ++t) {
                    fprintf(fo, "%s%.17g", t == 0 ? "" : ",", t_lin.trials[t]);
                }
                fprintf(fo,
                        "],\"median_ms\":%.17g,\"mean_ms\":%.17g,\"total_dist_calcs\":%llu,"
                        "\"avg_dist_calcs\":%.17g,\"comparisons\":%llu,\"swaps_or_moves\":%llu,"
                        "\"nodes_visited\":%llu,\"nodes_pruned\":%llu,\"points_pruned_annular\":%llu,"
                        "\"prune_rate\":0.0,\"avg_ms_per_query\":%.17g},",
                        t_lin.median,
                        mean_of(t_lin.trials, (int)trials),
                        (unsigned long long)t_lin.ops.dist_calcs,
                        nq > 0 ? (double)t_lin.ops.dist_calcs / (double)nq : 0.0,
                        (unsigned long long)t_lin.ops.comparisons,
                        (unsigned long long)t_lin.ops.swaps_or_moves,
                        (unsigned long long)t_lin.ops.nodes_visited,
                        (unsigned long long)t_lin.ops.nodes_pruned,
                        (unsigned long long)t_lin.ops.points_pruned_annular,
                        nq > 0 ? t_lin.median / (double)nq : 0.0);
                /* balltree */
                fprintf(fo, "\"balltree\":{\"trials_ms\":[");
                for (uint32_t t = 0; t < trials; ++t) {
                    fprintf(fo, "%s%.17g", t == 0 ? "" : ",", t_bt.trials[t]);
                }
                fprintf(fo,
                        "],\"median_ms\":%.17g,\"mean_ms\":%.17g,\"total_dist_calcs\":%llu,"
                        "\"avg_dist_calcs\":%.17g,\"comparisons\":%llu,\"swaps_or_moves\":%llu,"
                        "\"nodes_visited\":%llu,\"nodes_pruned\":%llu,\"points_pruned_annular\":%llu,"
                        "\"prune_rate\":%.17g,\"avg_ms_per_query\":%.17g}",
                        t_bt.median,
                        mean_of(t_bt.trials, (int)trials),
                        (unsigned long long)t_bt.ops.dist_calcs,
                        nq > 0 ? (double)t_bt.ops.dist_calcs / (double)nq : 0.0,
                        (unsigned long long)t_bt.ops.comparisons,
                        (unsigned long long)t_bt.ops.swaps_or_moves,
                        (unsigned long long)t_bt.ops.nodes_visited,
                        (unsigned long long)t_bt.ops.nodes_pruned,
                        (unsigned long long)t_bt.ops.points_pruned_annular,
                        t_bt.ops.nodes_visited > 0
                            ? (double)t_bt.ops.nodes_pruned / (double)t_bt.ops.nodes_visited
                            : 0.0,
                        nq > 0 ? t_bt.median / (double)nq : 0.0);
                fprintf(fo, "},\"aux_a_lookup\":{\"samples\":%u,\"trials\":%u,\"seq_scan\":{\"trials_ms\":[",
                        bank->num_samples, trials);
                for (uint32_t t = 0; t < trials; ++t) {
                    fprintf(fo, "%s%.17g", t == 0 ? "" : ",", seq_trials[t]);
                }
                fprintf(fo,
                        "],\"median_ms\":%.17g,\"comparisons\":%llu,\"avg_comparisons\":%.17g,"
                        "\"hits\":%u,\"mismatches\":%u},\"hash\":{\"trials_ms\":[",
                        median_of(seq_trials, (int)trials), (unsigned long long)seq_cmp,
                        bank->num_samples > 0 ? (double)seq_cmp / (double)bank->num_samples : 0.0,
                        bank->num_samples - seq_mis, seq_mis);
                for (uint32_t t = 0; t < trials; ++t) {
                    fprintf(fo, "%s%.17g", t == 0 ? "" : ",", hash_trials[t]);
                }
                fprintf(fo,
                        "],\"median_ms\":%.17g,\"comparisons\":%llu,\"avg_comparisons\":%.17g,"
                        "\"hits\":%u,\"mismatches\":%u,\"bucket_count\":%llu,\"load_factor\":%.17g,"
                        "\"collision_count\":%llu,\"max_chain_len\":%u}},\"aux_b_topk\":{",
                        median_of(hash_trials, (int)trials), (unsigned long long)hash_cmp,
                        bank->num_samples > 0 ? (double)hash_cmp / (double)bank->num_samples : 0.0,
                        bank->num_samples - hash_mis, hash_mis,
                        (unsigned long long)ht->bucket_count, hash_load_factor(ht),
                        (unsigned long long)ht->collision_count, ht->max_chain_len);
                fprintf(fo, "\"fullsort\":{\"trials_ms\":[");
                for (uint32_t t = 0; t < trials; ++t) {
                    fprintf(fo, "%s%.17g", t == 0 ? "" : ",", t_fs.trials[t]);
                }
                fprintf(fo,
                        "],\"median_ms\":%.17g,\"comparisons\":%llu,\"swaps_or_moves\":%llu},"
                        "\"heap\":{\"trials_ms\":[",
                        t_fs.median, (unsigned long long)t_fs.ops.comparisons,
                        (unsigned long long)t_fs.ops.swaps_or_moves);
                for (uint32_t t = 0; t < trials; ++t) {
                    fprintf(fo, "%s%.17g", t == 0 ? "" : ",", t_lin.trials[t]);
                }
                fprintf(fo,
                        "],\"median_ms\":%.17g,\"comparisons\":%llu,\"swaps_or_moves\":%llu}},"
                        "\"scaling\":[",
                        t_lin.median, (unsigned long long)t_lin.ops.comparisons,
                        (unsigned long long)t_lin.ops.swaps_or_moves);
                for (int si = 0; si < nvalid; ++si) {
                    uint32_t nsub = valid_sizes[si];
                    MetricBallTree sub_tree;
                    double sub_build_ms;
                    double lin_t[8], bt_t[8];
                    uint64_t lin_dc = 0, bt_dc = 0, lin_cmp = 0, bt_cmp = 0, bt_nv = 0, bt_np = 0;
                    if (si > 0) {
                        fprintf(fo, ",");
                    }
                    {
                        double tb0 = rose_monotonic_ms();
                        st = bt_build(&sub_tree, all_train_scaled, all_train_ids, all_train_labels, nsub,
                                       (uint16_t)dim, leaf_size);
                        sub_build_ms = rose_monotonic_ms() - tb0;
                        if (st != ROSE_OK) {
                            fclose(fo);
                            free(q_scaled);
                            free(nbuf);
                            free(test_rows);
                            rose_engine_free(eng);
                            return print_error("bench", st, "scaling bt_build failed");
                        }
                    }
                    for (uint32_t t = 0; t < trials; ++t) {
                        double t0 = rose_monotonic_ms();
                        OpsCounter acc;
                        memset(&acc, 0, sizeof(acc));
                        for (uint32_t qi = 0; qi < nq; ++qi) {
                            TopKMaxHeap h;
                            uint32_t j;
                            (void)heap_init(&h, k);
                            for (j = 0; j < nsub; ++j) {
                                HeapItem item;
                                item.sample_id = all_train_ids[j];
                                item.row_idx = all_train_rows[j];
                                item.label = all_train_labels[j];
                                item.dist = rose_l2_distance(q_scaled + (size_t)qi * dim,
                                                               all_train_scaled + (size_t)j * dim,
                                                               (uint16_t)dim, &acc);
                                (void)heap_offer(&h, &item, &acc);
                            }
                            heap_free(&h);
                        }
                        lin_t[t] = rose_monotonic_ms() - t0;
                        lin_dc = acc.dist_calcs;
                        lin_cmp = acc.comparisons;
                        t0 = rose_monotonic_ms();
                        memset(&acc, 0, sizeof(acc));
                        for (uint32_t qi = 0; qi < nq; ++qi) {
                            TopKMaxHeap h;
                            (void)heap_init(&h, k);
                            (void)bt_knn_search(&sub_tree, q_scaled + (size_t)qi * dim, k, &h, &acc);
                            heap_free(&h);
                        }
                        bt_t[t] = rose_monotonic_ms() - t0;
                        bt_dc = acc.dist_calcs;
                        bt_cmp = acc.comparisons;
                        bt_nv = acc.nodes_visited;
                        bt_np = acc.nodes_pruned;
                    }
                    bt_free(&sub_tree);
                    fprintf(fo,
                            "{\"n_train\":%u,\"trials\":%u,\"leaf_size\":%u,\"index_build_ms\":%.17g,"
                            "\"linear_trials_ms\":[",
                            nsub, trials, leaf_size, sub_build_ms);
                    for (uint32_t t = 0; t < trials; ++t) {
                        fprintf(fo, "%s%.17g", t == 0 ? "" : ",", lin_t[t]);
                    }
                    fprintf(fo,
                            "],\"linear_median_ms\":%.17g,\"linear_dist_calcs\":%llu,"
                            "\"linear_avg_dist_calcs\":%.17g,\"linear_comparisons\":%llu,"
                            "\"balltree_trials_ms\":[",
                            median_of(lin_t, (int)trials), (unsigned long long)lin_dc,
                            nq > 0 ? (double)lin_dc / (double)nq : 0.0, (unsigned long long)lin_cmp);
                    for (uint32_t t = 0; t < trials; ++t) {
                        fprintf(fo, "%s%.17g", t == 0 ? "" : ",", bt_t[t]);
                    }
                    fprintf(fo,
                            "],\"balltree_median_ms\":%.17g,\"balltree_dist_calcs\":%llu,"
                            "\"balltree_avg_dist_calcs\":%.17g,\"balltree_comparisons\":%llu,"
                            "\"balltree_nodes_visited\":%llu,\"balltree_nodes_pruned\":%llu,"
                            "\"balltree_prune_rate\":%.17g}",
                            median_of(bt_t, (int)trials), (unsigned long long)bt_dc,
                            nq > 0 ? (double)bt_dc / (double)nq : 0.0, (unsigned long long)bt_cmp,
                            (unsigned long long)bt_nv, (unsigned long long)bt_np,
                            bt_nv > 0 ? (double)bt_np / (double)bt_nv : 0.0);
                }
                {
                    size_t shared = bank_shared_base_bytes(bank);
                    size_t scaled_bytes = (size_t)rose_engine_n_train(eng) * dim * sizeof(float);
                    size_t bt_meta = bt_extra_bytes_meta(rose_engine_tree(eng));
                    size_t bt_total = bt_extra_bytes_total(rose_engine_tree(eng));
                    size_t bt_reordered = bt_total - bt_meta;
                    size_t hash_bytes = hash_extra_bytes(ht);
                    size_t seq_bytes = (size_t)seq->capacity * sizeof(SampleRecord) + sizeof(SampleSeqList);
                    size_t idx_meta = bt_meta + hash_bytes + seq_bytes + scaled_bytes;
                    size_t idx_total = idx_meta + bt_reordered;
                    size_t query_bytes = (size_t)k * sizeof(HeapItem) * 2u + (size_t)dim * sizeof(float);
                    fprintf(fo,
                            "],\"memory_bytes\":{\"shared_base_bytes\":%llu,\"scaled_train_bytes\":%llu,"
                            "\"balltree_meta_bytes\":%llu,\"balltree_reordered_feats_bytes\":%llu,"
                            "\"balltree_total_extra_bytes\":%llu,\"hash_extra_bytes\":%llu,"
                            "\"seq_extra_bytes\":%llu,\"index_meta_bytes\":%llu,"
                            "\"index_total_extra_bytes\":%llu,\"query_stack_heap_bytes\":%llu,"
                            "\"note\":\"index_total_extra_bytes - index_meta_bytes == reordered_feats_bytes; "
                            "shared_base_bytes = feature bank bytes (excl. scaled train copy)\"}}\n",
                            (unsigned long long)shared, (unsigned long long)scaled_bytes,
                            (unsigned long long)bt_meta, (unsigned long long)bt_reordered,
                            (unsigned long long)bt_total, (unsigned long long)hash_bytes,
                            (unsigned long long)seq_bytes, (unsigned long long)idx_meta,
                            (unsigned long long)idx_total, (unsigned long long)query_bytes);
                }
                fclose(fo);
            }
            free(q_scaled);
        }
    }
    printf("{\"command\":\"bench\",\"ok\":true,\"status\":0,\"out\":");
    rose_json_write_string(stdout, out_path);
    printf(",\"linear_median_ms\":%.17g,\"balltree_median_ms\":%.17g,\"linear_avg_dist_calcs\":%.17g,"
           "\"balltree_avg_dist_calcs\":%.17g,\"prune_rate\":%.17g,\"equivalence_gate\":\"PASS\"}\n",
           t_lin.median, t_bt.median,
           nq > 0 ? (double)t_lin.ops.dist_calcs / (double)nq : 0.0,
           nq > 0 ? (double)t_bt.ops.dist_calcs / (double)nq : 0.0,
           t_bt.ops.nodes_visited > 0 ? (double)t_bt.ops.nodes_pruned / (double)t_bt.ops.nodes_visited : 0.0);
    free(nbuf);
    free(test_rows);
    rose_engine_free(eng);
    return 0;
}

/* ------------------------------------------------------------------------- */
/* trace-one                                                                   */
/* ------------------------------------------------------------------------- */
typedef struct {
    FILE *fp;
    int counter;
    const HeapItem *heap_root;
    int heap_changed;
    uint32_t heap_size;
    uint32_t heap_capacity;
    uint32_t annular;
} TraceCtx;

static void trace_on_ballnode(void *user, uint32_t node_id, double center_dist, double lb, double tau,
                               const char *action, uint32_t annular_pruned, uint32_t count, uint8_t is_leaf) {
    TraceCtx *c = (TraceCtx *)user;
    fprintf(c->fp,
            ",{\"step\":\"%02d\",\"phase\":\"balltree\",\"event\":\"node_visit\",\"node_id\":%u,"
            "\"center_dist\":%.17g,\"lower_bound\":%.17g,\"tau\":%.17g,\"action\":",
            c->counter++, node_id, center_dist, lb, tau);
    rose_json_write_string(c->fp, action);
    fprintf(c->fp,
            ",\"annular_pruned\":%u,\"count\":%u,\"is_leaf\":%s,\"message\":\"Step %02d: node_id=%u "
            "d(q,c)=%.9f lb=%.9f tau=%.9f action=%s annular_pruned=%u\"}",
            annular_pruned, count, is_leaf ? "true" : "false", c->counter - 1, node_id, center_dist, lb, tau,
            action, annular_pruned);
}

static void trace_on_heap_change(void *user, const HeapItem *item, int changed, uint32_t heap_size,
                                  uint32_t capacity, const HeapItem *root) {
    TraceCtx *c = (TraceCtx *)user;
    fprintf(c->fp,
            ",{\"step\":\"%02d\",\"phase\":\"linear_heap\",\"event\":\"heap_offer\",\"item_sample_id\":%u,"
            "\"item_label\":%u,\"item_label_zh\":",
            c->counter++, item->sample_id, (unsigned)item->label);
    rose_json_write_string(c->fp, label_cn((int)item->label));
    fprintf(c->fp,
            ",\"item_dist\":%.17g,\"changed\":%d,\"heap_size\":%u,\"capacity\":%u,"
            "\"root_sample_id\":%u,\"root_dist\":%.17g,\"message\":\"Step %02d: heap_offer "
            "sample_id=%u d=%.9f changed=%d heap_size=%u/%u\"}",
            item->dist, changed, heap_size, capacity, root != NULL ? root->sample_id : 0u,
            root != NULL ? root->dist : 0.0, c->counter - 1, item->sample_id, item->dist, changed,
            heap_size, capacity);
}

static int cmd_trace_one(int argc, char **argv) {
    const char *bank_path = get_arg(argc, argv, "--bank", NULL);
    const char *scaler_path = get_arg(argc, argv, "--scaler", NULL);
    const char *sample_id_str = get_arg(argc, argv, "--sample-id", NULL);
    const char *query_bin = get_arg(argc, argv, "--query-bin", NULL);
    const char *out_path = get_arg(argc, argv, "--out", NULL);
    uint32_t k = 5;
    double beta = 0.0;
    RoseRetrievalMode mode = RETRIEVAL_BALLTREE_HEAP;
    uint32_t include_aug = 1;
    uint32_t leaf_size = ROSE_DEFAULT_LEAF_SIZE;
    RoseEngine *eng = NULL;
    const FeatureBank *bank;
    uint32_t dim;
    int st;
    uint32_t sample_id = 0;
    int64_t row_idx = -1;
    const float *raw_vec = NULL;
    float *qvec_owned = NULL;
    uint32_t qdim = 0;
    float *q_scaled = NULL;
    float scaled_norm = 0.0f;
    HeapItem *nbuf = NULL;
    RosePredictResult res;
    TraceCtx tctx;
    FILE *tmp = NULL;
    char *steps_str = NULL;

    if (bank_path == NULL || out_path == NULL || (sample_id_str == NULL && query_bin == NULL)) {
        return print_error("trace-one", ROSE_ERR_INVALID_ARG,
                            "required: --bank <BANK> --out <TRACE_JSON> and one of --sample-id / --query-bin");
    }
    if (!parse_u32(get_arg(argc, argv, "--k", "5"), &k) || k == 0) {
        return print_error("trace-one", ROSE_ERR_INVALID_ARG, "invalid --k");
    }
    if (!parse_double_str(get_arg(argc, argv, "--beta", "0.0"), &beta)) {
        return print_error("trace-one", ROSE_ERR_INVALID_ARG, "invalid --beta");
    }
    if (!parse_mode(get_arg(argc, argv, "--mode", "balltree"), &mode)) {
        return print_error("trace-one", ROSE_ERR_INVALID_ARG, "invalid --mode");
    }
    if (!parse_u32(get_arg(argc, argv, "--include-aug", "1"), &include_aug)) {
        return print_error("trace-one", ROSE_ERR_INVALID_ARG, "invalid --include-aug");
    }
    if (!parse_u32(get_arg(argc, argv, "--leaf-size", "16"), &leaf_size) || leaf_size == 0) {
        return print_error("trace-one", ROSE_ERR_INVALID_ARG, "invalid --leaf-size");
    }
    st = rose_engine_load(&eng, bank_path, scaler_path, leaf_size, include_aug ? 1 : 0);
    if (st != ROSE_OK) {
        return print_error("trace-one", st, "rose_engine_load failed");
    }
    bank = rose_engine_bank(eng);
    dim = rose_engine_feat_dim(eng);
    if (sample_id_str != NULL) {
        uint32_t row = 0;
        if (!parse_u32(sample_id_str, &sample_id)) {
            rose_engine_free(eng);
            return print_error("trace-one", ROSE_ERR_INVALID_ARG, "invalid --sample-id");
        }
        st = hash_get(rose_engine_hash(eng), sample_id, &row, NULL);
        if (st != ROSE_OK) {
            rose_engine_free(eng);
            return print_error("trace-one", ROSE_ERR_NOT_FOUND, "sample_id not found in hash index");
        }
        row_idx = (int64_t)row;
        raw_vec = bank->features + (size_t)row * dim;
    } else {
        st = query_vec_read(query_bin, &qvec_owned, &qdim);
        if (st != ROSE_OK) {
            rose_engine_free(eng);
            return print_error("trace-one", st, "failed to read query vector");
        }
        if (qdim != dim) {
            free(qvec_owned);
            rose_engine_free(eng);
            return print_error("trace-one", ROSE_ERR_DIM_MISMATCH, "query vector dim mismatch");
        }
        raw_vec = qvec_owned;
    }
    q_scaled = (float *)malloc((size_t)dim * sizeof(float));
    if (q_scaled == NULL) {
        free(qvec_owned);
        rose_engine_free(eng);
        return print_error("trace-one", ROSE_ERR_OUT_OF_MEMORY, "out of memory");
    }
    st = rose_scaler_transform_one(rose_engine_scaler(eng), raw_vec, q_scaled, NULL);
    if (st != ROSE_OK) {
        free(q_scaled);
        free(qvec_owned);
        rose_engine_free(eng);
        return print_error("trace-one", st, "scaler transform failed");
    }
    {
        double ss = 0.0;
        for (uint32_t j = 0; j < dim; ++j) {
            ss += (double)q_scaled[j] * (double)q_scaled[j];
        }
        scaled_norm = (float)sqrt(ss);
    }
    nbuf = (HeapItem *)calloc((size_t)k, sizeof(HeapItem));
    if (nbuf == NULL) {
        free(q_scaled);
        free(qvec_owned);
        rose_engine_free(eng);
        return print_error("trace-one", ROSE_ERR_OUT_OF_MEMORY, "out of memory");
    }
    tmp = rose_tmpfile();
    if (tmp == NULL) {
        free(nbuf);
        free(q_scaled);
        free(qvec_owned);
        rose_engine_free(eng);
        return print_error("trace-one", ROSE_ERR_IO, "cannot create temporary file for trace");
    }
    tctx.fp = tmp;
    tctx.counter = 3;
    tctx.heap_root = NULL;
    tctx.heap_changed = 0;
    tctx.heap_size = 0;
    tctx.heap_capacity = k;
    tctx.annular = 0;
    {
        RoseTraceSink sink;
        memset(&sink, 0, sizeof(sink));
        sink.user = &tctx;
        sink.on_ballnode = trace_on_ballnode;
        sink.on_heap_change = trace_on_heap_change;
        st = rose_engine_predict_vector_traced(eng, raw_vec, (uint16_t)dim, k, beta, mode, &res, nbuf, k, &sink);
        if (st != ROSE_OK) {
            fclose(tmp);
            free(nbuf);
            free(q_scaled);
            free(qvec_owned);
            rose_engine_free(eng);
            return print_error("trace-one", st, "traced prediction failed");
        }
        if (mode == RETRIEVAL_LINEAR_FULLSORT) {
            fprintf(tmp,
                    ",{\"step\":\"%02d\",\"phase\":\"fullsort\",\"event\":\"merge_sort_all\","
                    "\"message\":\"Step %02d: FullSort：计算全部训练样本欧氏距离并手写归并排序取 Top-K\"}",
                    tctx.counter, tctx.counter);
            tctx.counter += 1;
        }
        /* Final step */
        fprintf(tmp,
                ",{\"step\":\"Final\",\"phase\":\"decision\",\"event\":\"fwkknn\",\"k_used\":%u,"
                "\"pred_label\":%d,\"pred_en\":",
                res.k_used, res.pred_label);
        rose_json_write_string(tmp, label_en(res.pred_label));
        fprintf(tmp, ",\"pred_zh\":");
        rose_json_write_string(tmp, label_cn(res.pred_label));
        fprintf(tmp, ",\"scores\":[");
        for (int c = 0; c < (int)ROSE_NUM_CLASSES; ++c) {
            fprintf(tmp, "%s%.17g", c == 0 ? "" : ",", res.score[c]);
        }
        fprintf(tmp, "],\"votes\":[");
        for (int c = 0; c < (int)ROSE_NUM_CLASSES; ++c) {
            fprintf(tmp, "%s%u", c == 0 ? "" : ",", res.votes[c]);
        }
        fprintf(tmp, "],\"dist_sum\":[");
        for (int c = 0; c < (int)ROSE_NUM_CLASSES; ++c) {
            fprintf(tmp, "%s%.17g", c == 0 ? "" : ",", res.dist_sum[c]);
        }
        fprintf(tmp,
                "],\"tie_break_level\":%d,\"message\":\"Step Final: FW-KkNN votes/scores/tie_break_level=%d\","
                "\"n_events\":%d}",
                res.tie_break_level, res.tie_break_level, tctx.counter);
    }
    steps_str = read_tmpfile_string(tmp);
    fclose(tmp);

    {
        FILE *fo = fopen(out_path, "wb");
        if (fo == NULL) {
            free(steps_str);
            free(nbuf);
            free(q_scaled);
            free(qvec_owned);
            rose_engine_free(eng);
            return print_error("trace-one", ROSE_ERR_IO, "cannot open --out");
        }
        fprintf(fo, "{\"command\":\"trace-one\",\"ok\":true,\"status\":0,\"sample_id\":%u,\"row_idx\":", sample_id);
        if (row_idx >= 0) {
            fprintf(fo, "%lld", (long long)row_idx);
        } else {
            fprintf(fo, "null");
        }
        fprintf(fo, ",\"feat_dim\":%u,\"k\":%u,\"beta\":%.17g,\"mode\":", dim, k, beta);
        rose_json_write_string(fo, rose_mode_name(mode));
        fprintf(fo, ",\"split\":");
        rose_json_write_string(fo, row_idx >= 0 ? rose_split_name(bank->splits[(uint32_t)row_idx]) : "ONLINE");
        fprintf(fo, ",\"true_label\":");
        if (row_idx >= 0) {
            fprintf(fo, "%d", (int)bank->labels[(uint32_t)row_idx]);
        } else {
            fprintf(fo, "null");
        }
        fprintf(fo, ",\"step_01\":{\"step\":\"01\",\"phase\":\"lookup\",\"sample_id\":%u,\"row_idx\":", sample_id);
        if (row_idx >= 0) {
            fprintf(fo, "%lld,\"action\":\"HASH_LOOKUP_OK\",\"message\":\"Step 01: SampleHashIndex 定位 sample_id=%u -> row_idx=%lld；feat_dim=%u 校验通过\"}",
                    (long long)row_idx, sample_id, (long long)row_idx, dim);
        } else {
            fprintf(fo, "null,\"action\":\"QUERY_VEC_READ\",\"message\":\"Step 01: 读取 QUERY_VEC_BIN 纯向量，feat_dim=%u 校验通过\"}",
                    dim);
        }
        fprintf(fo, ",\"step_02\":{\"step\":\"02\",\"phase\":\"scaler\",\"action\":\"ROSE_SCALER_TRANSFORM_ONE\","
                    "\"raw_first4\":[");
        for (int j = 0; j < 4 && j < (int)dim; ++j) {
            fprintf(fo, "%s%.17g", j == 0 ? "" : ",", (double)raw_vec[j]);
        }
        fprintf(fo, "],\"scaled_first4\":[");
        for (int j = 0; j < 4 && j < (int)dim; ++j) {
            fprintf(fo, "%s%.17g", j == 0 ? "" : ",", (double)q_scaled[j]);
        }
        fprintf(fo, "],\"scaled_norm\":%.17g,\"message\":\"Step 02: FeatureScaler Z-Score + Fisher 加权 + L2 归一化，norm=%.6f\"}",
                (double)scaled_norm, (double)scaled_norm);
        fprintf(fo, ",\"steps\":[");
        /* step_01 and step_02 are also part of steps array */
        if (row_idx >= 0) {
            fprintf(fo, "{\"step\":\"01\",\"phase\":\"lookup\",\"sample_id\":%u,\"row_idx\":%lld,"
                        "\"action\":\"HASH_LOOKUP_OK\",\"message\":\"Step 01: SampleHashIndex 定位 sample_id=%u -> row_idx=%lld；feat_dim=%u 校验通过\"},",
                    sample_id, (long long)row_idx, sample_id, (long long)row_idx, dim);
        } else {
            fprintf(fo, "{\"step\":\"01\",\"phase\":\"lookup\",\"sample_id\":%u,\"row_idx\":null,"
                        "\"action\":\"QUERY_VEC_READ\",\"message\":\"Step 01: 读取 QUERY_VEC_BIN 纯向量，feat_dim=%u 校验通过\"},",
                    sample_id, dim);
        }
        fprintf(fo, "{\"step\":\"02\",\"phase\":\"scaler\",\"action\":\"ROSE_SCALER_TRANSFORM_ONE\","
                    "\"raw_first4\":[");
        for (int j = 0; j < 4 && j < (int)dim; ++j) {
            fprintf(fo, "%s%.17g", j == 0 ? "" : ",", (double)raw_vec[j]);
        }
        fprintf(fo, "],\"scaled_first4\":[");
        for (int j = 0; j < 4 && j < (int)dim; ++j) {
            fprintf(fo, "%s%.17g", j == 0 ? "" : ",", (double)q_scaled[j]);
        }
        fprintf(fo, "],\"scaled_norm\":%.17g,\"message\":\"Step 02: FeatureScaler Z-Score + Fisher 加权 + L2 归一化，norm=%.6f\"}",
                (double)scaled_norm, (double)scaled_norm);
        if (steps_str != NULL && steps_str[0] != '\0') {
            fprintf(fo, "%s", steps_str);
        }
        fprintf(fo, "],\"neighbors\":[");
        for (uint32_t i = 0; i < res.k_used; ++i) {
            if (i > 0) {
                fprintf(fo, ",");
            }
            fprintf(fo, "{\"rank\":%u,\"sample_id\":%u,\"row_idx\":%u,\"label\":%u,\"label_en\":",
                    i + 1u, nbuf[i].sample_id, nbuf[i].row_idx, (unsigned)nbuf[i].label);
            rose_json_write_string(fo, label_en((int)nbuf[i].label));
            fprintf(fo, ",\"label_zh\":");
            rose_json_write_string(fo, label_cn((int)nbuf[i].label));
            fprintf(fo, ",\"dist\":%.17g}", nbuf[i].dist);
        }
        fprintf(fo, "],\"scores\":[");
        for (int c = 0; c < (int)ROSE_NUM_CLASSES; ++c) {
            fprintf(fo, "%s%.17g", c == 0 ? "" : ",", res.score[c]);
        }
        fprintf(fo, "],\"votes\":[");
        for (int c = 0; c < (int)ROSE_NUM_CLASSES; ++c) {
            fprintf(fo, "%s%u", c == 0 ? "" : ",", res.votes[c]);
        }
        fprintf(fo, "],\"dist_sum\":[");
        for (int c = 0; c < (int)ROSE_NUM_CLASSES; ++c) {
            fprintf(fo, "%s%.17g", c == 0 ? "" : ",", res.dist_sum[c]);
        }
        fprintf(fo, "],\"tie_break_level\":%d,\"pred_label\":%d,\"pred_en\":", res.tie_break_level,
                res.pred_label);
        rose_json_write_string(fo, label_en(res.pred_label));
        fprintf(fo, ",\"pred_zh\":");
        rose_json_write_string(fo, label_cn(res.pred_label));
        fprintf(fo, ",\"ops\":");
        write_ops(fo, &res.ops);
        fprintf(fo, "}\n");
        fclose(fo);
    }
    printf("{\"command\":\"trace-one\",\"ok\":true,\"status\":0,\"out\":");
    rose_json_write_string(stdout, out_path);
    printf(",\"pred_label\":%d,\"pred_en\":", res.pred_label);
    rose_json_write_string(stdout, label_en(res.pred_label));
    printf(",\"pred_zh\":");
    rose_json_write_string(stdout, label_cn(res.pred_label));
    printf(",\"k_used\":%u,\"tie_break_level\":%d,\"steps_count\":%d}\n", res.k_used, res.tie_break_level,
           tctx.counter);
    free(steps_str);
    free(nbuf);
    free(q_scaled);
    free(qvec_owned);
    rose_engine_free(eng);
    return 0;
}

/* ------------------------------------------------------------------------- */
/* dump-vec                                                                   */
/* ------------------------------------------------------------------------- */
static int cmd_dump_vec(int argc, char **argv) {
    const char *bank_path = get_arg(argc, argv, "--bank", NULL);
    const char *lookup = get_arg(argc, argv, "--lookup", "hash");
    const char *sid_str = get_arg(argc, argv, "--sample-id", NULL);
    uint32_t sample_id = 0;
    RoseEngine *eng = NULL;
    const FeatureBank *bank;
    uint32_t dim;
    int st;
    uint32_t row = 0;
    OpsCounter ops;
    memset(&ops, 0, sizeof(ops));

    if (bank_path == NULL || sid_str == NULL) {
        return print_error("dump-vec", ROSE_ERR_INVALID_ARG,
                            "required: --bank <BANK> --sample-id <ID> --lookup <hash|scan>");
    }
    if (!parse_u32(sid_str, &sample_id)) {
        return print_error("dump-vec", ROSE_ERR_INVALID_ARG, "invalid --sample-id");
    }
    st = rose_engine_load(&eng, bank_path, NULL, 16u, 1);
    if (st != ROSE_OK) {
        return print_error("dump-vec", st, "rose_engine_load failed");
    }
    bank = rose_engine_bank(eng);
    dim = rose_engine_feat_dim(eng);
    if (rose_strcasecmp(lookup, "hash") == 0) {
        uint32_t bucket = 0;
        st = hash_get(rose_engine_hash(eng), sample_id, &bucket, &ops);
        row = bucket;
    } else if (rose_strcasecmp(lookup, "scan") == 0) {
        st = sl_find_linear(rose_engine_seq(eng), sample_id, &row, &ops);
    } else {
        rose_engine_free(eng);
        return print_error("dump-vec", ROSE_ERR_INVALID_ARG, "--lookup must be hash or scan");
    }
    if (st != ROSE_OK) {
        rose_engine_free(eng);
        return print_error("dump-vec", st, "sample_id not found");
    }
    printf("{\"command\":\"dump-vec\",\"ok\":true,\"status\":0,\"sample_id\":%u,\"lookup\":", sample_id);
    rose_json_write_string(stdout, lookup);
    printf(",\"row_idx\":%u,\"feat_dim\":%u,\"split\":", row, dim);
    rose_json_write_string(stdout, rose_split_name(bank->splits[row]));
    printf(",\"split_id\":%u,\"label\":%d,\"label_en\":", (unsigned)bank->splits[row],
           (int)bank->labels[row]);
    rose_json_write_string(stdout, label_en((int)bank->labels[row]));
    printf(",\"label_zh\":");
    rose_json_write_string(stdout, label_cn((int)bank->labels[row]));
    printf(",\"first8\":[");
    for (uint32_t j = 0; j < 8u && j < dim; ++j) {
        printf("%s%.17g", j == 0 ? "" : ",", (double)bank->features[(size_t)row * dim + j]);
    }
    printf("],\"ops\":{\"comparisons\":%llu},\"hash_stats\":{\"bucket_count\":%llu,\"size\":%llu,"
           "\"load_factor\":%.17g,\"collision_count\":%llu,\"max_chain_len\":%u},\"seq_size\":%u}\n",
           (unsigned long long)ops.comparisons,
           (unsigned long long)rose_engine_hash(eng)->bucket_count,
           (unsigned long long)rose_engine_hash(eng)->size,
           hash_load_factor(rose_engine_hash(eng)),
           (unsigned long long)rose_engine_hash(eng)->collision_count,
           rose_engine_hash(eng)->max_chain_len, rose_engine_seq(eng)->size);
    rose_engine_free(eng);
    return 0;
}

/* ------------------------------------------------------------------------- */
/* graph-analyze                                                              */
/* ------------------------------------------------------------------------- */
static int cmd_graph_analyze(int argc, char **argv) {
    const char *cm_csv = get_arg(argc, argv, "--cm-csv", NULL);
    const char *out_path = get_arg(argc, argv, "--out", NULL);
    FILE *f;
    char line[2048];
    int cm[ROSE_NUM_CLASSES][ROSE_NUM_CLASSES];
    int rows = 0;
    int total = 0;
    ConfusionGraph g;
    int st;
    FILE *fo;

    if (cm_csv == NULL || out_path == NULL) {
        return print_error("graph-analyze", ROSE_ERR_INVALID_ARG,
                            "required: --cm-csv <CM_CSV> --out <GRAPH_JSON>");
    }
    cm_zero(cm);
    f = fopen(cm_csv, "rb");
    if (f == NULL) {
        return print_error("graph-analyze", ROSE_ERR_IO, "cannot open --cm-csv");
    }
    /* skip header (also tolerate BOM) */
    if (fgets(line, sizeof(line), f) != NULL) {
        /* header consumed */
    }
    while (fgets(line, sizeof(line), f) != NULL) {
        char *fields[16];
        int nf = rose_split_csv_line(line, fields, 16);
        int c;
        if (nf <= 0 || fields[0][0] == '\0') {
            continue;
        }
        if (rows >= (int)ROSE_NUM_CLASSES) {
            fclose(f);
            return print_error("graph-analyze", ROSE_ERR_BAD_FORMAT, "too many CM rows");
        }
        if (nf < 8) {
            fclose(f);
            return print_error("graph-analyze", ROSE_ERR_BAD_FORMAT, "CM row has fewer than 8 columns");
        }
        for (c = 0; c < (int)ROSE_NUM_CLASSES; ++c) {
            int v;
            if (!parse_int(fields[3 + c], &v) || v < 0) {
                fclose(f);
                return print_error("graph-analyze", ROSE_ERR_BAD_FORMAT, "invalid CM cell");
            }
            cm[rows][c] = v;
            total += v;
        }
        rows += 1;
    }
    fclose(f);
    if (rows != (int)ROSE_NUM_CLASSES) {
        return print_error("graph-analyze", ROSE_ERR_BAD_FORMAT, "CM must contain exactly 5 rows");
    }
    st = cg_build_from_cm(&g, cm);
    if (st != ROSE_OK) {
        return print_error("graph-analyze", st, "cg_build_from_cm failed");
    }
    fo = fopen(out_path, "wb");
    if (fo == NULL) {
        cg_free(&g);
        return print_error("graph-analyze", ROSE_ERR_IO, "cannot open --out");
    }
    {
        /* write graph JSON with command fields prefixed by wrapping into the object */
        FILE *tf = rose_tmpfile();
        char *dump;
        if (tf == NULL) {
            fclose(fo);
            cg_free(&g);
            return print_error("graph-analyze", ROSE_ERR_IO, "cannot create temporary file for graph");
        }
        (void)cg_dump_json(&g, tf, total);
        dump = read_tmpfile_string(tf);
        fclose(tf);
        if (dump == NULL) {
            fclose(fo);
            cg_free(&g);
            return print_error("graph-analyze", ROSE_ERR_IO, "cannot read temporary graph output");
        }
        fputs("{\"command\":\"graph-analyze\",\"ok\":true,\"status\":0,", fo);
        /* dump starts with '{', skip it */
        if (dump[0] == '{') {
            fputs(dump + 1, fo);
        } else {
            fputs(dump, fo);
        }
        fputc('\n', fo);
        free(dump);
    }
    fclose(fo);
    {
        CgEdgeRecord top[5];
        int nt = cg_top_edges(&g, top, 5);
        CgMutualPair pairs[16];
        int nmp = cg_mutual_pairs(&g, pairs, 16);
        printf("{\"command\":\"graph-analyze\",\"ok\":true,\"status\":0,\"out\":");
        rose_json_write_string(stdout, out_path);
        printf(",\"num_edges\":%d,\"total_misclassified\":%d,\"total_samples\":%d,"
               "\"conservation_ok\":%s,\"top_edges\":[",
               g.num_edges, g.total_misclassified, total, cg_verify_conservation(&g, total) ? "true" : "false");
        for (int i = 0; i < nt; ++i) {
            if (i > 0) {
                printf(",");
            }
            printf("{\"from\":%d,\"to\":%d,\"weight\":%d}", top[i].from, top[i].to, top[i].weight);
        }
        printf("],\"mutual_pairs_count\":%d}\n", nmp);
    }
    cg_free(&g);
    return 0;
}

/* ------------------------------------------------------------------------- */
/* cm-from-csv                                                                 */
/* ------------------------------------------------------------------------- */
static int cmd_cm_from_csv(int argc, char **argv) {
    const char *pred_csv = get_arg(argc, argv, "--pred-csv", NULL);
    const char *cm_out = get_arg(argc, argv, "--cm-out", NULL);
    const char *mis_out = get_arg(argc, argv, "--mis-out", NULL);
    const char *filter_str = get_arg(argc, argv, "--filter-pair", NULL);
    int cm[ROSE_NUM_CLASSES][ROSE_NUM_CLASSES];
    uint32_t valid = 0, bad = 0;
    uint32_t *sids = NULL;
    int8_t *trues = NULL;
    int8_t *preds = NULL;
    int st, n_mis = 0, fu = -1, fv = -1, matched = 0;
    if (pred_csv == NULL || cm_out == NULL) {
        return print_error("cm-from-csv", ROSE_ERR_INVALID_ARG,
                            "required: --pred-csv <CSV> --cm-out <CSV>");
    }
    if (filter_str != NULL) {
        char fbuf[64];
        char *comma;
        if (strlen(filter_str) >= sizeof(fbuf)) {
            return print_error("cm-from-csv", ROSE_ERR_INVALID_ARG, "invalid --filter-pair");
        }
        strcpy(fbuf, filter_str);
        comma = strchr(fbuf, ',');
        if (comma == NULL) {
            return print_error("cm-from-csv", ROSE_ERR_INVALID_ARG, "invalid --filter-pair (use u,v)");
        }
        *comma = '\0';
        if (!parse_int(fbuf, &fu) || !parse_int(comma + 1, &fv) || fu < 0 || fu >= (int)ROSE_NUM_CLASSES ||
            fv < 0 || fv >= (int)ROSE_NUM_CLASSES) {
            return print_error("cm-from-csv", ROSE_ERR_INVALID_ARG, "invalid --filter-pair range");
        }
    }
    st = cm_from_pred_csv(pred_csv, cm, &valid, &bad, &sids, &trues, &preds);
    if (st != ROSE_OK) {
        return print_error("cm-from-csv", st, "failed to read predictions CSV");
    }
    st = cm_export_csv(cm, cm_out);
    if (st != ROSE_OK) {
        free(sids);
        free(trues);
        free(preds);
        return print_error("cm-from-csv", st, "cannot write --cm-out");
    }
    if (mis_out != NULL) {
        n_mis = cm_write_misclassified_csv(mis_out, sids, trues, preds, valid);
        if (n_mis < 0) {
            free(sids);
            free(trues);
            free(preds);
            return print_error("cm-from-csv", n_mis, "cannot write --mis-out");
        }
    }
    if (fu >= 0) {
        for (uint32_t i = 0; i < valid; ++i) {
            if ((int)trues[i] == fu && (int)preds[i] == fv) {
                matched += 1;
            }
        }
    }
    printf("{\"command\":\"cm-from-csv\",\"ok\":%s,\"status\":%d,\"pred_csv\":",
           bad == 0 ? "true" : "false", bad == 0 ? 0 : ROSE_ERR_BAD_FORMAT);
    rose_json_write_string(stdout, pred_csv);
    printf(",\"cm_csv\":");
    rose_json_write_string(stdout, cm_out);
    printf(",\"mis_csv\":");
    if (mis_out != NULL) {
        rose_json_write_string(stdout, mis_out);
    } else {
        fputs("null", stdout);
    }
    printf(",\"valid_rows\":%u,\"bad_rows\":%u,\"total\":%d,\"correct\":%d,\"accuracy\":%.17g,\"misclassified\":%d",
           valid, bad, cm_total(cm), cm_correct(cm), cm_accuracy(cm), cm_total(cm) - cm_correct(cm));
    if (fu >= 0) {
        printf(",\"filter_pair\":{\"true_label\":%d,\"pred_label\":%d,\"matched\":%d,\"sample_ids\":[",
               fu, fv, matched);
        {
            int first = 1;
            for (uint32_t i = 0; i < valid; ++i) {
                if ((int)trues[i] == fu && (int)preds[i] == fv) {
                    if (!first) {
                        fputs(",", stdout);
                    }
                    first = 0;
                    printf("%u", sids[i]);
                }
            }
        }
        fputs("]}", stdout);
    } else {
        fputs(",\"filter_pair\":null", stdout);
    }
    fputs("}\n", stdout);
    free(sids);
    free(trues);
    free(preds);
    return bad == 0 ? 0 : ROSE_ERR_BAD_FORMAT;
}

/* ------------------------------------------------------------------------- */
/* Usage                                                                       */
/* ------------------------------------------------------------------------- */
static void print_usage(void) {
    printf("rose_engine %s - ISO C11 core engine for rose leaf disease detection\n", ROSE_VERSION_STRING);
    printf("Subcommands:\n");
    printf("  test-ds\n");
    printf("  test-ae [--e-dist 2.0] [--trace]\n");
    printf("  fit-scaler --train-bank <BANK> [--include-aug 1] [--fisher 1] --out <SCALER>\n");
    printf("  select-k --bank <BANK> --ks 1,3,5,7,9,11,15 --betas 0.0,0.5 [--include-aug 1] [--scaler <SCALER>] [--out-csv <CSV>]\n");
    printf("  verify-equiv --bank <BANK> --k <K> --beta <B> --modes linear,balltree[,fullsort] [--split test] [--scaler <SCALER>]\n");
    printf("  predict-one --train-bank <BANK> --scaler <SCALER> --query-bin <QUERY_VEC_BIN|-> --k <K> --beta <B> --mode <balltree|linear|fullsort> [--compare-modes]\n");
    printf("  predict-batch --bank <BANK> --split test --k <K> --beta <B> --mode <balltree|linear|fullsort> --out-pred <CSV> --out-cm <CSV> [--filter-pair u,v] [--scaler <SCALER>]\n");
    printf("  bench --bank <BANK> --k <K> --beta <B> --leaf-size 16 --trials 3 --out <BENCH_JSON> [--scaler <SCALER>] [--sizes 500,1500,4000]\n");
    printf("  trace-one --bank <BANK> --sample-id <ID> --k <K> --beta <B> --mode <MODE> --out <TRACE_JSON> [--scaler <SCALER>] [--leaf-size 16]\n");
    printf("  dump-vec --bank <BANK> --sample-id <ID> --lookup <hash|scan>\n");
    printf("  graph-analyze --cm-csv <CM_CSV> --out <GRAPH_JSON>\n");
    printf("  cm-from-csv --pred-csv <PRED_CSV> --cm-out <CM_CSV> [--mis-out <MIS_CSV>] [--filter-pair u,v]\n");
    printf("  version | help\n");
}

int main(int argc, char **argv) {
#ifdef _WIN32
    (void)SetConsoleOutputCP(CP_UTF8);
    (void)_setmode(_fileno(stdout), _O_BINARY);
    (void)_setmode(_fileno(stdin), _O_BINARY);
#endif
    if (argc < 2) {
        print_usage();
        return ROSE_ERR_INVALID_ARG;
    }
    if (strcmp(argv[1], "version") == 0 || strcmp(argv[1], "--version") == 0) {
        printf("{\"command\":\"version\",\"ok\":true,\"version\":\"%s\",\"protocol\":\"ROSE_ENGINE_JSON_V1\"}\n",
               ROSE_VERSION_STRING);
        return 0;
    }
    if (strcmp(argv[1], "help") == 0 || strcmp(argv[1], "--help") == 0 || strcmp(argv[1], "-h") == 0) {
        print_usage();
        return 0;
    }
    if (strcmp(argv[1], "test-ds") == 0) {
        return cmd_test_ds(argc, argv);
    }
    if (strcmp(argv[1], "test-ae") == 0) {
        return cmd_test_ae(argc, argv);
    }
    if (strcmp(argv[1], "fit-scaler") == 0) {
        return cmd_fit_scaler(argc, argv);
    }
    if (strcmp(argv[1], "select-k") == 0) {
        return cmd_select_k(argc, argv);
    }
    if (strcmp(argv[1], "verify-equiv") == 0) {
        return cmd_verify_equiv(argc, argv);
    }
    if (strcmp(argv[1], "predict-one") == 0) {
        return cmd_predict_one(argc, argv);
    }
    if (strcmp(argv[1], "predict-batch") == 0) {
        return cmd_predict_batch(argc, argv);
    }
    if (strcmp(argv[1], "bench") == 0) {
        return cmd_bench(argc, argv);
    }
    if (strcmp(argv[1], "trace-one") == 0) {
        return cmd_trace_one(argc, argv);
    }
    if (strcmp(argv[1], "dump-vec") == 0) {
        return cmd_dump_vec(argc, argv);
    }
    if (strcmp(argv[1], "graph-analyze") == 0) {
        return cmd_graph_analyze(argc, argv);
    }
    if (strcmp(argv[1], "cm-from-csv") == 0) {
        return cmd_cm_from_csv(argc, argv);
    }
    {
        char msg[256];
        snprintf(msg, sizeof(msg), "unknown subcommand: %s", argv[1]);
        return print_error(argv[1], ROSE_ERR_INVALID_ARG, msg);
    }
}
