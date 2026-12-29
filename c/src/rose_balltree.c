#include "rose_balltree.h"

#include <math.h>
#include <stdlib.h>
#include <string.h>

#include "rose_scaler.h"
#include "rose_util.h"

/* ------------------------------------------------------------------------- */
/* Lifecycle                                                                 */
/* ------------------------------------------------------------------------- */
void bt_init(MetricBallTree *tree) {
    if (tree == NULL) {
        return;
    }
    memset(tree, 0, sizeof(*tree));
    tree->leaf_size = ROSE_DEFAULT_LEAF_SIZE;
}

void bt_free(MetricBallTree *tree) {
    if (tree == NULL) {
        return;
    }
    free(tree->nodes);
    free(tree->centers_pool);
    free(tree->perm);
    free(tree->sample_ids);
    free(tree->labels);
    free(tree->reordered_feats);
    free(tree->point_radii);
    memset(tree, 0, sizeof(*tree));
}

/* ------------------------------------------------------------------------- */
/* Capacity helpers                                                          */
/* ------------------------------------------------------------------------- */
static int bt_reserve_nodes(MetricBallTree *tree, uint32_t needed) {
    uint32_t new_cap;
    BallNode *new_nodes;
    double *new_centers;
    if (needed <= tree->node_capacity) {
        return ROSE_OK;
    }
    new_cap = tree->node_capacity == 0 ? 32u : tree->node_capacity;
    while (new_cap < needed) {
        if (new_cap > 0x7fffffffu) {
            return ROSE_ERR_OUT_OF_MEMORY;
        }
        new_cap *= 2u;
    }
    new_nodes = (BallNode *)calloc(new_cap, sizeof(BallNode));
    new_centers = (double *)calloc((size_t)new_cap * (size_t)tree->dim, sizeof(double));
    if (new_nodes == NULL || new_centers == NULL) {
        free(new_nodes);
        free(new_centers);
        return ROSE_ERR_OUT_OF_MEMORY;
    }
    if (tree->nodes != NULL) {
        memcpy(new_nodes, tree->nodes, (size_t)tree->node_count * sizeof(BallNode));
    }
    if (tree->centers_pool != NULL) {
        memcpy(new_centers, tree->centers_pool,
               (size_t)tree->node_count * (size_t)tree->dim * sizeof(double));
    }
    free(tree->nodes);
    free(tree->centers_pool);
    tree->nodes = new_nodes;
    tree->centers_pool = new_centers;
    tree->node_capacity = new_cap;
    return ROSE_OK;
}

static int bt_reserve_samples(MetricBallTree *tree, uint32_t needed) {
    uint32_t new_cap;
    uint32_t *new_perm;
    uint32_t *new_ids;
    uint8_t *new_labels;
    float *new_feats;
    double *new_radii;
    if (needed <= tree->sample_capacity) {
        return ROSE_OK;
    }
    new_cap = tree->sample_capacity == 0 ? 16u : tree->sample_capacity;
    while (new_cap < needed) {
        if (new_cap > 0x7fffffffu) {
            return ROSE_ERR_OUT_OF_MEMORY;
        }
        new_cap *= 2u;
    }
    new_perm = (uint32_t *)calloc(new_cap, sizeof(uint32_t));
    new_ids = (uint32_t *)calloc(new_cap, sizeof(uint32_t));
    new_labels = (uint8_t *)calloc(new_cap, sizeof(uint8_t));
    new_feats = (float *)calloc((size_t)new_cap * (size_t)tree->dim, sizeof(float));
    new_radii = (double *)calloc(new_cap, sizeof(double));
    if (new_perm == NULL || new_ids == NULL || new_labels == NULL || new_feats == NULL || new_radii == NULL) {
        free(new_perm);
        free(new_ids);
        free(new_labels);
        free(new_feats);
        free(new_radii);
        return ROSE_ERR_OUT_OF_MEMORY;
    }
    if (tree->n_samples > 0) {
        memcpy(new_perm, tree->perm, (size_t)tree->n_samples * sizeof(uint32_t));
        memcpy(new_ids, tree->sample_ids, (size_t)tree->n_samples * sizeof(uint32_t));
        memcpy(new_labels, tree->labels, (size_t)tree->n_samples * sizeof(uint8_t));
        memcpy(new_feats, tree->reordered_feats,
               (size_t)tree->n_samples * (size_t)tree->dim * sizeof(float));
        memcpy(new_radii, tree->point_radii, (size_t)tree->n_samples * sizeof(double));
    }
    free(tree->perm);
    free(tree->sample_ids);
    free(tree->labels);
    free(tree->reordered_feats);
    free(tree->point_radii);
    tree->perm = new_perm;
    tree->sample_ids = new_ids;
    tree->labels = new_labels;
    tree->reordered_feats = new_feats;
    tree->point_radii = new_radii;
    tree->sample_capacity = new_cap;
    return ROSE_OK;
}

