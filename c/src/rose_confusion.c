#include "rose_types.h"

#include <string.h>

void cm_zero(int cm[ROSE_NUM_CLASSES][ROSE_NUM_CLASSES]) {
    memset(cm, 0, sizeof(int) * ROSE_NUM_CLASSES * ROSE_NUM_CLASSES);
}

int cm_add(int cm[ROSE_NUM_CLASSES][ROSE_NUM_CLASSES], int true_id, int pred_id) {
    if (true_id < 0 || (unsigned)true_id >= ROSE_NUM_CLASSES) {
        return ROSE_ERR_INVALID_ARG;
    }
    if (pred_id < 0 || (unsigned)pred_id >= ROSE_NUM_CLASSES) {
        return ROSE_ERR_INVALID_ARG;
    }
    cm[true_id][pred_id] += 1;
    return ROSE_OK;
}

int cm_total(int cm[ROSE_NUM_CLASSES][ROSE_NUM_CLASSES]) {
    int r, c, total = 0;
    for (r = 0; r < (int)ROSE_NUM_CLASSES; ++r) {
        for (c = 0; c < (int)ROSE_NUM_CLASSES; ++c) {
            total += cm[r][c];
        }
    }
    return total;
}

int cm_correct(int cm[ROSE_NUM_CLASSES][ROSE_NUM_CLASSES]) {
    int c, correct = 0;
    for (c = 0; c < (int)ROSE_NUM_CLASSES; ++c) {
        correct += cm[c][c];
    }
    return correct;
}

double cm_accuracy(int cm[ROSE_NUM_CLASSES][ROSE_NUM_CLASSES]) {
    int total = cm_total(cm);
    if (total <= 0) {
        return 0.0;
    }
    return (double)cm_correct(cm) / (double)total;
}

int cm_export_csv(int cm[ROSE_NUM_CLASSES][ROSE_NUM_CLASSES], const char *path) {
    FILE *f;
    int r, c;
    if (path == NULL) {
        return ROSE_ERR_INVALID_ARG;
    }
    f = fopen(path, "wb");
    if (f == NULL) {
        return ROSE_ERR_IO;
    }
    fprintf(f, "true_label,true_en,true_zh,pred_0,pred_1,pred_2,pred_3,pred_4,row_total\n");
    for (r = 0; r < (int)ROSE_NUM_CLASSES; ++r) {
        int row_total = 0;
        for (c = 0; c < (int)ROSE_NUM_CLASSES; ++c) {
            row_total += cm[r][c];
        }
        fprintf(f, "%d,%s,%s", r, label_en(r), label_cn(r));
        for (c = 0; c < (int)ROSE_NUM_CLASSES; ++c) {
            fprintf(f, ",%d", cm[r][c]);
        }
        fprintf(f, ",%d\n", row_total);
    }
    if (fclose(f) != 0) {
        return ROSE_ERR_IO;
    }
    return ROSE_OK;
}

int cm_filter_pair_print(
    int cm[ROSE_NUM_CLASSES][ROSE_NUM_CLASSES],
    int true_id,
    int pred_id,
    const uint32_t *sample_ids,
    const int8_t *true_labels,
    const int8_t *pred_labels,
    uint32_t n,
    FILE *out) {
    uint32_t i;
    int matches = 0;
    if (true_id < 0 || (unsigned)true_id >= ROSE_NUM_CLASSES ||
        pred_id < 0 || (unsigned)pred_id >= ROSE_NUM_CLASSES) {
        return ROSE_ERR_INVALID_ARG;
    }
    if (out == NULL) {
        out = stdout;
    }
    fprintf(out, "混淆类对 (%d %s -> %d %s) 样本编号: ", true_id, label_en(true_id), pred_id, label_en(pred_id));
    if (sample_ids != NULL && true_labels != NULL && pred_labels != NULL) {
        for (i = 0; i < n; ++i) {
            if ((int)true_labels[i] == true_id && (int)pred_labels[i] == pred_id) {
                if (matches > 0) {
                    fprintf(out, ", ");
                }
                fprintf(out, "%u", sample_ids[i]);
                ++matches;
            }
        }
    }
    fprintf(out, "\n");
    if (cm != NULL) {
        fprintf(out, "cm[%d][%d] = %d\n", true_id, pred_id, cm[true_id][pred_id]);
    }
    fprintf(out, "matched = %d\n", matches);
    return ROSE_OK;
}
