# GUARD-E: guarded blockchain commitment for IoT gateways (embedded version)

Code for "Guarded Online Scheduling of Blockchain Commitments in IoT Sensor Networks with Edge Computing: Embedded Software Design and Verification".

**No physical board was used.** Timing comes from cycle bounds, static analysis and emulation (QEMU, Unicorn).

| Folder | Content |
|---|---|
| `fw/` | C sources: `guard.c` (scheduler: slack against a simulated balance rule), `advisor.c` (29 rules), `node.c` (journal, recovery), `crypto.c`, `tx.c`, `reading.c`, `direct.c` (double-precision port), `rtos/` (FreeRTOS firmware) |
| `py/` | cycle emulator, WCET tool (`wcet.py`), firmware runs and fault injection (`fw_*.py`), response times (`rta_check.py`), configuration tool (`config_tool.py`), live ledger (`live.py`) |
| `host/` | host builds, power-cut campaign (`crash.c`, `crash_all.sh`) |
| `verify/` | CBMC harnesses, Z3 proofs (`prove.py`), exhaustive and random tests (`exhaust.c`) |
| `code/` | trace simulator (`shadow.py`: GUARD; `guard.py`: the earlier budget of twice the optimum, kept as a comparison), baselines, policy experiments, other guards and trained advisors (`guards.py`, `renewal.py`), generators of all numbers, tables and figure data |
| `results/` | result files of all experiments |
| `data/` | public arrival traces; see `data/README.md` |

## Setup
Ubuntu 24.04: `apt install qemu-system-arm gcc-arm-none-eabi cbmc`; `pip install -r requirements.txt`; `sh ext/fetch.sh` (FreeRTOS kernel, Monocypher, libsecp256k1 at fixed commits; Besu 24.12.2 is needed only for `live.py`).
Traces: see `data/README.md`. AMPds2 is not redistributed.

## Reproduce
| Step | Command | Time |
|---|---|---|
| tables and plot data from the stored results (written to `output/`) | `make tables` | 1 min |
| embedded timing, WCET, design space | `make timing` | 25 min |
| proofs, model checking, exhaustive tests (also with credit renewal) | `make verify` | 40 min |
| power cuts and seeded faults | `make crash` | 20 min |
| firmware: faults, scenarios, response times | `make firmware` | 30 min |
| live ledger (needs Besu and Java 21) | `make live` | 25 min |
| policy experiments | `make policy` | 45 min |
Times are for two cores at 2.3 GHz.

## Licence
Code: MIT. The traces keep the terms of their owners, listed in `data/README.md`.
