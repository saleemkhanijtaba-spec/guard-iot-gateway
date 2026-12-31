"""results/*.csv -> output/figdata/*.dat, output/tab/*.tex and output/numbers.tex."""
import os, sys, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np, pandas as pd
from exp_all import load, run, tune, opt, J
from guard import INF
from shadow import run_shadow
H = os.path.dirname(os.path.abspath(__file__)); R = H + '/../results/'; P = H + '/../output/'; FD = P + 'figdata/'; os.makedirs(FD, exist_ok=True); os.makedirs(P + 'tab', exist_ok=True)
TR = ['INTEL', 'AMPDS-E', 'AMPDS-W', 'MEDELLIN', 'MILAN', 'CAIRO', 'KYOTO']; POL = ['PER', 'FP', 'FC', 'AGE', 'FAB', 'RAP', 'BE', 'RND', 'HEDGE', 'BAL', 'GUARD']; B = [60, 600, 3600, 21600]
NUM = {}
def rd(n):
    d = pd.read_csv(R + n); return d[d.trace.isin(TR)] if 'trace' in d else d
def dat(n, d): d.to_csv(FD + n + '.dat', sep=' ', index=False, float_format='%.6g')
def num(k, v, f='.2f'): NUM[k] = format(v, f) if not isinstance(v, str) else v
h = pd.concat([rd('half.csv'), rd('random.csv'), rd('hedge.csv')]); m = h.pivot_table(index='beta', columns='policy', values='ratio')[POL].reset_index(); dat('beta', m)
g = h.groupby('policy').ratio
for p in POL: num('H' + p, g.mean()[p], '.3f'); num('Hx' + p, g.max()[p], '.2f')
W = {60: 'a', 600: 'b', 3600: 'c', 21600: 'd'}
for b in B:
    for p in ('GUARD', 'BAL', 'FAB'): num(f'H{p}{W[b]}', m[m.beta == b][p].iloc[0], '.3f')
DEV = ['INTEL', 'AMPDS-E', 'AMPDS-W']
for nm_, sel in (('de', h.trace.isin(DEV)), ('ho', ~h.trace.isin(DEV))):
    v = h[sel].groupby('policy').ratio.mean(); num('G' + nm_, v['GUARD'], '.3f'); num('B' + nm_, v['BAL'], '.3f'); num('F' + nm_, v['FAB'], '.3f')
hg = rd('hedge.csv').ratio; num('Hedge', hg.mean(), '.3f'); num('HedgeX', hg.max(), '.2f')

pv = h.pivot_table(index=['trace', 'beta'], columns='policy', values='ratio')
_d = [('AMPDS-E', 60), ('AMPDS-W', 60)]; _g = pv.BAL - pv.GUARD; num('ShareTwo', 100 * _g.loc[_d].sum() / _g.sum(), '.0f'); _r = pv.drop(_d)
for p in ('GUARD', 'FAB', 'BAL'): num('Ex' + p, _r[p].mean(), '.3f'); num('Med' + p, pv.loc['MEDELLIN'][p].mean(), '.3f')
_l = pv[pv.index.get_level_values('beta') >= 3600]; num('LgG', _l.GUARD.mean(), '.3f'); num('LgB', _l.BAL.mean(), '.3f'); _c = pv.loc[['MILAN', 'CAIRO', 'KYOTO']]; num('CaG', _c.GUARD.mean(), '.3f'); num('CaB', _c.BAL.mean(), '.3f'); _o = pv.groupby('trace')[['BAL', 'GUARD']].mean(); _o = _o.BAL - _o.GUARD; num('LooLo', min(_o.drop(q_).mean() for q_ in TR), '.3f'); num('LooHi', max(_o.drop(q_).mean() for q_ in TR), '.3f')
num('BalWorse', (pv.GUARD - pv.BAL).max(), '.3f'); num('Nset', len(pv), 'd')
_dv = _g[_g.index.get_level_values('trace').isin(DEV)].sum() / _g.sum(); num('ShareDev', 100 * _dv, '.0f')
pt = pv.groupby('trace')[['FAB', 'HEDGE', 'BAL', 'GUARD']].mean(); L = []
for q in TR: v = pt.loc[q]; L.append(f"{q} & {'dev.' if q in DEV else 'held out'} & " + ' & '.join(f'\\textbf{{{x:.3f}}}' if x <= v.min() + 5e-4 else f'{x:.3f}' for x in v) + ' \\\\')
open(P + 'tab/pertrace_body.tex', 'w').write('\n'.join(L))
for _t, _b, _n in (('INTEL', 600, 'I'), ('MEDELLIN', 60, 'M')):
    _v = h[(h.trace == _t) & (h.beta == _b)].set_index('policy')
    for _p in ('GUARD', 'BAL'): num('K' + _n + _p, _v.K[_p] / _v.span[_p] * 3600, '.1f'); num('E' + _n + _p, _v.expo[_p], '.0f')
