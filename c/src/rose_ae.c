#include "rose_tests.h"

#include <math.h>
#include <stdlib.h>
#include <string.h>

#include "rose_heap.h"
#include "rose_engine.h"
#include "rose_scaler.h"
#include "rose_types.h"
#include "rose_util.h"

typedef struct {
    const char *name;
    uint32_t sample_id;
    uint8_t label;
    float coord[2];
    double dist;
} AePoint;

static void ae_make_points(double e_dist, AePoint pts[5]) {
    static const char *names[5] = {"A", "B", "C", "D", "E"};
    uint32_t ids[5] = {1001u, 1002u, 1003u, 1004u, 1005u};
    uint8_t labels[5] = {0u, 1u, 3u, 1u, 0u};
    float coords[5][2];
    float query[2] = {0.0f, 0.0f};
    int i;
    coords[0][0] = 4.0f;
    coords[0][1] = 0.0f;
    coords[1][0] = 0.0f;
    coords[1][1] = 2.0f;
    coords[2][0] = 1.0f;
    coords[2][1] = 0.0f;
    coords[3][0] = 0.0f;
    coords[3][1] = -1.0f;
    coords[4][0] = (float)e_dist;
    coords[4][1] = 0.0f;
    for (i = 0; i < 5; ++i) {
        pts[i].name = names[i];
        pts[i].sample_id = ids[i];
        pts[i].label = labels[i];
        pts[i].coord[0] = coords[i][0];
        pts[i].coord[1] = coords[i][1];
        pts[i].dist = rose_l2_distance(coords[i], query, 2, NULL);
    }
}

static const char *ae_name_for_id(uint32_t sample_id) {
    switch (sample_id) {
        case 1001u:
            return "A";
        case 1002u:
            return "B";
        case 1003u:
            return "C";
        case 1004u:
            return "D";
        case 1005u:
            return "E";
        default:
            return "?";
    }
}

static void ae_write_item_json(FILE *out, const HeapItem *it) {
    fprintf(out, "{\"sample_id\":%u,\"name\":", it->sample_id);
    rose_json_write_string(out, ae_name_for_id(it->sample_id));
    fprintf(out, ",\"label\":%u,\"label_en\":", (unsigned)it->label);
    rose_json_write_string(out, label_en((int)it->label));
    fputs(",\"label_zh\":", out);
    rose_json_write_string(out, label_cn((int)it->label));
    fprintf(out, ",\"dist\":%.17g}", it->dist);
}

static void ae_write_heap_array(FILE *out, const HeapItem *items, uint32_t size) {
    uint32_t i;
    fputc('[', out);
    for (i = 0; i < size; ++i) {
        if (i > 0) {
            fputc(',', out);
        }
        ae_write_item_json(out, &items[i]);
    }
    fputc(']', out);
}

static void ae_decide(const TopKMaxHeap *h, const HeapItem *item, const char **action, const char **reason) {
    if (h->size < h->capacity) {
        *action = "insert";
        *reason = "堆未满，尾插并 sift_up";
        return;
    }
    if (heap_item_worse(&h->items[0], item, NULL)) {
        *action = "replace";
        if (fabs(item->dist - h->items[0].dist) <= ROSE_DIST_EPS) {
            *reason = "等距且 sample_id 更小，替换堆顶并 sift_down";
        } else if (item->dist < h->items[0].dist) {
            *reason = "新元素距离更小，替换堆顶并 sift_down";
        } else {
            *reason = "新元素更优，替换堆顶并 sift_down";
        }
    } else {
        *action = "reject";
        if (fabs(item->dist - h->items[0].dist) <= ROSE_DIST_EPS) {
            *reason = "等距且 sample_id 更大，拒绝保留";
        } else {
            *reason = "新元素不优于堆顶，丢弃";
        }
    }
}