/* ------------------------------------------------------------------------- */
/* Distance to center helper: converts the float32-exact double center to   */
/* float and calls the single unified kernel rose_l2_distance.               */
/* ------------------------------------------------------------------------- */
static double dist_to_center(const float *point, const double *center, uint16_t dim, float *scratch,
                              OpsCounter *ops) {
    uint16_t j;
    for (j = 0; j < dim; ++j) {
        scratch[j] = (float)center[j];
    }
    return rose_l2_distance(point, scratch, dim, ops);
}

/* ------------------------------------------------------------------------- */
/* Build                                                                      */
/* ------------------------------------------------------------------------- */
static int bt_build_node(MetricBallTree *tree, uint32_t node_id, uint32_t start, uint32_t count, uint16_t depth,
                          float *scratch, const float *feats) {
    uint16_t dim = tree->dim;
    uint32_t j;
    uint32_t p;
    double *center;
    double r_max = 0.0;
    double r_min = 0.0;
    uint32_t farthest_idx = start;
    double farthest_dist = -1.0;
    int st;

    if (node_id >= tree->node_capacity) {
        return ROSE_ERR_INVARIANT;
    }
    center = tree->centers_pool + (size_t)node_id * (size_t)dim;

    /* Centroid rounded through float32 so build and query see identical center bits. */
    for (j = 0; j < dim; ++j) {
        double sum = 0.0;
        for (p = start; p < start + count; ++p) {
            sum += (double)feats[(size_t)tree->perm[p] * dim + j];
        }
        {
            float cf = (float)(sum / (double)count);
            center[j] = (double)cf;
        }
    }

    /* Outer / inner radii and farthest point from centroid. */
    for (p = start; p < start + count; ++p) {
        double d = dist_to_center(feats + (size_t)tree->perm[p] * dim, center, dim, scratch, NULL);
        if (p == start || d < r_min) {
            r_min = d;
        }
        if (d > r_max) {
            r_max = d;
        }
        if (d > farthest_dist + 1e-15 ||
            (fabs(d - farthest_dist) <= 1e-15 && tree->sample_ids[p] < tree->sample_ids[farthest_idx])) {
            farthest_dist = d;
            farthest_idx = p;
        }
    }

    tree->nodes[node_id].node_id = node_id;
    tree->nodes[node_id].center_offset = node_id * (uint32_t)dim;
    tree->nodes[node_id].start_idx = start;
    tree->nodes[node_id].count = count;
    tree->nodes[node_id].radius_max = r_max;
    tree->nodes[node_id].radius_min = r_min;
    tree->nodes[node_id].depth = depth;

    if (count <= tree->leaf_size || r_max <= ROSE_DIST_EPS) {
        tree->nodes[node_id].is_leaf = 1u;
        tree->nodes[node_id].left_child = -1;
        tree->nodes[node_id].right_child = -1;
        for (p = start; p < start + count; ++p) {
            tree->point_radii[p] =
                dist_to_center(feats + (size_t)tree->perm[p] * dim, center, dim, scratch, NULL);
        }
        return ROSE_OK;
    }

    /* p1 = farthest from centroid (already found); p2 = farthest from p1. */
    {
        uint32_t p1 = farthest_idx;
        uint32_t p2 = start;
        double best_d = -1.0;
        const float *v1 = feats + (size_t)tree->perm[p1] * dim;
        for (p = start; p < start + count; ++p) {
            double d = rose_l2_distance(v1, feats + (size_t)tree->perm[p] * dim, dim, NULL);
            if (d > best_d + 1e-15 ||
                (fabs(d - best_d) <= 1e-15 && tree->sample_ids[p] < tree->sample_ids[p2])) {
                best_d = d;
                p2 = p;
            }
        }
        /* Two-pointer in-place partition: d(x,p1) <= d(x,p2) -> left side. */
        {
            uint32_t i = start;
            uint32_t j2 = start + count;
            const float *v2 = feats + (size_t)tree->perm[p2] * dim;
            while (i < j2) {
                const float *vi = feats + (size_t)tree->perm[i] * dim;
                double d1 = rose_l2_distance(vi, v1, dim, NULL);
                double d2 = rose_l2_distance(vi, v2, dim, NULL);
                if (d1 <= d2) {
                    ++i;
                } else {
                    uint32_t tmp_idx;
                    uint32_t tmp_sid;
                    uint8_t tmp_lb;
                    --j2;
                    tmp_idx = tree->perm[i];
                    tree->perm[i] = tree->perm[j2];
                    tree->perm[j2] = tmp_idx;
                    tmp_sid = tree->sample_ids[i];
                    tree->sample_ids[i] = tree->sample_ids[j2];
                    tree->sample_ids[j2] = tmp_sid;
                    tmp_lb = tree->labels[i];
                    tree->labels[i] = tree->labels[j2];
                    tree->labels[j2] = tmp_lb;
                }
            }
            {
                uint32_t left_count = i - start;
                uint32_t right_count = count - left_count;
                uint32_t left_id;
                uint32_t right_id;
                if (left_count == 0u || right_count == 0u) {
                    /* Degenerate numerical case: keep as leaf. */
                    tree->nodes[node_id].is_leaf = 1u;
                    tree->nodes[node_id].left_child = -1;
                    tree->nodes[node_id].right_child = -1;
                    for (p = start; p < start + count; ++p) {
                        tree->point_radii[p] =
                            dist_to_center(feats + (size_t)tree->perm[p] * dim, center, dim, scratch, NULL);
                    }
                    return ROSE_OK;
                }
                if (tree->node_count + 2u > tree->node_capacity) {
                    st = bt_reserve_nodes(tree, tree->node_count + 2u);
                    if (st != ROSE_OK) {
                        return st;
                    }
                }
                left_id = tree->node_count++;
                right_id = tree->node_count++;
                tree->nodes[node_id].left_child = (int32_t)left_id;
                tree->nodes[node_id].right_child = (int32_t)right_id;
                tree->nodes[node_id].is_leaf = 0u;
                st = bt_build_node(tree, left_id, start, left_count, (uint16_t)(depth + 1u), scratch, feats);
                if (st != ROSE_OK) {
                    return st;
                }
                st = bt_build_node(tree, right_id, start + left_count, right_count, (uint16_t)(depth + 1u), scratch,
                                    feats);
                if (st != ROSE_OK) {
                    return st;
                }
            }
        }
    }
    return ROSE_OK;
}

