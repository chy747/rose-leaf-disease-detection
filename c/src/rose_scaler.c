#include "rose_scaler.h"

#include <math.h>
#include <stdlib.h>
#include <string.h>

#include "rose_util.h"

#if (defined(__x86_64__) || defined(_M_X64)) && (defined(__GNUC__) || defined(__clang__)) && defined(ROSE_ENABLE_AVX2_KERNEL) && (ROSE_ENABLE_AVX2_KERNEL != 0)
#include <immintrin.h>
#define ROSE_HAVE_AVX2_KERNEL 1

/* Optional x86-64 AVX2 fast path (compile-time opt-in via
 * -DROSE_ENABLE_AVX2_KERNEL=1): 4 float inputs are widened exactly to double
 * and accumulated in 4 independent lanes matching the scalar s0..s3 chains.
 * The default build is the portable ISO C11 scalar implementation below; on
 * non-x86 or when the macro is not set, no intrinsic header is included. */
__attribute__((target("avx2")))
static double rose_l2_distance_avx2(const float *a, const float *b, uint16_t dim) {
    __m256d acc = _mm256_setzero_pd();
    uint16_t j = 0;
    for (; (uint32_t)j + 3u < (uint32_t)dim; j = (uint16_t)(j + 4u)) {
        __m256d va = _mm256_cvtps_pd(_mm_loadu_ps(a + j));
        __m256d vb = _mm256_cvtps_pd(_mm_loadu_ps(b + j));
        __m256d d = _mm256_sub_pd(va, vb);
        acc = _mm256_add_pd(acc, _mm256_mul_pd(d, d));
    }
    double lanes[4];
    _mm256_storeu_pd(lanes, acc);
    double sum = (lanes[0] + lanes[1]) + (lanes[2] + lanes[3]);
    for (; j < dim; ++j) {
        double d = (double)a[j] - (double)b[j];
        sum += d * d;
    }
    _mm256_zeroupper();
    return sqrt(sum);
}
#endif

double rose_l2_distance(const float *a, const float *b, uint16_t dim, OpsCounter *ops) {
#if defined(ROSE_HAVE_AVX2_KERNEL)
    if (__builtin_cpu_supports("avx2")) {
        double avx_sum = rose_l2_distance_avx2(a, b, dim);
        if (ops != NULL) {
            ops->dist_calcs += 1u;
        }
        return avx_sum;
    }
#endif
    /* Four independent double accumulators hide FP addition latency while keeping
     * full double accumulation and the single shared kernel used by every
     * retrieval backend (linear / balltree / fullsort). */
    double s0 = 0.0, s1 = 0.0, s2 = 0.0, s3 = 0.0;
    uint16_t j = 0;
    for (; (uint32_t)j + 3u < (uint32_t)dim; j = (uint16_t)(j + 4u)) {
        double d0 = (double)a[j] - (double)b[j];
        double d1 = (double)a[j + 1u] - (double)b[j + 1u];
        double d2 = (double)a[j + 2u] - (double)b[j + 2u];
        double d3 = (double)a[j + 3u] - (double)b[j + 3u];
        s0 += d0 * d0;
        s1 += d1 * d1;
        s2 += d2 * d2;
        s3 += d3 * d3;
    }
    {
        double sum = (s0 + s1) + (s2 + s3);
        for (; j < dim; ++j) {
            double d = (double)a[j] - (double)b[j];
            sum += d * d;
        }
        if (ops != NULL) {
            ops->dist_calcs += 1u;
        }
        return sqrt(sum);
    }
}

