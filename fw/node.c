#include "node.h"
#include <string.h>
#define MAGIC 0xA5000000u
enum { T_STATE = 1, T_READ = 2, T_CLOSE = 3, T_DONE = 4 };
#define WL(T) ((uint32_t)(sizeof(T) / 4u))
static uint32_t crc32w(const uint32_t *p, uint32_t n)
{ static const uint32_t T[16] = {0,0x1db71064,0x3b6e20c8,0x26d930ac,0x76dc4190,0x6b6b51f4,0x4db26158,0x5005713c,0xedb88320,0xf00f9344,0xd6d6a3e8,0xcb61b38c,0x9b64c2b0,0x86d3d2d4,0xa00ae278,0xbdbdf21c};
  uint32_t c = ~0u; for (uint32_t i = 0; i < n; i++) { c ^= p[i]; for (int k = 0; k < 8; k++) c = (c >> 4) ^ T[c & 15u]; } return ~c; }
static uint32_t len_of(uint32_t type) { return type == T_STATE ? WL(state_t) : type == T_READ ? WL(rec_t) : type == T_CLOSE ? WL(close_t) : type == T_DONE ? 1u : 0u; }

/* record: header, body, checksum over both; the checksum is written last */
static void put(node_t *n, uint32_t type, const void *body)
{
    uint32_t w[2u + WL(rec_t) + WL(state_t)], L = len_of(type), a = n->sec * SEC_WORDS + n->pos; w[0] = MAGIC | type << 16 | L; memcpy(w + 1, body, L * 4u); w[1 + L] = crc32w(w, 1u + L);
    for (uint32_t i = 0; i < L + 2u; i++) fl_write(a + i, w[i]);
    n->pos += L + 2u;
}
/* next record of a sector; returns its type, 0 at the end, 15 for a torn record, 14 for a torn header */
static uint32_t get(uint32_t sec, uint32_t *pos, const uint32_t **body)
{
    const uint32_t *p = fl_ptr(sec * SEC_WORDS + *pos);
    while (*pos < SEC_WORDS && *p == 0) { p++; ++*pos; }                             /* voided word */
    if (*pos + 2u > SEC_WORDS) return 0;
    if (p[0] == ~0u) return 0;
    uint32_t type = p[0] >> 16 & 15u, L = p[0] & 0xFFFFu;
    if ((p[0] & 0xFFF00000u) != MAGIC || !len_of(type) || L != len_of(type) || *pos + L + 2u > SEC_WORDS) return 14;
    fl_read(L + 2u); *pos += L + 2u; if (crc32w(p, 1u + L) != p[1 + L]) return 15; *body = p + 1; return type;
}
/* a sector may be erased only if every batch with a record in it is final, and finality is already stored in flash */
static bool can_erase(const node_t *n, uint32_t s) { return !n->live[s] || n->maxid[s] <= n->dur_done; }
static uint32_t cur_id(const node_t *n) { return n->s.next_id ? n->s.next_id : 1u; }
static uint32_t next_of(uint32_t s) { return (s + 1u) % SEC_N; }
static bool open_next(node_t *n)
{
    uint32_t s = next_of(n->sec); if (!can_erase(n, s)) return false;
    fl_erase(s); n->sec = s; n->pos = 0; n->live[s] = true; n->maxid[s] = 0; n->s.epoch++; put(n, T_STATE, &n->s); n->dur_done = n->s.done_id; return true;
}
/* CLOSE and DONE records may use the spare sector; readings may not, so a batch can always be closed and finalised */
static bool room(node_t *n, uint32_t type) { return n->pos + len_of(type) + 2u <= SEC_WORDS || open_next(n); }
static bool room_read(node_t *n)
{
    uint32_t s = next_of(n->sec); if (!can_erase(n, s)) return false;
    if (n->pos + WL(rec_t) + 2u <= SEC_WORDS) return true;
    return can_erase(n, next_of(s)) && open_next(n);
}