int bt_build(MetricBallTree *tree, const float *feats, const uint32_t *sample_ids, const uint8_t *labels,
              uint32_t n_samples, uint16_t dim, uint32_t leaf_size) {
    uint32_t i;
    float *scratch = NULL;
    int st;

    if (tree == NULL || feats == NULL || sample_ids == NULL || labels == NULL) {
        return ROSE_ERR_INVALID_ARG;
    }
    if (n_samples == 0) {
        return ROSE_ERR_EMPTY_INDEX;
    }
    if (dim == 0 || dim > ROSE_MAX_DIM) {
        return ROSE_ERR_INVALID_ARG;
    }
    if (leaf_size == 0) {
        leaf_size = ROSE_DEFAULT_LEAF_SIZE;
    }
    bt_init(tree);
    tree->dim = dim;
    tree->leaf_size = leaf_size;

    st = bt_reserve_samples(tree, n_samples);
    if (st != ROSE_OK) {
        bt_free(tree);
        return st;
    }
    tree->n_samples = n_samples;
    {
        uint32_t est_nodes = (n_samples / leaf_size + 1u) * 2u + 4u;
        st = bt_reserve_nodes(tree, est_nodes);
        if (st != ROSE_OK) {
            bt_free(tree);
            return st;
        }
    }
    for (i = 0; i < n_samples; ++i) {
        tree->perm[i] = i;
        tree->sample_ids[i] = sample_ids[i];
        tree->labels[i] = labels[i];
    }
    scratch = (float *)malloc((size_t)dim * sizeof(float));
    if (scratch == NULL) {
        bt_free(tree);
        return ROSE_ERR_OUT_OF_MEMORY;
    }
    tree->node_count = 1u;
    st = bt_build_node(tree, 0u, 0u, n_samples, 0u, scratch, feats);
    free(scratch);
    if (st != ROSE_OK) {
        bt_free(tree);
        return st;
    }
    /* Leaf-contiguous reordered feature cache (buffer already allocated by bt_reserve_samples). */
    for (i = 0; i < n_samples; ++i) {
        memcpy(tree->reordered_feats + (size_t)i * dim,
               feats + (size_t)tree->perm[i] * dim,
               (size_t)dim * sizeof(float));
    }
    return ROSE_OK;
}

