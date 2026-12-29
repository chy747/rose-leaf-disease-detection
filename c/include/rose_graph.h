#ifndef ROSE_GRAPH_H
#define ROSE_GRAPH_H

#include <stdio.h>

#include "rose_types.h"

#ifdef __cplusplus
extern "C" {
#endif

typedef struct GraphEdge {
    int to;
    int weight;
    struct GraphEdge *next;
} GraphEdge;

typedef struct {
    GraphEdge *adj[ROSE_NUM_CLASSES];
    int vertex_correct[ROSE_NUM_CLASSES];
    int out_degree[ROSE_NUM_CLASSES];
    int in_degree[ROSE_NUM_CLASSES];
    int out_weight[ROSE_NUM_CLASSES];
    int in_weight[ROSE_NUM_CLASSES];
    int num_edges;           /* E <= 20 */
    int total_misclassified; /* sum of all off-diagonal edge weights */
} ConfusionGraph;

typedef struct {
    int path[ROSE_NUM_CLASSES];
    int len;    /* number of vertices; edges = len - 1 */
    int weight; /* sum of edge weights along the path */
} CgPath;

typedef struct {
    int from;
    int to;
    int weight;
} CgEdgeRecord;

typedef struct {
    int u;
    int v;
    int weight_uv;
    int weight_vu;
} CgMutualPair;

int cg_build_from_cm(ConfusionGraph *g, int cm[ROSE_NUM_CLASSES][ROSE_NUM_CLASSES]);
void cg_free(ConfusionGraph *g);
int cg_verify_conservation(const ConfusionGraph *g, int total_samples);
int cg_bfs_reachability(const ConfusionGraph *g, int src, int hop[ROSE_NUM_CLASSES],
                         int parent[ROSE_NUM_CLASSES]);
int cg_dfs_all_simple_paths(const ConfusionGraph *g, int src, CgPath *out, int max_out);
int cg_top_edges(const ConfusionGraph *g, CgEdgeRecord *out, int max_out);
int cg_mutual_pairs(const ConfusionGraph *g, CgMutualPair *out, int max_out);
int cg_dump_json(const ConfusionGraph *g, FILE *out, int total_samples);

#ifdef __cplusplus
}
#endif

#endif /* ROSE_GRAPH_H */
