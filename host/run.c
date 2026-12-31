/* host driver: replays a tick trace through the C scheduler (mode 0 current advice, 1 advice lags one reading, 2 no advisor, 3 hostile advice).
   The balance rule is simulated a second time, independently of guard.c, to check the bound and the balance Z. */
#include "../fw/guard.h"
#include <stdlib.h>
int run(const uint64_t *t0, const uint32_t *w, int n, uint32_t beta, int mode, uint32_t seed, uint64_t *an, uint8_t *pend, double *out)
{
    static guard_t g; static advisor_t a; uint64_t *t = malloc(sizeof(uint64_t) * (size_t)(n + 1)); for (int i = 0; i < n; i++) t[i] = t0[i] + 1u; guard_init(&g, beta, 0); advisor_init(&a, beta); int K = 0; double X = 0; srand(seed); (void)pend;
    advice_t adv = advisor_rule(beta, 0); int start = 0, sb = 0; __int128 own = 0, bal = 0; double worst = 0, lo = 0, zerr = 0; uint64_t e = 0, W = 0;
    for (int i = 0; i < n; i++) {
        uint64_t d = guard_deadline(&g);
        if (d < t[i]) { for (int j = start; j < i; j++) { X += (double)w[j] * (double)(d - t[j]); own += (__int128)w[j] * (d - t[j]); } own += beta; start = i; guard_commit(&g, d); an[K++] = d; }
        t[i] = guard_stamp(&g, t[i]);
        if (i > sb) { /* independent balance rule: first tick with exposure >= beta, readings at that tick included */
            uint64_t dt = t[i] - t[i - 1]; if (e < beta && (unsigned __int128)W * dt < beta - e) e += W * dt; else { uint64_t q = e >= beta ? 0 : (beta - e + W - 1) / W; if (q < dt) { bal += beta + e + W * q; e = 0; W = 0; sb = i; } else e += W * dt; } }
        advice_t use = adv;
        if (mode == 0 || mode == 1) {
            if (mode == 1) advisor_propose(&a, &use);
            static guard_t c; c = g; guard_arrive(&c, t[i], w[i], 0); advisor_arrive(&a, t[i], w[i], c.dB);
            if (mode == 0 && !g.W) advisor_propose(&a, &use);
        } else if (mode == 4) { use.count = seed; use.age = UINT32_MAX; use.expo = UINT32_MAX; }   /* a fixed count */
        else if (mode == 3) { use.count = rand() % 3 ? UINT32_MAX : 1u + rand() % 5; use.age = rand() % 3 ? UINT32_MAX : (uint32_t)rand(); use.expo = rand() % 2 ? UINT32_MAX : (uint32_t)rand(); }
        bool now = guard_arrive(&g, t[i], w[i], &use); g.dB = 0; W += w[i];
        if (now) { for (int j = start; j <= i; j++) { X += (double)w[j] * (double)(t[i] - t[j]); own += (__int128)w[j] * (t[i] - t[j]); } own += beta; start = i + 1; guard_commit(&g, t[i]); an[K++] = t[i]; }
        /* independent slack: difference of the two running costs with the cap applied at the same instants is checked by its consequences */
        { __int128 pend = 0; for (int j = start > i - 4096 ? start : i; j <= i; j++) pend += (__int128)w[j] * (t[i] - t[j]); if (start > i - 4096) { double v = (double)(own + pend - bal - e) / beta; if (v < lo) lo = v; if (v - lo > worst) worst = v - lo; if (g.s < -(int64_t)beta) zerr++; } }
    }
    if (g.W) { for (int j = start; j < n; j++) X += (double)w[j] * (double)(t[n - 1] - t[j]); an[K++] = t[n - 1]; }
    out[0] = K + X / beta; out[1] = (double)(bal + e + (W ? beta : 0)) / beta; out[2] = zerr; out[3] = (double)g.s; out[4] = g.forced; out[5] = worst;
    for (int i = 0; i < K; i++) an[i]--; free(t); return K;
}
