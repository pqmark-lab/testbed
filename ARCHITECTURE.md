# Architecture

The testbed measures post-quantum primitives, handshakes and firmware-signature delivery on constrained
microcontrollers over emulated satellite, IoT and industrial links. It has four layers. Each talks to its neighbours through one narrow interface, so a board, a library,
a link model or a ground can be replaced without touching the others.

```
 ┌──────────────────────┐  SLIP over UART   ┌──────────────────┐   UDP datagrams   ┌──────────────────────┐
 │ 1. Firmware harness  │ ◄───────────────► │ 2. Link emulator │ ◄───────────────► │ 3. Ground            │
 │ and E2 client (MCU)  │  FTDI or the      │ emulator/        │   1 datagram =    │ Raspberry Pi 4;      │
 │ firmware/            │  probe's VCP      │                  │   1 packet        │ ground/              │
 └──────────▲───────────┘                   └────────▲─────────┘                   └──────────▲───────────┘
            │ flash (ST-LINK, Debug Probe)            │ profile + seed in, frame log out       │ ssh: server start,
            │ GPIO trigger -> PPK2                    │                                        │ logs back
 ┌──────────┴─────────────────────────────────────────┴────────────────────────────────────────┴──────────┐
 │ 4. Orchestrator (bench computer, orchestrator/): campaigns -> runs -> data/raw/ -> data/processed/        │
 └────────────────────────────────────────────────────────────────────────────────────────────────────────┘
```

For E2 to E4 the link emulator runs on the Raspberry Pi beside the ground server (`docs/ground.md`); the board, its
debug probe and the power analyser stay on the bench computer.

| Layer | Lives in | In release 1.0.1 (registry: `orchestrator/registry/`) |
|---|---|---|
| 1. Firmware | `firmware/harness/` (E1 images), `firmware/e2_client/` (E2 to E4), one directory per board | NUCLEO-L4R5ZI-P, NUCLEO-L552ZE-Q (two units), Raspberry Pi Pico 2 (Cortex-M33 and Hazard3 cores) |
| 2. Link emulator | `emulator/`, profiles in `emulator/profiles/` | ideal, LEO narrow and broad, NB-IoT, OT serial |
| 3. Ground | `ground/` (`e2_server`, E4 signing and vectors) | the Raspberry Pi 4 ground station; the earlier-campaign runs used the same server on the bench computer |
| 4. Orchestrator | `orchestrator/`, `scripts/`, `campaigns/` | the runner, the summaries, the reports, the data bundle |

## 1. Firmware

**The harness** (`firmware/harness/`) runs the crypto under test behind **one C interface**, `crypto_iface.h`: a
`crypto_alg_t` descriptor per parameter set, filled by one adapter per library (`adapter_<lib>.c`), so `make LIB=...`
selects exactly one library. The libraries are git submodules under `libs/` (pinned, never modified).

- **E1 image:** cycles of each operation by the core's cycle counter (DWT `CYCCNT` on Cortex-M, `mcycle` on Hazard3),
  the stack's high-water mark by pattern fill, a GPIO trigger around each operation for the PPK2's energy. One CSV row
  per operation, **schema 5** (`bench.h`; a CRC-16 as the last field; `orchestrator/schema.md`). The harness also
  builds images for tests that are not part of this release (selected by their own make options); their code stays in
  the source and is not tested here.
- **Options:** `firmware/harness/options.tsv` is the one table of the build options (name, default, values,
  description), and `options.mk` is generated from it (`make options` lists them). The build directory's suffixes and
  `board_config.h` are written by hand in the Makefile, because together they are the image's identity (its directory
  and its build id); a test holds every variable they read to the table.
- **Every image records its commit** (`fw_commit.h`); `orchestrator/provenance.py` refuses to flash one built at
  another commit.

**The E2 client** (`firmware/e2_client/`) is a bare-metal wolfSSL DTLS 1.3 client (pinned wolfSSL, `THROTTLE=on` by
default) on the L552: the handshake cells a to h (`e2_cells.c`), the application echo, E3's idle states and session
events, E4's firmware-signature delivery.

## 2. Link emulator

Takes SLIP frames from the serial port and turns them into UDP datagrams, and back. Every frame passes through a link
profile: delay, rate with queueing behind a bounded transmit buffer, MTU drop, seeded Gilbert-Elliott loss, and
optionally a time-varying satellite pass. Each run writes a per-frame CSV and a JSON sidecar (seed, profile SHA-256,
versions). The emulator never parses what it carries. See `emulator/README.md`.

