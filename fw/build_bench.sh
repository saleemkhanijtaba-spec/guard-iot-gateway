#!/usr/bin/env bash
set -e; cd "$(dirname "$0")"; M=../ext/Monocypher/src; S=../ext/secp256k1; mkdir -p ../build
SF="-DECMULT_WINDOW_SIZE=2 -DCOMB_BLOCKS=2 -DCOMB_TEETH=5 -DENABLE_MODULE_RECOVERY=1 -DUSE_EXTERNAL_DEFAULT_CALLBACKS=1"
for c in m0plus m3 m4; do F=""; [ $c = m4 ] && F="-mfpu=fpv4-sp-d16 -mfloat-abi=hard"
 for v in ""; do X=""
  arm-none-eabi-gcc -mcpu=cortex-$c -mthumb $F -O2 -w -ffunction-sections -fdata-sections -fstack-usage $X $SF -I$M -I$M/optional -I$S/include -I$S -T bench.ld -nostartfiles -Wl,--gc-sections \
   $(for f in b_init b_guard b_timer b_advisor b_direct b_direct_adv b_bal b_fab b_leaf b_root b_verify b_txinit b_tx; do echo -Wl,-u,$f; done) \
   bench.c guard.c advisor.c direct.c crypto.c tx.c reading.c $M/monocypher.c $M/optional/monocypher-ed25519.c $S/src/secp256k1.c $S/src/precomputed_ecmult.c $S/src/precomputed_ecmult_gen.c --specs=nano.specs --specs=nosys.specs -lm -dumpdir ../build/$c$v- -o ../build/bench_$c$v.elf 2>&1 | grep -vE 'warning|in function|not implemented' || true; done; done
