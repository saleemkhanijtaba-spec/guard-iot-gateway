"""guardcfg: design automation for the gateway.
Input: processor clock, flash wait states, sensors, reporting period, beta, longest outage.  Output: feasibility, worst-case response times, memory, flash lifetime,
the extra terms of the cost bound, and a header with which the firmware is built.   usage: config_tool.py [--header SENSORS PERIOD BETA OUTAGE FILE]"""
import json, math, os, sys; HERE = os.path.dirname(os.path.abspath(__file__)); R = HERE + '/../results/'
N = json.load(open(R + 'ops_n.json')); W = json.load(open(R + 'wcet_wait.json'))
FLASH = dict(chip=(140e-6, 80e-3, 1e4, 0.), serial=(3e-3 / 29 * 2, 400e-3, 1e5, 1.28e-6))      # seconds per word and per 4 KiB sector, erase cycles, extra seconds per word read: on-chip flash of an STM32F103 (maxima); serial NOR (maxima, a record may touch two pages)
REC, CLO, DON, SEC = 29, 23, 3, 1024             # words of journal records and of a sector
REPLAY = 110; GUARD_RAM = 88; CREDIT = 20                               # sizeof(guard_t)
MISC, ISR, CONS = 12000, 600, 2.6                # cycles of one core job outside the listed operations; tick interrupt; largest cycles per instruction
wf = lambda w: W[f'bin{w}']['b_guard'] / W['bin0']['b_guard']                       # slow-down by wait states, from the path analysis of the scheduler
def cost(clock_hz=25e6, wait=0, board=False):
    """seconds per operation: upper cycle counts of the Cortex-M3, or the emulated board (128 ns per instruction)"""
    if board: f = 128e-9; return dict({k: N[k] * f for k in ('verify', 'leaf', 'root', 'tx')}, guard=822 * f, advisor=3003 * f, misc=MISC * f, isr=ISR / 2 * f, scan=60 * f, replay=REPLAY * f)
    f = wf(wait) / clock_hz; return dict({k: N[k + '_cycles'] * f for k in ('verify', 'leaf', 'root', 'tx')}, guard=W[f'bin{wait}']['b_guard'] / clock_hz, advisor=W[f'bin{wait}']['b_advisor'] / clock_hz, misc=MISC * CONS * f, isr=ISR * f, scan=60 * CONS * f, replay=REPLAY * CONS * f)
def plan(sensors=54, period=31.0, beta=600., tick=0.001, finality=1.0, sectors=16, outage=0., flash='chip', **kw):
    """every sensor may report at the same instant, once per period.  Tasks by priority: tick, receiver, core, uplink, verifier, advisor (no influence on the others)."""
    WORD, ERASE, CYC, READ = FLASH[flash]; c = cost(**kw); put = lambda w: w * WORD; nid = max(16, 2 ** math.ceil(math.log2(sensors))); sta = 13 + nid; opens = ERASE + put(sta)
    com = lambda n, o: min(n, 2 * (2 + math.sqrt(n * o / beta)) + CREDIT)               # most batches that n readings within any window of o seconds can cause (Theorem on flooding, window version)
    n_ = sensors * (outage + period) / period; use = SEC - sta - 2 * CLO; per = use / (REC + (CLO + DON) * com(n_, outage + period) / n_)      # readings per sector, batch records included
    if outage: sectors = max(4, math.ceil(n_ / per) + 2)
    close = c['root'] + put(CLO) + c['guard']; read = c['leaf'] + put(REC) + c['guard']
    job = 2 * close + read + opens + c['misc'] + put(DON)                         # C of the core task: late batch, reading, second batch, new sector, record of finality
    typ = close + read + opens / per + c['misc']                                  # its long-run demand per reading
    ut = c['isr'] / tick + sensors / period * c['isr'] * 2
    I = lambda r: math.ceil(r / tick) * c['isr'] + math.ceil(r / period) * sensors * 2 * c['isr']      # tick, and a receiver that handles one burst per period
    def fix(f, r=0.):                                                             # smallest solution of r = f(r)
        for _ in range(100000):
            n_ = f(r)
            if n_ - r < 1e-9 or n_ > 1e4: return n_
            r = n_
        return math.inf
    late = fix(lambda r: tick + job + I(r))
    up = c['tx'] + (c['scan'] + READ) * SEC * 2                                            # sign; the batch is found in the newest two sectors unless there is a backlog
    n = sensors; new = math.inf if ut >= 1 else fix(lambda r: I(r) + n * (c['verify'] + typ) + job + math.ceil(r / finality) * up)    # last reading of a burst
    util = ut + n / period * (c['verify'] + typ) + up / finality
    ram = dict(guard=GUARD_RAM, advisor=840, merkle=740, stacks=4 * (256 + 1024 + 1024 + 2048 + 256 + 128), queues=n * (4 + 8 + 96) + 64 + 12, sensor_table=4 * nid * 2, kernel=5720)
    boot = sectors * SEC * (c['replay'] + 2 * READ)                                   # recovery: two passes over the whole log
    life = CYC * sectors * per / (n / period) / 86400 / 365.25
    return dict(ok=bool(new <= period and util < 1), utilisation=util, core_job=job, lateness=late, recovery=boot, burst=new, uplink=fix(lambda r: up + 2 * job + I(r))                                  # the verifier cannot run meanwhile: at most the job in progress and one timer
               , verify=c['verify'], late_term=late / beta, wait_term=2 * new / beta, sectors=sectors, log_readings=int((sectors - 2) * per), log_kib=4 * sectors, ram=sum(ram.values()), ram_parts=ram, flash_years=life, nid=nid, op=c)
def largest(cap=512, **kw):                                                       # the sensor table of a STATE record must fit into a sector: at most 512 sensors
    return max([n for n in range(1, cap + 1) if plan(sensors=n, **kw)['ok']], default=0)
def header(p, sensors, beta): return f'#define NSENS {p["nid"]}u\n#define QVER {max(16, sensors)}u\n#define SEC_N {p["sectors"]}u\n'
if __name__ == '__main__':
    if sys.argv[1:2] == ['--header']: n, T, b, o = int(sys.argv[2]), *map(float, sys.argv[3:6]); p = plan(n, T, b, outage=o); assert p['ok'], 'not feasible'; open(sys.argv[6], 'w').write(header(p, n, b)); print(json.dumps(p)); sys.exit()
    import pandas as pd; rows = []
    for clk in (8, 25, 48, 72, 120, 168):
        for w in (0, 1, 2): p = plan(clock_hz=clk * 1e6, wait=w); m = largest(clock_hz=clk * 1e6, wait=w); q = plan(sensors=max(m, 1), clock_hz=clk * 1e6, wait=w); rows.append(dict(clock=clk, wait=w, ok=p['ok'], util=p['utilisation'], late_ms=1e3 * p['lateness'], verify_ms=1e3 * p['verify'], burst_s=p['burst'], max_sensors=m, ram_kib=q['ram'] / 1024))
    D = pd.DataFrame(rows); D.to_csv(R + 'config.csv', index=False); print(D.round(3).to_string()); print(json.dumps(plan(), indent=1)); print({(o, f): (lambda q: (q['log_kib'], round(q['flash_years'], 2), round(q['lateness'], 3), round(q['burst'], 1)))(plan(outage=o, flash=f)) for o in (600, 3600, 21600) for f in FLASH})
