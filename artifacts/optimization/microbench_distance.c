#define _POSIX_C_SOURCE 200809L
#include <stdio.h>
#include <stdlib.h>
#include <math.h>
#include <time.h>
static double dist_old(const float *a, const float *b, unsigned dim){
    double sum=0.0;
    for(unsigned j=0;j<dim;j++){double d=(double)a[j]-(double)b[j]; sum+=d*d;}
    return sqrt(sum);
}
static double dist_unroll4(const float *a, const float *b, unsigned dim){
    double s0=0.0,s1=0.0,s2=0.0,s3=0.0;
    unsigned j=0;
    for(; j+3<dim; j+=4){
        double d0=(double)a[j]-b[j]; double d1=(double)a[j+1]-b[j+1];
        double d2=(double)a[j+2]-b[j+2]; double d3=(double)a[j+3]-b[j+3];
        s0+=d0*d0; s1+=d1*d1; s2+=d2*d2; s3+=d3*d3;
    }
    double s=s0+s1+s2+s3;
    for(; j<dim; j++){double d=(double)a[j]-(double)b[j]; s+=d*d;}
    return sqrt(s);
}
static double now_ms(void){struct timespec ts;clock_gettime(CLOCK_MONOTONIC,&ts);return ts.tv_sec*1000.0+ts.tv_nsec/1e6;}
int main(void){
    const unsigned N=8585, D=256, R=50;
    float *X=malloc(sizeof(float)*N*D), *Q=malloc(sizeof(float)*R*D);
    unsigned s=12345;
    for(size_t i=0;i<(size_t)N*D;i++){s=s*1664525u+1013904223u; X[i]=(float)((s>>8)/16777216.0f);}
    for(size_t i=0;i<(size_t)R*D;i++){s=s*1664525u+1013904223u; Q[i]=(float)((s>>8)/16777216.0f);}
    double t0=now_ms(); double acc=0;
    for(unsigned r=0;r<R;r++) for(unsigned i=0;i<N;i++) acc+=dist_old(Q+(size_t)r*D, X+(size_t)i*D, D);
    double t1=now_ms();
    printf("old: %.3f ms acc=%g\n", t1-t0, acc);
    t0=now_ms(); acc=0;
    for(unsigned r=0;r<R;r++) for(unsigned i=0;i<N;i++) acc+=dist_unroll4(Q+(size_t)r*D, X+(size_t)i*D, D);
    t1=now_ms();
    printf("unroll4: %.3f ms acc=%g\n", t1-t0, acc);
    free(X); free(Q); return 0;
}
