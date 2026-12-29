#include "rose_graph.h"

#include <stdlib.h>
#include <string.h>

#include "rose_util.h"

int cg_build_from_cm(ConfusionGraph *g, int cm[ROSE_NUM_CLASSES][ROSE_NUM_CLASSES]) {
    int u;
    int v;
    if (g == NULL || cm == NULL) {
        return ROSE_ERR_INVALID_ARG;
    }
    memset(g, 0, sizeof(*g));
    for (u = 0; u < (int)ROSE_NUM_CLASSES; ++u) {
        g->vertex_correct[u] = cm[u][u];
        for (v = 0; v < (int)ROSE_NUM_CLASSES; ++v) {
            int w;
            GraphEdge *e;
            if (u == v) {
                continue;
            }
            w = cm[u][v];
            if (w <= 0) {
                continue;
            }
            e = (GraphEdge *)malloc(sizeof(GraphEdge));
            if (e == NULL) {
                cg_free(g);
                return ROSE_ERR_OUT_OF_MEMORY;
            }
            e->to = v;
            e->weight = w;
            e->next = g->adj[u];
            g->adj[u] = e;
            g->out_degree[u] += 1;
            g->in_degree[v] += 1;
            g->out_weight[u] += w;
            g->in_weight[v] += w;
            g->num_edges += 1;
            g->total_misclassified += w;
        }
    }
    return ROSE_OK;
}

void cg_free(ConfusionGraph *g) {
    int u;
    if (g == NULL) {
        return;
    }
    for (u = 0; u < (int)ROSE_NUM_CLASSES; ++u) {
        GraphEdge *e = g->adj[u];
        while (e != NULL) {
            GraphEdge *next = e->next;
            free(e);
            e = next;
        }
    }
    memset(g, 0, sizeof(*g));
}

int cg_verify_conservation(const ConfusionGraph *g, int total_samples) {
    int u;
    int diag_sum = 0;
    int out_w = 0;
    int in_w = 0;
    int edge_w = 0;
    if (g == NULL || total_samples < 0) {
        return 0;
    }
    for (u = 0; u < (int)ROSE_NUM_CLASSES; ++u) {
        const GraphEdge *e;
        diag_sum += g->vertex_correct[u];
        out_w += g->out_weight[u];
        in_w += g->in_weight[u];
        for (e = g->adj[u]; e != NULL; e = e->next) {
            edge_w += e->weight;
        }
    }
    if (out_w != g->total_misclassified || in_w != g->total_misclassified ||
        edge_w != g->total_misclassified) {
        return 0;
    }
    if (g->total_misclassified != total_samples - diag_sum) {
        return 0;
    }
    return 1;
}

int cg_bfs_reachability(const ConfusionGraph *g, int src, int hop[ROSE_NUM_CLASSES],
                         int parent[ROSE_NUM_CLASSES]) {
    int queue[ROSE_NUM_CLASSES];
    int head = 0;
    int tail = 0;
    int i;
    if (g == NULL || hop == NULL || parent == NULL) {
        return ROSE_ERR_INVALID_ARG;
    }
    if (src < 0 || src >= (int)ROSE_NUM_CLASSES) {
        return ROSE_ERR_INVALID_ARG;
    }
    for (i = 0; i < (int)ROSE_NUM_CLASSES; ++i) {
        hop[i] = -1;
        parent[i] = -1;
    }
    hop[src] = 0;
    queue[tail++] = src;
    while (head < tail) {
        int u = queue[head++];
        const GraphEdge *e;
        for (e = g->adj[u]; e != NULL; e = e->next) {
            int v = e->to;
            if (hop[v] == -1) {
                hop[v] = hop[u] + 1;
                parent[v] = u;
                queue[tail++] = v;
            }
        }
    }
    return ROSE_OK;
}

