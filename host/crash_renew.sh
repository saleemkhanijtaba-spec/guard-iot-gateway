#!/usr/bin/env bash
# power cuts with automatic credit renewal: 1 anchor of credit, renewed after every 3 commits of the shadow; the renewal counter is part of the journal
cd "$(dirname "$0")/.."; for s in 3 4; do gcc host/crash.c fw/guard.c fw/crypto.c fw/node.c -w -O2 -DG_CREDIT=1u -DG_RENEW=3u -DSEC_N=${s}u -o build/crr$s; done
for a in "4 120 400" "4 200 2000" "3 60 100" "4 120 20000"; do set -- $a; ./build/crr$1 $2 2000 $3 10 7 1 | tail -2; done
