#include "crypto.h"
#include "monocypher-ed25519.h"
bool reading_ok(const uint8_t sig[64], const uint8_t pk[32], const uint8_t *msg, size_t n) { return crypto_ed25519_check(sig, pk, msg, n) == 0; }
