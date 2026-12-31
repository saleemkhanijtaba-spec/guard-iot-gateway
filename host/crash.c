/* power-cut tests of node.c: cut at every flash word write and erase, with three torn-write models, then recover and finish */
#include "../fw/node.h"
#include <setjmp.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <assert.h>
static uint32_t F[SEC_N * SEC_WORDS]; static jmp_buf J; static long ops, cut = -1; static int torn; static uint64_t s = 1;
static uint32_t rnd(void) { s ^= s << 13; s ^= s >> 7; s ^= s << 17; return (uint32_t)(s >> 16); }
const uint32_t *fl_ptr(uint32_t w) { return F + w; }
void fl_read(uint32_t w) { (void)w; }
void fl_write(uint32_t w, uint32_t v)
{ if (F[w] != ~0u && v != 0) { fprintf(stderr, "word programmed twice\n"); abort(); }
  if (ops++ == cut) { if (torn == 1) F[w] &= v | rnd(); else if (torn == 2) F[w] = v; cut = -1; longjmp(J, 1); } F[w] = v; }
static uint32_t crcb(const uint32_t *p, uint32_t n) { uint32_t c = ~0u; for (uint32_t i = 0; i < n; i++) { c ^= p[i]; for (int k = 0; k < 32; k++) c = c >> 1 ^ (c & 1u ? 0xEDB88320u : 0); } return ~c; }
static bool is_final(uint32_t seq, uint32_t id);
/* independent check of the erase rule: no complete record of a batch that is not final may be in the sector */
static void check_erase(const uint32_t *p) { for (uint32_t q = 0; q + 2u <= SEC_WORDS;) { if (!p[q]) { q++; continue; } if ((p[q] & 0xFFF00000u) != 0xA5000000u) return; uint32_t ty = p[q] >> 16 & 15u, L = p[q] & 0xFFFFu; if (q + L + 2u > SEC_WORDS) return;
    if (crcb(p + q, L + 1u) == p[q + L + 1u] && ((ty == 2u && !is_final(p[q + 1u], 0)) || (ty == 3u && !is_final(0, p[q + 1u])))) { fprintf(stderr, "record of a batch that is not final erased\n"); abort(); } q += L + 2u; } }