/* ------------------------------------------------------------------------- */
/* Dynamic insert + leaf split                                               */
/* ------------------------------------------------------------------------- */
static void bt_compute_leaf_geometry(MetricBallTree *tree, uint32_t node_id, float *scratch) {
    BallNode *node = &tree->nodes[node_id];
    uint16_t dim = tree->dim;
    double *center = tree->centers_pool + (size_t)node_id * (size_t)dim;
    uint32_t p;
    uint32_t j;
    double r_max = 0.0;
    double r_min = 0.0;

    for (j = 0; j < dim; ++j) {
        double sum = 0.0;
        for (p = node->start_idx; p < node->start_idx + node->count; ++p) {
            sum += (double)tree->reordered_feats[(size_t)p * dim + j];
        }
        {
            float cf = (float)(sum / (double)node->count);
            center[j] = (double)cf;
        }
    }
    for (p = node->start_idx; p < node->start_idx + node->count; ++p) {
        double d = dist_to_center(tree->reordered_feats + (size_t)p * dim, center, dim, scratch, NULL);
        tree->point_radii[p] = d;
        if (p == node->start_idx || d < r_min) {
            r_min = d;
        }
        if (d > r_max) {
            r_max = d;
        }
    }
    node->radius_min = r_min;
    node->radius_max = r_max;
    node->center_offset = node_id * (uint32_t)dim;
}

int bt_split_leaf(MetricBallTree *tree, uint32_t leaf_node_id) {
    BallNode *leaf;
    uint16_t dim;
    float *scratch = NULL;
    uint32_t start;
    uint32_t count;
    uint32_t p;
    uint32_t p1;
    uint32_t p2;
    double best_d = -1.0;
    const float *v1;
    const float *v2;
    uint32_t i;
    uint32_t j2;
    uint32_t left_count;
    uint32_t right_count;
    uint32_t left_id;
    uint32_t right_id;
    int st;

    if (tree == NULL || tree->nodes == NULL || leaf_node_id >= tree->node_count) {
        return ROSE_ERR_INVALID_ARG;
    }
    leaf = &tree->nodes[leaf_node_id];
    if (!leaf->is_leaf || leaf->count <= tree->leaf_size || leaf->radius_max <= ROSE_DIST_EPS) {
        return ROSE_OK;
    }
    dim = tree->dim;
    start = leaf->start_idx;
    count = leaf->count;
    scratch = (float *)malloc((size_t)dim * sizeof(float));
    if (scratch == NULL) {
        return ROSE_ERR_OUT_OF_MEMORY;
    }
    st = bt_reserve_nodes(tree, tree->node_count + 2u);
    if (st != ROSE_OK) {
        free(scratch);
        return st;
    }
    leaf = &tree->nodes[leaf_node_id]; /* may have moved */
    {
        double *center = tree->centers_pool + (size_t)leaf_node_id * (size_t)dim;
        p1 = start;
        for (p = start; p < start + count; ++p) {
            double d = dist_to_center(tree->reordered_feats + (size_t)p * dim, center, dim, scratch, NULL);
            if (d > best_d + 1e-15 ||
                (fabs(d - best_d) <= 1e-15 && tree->sample_ids[p] < tree->sample_ids[p1])) {
                best_d = d;
                p1 = p;
            }
        }
    }
    v1 = tree->reordered_feats + (size_t)p1 * dim;
    p2 = start;
    best_d = -1.0;
    for (p = start; p < start + count; ++p) {
        double d = rose_l2_distance(v1, tree->reordered_feats + (size_t)p * dim, dim, NULL);
        if (d > best_d + 1e-15 ||
            (fabs(d - best_d) <= 1e-15 && tree->sample_ids[p] < tree->sample_ids[p2])) {
            best_d = d;
            p2 = p;
        }
    }
    v2 = tree->reordered_feats + (size_t)p2 * dim;
    i = start;
    j2 = start + count;
    while (i < j2) {
        float *vi = tree->reordered_feats + (size_t)i * dim;
        double d1 = rose_l2_distance(vi, v1, dim, NULL);
        double d2 = rose_l2_distance(vi, v2, dim, NULL);
        if (d1 <= d2) {
            ++i;
        } else {
            uint32_t k;
            uint32_t tmp_idx;
            uint32_t tmp_sid;
            uint8_t tmp_lb;
            double tmp_r;
            --j2;
            /* swap rows i and j2 */
            for (k = 0; k < dim; ++k) {
                float tf = tree->reordered_feats[(size_t)i * dim + k];
                tree->reordered_feats[(size_t)i * dim + k] = tree->reordered_feats[(size_t)j2 * dim + k];
                tree->reordered_feats[(size_t)j2 * dim + k] = tf;
            }
            tmp_idx = tree->perm[i];
            tree->perm[i] = tree->perm[j2];
            tree->perm[j2] = tmp_idx;
            tmp_sid = tree->sample_ids[i];
            tree->sample_ids[i] = tree->sample_ids[j2];
            tree->sample_ids[j2] = tmp_sid;
            tmp_lb = tree->labels[i];
            tree->labels[i] = tree->labels[j2];
            tree->labels[j2] = tmp_lb;
            tmp_r = tree->point_radii[i];
            tree->point_radii[i] = tree->point_radii[j2];
            tree->point_radii[j2] = tmp_r;
        }
    }
    free(scratch);
    left_count = i - start;
    right_count = count - left_count;
    if (left_count == 0u || right_count == 0u) {
        return ROSE_OK;
    }
    left_id = tree->node_count++;
    right_id = tree->node_count++;
    memset(&tree->nodes[left_id], 0, sizeof(BallNode));
    memset(&tree->nodes[right_id], 0, sizeof(BallNode));
    tree->nodes[left_id].node_id = left_id;
    tree->nodes[left_id].left_child = -1;
    tree->nodes[left_id].right_child = -1;
    tree->nodes[left_id].is_leaf = 1u;
    tree->nodes[left_id].start_idx = start;
    tree->nodes[left_id].count = left_count;
    tree->nodes[left_id].depth = (uint16_t)(tree->nodes[leaf_node_id].depth + 1u);

    tree->nodes[right_id].node_id = right_id;
    tree->nodes[right_id].left_child = -1;
    tree->nodes[right_id].right_child = -1;
    tree->nodes[right_id].is_leaf = 1u;
    tree->nodes[right_id].start_idx = start + left_count;
    tree->nodes[right_id].count = right_count;
    tree->nodes[right_id].depth = (uint16_t)(tree->nodes[leaf_node_id].depth + 1u);

    tree->nodes[leaf_node_id].is_leaf = 0u;
    tree->nodes[leaf_node_id].left_child = (int32_t)left_id;
    tree->nodes[leaf_node_id].right_child = (int32_t)right_id;

    {
        float *scratch2 = (float *)malloc((size_t)dim * sizeof(float));
        if (scratch2 == NULL) {
            return ROSE_ERR_OUT_OF_MEMORY;
        }
        bt_compute_leaf_geometry(tree, left_id, scratch2);
        bt_compute_leaf_geometry(tree, right_id, scratch2);
        free(scratch2);
    }
    return ROSE_OK;
}

