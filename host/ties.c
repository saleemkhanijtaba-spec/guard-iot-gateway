/* regression: readings that share the tick of a commit.  1) count = 1 with readings at 0, beta, beta;  2) the timer fires and a reading of the same tick follows */
#include "../fw/guard.h"
#include <stdio.h>
#include <stdint.h>
static uint64_t T[60000]; static int n; static double bal(uint32_t b) { uint64_t C = 0, e = 0, W = 0; for (int i = 0; i < n; i++) { if (W) { uint64_t dt = T[i] - T[i - 1], q = e >= b ? 0 : (b - e + W - 1) / W; if (q < dt) { C += b + e + W * q; e = W = 0; } else e += W * dt; } W++; } return (double)(C + 2 * b) / b; }
int main(void)
{
    const uint32_t b = 1000; int bad = 0;
    for (int c = 0; c < 2; c++) {
        guard_t g; guard_init(&g, b, 0); uint64_t own = 0, pend = 0, V = 0, t = 0; n = 0; advice_t a = {c ? UINT32_MAX : 1u, UINT32_MAX, c ? b : UINT32_MAX};
        for (uint64_t k = 0; k < 10000; k++) for (int r = 0; r < (c ? 2 : 3); r++) {
            uint64_t u = 5 + (c ? 4 : 3) * b * k + (r ? b : 0);
            for (uint64_t d; (d = guard_deadline(&g)) != G_NEVER && (c ? d <= u : d < u);) { pend += V * (d - t); own += b + pend; pend = V = 0; t = d; guard_commit(&g, d); }
            u = guard_stamp(&g, u); pend += V * (u - t); t = u; T[n++] = u; bool now = guard_arrive(&g, u, 1, &a); V++; if (now) { own += b + pend; pend = V = 0; guard_commit(&g, u); } }
        double C = (double)(own + pend) / b + (V > 0), B = bal(b); printf("case %d own %.1f balance rule on the recorded times %.1f\n", c + 1, C, B); bad |= C > B + G_CREDIT + .001;
    }
    return bad;
}
