/* Unit test for rose_cm_csv: predictions CSV -> confusion matrix -> misclassified CSV. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "rose_cm_csv.h"

static int write_text(const char *path, const char *text) {
    FILE *f = fopen(path, "wb");
    if (f == NULL) {
        return 0;
    }
    fputs(text, f);
    fclose(f);
    return 1;
}

int main(void) {
    const char *pred_path = "rose_cm_csv_test_pred.csv";
    const char *mis_path = "rose_cm_csv_test_mis.csv";
    const char *csv =
        "sample_id,display_id,split,true_label,pred_label\n"
        "6,R00005,TEST,0,0\n"
        "7,R00006,TEST,1,2\n"
        "8,R00007,TEST,4,3\n"
        "9,R00008,TEST,2,2\n";
    int cm[ROSE_NUM_CLASSES][ROSE_NUM_CLASSES];
    uint32_t valid = 0, bad = 0;
    uint32_t *sids = NULL;
    int8_t *trues = NULL, *preds = NULL;
    int rc;
    int n_mis;
    FILE *f;
    char buf[512];
    size_t got;
    int failed = 0;

    if (!write_text(pred_path, csv)) {
        fprintf(stderr, "cannot write test fixture\n");
        return 1;
    }
    rc = cm_from_pred_csv(pred_path, cm, &valid, &bad, &sids, &trues, &preds);
    if (rc != ROSE_OK || valid != 4u || bad != 0u || cm_total(cm) != 4 || cm_correct(cm) != 2) {
        fprintf(stderr, "FAIL parse: rc=%d valid=%u bad=%u total=%d correct=%d\n",
                rc, valid, bad, cm_total(cm), cm_correct(cm));
        failed = 1;
    }
    if (!failed && (cm[0][0] != 1 || cm[1][2] != 1 || cm[4][3] != 1 || cm[2][2] != 1)) {
        fprintf(stderr, "FAIL matrix cells\n");
        failed = 1;
    }
    n_mis = cm_write_misclassified_csv(mis_path, sids, trues, preds, valid);
    if (n_mis != 2) {
        fprintf(stderr, "FAIL misclassified count=%d\n", n_mis);
        failed = 1;
    }
    f = fopen(mis_path, "rb");
    if (f == NULL) {
        fprintf(stderr, "FAIL cannot read misclassified csv\n");
        failed = 1;
    } else {
        got = fread(buf, 1, sizeof(buf) - 1u, f);
        buf[got] = '\0';
        fclose(f);
        if (strstr(buf, "7,1,霜霉病,2,干叶") == NULL || strstr(buf, "8,4,虫孔,3,健康叶") == NULL) {
            fprintf(stderr, "FAIL misclassified content\n");
            failed = 1;
        }
    }
    /* Malformed rows are skipped and counted; header aliases true_id/pred_id work. */
    if (!write_text(pred_path, "sample_id,true_id,pred_id\n1,0,0\nbad,row\n2,9,1\n3,2,2\n")) {
        failed = 1;
    } else {
        free(sids);
        free(trues);
        free(preds);
        sids = NULL;
        trues = NULL;
        preds = NULL;
        rc = cm_from_pred_csv(pred_path, cm, &valid, &bad, &sids, &trues, &preds);
        if (rc != ROSE_OK || valid != 2u || bad != 2u) {
            fprintf(stderr, "FAIL bad-row counting: rc=%d valid=%u bad=%u\n", rc, valid, bad);
            failed = 1;
        }
    }
    /* Missing required header columns must fail. */
    free(sids);
    free(trues);
    free(preds);
    if (!write_text(pred_path, "foo,bar\n1,2\n")) {
        failed = 1;
    } else {
        rc = cm_from_pred_csv(pred_path, cm, &valid, &bad, &sids, &trues, &preds);
        if (rc != ROSE_ERR_BAD_FORMAT) {
            fprintf(stderr, "FAIL missing header: rc=%d\n", rc);
            failed = 1;
        }
    }
    remove(pred_path);
    remove(mis_path);
    if (failed) {
        return 1;
    }
    printf("rose_cm_csv tests: 4 checks passed\n");
    return 0;
}
