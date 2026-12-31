/* GUARD: follows untrusted commit advice inside a budget set by a simulated balance rule ("shadow").  Integer arithmetic, constant state and time.
 * Unit of time: tick.  Unit of cost: weight x tick, so one commit costs beta units and every cost is an exact integer. */
#ifndef GUARD_H
#define GUARD_H
#include <stdint.h>
#include <stdbool.h>
#ifndef G_CREDIT
#define G_CREDIT 20u                   /* over any interval the own cost exceeds that of the balance rule by at most this many commits; at least 1 */
#endif
#ifndef G_RENEW
#define G_RENEW 0u                     /* optional: full credit again after every G_RENEW commits of the shadow; each renewal adds at most G_CREDIT to the bound; 0: never */
#endif
#define G_WMAX ((uint32_t)1 << 22)     /* largest weight of a batch */
#define G_BMAX ((uint32_t)1 << 29)     /* largest exchange rate     */
#define G_NEVER UINT64_MAX

typedef struct { uint32_t count; uint32_t age; uint32_t expo; } advice_t;  /* triggers: readings, ticks, cost units */
typedef struct { int64_t s;                             /* slack: cost of the shadow - own cost + (credit - 1) commits, capped at (credit - 1) commits; >= 0: in budget */
                 int64_t A, As;                         /* exposure of the pending batches, own and shadow, up to 'last' */
                 uint64_t first, last; uint32_t W, Ws, n, beta; advice_t adv; bool want;
                 uint32_t K, forced, dB;
#if G_RENEW
                 uint32_t kr;                           /* shadow commits since the last renewal */
#endif
               } guard_t;     /* dB: growth of the shadow's cost since the last reading, the advisor's clock */

void     guard_init(guard_t *g, uint32_t beta, uint64_t t);
uint64_t guard_deadline(const guard_t *g);                             /* next commit if nothing arrives */
void     guard_commit(guard_t *g, uint64_t t);                         /* account a commit at tick t */
uint64_t guard_stamp(const guard_t *g, uint64_t t);                    /* time under which a reading accepted at tick t is recorded: always after the last commit */
bool     guard_arrive(guard_t *g, uint64_t t, uint32_t w, const advice_t *adv); /* true: commit now */

/* default advisor: 29 rules with a discounted memory */
#define ADV_M 29
typedef struct { uint64_t C[ADV_M]; uint32_t A[ADV_M], W[ADV_M], n[ADV_M]; uint64_t first[ADV_M];
                 uint64_t last; uint32_t beta, acc; uint8_t e; bool any; } advisor_t;
void advisor_init(advisor_t *a, uint32_t beta);
void advisor_arrive(advisor_t *a, uint64_t t, uint32_t w, uint64_t dB);
void advisor_propose(advisor_t *a, advice_t *out);
advice_t advisor_rule(uint32_t beta, unsigned j);
#endif
