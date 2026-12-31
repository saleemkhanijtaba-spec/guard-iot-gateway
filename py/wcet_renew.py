"""WCET of the guard with automatic credit renewal compiled in (G_RENEW=2000)."""
import sys, os, json, subprocess; HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); from wcet import Wcet
s = open(HERE + '/../fw/build_bench.sh').read().replace('X=""', 'X="-DG_RENEW=2000u"').replace('in m0plus m3 m4', 'in m3').replace('bench_$c$v.elf', 'benchr_$c$v.elf').replace('build/$c$v-', 'build/r$c$v-'); p = HERE + '/../fw/_r.sh'; open(p, 'w').write(s); subprocess.run(['bash', p], check=True); os.remove(p)
B = {'advisor_arrive': [16, 29], 'advisor_propose': [29]}; o = {f'bin{w}': (lambda m: {f: m.wcet(f) for f in ('b_guard', 'b_timer', 'b_advisor')})(Wcet(HERE + '/../build/benchr_m3.elf', B, wait=w)) for w in (0, 1, 2)}
json.dump(o, open(HERE + '/../results/wcet_renew.json', 'w'), indent=1); print(json.dumps(o))