int bt_insert(MetricBallTree *tree, const float *feat, uint32_t sample_id, uint8_t label) {
    uint32_t *path = NULL;
    uint32_t depth = 0;
    uint32_t cur;
    uint32_t leaf_id;
    uint32_t leaf_old_count;
    uint32_t pos;
    uint32_t i;
    float *scratch = NULL;
    int st;
    uint16_t dim;

    if (tree == NULL || feat == NULL || tree->nodes == NULL || tree->n_samples == 0) {
        return ROSE_ERR_INVALID_ARG;
    }
    dim = tree->dim;
    st = bt_reserve_samples(tree, tree->n_samples + 1u);
    if (st != ROSE_OK) {
        return st;
    }
    path = (uint32_t *)malloc((size_t)tree->node_count * sizeof(uint32_t));
    scratch = (float *)malloc((size_t)dim * sizeof(float));
    if (path == NULL || scratch == NULL) {
        free(path);
        free(scratch);
        return ROSE_ERR_OUT_OF_MEMORY;
    }
    cur = 0u;
    for (;;) {
        BallNode *node = &tree->nodes[cur];
        if (depth >= tree->node_count) {
            free(path);
            free(scratch);
            return ROSE_ERR_INVARIANT;
        }
        path[depth++] = cur;
        if (node->is_leaf) {
            break;
        }
        {
            uint32_t lc = (uint32_t)node->left_child;
            uint32_t rc = (uint32_t)node->right_child;
            double dl = dist_to_center(feat, tree->centers_pool + (size_t)lc * dim, dim, scratch, NULL);
            double dr = dist_to_center(feat, tree->centers_pool + (size_t)rc * dim, dim, scratch, NULL);
            cur = (dl <= dr) ? lc : rc;
        }
    }
    leaf_id = cur;
    leaf_old_count = tree->nodes[leaf_id].count;
    pos = tree->nodes[leaf_id].start_idx + leaf_old_count;

    /* Update radii / counts along root->leaf path; centers stay unchanged. */
    for (i = 0; i < depth; ++i) {
        BallNode *node = &tree->nodes[path[i]];
        const double *center = tree->centers_pool + (size_t)path[i] * dim;
        double d = dist_to_center(feat, center, dim, scratch, NULL);
        if (d > node->radius_max) {
            node->radius_max = d;
        }
        if (d < node->radius_min) {
            node->radius_min = d;
        }
        node->count += 1u;
    }

    /* Shift contiguous arrays right from pos by one. */
    if (tree->n_samples > pos) {
        uint32_t tail = tree->n_samples - pos;
        memmove(tree->perm + pos + 1u, tree->perm + pos, (size_t)tail * sizeof(uint32_t));
        memmove(tree->sample_ids + pos + 1u, tree->sample_ids + pos, (size_t)tail * sizeof(uint32_t));
        memmove(tree->labels + pos + 1u, tree->labels + pos, (size_t)tail * sizeof(uint8_t));
        memmove(tree->point_radii + pos + 1u, tree->point_radii + pos, (size_t)tail * sizeof(double));
        memmove(tree->reordered_feats + (size_t)(pos + 1u) * dim,
                tree->reordered_feats + (size_t)pos * dim,
                (size_t)tail * (size_t)dim * sizeof(float));
    }
    tree->perm[pos] = tree->n_samples; /* virtual row id for inserted sample */
    tree->sample_ids[pos] = sample_id;
    tree->labels[pos] = label;
    memcpy(tree->reordered_feats + (size_t)pos * dim, feat, (size_t)dim * sizeof(float));
    tree->point_radii[pos] =
        dist_to_center(feat, tree->centers_pool + (size_t)leaf_id * dim, dim, scratch, NULL);
    tree->n_samples += 1u;

    /* All nodes starting at or after the insertion position shift right by one. */
    for (i = 0; i < tree->node_count; ++i) {
        if (tree->nodes[i].start_idx >= pos) {
            tree->nodes[i].start_idx += 1u;
        }
    }

    /* Fix leaf's own count already includes the new point; split if over capacity. */
    if (tree->nodes[leaf_id].count > tree->leaf_size && tree->nodes[leaf_id].radius_max > ROSE_DIST_EPS) {
        st = bt_split_leaf(tree, leaf_id);
        if (st != ROSE_OK) {
            free(path);
            free(scratch);
            return st;
        }
    }
    free(path);
    free(scratch);
    return ROSE_OK;
}

