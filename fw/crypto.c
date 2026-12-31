#include "crypto.h"
#include <string.h>
static const uint32_t K[64] = {0x428a2f98,0x71374491,0xb5c0fbcf,0xe9b5dba5,0x3956c25b,0x59f111f1,0x923f82a4,0xab1c5ed5,0xd807aa98,0x12835b01,0x243185be,0x550c7dc3,0x72be5d74,0x80deb1fe,0x9bdc06a7,0xc19bf174,0xe49b69c1,0xefbe4786,0x0fc19dc6,0x240ca1cc,0x2de92c6f,0x4a7484aa,0x5cb0a9dc,0x76f988da,0x983e5152,0xa831c66d,0xb00327c8,0xbf597fc7,0xc6e00bf3,0xd5a79147,0x06ca6351,0x14292967,0x27b70a85,0x2e1b2138,0x4d2c6dfc,0x53380d13,0x650a7354,0x766a0abb,0x81c2c92e,0x92722c85,0xa2bfe8a1,0xa81a664b,0xc24b8b70,0xc76c51a3,0xd192e819,0xd6990624,0xf40e3585,0x106aa070,0x19a4c116,0x1e376c08,0x2748774c,0x34b0bcb5,0x391c0cb3,0x4ed8aa4a,0x5b9cca4f,0x682e6ff3,0x748f82ee,0x78a5636f,0x84c87814,0x8cc70208,0x90befffa,0xa4506ceb,0xbef9a3f7,0xc67178f2};
#define R(x,n) (((x) >> (n)) | ((x) << (32 - (n))))
static void block(uint32_t *h, const uint8_t *p)
{
    uint32_t w[16], s[8]; for (int i = 0; i < 16; i++) w[i] = (uint32_t)p[4*i] << 24 | (uint32_t)p[4*i+1] << 16 | (uint32_t)p[4*i+2] << 8 | p[4*i+3];
    memcpy(s, h, 32);
    for (int i = 0; i < 64; i++) {
        if (i >= 16) { uint32_t a = w[(i+1)&15], b = w[(i+14)&15]; w[i&15] += (R(a,7)^R(a,18)^(a>>3)) + w[(i+9)&15] + (R(b,17)^R(b,19)^(b>>10)); }
        uint32_t t1 = s[7] + (R(s[4],6)^R(s[4],11)^R(s[4],25)) + ((s[4]&s[5])^(~s[4]&s[6])) + K[i] + w[i&15];
        uint32_t t2 = (R(s[0],2)^R(s[0],13)^R(s[0],22)) + ((s[0]&s[1])^(s[0]&s[2])^(s[1]&s[2]));
        s[7]=s[6]; s[6]=s[5]; s[5]=s[4]; s[4]=s[3]+t1; s[3]=s[2]; s[2]=s[1]; s[1]=s[0]; s[0]=t1+t2; }
    for (int i = 0; i < 8; i++) h[i] += s[i];
}
void sha256_init(sha256_t *s) { static const uint32_t H[8] = {0x6a09e667,0xbb67ae85,0x3c6ef372,0xa54ff53a,0x510e527f,0x9b05688c,0x1f83d9ab,0x5be0cd19}; memcpy(s->h, H, 32); s->n = 0; s->len = 0; }
void sha256_update(sha256_t *s, const void *v, size_t n)
{ const uint8_t *p = v; s->len += n; while (n) { size_t k = 64 - s->n; if (k > n) k = n; memcpy(s->buf + s->n, p, k); s->n += (uint32_t)k; p += k; n -= k; if (s->n == 64) { block(s->h, s->buf); s->n = 0; } } }
void sha256_final(sha256_t *s, uint8_t out[32])
{ uint64_t b = s->len * 8; s->buf[s->n++] = 0x80; if (s->n > 56) { memset(s->buf + s->n, 0, 64 - s->n); block(s->h, s->buf); s->n = 0; }
  memset(s->buf + s->n, 0, 56 - s->n); for (int i = 0; i < 8; i++) s->buf[56 + i] = (uint8_t)(b >> (56 - 8*i)); block(s->h, s->buf);
  for (int i = 0; i < 32; i++) out[i] = (uint8_t)(s->h[i/4] >> (24 - 8*(i%4))); }

