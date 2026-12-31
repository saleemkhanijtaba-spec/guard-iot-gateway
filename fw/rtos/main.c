/* Gateway firmware for a Cortex-M3 with memory protection (QEMU machine mps2-an385), FreeRTOS-MPU.
 * Priorities: receiver 6, core 5 (journal, guard), uplink 3, verifier 2, advisor 1 (unprivileged; nothing but the idle task runs below it, so it cannot delay any other task). */
#include "FreeRTOS.h"
#include "task.h"
#include "queue.h"
#include <string.h>
#include "../node.h"
#define KEY_SECTION __attribute__((section(".privrodata"), used))   /* signing key: flash region that only privileged code can read */
#include "trace.h"                                     /* generated: signed readings, arrival times, keys, BETA */
#ifndef FAULT
#define FAULT 0
#endif
#ifndef PROTECT
#define PROTECT 1
#endif
#ifndef ADVPRIO
#define ADVPRIO 1                                      /* 2 reproduces the first design, in which a looping advisor slows the verifier */
#endif
#ifndef RSEED
#define RSEED 0u
#endif
#ifndef LIVE
#define LIVE 0                                         /* 1: finality comes from the serial line, 0: after FINALITY_MS */
#endif
#ifndef FINALITY_MS
#define FINALITY_MS 5000u
#endif
#ifndef OUTAGE_MS
#define OUTAGE_MS 0u                                   /* extra wait of the second batch: an uplink outage */
#endif
#ifndef AFTER
#define AFTER 20u                                      /* the advisor misbehaves after this many proposals */
#endif
#ifndef RESETS
#define RESETS 0u                                      /* sudden processor resets during the run */
#endif
#ifndef ADVBUDGET
#define ADVBUDGET 20                                   /* processor time of the advisor: milliseconds granted per accepted reading (0: no limit) */
#endif
#define ADVBANK 400                                    /* largest unused grant */
#ifndef MINGAP_MS
#define MINGAP_MS 1000u                                /* shortest time between two transactions; the timing analysis relies on it */
#endif
#define STALE QVER                                       /* readings after which unrenewed advice is replaced by the balance rule */
#define NOINIT __attribute__((section(".noinit")))
#define UART(n) ((volatile uint32_t *)(0x40004000u + 0x1000u * (n)))
static void putch(int u, char c) { while (UART(u)[1] & 1u) { } UART(u)[0] = (uint8_t)c; }
static void puts_(int u, const char *s) { while (*s) putch(u, *s++); }
static void putu(int u, uint64_t v) { char b[21]; int i = 20; b[20] = 0; do { b[--i] = (char)('0' + v % 10); v /= 10; } while (v); puts_(u, b + i); }
static void hex(int u, const uint8_t *p, size_t n) { while (n--) { putch(u, "0123456789abcdef"[*p >> 4]); putch(u, "0123456789abcdef"[*p++ & 15]); } }
void fatal(const char *f, int l) { taskDISABLE_INTERRUPTS(); puts_(0, "FATAL "); puts_(0, f); putch(0, ':'); putu(0, (uint64_t)l); puts_(0, "\n"); for (;;) { *(volatile uint32_t *)0xE000ED0Cu = 0x05FA0004u; } }
void vApplicationStackOverflowHook(TaskHandle_t t, char *n) { (void)t; fatal(n, -1); }

void vApplicationGetIdleTaskMemory(StaticTask_t **t, StackType_t **st, configSTACK_DEPTH_TYPE *n) { static StaticTask_t b PRIVILEGED_DATA; static StackType_t s_[128] __attribute__((aligned(512))); *t = &b; *st = s_; *n = 128; }

