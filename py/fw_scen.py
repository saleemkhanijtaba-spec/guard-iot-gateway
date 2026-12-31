"""Firmware scenarios on the emulated board: recorded traffic, forged signatures, a flooding key holder, other thresholds."""
import sys, os; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); from fw_run import *; import pandas as pd; from config_tool import plan, header
def cfg(n, T, b, o): return header(plan(n, T, b, outage=o), n, b)
S = {'recorded, $\\beta=600$': ('--minutes', 60, '--beta', 600), 'recorded, $\\beta=60$': ('--minutes', 60, '--beta', 60), 'recorded, $\\beta=3600$': ('--minutes', 60, '--beta', 3600),
     'forged, 1 per reading': ('--minutes', 20, '--beta', 600, '--forge', 1), 'forged, 3 per reading': ('--minutes', 20, '--beta', 600, '--forge', 3),
     'junk, 2 per reading': ('--minutes', 20, '--beta', 600, '--flood', 2), 'junk, bursts of 50': ('--minutes', 20, '--beta', 600, '--flood', 2, '--burst', 50), 'unknown sensors, 1 per reading': ('--minutes', 20, '--beta', 600, '--badid', 1)}
X_ = {'outage of 10 min': (('--minutes', 40, '--beta', 60), dict(defs=('-DOUTAGE_MS=600000u',))), 'same, log sized by tool': (('--minutes', 40, '--beta', 60), dict(defs=('-DOUTAGE_MS=600000u',), cfg=cfg(54, 31., 60., 600.))), '30 sudden resets': (('--minutes', 40, '--beta', 600), dict(defs=('-DRESETS=30u',))),
      'random advice after 600': (('--minutes', 40, '--beta', 600), dict(defs=('-DFAULT=1', '-DAFTER=600u'))), 'endless loop after 600': (('--minutes', 40, '--beta', 600), dict(defs=('-DFAULT=2', '-DAFTER=600u'))),
      'serial flash, outage, 10 resets': (('--minutes', 40, '--beta', 60), dict(defs=('-DOUTAGE_MS=600000u', '-DRESETS=10u', '-DT_WORD_US=207u', '-DT_ERASE_US=400000u', '-DT_READ_NS=1280u'), cfg=header(plan(54, 31., 60., outage=3600., flash='serial'), 54, 60.)))}
r = many([((f's{i}', a), dict(tmo=1500)) for i, a in enumerate(S.values())] + [((f'x{i}', a), dict(tmo=1500, **k)) for i, (a, k) in enumerate(X_.values())], 3)
for n, x in zip([*S, *X_], r): x['scenario'] = n
D = pd.DataFrame(r); D.to_csv(J + '/results/fw_scen.csv', index=False); print(D[['scenario', 'service_ok', 'readings', 'stored', 'refused', 'sig_bad', 'batches', 'tx', 'cost', 'bal', 'ratio', 'ratio_rcv', 'late_max', 'closed_max', 'acc_max', 'job_max', 'wait_max', 'up_max', 'qhw', 'adv_used', 'stale', 'drop_evt', 'full', 'resets', 'boot_ms', 'fatal']].to_string())
def fw_sizes(p):
    """section sizes, trace input, flash image and size of the aligned function section, for the memory table"""
    from elftools.elf.elffile import ELFFile
    f = ELFFile(open(p, 'rb')); y = [(q.name, q['st_size']) for x in f.iter_sections() if x.name == '.symtab' for q in x.iter_symbols()]
    return dict(sections={x.name: x['sh_size'] for x in f.iter_sections() if x['sh_flags'] & 2}, trace=sum(z for n, z in y if n.startswith('tr_')), flash=sum(z for n, z in y if n == 'flash'), pf=next((x['sh_size'] for x in f.iter_sections() if x.name == '.pf'), 32768))
if os.path.exists(J + '/build/s0/fw.elf'): json.dump(fw_sizes(J + '/build/s0/fw.elf'), open(J + '/results/fw_sections.json', 'w'), indent=1)