c = rd('half_ci.csv'); _q = c[(c.policy == 'BAL') & (c.hi < -1e-9)]; num('LossBx', (-_q['diff']).max() if len(_q) else 0, '.3f')
for p in ('FAB', 'BAL', 'FC', 'AGE', 'FP', 'RAP'):
    q = c[c.policy == p]; w, l = int((q.lo > 1e-9).sum()), int((q.hi < -1e-9).sum()); num('Win' + p, w, 'd'); num('Loss' + p, l, 'd'); num('Tie' + p, len(q) - w - l, 'd')
for p in ('FAB', 'BAL'):
    q = c[c.policy == p].copy(); q['i'] = [B.index(int(b)) * 8 + TR.index(t) for t, b in zip(q.trace, q.beta)]; q['y'] = -q.i; q['em'] = q['diff'] - q.lo; q['ep'] = q.hi - q['diff']; dat('ci_' + p, q.sort_values('i')[['y', 'diff', 'em', 'ep']])
q = c[(c.policy == 'FAB')]; num('FabBest', (pv.GUARD - pv.FAB).max(), '.3f')
# main table
def cell(v, best, sec): s = f'{v:.3f}'; return f'\\textbf{{{s}}}' if v <= best + 5e-4 else (f'\\underline{{{s}}}' if v <= sec + 5e-4 else s)
ORI = {'PER': ('common practice \\cite{ethpi}', '--', 13), 'FP': ('\\cite{reno26}', '1', 12), 'FC': ('\\cite{sigagg}', '1', 9), 'AGE': ('max age', '1', 0), 'FAB': ('\\cite{fabric}', '2', 0), 'RAP': ('rate-adaptive', '1', 0), 'BE': ('\\cite{be17}', '0', 0), 'RND': ('\\cite{kkr}', '0', 0), 'HEDGE': ('after \\cite{harada26}', '0', 0), 'BAL': ('\\cite{dooly}', '0', 0), 'GUARD': ('this work', '0', 0)}
L = []
for p in POL:
    r = [f'{p}', ORI[p][0], ORI[p][1]]
    for b in (60, 3600):
        for t in TR:
            col = np.sort(pv.loc[(t, b)][POL].round(3).unique()); r.append(cell(pv.loc[(t, b)][p], col[0], col[1]))
    _m = np.sort(g.mean()[POL].round(3).unique()); r.append(cell(g.mean()[p], _m[0], _m[1])); L.append(' & '.join(r) + ' \\\\')
open(P + 'tab/main_body.tex', 'w').write('\n'.join(L))
q = rd('rolling2.csv'); x = q.pivot_table(index='beta', columns='policy', values='ratio')[[p for p in POL if p not in ('RND', 'HEDGE')]].reset_index(); dat('rolling', x)
for p in ('GUARD', 'BAL', 'FAB'): num('R' + p, q[q.policy == p].ratio.mean(), '.3f')
bx = []
for i, p in enumerate(('FP', 'AGE', 'FAB', 'BAL', 'GUARD')):
    v = q[q.policy == p].ratio; bx.append((i, *np.percentile(v, [5, 25, 50, 75, 95]), v.mean()))