void vApplicationIdleHook(void) { __asm volatile ("wfi"); }
/* emulated NOR flash */
static uint32_t flash[SEC_N * SEC_WORDS] NOINIT;
const uint32_t *fl_ptr(uint32_t w) { return flash + w; }
/* time of the flash operations, spent as instructions of the calling task; maxima of an STM32F103 (2 KiB page erase 40 ms, 16-bit program 70 us) */
#ifndef T_WORD_US
#define T_WORD_US 140u
#define T_ERASE_US 80000u
#endif
static uint32_t ns_loop = 256;                         /* two emulated instructions of 128 ns */
static void spin_us(uint32_t us) { uint32_t n = us * 1000u / ns_loop; if (n) __asm volatile ("1: subs %0, #1\n bne 1b" : "+r"(n) :: "cc"); }
static bool booted;
#ifndef T_READ_NS
#define T_READ_NS 0u                                   /* extra time per word read: 0 for memory-mapped on-chip flash, 1280 for a serial flash at 25 Mbit/s */
#endif
void fl_read(uint32_t w) { if (T_READ_NS) spin_us((w * T_READ_NS + 999u) / 1000u); }
void fl_write(uint32_t w, uint32_t v) { flash[w] &= v; if (booted) spin_us(T_WORD_US); }
void fl_erase(uint32_t s) { memset(flash + s * SEC_WORDS, 0xff, SEC_WORDS * 4u); if (booted) spin_us(T_ERASE_US); }

typedef struct { uint32_t t, dB; } evt_t;
typedef uint32_t msg_t;                                /* index of a reading */
static node_t node; static QueueHandle_t qcore, qver, qevt, qadv; static TaskHandle_t hcore, hadv, hv, hu;
static volatile uint32_t adv_dead; static volatile int32_t adv_tok = ADVBANK * 25000;       /* unused processor time in cycles */ static uint32_t drop_evt, full, adv_used, stale_n, up_max, qhw; static volatile uint32_t leak;
/* state that a battery-backed domain keeps: clock, the sensors' own acknowledgement state (test input), counters of the test */
static struct { uint32_t magic, resets, ack, rng, next_reset; uint64_t clock; uint32_t late_max, closed_max, acc_max, refused, handled, sig_bad, job_max, wait_max, boot_max; } keep NOINIT;
static uint64_t base;                                  /* wall-clock time at boot, in ticks */
static uint32_t hi_, lo_;
/* 64-bit time from the 32-bit kernel tick; safe if called at least once per wrap (49 days) */
static uint64_t now64(void) { taskENTER_CRITICAL(); uint32_t t = (uint32_t)xTaskGetTickCount(); if (t < lo_) hi_++; lo_ = t; uint64_t r = base + ((uint64_t)hi_ << 32 | t); if (r > keep.clock) keep.clock = r; taskEXIT_CRITICAL(); return r; }
#define NOW() ((uint32_t)xTaskGetTickCount())