int rose_scaler_init(FeatureScaler *scaler, uint32_t dim) {
    if (scaler == NULL || dim == 0 || dim > ROSE_MAX_DIM) {
        return ROSE_ERR_INVALID_ARG;
    }
    memset(scaler, 0, sizeof(*scaler));
    scaler->dim = dim;
    scaler->eps_std = ROSE_STD_EPS;
    scaler->fisher_gamma = ROSE_FISHER_GAMMA;
    scaler->enable_fisher = 1u;
    scaler->l2_norm = 1u;
    scaler->mean = (double *)calloc(dim, sizeof(double));
    scaler->inv_std = (double *)calloc(dim, sizeof(double));
    scaler->fisher_weight = (double *)calloc(dim, sizeof(double));
    if (scaler->mean == NULL || scaler->inv_std == NULL || scaler->fisher_weight == NULL) {
        rose_scaler_free(scaler);
        return ROSE_ERR_OUT_OF_MEMORY;
    }
    return ROSE_OK;
}

void rose_scaler_free(FeatureScaler *scaler) {
    if (scaler == NULL) {
        return;
    }
    free(scaler->mean);
    free(scaler->inv_std);
    free(scaler->fisher_weight);
    memset(scaler, 0, sizeof(*scaler));
}

int rose_scaler_fit(FeatureScaler *scaler,
                     const float *features,
                     const int8_t *labels,
                     const uint8_t *splits,
                     uint32_t n_samples,
                     uint16_t dim,
                     int include_aug,
                     int enable_fisher) {
    uint32_t i, j, c;
    uint64_t n_train = 0;
    uint64_t counts[ROSE_NUM_CLASSES] = {0, 0, 0, 0, 0};
    double *class_sum = NULL;
    double *class_mean = NULL;
    double *within = NULL;
    int status;

    if (scaler == NULL || features == NULL || labels == NULL || splits == NULL ||
        n_samples == 0 || dim == 0 || dim > ROSE_MAX_DIM) {
        return ROSE_ERR_INVALID_ARG;
    }
    status = rose_scaler_init(scaler, dim);
    if (status != ROSE_OK) {
        return status;
    }
    scaler->enable_fisher = enable_fisher ? 1u : 0u;
    scaler->l2_norm = 1u;
    scaler->eps_std = ROSE_STD_EPS;
    scaler->fisher_gamma = ROSE_FISHER_GAMMA;

    /* Select TRAIN rows only */
    for (i = 0; i < n_samples; ++i) {
        uint8_t sp = splits[i];
        int8_t lb = labels[i];
        if (sp == (uint8_t)ROSE_SPLIT_TRAIN_ORIG || (include_aug && sp == (uint8_t)ROSE_SPLIT_TRAIN_AUG)) {
            if (lb < 0 || lb >= (int8_t)ROSE_NUM_CLASSES) {
                rose_scaler_free(scaler);
                return ROSE_ERR_INVALID_ARG;
            }
            n_train += 1u;
            counts[(unsigned)lb] += 1u;
        }
    }
    if (n_train == 0) {
        rose_scaler_free(scaler);
        return ROSE_ERR_EMPTY_INDEX;
    }

    /* Mean */
    for (j = 0; j < dim; ++j) {
        double sum = 0.0;
        for (i = 0; i < n_samples; ++i) {
            if (splits[i] == (uint8_t)ROSE_SPLIT_TRAIN_ORIG ||
                (include_aug && splits[i] == (uint8_t)ROSE_SPLIT_TRAIN_AUG)) {
                sum += (double)features[(size_t)i * dim + j];
            }
        }
        scaler->mean[j] = sum / (double)n_train;
    }

    /* Population std and zero-variance guard.
     * Zero-variance columns are stored as inv_std = 0.0 so that every input maps to z = 0.0. */
    for (j = 0; j < dim; ++j) {
        double ssq = 0.0;
        double var;
        double sd;
        for (i = 0; i < n_samples; ++i) {
            if (splits[i] == (uint8_t)ROSE_SPLIT_TRAIN_ORIG ||
                (include_aug && splits[i] == (uint8_t)ROSE_SPLIT_TRAIN_AUG)) {
                double d = (double)features[(size_t)i * dim + j] - scaler->mean[j];
                ssq += d * d;
            }
        }
        var = ssq / (double)n_train;
        sd = sqrt(var);
        if (!(sd >= scaler->eps_std)) { /* includes NaN */
            scaler->inv_std[j] = 0.0;
        } else {
            scaler->inv_std[j] = 1.0 / sd;
        }
    }

    for (c = 0; c < ROSE_NUM_CLASSES; ++c) {
        scaler->train_class_counts[c] = (uint32_t)counts[c];
    }

    if (!enable_fisher) {
        for (j = 0; j < dim; ++j) {
            scaler->fisher_weight[j] = 1.0;
        }
        return ROSE_OK;
    }

    class_sum = (double *)calloc((size_t)ROSE_NUM_CLASSES * dim, sizeof(double));
    class_mean = (double *)calloc((size_t)ROSE_NUM_CLASSES * dim, sizeof(double));
    within = (double *)calloc(dim, sizeof(double));
    if (class_sum == NULL || class_mean == NULL || within == NULL) {
        free(class_sum);
        free(class_mean);
        free(within);
        rose_scaler_free(scaler);
        return ROSE_ERR_OUT_OF_MEMORY;
    }

    /* Raw class sums and means */
    for (i = 0; i < n_samples; ++i) {
        uint8_t sp = splits[i];
        if (sp == (uint8_t)ROSE_SPLIT_TRAIN_ORIG || (include_aug && sp == (uint8_t)ROSE_SPLIT_TRAIN_AUG)) {
            uint32_t lb = (uint32_t)labels[i];
            const float *row = features + (size_t)i * dim;
            for (j = 0; j < dim; ++j) {
                class_sum[(size_t)lb * dim + j] += (double)row[j];
            }
        }
    }
    for (c = 0; c < ROSE_NUM_CLASSES; ++c) {
        if (counts[c] == 0) {
            continue;
        }
        for (j = 0; j < dim; ++j) {
            double raw_mean = class_sum[(size_t)c * dim + j] / (double)counts[c];
            double mu_z = scaler->inv_std[j] > 0.0 ? (raw_mean - scaler->mean[j]) * scaler->inv_std[j] : 0.0;
            class_mean[(size_t)c * dim + j] = mu_z;
        }
    }

    /* Within-class sum of squares in z-space */
    for (i = 0; i < n_samples; ++i) {
        uint8_t sp = splits[i];
        if (sp == (uint8_t)ROSE_SPLIT_TRAIN_ORIG || (include_aug && sp == (uint8_t)ROSE_SPLIT_TRAIN_AUG)) {
            uint32_t lb = (uint32_t)labels[i];
            const float *row = features + (size_t)i * dim;
            for (j = 0; j < dim; ++j) {
                double z = scaler->inv_std[j] > 0.0 ? ((double)row[j] - scaler->mean[j]) * scaler->inv_std[j] : 0.0;
                double d = z - class_mean[(size_t)lb * dim + j];
                within[j] += d * d;
            }
        }
    }

    {
        double mean_f_plus_gamma = 0.0;
        double *f_plus_gamma = (double *)malloc((size_t)dim * sizeof(double));
        if (f_plus_gamma == NULL) {
            free(class_sum);
            free(class_mean);
            free(within);
            rose_scaler_free(scaler);
            return ROSE_ERR_OUT_OF_MEMORY;
        }
        for (j = 0; j < dim; ++j) {
            double numerator = 0.0;
            double F;
            for (c = 0; c < ROSE_NUM_CLASSES; ++c) {
                double mu = class_mean[(size_t)c * dim + j];
                numerator += (double)counts[c] * mu * mu;
            }
            F = numerator / (within[j] + 1e-6);
            f_plus_gamma[j] = F + scaler->fisher_gamma;
            mean_f_plus_gamma += f_plus_gamma[j];
        }
        mean_f_plus_gamma /= (double)dim;
        for (j = 0; j < dim; ++j) {
            if (mean_f_plus_gamma > 1e-30 && f_plus_gamma[j] > 0.0) {
                scaler->fisher_weight[j] = sqrt(f_plus_gamma[j] / mean_f_plus_gamma);
            } else {
                scaler->fisher_weight[j] = 1.0;
            }
        }
        free(f_plus_gamma);
    }

    free(class_sum);
    free(class_mean);
    free(within);
    return ROSE_OK;
}

