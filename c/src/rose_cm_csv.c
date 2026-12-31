#include "rose_cm_csv.h"

#include <stdlib.h>
#include <string.h>

#include "rose_util.h"

#define CM_CSV_LINE_MAX 4096
#define CM_CSV_MAX_FIELDS 64

static int cm_parse_u32_strict(const char *s, uint32_t *out) {
    const char *p;
    unsigned long long v = 0;
    if (s == NULL || *s == '\0') {
        return 0;
    }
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

static int cm_parse_label_strict(const char *s, int *out) {
    uint32_t v = 0;
    if (!cm_parse_u32_strict(s, &v) || v >= (uint32_t)ROSE_NUM_CLASSES) {
        return 0;
    }
    *out = (int)v;
    return 1;
}

static int cm_col_is(const char *field, const char *a, const char *b) {
    if (rose_strcasecmp(field, a) == 0) {
        return 1;
    }
    return b != NULL && rose_strcasecmp(field, b) == 0;
}

int cm_from_pred_csv(const char *csv_path,
                     int cm[ROSE_NUM_CLASSES][ROSE_NUM_CLASSES],
                     uint32_t *out_valid,
                     uint32_t *out_bad,
                     uint32_t **out_sample_ids,
                     int8_t **out_true,
                     int8_t **out_pred) {
    FILE *f;
    char line[CM_CSV_LINE_MAX];
    char header[CM_CSV_LINE_MAX];
    char *hfields[CM_CSV_MAX_FIELDS];
    int sid_col = -1;
    int true_col = -1;
    int pred_col = -1;
    int have_header = 0;
    uint32_t cap = 0;
    uint32_t n = 0;
    uint32_t bad = 0;
    uint32_t *sids = NULL;
    int8_t *trues = NULL;
    int8_t *preds = NULL;
    int rc = ROSE_OK;

    if (csv_path == NULL || cm == NULL || out_valid == NULL || out_bad == NULL ||
        out_sample_ids == NULL || out_true == NULL || out_pred == NULL) {
        return ROSE_ERR_INVALID_ARG;
    }
    *out_valid = 0;
    *out_bad = 0;
    *out_sample_ids = NULL;
    *out_true = NULL;
    *out_pred = NULL;
    cm_zero(cm);
    f = fopen(csv_path, "rb");
    if (f == NULL) {
        return ROSE_ERR_IO;
    }
    while (fgets(line, (int)sizeof(line), f) != NULL) {
        size_t len = strlen(line);
        char *fields[CM_CSV_MAX_FIELDS];
        int nf;
        if (len == (size_t)(sizeof(line) - 1) && line[len - 1] != '\n') {
            int ch;
            while ((ch = fgetc(f)) != '\n' && ch != EOF) {
                /* discard rest of over-long line */
            }
            if (!have_header) {
                fclose(f);
                return ROSE_ERR_BAD_FORMAT;
            }
            bad += 1u;
            continue;
        }
        if (!have_header) {
            char *first;
            if (len == 0 || (len == 1 && (line[0] == '\n' || line[0] == '\r'))) {
                continue;
            }
            memcpy(header, line, len + 1u);
            nf = rose_split_csv_line(header, hfields, CM_CSV_MAX_FIELDS);
            if (nf <= 0) {
                fclose(f);
                return ROSE_ERR_BAD_FORMAT;
            }
            first = hfields[0];
            if ((unsigned char)first[0] == 0xEFu && (unsigned char)first[1] == 0xBBu &&
                (unsigned char)first[2] == 0xBFu) {
                first += 3;
            }
            for (int c = 0; c < nf; ++c) {
                const char *name = (c == 0) ? first : hfields[c];
                if (cm_col_is(name, "sample_id", NULL)) {
                    sid_col = c;
                } else if (cm_col_is(name, "true_label", "true_id")) {
                    true_col = c;
                } else if (cm_col_is(name, "pred_label", "pred_id")) {
                    pred_col = c;
                }
            }
            if (sid_col < 0 || true_col < 0 || pred_col < 0) {
                fclose(f);
                return ROSE_ERR_BAD_FORMAT;
            }
            have_header = 1;
            continue;
        }
        nf = rose_split_csv_line(line, fields, CM_CSV_MAX_FIELDS);
        if (nf <= 0) {
            continue;
        }
        if (sid_col >= nf || true_col >= nf || pred_col >= nf) {
            bad += 1u;
            continue;
        }
        {
            uint32_t sid = 0;
            int t = 0;
            int p = 0;
            if (!cm_parse_u32_strict(fields[sid_col], &sid) ||
                !cm_parse_label_strict(fields[true_col], &t) ||
                !cm_parse_label_strict(fields[pred_col], &p)) {
                bad += 1u;
                continue;
            }
            if (n == cap) {
                uint32_t new_cap = cap == 0 ? 64u : cap * 2u;
                uint32_t *ns;
                int8_t *nt;
                int8_t *np;
                if (new_cap < cap) {
                    rc = ROSE_ERR_OUT_OF_MEMORY;
                    break;
                }
                ns = (uint32_t *)realloc(sids, (size_t)new_cap * sizeof(uint32_t));
                if (ns == NULL) {
                    rc = ROSE_ERR_OUT_OF_MEMORY;
                    break;
                }
                sids = ns;
                nt = (int8_t *)realloc(trues, (size_t)new_cap * sizeof(int8_t));
                if (nt == NULL) {
                    rc = ROSE_ERR_OUT_OF_MEMORY;
                    break;
                }
                trues = nt;
                np = (int8_t *)realloc(preds, (size_t)new_cap * sizeof(int8_t));
                if (np == NULL) {
                    rc = ROSE_ERR_OUT_OF_MEMORY;
                    break;
                }
                preds = np;
                cap = new_cap;
            }
            sids[n] = sid;
            trues[n] = (int8_t)t;
            preds[n] = (int8_t)p;
            n += 1u;
            if (cm_add(cm, t, p) != ROSE_OK) {
                bad += 1u;
                n -= 1u;
            }
        }
    }
    fclose(f);
    if (rc == ROSE_OK && (!have_header || n == 0u)) {
        rc = ROSE_ERR_BAD_FORMAT;
    }
    if (rc != ROSE_OK) {
        free(sids);
        free(trues);
        free(preds);
        return rc;
    }
    *out_valid = n;
    *out_bad = bad;
    *out_sample_ids = sids;
    *out_true = trues;
    *out_pred = preds;
    return ROSE_OK;
}

int cm_write_misclassified_csv(const char *path,
                               const uint32_t *sample_ids,
                               const int8_t *true_labels,
                               const int8_t *pred_labels,
                               uint32_t n) {
    FILE *f;
    uint32_t i;
    int count = 0;
    if (path == NULL || (n > 0u && (sample_ids == NULL || true_labels == NULL || pred_labels == NULL))) {
        return ROSE_ERR_INVALID_ARG;
    }
    f = fopen(path, "wb");
    if (f == NULL) {
        return ROSE_ERR_IO;
    }
    fprintf(f, "sample_id,true_label,true_label_zh,pred_label,pred_label_zh\n");
    for (i = 0; i < n; ++i) {
        if (true_labels[i] != pred_labels[i]) {
            fprintf(f, "%u,%d,%s,%d,%s\n", sample_ids[i], (int)true_labels[i],
                    label_cn((int)true_labels[i]), (int)pred_labels[i],
                    label_cn((int)pred_labels[i]));
            count += 1;
        }
    }
    if (fclose(f) != 0) {
        return ROSE_ERR_IO;
    }
    return count;
}