/* ---- advisor: unprivileged, sees two queues, its own state and nothing else ---- */
static uint8_t advmem[1024] __attribute__((aligned(1024))); static StackType_t advstk[256] __attribute__((aligned(1024)));
typedef struct { advisor_t a; QueueHandle_t in, out; uint32_t rng; } advctx_t;
static uint32_t rnd(advctx_t *c) { c->rng ^= c->rng << 13; c->rng ^= c->rng >> 17; c->rng ^= c->rng << 5; return c->rng; }
__attribute__((noinline)) static int deep(volatile int *p) { volatile int b[32]; b[0] = *p + 1; return b[0] < 0 ? 0 : deep(b) + b[1]; }
static void misbehave(advctx_t *c, uint32_t n)
{
    if (n < AFTER) return;                                                 /* behaves at first */
#if FAULT == 1
    advice_t o = {rnd(c) % 4 ? UINT32_MAX : 1u + rnd(c) % 3, rnd(c), rnd(c)}; xQueueOverwrite(c->out, &o);
#elif FAULT == 2
    for (;;) { }
#elif FAULT == 3
    node.g.s = -((int64_t)1 << 40); node.g.K = 0;
#elif FAULT == 4
    memset(flash, 0, sizeof flash);
#elif FAULT == 5
    *(volatile uint32_t *)(0x20000000u + (rnd(c) & 0x3FFFCu)) = rnd(c);
#elif FAULT == 6
    volatile int z = 0; deep(&z);
#elif FAULT == 7
    ((void (*)(void))0x30000001u)();
#elif FAULT == 8
    puts_(1, "T 1 deadbeef\n");
#elif FAULT == 9
    *(volatile uint32_t *)0xE000E010u = 0;                               /* stop the system tick */
#elif FAULT == 10
    __asm volatile ("cpsid i"); for (volatile int i = 0; i < 1000000; i++) { } 
#elif FAULT == 11
    __asm volatile (".inst.n 0xDE00");
#elif FAULT == 12
    for (uintptr_t i = 1; i < 24; i++) { evt_t z[8] = {0}; xQueueSend((QueueHandle_t)i, z, 0); xQueueReceive((QueueHandle_t)i, z, 0); }       /* handles are small indices: try all of them */
    for (uintptr_t i = 1; i < 24; i++) { xQueueReset((QueueHandle_t)i); vTaskDelete((TaskHandle_t)i); }
#elif FAULT == 15
    xQueueOverwrite(c->out, (const advice_t *)gw_key); xQueueReceive(c->in, (evt_t *)&node.g.s, 10);      /* valid handles, buffers in protected memory */
#elif FAULT == 16
    __asm volatile ("svc 102"); node.g.s = -((int64_t)1 << 40);                                          /* asks the kernel for privileges, then uses them */
#elif FAULT == 14
    for (;;) { advice_t o = {1u, 0u, 0u}; xQueueOverwrite(c->out, &o); }     /* valid calls without end */
#elif FAULT == 17
    for (;;) { vTaskDelay(1); for (volatile int i = 0; i < 1000; i++) { } }                              /* works between two ticks and sleeps at each tick */
#elif FAULT == 13
    leak |= 1u | (uint32_t)*(const volatile uint8_t *)&gw_key[n & 31u] << 8;
#endif
    (void)c; (void)deep;
}
static void advisor_task(void *p)
{
    advctx_t *c = p; advice_t o; uint32_t n = 0, last = 0; uint64_t t64 = 0;
    for (;;) { evt_t e; if (xQueueReceive(c->in, &e, portMAX_DELAY) != pdTRUE) continue; t64 += e.t - last; last = e.t; advisor_arrive(&c->a, t64, 1, e.dB); advisor_propose(&c->a, &o); xQueueOverwrite(c->out, &o); misbehave(c, ++n); }
}
/* ---- fault handler: an advisor fault removes the advisor, any other fault is fatal ---- */
extern void *volatile pxCurrentTCB; static StaticTask_t adv_b PRIVILEGED_DATA;     /* the kernel's own task pointer: task handles are opaque indices under this port */
static void parked(void) { for (;;) { } }
void fault_c(uint32_t lr)
{
    if ((lr & 4u) && pxCurrentTCB == (void *)&adv_b) {
        uint32_t *f = (uint32_t *)(advstk + 256 - 16); memset(f, 0, 32); f[6] = (uint32_t)parked & ~1u; f[7] = 0x01000000u; __asm volatile ("msr psp, %0" :: "r"(f));
        *(volatile uint32_t *)0xE000ED28u = ~0u; adv_dead = 1; BaseType_t w = pdFALSE; vTaskNotifyGiveFromISR(hcore, &w); portYIELD_FROM_ISR(pdTRUE); return; }
    puts_(0, "FAULT cfsr "); putu(0, *(volatile uint32_t *)0xE000ED28u); puts_(0, "\n"); fatal("fault", 0);
}
__attribute__((naked)) void Fault_Handler(void) { __asm volatile ("mov r0, lr\n push {r4, lr}\n bl fault_c\n pop {r4, pc}"); }