/* ------------------------------------------------------------------------- */
/* KNN search                                                                 */
/* ------------------------------------------------------------------------- */
static void bt_search_node(const MetricBallTree *tree, uint32_t node_id, const float *query, double center_dist,
                            TopKMaxHeap *heap, OpsCounter *ops, float *scratch, BtTrace *trace) {
    const BallNode *node = &tree->nodes[node_id];
    uint16_t dim = tree->dim;
    double lb = 0.0;
    double tau;
    int heap_full = (heap->size >= heap->capacity);

    if (ops != NULL) {
        ops->nodes_visited += 1u;
    }
    if (heap_full) {
        double a = center_dist - node->radius_max;
        double b = node->radius_min - center_dist;
        lb = 0.0;
        if (a > lb) {
            lb = a;
        }
        if (b > lb) {
            lb = b;
        }
        tau = heap_top_dist(heap);
        if (lb > tau + ROSE_DIST_EPS) {
            if (ops != NULL) {
                ops->nodes_pruned += 1u;
            }
            if (trace != NULL && trace->on_node != NULL) {
                trace->on_node(trace->user, node_id, center_dist, lb, tau, "PRUNED_SUBTREE", 0u, node->count,
                                node->is_leaf);
            }
            return;
        }
    } else {
        tau = -1.0; /* heap not full: pruning disabled */
    }

    if (node->is_leaf) {
        uint32_t i;
        uint32_t ann = 0;
        for (i = node->start_idx; i < node->start_idx + node->count; ++i) {
            if (heap->size >= heap->capacity) {
                double rp = tree->point_radii[i];
                double gap = center_dist - rp;
                if (gap < 0.0) {
                    gap = -gap;
                }
                if (gap > heap_top_dist(heap) + ROSE_DIST_EPS) {
                    if (ops != NULL) {
                        ops->points_pruned_annular += 1u;
                    }
                    ++ann;
                    continue;
                }
            }
            {
                double d = rose_l2_distance(query, tree->reordered_feats + (size_t)i * dim, dim, ops);
                HeapItem item;
                item.sample_id = tree->sample_ids[i];
                item.row_idx = tree->perm[i];
                item.label = tree->labels[i];
                item.dist = d;
                (void)heap_offer(heap, &item, ops);
            }
        }
        if (trace != NULL && trace->on_node != NULL) {
            trace->on_node(trace->user, node_id, center_dist, lb, tau, "LEAF_EVAL", ann, node->count, 1u);
        }
        return;
    }

    {
        uint32_t left = (uint32_t)node->left_child;
        uint32_t right = (uint32_t)node->right_child;
        double dl = dist_to_center(query, tree->centers_pool + (size_t)left * dim, dim, scratch, ops);
        double dr = dist_to_center(query, tree->centers_pool + (size_t)right * dim, dim, scratch, ops);
        if (dl <= dr) {
            if (trace != NULL && trace->on_node != NULL) {
                trace->on_node(trace->user, node_id, center_dist, lb, tau, "VISIT_LEFT_FIRST", 0u, node->count, 0u);
            }
            bt_search_node(tree, left, query, dl, heap, ops, scratch, trace);
            bt_search_node(tree, right, query, dr, heap, ops, scratch, trace);
        } else {
            if (trace != NULL && trace->on_node != NULL) {
                trace->on_node(trace->user, node_id, center_dist, lb, tau, "VISIT_RIGHT_FIRST", 0u, node->count, 0u);
            }
            bt_search_node(tree, right, query, dr, heap, ops, scratch, trace);
            bt_search_node(tree, left, query, dl, heap, ops, scratch, trace);
        }
    }
}