dat('rollbox', pd.DataFrame(bx, columns='i p5 q1 med q3 p95 mean'.split()))
num('Nroll', len(q[q.policy == 'BAL']), 'd'); _q = q[~q.trace.isin(DEV)].groupby('policy').ratio.mean(); num('RhG', _q['GUARD'], '.3f'); num('RhB', _q['BAL'], '.3f'); num('RhF', _q['FAB'], '.3f')
t = pd.read_csv(R + 'transfer2.csv'); t = t[t.source.isin(TR) & t.target.isin(TR)]
for p in [p for p in POL if p not in ('RND', 'HEDGE')] + ['GUARD(FAB)']:
    v = np.sort(t[t.policy == p].ratio.values); k = p.replace('(FAB)', 'F'); num('T' + k, v.mean(), '.3f' if v.mean() < 5 else '.2f'); num('Tx' + k, v.max(), '.2f')
    dat('ecdf_' + k, pd.DataFrame(dict(x=np.r_[v[0], v], y=np.r_[0, np.arange(1, len(v) + 1) / len(v)])))
_h = ['MEDELLIN', 'MILAN', 'CAIRO', 'KYOTO']; _t = t[t.source.isin(_h) & t.target.isin(_h)]; _c = t[t.source.isin(_h[1:]) & t.target.isin(_h[1:])]
for p, k in (('FAB', 'FAB'), ('GUARD(FAB)', 'G'), ('BAL', 'BAL')): num('To' + k, _t[_t.policy == p].ratio.mean(), '.3f'); num('Th' + k, _c[_c.policy == p].ratio.mean(), '.3f')
for p in ('FAB', 'GUARD(FAB)'): num('Tm' + p.replace('(FAB)', 'F'), t[t.policy == p].ratio.median(), '.2f')
_m = t[t.policy == 'FAB'].merge(t[t.policy == 'BAL'], on=['source', 'target', 'beta']); num('TwFAB', 100 * (_m.ratio_x > _m.ratio_y).mean(), '.0f')
num('Ntrans', len(t[t.policy == 'BAL']), 'd')
a = rd('advice.csv'); z = a.groupby(['advice', 'guard']).agg(mean=('ratio', 'mean'), mx=('ratio', 'max')).reset_index()
bad = a[a.guard & (a.advice != 'learned')]; num('AdvMeanG', bad.ratio.mean(), '.3f'); num('AdvMaxG', bad.ratio.max(), '.2f'); num('AdvEx', a[a.guard].excess.max(), '.1f'); num('AdvIv', a[a.guard].interval.max(), '.1f'); assert a[a.guard].excess.max() <= 20 and a[a.guard].interval.max() <= 20 + 1e-6
for k, n in (('always', 'AdvAlways'), ('late', 'AdvLate'), ('huge count', 'AdvCount'), ('never', 'AdvNever')): v = z[(~z.guard) & (z.advice == k)]['mean'].iloc[0]; num(n, v, ',.0f')
l_ = a[(a.advice == 'learned') & a.guard]; num('ForcedL', int(l_.forced.sum()), ',d'); num('ForcedT', int(l_.K.sum()), ',d'); num('ForcedP', 100 * l_.forced.sum() / l_.K.sum(), '.1f')
_f = l_[l_.forced > 0]; num('ForcedD', 100 * ((_f.ratio - _f.bal).abs() / _f.bal).max() + .05, '.1f')
# guards compared, trained advisors, change of traffic
D = pd.read_csv(R + 'guards.csv'); own = D.source == D.target; D7 = D[D.target.isin(TR)]; ow = D7.source == D7.target; fm = lambda v: f'{v:.2f}' if v < 100 else f'{v:,.0f}'; GD = ['none', 'clamp', 'prefix', 'switch', 'shadow']
RW = [('fixed: always, never, late, 1000', D7.advisor.isin(['always', 'never', 'late', 'count1000'])), ('count or timeout tuned elsewhere', D7.advisor == 'fab'), ('trained elsewhere', D7.advisor.isin(['imitator', 'predictor']) & ~ow), ('trained on the same trace', D7.advisor.isin(['imitator', 'predictor']) & ow)]; L = []
for nm_, m_ in RW:
    q = D7[m_].groupby('guard').ratio.agg(['mean', 'max']); L += [nm_ + ''.join(f" & {q['mean'][g_]:.3f}" if q['mean'][g_] < 10 else f" & {q['mean'][g_]:,.0f}" for g_ in GD) + ' \\\\', '\\quad worst' + ''.join(f" & {fm(q['max'][g_])}" for g_ in GD) + ' \\\\']
