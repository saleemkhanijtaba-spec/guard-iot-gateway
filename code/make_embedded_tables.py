"""results of the embedded experiments -> output/numbers_e.tex, output/figdata, output/tab"""
import os, sys, json, re; import numpy as np, pandas as pd
H = os.path.dirname(os.path.abspath(__file__)); R = H + '/../results/'; P = H + '/../output/'; FD = P + 'figdata/'; os.makedirs(FD, exist_ok=True); os.makedirs(P + 'tab', exist_ok=True); sys.path.insert(0, H + '/../py'); import config_tool as G
N = {}
def num(k, v, f=',.0f'): assert k.isalpha(), k; N['e' + k] = format(v, f) if not isinstance(v, str) else v
def dat(n, d): d.to_csv(FD + n + '.dat', sep=' ', index=False, float_format='%.6g')
def tab(n, L): open(P + f'tab/{n}.tex', 'w').write('\n'.join(L))
# equivalence
e = pd.read_csv(R + 'equiv.csv'); num('EqSim', e.sim.mean(), '.4f'); num('EqC', e['sync'].mean(), '.4f'); num('EqLag', e.lag.mean(), '.4f'); num('EqNo', e.none.mean(), '.4f'); num('EqMax', (e.sim - e['sync']).abs().max(), '.4f'); num('EqHo', e.hostile.mean(), '.3f'); num('EqIv', e.worst.max(), '.1f'); num('EqRuns', 4 * len(e)); assert e.worst.max() <= 20 + 1e-6
# timing
t = pd.read_csv(R + 'emb_timing.csv'); a = t.groupby(['core', 'variant', 'part']).agg(n=('n', 'mean'), lo=('lo', 'mean'), hi=('hi', 'mean'), mx=('mx', 'max')); W = json.load(open(R + 'wcet.json')); WW = json.load(open(R + 'wcet_wait.json')); w = pd.read_csv(R + 'emb_worst.csv').set_index('variant'); c = pd.read_csv(R + 'emb_crypto.csv').set_index(['core', 'op'])
g = lambda v, p, k, core='m3': a.loc[(core, v, p), k]
for nm, v, p in (('Gb', 'int-bin', 'guard'), ('Gd', 'double', 'guard'), ('Ai', 'int', 'advisor'), ('Ad', 'double', 'advisor'), ('Bal', 'BAL', 'guard'), ('Fab', 'FAB', 'guard')):
    for k in ('lo', 'hi', 'mx', 'n'): num(nm + k, g(v, p, k))
num('SpGuard', g('double', 'guard', 'lo') / g('int-bin', 'guard', 'hi'), '.1f'); num('SpAdv', g('double', 'advisor', 'lo') / g('int', 'advisor', 'hi'), '.1f')
num('WSb', max(w.worst_seen['int'], g('int-bin', 'guard', 'mx')))
for k, x in enumerate(('', 'i', 'ii')): num('WGb' + x, WW[f'bin{k}']['b_guard']); num('WAdv' + x, WW[f'bin{k}']['b_advisor'])
if 1:
    num('WSd', w.worst_seen['double'])