void fl_erase(uint32_t x) { uint32_t *p = F + x * SEC_WORDS; check_erase(p); if (ops++ == cut) { for (uint32_t i = 0; i < SEC_WORDS; i++) if (torn == 0 ? i < SEC_WORDS / 2 : torn == 1 ? rnd() & 1 : 1) p[i] = torn == 1 ? p[i] | rnd() : ~0u; cut = -1; longjmp(J, 1); } memset(p, 0xff, SEC_WORDS * 4); }
#define MAXR 4000
typedef struct { uint64_t t; uint8_t msg[MSG]; } ev_t; static ev_t E[MAXR]; static int nE;
static struct { bool have; close_t c; } led[MAXR];   /* model ledger, indexed by nonce */
static uint64_t acct[MAXR], when[MAXR], tried[MAXR];   /* tried: time of the latest attempt to store a reading */ static uint32_t seqev[MAXR];
static uint32_t fin;                                  /* batches final on the ledger and reported to the gateway */
static bool is_final(uint32_t seq, uint32_t id) { if (id) return id <= fin; for (uint32_t k = 1; k < MAXR && led[k].have; k++) if (seq <= led[k].c.last) return k <= fin; return false; }
static double worst; static volatile int full, starve; static uint32_t lag = 3; static node_t N; static volatile int i_, acked; static volatile uint64_t now_, down; static volatile uint32_t sent; static volatile long resub; static long fulls;
/* time under which a reading is recorded in flash */
static uint64_t stored(uint32_t seq) { for (uint32_t x = 0; x < SEC_N; x++) for (const uint32_t *p = F + x * SEC_WORDS, *z = p + SEC_WORDS; p + 2 < z;) { if (!*p) { p++; continue; } if ((*p & 0xFFF00000u) != 0xA5000000u) break; uint32_t ty = *p >> 16 & 15u, L = *p & 0xFFFFu; if (p + L + 2u > z) break; if (ty == 2u && p[1] == seq && crcb(p, L + 1u) == p[L + 1u]) return (uint64_t)p[3] << 32 | p[2]; p += L + 2u; } fprintf(stderr, "record missing\n"); abort(); }
static void deliver(const close_t *c) { uint32_t k = c->id; assert(k >= 1 && k < MAXR); if (led[k].have) { assert(!memcmp(&led[k].c, c, 9 * 0 + sizeof *c)); resub++; } else { assert(k == 1 || led[k - 1].have); led[k].have = true; led[k].c = *c; when[k] = now_; } }
typedef struct { double C, bound; int K; long ops; uint32_t torn; } res_t;
static int run(uint32_t beta, long c1, long c2, int tm, res_t *o)
{
    memset(tried, 0, sizeof tried);
    memset(F, 0xff, sizeof F); memset(led, 0, sizeof led); fin = 0; static uint32_t hint; hint = 0; ops = 0; cut = c1; torn = tm; i_ = 0; now_ = 0; down = 0; sent = 0; static volatile int crashes; crashes = 0; resub = 0; static volatile double extra; extra = 0; static volatile long iter; iter = 0; static volatile int acc; acc = 0; full = 0;
    if (setjmp(J)) { crashes++; uint64_t d = rnd() % (beta / 2); now_ += d; uint32_t cl = 0; for (uint32_t k = 1; k < MAXR && led[k].have; k++) cl = led[k].c.last; extra += (double)d * (acc + 1 - (int)cl); if (crashes == 1 && c2 >= 0) cut = ops + c2; if (crashes > 5) return -1; }
    node_boot(&N, beta, now_); sent = N.s.done_id;
    for (;;) {
        /* uplink: every closed batch is sent in order; finality arrives before the next event, but only for every second poll */
        close_t c; uint32_t last = N.s.next_id ? N.s.next_id - 1 : 0;
        if (++iter > 400L * nE + 40000) { fprintf(stderr, "livelock\n"); abort(); }
        for (uint32_t id = sent + 1; id <= last; id++) { bool ok = node_find(id, &hint, &c); assert(ok); deliver(&c); sent = id; }
        while (N.s.done_id < sent && (N.s.done_id + lag <= last || i_ >= nE || starve > 50)) { uint32_t q = N.s.done_id + 1; if (q > fin) fin = q; node_done(&N, q); assert(N.s.done_id == q); }
        uint64_t tn = i_ < nE ? (E[i_].t > now_ ? E[i_].t : now_) : UINT64_MAX, d = N.g.W ? node_deadline(&N) : UINT64_MAX; if (d < now_) d = now_;
        if (d < tn) { now_ = d; bool k = node_poll(&N, d); assert(k); continue; }
        if (tn == UINT64_MAX) { if (N.s.done_id == (N.s.next_id ? N.s.next_id - 1 : 0) && !N.g.W) break; continue; }
        now_ = tn; advice_t a = {1u + rnd() % 40, rnd() % 2 ? UINT32_MAX : rnd() % (2 * beta), rnd() % (4 * beta)}; uint64_t before = tried[i_]; tried[i_] = now_; nd_t r = node_reading(&N, now_, E[i_].msg, (const uint8_t[64]){0}, &a, 0);
        if (r == ND_OK) { starve = 0; acct[acc] = N.g.last; if (now_ < N.g.last) now_ = N.g.last; seqev[acc] = (uint32_t)i_; acc++; i_++; } else if (r == ND_FULL) { full++; fulls++; now_ += 5; starve++;  } else if (r == ND_DUP) { if (acc == i_) { (void)before; acct[acc] = stored((uint32_t)acc + 1u); seqev[acc] = (uint32_t)i_; acc++; } i_++; }   /* stored before the cut, acknowledgement lost */
    }
    /* every reading in exactly one batch, batches contiguous, roots correct */
    uint32_t want = 1, K = 0; double X = 0;
    for (uint32_t id = 1; id < MAXR && led[id].have; id++) { close_t *c = &led[id].c; assert(c->first == want && c->last >= c->first); merkle_t m; merkle_init(&m); for (uint32_t q = c->first; q <= c->last; q++) merkle_add(&m, E[seqev[q - 1]].msg, MSG); uint8_t h[32]; merkle_root(&m, h); assert(!memcmp(h, c->root, 32)); for (uint32_t q = c->first; q <= c->last; q++) X += (double)(when[id] - acct[q - 1]); want = c->last + 1; K++; }
    assert(want == (uint32_t)nE + 1u && acc == nE); 
    /* independent balance rule in exact ticks on the acceptance times */
    double S = 0; long kb = 0; { uint64_t e = 0, W = 0; for (int j = 0; j < nE; j++) { if (W) { uint64_t dt = acct[j] - acct[j - 1], q = e >= beta ? 0 : (beta - e + W - 1) / W; if (q < dt) { kb++; S += 1 + (double)(e + W * q) / beta; e = 0; W = 0; } else e += W * dt; } W++; } uint64_t q = e >= beta ? 0 : (beta - e + W - 1) / W; kb++; S += 1 + (double)(e + W * q) / beta; }   /* the gateway does not know that the trace has ended */
    static double f[MAXR]; f[0] = 0; for (int j = 1; j <= nE; j++) { double e = 0; f[j] = 1e300; for (int i = j; i >= 1; i--) { e += (double)(acct[j - 1] - acct[i - 1]); if (e > 60. * beta) break; double v = f[i - 1] + 1 + e / beta; if (v < f[j]) f[j] = v; } }
    double C = K + X / beta, B = S + G_CREDIT + (extra + nE) / beta;
#if G_RENEW
    B += (double)(kb / G_RENEW) * G_CREDIT;
#endif
    assert(C <= B + full * 2 + 1e-9); if (C / f[nE] > worst) worst = C / f[nE]; o->K = (int)K; o->ops = ops; o->torn = N.torn; o->bound = (double)resub; return crashes;
}
int main(int argc, char **argv)
{
    int n = argc > 1 ? atoi(argv[1]) : 120; long two = argc > 2 ? atol(argv[2]) : 200000; uint32_t beta = argc > 3 ? (uint32_t)atoi(argv[3]) : 5000; if (argc > 4) lag = (uint32_t)atoi(argv[4]); long stride = argc > 5 ? atol(argv[5]) : 1; nE = n; uint64_t t = 0; if (argc > 6) s += 0x9E3779B97F4A7C15ull * (uint64_t)atol(argv[6]); uint32_t ep[8] = {0};
    for (int i = 0; i < n; i++) { t += rnd() % 5 ? rnd() % 300 : rnd() % 9000; E[i].t = t; memset(E[i].msg, 0, MSG); uint32_t id = rnd() % 8; E[i].msg[0] = (uint8_t)id; ep[id]++; memcpy(E[i].msg + 2, &ep[id], 4); uint32_t v = rnd(); memcpy(E[i].msg + 6, &v, 4); }
    res_t r; uint64_t s0 = s; int c = run(beta, -1, -1, 0, &r); assert(c == 0); long tot = r.ops; int K0 = r.K; long runs = 0, tornseen = 0, res = 0; printf("readings %d batches %d flash operations %ld\n", n, K0, tot);
    for (int m = 0; m < 3; m++) for (long k = m % stride; k < tot; k += stride) { s = s0 + (uint64_t)k * 7919u + 1u; c = run(beta, k, -1, m, &r); assert(c >= 0 && c <= 1); runs += c == 1; tornseen += r.torn > 0; res += r.bound > 0; }
    printf("single cuts %ld all recovered; runs with a torn record %ld; runs with a repeated transaction %ld\n", runs, tornseen, res); long r2 = 0;
    for (long k = 0; k < two; k++) { s = s0 + 0x9E3779B97F4A7C15ull * (uint64_t)(k + 1); if (!s) s = 1; long a = rnd() % tot, b = rnd() % (rnd() % 2 ? 100 : 3000); c = run(beta, a, b, (int)(rnd() % 3), &r); assert(c >= 0); r2 += c >= 2; }
    printf("double cuts %ld of %ld all recovered; worst cost ratio %.3f; log-full events %ld\n", r2, two, worst, fulls); return 0;
}
