/* direct port of the simulator (double precision): the baseline a developer would write first */
#include "guard.h"
#include <math.h>
typedef struct { double beta, s, A, As, W, Ws, first, last, cnt, ec, ea, ex, dB; bool want; } gd_t;
typedef struct { double C[29], A[29], W[29], n[29], f[29], beta, last; int e; } ad_t;
#define TOP 19.0
static void drift(gd_t *g, double t) { double e = g->Ws * (t - g->last) / g->beta, o = g->W * (t - g->last) / g->beta; g->As += e; g->A += o; g->s += e - o; if (g->s > TOP) g->s = TOP; g->last = t; g->dB += e; }
static void adv_(gd_t *g, double t)
{ if (g->Ws > 0) { double ts = g->last + (g->As < 1 ? (1 - g->As) * g->beta / g->Ws : 0); if (ts < t) { drift(g, ts); g->s = g->s + 1 > TOP ? TOP : g->s + 1; g->As = g->Ws = 0; g->dB += 1; } } drift(g, t); }
static double asked(const gd_t *g) { if (g->want || g->A >= g->ex) return g->last; double a = g->last + (g->ex - g->A) * g->beta / g->W, d = g->first + g->ea; if (d < a) a = d; return a > g->last ? a : g->last; }
static double due(const gd_t *g)
{
    double ta = asked(g), cur = g->last, s = g->s;
    if (g->Ws > 0) { double ts = cur + (g->As < 1 ? (1 - g->As) * g->beta / g->Ws : 0);
        if (s >= 0) { double tv = g->W > g->Ws ? cur + s * g->beta / (g->W - g->Ws) : 1e300; if (tv < ts) return ta < tv ? ta : tv; if (ta < ts) return ta; }
        s += (g->Ws - g->W) * (ts - cur) / g->beta; if (s > TOP) s = TOP; s += 1; if (s > TOP) s = TOP; cur = ts; }
    double tv = s > 0 ? cur + s * g->beta / g->W : cur; return ta > tv ? tv : ta > cur ? ta : cur;
}
void gd_init(gd_t *g, uint32_t beta) { *g = (gd_t){0}; g->beta = beta; g->s = TOP; g->ec = 1e300; g->ea = 1e300; g->ex = 1; }
bool gd_event(gd_t *g, uint32_t t32)     /* deadline check, then arrival */
{
    double t = t32;
    if (g->W > 0) { double d = due(g); if (d < t) { adv_(g, d); g->s -= 1; g->A = g->W = g->cnt = 0; g->want = false; } }
    adv_(g, t); if (g->W == 0) { g->first = t; g->want = false; } else if (asked(g) <= t) g->want = true;
    g->W++; g->Ws++; g->cnt++; if (g->cnt >= g->ec) g->want = true;
    if (g->want && g->s >= -1e-12) { g->s -= 1; g->A = g->W = g->cnt = 0; g->want = false; return true; } return false;
}
void ad_init(ad_t *a, uint32_t beta) { *a = (ad_t){0}; a->beta = beta; }
void ad_event(ad_t *a, uint32_t t32, uint32_t dF32)
{
    double t = t32, dec = exp(-(double)dF32 / a->beta / 50);
    for (int j = 0; j < 29; j++) { double c = j == 0 ? 1 : j < 4 ? .125 * (1 << (j - 1)) : j == 4 ? 2 : 4, N = j >= 5 && j < 16 ? (double)(1u << (j - 5)) : 1e300, D = j >= 16 ? a->beta / (double)(1u << (j - 16)) : 1e300;
        if (a->W[j] > 0) { double x = a->last + (c > a->A[j] ? c - a->A[j] : 0) * a->beta / a->W[j], y = a->f[j] + D; if (y < x) x = y;
            if (x < t) { a->C[j] += a->W[j] * (x > a->last ? x - a->last : 0) / a->beta; a->W[j] = a->A[j] = a->n[j] = 0; } else { double d = a->W[j] * (t - a->last) / a->beta; a->C[j] += d; a->A[j] += d; } }
        a->C[j] *= dec; if (a->W[j] == 0) { a->C[j] += 1; a->f[j] = t; } a->W[j]++; a->n[j]++; if (a->n[j] >= N) a->W[j] = a->A[j] = a->n[j] = 0; }
    a->last = t; int b = a->e; for (int j = 0; j < 29; j++) if (a->C[j] < a->C[b]) b = j; if (a->C[b] + 1 < a->C[a->e]) a->e = b;
}