open(P + 'tab/guards_body.tex', 'w').write('\n'.join(L)); q = D7[D7.guard == 'shadow']; assert q.excess.max() <= 20 + 1e-6 and q.interval.max() <= 20 + 1e-6
for k, m_ in (('Fb', D7.advisor == 'fab'), ('To', RW[2][1]), ('Ts', RW[3][1])):
    for g_, n_ in (('none', 'u'), ('shadow', 'g'), ('prefix', 'p'), ('switch', 'w'), ('clamp', 'c')): v = D7[m_ & (D7.guard == g_)].ratio; num('L' + k + n_, v.mean(), '.3f'); num('Lx' + k + n_, v.max(), '.2f')
for a_, n_ in (('imitator', 'Im'), ('predictor', 'Pr')): num('L' + n_, D7[(D7.advisor == a_) & ow & (D7.guard == 'shadow')].ratio.mean(), '.3f'); x = D[(D.advisor == a_) & (D.source == 'MEDELLIN, raw minutes') & (D.guard == 'shadow')]; num('Lr' + n_, x.ratio.mean(), '.3f'); num('Lm' + n_, D7[(D7.advisor == a_) & ow & (D7.target == 'MEDELLIN') & (D7.guard == 'shadow')].ratio.mean(), '.3f')
num('LrF', D[(D.advisor == 'FAB')].ratio.mean(), '.3f'); x = q[q.advisor.isin(['imitator', 'predictor'])]; x = x[x.source == x.target]; num('LsWorse', (x.ratio - x.bal).max(), '.3f')
Z = pd.read_csv(R + 'drift.csv'); Z['r1'] = Z.before / Z.bal_before; Z['r2'] = Z.after / Z.bal_after; g_ = Z.groupby(['guard']).agg(a=('r1', 'mean'), b=('r2', 'mean'), m=('r2', 'max')); num('DrA', 100 * (1 - g_.a['shadow']), '.0f'); num('DrU', g_.m['none'], '.2f'); num('DrG', g_.m['shadow'], '.2f'); num('DrX', (Z[Z.guard == 'shadow'].after - Z[Z.guard == 'shadow'].bal_after).max(), '.1f'); num('DrUm', g_.b['none'], '.2f'); num('DrGm', g_.b['shadow'], '.2f')
F = rd('flood2.csv'); num('TmG', F[(F.policy == 'GUARD') & (F['mode'] == 'timed') & (F.rho == 32)].ratio.mean(), '.2f'); num('TmB', F[(F.policy == 'BAL') & (F['mode'] == 'timed') & (F.rho == 32)].ratio.mean(), '.2f')
hz = F[(F.policy == 'GUARD') & (F['mode'] == 'timed')].groupby('rho').honest_expo.mean(); num('HonGz', hz[0], '.0f'); num('HonGt', hz[32], '.0f')
k0 = F[F.rho == 0].groupby(['trace', 'mode', 'policy']).K.mean().rename('K0').reset_index()
G = F.groupby(['trace', 'mode', 'rho', 'policy']).agg(K=('K', 'mean'), ratio=('ratio', 'mean'), T=('T', 'mean'), bb=('bound_bal', 'mean')).reset_index().merge(k0); G['amp'] = G.K / G.K0; G['ph'] = G.K / G['T'] * 3600; G['bh'] = G.bb / G['T'] * 3600
for tr in ('INTEL', 'MILAN'):
    x = G[(G.trace == tr) & (G['mode'] == 'timed')]; d = x.pivot_table(index='rho', columns='policy', values='ph').reset_index(); d['bound'] = x[x.policy == 'BAL'].bh.values; d['x'] = 1 + d.rho; dat('flood_' + tr, d)
