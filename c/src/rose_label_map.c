#include "rose_types.h"

#include <ctype.h>
#include <string.h>

static const char *const ROSE_EN_NAMES[ROSE_NUM_CLASSES] = {
    "Black Spot", "Downy Mildew", "Dry Leaf", "Healthy Leaf", "Insect Hole"};

static const char *const ROSE_CN_NAMES[ROSE_NUM_CLASSES] = {
    "黑斑病", "霜霉病", "干叶", "健康叶", "虫孔"};

const char *label_en(int label_id) {
    if (label_id < 0 || (unsigned)label_id >= ROSE_NUM_CLASSES) {
        return "UNKNOWN";
    }
    return ROSE_EN_NAMES[label_id];
}

const char *label_cn(int label_id) {
    if (label_id < 0 || (unsigned)label_id >= ROSE_NUM_CLASSES) {
        return "未知";
    }
    return ROSE_CN_NAMES[label_id];
}

/* Case-insensitive, whitespace-normalized alias lookup.
 * "Black Sport" (the dataset's Test/ typo) maps to 0 = Black Spot. */
int label_from_en(const char *str) {
    char buf[160];
    size_t j = 0;
    int prev_space = 1;
    const char *p;

    if (str == NULL) {
        return -1;
    }
    for (p = str; *p != '\0' && j + 1 < sizeof(buf); ++p) {
        unsigned char ch = (unsigned char)*p;
        if (ch == '_' || ch == '-') {
            ch = ' ';
        }
        if (isspace(ch)) {
            if (!prev_space) {
                buf[j++] = ' ';
                prev_space = 1;
            }
        } else {
            buf[j++] = (char)tolower(ch);
            prev_space = 0;
        }
    }
    while (j > 0 && buf[j - 1] == ' ') {
        --j;
    }
    buf[j] = '\0';

    if (strcmp(buf, "black spot") == 0 || strcmp(buf, "black sport") == 0) {
        return 0;
    }
    if (strcmp(buf, "downy mildew") == 0) {
        return 1;
    }
    if (strcmp(buf, "dry leaf") == 0) {
        return 2;
    }
    if (strcmp(buf, "healthy leaf") == 0) {
        return 3;
    }
    if (strcmp(buf, "insect hole") == 0) {
        return 4;
    }
    return -1;
}

const char *rose_status_name(RoseStatus status) {
    switch (status) {
        case ROSE_OK:
            return "ROSE_OK";
        case ROSE_ERR_INVALID_ARG:
            return "ROSE_ERR_INVALID_ARG";
        case ROSE_ERR_IO:
            return "ROSE_ERR_IO";
        case ROSE_ERR_BAD_FORMAT:
            return "ROSE_ERR_BAD_FORMAT";
        case ROSE_ERR_DIM_MISMATCH:
            return "ROSE_ERR_DIM_MISMATCH";
        case ROSE_ERR_DUPLICATE_KEY:
            return "ROSE_ERR_DUPLICATE_KEY";
        case ROSE_ERR_NOT_FOUND:
            return "ROSE_ERR_NOT_FOUND";
        case ROSE_ERR_EMPTY_INDEX:
            return "ROSE_ERR_EMPTY_INDEX";
        case ROSE_ERR_OUT_OF_MEMORY:
            return "ROSE_ERR_OUT_OF_MEMORY";
        case ROSE_ERR_INVARIANT:
            return "ROSE_ERR_INVARIANT";
        case ROSE_ERR_EQUIVALENCE:
            return "ROSE_ERR_EQUIVALENCE";
        default:
            return "ROSE_ERR_UNKNOWN";
    }
}

const char *rose_split_name(uint8_t split_id) {
    switch (split_id) {
        case ROSE_SPLIT_TRAIN_ORIG:
            return "TRAIN_ORIG";
        case ROSE_SPLIT_VAL:
            return "VAL";
        case ROSE_SPLIT_TEST:
            return "TEST";
        case ROSE_SPLIT_TRAIN_AUG:
            return "TRAIN_AUG";
        case ROSE_SPLIT_ONLINE:
            return "ONLINE";
        default:
            return "UNKNOWN";
    }
}

const char *rose_mode_name(RoseRetrievalMode mode) {
    switch (mode) {
        case RETRIEVAL_LINEAR_HEAP:
            return "linear";
        case RETRIEVAL_BALLTREE_HEAP:
            return "balltree";
        case RETRIEVAL_LINEAR_FULLSORT:
            return "fullsort";
        default:
            return "unknown";
    }
}

int rose_strcasecmp(const char *a, const char *b) {
    if (a == NULL || b == NULL) {
        return (a == b) ? 0 : (a == NULL ? -1 : 1);
    }
    while (*a != '\0' && *b != '\0') {
        int ca = tolower((unsigned char)*a);
        int cb = tolower((unsigned char)*b);
        if (ca != cb) {
            return ca - cb;
        }
        ++a;
        ++b;
    }
    return tolower((unsigned char)*a) - tolower((unsigned char)*b);
}

int rose_strncasecmp(const char *a, const char *b, size_t n) {
    size_t i;
    for (i = 0; i < n; ++i) {
        int ca = tolower((unsigned char)a[i]);
        int cb = tolower((unsigned char)b[i]);
        if (ca != cb) {
            return ca - cb;
        }
        if (a[i] == '\0') {
            return 0;
        }
    }
    return 0;
}