int rose_scaler_transform_one(const FeatureScaler *scaler, const float *in, float *out, OpsCounter *ops) {
    double tmp[ROSE_MAX_DIM];
    double sum_sq = 0.0;
    double norm;
    double scale;
    uint32_t j;
    if (scaler == NULL || in == NULL || out == NULL || scaler->mean == NULL || scaler->inv_std == NULL ||
        scaler->fisher_weight == NULL) {
        return ROSE_ERR_INVALID_ARG;
    }
    if (scaler->dim == 0 || scaler->dim > ROSE_MAX_DIM) {
        return ROSE_ERR_INVALID_ARG;
    }
    for (j = 0; j < scaler->dim; ++j) {
        double z;
        double zp;
        if (scaler->inv_std[j] == 0.0) {
            z = 0.0;
        } else {
            z = ((double)in[j] - scaler->mean[j]) * scaler->inv_std[j];
        }
        if (scaler->enable_fisher) {
            zp = z * scaler->fisher_weight[j];
        } else {
            zp = z;
        }
        tmp[j] = zp;
        sum_sq += zp * zp;
    }
    if (scaler->l2_norm) {
        norm = sqrt(sum_sq);
        if (norm < ROSE_L2_EPS) {
            norm = ROSE_L2_EPS;
        }
        scale = 1.0 / norm;
    } else {
        scale = 1.0;
    }
    for (j = 0; j < scaler->dim; ++j) {
        out[j] = (float)(tmp[j] * scale);
    }
    if (ops != NULL) {
        ops->comparisons += (uint64_t)scaler->dim;
    }
    return ROSE_OK;
}

