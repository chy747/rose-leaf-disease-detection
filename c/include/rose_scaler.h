#ifndef ROSE_SCALER_H
#define ROSE_SCALER_H

#include <stdint.h>

#include "rose_types.h"

#ifdef __cplusplus
extern "C" {
#endif

#define ROSE_SCALER_HEADER_BYTES 40u

typedef struct {
    uint32_t dim;
    double eps_std;       /* default 1e-8 */
    double fisher_gamma;  /* default 0.25 */
    uint32_t enable_fisher;
    uint32_t l2_norm;     /* 1 */
    double *mean;         /* [dim] */
    double *inv_std;      /* [dim]; 0.0 = zero-variance guard -> z = 0.0 */
    double *fisher_weight;/* [dim] */
    uint32_t train_class_counts[ROSE_NUM_CLASSES];
} FeatureScaler;

double rose_l2_distance(const float *a, const float *b, uint16_t dim, OpsCounter *ops);

int rose_scaler_init(FeatureScaler *scaler, uint32_t dim);
void rose_scaler_free(FeatureScaler *scaler);

/* Fit strictly on TRAIN rows (TRAIN_ORIG + optionally TRAIN_AUG). */
int rose_scaler_fit(FeatureScaler *scaler,
                     const float *features,
                     const int8_t *labels,
                     const uint8_t *splits,
                     uint32_t n_samples,
                     uint16_t dim,
                     int include_aug,
                     int enable_fisher);

int rose_scaler_transform_one(const FeatureScaler *scaler, const float *in, float *out, OpsCounter *ops);
int rose_scaler_transform_many(const FeatureScaler *scaler, const float *in, float *out, uint32_t n_samples);

int rose_scaler_save(const FeatureScaler *scaler, const char *path);
int rose_scaler_load(FeatureScaler *scaler, const char *path);

#ifdef __cplusplus
}
#endif

#endif /* ROSE_SCALER_H */
