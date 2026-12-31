#ifndef ROSE_CM_CSV_H
#define ROSE_CM_CSV_H

#include <stdint.h>
#include <stdio.h>

#include "rose_types.h"

#ifdef __cplusplus
extern "C" {
#endif

/* Build a 5x5 confusion matrix from a per-image predictions CSV.
 *
 * The CSV must have a header row with columns sample_id, true_label (or
 * true_id) and pred_label (or pred_id); column order is free.  This matches
 * the `predict-batch --out-pred` output and the common `sample_id,true_id,
 * pred_id` layout.  Malformed rows (missing columns, non-numeric ids, label
 * outside 0..4, over-long lines) are skipped and counted in *out_bad.
 *
 * On ROSE_OK the caller owns *out_sample_ids / *out_true / *out_pred (valid
 * rows only) and must free them.  Returns ROSE_ERR_BAD_FORMAT when the header
 * is missing required columns or no valid row exists.
 */
int cm_from_pred_csv(const char *csv_path,
                     int cm[ROSE_NUM_CLASSES][ROSE_NUM_CLASSES],
                     uint32_t *out_valid,
                     uint32_t *out_bad,
                     uint32_t **out_sample_ids,
                     int8_t **out_true,
                     int8_t **out_pred);

/* Write misclassified rows (true_label != pred_label) as CSV.
 * Returns the number of rows written (>= 0) or a negative RoseStatus. */
int cm_write_misclassified_csv(const char *path,
                               const uint32_t *sample_ids,
                               const int8_t *true_labels,
                               const int8_t *pred_labels,
                               uint32_t n);

#ifdef __cplusplus
}
#endif

#endif /* ROSE_CM_CSV_H */