int rose_scaler_transform_many(const FeatureScaler *scaler, const float *in, float *out, uint32_t n_samples) {
    uint32_t i;
    if (scaler == NULL || in == NULL || out == NULL) {
        return ROSE_ERR_INVALID_ARG;
    }
    for (i = 0; i < n_samples; ++i) {
        int st = rose_scaler_transform_one(scaler, in + (size_t)i * scaler->dim,
                                            out + (size_t)i * scaler->dim, NULL);
        if (st != ROSE_OK) {
            return st;
        }
    }
    return ROSE_OK;
}

static void put_u32(uint8_t *p, uint32_t v) {
    p[0] = (uint8_t)(v & 0xffu);
    p[1] = (uint8_t)((v >> 8) & 0xffu);
    p[2] = (uint8_t)((v >> 16) & 0xffu);
    p[3] = (uint8_t)((v >> 24) & 0xffu);
}

static uint32_t get_u32(const uint8_t *p) {
    return (uint32_t)p[0] | ((uint32_t)p[1] << 8) | ((uint32_t)p[2] << 16) | ((uint32_t)p[3] << 24);
}

int rose_scaler_save(const FeatureScaler *scaler, const char *path) {
    FILE *f;
    uint8_t header[ROSE_SCALER_HEADER_BYTES];
    uint32_t j;
    if (scaler == NULL || path == NULL || scaler->mean == NULL || scaler->inv_std == NULL ||
        scaler->fisher_weight == NULL) {
        return ROSE_ERR_INVALID_ARG;
    }
    if (scaler->dim == 0 || scaler->dim > ROSE_MAX_DIM) {
        return ROSE_ERR_INVALID_ARG;
    }
    memset(header, 0, sizeof(header));
    memcpy(header, "ROSESCAL", 8);
    put_u32(header + 8, 2u); /* version */
    put_u32(header + 12, scaler->dim);
    {
        double eps = scaler->eps_std;
        double gamma = scaler->fisher_gamma;
        memcpy(header + 16, &eps, sizeof(double));
        memcpy(header + 24, &gamma, sizeof(double));
    }
    put_u32(header + 32, scaler->enable_fisher);
    put_u32(header + 36, scaler->l2_norm);

    f = fopen(path, "wb");
    if (f == NULL) {
        return ROSE_ERR_IO;
    }
    if (fwrite(header, 1, sizeof(header), f) != sizeof(header)) {
        fclose(f);
        return ROSE_ERR_IO;
    }
    for (j = 0; j < scaler->dim; ++j) {
        if (fwrite(&scaler->mean[j], sizeof(double), 1, f) != 1) {
            fclose(f);
            return ROSE_ERR_IO;
        }
    }
    for (j = 0; j < scaler->dim; ++j) {
        if (fwrite(&scaler->inv_std[j], sizeof(double), 1, f) != 1) {
            fclose(f);
            return ROSE_ERR_IO;
        }
    }
    for (j = 0; j < scaler->dim; ++j) {
        if (fwrite(&scaler->fisher_weight[j], sizeof(double), 1, f) != 1) {
            fclose(f);
            return ROSE_ERR_IO;
        }
    }
    if (fwrite(scaler->train_class_counts, sizeof(uint32_t), ROSE_NUM_CLASSES, f) != ROSE_NUM_CLASSES) {
        fclose(f);
        return ROSE_ERR_IO;
    }
    if (fclose(f) != 0) {
        return ROSE_ERR_IO;
    }
    return ROSE_OK;
}