d = G[G['mode'] == 'timed'].pivot_table(index='rho', columns='policy', values='ratio').reset_index(); d['x'] = 1 + d.rho; dat('timed_ratio', d); num('TimPk', d.GUARD.max(), '.2f')
d = G[G['mode'] == 'poisson'].pivot_table(index='rho', columns='policy', values='ratio').reset_index(); d['x'] = 1 + d.rho; dat('poisson_ratio', d)
u = G[G.rho == 32]
for md in ('poisson', 'timed'):
    for p in ('BAL', 'GUARD', 'FAB', 'FC', 'PER', 'FP', 'AGE'):
        v = u[(u['mode'] == md) & (u.policy == p)]; num(f'F{md[0]}{p}lo', v.amp.min(), '.1f'); num(f'F{md[0]}{p}hi', v.amp.max(), '.1f'); num(f'F{md[0]}{p}r', v.ratio.mean(), '.2f'); num(f'F{md[0]}{p}rx', v.ratio.max(), '.2f')
v = G[G.policy == 'GUARD']; num('GboundFrac', (v.K / v.bb).max(), '.3f'); v = G[G.policy == 'BAL']; num('BboundFrac', (v.K / v.bb).max(), '.2f')
n4 = F[F.policy == 'GUARD']; num('GoneBound', (n4.K / n4.bound_guard).max(), '.2f')
u = pd.read_csv(R + 'uplink.csv'); u = u[u.trace.isin(TR)]; sc = [(0, 0), (.1, 0), (.3, 0), (0, 1), (.1, 1)]
for b in (60, 3600):
    x = pd.DataFrame([dict(i=i, **{p: u[(u.beta == b) & (u.loss == l) & (u.outage == o) & (u.policy == p)].cost.mean() for p in ('FP', 'FAB', 'BAL', 'GUARD')}) for i, (l, o) in enumerate(sc)]); dat(f'uplink_{b}', x)
    if b == 3600: num('Uclean', x.GUARD[0]); num('Uloss', x.GUARD[2]); num('Uout', x.GUARD[3]); num('Uboth', x.GUARD[4])
x = pd.DataFrame([dict(l=l, o=o, **{p: u[(u.beta == 60) & (u.loss == l) & (u.outage == o) & (u.policy == p)].cost.mean() for p in ('FP', 'FAB', 'BAL', 'GUARD')}) for l, o in sc]).set_index(['l', 'o']); num('Usloss', x.loc[(.3, 0)].min(), '.1f'); num('Uslossx', x.loc[(.3, 0)].max(), '.1f'); num('UsP', u[(u.beta == 60) & (u.loss == .3) & (u.outage == 0) & (u.policy == 'PER')].cost.mean(), '.1f'); num('UsG', x.loc[(.3, 0)].GUARD, '.1f'); num('UsF', x.loc[(.3, 0)].FAB, '.1f'); num('UsoutH', x.loc[(0, 1)].max(), '.1f'); num('Usout', x.loc[(0, 1)].min(), '.1f')
z60 = u[u.policy.isin(['BAL', 'GUARD']) & (u.beta == 3600)].pivot_table(index=['loss', 'outage'], columns='policy', values='cost'); num('UdMax', (z60.GUARD - z60.BAL).abs().max(), '.3f')
e = u[(u.beta == 3600) & (u.policy == 'GUARD')].groupby(['loss', 'outage']).expo_conf.mean(); num('UexpoClean', e[(0, 0)], '.0f'); num('UexpoOut', e[(0, 1)], '.0f')
r = pd.read_csv(R + 'radios2.csv'); r = r[r.trace.isin(TR)]; o = ['LTE handset (2012)', 'NB-IoT default timers', 'LTE-M (profiler)', 'NB-IoT early release']
x = r.pivot_table(index='radio', columns='policy', values='ratio').loc[o].reset_index(drop=True); x.insert(0, 'i', range(4)); dat('radios', x)
L = []
for nm in o:
    q = r[r.radio == nm]; mp = q[q.policy == 'GUARD'].mean_power_mW; pp = q[q.policy == 'PER'].mJ_per_reading / q[q.policy == 'GUARD'].mJ_per_reading.values
    y = q.pivot_table(index='policy', values='ratio')['ratio']; L.append((nm, q.E_a.iloc[0], q.beta.iloc[0], y['FAB'], y['BAL'], y['GUARD'], mp.min(), mp.max()))
    k = 'LNMR'[o.index(nm)]; num('P' + k + 'lo', mp.min(), '.1f'); num('P' + k + 'hi', mp.max(), '.0f'); num('X' + k + 'G', y['GUARD'], '.3f'); num('X' + k + 'B', y['BAL'], '.3f'); num('X' + k + 'F', y['FAB'], '.3f'); num('X' + k + 'S', y['PER'] / y['GUARD'], '.1f')