#define RL(x,n) (((x) << (n)) | ((x) >> (64 - (n))))
void keccak256(const uint8_t *in, size_t n, uint8_t out[32])
{
    static const uint64_t RC[24] = {1,0x8082,0x800000000000808aULL,0x8000000080008000ULL,0x808b,0x80000001,0x8000000080008081ULL,0x8000000000008009ULL,0x8a,0x88,0x80008009,0x8000000a,0x8000808b,0x800000000000008bULL,0x8000000000008089ULL,0x8000000000008003ULL,0x8000000000008002ULL,0x8000000000000080ULL,0x800a,0x800000008000000aULL,0x8000000080008081ULL,0x8000000000008080ULL,0x80000001,0x8000000080008008ULL};
    static const uint8_t rot[24] = {1,3,6,10,15,21,28,36,45,55,2,14,27,41,56,8,25,43,62,18,39,61,20,44}, pi[24] = {10,7,11,17,18,3,5,16,8,21,24,4,15,23,19,13,12,2,20,14,22,9,6,1};
    uint64_t a[25] = {0}; uint8_t b[136];
    for (;;) { size_t k = n < 136 ? n : 136; bool last = n < 136; memset(b, 0, 136); memcpy(b, in, k); if (last) { b[k] ^= 1; b[135] ^= 0x80; }
        for (int i = 0; i < 17; i++) { uint64_t x = 0; for (int j = 7; j >= 0; j--) x = x << 8 | b[8*i+j]; a[i] ^= x; }
        for (int r = 0; r < 24; r++) { uint64_t c[5], t;
            for (int i = 0; i < 5; i++) c[i] = a[i]^a[i+5]^a[i+10]^a[i+15]^a[i+20];
            for (int i = 0; i < 5; i++) { t = c[(i+4)%5] ^ RL(c[(i+1)%5], 1); for (int j = 0; j < 25; j += 5) a[j+i] ^= t; }
            t = a[1]; for (int i = 0; i < 24; i++) { int j = pi[i]; uint64_t u = a[j]; a[j] = RL(t, rot[i]); t = u; }
            for (int j = 0; j < 25; j += 5) { for (int i = 0; i < 5; i++) c[i] = a[j+i]; for (int i = 0; i < 5; i++) a[j+i] ^= ~c[(i+1)%5] & c[(i+2)%5]; }
            a[0] ^= RC[r]; }
        if (last) break; in += k; n -= k; }
    for (int i = 0; i < 32; i++) out[i] = (uint8_t)(a[i/8] >> (8*(i%8)));
}

static void node(uint8_t *o, const uint8_t *l, const uint8_t *r) { sha256_t s; uint8_t p = 1; sha256_init(&s); sha256_update(&s, &p, 1); sha256_update(&s, l, 32); sha256_update(&s, r, 32); sha256_final(&s, o); }
void merkle_init(merkle_t *m) { m->n = 0; }
void merkle_add(merkle_t *m, const uint8_t *msg, size_t len)
{ uint8_t h[32], p = 0; sha256_t s; sha256_init(&s); sha256_update(&s, &p, 1); sha256_update(&s, msg, len); sha256_final(&s, h);
  unsigned l = 0; for (uint32_t k = m->n; (k & 1u) && l < MK_LEVELS - 1; k >>= 1, l++) node(h, m->node[l], h); memcpy(m->node[l], h, 32); m->n++; }
void merkle_root(const merkle_t *m, uint8_t out[32])
{ uint8_t e[32], h[32], two = 2; sha256_t s; sha256_init(&s); sha256_update(&s, &two, 1); sha256_final(&s, e); bool have = false; uint32_t n = m->n, cap = 1; unsigned l = 0;
  while (cap < n) cap <<= 1;
  if (n == cap) { while ((1u << l) < n) l++; memcpy(out, m->node[l], 32); return; }
  for (; (1u << l) < cap; l++) { if (have) { if (n >> l & 1u) node(h, m->node[l], h); else node(h, h, e); } else if (n >> l & 1u) { node(h, m->node[l], e); have = true; } node(e, e, e); }
  memcpy(out, h, 32); }