int rose_scaler_load(FeatureScaler *scaler, const char *path) {
    uint8_t *raw = NULL;
    size_t size = 0;
    RoseStatus st;
    uint32_t dim;
    size_t expected;
    size_t off;
    uint32_t j;
    if (scaler == NULL || path == NULL) {
        return ROSE_ERR_INVALID_ARG;
    }
    st = rose_read_file(path, &raw, &size);
    if (st != ROSE_OK) {
        return (int)st;
    }
    if (size < ROSE_SCALER_HEADER_BYTES || memcmp(raw, "ROSESCAL", 8) != 0) {
        free(raw);
        return ROSE_ERR_BAD_FORMAT;
    }
    if (get_u32(raw + 8) != 2u) {
        free(raw);
        return ROSE_ERR_BAD_FORMAT;
    }
    dim = get_u32(raw + 12);
    if (dim == 0 || dim > ROSE_MAX_DIM) {
        free(raw);
        return ROSE_ERR_BAD_FORMAT;
    }
    expected = (size_t)ROSE_SCALER_HEADER_BYTES + (size_t)dim * sizeof(double) * 3u +
               (size_t)ROSE_NUM_CLASSES * sizeof(uint32_t);
    if (size != expected) {
        free(raw);
        return ROSE_ERR_BAD_FORMAT;
    }
    memset(scaler, 0, sizeof(*scaler));
    scaler->dim = dim;
    memcpy(&scaler->eps_std, raw + 16, sizeof(double));
    memcpy(&scaler->fisher_gamma, raw + 24, sizeof(double));
    scaler->enable_fisher = get_u32(raw + 32);
    scaler->l2_norm = get_u32(raw + 36);
    scaler->mean = (double *)malloc((size_t)dim * sizeof(double));
    scaler->inv_std = (double *)malloc((size_t)dim * sizeof(double));
    scaler->fisher_weight = (double *)malloc((size_t)dim * sizeof(double));
    if (scaler->mean == NULL || scaler->inv_std == NULL || scaler->fisher_weight == NULL) {
        rose_scaler_free(scaler);
        free(raw);
        return ROSE_ERR_OUT_OF_MEMORY;
    }
    off = ROSE_SCALER_HEADER_BYTES;
    memcpy(scaler->mean, raw + off, (size_t)dim * sizeof(double));
    off += (size_t)dim * sizeof(double);
    memcpy(scaler->inv_std, raw + off, (size_t)dim * sizeof(double));
    off += (size_t)dim * sizeof(double);
    memcpy(scaler->fisher_weight, raw + off, (size_t)dim * sizeof(double));
    off += (size_t)dim * sizeof(double);
    for (j = 0; j < ROSE_NUM_CLASSES; ++j) {
        scaler->train_class_counts[j] = get_u32(raw + off);
        off += sizeof(uint32_t);
    }
    free(raw);
    return ROSE_OK;
}