SRC = {'LTE handset (2012)': 'huang12', 'NB-IoT default timers': 'nbiot21', 'LTE-M (profiler)': 'pahkala25', 'NB-IoT early release': 'nbiot21'}
open(P + 'tab/radio_body.tex', 'w').write('\n'.join(f'{n.replace(" (2012)","").replace(" (profiler)","")} & \\cite{{{SRC[n]}}} & {E:.2f} & {b:,.0f} & {f:.3f} & {ba:.3f} & {gu:.3f} & {lo:.2f}--{hi:.1f} \\\\' for n, E, b, f, ba, gu, lo, hi in L))
b = rd('ablation2.csv'); V = ['full', 'no guard', 'thresholds only', 'counts only', 'ages only', 'balance only', 'H=10', 'H=200', 'best fixed rule (hindsight)']
x = b.groupby('variant').ratio.agg(['mean', 'max']).loc[V].reset_index(drop=True); x.insert(0, 'i', range(len(V))); dat('ablation', x)
for v, k in zip(V, ('Full', 'NoG', 'Thr', 'Cnt', 'Agx', 'Bal', 'Ha', 'Hb', 'Best')): num('A' + k, x['mean'][V.index(v)], '.3f')
raw = pd.read_csv(R + 'ablation2.csv').query("trace=='MEDELLIN-raw-minute'"); num('RawG', raw[raw.variant == 'GUARD'].ratio.mean(), '.3f'); num('RawB', raw[raw.variant == 'BAL'].ratio.mean(), '.3f')
c2 = pd.read_csv(R + 'cost2.csv'); v = c2[c2.policy == 'GUARD']; num('NsG', v.ns.max(), '.0f'); num('NsB', c2[c2.policy == 'BAL'].ns.max(), '.1f')
ms = pd.read_csv(R + 'misset.csv').groupby(['policy', 'k']).ratio.mean()
for k, n in ((.25, 'a'), (.5, 'b'), (2, 'c'), (4, 'd')):
    for q_ in ('BAL', 'GUARD'): num('M' + q_ + n, ms[(q_, k)], '.2f')