num('GMf', a.loc[('m4', 'int-bin', 'guard'), 'n']); num('GMx', a.loc[('m0plus', 'int-bin', 'guard'), 'n'] / a.loc[('m3', 'int-bin', 'guard'), 'n'], '.1f')
for o, s in (('verify', 'Ver'), ('tx', 'Tx'), ('leaf', 'Leaf'), ('root', 'Root')): num(s + 'lo', c.loc[('m3', o), 'lo'] / 1e3, ',.0f'); num(s + 'hi', c.loc[('m3', o), 'hi'] / 1e3, ',.0f'); num(s + 'st', c.loc[('m3', o), 'stack'])
num('StG', c.loc[('m3', 'guard'), 'stack']); num('StA', c.loc[('m3', 'advisor'), 'stack']); ops = json.load(open(R + 'ops_n.json')); num('VerMs', ops['verify_cycles'] / 25e3, ',.0f'); num('VerMl', c.loc[('m3', 'verify'), 'lo'] / 1e6, '.1f'); num('VerMh', c.loc[('m3', 'verify'), 'hi'] / 1e6, '.1f'); num('ShareG', .005 + 100 * (WW['bin0']['b_guard'] + WW['bin0']['b_advisor']) / c.loc[('m3', 'verify'), 'lo'], '.2f')
D = [('FAB trigger', g('FAB', 'guard', 'lo'), g('FAB', 'guard', 'hi')), ('BAL trigger', g('BAL', 'guard', 'lo'), g('BAL', 'guard', 'hi')), ('guard', g('int-bin', 'guard', 'lo'), g('int-bin', 'guard', 'hi')), ('guard, double', g('double', 'guard', 'lo'), g('double', 'guard', 'hi')), ('advisor', g('int', 'advisor', 'lo'), g('int', 'advisor', 'hi')), ('advisor, double', g('double', 'advisor', 'lo'), g('double', 'advisor', 'hi'))] + [(n, c.loc[('m3', o), 'lo'], c.loc[('m3', o), 'hi']) for n, o in (('hash one reading', 'leaf'), ('Merkle root', 'root'), ('sign transaction', 'tx'), ('verify reading', 'verify'))]
dat('cycles', pd.DataFrame([dict(y=-i, lo=l, hi=h, mid=(l * h) ** .5, em=(l * h) ** .5 - l, ep=h - (l * h) ** .5) for i, (_, l, h) in enumerate(D)]))
m = pd.read_csv(R + 'emb_memory.csv').set_index(['core', 'part']); num('CdG', m.loc[('m3', 'guard'), 'code']); num('CdA', m.loc[('m3', 'advisor'), 'code']); num('CdD', m.loc[('m3', 'direct'), 'code']); num('RmG', m.loc[('m3', 'guard'), 'ram']); num('RmA', m.loc[('m3', 'advisor'), 'ram']); num('RmT', m.loc[('m3', 'guard'), 'ram'] + m.loc[('m3', 'advisor'), 'ram']); num('RmM', m.loc[('m3', 'merkle'), 'ram'])
# image size without the test input and the emulated flash
fz = json.load(open(R + 'fw_sections.json')); sz = fz['sections']
tr = fz['trace']; fl = fz['flash']; ro = sum(v for k, v in sz.items() if k not in ('.bss', '.pd', '.noinit')); rw = sum(sz.get(k, 0) for k in ('.pd', '.data', '.bss', '.noinit')) - fl; pad = 32768 - max(1, fz['pf'])
num('ImF', (ro - tr) / 1024); num('ImR', rw / 1024); print(sz, tr, fl)
# design space
d = pd.read_csv(R + 'dse.csv'); q = d[d.kind == 'credit']; dat('dse_c', q[['value', 'ratio', 'hostile']]); q = q.set_index('value'); k = d[d.kind == 'tick']; dat('dse_t', k[['value', 'ratio', 'worst']]); num('CrdA', q.ratio[1], '.3f'); num('CrdB', q.ratio[20], '.3f'); num('CrdC', q.hostile[20], '.2f'); num('CrdD', q.hostile[1000], '.2f'); num('Ta', k.ratio.iloc[2], '.3f'); num('Tb', k[k.value == 1].ratio.iloc[0], '.3f'); num('Tc', k[k.value == 10].ratio.iloc[0], '.3f')
M0, I0 = G.MISC, G.ISR; G.MISC, G.ISR = 2 * M0, 2 * I0; num('AlR', 1e3 * G.plan()['lateness']); num('AlN', G.largest(clock_hz=25e6)); G.MISC, G.ISR = M0, I0
# response times
r = pd.read_csv(R + 'rta.csv'); num('RtN', len(r)); num('RtLoN', int((r.loop == 1).sum())); num('RtSm', int((r.beta <= 13).sum())); num('RtOk', int(r.service_ok.sum())); r['tw'] = r.wait_pred / r.wait_s; num('RtLo', 100 * (r.tw.min() - 1)); num('RtHi', 100 * (r.tw.max() - 1)); num('RtSound', int(((r.wait_pred >= r.wait_s) & (r.job_pred >= r.job_ms) & (r.late_pred >= r.late_ms) & (r.up_pred >= r.up_ms)).sum())); num('RtJob', r.job_ms.max()); num('RtJobP', r.job_pred.max()); num('RtLate', r.late_ms.max()); num('RtLateP', r.late_pred.max()); z = r[r.sensors <= 64]; q = z[z.loop == 0].merge(z[z.loop == 1], on=['sensors', 'beta']); num('RtLoop', 1e3 * (q.wait_s_x - q.wait_s_y).abs().max())
z = r[(r.beta == 30) & (r.loop == 0)].sort_values('ratio_rcv').iloc[-1]; num('RtRcv', z.ratio_rcv, '.0f'); num('RtRcvx', r[r.beta == 2].ratio_rcv.max(), '.0f'); num('RtOwn', z.ratio_own, '.2f'); num('RtSn', int(z.sensors)); r['t'] = r.period; dat('rta', r.groupby('sensors')[['wait_s', 'wait_pred']].max().reset_index())
f = pd.read_csv(R + 'config.csv')
for w_ in (0, 1, 2): dat(f'cfg_{w_}', f[f.wait == w_][['clock', 'max_sensors']])
f = f.set_index(['clock', 'wait']); num('MxA', f.max_sensors[(25, 0)]); num('MxB', f.max_sensors[(25, 1)]); num('MxC', f.max_sensors[(8, 0)]); num('MxE', f.max_sensors[(168, 2)]); num('MxRam', f.ram_kib.max()); num('MsA', G.largest(clock_hz=25e6, flash='serial'))
p = G.plan(); o = p['op']; num('PlU', 100 * p['utilisation']); num('PlL', 1e3 * p['lateness']); num('PlB', p['burst'], '.1f'); num('PlDays', p['flash_years'] * 365.25); q = G.plan(outage=3600., flash='serial'); num('PlKib', q['log_kib']); num('PlYears', q['flash_years'], '.0f'); num('PlLs', 1e3 * q['lateness']); num('PlRec', q['recovery'], '.1f')
tab('tasks_body', [f"tick & interrupt & {1e3 * o['isr']:.3f} & 1\\,ms timer & allowance \\\\", f"receiver & 6 & {2e3 * o['isr']:.3f} & reading & allowance \\\\", f"core & 5 & {1e3 * p['core_job']:.1f} & verified reading, timer & WCET, data sheet, largest seen \\\\", f"uplink & 3 & {1e3 * (o['tx'] + o['scan'] * 2048):.1f} & closed batch & search, largest of 100 signatures \\\\", f"verifier & 2 & {1e3 * o['verify']:.1f} & reading & largest of 300 checks \\\\", f"advisor & 1 & {1e3 * o['advisor']:.3f} & accepted reading & WCET \\\\"])
# faults
RW_ = pd.read_csv(R + 'fw_rand.csv').query('protected == 0').service_ok; f = pd.read_csv(R + 'fw_faults.csv'); L = []; yn = lambda v: 'yes' if v else 'no'; sil = []
for k in f.fault.unique():
    P_ = f[(f.fault == k) & (f.protected == 1)]; y = f[(f.fault == k) & (f.protected == 0)].iloc[0]; x = P_[P_.after == 20].iloc[0]; why = []
    if not y.service_ok: why = ['reset or stop' if isinstance(y.fatal, str) and len(y.fatal) else 'hang'] if not y.end else (['budget wrong'] if not y.budget_ok else []) + (['journal lost'] if not y.log_ok else []) + (['key read'] if y.leak else []) + (['forged messages'] if y.rogue > 0 else [])
    if y.end and not y.service_ok and y.rogue == 0 and not (isinstance(y.fatal, str) and y.fatal): sil.append(k)
    if y.end and isinstance(y.fatal, str) and y.fatal: why = ['reset'] + why
    L.append(f"{k} & {'removed' if x.removed else 'runs on'} & {int(P_.service_ok.sum())} of {len(P_)} & {P_.ratio.max():.2f} & {(yn(y.service_ok) if k != 'random memory writes' else f'{int(RW_.sum())} of {len(RW_)}')} & {', '.join(why) if why else ('hang, reset or corrupted transaction' if k == 'random memory writes' else '--')} \\\\")
