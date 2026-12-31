#!/usr/bin/env bash
# counts how often two journal rules decide anything: the second check before a sector is opened, and finality that is known but not yet in flash
set -e; cd "$(dirname "$0")/.."; mkdir -p build
python3 - <<'P'
def r(s, a, b): assert s.count(a) == 1, a; return s.replace(a, b)
s = open('fw/node.c').read()
s = r(s, "if (!can_erase(n, s)) return false;\n    fl_erase", "nc_open++; if (!can_erase(n, s)) { nc_fail++; return false; }\n    fl_erase"); s = r(s, "n->s.done_id = id; if (room", "n->s.done_id = id; if (n->dur_done + 1u != id) nc_vol++; if (room")
s = r(s, "return can_erase(n, next_of(s)) && open_next(n);", "if (!can_erase(n, next_of(s))) { nc_spare++; return false; } return open_next(n);")
i = s.index('\n', s.index('#include')) + 1; open('build/node_count.c', 'w').write(s[:i] + 'long nc_open, nc_fail, nc_vol, nc_spare;\n' + s[i:])
P
python3 - <<'P'
s = open('host/crash.c').read(); a = 'log-full events %ld\\n", r2, two, worst, fulls);'; assert s.count(a) == 1
open('build/crash_count.c', 'w').write(s.replace(a, a + ' extern long nc_open, nc_fail, nc_vol, nc_spare; printf("sector openings %ld refused by the second check %ld finality not durable %ld refused by the reserve %ld\\n", nc_open, nc_fail, nc_vol, nc_spare);'))
P
gcc build/crash_count.c build/node_count.c fw/guard.c fw/crypto.c -w -O2 -Ifw -DSEC_N=3u -o build/cc3
for a in "150 300 5000 3 37" "220 300 300000 6 37" "260 300 30000000 6 97" "260 300 100 100 97" "200 300 20 60 97"; do ./build/cc3 $a | tail -1; done