static void ae_write_k_run(FILE *out, const AePoint pts[5], uint32_t k) {
    TopKMaxHeap h;
    HeapItem before[8];
    HeapItem after[8];
    HeapItem all_items[5];
    HeapItem sorted[8];
    RosePredictResult res;
    uint32_t i;
    uint32_t before_size;
    uint32_t after_size;
    uint32_t sorted_n = 0;
    const char *actions[5];
    const char *reasons[5];
    uint32_t before_sizes[5];
    uint32_t after_sizes[5];
    HeapItem before_all[5][8];
    HeapItem after_all[5][8];

    memset(&res, 0, sizeof(res));
    (void)heap_init(&h, k);
    for (i = 0; i < 5u; ++i) {
        HeapItem item;
        uint32_t j;
        before_size = h.size;
        for (j = 0; j < before_size; ++j) {
            before[j] = h.items[j];
        }
        before_sizes[i] = before_size;
        item.sample_id = pts[i].sample_id;
        item.row_idx = i;
        item.label = pts[i].label;
        item.dist = pts[i].dist;
        all_items[i] = item;
        ae_decide(&h, &item, &actions[i], &reasons[i]);
        (void)heap_offer(&h, &item, NULL);
        after_size = h.size;
        after_sizes[i] = after_size;
        for (j = 0; j < after_size; ++j) {
            after[j] = h.items[j];
        }
        for (j = 0; j < before_size; ++j) {
            before_all[i][j] = before[j];
        }
        for (j = 0; j < after_size; ++j) {
            after_all[i][j] = after[j];
        }
    }
    {
        int got = heap_extract_sorted(&h, sorted, NULL);
        if (got > 0) {
            sorted_n = (uint32_t)got;
        }
    }
    (void)rose_classify_equal_vote(sorted, sorted_n, &res);

    fprintf(out, "{\"k\":%u,\"rounds\":[", k);
    for (i = 0; i < 5u; ++i) {
        if (i > 0) {
            fputc(',', out);
        }
        fprintf(out, "{\"round\":%u,\"sample\":", i + 1u);
        rose_json_write_string(out, pts[i].name);
        fprintf(out, ",\"sample_id\":%u,\"label\":%u,\"dist\":%.17g,\"action\":", pts[i].sample_id,
                (unsigned)pts[i].label, pts[i].dist);
        rose_json_write_string(out, actions[i]);
        fputs(",\"reason\":", out);
        rose_json_write_string(out, reasons[i]);
        fprintf(out, ",\"heap_size_before\":%u,\"heap_size_after\":%u,\"heap_array_before\":", before_sizes[i],
                after_sizes[i]);
        ae_write_heap_array(out, before_all[i], before_sizes[i]);
        fputs(",\"heap_array_after\":", out);
        ae_write_heap_array(out, after_all[i], after_sizes[i]);
        fputc('}', out);
    }
    fputs("],\"heap_array_final\":", out);
    ae_write_heap_array(out, h.items, h.size);
    fputs(",\"sorted_neighbors\":[", out);
    for (i = 0; i < sorted_n; ++i) {
        if (i > 0) {
            fputc(',', out);
        }
        fprintf(out, "{\"rank\":%u,\"sample_id\":%u,\"name\":", i + 1u, sorted[i].sample_id);
        rose_json_write_string(out, ae_name_for_id(sorted[i].sample_id));
        fprintf(out, ",\"label\":%u,\"label_en\":", (unsigned)sorted[i].label);
        rose_json_write_string(out, label_en((int)sorted[i].label));
        fputs(",\"label_zh\":", out);
        rose_json_write_string(out, label_cn((int)sorted[i].label));
        fprintf(out, ",\"dist\":%.17g}", sorted[i].dist);
    }
    fputs("],\"votes\":[", out);
    for (i = 0; i < ROSE_NUM_CLASSES; ++i) {
        fprintf(out, "%s%u", i == 0 ? "" : ",", res.votes[i]);
    }
    fputs("],\"dist_sum\":[", out);
    for (i = 0; i < ROSE_NUM_CLASSES; ++i) {
        fprintf(out, "%s%.17g", i == 0 ? "" : ",", res.dist_sum[i]);
    }
    fputs("],\"score\":[", out);
    for (i = 0; i < ROSE_NUM_CLASSES; ++i) {
        fprintf(out, "%s%.17g", i == 0 ? "" : ",", res.score[i]);
    }
    fprintf(out, "],\"pred_label\":%d,\"pred_en\":", res.pred_label);
    rose_json_write_string(out, label_en(res.pred_label));
    fputs(",\"pred_zh\":", out);
    rose_json_write_string(out, label_cn(res.pred_label));
    fprintf(out, ",\"tie_break_level\":%d,\"all_items\":[", res.tie_break_level);
    for (i = 0; i < 5u; ++i) {
        if (i > 0) {
            fputc(',', out);
        }
        ae_write_item_json(out, &all_items[i]);
    }
    fputs("]}", out);
    heap_free(&h);
}

