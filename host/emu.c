/* runs one function of a firmware image in the Unicorn CPU emulator and bounds its cycles */
#include <unicorn/unicorn.h>
#include <stdlib.h>
#include <string.h>
typedef struct { uc_engine *uc; const uint8_t *lo, *hi, *br, *sz; uint64_t n, cl, ch; uint32_t prev; int pbr; uint32_t minsp; } emu_t;
static void hk(uc_engine *uc, uint64_t a, uint32_t size, void *u)
{
    emu_t *e = u; (void)size; uint32_t i = (uint32_t)a >> 1;
    if (e->pbr && a != e->prev) { e->cl += 1; e->ch += 3; }
    e->n++; e->cl += e->lo[i]; e->ch += e->hi[i]; e->pbr = e->br[i]; e->prev = (uint32_t)a + e->sz[i];
    if (e->minsp && (e->n & 3) == 0) { uint32_t sp; uc_reg_read(uc, UC_ARM_REG_SP, &sp); if (sp < e->minsp) e->minsp = sp; }
}
emu_t *emu_new(const uint8_t *flash, uint32_t nf, const uint8_t *lo, const uint8_t *hi, const uint8_t *br, const uint8_t *sz, int cpu)
{
    emu_t *e = calloc(1, sizeof *e); uc_hook h; if (uc_open(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS, &e->uc)) return 0; uc_ctl_set_cpu_model(e->uc, cpu);
    uc_mem_map(e->uc, 0, 1 << 20, UC_PROT_ALL); uc_mem_map(e->uc, 0x20000000, 1 << 18, UC_PROT_ALL); uc_mem_write(e->uc, 0, flash, nf);
    e->lo = lo; e->hi = hi; e->br = br; e->sz = sz; uc_hook_add(e->uc, &h, UC_HOOK_CODE, hk, e, 1, 0);
    uint32_t cpacr = 0xF << 20, one = 1 << 30; uc_reg_write(e->uc, UC_ARM_REG_C1_C0_2, &cpacr); uc_reg_write(e->uc, UC_ARM_REG_FPEXC, &one); return e;
}
int emu_call(emu_t *e, uint32_t fn, uint32_t a, uint32_t b, uint32_t c, int stack, uint64_t *out)
{
    uint32_t sp = 0x20040000, lr = 0xFF001; e->n = e->cl = e->ch = 0; e->pbr = 0; e->minsp = stack ? sp : 0;
    uc_reg_write(e->uc, UC_ARM_REG_SP, &sp); uc_reg_write(e->uc, UC_ARM_REG_LR, &lr); uc_reg_write(e->uc, UC_ARM_REG_R0, &a); uc_reg_write(e->uc, UC_ARM_REG_R1, &b); uc_reg_write(e->uc, UC_ARM_REG_R2, &c);
    int r = uc_emu_start(e->uc, fn | 1, 0xFF000, 0, 0); uint32_t v; uc_reg_read(e->uc, UC_ARM_REG_R0, &v); out[0] = v; out[1] = e->n; out[2] = e->cl; out[3] = e->ch; out[4] = e->minsp ? sp - e->minsp : 0; return r;
}
int emu_read(emu_t *e, uint32_t a, void *p, uint32_t n) { return uc_mem_read(e->uc, a, p, n); }
int emu_write(emu_t *e, uint32_t a, const void *p, uint32_t n) { return uc_mem_write(e->uc, a, p, n); }
/* a whole stream of arrivals through (guard, advisor); fills per-event instruction and cycle bounds */
int emu_stream(emu_t *e, uint32_t fg, uint32_t fa, const uint64_t *t, int n, uint32_t *ig, uint32_t *cgl, uint32_t *cgh, uint32_t *ia, uint32_t *cal, uint32_t *cah, uint32_t *ret)
{
    uint64_t o[5]; for (int i = 0; i < n; i++) { int r = emu_call(e, fg, (uint32_t)t[i], (uint32_t)(t[i] >> 32), 0, 0, o); if (r) return r; ret[i] = (uint32_t)o[0]; ig[i] = (uint32_t)o[1]; cgl[i] = (uint32_t)o[2]; cgh[i] = (uint32_t)o[3];
        if (fa) { r = emu_call(e, fa, (uint32_t)t[i], (uint32_t)(t[i] >> 32), 0, 0, o); if (r) return r; ia[i] = (uint32_t)o[1]; cal[i] = (uint32_t)o[2]; cah[i] = (uint32_t)o[3]; } }
    return 0;
}