/* ---- receiver: hands over each reading at its recorded time; a reading that finds the queue full is sent again ---- */
static void rx_task(void *p)
{ (void)p; if (PROTECT) { taskENTER_CRITICAL(); *(volatile uint32_t *)0xE000ED98u = 4u; *(volatile uint32_t *)0xE000EDA0u = 0; taskEXIT_CRITICAL(); }   /* the CM3 port opens the peripherals to every task: close that region */
  for (msg_t i = keep.ack; i < TR_N; i++) { uint64_t n = now64(); if (tr_t[i] > n) vTaskDelay((TickType_t)(tr_t[i] - n)); while (xQueueSend(qver, &i, 0) != pdTRUE) { keep.refused++; vTaskDelay(200); } UBaseType_t q = uxQueueMessagesWaiting(qver); if (q > qhw) qhw = q; }
  vTaskSuspend(0); }
static void verify_task(void *p)
{ (void)p; msg_t m; for (;;) { xQueueReceive(qver, &m, portMAX_DELAY); const uint8_t *msg = tr_msg[m]; uint32_t id = msg[0] | (uint32_t)msg[1] << 8; bool ok = id < NSENS && id < sizeof tr_pk / sizeof tr_pk[0] && reading_ok(tr_sig[m], tr_pk[id], msg, MSG); if (ok) { uint32_t w = (uint32_t)(now64() - tr_t[m]); if (w > keep.wait_max) keep.wait_max = w; } else keep.sig_bad++; if (!ok) m |= 1u << 31; xQueueSend(qcore, &m, portMAX_DELAY); } }
/* ---- core: the only owner of the journal and the budget; it never waits for another task's progress ---- */
static volatile uint32_t published, finalised;         /* newest closed batch, newest batch known final */
static uint32_t printed;
static void report1(const close_t *c, uint64_t now) { puts_(0, "C "); putu(0, c->id); putch(0, ' '); putu(0, now); putch(0, ' '); putu(0, c->first); putch(0, ' '); putu(0, c->last); putch(0, ' '); hex(0, c->root, 32); puts_(0, "\n"); }
static void report(uint64_t now)                        /* console record of the newest batch for the checker */
{ if (printed + 1u != node.s.next_id && node.s.next_id) { const close_t *c = &node.last; report1(c, now); printed = c->id; published = c->id; xTaskNotifyGive(hu); } }
static void finish(void)
{
    puts_(0, "END accepted "); putu(0, keep.handled - keep.sig_bad); puts_(0, " batches "); putu(0, node.s.done_id); puts_(0, " late_max "); putu(0, keep.late_max); puts_(0, " closed_max "); putu(0, keep.closed_max); puts_(0, " acc_max "); putu(0, keep.acc_max); puts_(0, " sig_bad "); putu(0, keep.sig_bad); puts_(0, " refused "); putu(0, keep.refused); puts_(0, " full "); putu(0, full); puts_(0, " resets "); putu(0, keep.resets);
    puts_(0, " drop_evt "); putu(0, drop_evt); puts_(0, " adv_used "); putu(0, adv_used); puts_(0, " stale "); putu(0, stale_n); puts_(0, " adv_dead "); putu(0, adv_dead); puts_(0, " wait_max "); putu(0, keep.wait_max); puts_(0, " up_max "); putu(0, up_max); puts_(0, " qhw "); putu(0, qhw); puts_(0, " job_max "); putu(0, keep.job_max); puts_(0, " leak "); putu(0, leak & 1u);
    puts_(0, " log_ok "); { static node_t z; booted = false; uint32_t b0 = NOW(); node_boot(&z, BETA, now64()); booted = true; puts_(0, ""); keep.boot_max = NOW() - b0; putu(0, z.s.next_seq == node.s.next_seq && z.s.next_id == node.s.next_id && z.s.closed_seq == node.s.closed_seq && !memcmp(&z.s.g, &node.s.g, sizeof z.s.g)); }   /* what a restart would find */
    puts_(0, " boot_ms "); putu(0, keep.boot_max); puts_(0, " D "); putu(0, node.g.s < 0 ? 0u : (uint64_t)node.g.s); puts_(0, " Dneg "); putu(0, node.g.s < 0 ? (uint64_t)-node.g.s : 0u); puts_(0, " stk_core "); putu(0, uxTaskGetStackHighWaterMark(0)); puts_(0, " stk_verify "); putu(0, uxTaskGetStackHighWaterMark(hv)); puts_(0, " stk_uplink "); putu(0, uxTaskGetStackHighWaterMark(hu)); puts_(0, "\n"); vTaskDelay(50);
    __asm volatile ("mov r0, #0x18\n ldr r1, =0x20026\n bkpt 0xAB");
}
static void core_task(void *p)
{
    (void)p; msg_t m = 0; bool held = false; advice_t adv = advisor_rule(BETA, 0); uint32_t age = 0; printed = node.s.next_id ? node.s.next_id - 1u : 0; published = printed; finalised = node.s.done_id;
    /* after a restart the closed, unfinished batches are reported again for the checker, one per pass and only after the deadline test, so an overdue batch does not wait for them */
    static close_t oc; uint32_t oh = 0, old = published, rep = keep.resets ? finalised + 1u : old + 1u;
    xTaskNotifyGive(hu);
    for (;;) {
        uint64_t now = now64(), d = node.g.W ? node_deadline(&node) : UINT64_MAX; TickType_t w = d <= now || rep <= old ? 0 : held ? 50 : d - now > 500 ? 500 : (TickType_t)(d - now);
        if (held) vTaskDelay(w); else if (xQueueReceive(qcore, &m, w) == pdTRUE) held = true;
        now = now64(); uint64_t j0 = now;
        if (adv_dead == 1) { adv_dead = 2; vTaskDelete(hadv); puts_(0, "ADVISOR removed at "); putu(0, now); puts_(0, "\n"); adv = advisor_rule(BETA, 0); }
        while (node.s.done_id < finalised && (rep > old || node.s.done_id + 1u < rep)) node_done(&node, node.s.done_id + 1u);
        if (node.g.W) { d = node_deadline(&node); if (d <= now) { uint32_t l = (uint32_t)(now - d); if (l > keep.late_max) keep.late_max = l; node_poll(&node, now); l = (uint32_t)(now64() - d); if (l > keep.closed_max) keep.closed_max = l; report(now); } }
        if (!held && rep <= old) { if (!node_find(rep, &oh, &oc)) fatal("lost", 1); report1(&oc, now64()); rep++; }
        if (held && m >> 31) { held = false; keep.handled++; keep.ack = (m & 0x7FFFFFFFu) + 1u; }
        else if (held) { uint32_t dB = 0;
            if (!adv_dead && xQueueReceive(qadv, &adv, 0) == pdTRUE) { adv_used++; age = 0; } else if (++age > STALE) { adv = advisor_rule(BETA, 0); if (age == STALE + 1u) stale_n++; }
            nd_t r = node_reading(&node, now, tr_msg[m], tr_sig[m], &adv, &dB); if (r == ND_OK) { uint32_t l = (uint32_t)(now64() - tr_t[m]); if (l > keep.acc_max) keep.acc_max = l; } report(now);
            if (r == ND_FULL) full++;                                                    /* kept and tried again */
            else { held = false; if (ADVBUDGET) { taskENTER_CRITICAL(); int32_t k = adv_tok + ADVBUDGET * 25000; adv_tok = k > ADVBANK * 25000 ? ADVBANK * 25000 : k; taskEXIT_CRITICAL(); } if (r == ND_BAD) keep.sig_bad++; puts_(0, r == ND_OK ? "R " : "D "); putu(0, m); putch(0, ' '); putu(0, r == ND_BAD ? now : node.g.last); putch(0, ' '); putu(0, tr_t[m]); puts_(0, "\n"); keep.handled++; keep.ack = m + 1u;   /* the sensor gets its acknowledgement */
                if (r == ND_OK) { evt_t e = {(uint32_t)now, dB}; if (!adv_dead && xQueueSend(qevt, &e, 0) != pdTRUE) drop_evt++; if (node.due) { node_poll(&node, now); uint32_t l = (uint32_t)(now64() - now); if (l > keep.closed_max) keep.closed_max = l; report(now); } } } }
        { uint32_t l = (uint32_t)(now64() - j0); if (l > keep.job_max) keep.job_max = l; }
        if (rep > old && keep.handled >= TR_N && !node.g.W && node.s.done_id + 1u == node.s.next_id) finish();
    }
}
/* ---- uplink: reads closed batches from the journal, signs, sends and waits for finality ---- */
static void uplink_task(void *p)
{
    (void)p; static close_t c; static uint8_t tx[400]; uint32_t hint = node.find, id; UART(1)[2] = 3; if (!tx_init(gw_key)) fatal("key", 0);
    for (;;) { while ((id = finalised + 1u) > published) ulTaskNotifyTake(pdTRUE, portMAX_DELAY);
        uint32_t t0 = NOW(); if (!node_find(id, &hint, &c)) fatal("batch", 1); size_t n = tx_anchor(tx, NONCE0 + c.id - 1u, registry, 1337, c.root, (uint64_t)c.t0hi << 32 | c.t0lo, (uint64_t)c.t1hi << 32 | c.t1lo, c.last - c.first + 1u); uint32_t dt = NOW() - t0; if (dt > up_max) up_max = dt;
        puts_(1, "T "); putu(1, c.id); putch(1, ' '); hex(1, tx, n); puts_(1, "\n");
#if LIVE
        for (uint32_t tries = 0;; tries++) { bool ok = false; for (int k = 0; k < 1500 && !ok; k++) { while (UART(1)[1] & 2u) { if ((char)UART(1)[0] == 'D') ok = true; } if (!ok) vTaskDelay(10); } if (ok) break; puts_(1, "T "); putu(1, c.id); putch(1, ' '); hex(1, tx, n); puts_(1, "\n"); }
#else
        vTaskDelay(FINALITY_MS + (id == 2u ? OUTAGE_MS : 0u));
#endif
        { uint32_t g = NOW() - t0; if (g < MINGAP_MS) vTaskDelay(MINGAP_MS - g); } finalised = id; }
}
/* ---- tick: processor time of the advisor; sudden reset at a pseudo-random tick, possibly inside a flash operation ---- */
static volatile uint32_t ticks_; static uint32_t adv_t0; static bool adv_on;
static uint32_t cyc(void) { uint32_t c = *(volatile uint32_t *)0xE000E018u, p = *(volatile uint32_t *)0xE000ED04u >> 26 & 1u; if (p) c = *(volatile uint32_t *)0xE000E018u; return (ticks_ + p) * 25000u + (24999u - c); }
/* the time is charged at every context switch, so sleeping at the tick does not hide it; the core removes an advisor that has used up its time */
static void charge(void) { uint32_t n = cyc(); adv_tok -= (int32_t)(n - adv_t0); adv_t0 = n; if (ADVBUDGET && adv_tok <= 0 && !adv_dead) adv_dead = 1; }
void trace_in(void) { if (pxCurrentTCB == (void *)&adv_b) { adv_t0 = cyc(); adv_on = true; } }
void trace_out(void) { if (adv_on) { charge(); adv_on = false; } }
void vApplicationTickHook(void)
{ ticks_++; if (adv_on) charge();
  if (RESETS && keep.resets < RESETS) { keep.clock++; if (keep.clock >= keep.next_reset) { keep.resets++; keep.rng = keep.rng * 1664525u + 1013904223u; keep.next_reset = (uint32_t)keep.clock + 200u + keep.rng % (2u * TR_END / RESETS); *(volatile uint32_t *)0xE000ED0Cu = 0x05FA0004u; __asm volatile ("dsb"); for (;;) { } } } }