static void ae_write_trace(FILE *out, const AePoint pts[5]) {
    TopKMaxHeap h;
    uint32_t i;
    int first = 1;
    (void)heap_init(&h, 3u);
    fputc('[', out);
    fputs("{\"step\":\"01\",\"event\":\"heap_init\",\"message\":\"初始化容量 K=3 的大根堆\",\"heap_array\":[]}", out);
    first = 0;
    for (i = 0; i < 5u; ++i) {
        HeapItem item;
        const char *action;
        const char *reason;
        char step[8];
        item.sample_id = pts[i].sample_id;
        item.row_idx = i;
        item.label = pts[i].label;
        item.dist = pts[i].dist;
        ae_decide(&h, &item, &action, &reason);
        (void)heap_offer(&h, &item, NULL);
        snprintf(step, sizeof(step), "%02u", (unsigned)(i + 2u));
        if (!first) {
            fputc(',', out);
        }
        first = 0;
        fprintf(out, "{\"step\":\"%s\",\"event\":\"heap_offer\",\"sample\":", step);
        rose_json_write_string(out, pts[i].name);
        fprintf(out, ",\"sample_id\":%u,\"dist\":%.17g,\"action\":", pts[i].sample_id, pts[i].dist);
        rose_json_write_string(out, action);
        fputs(",\"reason\":", out);
        rose_json_write_string(out, reason);
        fputs(",\"heap_array_after\":", out);
        ae_write_heap_array(out, h.items, h.size);
        fputc('}', out);
    }
    {
        HeapItem sorted[8];
        int got = heap_extract_sorted(&h, sorted, NULL);
        uint32_t n = got > 0 ? (uint32_t)got : 0u;
        RosePredictResult res;
        memset(&res, 0, sizeof(res));
        (void)rose_classify_equal_vote(sorted, n, &res);
        fputs(",{\"step\":\"Final\",\"event\":\"equal_vote_decision\",\"sorted_neighbors\":", out);
        ae_write_heap_array(out, sorted, n);
        fputs(",\"votes\":[", out);
        for (i = 0; i < ROSE_NUM_CLASSES; ++i) {
            fprintf(out, "%s%u", i == 0 ? "" : ",", res.votes[i]);
        }
        fputs("],\"pred_label\":", out);
        fprintf(out, "%d,\"pred_en\":", res.pred_label);
        rose_json_write_string(out, label_en(res.pred_label));
        fputs(",\"pred_zh\":", out);
        rose_json_write_string(out, label_cn(res.pred_label));
        fprintf(out, ",\"tie_break_level\":%d}", res.tie_break_level);
    }
    fputc(']', out);
    heap_free(&h);
}

int rose_run_test_ae(FILE *out, double e_dist, int trace_flag) {
    AePoint pts_main[5];
    AePoint pts20[5];
    AePoint pts15[5];
    uint32_t i;

    if (out == NULL) {
        return ROSE_ERR_INVALID_ARG;
    }
    ae_make_points(e_dist, pts_main);
    ae_make_points(2.0, pts20);
    ae_make_points(1.5, pts15);

    fprintf(out, "{\"command\":\"test-ae\",\"ok\":true,\"e_dist\":%.17g,\"query\":[0.0,0.0],\"points\":[", e_dist);
    for (i = 0; i < 5u; ++i) {
        if (i > 0) {
            fputc(',', out);
        }
        fprintf(out, "{\"name\":");
        rose_json_write_string(out, pts_main[i].name);
        fprintf(out, ",\"sample_id\":%u,\"vec\":[%.17g,%.17g],\"label\":%u,\"label_en\":", pts_main[i].sample_id,
                (double)pts_main[i].coord[0], (double)pts_main[i].coord[1], (unsigned)pts_main[i].label);
        rose_json_write_string(out, label_en((int)pts_main[i].label));
        fputs(",\"label_zh\":", out);
        rose_json_write_string(out, label_cn((int)pts_main[i].label));
        fprintf(out, ",\"dist\":%.17g}", pts_main[i].dist);
    }
    fputs("],\"k3\":", out);
    ae_write_k_run(out, pts_main, 3u);
    fputs(",\"k1\":", out);
    ae_write_k_run(out, pts_main, 1u);
    fputs(",\"variants\":{\"e_dist_2.0\":{\"k3\":", out);
    ae_write_k_run(out, pts20, 3u);
    fputs(",\"k1\":", out);
    ae_write_k_run(out, pts20, 1u);
    fputs("},\"e_dist_1.5\":{\"k3\":", out);
    ae_write_k_run(out, pts15, 3u);
    fputs(",\"k1\":", out);
    ae_write_k_run(out, pts15, 1u);
    fputs("}}", out);
    if (trace_flag) {
        fputs(",\"trace\":", out);
        ae_write_trace(out, pts_main);
    }
    fputs("}\n", out);
    return ROSE_OK;
}
