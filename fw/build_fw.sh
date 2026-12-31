#!/usr/bin/env bash
# build_fw.sh TRACEDIR OUT [extra defines]
set -e; T=$(realpath "$1"); O=$2; shift 2; cd "$(dirname "$0")"; M=../ext/Monocypher/src; S=../ext/secp256k1; K=../ext/FreeRTOS-Kernel; P=$K/portable/GCC/ARM_CM3_MPU
SF="-DECMULT_WINDOW_SIZE=2 -DCOMB_BLOCKS=2 -DCOMB_TEETH=5 -DENABLE_MODULE_RECOVERY=1 -DUSE_EXTERNAL_DEFAULT_CALLBACKS=1"
arm-none-eabi-gcc -mcpu=cortex-m3 -mthumb -O2 -g -ffunction-sections -fdata-sections -w $SF "$@" -I"$T" -Irtos -I$K/include -I$P -I$M -I$M/optional -I$S/include -I$S -T rtos/fw.ld -nostartfiles -Wl,--gc-sections -Wl,-Map="$O.map" \
 rtos/main.c node.c guard.c advisor.c crypto.c tx.c reading.c $M/monocypher.c $M/optional/monocypher-ed25519.c $S/src/secp256k1.c $S/src/precomputed_ecmult.c $S/src/precomputed_ecmult_gen.c \
 $K/tasks.c $K/queue.c $K/list.c $K/event_groups.c $K/stream_buffer.c $K/timers.c $P/port.c $P/mpu_wrappers_v2_asm.c $K/portable/Common/mpu_wrappers_v2.c --specs=nano.specs --specs=nosys.specs -o "$O"