fr = pd.read_csv(R + 'frontier.csv').query("trace == 'MILAN'")
for q_ in ('FP', 'FAB', 'BAL', 'GUARD', 'OPT'): dat('front_' + q_, fr[fr.policy == q_][['exp', 'aph']])
fg, fo_ = fr[fr.policy == 'GUARD'].sort_values('exp'), fr[fr.policy == 'OPT'].sort_values('exp')
_x = fg.exp.values; _ok = (_x <= fo_.exp.max()) & (_x >= fo_.exp.min()); _r = fg.aph.values[_ok] / np.exp(np.interp(np.log(_x[_ok]), np.log(fo_.exp), np.log(fo_.aph))); _x = _x[_ok]
num('FrLo', 100 * (_r[_x > 70].min() - 1), '.0f'); num('FrHi', 100 * (_r[_x > 70].max() - 1), '.0f'); num('FrShort', 100 * (_r.max() - 1), '.0f')
at = rd('attack.csv'); _k = at[at.goal == 'anchors']; _p = _k.pivot_table(index=['trace', 'rho'], columns='policy', values='K'); _q = _k[_k.policy == 'GUARD']; _z = at[at.goal == 'ratio']
num('AtQ', (_q.K / _q.Q).max(), '.2f'); num('AtB', (_q.K / _q.bound).max(), '.2f'); num('AtMlo', _q[_q.rho == 32].mult.min(), '.1f'); num('AtMhi', _q[_q.rho == 32].mult.max(), '.1f')
num('AtRel', 100 * ((_p.GUARD / _p.BAL).mean() - 1), '.0f'); num('AtRelX', 100 * ((_p.GUARD / _p.BAL).max() - 1), '.0f'); num('AtRg', at[at.policy == 'GUARD'].ratio.max(), '.2f'); num('AtRb', at[at.policy == 'BAL'].ratio.max(), '.2f')
ua = pd.read_csv(R + 'advisor_use.csv'); num('RulesMax', ua.rules_used.max(), 'd'); num('BalShare', 100 * ua[ua.beta == 3600].share_balance.median(), '.0f')
Z = pd.read_csv(R + 'renewal.csv'); Z = Z[Z.guard == 'shadow'].groupby('renew')[['other', 'back']].mean(); num('RnA', Z.back[2000], '.2f'); num('RnB', Z.back[0], '.2f'); num('RnC', 100 * (Z.other[2000] - 1), '.1f'); num('RnD', 100 * (Z.other[500] - 1), '.1f'); num('RnE', 100 * (Z.other[8000] - 1), '.1f'); assert abs(Z.back[500] - Z.back[8000]) < .004
# running cost with the worst advice on INTEL
y = load('INTEL')[:6000]; bt = 600.; gr = np.linspace(1, y[-1], 160); C_ = {}
def cum(aa, an): return [np.searchsorted(an, s_, 'right') + (np.minimum(aa[:k_], s_) - y[:k_]).sum() / bt for s_ in gr for k_ in [np.searchsorted(y, s_, 'right')]]
E = [[INF, INF, INF]]; d = pd.DataFrame(dict(h=gr / 3600, u=cum(*run_shadow(y, bt, experts=E, guarded=False)), g=cum(*run_shadow(y, bt, experts=E)), b=cum(*run('BAL', y, bt)), d=cum(*run_shadow(y, bt)), F=[opt(y[:np.searchsorted(y, s_, 'right')], bt)[0] for s_ in gr])); dat('traj', d)
# traces table
SR = {'INTEL': ('\\cite{intel}', 'periodic, lossy WSN', 'dev./test'), 'AMPDS-E': ('\\cite{ampds}', '60 s sub-meter', 'dev./test'), 'AMPDS-W': ('\\cite{ampds}', 'water-counter events', 'dev./test'), 'MEDELLIN': ('\\cite{medellin}', 'LoRaWAN gateway', 'held out'), 'MILAN': ('\\cite{casas}', 'smart-home events', 'held out'), 'CAIRO': ('\\cite{casas}', 'smart-home events', 'held out'), 'KYOTO': ('\\cite{casas}', 'smart-home events', 'held out')}
HERE_ = os.path.dirname(os.path.abspath(__file__)); L = []; tot = 0; TS = json.load(open(R + 'trace_stats.json')) if os.path.exists(R + 'trace_stats.json') else {}      # stored, because AMPds2 is not redistributed
for q in TR:
    if os.path.exists(f'{HERE_}/../data/proc/{q}.npz'): y = load(q); gg = np.diff(y); TS[q] = dict(sensors=len(np.unique(load(q, 'src'))), n=len(y), span=float(y[-1]), cv=float(gg.std() / gg.mean()))
    z = TS[q]; tot += z['n']; L.append(f"{q} & {SR[q][0]} & {SR[q][1]} & {z['sensors']} & {z['n']:,} & {z['span']/3600:,.0f} & {z['n']/z['span']*3600:,.1f} & {z['cv']:.2f} & {SR[q][2]} \\\\")
