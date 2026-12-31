#!/usr/bin/env bash
# power-cut campaign plus seeded faults that the campaign must detect
cd "$(dirname "$0")/.."; B="host/crash.c fw/guard.c fw/crypto.c -w -O2"; CR="-DG_CREDIT=2u"; mkdir -p build
gcc $B $CR fw/node.c -DSEC_N=4u -o host/crash4 && gcc $B fw/node.c -DSEC_N=4u -fsanitize=undefined -fno-sanitize-recover=all -o host/crash4u
python3 - <<'P'
s=open('fw/node.c').read(); M={'no-void-word':("if (tornhdr < SEC_WORDS) {","if (0) {"),
'no-checksum':("if (crc32w(p, 1u + L) != p[1 + L]) return 15;",""),
'no-reserve-at-all':("    uint32_t s = next_of(n->sec); if (!can_erase(n, s)) return false;\n    if (n->pos + WL(rec_t) + 2u <= SEC_WORDS) return true;\n    return can_erase(n, next_of(s)) && open_next(n);","    if (n->pos + WL(rec_t) + 2u <= SEC_WORDS) return true;\n    return open_next(n);"),
'no-spare-sector':("return can_erase(n, next_of(s)) && open_next(n);","return open_next(n);"),
'erase-too-early':("if (!can_erase(n, s)) return false;\n    fl_erase","fl_erase"),
'reading-tied-to-close-only':("if (cur_id(n) > n->maxid[n->sec]) n->maxid[n->sec] = cur_id(n);",""),
'erase-rule-removed':("{ return !n->live[s] || n->maxid[s]","{ return 1 || n->maxid[s]"),
'erase-on-volatile-fact':("n->maxid[s] <= n->dur_done; }","n->maxid[s] <= n->s.done_id; }"),
'budget-not-restored':("if (n->s.next_id > 1u) load(&n->g, &n->s.g);",""),
'no-replay-filter':("if (e <= n->s.seen[id]) return ND_DUP;","")}
for k,(a,b) in M.items(): assert s.count(a)==1,k; open(f'build/mut_{k}.c','w').write(s.replace(a,b))
P
for m in no-void-word no-checksum no-reserve-at-all no-spare-sector reading-tied-to-close-only erase-rule-removed erase-too-early erase-on-volatile-fact budget-not-restored no-replay-filter; do gcc $B $CR -DSEC_N=4u -Ifw build/mut_$m.c -o build/mut_$m; gcc $B -DSEC_N=3u -Ifw build/mut_$m.c -o build/mutp_$m; timeout 120 build/mut_$m 150 2000 > /tmp/o 2>&1; r=$?; [ $r = 0 ] && { timeout 200 build/mutp_$m 220 5000 300000 6 > /tmp/o 2>&1; r=$?; }; echo "seeded fault $m: exit $r $(grep -E 'Assert|livelock|twice|not final' /tmp/o | head -1 | cut -c1-130)"; done 2>/dev/null
gcc $B fw/node.c -DSEC_N=3u -o host/crash3
echo 'workload A: 16 KiB log, credit 2'; ./host/crash4 150 50000
echo 'workload B: 12 KiB log, credit 20, large batches, slow finality'; ./host/crash3 220 50000 300000 6
./host/crash4u 60 500
