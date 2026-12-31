#include "guard.h"
/* Untrusted component: a mistake here can cost performance but not the guarantee. */
#define SAT32 0xFFFFFFFFu
/* 2^16 exp(-k/(16*50)), k = 0..16: decay for k sixteenths of an anchor */
static const uint32_t DEC[17] = {65536, 65454, 65372, 65291, 65209, 65128, 65046, 64965, 64884, 64803, 64722, 64641, 64560, 64480, 64399, 64319, 64238};

advice_t advisor_rule(uint32_t beta, unsigned j)
{
    advice_t a = {SAT32, SAT32, beta};
    if (j >= 1 && j <= 3) a.expo = beta >> (4 - j);
    else if (j == 4) a.expo = 2u * beta;
    else if (j >= 5 && j < 16) { a.count = 1u << (j - 5); a.expo = 4u * beta; }
    else if (j >= 16) { a.age = beta >> (j - 16); a.expo = 4u * beta; }
    return a;
}
void advisor_init(advisor_t *a, uint32_t beta)
{
    for (unsigned j = 0; j < ADV_M; j++) { a->C[j] = 0; a->A[j] = a->W[j] = a->n[j] = 0; a->first[j] = 0; }
    a->last = 0; a->beta = beta; a->acc = 0; a->e = 0; a->any = false;
}
void advisor_arrive(advisor_t *a, uint64_t t, uint32_t w, uint64_t dB)
{
    const uint32_t beta = a->beta, q = beta >> 4 ? beta >> 4 : 1u;
    uint64_t dt = a->any ? t - a->last : 0; if (dt > 0xFFFFFFFFu) dt = 0xFFFFFFFFu;
    uint64_t acc = (uint64_t)a->acc + (dB > beta ? beta : dB); unsigned k = 0;
    while (acc >= q && k < 16) { acc -= q; k++; }
    a->acc = (uint32_t)(acc < q ? acc : 0);
    for (unsigned j = 0; j < ADV_M; j++) {
        const advice_t r = advisor_rule(beta, j);
        if (a->W[j]) {
            uint64_t add = (uint64_t)a->W[j] * (uint32_t)dt, room = r.expo > a->A[j] ? r.expo - a->A[j] : 0; bool fire = false;
            if (r.age != SAT32 && t - a->first[j] > r.age) {
                uint64_t td = a->first[j] + r.age, d = td > a->last ? td - a->last : 0, x = (uint64_t)a->W[j] * (uint32_t)d;
                add = x; fire = true; }
            if (add > room) { add = room; fire = true; }
            a->C[j] += add;
            if (fire) { a->W[j] = 0; a->A[j] = 0; a->n[j] = 0; } else a->A[j] += (uint32_t)add;
        }
        if (k) a->C[j] = (a->C[j] >> 16) * DEC[k] + (((a->C[j] & 0xFFFFu) * DEC[k]) >> 16);
        if (!a->W[j]) { a->C[j] += beta; a->first[j] = t; }
        if (a->C[j] > ((uint64_t)1 << 46)) a->C[j] = (uint64_t)1 << 46;
        a->W[j] = a->W[j] > SAT32 - w ? SAT32 : a->W[j] + w;
        if (++a->n[j] >= r.count) { a->W[j] = 0; a->A[j] = 0; a->n[j] = 0; }
    }
    a->last = t; a->any = true;
}
void advisor_propose(advisor_t *a, advice_t *out)
{
    unsigned b = a->e;
    for (unsigned j = 0; j < ADV_M; j++) if (a->C[j] < a->C[b]) b = j;
    if (a->C[b] + a->beta < a->C[a->e]) a->e = (uint8_t)b;
    *out = advisor_rule(a->beta, a->e);
}