json.dump(TS, open(R + 'trace_stats.json', 'w'), indent=1)
open(P + 'tab/traces_body.tex', 'w').write('\n'.join(L)); num('Ntot', tot, ',d')
# testbed
if os.path.exists(R + 'tb_commit.csv'):
    q = pd.read_csv(R + 'tb_commit.csv'); x = q.groupby('rtt').agg(ack=('ack_s', 'median'), fin=('final_s', 'median'), f5=('final_s', lambda v: np.percentile(v, 5)), f95=('final_s', lambda v: np.percentile(v, 95))).reset_index(); x['rtt'] *= 1000; x['em'] = x.fin - x.f5; x['ep'] = x.f95 - x.fin; dat('tb_commit', x)
    num('Bup', q.up.median(), ',.0f'); num('Bdn', q.dn.median(), ',.0f'); num('Bupa', q[q.rtt == .1].up_all.median(), ',.0f'); num('Bdna', q[q.rtt == .1].dn_all.median(), ',.0f'); num('Btx', q.tx_bytes.median(), '.0f'); num('Gas', q.gas.median(), ',.0f'); num('Fina', x.fin.iloc[0], '.1f'); num('Finb', x.fin.iloc[-1], '.1f'); num('Acka', 1000 * x.ack.iloc[0], '.0f'); num('Ackb', x.ack.iloc[-1], '.1f')
# held-out traces alone
HO = ['MEDELLIN', 'MILAN', 'CAIRO', 'KYOTO']; q_ = pd.read_csv(R + 'radios2.csv'); q_ = q_[q_.trace.isin(HO)].groupby(['radio', 'policy']).ratio.mean()
for n_, k in (('LTE handset (2012)', 'L'), ('NB-IoT default timers', 'N'), ('LTE-M (profiler)', 'M'), ('NB-IoT early release', 'R')):
    for p_ in ('FAB', 'BAL', 'GUARD'): num('H' + k + p_[0], q_[(n_, p_)], '.3f')
g_ = pd.read_csv(R + 'guards.csv'); g_ = g_[(g_.source == g_.target) & (g_.guard == 'shadow') & g_.target.isin(HO)]; num('HoIm', g_[g_.advisor == 'imitator'].ratio.mean(), '.3f'); num('HoPr', g_[g_.advisor == 'predictor'].ratio.mean(), '.3f')
h_ = pd.read_csv(R + 'half.csv').query("beta == 600 and policy == 'BAL'"); d_ = h_.span / h_.K * 2000 / 86400; num('DayLo', d_.min(), '.1f'); num('DayHi', d_.max(), '.0f')
c_ = pd.read_csv(R + 'renew_c.csv').groupby('renew').mean(numeric_only=True); num('RcF', c_['first'][2000], '.2f'); num('RcN', c_.back[0], '.2f'); num('RcB', c_.back[2000], '.2f'); num('RcO', 100 * (c_.other[2000] - 1), '.1f'); w_ = json.load(open(R + 'wcet_renew.json'))['bin0']['b_guard']; num('RcW', w_, ',d')
t_ = open(R + 'crash_renew.txt').read(); import re; num('RcC', sum(int(v) for v in re.findall(r'(?:single|double) cuts (\d+)', t_)), ',d'); assert t_.count('all recovered') == 8 and open(R + 'cbmc_renew.txt').read().count('SUCCESSFUL') == 4 and 'FAILED' not in open(R + 'exhaust_renew.txt').read()
def nm(k): return 'n' + ''.join(ch if ch.isalpha() else 'z' for ch in k)
open(P + 'numbers.tex', 'w').write('\n'.join(f'\\newcommand{{\\{nm(k)}}}{{{v}}}' for k, v in NUM.items())); json.dump(NUM, open(R + 'numbers.json', 'w'), indent=1); print(len(NUM), NUM)