static void save(snap_t *c, const guard_t *g) { c->slo = (uint32_t)g->s; c->shi = (uint32_t)((uint64_t)g->s >> 32); c->as = (uint32_t)g->As; c->ws = g->Ws; c->tlo = (uint32_t)g->last; c->thi = (uint32_t)(g->last >> 32);
#if G_RENEW
    c->kr = g->kr;
#endif
}
static void load(guard_t *g, const snap_t *c) { g->s = (int64_t)((uint64_t)c->shi << 32 | c->slo); g->As = c->as; g->Ws = c->ws; g->last = (uint64_t)c->thi << 32 | c->tlo;
#if G_RENEW
    g->kr = c->kr;
#endif
}

static void admit(node_t *n, uint64_t t, const uint8_t *msg, const advice_t *adv, uint32_t *dB)
{ if (!n->g.W) { n->t0 = t; merkle_init(&n->mk); } if (guard_arrive(&n->g, t, 1, adv)) n->due = true; if (dB) *dB = n->g.dB; n->g.dB = 0; merkle_add(&n->mk, msg, MSG); n->t1 = t; }

void node_boot(node_t *n, uint32_t beta, uint64_t now)
{
    memset(n, 0, sizeof *n); uint32_t order[SEC_N], ep[SEC_N], m = 0, tornhdr = SEC_WORDS; const uint32_t *b;
    for (uint32_t s = 0; s < SEC_N; s++) { uint32_t p = 0; if (get(s, &p, &b) == T_STATE) { state_t st; memcpy(&st, b, sizeof st); uint32_t k = m++; while (k && ep[k - 1] > st.epoch) { ep[k] = ep[k - 1]; order[k] = order[k - 1]; k--; } ep[k] = st.epoch; order[k] = s; } }
    guard_init(&n->g, beta, 0); (void)now;                  /* time starts at the first record */
    if (!m) { n->sec = SEC_N - 1u; open_next(n); return; }                          /* factory-new flash */
    { uint32_t p = 0; get(order[m - 1], &p, &b); memcpy(&n->s, b, sizeof n->s); }     /* newest complete state */
    for (uint32_t k = 0; k < m; k++) {                                               /* pass 1: replay the log */
        uint32_t s = order[k], p = 0, ty, cur = 1; n->live[s] = true;
        while ((ty = get(s, &p, &b))) {
            if (ty == T_STATE) { state_t st; memcpy(&st, b, sizeof st); cur = st.next_id ? st.next_id : 1u; }
            else if (ty == T_READ) { rec_t r; memcpy(&r, b, sizeof r); if (cur > n->maxid[s]) n->maxid[s] = cur; if (r.seq >= n->s.next_seq) n->s.next_seq = r.seq + 1u;
                uint32_t id = (r.msg[0] | (uint32_t)r.msg[1] << 8) % NSENS, e; memcpy(&e, r.msg + 2, 4); if (e > n->s.seen[id]) n->s.seen[id] = e; }
            else if (ty == T_CLOSE) { close_t c; memcpy(&c, b, sizeof c); cur = c.id + 1u; if (c.id > n->maxid[s]) n->maxid[s] = c.id; if (c.id >= n->s.next_id) { n->s.next_id = c.id + 1u; n->s.closed_seq = c.last; n->s.g = c.g; } }
            else if (ty == T_DONE) { if (b[0] > n->s.done_id) n->s.done_id = b[0]; }
            else { n->torn++; if (ty == 14) { if (k == m - 1u) tornhdr = p; p = SEC_WORDS; } } }
        if (k == m - 1u) { n->sec = s; n->pos = p; } }
    n->dur_done = n->s.done_id;
    if (n->s.next_id > 1u) load(&n->g, &n->s.g);                                       /* guard state after the last commit; the pending readings are replayed below */
    advice_t safe = {UINT32_MAX, UINT32_MAX, beta};
    for (uint32_t k = 0; k < m; k++) { uint32_t p = 0, ty; while ((ty = get(order[k], &p, &b)) && ty != 14) if (ty == T_CLOSE && b[0] == n->s.done_id + 1u) n->find = order[k]; else if (ty == T_READ) { rec_t r; memcpy(&r, b, sizeof r);  /* pass 2: pending readings */
        if (r.seq > n->s.closed_seq) { uint64_t t = (uint64_t)r.thi << 32 | r.tlo; t = guard_stamp(&n->g, t); admit(n, t, r.msg, &safe, 0); } } }
    /* a torn header word is voided (flash bits may always be cleared), so the sector stays usable */
    if (tornhdr < SEC_WORDS) { n->pos = tornhdr; fl_write(n->sec * SEC_WORDS + n->pos, 0); n->pos++; }
}
uint64_t node_deadline(const node_t *n) { return n->due ? n->g.last : guard_deadline(&n->g); }
static bool close_batch(node_t *n, uint64_t t)
{
    if (!room(n, T_CLOSE)) return false;
    guard_commit(&n->g, t); close_t c; c.id = cur_id(n); c.first = n->s.closed_seq + 1u; c.last = n->s.next_seq - 1u;
    c.t0lo = (uint32_t)n->t0; c.t0hi = (uint32_t)(n->t0 >> 32); c.t1lo = (uint32_t)n->t1; c.t1hi = (uint32_t)(n->t1 >> 32); save(&c.g, &n->g); merkle_root(&n->mk, c.root);
    if (c.id > n->maxid[n->sec]) n->maxid[n->sec] = c.id;
    put(n, T_CLOSE, &c); n->last = c; n->s.next_id = c.id + 1u; n->s.closed_seq = c.last; n->s.g = c.g; n->due = false; return true;
}
bool node_poll(node_t *n, uint64_t now) { if (!n->g.W) return false; if (now < n->g.last) now = n->g.last; uint64_t d = node_deadline(n); if (d > now) return false; return close_batch(n, now); }
nd_t node_reading(node_t *n, uint64_t t, const uint8_t msg[MSG], const uint8_t sig[64], const advice_t *adv, uint32_t *dB)
{
    uint32_t id = msg[0] | (uint32_t)msg[1] << 8, e; if (id >= NSENS) return ND_BAD; memcpy(&e, msg + 2, 4); if (e <= n->s.seen[id]) return ND_DUP;    /* replayed or repeated */
    if (n->g.W && node_deadline(n) < t && !close_batch(n, t)) return ND_FULL;
    if (!room_read(n)) { if (n->g.W) close_batch(n, t); return ND_FULL; }               /* log full: close early, sensor retries */
    t = guard_stamp(&n->g, t);                                                          /* never before the last event, even if the clock lags after a restart; always after the last commit */
    rec_t r; r.seq = n->s.next_seq + (n->s.next_seq == 0); r.tlo = (uint32_t)t; r.thi = (uint32_t)(t >> 32); memcpy(r.msg, msg, MSG); memcpy(r.sig, sig, 64);
    if (cur_id(n) > n->maxid[n->sec]) n->maxid[n->sec] = cur_id(n);
    put(n, T_READ, &r); n->s.next_seq = r.seq + 1u; n->s.seen[id] = e; admit(n, t, msg, adv, dB); return ND_OK;
}
bool node_find(uint32_t id, uint32_t *hint, close_t *c)
{ const uint32_t *b; for (uint32_t k = 0; k < SEC_N; k++) { uint32_t s = (*hint + k) % SEC_N, p = 0, ty; if (get(s, &p, &b) != T_STATE) continue; while ((ty = get(s, &p, &b)) && ty != 14) if (ty == T_CLOSE && b[0] == id) { memcpy(c, b, sizeof *c); *hint = s; return true; } } return false; }
void node_done(node_t *n, uint32_t id)
{   /* losing this record is harmless: after a restart the same transaction is sent again and found final */
    if (id != n->s.done_id + 1u) return;
    n->s.done_id = id; if (room(n, T_DONE)) { put(n, T_DONE, &id); n->dur_done = id; }
}
