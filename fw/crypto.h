#ifndef CRYPTO_H
#define CRYPTO_H
#include <stdint.h>
#include <stddef.h>
#include <stdbool.h>
typedef struct { uint32_t h[8]; uint8_t buf[64]; uint32_t n; uint64_t len; } sha256_t;
void sha256_init(sha256_t *s); void sha256_update(sha256_t *s, const void *p, size_t n); void sha256_final(sha256_t *s, uint8_t out[32]);
void keccak256(const uint8_t *in, size_t n, uint8_t out[32]);
/* streaming Merkle tree: memory is one hash per level, not one per reading */
#define MK_LEVELS 23
typedef struct { uint8_t node[MK_LEVELS][32]; uint32_t n; } merkle_t;
void merkle_init(merkle_t *m); void merkle_add(merkle_t *m, const uint8_t *msg, size_t len); void merkle_root(const merkle_t *m, uint8_t out[32]);
bool tx_init(const uint8_t key[32]);            /* secp256k1 context in static memory */
size_t tx_anchor(uint8_t *out, uint64_t nonce, const uint8_t to[20], uint64_t chain, const uint8_t root[32], uint64_t t0, uint64_t t1, uint32_t count);
bool reading_ok(const uint8_t sig[64], const uint8_t pk[32], const uint8_t *msg, size_t n);
#endif
