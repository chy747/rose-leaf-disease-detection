#ifndef ROSE_TESTS_H
#define ROSE_TESTS_H

#include <stdio.h>

#ifdef __cplusplus
extern "C" {
#endif

int rose_run_test_ds(FILE *out);
int rose_run_test_ae(FILE *out, double e_dist, int trace_flag);

#ifdef __cplusplus
}
#endif

#endif /* ROSE_TESTS_H */
