"""Cortex-M emulation with cycle bounds.  Instruction timings: ARM Cortex-M3 Technical Reference Manual r2p1
(DDI 0337I), table of processor instructions, zero wait states; P (pipeline refill) = 1..3."""
import ctypes as C, os, numpy as np, re
from elftools.elf.elffile import ELFFile
from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB, CS_MODE_MCLASS
HERE = os.path.dirname(os.path.abspath(__file__)); L = C.CDLL(HERE + '/../host/emu.so'); L.emu_new.restype = C.c_void_p
P = C.c_void_p; L.emu_call.argtypes = [P, C.c_uint32, C.c_uint32, C.c_uint32, C.c_uint32, C.c_int, P]; L.emu_read.argtypes = [P, C.c_uint32, P, C.c_uint32]; L.emu_write.argtypes = [P, C.c_uint32, C.c_char_p, C.c_uint32]
L.emu_stream.argtypes = [P, C.c_uint32, C.c_uint32, P, C.c_int] + [P] * 7
CPU = {'m0plus': 10, 'm3': 11, 'm4': 12}

def cost(m, ops):
    """(min, max, may branch) cycles; a taken branch adds 1..3 in the hook"""
    pc = bool(re.search(r'\bpc\b', ops)); b = m.split('.')[0]; n = 0
    if '{' in ops:
        for x in ops[ops.index('{') + 1:ops.index('}')].split(','):
            x = x.strip(); n += 1
    if re.match(r'(push|pop|ldm|stm)', b): return 1 + n, 1 + n, pc
    if re.match(r'(b|bl|bx|blx|b(eq|ne|cs|hs|cc|lo|mi|pl|vs|vc|hi|ls|ge|lt|gt|le|al))$', b) or re.match(r'cbn?z', b): return 1, 1, True
    if re.match(r'tb[bh]', b): return 2, 2, True
    if re.match(r'(ldrd|strd)', b): return 2, 3, False
    if re.match(r'(ldr|str)', b): return 1, 2, pc and b.startswith('ldr') and ops.split(',')[0].strip() == 'pc'
    if re.match(r'(umlal|smlal|umaal)', b): return 4, 7, False
    if re.match(r'(umull|smull)', b): return 3, 5, False
    if re.match(r'(udiv|sdiv)', b): return 2, 12, False
    if re.match(r'(mla|mls)', b): return 2, 2, False
    if re.match(r'it[te]*$', b): return 0, 1, False
    return 1, 1, pc and ops.split(',')[0].strip() == 'pc'

class Emu:
    def __init__(s, elf, cpu):
        f = ELFFile(open(elf, 'rb')); s.sym = {y.name: y['st_value'] & ~1 for x in f.iter_sections() if x.name == '.symtab' for y in x.iter_symbols() if y.name}
        fl = bytearray(1 << 20); top = 0
        for g in f.iter_segments():
            if g['p_type'] == 'PT_LOAD' and g['p_vaddr'] < (1 << 20): fl[g['p_vaddr']:g['p_vaddr'] + g['p_filesz']] = g.data(); top = max(top, g['p_vaddr'] + g['p_filesz'])
        N = 1 << 19; s.lo = np.ones(N, np.uint8); s.hi = np.ones(N, np.uint8); s.br = np.zeros(N, np.uint8); s.sz = np.full(N, 2, np.uint8); s.unk = set()
        md = Cs(CS_ARCH_ARM, CS_MODE_THUMB | CS_MODE_MCLASS); md.skipdata = True
        # decode from every function start so that literal pools cannot shift the decoding
        st = sorted({y['st_value'] & ~1 for x in f.iter_sections() if x.name == '.symtab' for y in x.iter_symbols() if y['st_info']['type'] == 'STT_FUNC' and y['st_value'] < (1 << 20)}) + [top]
        for a, z in zip(st, st[1:]):
            for i in md.disasm(bytes(fl[a:z]), a):
                k = i.address >> 1; l, h, b = cost(i.mnemonic, i.op_str) if i.id else (1, 1, False); s.lo[k], s.hi[k], s.br[k], s.sz[k] = l, h, b, i.size
        s.fl = bytes(fl); p = lambda a: a.ctypes.data_as(P); s.e = L.emu_new(s.fl, len(s.fl), p(s.lo), p(s.hi), p(s.br), p(s.sz), CPU[cpu]); assert s.e
        for g in f.iter_segments():
            if g['p_type'] == 'PT_LOAD' and g['p_vaddr'] >= (1 << 20) and g['p_filesz']: s.write(g['p_vaddr'], g.data())
    def write(s, a, b): assert L.emu_write(s.e, a, b, len(b)) == 0
    def read(s, a, n): b = C.create_string_buffer(n); assert L.emu_read(s.e, a, b, n) == 0; return b.raw
    def call(s, f, a=0, b=0, c=0, stack=0):
        o = (C.c_uint64 * 5)(); r = L.emu_call(s.e, s.sym[f], a & 0xffffffff, b & 0xffffffff, c & 0xffffffff, stack, o); assert r == 0, (f, r); return dict(ret=o[0], n=o[1], lo=o[2], hi=o[3], stack=o[4])
    def stream(s, t, g='b_guard', a='b_advisor'):
        t = np.ascontiguousarray(t, np.uint64); q = [np.zeros(len(t), np.uint32) for _ in range(7)]; p = lambda x: x.ctypes.data_as(P)
        r = L.emu_stream(s.e, s.sym[g], s.sym[a] if a else 0, p(t), len(t), *[p(x) for x in q]); assert r == 0, r; return dict(zip(('ig', 'gl', 'gh', 'ia', 'al', 'ah', 'ret'), q))
