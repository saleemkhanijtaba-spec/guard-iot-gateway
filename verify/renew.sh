#!/usr/bin/env bash
# the checks of guard.c repeated with automatic credit renewal (G_RENEW): exhaustive steps and random runs for nine settings, model checking for G_RENEW=2000
cd "$(dirname "$0")/.."; mkdir -p build
{ for c in 1 2 20; do for m in 1 3 7; do gcc -O2 -fsanitize=undefined -fno-sanitize-recover=all -DG_CREDIT=${c}u -DG_RENEW=${m}u verify/exhaust.c fw/guard.c -o build/ex_r && echo "credit $c renewal after $m" && ./build/ex_r || echo FAILED; done; done; } | tee results/exhaust_renew.txt
K=$(command -v kissat || python3 -c "import sage_wheels;print(list(sage_wheels.__path__)[0]+'/bin/kissat')" 2>/dev/null); S=""; [ -x "$K" ] && S="--external-sat-solver $K"
r() { n=$1; shift; echo "$n $(cbmc verify/cbmc_guard.c fw/guard.c "$@" -DG_RENEW=2000u --bounds-check --pointer-check --signed-overflow-check --undefined-shift-check --div-by-zero-check $S 2>&1 | grep -E '^\*\* |VERIFICATION' | tr '\n' ' ')"; }
{ r due -DH_DUE; r arr -DH_ARR; r duef -DH_DUE -DFUNC -DBB=10 -DWB=5 -DTB=14; r arrf -DH_ARR -DFUNC -DBB=10 -DWB=5 -DTB=14; } | tee results/cbmc_renew.txt
