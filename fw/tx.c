#include "crypto.h"
#include <string.h>
#include <secp256k1.h>
#include <secp256k1_recovery.h>
#include <secp256k1_preallocated.h>
static uint64_t ctxmem[64]; static secp256k1_context *ctx; static uint8_t sk[32];
void secp256k1_default_illegal_callback_fn(const char *s, void *d) { (void)s; (void)d; }
void secp256k1_default_error_callback_fn(const char *s, void *d) { (void)s; (void)d; for (;;) ; }
bool tx_init(const uint8_t key[32]) { if (secp256k1_context_preallocated_size(SECP256K1_CONTEXT_NONE) > sizeof ctxmem) return false; ctx = secp256k1_context_preallocated_create(ctxmem, SECP256K1_CONTEXT_NONE); memcpy(sk, key, 32); return secp256k1_ec_seckey_verify(ctx, sk); }
static size_t rint_(uint8_t *o, uint64_t v) { uint8_t b[8]; int k = 0; for (int i = 7; i >= 0; i--) { uint8_t x = (uint8_t)(v >> (8*i)); if (k || x) b[k++] = x; } if (k == 1 && b[0] < 0x80) { o[0] = b[0]; return 1; } o[0] = (uint8_t)(0x80 + k); memcpy(o + 1, b, (size_t)k); return (size_t)k + 1; }
static size_t rbytes(uint8_t *o, const uint8_t *p, size_t n) { if (n < 56) { o[0] = (uint8_t)(0x80 + n); memcpy(o + 1, p, n); return n + 1; } o[0] = 0xb8; o[1] = (uint8_t)n; memcpy(o + 2, p, n); return n + 2; }
static size_t rlist(uint8_t *o, const uint8_t *p, size_t n) { if (n < 56) { o[0] = (uint8_t)(0xc0 + n); memmove(o + 1, p, n); return n + 1; } o[0] = 0xf8; o[1] = (uint8_t)n; memmove(o + 2, p, n); return n + 2; }
static void u256(uint8_t *o, uint64_t v) { memset(o, 0, 32); for (int i = 0; i < 8; i++) o[31 - i] = (uint8_t)(v >> (8*i)); }
size_t tx_anchor(uint8_t *out, uint64_t nonce, const uint8_t to[20], uint64_t chain, const uint8_t root[32], uint64_t t0, uint64_t t1, uint32_t count)
{
    uint8_t d[132], b[260], pre[270], h[32]; keccak256((const uint8_t *)"anchor(bytes32,uint64,uint64,uint32)", 36, h); memcpy(d, h, 4); memcpy(d + 4, root, 32); u256(d + 36, t0); u256(d + 68, t1); u256(d + 100, count);
    size_t n = 0; n += rint_(b + n, nonce); n += rint_(b + n, 0); n += rint_(b + n, 200000); n += rbytes(b + n, to, 20); n += rint_(b + n, 0); n += rbytes(b + n, d, 132);
    size_t m = n; m += rint_(b + m, chain); m += rint_(b + m, 0); m += rint_(b + m, 0); size_t k = rlist(pre, b, m); keccak256(pre, k, h);
    secp256k1_ecdsa_recoverable_signature sg; uint8_t rs[64]; int rec = 0; if (!secp256k1_ecdsa_sign_recoverable(ctx, &sg, h, sk, 0, 0)) return 0;
    secp256k1_ecdsa_recoverable_signature_serialize_compact(ctx, rs, &rec, &sg); n += rint_(b + n, chain * 2 + 35 + (uint64_t)rec);
    for (int i = 0; i < 2; i++) { const uint8_t *p = rs + 32*i; size_t l = 32; while (l && !*p) { p++; l--; } if (l == 1 && *p < 0x80) b[n++] = *p; else n += rbytes(b + n, p, l); }
    return rlist(out, b, n);
}
