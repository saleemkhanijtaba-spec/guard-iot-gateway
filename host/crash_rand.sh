#!/usr/bin/env bash
# workload C: random log sizes, thresholds and finality lags; the same runs are used to look for the seeded faults that workloads A and B miss
cd "$(dirname "$0")/.."; B="host/crash.c fw/guard.c fw/crypto.c -w -O2"; N=${1:-60}
sed -n "/^python3 - <<'P'/,/^P$/p" host/crash_all.sh | bash
bld() { for s in 3 4; do gcc $B -DG_CREDIT=1u -Ifw $1 -DSEC_N=${s}u -o build/cr_$2_$s; done; }
bld fw/node.c ok; for m in no-spare-sector reading-tied-to-close-only erase-too-early erase-on-volatile-fact; do bld build/mut_$m.c $m; done
python3 - $N <<'P'
import subprocess, random, sys, json
random.seed(7); N = int(sys.argv[1]); out = []; tot = [0, 0]; worst = 0; import re
cfg = [(random.choice([3, 3, 4]), random.choice([60, 120, 200, 260]), random.choice([20, 100, 400, 2000, 20000, 300000]), random.choice([1, 3, 10, 30, 60, 100])) for _ in range(N)]
for m in ('ok', 'no-spare-sector', 'reading-tied-to-close-only', 'erase-too-early', 'erase-on-volatile-fact'):
    k = 0; ex = ''
    for q, (s, n, b, l) in enumerate(cfg):
        try: r = subprocess.run([f'build/cr_{m}_{s}', str(n), '800', str(b), str(l), '37', str(q + 1)], capture_output=True, text=True, timeout=400)
        except subprocess.TimeoutExpired: print('timeout', m, s, n, b, l); continue
        if m == 'ok':
            assert r.returncode == 0, (s, n, b, l, r.stderr[-300:]); g = re.findall(r'(?:single|double) cuts (\d+)', r.stdout); tot[0] += int(g[0]); tot[1] += int(g[1])
        elif r.returncode: k += 1; ex = ex or f'{(s, n, b, l)} {r.stderr.strip()[-110:]}'; break
    print(m, 'configurations', N, 'runs', tot, 'detected' if k else ('all recovered' if m == 'ok' else 'NOT detected'), ex, flush=True)
P
