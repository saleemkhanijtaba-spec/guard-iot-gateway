/* Bounded model checking harnesses.  Each starts from an arbitrary state that satisfies the invariant and shows that one call keeps it.
 * INV: slack >= -beta, and slack < 0 implies own weight <= shadow weight.  The C code is checked as it is compiled into the firmware. */
#include "../fw/guard.h"
#include <assert.h>
uint64_t nondet_u64(void); uint32_t nondet_u32(void); uint8_t nondet_u8(void); int64_t nondet_i64(void); _Bool nondet_bool(void);
#define assume __CPROVER_assume
#define BIT(x) ((uint64_t)1 << (x))
#ifndef BB              /* reduced ranges for the functional proof: bits of beta, weight and time */
#define BB 29
#define WB 22
#define TB 60
#endif
#define TOP(b) ((int64_t)((uint64_t)(G_CREDIT - 1u) * (b)))
#ifdef H_ADV
int main(void)
{
    advisor_t a; advice_t o; uint32_t w = nondet_u32(); uint64_t t = nondet_u64(), dB = nondet_u64();
    assume(a.beta >= 16 && a.beta <= G_BMAX && a.e < ADV_M && w >= 1 && w <= 1024 && t < BIT(60) && a.last <= t);
    for (unsigned j = 0; j < ADV_M; j++) assume(a.C[j] <= BIT(46) && a.first[j] <= a.last && a.A[j] <= advisor_rule(a.beta, j).expo);
    assume(a.acc < BIT(29)); advisor_arrive(&a, t, w, dB); advisor_propose(&a, &o); assert(a.e < ADV_M);
    for (unsigned j = 0; j < ADV_M; j++) assert(a.C[j] <= BIT(46));
}
#else
static void any(guard_t *g)
{
    assume(g->beta >= 1 && g->beta <= BIT(BB) && g->beta <= G_BMAX && g->W < BIT(WB) && g->Ws < BIT(WB) && g->last < BIT(TB) && g->first <= g->last);
    assume(g->s >= -(int64_t)g->beta && g->s <= TOP(g->beta) && (g->s >= 0 || g->W <= g->Ws));                                     /* INV */
    assume(g->As >= 0 && g->As < (int64_t)g->beta + (int64_t)BIT(WB) && g->A >= 0 && g->A <= (int64_t)BIT(BB + 8)); if (!g->Ws) assume(g->As == 0); if (!g->W) assume(g->A == 0);
}
static int inv(const guard_t *g) { return g->s >= -(int64_t)g->beta && g->s <= TOP(g->beta) && (g->s >= 0 || g->W <= g->Ws); }
int main(void)
{
    guard_t g; any(&g);
#ifdef H_DUE            /* commit at the deadline: allowed by the budget, and the invariant holds afterwards */
    assume(g.W > 0); uint64_t d = guard_deadline(&g); assert(d >= g.last && d != G_NEVER); guard_commit(&g, d);
#ifdef FUNC
    assert(inv(&g) && g.W == 0 && g.A == 0);
#endif
#endif
#ifdef H_ARR            /* a reading at any tick up to the deadline, with any advice */
    advice_t adv; uint32_t w = nondet_u32(); uint64_t t = nondet_u64(); t = guard_stamp(&g, t); assume(w >= 1 && w <= 1024 && t >= g.last && t < BIT(TB)); uint64_t d = guard_deadline(&g); assume(t <= d); assume(t - g.last < BIT(BB + 8));
    bool now = guard_arrive(&g, t, w, nondet_bool() ? &adv : 0);
#ifdef FUNC
    if (g.Ws < G_WMAX && g.W < G_WMAX) { assert(inv(&g)); if (now) assert(g.s >= 0); }
    if (now && g.W < G_WMAX) { guard_commit(&g, t); assert(inv(&g)); }
#endif
    (void)now;
#endif
}
#endif
