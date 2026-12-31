#!/usr/bin/env bash
set -e; cd "$(dirname "$0")/.."; M=ext/Monocypher/src; S=ext/secp256k1; SF="-DECMULT_WINDOW_SIZE=2 -DCOMB_BLOCKS=2 -DCOMB_TEETH=5 -DENABLE_MODULE_RECOVERY=1 -DUSE_EXTERNAL_DEFAULT_CALLBACKS=1"
gcc -O2 -Wall -Wextra -DG_STATS -shared -fPIC -o host/run.so host/run.c fw/guard.c fw/advisor.c
gcc -O2 -w -shared -fPIC $SF -I$M -I$M/optional -I$S/include -I$S -o host/crypto.so fw/crypto.c fw/tx.c fw/reading.c $M/monocypher.c $M/optional/monocypher-ed25519.c $S/src/secp256k1.c $S/src/precomputed_ecmult.c $S/src/precomputed_ecmult_gen.c
U=$(python3 -c "import unicorn,os;print(os.path.dirname(unicorn.__file__))"); gcc -O2 -shared -fPIC -I$U/include host/emu.c -o host/emu.so -L$U/lib -l:libunicorn.so.2 -Wl,-rpath,$U/lib
