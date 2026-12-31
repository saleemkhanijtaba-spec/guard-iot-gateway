/* exhaustive check of one step of guard.c on small ranges, random checks on the full ranges, and random runs of many steps against a balance rule that sees only the recorded times of the readings (built with UBSan) */
#include "../fw/guard.h"
#include <stdio.h>
#include <stdlib.h>
#include <assert.h>
static uint64_t N; static uint64_t x_ = 88172645463325252ull; static uint64_t rnd(void) { x_ ^= x_ << 13; x_ ^= x_ >> 7; x_ ^= x_ << 17; return x_; }
static uint64_t mag(int bits) { return rnd() >> (64 - 1 - rnd() % bits); }
static int64_t top(uint32_t b) { return (int64_t)(G_CREDIT - 1u) * b; }
static uint64_t KB;                                    /* commits of the independent balance rule */
static bool inv(const guard_t *g) { return g->s >= -(int64_t)g->beta && g->s <= top(g->beta) && (g->s >= 0 || g->W <= g->Ws); }
static void step(uint32_t beta, int64_t s, int64_t A, int64_t As, uint32_t W, uint32_t Ws, uint64_t age0, advice_t adv, bool want, uint64_t frac, uint32_t w)
{
    static guard_t g, h; g.beta = beta; g.s = s; g.A = A; g.As = As; g.W = W; g.Ws = Ws; g.n = 1; g.last = 1000; g.first = 1000 - age0; g.adv = adv; g.want = want; g.dB = 0;
#if G_RENEW
    g.kr = (uint32_t)(rnd() % G_RENEW);
#endif
    if (!inv(&g)) return; h = g;
    uint64_t d = guard_deadline(&g); assert(d >= g.last && d != G_NEVER); N++; guard_commit(&g, d); assert(inv(&g) && !g.W);                       /* commit at the deadline */
    uint64_t t = h.last + (d - h.last) * frac / 4; assert(guard_stamp(&h, t) == t); bool now = guard_arrive(&h, t, w, 0); assert(inv(&h)); if (now) { assert(h.s >= 0 || h.W >= G_WMAX); guard_commit(&h, t); if (h.W < G_WMAX) assert(inv(&h)); }
}
/* many steps from the start: own cost minus cost of an independently simulated balance rule never rises by more than G_CREDIT commits over any interval */
static double run(uint32_t beta, int n)
{
    KB = 0; guard_t g; guard_init(&g, beta, 0); uint64_t t = 0, e = 0, W = 0, V = 0, own = 0, bal = 0, pend = 0; __int128 lo = 0; double worst = 0; int sc = (int)(rnd() % 24), mode = (int)(rnd() % 5); bool any = false;
    for (int i = 0; i < n; i++) {
        uint64_t u = t + (rnd() % 4 ? rnd() % (1ull + ((uint64_t)beta * 3 >> sc)) : rnd() % (3ull * beta + 1)); uint32_t w = rnd() % 3 ? 1u : 1u + (uint32_t)(rnd() % 9); if (!any) u = t; if (rnd() % 3 == 0) { uint64_t z = guard_deadline(&g); if (z != G_NEVER && z >= t) u = z; }                                     /* readings at the very tick of a commit */
        if (rnd() % 8 == 0 && V) { uint64_t z = guard_deadline(&g); if (z != G_NEVER && z <= u) { pend += V * (z - t); if (W) { uint64_t q = e >= beta ? 0 : (beta - e + W - 1) / W; if (q < z - t) { KB++; bal += beta + e + W * q; e = 0; W = 0; } else e += W * (z - t); } t = z; own += beta + pend; pend = 0; V = 0; guard_commit(&g, z); assert(inv(&g)); if (rnd() % 2) u = z; } }   /* the timer fires first, then a reading of the same tick is accepted */
        for (;;) { uint64_t d = guard_deadline(&g); if (d >= u) break; pend += V * (d - t);                                        /* t: time up to which the own exposure is counted */
            uint64_t dt = d - t; if (W) { uint64_t q = e >= beta ? 0 : (beta - e + W - 1) / W; if (q < dt) { KB++; bal += beta + e + W * q; e = 0; W = 0; } else e += W * dt; } t = d; own += beta + pend; pend = 0; V = 0; guard_commit(&g, d); assert(inv(&g)); }
        if (u < t) u = t; u = guard_stamp(&g, u); uint64_t dt = u - t; if (W) { uint64_t q = e >= beta ? 0 : (beta - e + W - 1) / W; if (q < dt) { KB++; bal += beta + e + W * q; e = 0; W = 0; } else e += W * dt; } pend += V * dt; t = u; any = true;
        advice_t a = {mode == 0 ? 1u : mode == 1 ? UINT32_MAX : 1u + (uint32_t)(rnd() % 9), mode == 1 || rnd() % 2 ? UINT32_MAX : (uint32_t)mag(31), mode == 1 ? UINT32_MAX : rnd() % 2 ? (uint32_t)(rnd() % (4ull * beta)) : (uint32_t)mag(32)};
        bool now = guard_arrive(&g, t, w, &a); assert(inv(&g)); W += w; V += w; if (now) { own += beta + pend; pend = 0; V = 0; guard_commit(&g, t); assert(inv(&g)); }
        __int128 x = (__int128)own + pend - bal - e;
#if G_RENEW
        x -= (__int128)((KB + (W && e >= beta)) / G_RENEW) * G_CREDIT * beta;      /* each renewal may add the credit once more */
#endif
        if (x < lo) lo = x; double r = (double)(x - lo) / beta; if (r > worst) worst = r; assert(x - lo <= (__int128)G_CREDIT * beta); N++;
    }
    return worst;
}
int main(void)
{
    for (uint32_t beta = 1; beta <= 4; beta++) for (int64_t s = -(int64_t)beta; s <= top(beta); s++) for (int64_t A = 0; A <= 6; A++) for (uint32_t W = 1; W <= 4; W++) for (uint32_t Ws = 0; Ws <= 5; Ws++) for (int64_t As = 0; As <= (Ws ? 6 : 0); As++)
        for (uint32_t c = 1; c <= 2; c++) for (int ag = 0; ag <= 4; ag++) for (uint32_t ex = 0; ex <= 12; ex += 1 + ex / 5) for (int wa = 0; wa < 2; wa++) for (uint64_t a0 = 0; a0 <= 2; a0++) for (int fr = 0; fr <= 4; fr++)
            step(beta, s, A, As, W, Ws, a0, (advice_t){c == 2 ? UINT32_MAX : c, ag == 4 ? UINT32_MAX : (uint32_t)ag, ex}, wa, (uint64_t)fr, 1 + (W & 1));
    printf("exhaustive states %llu\n", (unsigned long long)N); N = 0;
    for (long i = 0; i < 100000000L; i++) { uint32_t beta = 1 + (uint32_t)mag(29) % G_BMAX, W = 1 + (uint32_t)mag(21), Ws = rnd() % 8 ? (uint32_t)mag(21) : 0; int64_t s = rnd() % 3 ? -(int64_t)beta + (int64_t)(rnd() % (20ull * beta + 1)) : (int64_t)(rnd() % 3) - 1;
        step(beta, s, (int64_t)mag(34), Ws ? (int64_t)(rnd() % ((uint64_t)beta + Ws)) : 0, W, Ws, rnd() % 1000, (advice_t){(uint32_t)mag(32), (uint32_t)mag(32), (uint32_t)mag(32)}, rnd() % 4 == 0, rnd() % 5, 1 + (uint32_t)(rnd() % 1024)); }
    printf("random states %llu\n", (unsigned long long)N); N = 0; double w = 0; for (int i = 0; i < 200000; i++) { double r = run(1 + (uint32_t)mag(29) % G_BMAX, 1 + (int)(rnd() % 400)); if (r > w) w = r; }
    printf("steps of random runs %llu largest rise over the balance rule %.6f of %u\n", (unsigned long long)N, w, G_CREDIT); return 0;
}
