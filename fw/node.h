/* Gateway core: journal, batching and recovery.  No operating-system calls, so the same file runs in the firmware and in the crash tests. */
#ifndef NODE_H
#define NODE_H
#include "guard.h"
#include "crypto.h"
#define SEC_WORDS 1024u                 /* 4 KiB flash sector */
#ifndef SEC_N
#define SEC_N 16u
#endif
#ifndef NSENS
#define NSENS 64u                       /* sensor identifiers must be below NSENS */
#endif
#define MSG 32u
/* flash driver: words can be programmed once after a sector erase */
extern const uint32_t *fl_ptr(uint32_t word); extern void fl_write(uint32_t word, uint32_t v); extern void fl_erase(uint32_t sector); extern void fl_read(uint32_t words);   /* fl_read: tells the driver how much is read, for its timing */
typedef struct { uint32_t slo, shi, as, ws, tlo, thi;
#if G_RENEW
    uint32_t kr;
#endif
} snap_t;                       /* guard state right after a commit: slack, exposure and weight of the shadow batch, time */
typedef struct { uint32_t epoch, next_id, done_id, next_seq, closed_seq; snap_t g; uint32_t seen[NSENS]; } state_t;
typedef struct { uint32_t id, first, last; uint32_t t0lo, t0hi, t1lo, t1hi; snap_t g; uint8_t root[32]; } close_t;
typedef struct { uint32_t seq, tlo, thi; uint8_t msg[MSG], sig[64]; } rec_t;
/* maxid: newest batch that owns a record of the sector; a pending reading belongs to the batch that will be closed next */
typedef struct { state_t s; guard_t g; merkle_t mk; uint32_t sec, pos; uint64_t t0, t1; uint32_t maxid[SEC_N]; bool live[SEC_N], due; uint32_t torn, dur_done, find; close_t last; } node_t;   /* dur_done: finality already recorded in flash; find: sector of the first batch that is not final, set by node_boot */
typedef enum { ND_OK, ND_DUP, ND_FULL, ND_BAD } nd_t;
void node_boot(node_t *n, uint32_t beta, uint64_t now);
nd_t node_reading(node_t *n, uint64_t t, const uint8_t msg[MSG], const uint8_t sig[64], const advice_t *adv, uint32_t *dB);  /* ND_OK: durable, may be acknowledged; ND_BAD: identifier out of range */
bool node_poll(node_t *n, uint64_t now);          /* commits a batch whose deadline has passed; true if one was closed */
uint64_t node_deadline(const node_t *n);
bool node_find(uint32_t id, uint32_t *hint, close_t *c);     /* reads a closed batch from flash; may run beside the core task, because sectors that are not final are never erased */
void node_done(node_t *n, uint32_t id);           /* batches become final in order */
#endif