#define TASK(name, words) static StackType_t name##_s[words] __attribute__((aligned(words * 4))); static StaticTask_t name##_b PRIVILEGED_DATA
TASK(rx, 256); TASK(ver, 1024); TASK(core, 1024); TASK(up, 2048);
static uint8_t q1[16 * 1 * sizeof(msg_t)], q2[QVER * sizeof(msg_t)], q3[QVER * sizeof(evt_t)], q4[sizeof(advice_t)]; static StaticQueue_t b1 PRIVILEGED_DATA, b2 PRIVILEGED_DATA, b3 PRIVILEGED_DATA, b4 PRIVILEGED_DATA;
int main(void)
{
    UART(0)[2] = 1; UART(1)[2] = 3; if (keep.magic != 0x6B656570u) { memset(&keep, 0, sizeof keep); keep.magic = 0x6B656570u; keep.rng = 77u + RSEED; keep.next_reset = 5000u; memset(flash, 0xff, sizeof flash); }
    base = keep.clock; node_boot(&node, BETA, base); booted = true;
    qcore = xQueueCreateStatic(16, sizeof(msg_t), q1, &b1); qver = xQueueCreateStatic(QVER, sizeof(msg_t), q2, &b2); qevt = xQueueCreateStatic(QVER, sizeof(evt_t), q3, &b3); qadv = xQueueCreateStatic(1, sizeof(advice_t), q4, &b4);
    advctx_t *c = (advctx_t *)advmem; _Static_assert(sizeof(advctx_t) <= sizeof advmem, "advisor memory"); advisor_init(&c->a, BETA); c->in = qevt; c->out = qadv; c->rng = 2463534242u + 7919u * RSEED;
    xTaskCreateStatic(rx_task, "rx", 256, 0, 6 | portPRIVILEGE_BIT, rx_s, &rx_b); hv = xTaskCreateStatic(verify_task, "ver", 1024, 0, 2 | portPRIVILEGE_BIT, ver_s, &ver_b);
    hcore = xTaskCreateStatic(core_task, "core", 1024, 0, 5 | portPRIVILEGE_BIT, core_s, &core_b); hu = xTaskCreateStatic(uplink_task, "up", 2048, 0, 3 | portPRIVILEGE_BIT, up_s, &up_b);
    TaskParameters_t tp = {.pvTaskCode = advisor_task, .pcName = "adv", .usStackDepth = 256, .pvParameters = c, .uxPriority = ADVPRIO | (PROTECT ? 0 : portPRIVILEGE_BIT), .puxStackBuffer = advstk,
        .xRegions = {{advmem, 1024, portMPU_REGION_READ_WRITE | portMPU_REGION_EXECUTE_NEVER}, {0, 0, 0}, {0, 0, 0}}, .pxTaskBuffer = &adv_b};
    xTaskCreateRestrictedStatic(&tp, &hadv);
    if (PROTECT) { vGrantAccessToQueue(hadv, qevt); vGrantAccessToQueue(hadv, qadv); }
    *(volatile uint32_t *)0xE000ED24u |= 7u << 16; puts_(0, "BOOT\n"); vTaskStartScheduler(); fatal("sched", 0);
}
extern uint32_t _sidata, _sdata, _edata, _sbss, _ebss, _spd, _epd, _sipd; extern void SVC_Handler(void), PendSV_Handler(void), SysTick_Handler(void);
void Reset_Handler(void) { memcpy(&_sdata, &_sidata, (size_t)((char *)&_edata - (char *)&_sdata)); memset(&_sbss, 0, (size_t)((char *)&_ebss - (char *)&_sbss)); memcpy(&_spd, &_sipd, (size_t)((char *)&_epd - (char *)&_spd)); main(); for (;;) { } }
static void nope(void) { fatal("irq", 0); }
__attribute__((section(".vec"), used)) void (*const vec[48])(void) = {(void (*)(void))0x20400000u, Reset_Handler, nope, Fault_Handler, Fault_Handler, Fault_Handler, Fault_Handler, 0, 0, 0, 0, SVC_Handler, nope, 0, PendSV_Handler, SysTick_Handler, [16 ... 47] = nope};
