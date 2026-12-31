#!/bin/sh
cd "$(dirname "$0")"
get() { git clone -q "$1" "$2" && git -C "$2" checkout -q "$3"; }
get https://github.com/FreeRTOS/FreeRTOS-Kernel FreeRTOS-Kernel 0218bddf1ed7eee464ebfa432f73781d2030312d
get https://github.com/LoupVaillant/Monocypher Monocypher 00264d3760640524f3a542d5f14d514169ac4471
get https://github.com/bitcoin-core/secp256k1 secp256k1 ea4bb77ad06c3e1704c1945e6019614af2098608
