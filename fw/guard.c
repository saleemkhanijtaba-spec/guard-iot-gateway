#include "guard.h"

static inline int64_t top(const guard_t *g) { return (int64_t)((uint64_t)(G_CREDIT - 1u) * g->beta); }
static inline int64_t cap(const guard_t *g, int64_t s) { return s > top(g) ? top(g) : s; }
/* tick at which the simulated balance rule commits: its exposure has reached beta */
static inline uint64_t shadow_due(const guard_t *g)
{
    return g->As >= (int64_t)g->beta ? g->last : g->last + ((uint64_t)((int64_t)g->beta - g->As) + g->Ws - 1u) / g->Ws;
}
/* moves both schedules to tick t with constant weights */
static void drift(guard_t *g, uint64_t t)
{
    const uint64_t d = t - g->last; const int64_t e = (int64_t)((uint64_t)g->Ws * d), o = (int64_t)((uint64_t)g->W * d);
    g->As += e; g->A += o; g->s = cap(g, g->s + e - o); g->last = t; const uint64_t b = g->dB + (uint64_t)e; g->dB = b > UINT32_MAX ? UINT32_MAX : (uint32_t)b;
}
/* the same with a shadow commit that falls before t.  One due at t itself is booked only if the own commit happens at t (at_t), after which no reading can carry the time t; otherwise readings of tick t still join its batch */
static void advance(guard_t *g, uint64_t t, bool at_t)
{
    if (g->Ws) {
        const uint64_t ts = shadow_due(g);
        if (ts < t || (at_t && ts == t)) { drift(g, ts); g->s = cap(g, g->s + (int64_t)g->beta); g->As = 0; g->Ws = 0;
#if G_RENEW
            if (++g->kr >= G_RENEW) { g->kr = 0; g->s = top(g); }
#endif
            const uint64_t b = (uint64_t)g->dB + g->beta; g->dB = b > UINT32_MAX ? UINT32_MAX : (uint32_t)b; }
    }
    drift(g, t);
}

void guard_init(guard_t *g, uint32_t beta, uint64_t t)
{
    g->beta = beta; g->s = top(g); g->A = g->As = 0; g->W = g->Ws = g->n = 0; g->first = g->last = t;
    g->want = false; g->K = g->forced = g->dB = 0; g->adv.count = UINT32_MAX; g->adv.age = UINT32_MAX; g->adv.expo = beta;
#if G_RENEW
    g->kr = 0;
#endif
}

/* tick at which the advice asks for a commit, not before 'last' */
static uint64_t asked(const guard_t *g)
{
    if (g->want || g->A >= (int64_t)g->adv.expo) return g->last;
    uint64_t ta = g->last + ((uint64_t)((int64_t)g->adv.expo - g->A) + g->W - 1u) / g->W;
    if (g->adv.age != UINT32_MAX) { const uint64_t td = g->first + g->adv.age; if (td < ta) ta = td > g->last ? td : g->last; }
    return ta;
}

/* the tick asked for, but not later than the last tick in budget; out of budget, not before the shadow commits */
uint64_t guard_deadline(const guard_t *g)
{
    if (g->W == 0) return G_NEVER;
    const uint64_t ta = asked(g); uint64_t cur = g->last; int64_t s = g->s;
    if (g->Ws) {
        const uint64_t ts = shadow_due(g);
        if (s >= 0) {
            const uint64_t tv = g->W > g->Ws ? cur + (uint64_t)s / (g->W - g->Ws) : G_NEVER;
            if (tv < ts) return ta < tv ? ta : tv;
            if (ta < ts) return ta;
        }
        s = cap(g, s + (int64_t)((uint64_t)g->Ws * (ts - cur)) - (int64_t)((uint64_t)g->W * (ts - cur))); s = cap(g, s + (int64_t)g->beta); cur = ts;
    }
    const uint64_t tv = s > 0 ? cur + (uint64_t)s / g->W : cur; return ta > tv ? tv : ta > cur ? ta : cur;
}

void guard_commit(guard_t *g, uint64_t t)
{
    if (t < g->last) t = g->last;
#ifdef G_STATS
    if (asked(g) > t) g->forced++;                              /* commits that the advice did not ask for */
#endif
    advance(g, t, true); g->s -= (int64_t)g->beta; g->K++; g->A = 0; g->W = 0; g->n = 0; g->want = false;
}

/* a commit at tick t contains every reading of tick t.  A reading accepted later in the same tick is recorded one tick later, so commit and arrival order are unambiguous */
uint64_t guard_stamp(const guard_t *g, uint64_t t) { return g->W ? (t < g->last ? g->last : t) : (t <= g->last ? g->last + 1u : t); }

/* preconditions: t >= guard_stamp(g, t); commits with a deadline < t have been made; a reading that arrives at the deadline joins the batch */
bool guard_arrive(guard_t *g, uint64_t t, uint32_t w, const advice_t *adv)
{
    advance(g, t, false);
    if (!g->W) { g->first = t; g->want = false; if (adv) g->adv = *adv; }
    else if (g->A >= (int64_t)g->adv.expo || (g->adv.age != UINT32_MAX && t - g->first >= g->adv.age)) g->want = true;
    g->W += w; g->Ws += w; g->n++;
    if (g->n >= g->adv.count) g->want = true;
    if (g->Ws >= G_WMAX && g->As < (int64_t)g->beta) { g->s += (int64_t)g->beta - g->As; g->As = (int64_t)g->beta; g->s = cap(g, g->s); }   /* weight limit: the shadow batch closes, its missing exposure is charged to it */
    if (g->W >= G_WMAX) return true;                                                      /* weight limit of the own batch */
    return g->want && g->s >= 0;
}