static void cg_dfs_rec(const ConfusionGraph *g, int u, int *visited, int *path, int depth, int weight,
                        CgPath *out, int max_out, int *count) {
    int neighbors[ROSE_NUM_CLASSES];
    int n = 0;
    int i, j;
    const GraphEdge *e;
    for (e = g->adj[u]; e != NULL; e = e->next) {
        if (!visited[e->to]) {
            neighbors[n++] = e->to;
        }
    }
    /* deterministic ascending neighbor order */
    for (i = 1; i < n; ++i) {
        int key = neighbors[i];
        j = i - 1;
        while (j >= 0 && neighbors[j] > key) {
            neighbors[j + 1] = neighbors[j];
            --j;
        }
        neighbors[j + 1] = key;
    }
    for (i = 0; i < n; ++i) {
        int v = neighbors[i];
        int w = 0;
        const GraphEdge *ee;
        for (ee = g->adj[u]; ee != NULL; ee = ee->next) {
            if (ee->to == v) {
                w = ee->weight;
                break;
            }
        }
        path[depth] = v;
        visited[v] = 1;
        if (*count < max_out) {
            CgPath *cp = &out[*count];
            int t;
            cp->len = depth + 1;
            for (t = 0; t < cp->len; ++t) {
                cp->path[t] = path[t];
            }
            cp->weight = weight + w;
            *count += 1;
        }
        cg_dfs_rec(g, v, visited, path, depth + 1, weight + w, out, max_out, count);
        visited[v] = 0;
    }
}

int cg_dfs_all_simple_paths(const ConfusionGraph *g, int src, CgPath *out, int max_out) {
    int visited[ROSE_NUM_CLASSES];
    int path[ROSE_NUM_CLASSES];
    int count = 0;
    int i;
    if (g == NULL || out == NULL || max_out <= 0) {
        return ROSE_ERR_INVALID_ARG;
    }
    if (src < 0 || src >= (int)ROSE_NUM_CLASSES) {
        return ROSE_ERR_INVALID_ARG;
    }
    for (i = 0; i < (int)ROSE_NUM_CLASSES; ++i) {
        visited[i] = 0;
    }
    visited[src] = 1;
    path[0] = src;
    cg_dfs_rec(g, src, visited, path, 1, 0, out, max_out, &count);
    return count;
}

int cg_top_edges(const ConfusionGraph *g, CgEdgeRecord *out, int max_out) {
    CgEdgeRecord all[64];
    int n = 0;
    int u;
    int i, j;
    if (g == NULL || out == NULL || max_out <= 0) {
        return ROSE_ERR_INVALID_ARG;
    }
    for (u = 0; u < (int)ROSE_NUM_CLASSES; ++u) {
        const GraphEdge *e;
        for (e = g->adj[u]; e != NULL; e = e->next) {
            if (n < 64) {
                all[n].from = u;
                all[n].to = e->to;
                all[n].weight = e->weight;
                ++n;
            }
        }
    }
    /* insertion sort: weight desc, from asc, to asc */
    for (i = 1; i < n; ++i) {
        CgEdgeRecord key = all[i];
        j = i - 1;
        while (j >= 0 && (all[j].weight < key.weight ||
                           (all[j].weight == key.weight &&
                            (all[j].from > key.from ||
                             (all[j].from == key.from && all[j].to > key.to))))) {
            all[j + 1] = all[j];
            --j;
        }
        all[j + 1] = key;
    }
    {
        int take = n < max_out ? n : max_out;
        for (i = 0; i < take; ++i) {
            out[i] = all[i];
        }
        return take;
    }
}

