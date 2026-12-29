#ifndef ROSE_TYPES_H
#define ROSE_TYPES_H

#include <stddef.h>
#include <stdint.h>
#include <stdio.h>

#ifdef __cplusplus
extern "C" {
#endif

/* ------------------------------------------------------------------------- */
/* Global constants                                                         */
/* ------------------------------------------------------------------------- */
#define ROSE_NUM_CLASSES 5u
#define ROSE_DIST_EPS 1e-12
#define ROSE_DEFAULT_LEAF_SIZE 16u
#define ROSE_DEFAULT_K 5u
#define ROSE_FISHER_GAMMA 0.25
#define ROSE_STD_EPS 1e-8
#define ROSE_L2_EPS 1e-12
#define ROSE_TIE_TOL 1e-12
#define ROSE_MAX_DIM 4096u
#define ROSE_VERSION_STRING "1.0.0"

/* ------------------------------------------------------------------------- */
/* Status codes                                                              */
/* ------------------------------------------------------------------------- */
typedef enum {
    ROSE_OK = 0,
    ROSE_ERR_INVALID_ARG = 1,
    ROSE_ERR_IO = 2,
    ROSE_ERR_BAD_FORMAT = 3,
    ROSE_ERR_DIM_MISMATCH = 4,
    ROSE_ERR_DUPLICATE_KEY = 5,
    ROSE_ERR_NOT_FOUND = 6,
    ROSE_ERR_EMPTY_INDEX = 7,
    ROSE_ERR_OUT_OF_MEMORY = 8,
    ROSE_ERR_INVARIANT = 9,
    ROSE_ERR_EQUIVALENCE = 10
} RoseStatus;

typedef enum {
    ROSE_SPLIT_TRAIN_ORIG = 0,
    ROSE_SPLIT_VAL = 1,
    ROSE_SPLIT_TEST = 2,
    ROSE_SPLIT_TRAIN_AUG = 3,
    ROSE_SPLIT_ONLINE = 255
} RoseSplit;

typedef enum {
    RETRIEVAL_LINEAR_HEAP = 0,
    RETRIEVAL_BALLTREE_HEAP = 1,
    RETRIEVAL_LINEAR_FULLSORT = 2
} RoseRetrievalMode;

/* ------------------------------------------------------------------------- */
/* Telemetry and logical sample record (never contains a path)              */
/* ------------------------------------------------------------------------- */
typedef struct {
    uint64_t dist_calcs;            /* number of D-dim Euclidean distance computations */
    uint64_t comparisons;           /* key comparisons (tree / heap / sort / hash chain) */
    uint64_t swaps_or_moves;        /* element swaps or moves */
    uint64_t nodes_visited;         /* ball-tree nodes visited */
    uint64_t nodes_pruned;          /* ball-tree subtrees pruned as a whole */
    uint64_t points_pruned_annular; /* leaf points pruned by O(1) annular triangle inequality */
    size_t extra_bytes;             /* structure/query own extra allocated bytes (excl. shared bank) */
} OpsCounter;

typedef struct {
    uint32_t sample_id; /* globally unique positive sample id */
    uint32_t feat_row;  /* row index in the contiguous feature matrix */
    uint16_t feat_dim;  /* feature dimension (256 / 768 / 64) */
    uint8_t split_id;   /* RoseSplit value */
    int8_t true_label;  /* 0..4; -1 for blind online queries */
} SampleRecord;

/* ------------------------------------------------------------------------- */
/* label_map (zero malloc)                                                  */
/* ------------------------------------------------------------------------- */
const char *label_en(int label_id);
const char *label_cn(int label_id);
int label_from_en(const char *str); /* -1 when unknown; "Black Sport" -> 0 */

/* ------------------------------------------------------------------------- */
/* confusion_matrix (zero malloc)                                           */
/* ------------------------------------------------------------------------- */
void cm_zero(int cm[ROSE_NUM_CLASSES][ROSE_NUM_CLASSES]);
int cm_add(int cm[ROSE_NUM_CLASSES][ROSE_NUM_CLASSES], int true_id, int pred_id);
int cm_total(int cm[ROSE_NUM_CLASSES][ROSE_NUM_CLASSES]);
int cm_correct(int cm[ROSE_NUM_CLASSES][ROSE_NUM_CLASSES]);
double cm_accuracy(int cm[ROSE_NUM_CLASSES][ROSE_NUM_CLASSES]);
int cm_export_csv(int cm[ROSE_NUM_CLASSES][ROSE_NUM_CLASSES], const char *path);
/* Print every sample id whose (true_label, pred_label) == (true_id, pred_id). */
int cm_filter_pair_print(
    int cm[ROSE_NUM_CLASSES][ROSE_NUM_CLASSES],
    int true_id,
    int pred_id,
    const uint32_t *sample_ids,
    const int8_t *true_labels,
    const int8_t *pred_labels,
    uint32_t n,
    FILE *out);

/* ------------------------------------------------------------------------- */
/* Shared helpers                                                            */
/* ------------------------------------------------------------------------- */
const char *rose_status_name(RoseStatus status);
const char *rose_split_name(uint8_t split_id);
const char *rose_mode_name(RoseRetrievalMode mode);
int rose_strcasecmp(const char *a, const char *b);
int rose_strncasecmp(const char *a, const char *b, size_t n);

#ifdef __cplusplus
}
#endif

#endif /* ROSE_TYPES_H */