## 3. Ground

`ground/e2_server/` is the E2 ground server: a wolfSSL DTLS 1.3 echo server taking the client's run parameters as
options, so both ends run with the same settings (`orchestrator/e2_servers.py` starts it per trial). The ground
station is a Raspberry Pi 4 (`docs/ground.md`).

## 4. Orchestrator

- **Campaigns** (`campaigns/`, `campaigns/final/`, `campaigns/ext/`): YAML files of blocks, each one experiment on one
  board with fixed and swept parameters. `orchestrator/campaign.py` validates and expands a file into runs (each
  with its image key and its estimate); each experiment's parameters, checks, make arguments and script environment
  are in `orchestrator/experiments/` (`e1`, `e2` for E2 to E4).
- **The runner** (`orchestrator/run.py`) runs a campaign: builds each image, refuses one not built at the checkout's
  commit, runs it through `scripts/e1_harness.sh` or `scripts/e2_run.sh`, resumes after an interruption from its
  state file, and writes every run under `data/raw/<exp>/<board>/.../<run>/` with a manifest
  (`orchestrator/manifest.py`: commands, flashed images and their SHA-256, every file's hash, the campaign).
- **Data:** `data/raw/` is add-only and byte-exact as recorded, apart from the private values this release replaced
  (`data/raw/EXPORT_SHA256SUMS.tsv`); `data/run_validity.csv` is the ledger of runs ruled invalid or superseded.
- **Processing:** the summaries (`e1_summary`, `e2_summary`, ...) and the reports' generated tables, all from
  `data/raw/` into `data/processed/` and `docs/`; `orchestrator/index.py` builds the results index;
  `scripts/regen_reports.sh` reruns every generator (the top-level README, "How to run").
- **The data bundle:** `orchestrator/bundle.py` writes the data bundle (schema in `release/pqmark_schema.json`) from
  the source record `release/sources/1.0.1.json`.

## Reproducibility: what "reproducible from its commit" means

A run is reproducible from its commit when building its image at that commit, with the run's make arguments, gives
**the same loadable bytes** (`objcopy -O binary` of the ELF) as the image the manifest records, and its host-side
processing gives the same derived files. The ELF's own SHA-256 is a weaker identity: an incremental build can carry
stale debug sections (`.debug_line`, `.debug_str`) while its loadable bytes are identical, and the ELF's hash can
depend on where the checkout is (the debug sections record build paths), so a rebuild elsewhere is compared by its
loadable bytes. A manifest names its image twice: `images` (equal to the ELF's entry under `files` where the run has
one) is the SHA-256 of the ELF copied into the run directory, the image that was flashed, and is the image's
identity; `campaign.image_sha256` is what the runner had for the run's image key when it started the segment. In
this release the two agree in every manifest that records both (262 of 266; the other four do not record `campaign.image_sha256`). Later manifests also record the loadable bytes' SHA-256 (`images_loadable`);
none of this release's runs has it.

## Interfaces

| Between | Interface | Defined in |
|---|---|---|
| crypto library ↔ harness | `crypto_alg_t` descriptors and `kem_*` / `sig_*` wrappers; one adapter per library | `firmware/harness/crypto_iface.h` |
| board ↔ harness | init, trigger pin, UART write (and read, where the board has a receive path), idle | `firmware/harness/bench_platform.h` |
| harness → orchestrator | CSV schema 5 (one row per operation, CRC-16 last) | `firmware/harness/README.md`, `orchestrator/schema.md` |
| client ↔ emulator | SLIP (RFC 1055) frames on the UART; one frame per packet | `emulator/slip.py` |
| emulator ↔ ground | UDP; one datagram per packet | `emulator/endpoints.py` |
| orchestrator → emulator | `python -m emulator --profile … --seed … --log …` | `emulator/cli.py` |
| emulator → data | frame CSV (`timestamp,direction,length,action,queue_delay_ms`) and `.meta.json` | `emulator/framelog.py` |
| build options | `options.tsv` → `options.mk` | `firmware/harness/options.tsv` |
| campaign → runs | YAML blocks → runs with image keys; per-experiment checks | `orchestrator/campaign.py`, `orchestrator/experiments/` |

Python: host-side code runs inside `.venv/`, Python 3.12 to 3.14.