int cg_mutual_pairs(const ConfusionGraph *g, CgMutualPair *out, int max_out) {
    int u;
    int v;
    int count = 0;
    if (g == NULL || out == NULL || max_out <= 0) {
        return ROSE_ERR_INVALID_ARG;
    }
    for (u = 0; u < (int)ROSE_NUM_CLASSES; ++u) {
        for (v = u + 1; v < (int)ROSE_NUM_CLASSES; ++v) {
            int w_uv = 0;
            int w_vu = 0;
            const GraphEdge *e;
            for (e = g->adj[u]; e != NULL; e = e->next) {
                if (e->to == v) {
                    w_uv = e->weight;
                    break;
                }
            }
            for (e = g->adj[v]; e != NULL; e = e->next) {
                if (e->to == u) {
                    w_vu = e->weight;
                    break;
                }
            }
            if (w_uv > 0 && w_vu > 0 && count < max_out) {
                out[count].u = u;
                out[count].v = v;
                out[count].weight_uv = w_uv;
                out[count].weight_vu = w_vu;
                ++count;
            }
        }
    }
    return count;
}

int cg_dump_json(const ConfusionGraph *g, FILE *out, int total_samples) {
    int u;
    int v;
    int i;
    int first;
    if (g == NULL || out == NULL) {
        return ROSE_ERR_INVALID_ARG;
    }
    fprintf(out,
            "{\"num_vertices\":%u,\"num_edges\":%d,\"total_misclassified\":%d,\"total_samples\":%d,"
            "\"conservation_ok\":%s,\"vertices\":[",
            ROSE_NUM_CLASSES, g->num_edges, g->total_misclassified, total_samples,
            cg_verify_conservation(g, total_samples) ? "true" : "false");
    for (u = 0; u < (int)ROSE_NUM_CLASSES; ++u) {
        if (u > 0) {
            fputc(',', out);
        }
        fprintf(out, "{\"id\":%d,\"en\":", u);
        rose_json_write_string(out, label_en(u));
        fputs(",\"zh\":", out);
        rose_json_write_string(out, label_cn(u));
        fprintf(out,
                ",\"correct\":%d,\"out_degree\":%d,\"in_degree\":%d,\"out_weight\":%d,\"in_weight\":%d}",
                g->vertex_correct[u], g->out_degree[u], g->in_degree[u], g->out_weight[u], g->in_weight[u]);
    }
    fputs("],\"edges\":[", out);
    first = 1;
    for (u = 0; u < (int)ROSE_NUM_CLASSES; ++u) {
        const GraphEdge *e;
        for (e = g->adj[u]; e != NULL; e = e->next) {
            if (!first) {
                fputc(',', out);
            }
            first = 0;
            fprintf(out, "{\"from\":%d,\"to\":%d,\"weight\":%d,\"from_en\":", u, e->to, e->weight);
            rose_json_write_string(out, label_en(u));
            fputs(",\"from_zh\":", out);
            rose_json_write_string(out, label_cn(u));
            fputs(",\"to_en\":", out);
            rose_json_write_string(out, label_en(e->to));
            fputs(",\"to_zh\":", out);
            rose_json_write_string(out, label_cn(e->to));
            fputc('}', out);
        }
    }
    fputs("],\"adjacency\":[", out);
    for (u = 0; u < (int)ROSE_NUM_CLASSES; ++u) {
        const GraphEdge *e;
        if (u > 0) {
            fputc(',', out);
        }
        fputc('[', out);
        first = 1;
        for (e = g->adj[u]; e != NULL; e = e->next) {
            if (!first) {
                fputc(',', out);
            }
            first = 0;
            fprintf(out, "{\"to\":%d,\"weight\":%d}", e->to, e->weight);
        }
        fputc(']', out);
    }
    fputs("],\"bfs\":[", out);
    for (u = 0; u < (int)ROSE_NUM_CLASSES; ++u) {
        int hop[ROSE_NUM_CLASSES];
        int parent[ROSE_NUM_CLASSES];
        int t;
        (void)cg_bfs_reachability(g, u, hop, parent);
        if (u > 0) {
            fputc(',', out);
        }
        fprintf(out, "{\"source\":%d,\"hop\":[", u);
        for (t = 0; t < (int)ROSE_NUM_CLASSES; ++t) {
            fprintf(out, "%s%d", t == 0 ? "" : ",", hop[t]);
        }
        fputs("],\"parent\":[", out);
        for (t = 0; t < (int)ROSE_NUM_CLASSES; ++t) {
            fprintf(out, "%s%d", t == 0 ? "" : ",", parent[t]);
        }
        fputc(']', out);
        fputs(",\"paths\":[", out);
        first = 1;
        for (t = 0; t < (int)ROSE_NUM_CLASSES; ++t) {
            if (hop[t] >= 1) {
                int chain[ROSE_NUM_CLASSES];
                int clen = 0;
                int cur = t;
                int s;
                while (cur != -1 && clen < (int)ROSE_NUM_CLASSES) {
                    chain[clen++] = cur;
                    cur = parent[cur];
                }
                if (!first) {
                    fputc(',', out);
                }
                first = 0;
                fputc('[', out);
                for (s = clen - 1; s >= 0; --s) {
                    fprintf(out, "%s%d", s == clen - 1 ? "" : ",", chain[s]);
                }
                fputc(']', out);
            }
        }
        fputs("]}", out);
    }
    fputs("],\"simple_paths\":[", out);
    {
        CgPath paths[256];
        CgPath tmp[256];
        int np = 0;
        int p;
        int t;
        for (u = 0; u < (int)ROSE_NUM_CLASSES; ++u) {
            int cnt = cg_dfs_all_simple_paths(g, u, tmp, 256);
            if (cnt < 0) {
                cnt = 0;
            }
            for (p = 0; p < cnt && np < 256; ++p) {
                paths[np++] = tmp[p];
            }
        }
        first = 1;
        for (p = 0; p < np; ++p) {
            if (!first) {
                fputc(',', out);
            }
            first = 0;
            fprintf(out, "{\"start\":%d,\"path\":[", paths[p].path[0]);
            for (t = 0; t < paths[p].len; ++t) {
                fprintf(out, "%s%d", t == 0 ? "" : ",", paths[p].path[t]);
            }
            fprintf(out, "],\"len\":%d,\"weight\":%d}", paths[p].len, paths[p].weight);
        }
    }
    fputs("],\"top_edges\":[", out);
    {
        CgEdgeRecord top[20];
        int nt = cg_top_edges(g, top, 20);
        for (i = 0; i < nt; ++i) {
            if (i > 0) {
                fputc(',', out);
            }
            fprintf(out, "{\"from\":%d,\"to\":%d,\"weight\":%d,\"from_en\":", top[i].from, top[i].to,
                    top[i].weight);
            rose_json_write_string(out, label_en(top[i].from));
            fputs(",\"from_zh\":", out);
            rose_json_write_string(out, label_cn(top[i].from));
            fputs(",\"to_en\":", out);
            rose_json_write_string(out, label_en(top[i].to));
            fputs(",\"to_zh\":", out);
            rose_json_write_string(out, label_cn(top[i].to));
            fputc('}', out);
        }
    }
    fputs("],\"mutual_pairs\":[", out);
    {
        CgMutualPair pairs[16];
        int nmp = cg_mutual_pairs(g, pairs, 16);
        for (i = 0; i < nmp; ++i) {
            if (i > 0) {
                fputc(',', out);
            }
            fprintf(out,
                    "{\"u\":%d,\"v\":%d,\"weight_uv\":%d,\"weight_vu\":%d,\"total_weight\":%d,\"u_zh\":",
                    pairs[i].u, pairs[i].v, pairs[i].weight_uv, pairs[i].weight_vu,
                    pairs[i].weight_uv + pairs[i].weight_vu);
            rose_json_write_string(out, label_cn(pairs[i].u));
            fputs(",\"v_zh\":", out);
            rose_json_write_string(out, label_cn(pairs[i].v));
            fputc('}', out);
        }
    }
    fputs("]}", out);
    (void)v;
    return ROSE_OK;
}