tab('faults_body', L); z = f[f.fault != 'none']; pr = z[z.protected == 1]; assert pr.service_ok.all(), pr[~pr.service_ok.astype(bool)]; num('FaN', z.fault.nunique()); num('FaPr', len(pr)); num('FaU', int((~z[(z.protected == 0)].service_ok.astype(bool)).sum()) + int(z[(z.protected == 0) & (z.fault == 'random memory writes')].service_ok.iloc[0] and not RW_.all())); num('FaRx', pr.ratio.max(), '.2f'); assert (pr.cost <= pr.bal + 20.1).all(); num('FaDep', f[(f.fault == 'privileged pointers in valid calls') & (f.protected == 0)].ratio.iloc[0], '.1f'); num('FaRd', int(f.readings.max()))
W_ = {'writes the budget': 'the overwritten budget', 'erases the journal': 'the erased journal', 'reads the signing key': 'the exposed signing key', 'random memory writes': 'some random writes', 'privileged pointers in valid calls': 'the misled kernel call', 'asks the kernel for privileges': 'the raised privileges'}; sl = [W_.get(k, k) for k in sil]
num('FaSil', (f"{ {1: 'One', 2: 'Two', 3: 'Three', 4: 'Four', 5: 'Five', 6: 'Six'}[len(sl)]} of them ({', '.join(sl)}) leave no trace during operation and show only in the final check.") if sl else '')
z = pd.read_csv(R + 'fw_rand.csv'); assert z[z.protected == 1].service_ok.sum() == 10; num('FaRand', 10 - int(z[z.protected == 0].service_ok.sum()))
z = pd.read_csv(R + 'adv_prio.csv').set_index(['prio', 'loop']); num('PrA', z.ratio_rcv[(2, False)], '.2f'); num('PrB', z.ratio_rcv[(2, True)], '.2f'); num('PrC', z.ratio_rcv[(1, True)], '.2f')
# scenarios
s = pd.read_csv(R + 'fw_scen.csv'); L = []; assert s.service_ok.all()
for _, x in s.iterrows(): L.append(f"{x.scenario} & {x.stored:,} & {int(x.sig_bad):,} & {int(x.refused):,} & {int(x.batches)} & {x.ratio:.2f} & {x.ratio_rcv:.2f} & {x.acc_max / 1e3:.1f} \\\\")
tab('scen_body', L); z_ = s.set_index('scenario').loc['serial flash, outage, 10 resets']; num('SrL', json.load(open(R + 'restart_margin.json'))['late_s'], '.1f'); num('SrT', z_.late_max / 1e3, '.1f'); num('SrM', json.load(open(R + 'restart_margin.json'))['left_s'], '.0f'); num('ScN', len(s)); num('ScOw', s.set_index('scenario').acc_max['same, log sized by tool'] / 1e3, '.1f'); print(s[['scenario','acc_max','wait_max','ratio','ratio_rcv']]); q = s.set_index('scenario'); num('ScBown', q.ratio_own.iloc[1], '.2f'); num('ScBk', int(q.batches.iloc[1])); num('ScJw', q.loc['junk, bursts of 50'].acc_max / 1e3, '.0f'); num('RtTerm', q.stored.iloc[1] * p['lateness'] / 60, '.0f'); num('ScA', q.ratio.iloc[0], '.2f'); num('ScArcv', q.ratio_rcv.iloc[0], '.2f'); num('ScB', q.ratio.iloc[1], '.2f'); num('ScBrcv', q.ratio_rcv.iloc[1], '.2f'); x = q.loc['30 sudden resets']; num('FlA', q.cost['random advice after 600'] / q.bal['random advice after 600'], '.2f'); num('FlB', q.cost['endless loop after 600'] / q.bal['endless loop after 600'], '.2f'); num('SrW', q.acc_max['serial flash, outage, 10 resets'] / 1e3, '.1f'); num('SrB', q.boot_ms['serial flash, outage, 10 resets'] / 1e3, '.1f'); num('RsN', int(x.resets)); num('RsR', int(x.stored)); num('RsC', x.ratio, '.2f'); num('Boot', s.boot_ms.iloc[0])
# crash campaign
T = open(R + 'crash.txt').read(); A, B = T.split('workload B'); x = [int(v.replace(',', '')) for v in re.findall(r'single cuts (\d+)', T)]; y = [int(v) for v in re.findall(r'double cuts (\d+)', T)]; num('CrA', x[0]); num('CrB', x[1]); num('CrC', y[0]); num('CrD', y[1]); num('CrT', sum(x[:2]) + sum(y[:2])); o = re.findall(r'worst cost ratio ([\d.]+)', T); num('CrRa', float(o[0]), '.2f'); num('CrRb', float(o[1]), '.1f')
sd = re.findall(r'seeded fault (\S+): exit (\d+)', T); num('SdN', len(sd)); sd = {k: int(v) for k, v in sd}
RT = open(R + 'crash_rand.txt').read() if os.path.exists(R + 'crash_rand.txt') else ''
for k in list(sd):
    if re.search(rf'^{k} .* detected', RT, re.M) and 'NOT' not in re.search(rf'^{k} .*', RT, re.M).group(0): sd[k] = 1
