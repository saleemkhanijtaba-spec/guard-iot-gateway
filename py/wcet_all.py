"""WCET of scheduler and advisor for 0, 1 and 2 flash wait states."""
import sys, os, json; HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); from wcet import Wcet
B = {'advisor_arrive': [16, 29], 'advisor_propose': [29]}; o = {f'bin{w}': (lambda m: {f: m.wcet(f) for f in ('b_guard', 'b_timer', 'b_advisor')})(Wcet(HERE + '/../build/bench_m3.elf', B, wait=w)) for w in (0, 1, 2)}
json.dump(o, open(HERE + '/../results/wcet_wait.json', 'w'), indent=1); print(json.dumps(o))
