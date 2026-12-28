#pragma once
#include <stdint.h>
#include <stdbool.h>
#ifdef __cplusplus
extern "C" {
#endif
typedef struct {
    uint64_t decoded, updated, discarded, drawn, late, gaps, overwritten, overBudget;
    int32_t state, depth;
    double age, waitMs, maxGap, decodeMs, totalWorkMs;
} MVLane;
typedef struct {
    MVLane left, right;
    uint64_t both, ticks;
    double gpuMs, reserveMs, skewMs;
} MVStats;
void *mv_open(const char *address1,bool ndi1,const char *address2,bool ndi2);
void mv_close(void *session);
void mv_status(void *session,MVStats *out);
bool mv_draw(void *session,int32_t lane,void *drawable);
char *mv_sources(const char *ips);
void mv_free(char *text);
#ifdef __cplusplus
}
#endif
