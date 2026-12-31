/* entry points measured one call at a time by the instruction-level emulator */
#include "guard.h"
#include "crypto.h"
#include <string.h>
#define EP __attribute__((used, noinline))
extern void gd_init(void *, uint32_t); extern bool gd_event(void *, uint32_t); extern void ad_init(void *, uint32_t); extern void ad_event(void *, uint32_t, uint32_t);
guard_t g; advisor_t a; merkle_t mk; uint64_t gd[400], ad[200]; volatile uint32_t dF; uint8_t io[600]; advice_t adv;
EP void b_init(uint32_t beta) { memset(&g, 0, sizeof g); memset(&a, 0, sizeof a); guard_init(&g, beta, 0); advisor_init(&a, beta); gd_init(gd, beta); ad_init(ad, beta); adv = advisor_rule(beta, 0); merkle_init(&mk); }
EP uint32_t b_guard(uint32_t lo, uint32_t hi)      /* one arrival: overdue commit, both schedules, budget test */
{ uint64_t t = (uint64_t)hi << 32 | lo; uint32_t r = 0; uint64_t d = guard_deadline(&g); if (d < t) { guard_commit(&g, d); r = 1; }
  t = guard_stamp(&g, t); bool c = guard_arrive(&g, t, 1, &adv); dF = g.dB; g.dB = 0; if (c) { guard_commit(&g, t); r |= 2; } return r; }
EP uint32_t b_timer(void) { uint64_t d = guard_deadline(&g); guard_commit(&g, d); return 1; }
EP void b_advisor(uint32_t lo, uint32_t hi) { advisor_arrive(&a, (uint64_t)hi << 32 | lo, 1, dF); advisor_propose(&a, &adv); }
EP uint32_t b_direct(uint32_t t) { return gd_event(gd, t); }
EP void b_direct_adv(uint32_t t, uint32_t d) { ad_event(ad, t, d); }
/* simple policies for comparison */
static struct { uint64_t A, last, first; uint32_t W, n; } s;
EP uint32_t b_bal(uint32_t t, uint32_t beta) { uint32_t r = 0; if (s.W) { uint64_t x = s.A + (uint64_t)s.W * (t - (uint32_t)s.last); if (x > beta) { r = 1; s.A = 0; s.W = 0; } else s.A = x; } s.W++; s.last = t; return r; }
EP uint32_t b_fab(uint32_t t, uint32_t n, uint32_t d) { uint32_t r = 0; if (s.n && t - (uint32_t)s.first > d) { r = 1; s.n = 0; } if (!s.n) s.first = t; if (++s.n >= n) { r |= 2; s.n = 0; } return r; }
EP void b_leaf(void) { merkle_add(&mk, io, 32); }
EP void b_root(void) { merkle_root(&mk, io + 100); }
EP uint32_t b_verify(void) { return reading_ok(io, io + 64, io + 96, 32); }
EP uint32_t b_txinit(void) { return tx_init(io); }
EP uint32_t b_tx(uint32_t n) { return (uint32_t)tx_anchor(io + 100, n, io + 32, 1337, io + 60, 5, 6, 1000); }
int main(void) { return 0; }
