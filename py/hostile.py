"""Random search for the most expensive guard step on the emulated Cortex-M3: random exchange rates, gaps and advice."""
import numpy as np
def search(e, fn, tries=400, steps=40):
    rng = np.random.default_rng(3); best = 0
    for _ in range(tries):
        B = int(2 ** rng.uniform(4, 29)); e.call('b_init', B); t = 0; adv = e.sym['adv']
        for _ in range(steps):
            g = int(min(2 ** rng.uniform(0, 31), 2 ** 30)) if rng.random() < .5 else int(rng.integers(0, 3 * B + 1)); t += g
            if fn == 'b_direct':
                if t >= 2 ** 32: break
                r = e.call(fn, t)
            else: e.write(adv, b''.join(int(x).to_bytes(4, 'little') for x in (rng.choice([1, 3, 2 ** 32 - 1]), rng.choice([int(2 ** rng.uniform(0, 31)), 2 ** 32 - 1]), int(2 ** rng.uniform(0, 31.9))))); r = e.call(fn, t & 0xFFFFFFFF, t >> 32)
            best = max(best, r['hi'])
    return int(best)