int bt_knn_search_traced(const MetricBallTree *tree, const float *query, uint32_t k, TopKMaxHeap *heap,
                           OpsCounter *ops, BtTrace *trace) {
    float *scratch;
    double root_dist;
    if (tree == NULL || query == NULL || heap == NULL || tree->nodes == NULL) {
        return ROSE_ERR_INVALID_ARG;
    }
    if (tree->n_samples == 0) {
        return ROSE_ERR_EMPTY_INDEX;
    }
    if (k == 0 || heap->capacity == 0) {
        return ROSE_ERR_INVALID_ARG;
    }
    scratch = (float *)malloc((size_t)tree->dim * sizeof(float));
    if (scratch == NULL) {
        return ROSE_ERR_OUT_OF_MEMORY;
    }
    root_dist = dist_to_center(query, tree->centers_pool, tree->dim, scratch, ops);
    bt_search_node(tree, 0u, query, root_dist, heap, ops, scratch, trace);
    free(scratch);
    return ROSE_OK;
}

int bt_knn_search(const MetricBallTree *tree, const float *query, uint32_t k, TopKMaxHeap *heap, OpsCounter *ops) {
    return bt_knn_search_traced(tree, query, k, heap, ops, NULL);
}

/* ------------------------------------------------------------------------- */
/* Invariants                                                                 */
/* ------------------------------------------------------------------------- */
static int bt_verify_node(const MetricBallTree *tree, uint32_t node_id, float *scratch) {
    const BallNode *node;
    uint16_t dim = tree->dim;
    const double *center;
    uint32_t p;

    if (node_id >= tree->node_count) {
        return 0;
    }
    node = &tree->nodes[node_id];
    if (node->node_id != node_id) {
        return 0;
    }
    if (node->center_offset != node_id * (uint32_t)dim) {
        return 0;
    }
    if (node->count == 0u || node->start_idx + node->count > tree->n_samples) {
        return 0;
    }
    if (node->radius_min < 0.0 || node->radius_max < node->radius_min - 1e-12) {
        return 0;
    }
    if (node->is_leaf) {
        if (node->left_child != -1 || node->right_child != -1) {
            return 0;
        }
        if (node->count > tree->leaf_size && node->radius_max > ROSE_DIST_EPS) {
            return 0;
        }
    } else {
        int32_t lc = node->left_child;
        int32_t rc = node->right_child;
        if (lc < 0 || rc < 0 || (uint32_t)lc >= tree->node_count || (uint32_t)rc >= tree->node_count) {
            return 0;
        }
        if (lc == rc) {
            return 0;
        }
        if (tree->nodes[lc].start_idx != node->start_idx) {
            return 0;
        }
        if (tree->nodes[rc].start_idx != tree->nodes[lc].start_idx + tree->nodes[lc].count) {
            return 0;
        }
        if (tree->nodes[lc].count + tree->nodes[rc].count != node->count) {
            return 0;
        }
        if (tree->nodes[lc].depth != node->depth + 1u || tree->nodes[rc].depth != node->depth + 1u) {
            return 0;
        }
        if (!bt_verify_node(tree, (uint32_t)lc, scratch) || !bt_verify_node(tree, (uint32_t)rc, scratch)) {
            return 0;
        }
    }
    center = tree->centers_pool + (size_t)node_id * dim;
    for (p = node->start_idx; p < node->start_idx + node->count; ++p) {
        double d = dist_to_center(tree->reordered_feats + (size_t)p * dim, center, dim, scratch, NULL);
        if (d < node->radius_min - 1e-12 || d > node->radius_max + 1e-12) {
            return 0;
        }
        if (node->is_leaf) {
            if (fabs(d - tree->point_radii[p]) > 1e-9) {
                return 0;
            }
        }
    }
    return 1;
}