und = [k for k, v in sd.items() if v == 0]; num('SdF', sum(v != 0 for v in sd.values())); num('SdU', len(und)); m_ = re.search(r'^ok configurations (\d+) runs \[(\d+), (\d+)\] all recovered', RT, re.M)
num('CrRand', f'The same holds for {int(m_.group(2)) + int(m_.group(3)):,} further runs with {m_.group(1)} random combinations of log size, threshold and finality delay, with a cut at every 37th flash operation or a random pair of cuts.' if m_ else ''); num('CrT', sum(x[:2]) + sum(y[:2]) + (int(m_.group(2)) + int(m_.group(3)) if m_ else 0))
NM = {'no-spare-sector': 'the final check of the reserved sector', 'erase-too-early': 'a second check before an erase', 'erase-on-volatile-fact': 'the durability of finality before an erase', 'reading-tied-to-close-only': 'the batch of a reading'}
num('SdText', f"{ {1: 'One seeded fault', 2: 'Two seeded faults', 3: 'Three seeded faults'}[len(und)]} (removing {', '.join(NM[k] for k in und)}) escaped every workload, so the campaign gives no evidence that {'this rule is' if len(und) == 1 else 'these rules are'} needed." if und else 'All seeded faults were detected.')
t_ = open(R + 'redundant.txt').read(); assert set(re.findall(r'second check (\d+)', t_)) == {'0'} and set(re.findall(r'durable (\d+)', t_)) == {'0'} and sd['no-reserve-at-all']; num('SdRed', f"The first is backed by an earlier check, and removing both is detected. The other two never decided anything in {sum(map(int, re.findall(r'openings (\d+)', t_))):,} sector openings of an instrumented journal, because a reading is accepted only if the next sector can be erased.")
z = pd.read_csv(R + 'endtoend.csv'); z = z[z.cpu == '25 MHz'].groupby('policy').ratio.mean(); num('EeG', z['GUARD'], '.3f'); num('EeB', z['BAL'], '.3f'); num('EeF', z['FAB'], '.3f')
# proofs
z = json.load(open(R + 'prove.json')); assert all(v['result'] == 'proved' for v in z); num('PrN', len(z))
t_ = lambda n: (lambda x: (x, re.search(r'\*\* 0 of (\d+) failed', x)))(open(R + f'cbmc_{n}.txt').read())
for n in ('due', 'arr', 'adv', 'duef', 'arrf'): assert 'VERIFICATION SUCCESSFUL' in t_(n)[0], n
num('CbN', int(t_('due')[1][1]) + int(t_('arr')[1][1])); num('CbA', int(t_('adv')[1][1])); t_ = open(R + 'exhaust.txt').read(); num('ExA', int(re.search(r'exhaustive states (\d+)', t_)[1]) / 1e6); num('ExB', int(re.search(r'random states (\d+)', t_)[1]) / 1e6); num('ExC', int(re.search(r'random runs (\d+)', t_)[1]) / 1e6); num('ExW', float(re.search(r'balance rule ([\d.]+)', t_)[1]), '.1f')
# energy: MCU at the datasheet maximum of 37 mA, 3.3 V, 72 MHz, with a factor 1.5 for flash wait states
nj = 3.3 * 37e-3 / 72e6; wf = WW['bin2']['b_guard'] / WW['bin0']['b_guard']; num('EnNj', 1e9 * nj, '.2f'); ev = ops['verify_cycles'] * nj * wf; es = (WW['bin2']['b_guard'] + WW['bin2']['b_advisor']) * nj; num('EnVer', 1e3 * ev, '.1f'); num('EnS', 1e6 * es, '.0f'); num('EnTx', 1e3 * (ops['tx_cycles'] + ops['root_cycles']) * nj * wf, '.1f')
r = pd.read_csv(R + 'radios2.csv'); q = r[r.radio == 'NB-IoT early release'].groupby('policy')[['mJ_per_reading', 'expo']].mean(); d_ = q.mJ_per_reading['BAL'] - q.mJ_per_reading['GUARD']; num('EnRa', 100 * d_ / q.mJ_per_reading['BAL'], '.1f'); num('EnTa', 100 * d_ / (q.mJ_per_reading['BAL'] + 1e3 * ev), '.1f'); assert abs(d_ / q.mJ_per_reading['BAL']) < .01; w_ = r[r.radio == 'NB-IoT early release'].pivot_table(index='trace', columns='policy', values=['mJ_per_reading', 'expo']); num('EnXa', (w_['expo'].GUARD / w_['expo'].BAL).mean(), '.2f'); num('EnIn', 100 * (w_['mJ_per_reading'].GUARD['INTEL'] / w_['mJ_per_reading'].BAL['INTEL'] - 1), '.0f'); print(q)
q = r[(r.radio == 'NB-IoT early release') & r.trace.isin(['MEDELLIN', 'MILAN', 'CAIRO', 'KYOTO'])].pivot_table(index='trace', columns='policy', values=['mJ_per_reading', 'expo']); num('EnHe', 100 * ((q.mJ_per_reading['GUARD'] / q.mJ_per_reading['BAL']).mean() - 1), '.0f'); num('EnHx', (q.expo['GUARD'] / q.expo['BAL']).mean(), '.2f'); print(q)
r = r[(r.policy == 'GUARD')]; L = []
for nm in ('LTE handset (2012)', 'NB-IoT default timers', 'LTE-M (profiler)', 'NB-IoT early release'):
    v = r[r.radio == nm]; m_ = v.mJ_per_reading; L.append(f"{nm.replace(' (2012)', '').replace(' (profiler)', '')} & {v.E_a.iloc[0]:.2f} & {m_.min():.1f}--{m_.max():,.0f} & {100 * es * 1e3 / m_.min():.2f} & {100 * ev * 1e3 / m_.max():.1f}--{100 * ev * 1e3 / m_.min():.0f} \\\\")
tab('energy_body', L); m_ = r.mJ_per_reading.min(); num('EnMin', m_, '.1f'); num('EnShare', 100 * es * 1e3 / m_, '.2f')
# live ledger
L = []
for sc in ('plain', 'cut', 'validator'):
    if os.path.exists(R + f'live_{sc}.json'):
        x = json.load(open(R + f'live_{sc}.json')); assert '--draft' in sys.argv or x['service_ok'] and x['on_chain'] == x['batches'] == x['next_id'], x; L.append(f"{ {'plain': 'no fault', 'cut': 'uplink cut for 60 s', 'validator': 'one validator killed'}[sc]} & {x['stored']} & {x['batches']} & {x['sent']} & {x['on_chain']} & {x['final_s']:.1f} & {x['ratio']:.2f} \\\\")
tab('live_body', L)
open(P + 'numbers_e.tex', 'w').write('\n'.join(f'\\newcommand{{\\{k}}}{{{v}}}' for k, v in N.items())); json.dump(N, open(R + 'numbers_e.json', 'w'), indent=1); print(len(N), N)
