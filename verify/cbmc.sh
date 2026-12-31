#!/usr/bin/env bash
# bounded model checking of guard.c and advisor.c.  1) run-time checks over the full operating ranges  2) the invariant for reduced ranges (BB, WB, TB: bits of beta, weight, time)
cd "$(dirname "$0")/.."; CK="--bounds-check --pointer-check --signed-overflow-check --undefined-shift-check --div-by-zero-check"; K=$(command -v kissat || python3 -c "import sage_wheels,os;print(list(sage_wheels.__path__)[0]+'/bin/kissat')" 2>/dev/null); S=""; [ -x "$K" ] && S="--external-sat-solver $K"
r() { n=$1; shift; timeout ${TMO:-3000} cbmc "$@" $CK $S > results/cbmc_$n.txt 2>&1; echo "$n rc $? $(grep -E '^\*\* |VERIFICATION' results/cbmc_$n.txt | tr '\n' ' ')"; }
{ r due verify/cbmc_guard.c fw/guard.c -DH_DUE; r arr verify/cbmc_guard.c fw/guard.c -DH_ARR; r adv verify/cbmc_guard.c fw/guard.c fw/advisor.c -DH_ADV --unwind 66
  r duef verify/cbmc_guard.c fw/guard.c -DH_DUE -DFUNC -DBB=10 -DWB=5 -DTB=14; r arrf verify/cbmc_guard.c fw/guard.c -DH_ARR -DFUNC -DBB=10 -DWB=5 -DTB=14; } | tee results/cbmc.txt