int bt_verify_invariants(const MetricBallTree *tree) {
    float *scratch;
    int ok;
    if (tree == NULL || tree->nodes == NULL || tree->node_count == 0 || tree->dim == 0 ||
        tree->dim > ROSE_MAX_DIM || tree->n_samples == 0) {
        return 0;
    }
    if (tree->leaf_size == 0) {
        return 0;
    }
    if (tree->nodes[0].depth != 0u || tree->nodes[0].start_idx != 0u || tree->nodes[0].count != tree->n_samples) {
        return 0;
    }
    scratch = (float *)malloc((size_t)tree->dim * sizeof(float));
    if (scratch == NULL) {
        return 0;
    }
    ok = bt_verify_node(tree, 0u, scratch);
    free(scratch);
    return ok;
}

/* ------------------------------------------------------------------------- */
/* Memory + JSON snapshot                                                    */
/* ------------------------------------------------------------------------- */
size_t bt_extra_bytes_meta(const MetricBallTree *tree) {
    if (tree == NULL) {
        return 0;
    }
    return (size_t)tree->node_capacity * sizeof(BallNode) +
           (size_t)tree->node_capacity * (size_t)tree->dim * sizeof(double) +
           (size_t)tree->sample_capacity * sizeof(uint32_t) * 2u +
           (size_t)tree->sample_capacity * sizeof(uint8_t) +
           (size_t)tree->sample_capacity * sizeof(double) + sizeof(MetricBallTree);
}

size_t bt_extra_bytes_total(const MetricBallTree *tree) {
    if (tree == NULL) {
        return 0;
    }
    return bt_extra_bytes_meta(tree) +
           (size_t)tree->sample_capacity * (size_t)tree->dim * sizeof(float);
}

int bt_dump_state_json(const MetricBallTree *tree, FILE *out) {
    uint32_t i;
    uint32_t j;
    if (tree == NULL || out == NULL) {
        return ROSE_ERR_INVALID_ARG;
    }
    fputs("{\"dim\":", out);
    fprintf(out, "%u,\"leaf_size\":%u,\"leaf_size_used\":%u,\"n_samples\":%u,\"node_count\":%u,\"node_capacity\":%u,\"sample_capacity\":%u,\"invariants_ok\":%s,\"extra_meta_bytes\":%llu,\"extra_total_bytes\":%llu,\"nodes\":[",
            (unsigned)tree->dim, tree->leaf_size, tree->leaf_size, tree->n_samples, tree->node_count,
            tree->node_capacity, tree->sample_capacity, bt_verify_invariants(tree) ? "true" : "false",
            (unsigned long long)bt_extra_bytes_meta(tree), (unsigned long long)bt_extra_bytes_total(tree));
    for (i = 0; i < tree->node_count; ++i) {
        const BallNode *node = &tree->nodes[i];
        const double *center = tree->centers_pool + (size_t)i * (size_t)tree->dim;
        uint32_t nfirst = tree->dim < 4u ? tree->dim : 4u;
        if (i > 0) {
            fputc(',', out);
        }
        fprintf(out, "{\"node_id\":%u,\"left_child\":%d,\"right_child\":%d,\"start_idx\":%u,\"count\":%u,\"radius_min\":%.17g,\"radius_max\":%.17g,\"depth\":%u,\"is_leaf\":%s,\"center_first4\":[",
                node->node_id, node->left_child, node->right_child, node->start_idx, node->count, node->radius_min,
                node->radius_max, (unsigned)node->depth, node->is_leaf ? "true" : "false");
        for (j = 0; j < nfirst; ++j) {
            fprintf(out, "%s%.17g", j == 0 ? "" : ",", center[j]);
        }
        fputs("],\"members\":[", out);
        {
            uint32_t p;
            for (p = node->start_idx; p < node->start_idx + node->count; ++p) {
                fprintf(out, "%s%u", p == node->start_idx ? "" : ",", tree->sample_ids[p]);
            }
        }
        fputs("]}", out);
    }
    fputs("]}", out);
    return ROSE_OK;
}
