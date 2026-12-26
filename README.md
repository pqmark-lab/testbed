# PQMark Testbed, release 1.0.2

Hardware-in-the-loop measurements of post-quantum cryptography (ML-KEM, ML-DSA, SLH-DSA, LMS) on constrained
microcontrollers, over emulated satellite, IoT and industrial links. This repository is the code, the recorded runs
and the commands that regenerate every table, report and figure of release 1.0.2 from those runs.

**Release 1.0.2** adds two findings to the data bundle and describes the release types ([Releases](#releases)). It
has no archive of its own: its data are those of release 1.0.1 (tag `v1.0.1`, DOI
[10.5281/zenodo.25531425](https://doi.org/10.5281/zenodo.25531425)). No measurement, run or row changed; under `data/`,
the only difference is the title line of `data/raw/NOTICE`. The results can be browsed at
[pqmark.org](https://pqmark.org).

## What release 1.0.2 contains

| experiment | what it measures | boards | runs |
| --- | --- | --- | --: |
| E1 | primitive cost: cycles, RAM, flash, energy | NUCLEO-L4R5ZI-P (Cortex-M4); NUCLEO-L552ZE-Q (Cortex-M33, two units); Raspberry Pi Pico 2 (RP2350: Cortex-M33 and RISC-V Hazard3) | 114 |
| E2 | the DTLS 1.3 handshake over an emulated link | NUCLEO-L552ZE-Q against the ground station | 95 |
| E3 | energy per session | NUCLEO-L552ZE-Q, Nordic PPK2 | 14 |
| E4 | firmware-signature delivery and verification | NUCLEO-L552ZE-Q, Nordic PPK2 | 22 |

Every run is a directory under `data/raw/<experiment>/<board>/...` with its manifest (seed, commits, build and run
commands, file hashes). The data bundle built by the commands below (`runs/bundle`) lists every run in its run index
and holds the rows of each experiment and of the paired E2 comparisons. The reports are in `docs/`
(`docs/e1_combined_report.md`, `docs/e2_report.md`, `docs/e3_report.md`, `docs/e4_report.md`).

The dataset stands on its own. `papers/` holds, for each paper that uses it, a map from that paper's numbers to the
data, and the documentation the paper refers to. The paper on DTLS 1.3 reliability that rests on E2 (submitted, not
yet published) has its own folder,
[`papers/dtls13-reliability/`](papers/dtls13-reliability/README.md): where each of its numbers comes from.

**Hardware.** The ground side of E2 to E4 is a Raspberry Pi 4 that hosts the link emulator (`emulator/`) and
`ground/e2_server`, a wolfSSL DTLS 1.3 server (`docs/ground.md`); the board, its debug probe and the power analyser
(a Nordic PPK2) stay on the bench computer, which runs the orchestrator (`orchestrator/`). The board reaches the ground
through an FTDI USB-serial adapter with SLIP framing. The earlier-campaign runs that the paper compares against ran
the same server on the bench computer; runs from November 2026 on record their ground (`ground.json`), the 18
earlier-campaign segments have no such record. Wiring: `docs/wiring_l552zeq.md`, `docs/wiring_pico2.md`.

## What is not in this release, and why

The tree and the counts below are listed file by file in [`EXPORT_CHANGES.md`](EXPORT_CHANGES.md).

- **Firmware images that link wolfSSL or wolfCrypt** (GPLv3): the E2, E3 and E4 client images and E1's wolfCrypt
  images are not distributed. Each run directory that lost one has a `RELEASE_STRIPPED.json` with the image's
  SHA-256; rebuild it from the run manifest's commands and wolfSSL's source at the pinned commit.
- **E1's libcrux images** carry their build directory's path in their flashed bytes, so they cannot be scrubbed
  without changing what was measured; they are withheld the same way. The other E1 images ship.
- **Linker maps of those images and the ground's `ground_check.json`**: no released number needs them and they carry
  private values (paths, host names, serials); each is named, with its SHA-256, in its `RELEASE_STRIPPED.json`.
- **The PPK2 sample captures** (`ppk2_raw.bin`, from 7 MB to over 700 MB per run) are not in the repository. Their SHA-256 is
  in each run's manifest; the energies computed from them (`e2_energy.csv`, `e3_segments.csv` and the E1 energy
  rows) are.
- **Runs, libraries and boards not in release 1.0.2** are not here, and nor are the development history, notes and
  drafts. Commit identifiers are explained below.

**Code for other libraries and boards.** The source keeps build options and code paths for libraries and boards that
are not part of this release; they are not tested here, and comments may refer to development documents that are not
published. Comments and run notes number the development stages ("stage 9", "stage 15"): the order in which the
testbed's parts were built, kept so that a note's date and context still read in sequence.

**Test keys.** `data/certs/test/` holds the six private keys of the E2 test PKI (a CA and a server key for each of
P-256, ML-DSA-44 and ML-DSA-65; its README is headed TEST ONLY): the handshakes were measured with them, and they
protect nothing. A secret scanner will report them.

**Private values replaced.** Some recorded files carried private values (paths, host names, serials, addresses);
these were replaced by placeholders, every other byte kept. Such a file no longer matches the SHA-256 its manifest
recorded: `data/raw/EXPORT_SHA256SUMS.tsv` gives both hashes for each (`data/raw/README.md`).

**Commit identifiers** in the run manifests and in the data bundle (`testbed_commit`; a manifest's `repo.commit` and
`campaign.commit`) refer to the development history, which is not published. The published source for all of them
is the release tag `v1.0.2` (`v1.0` and `v1.0.1` for releases 1.0 and 1.0.1); [`release/sources/1.0.2.json`](release/sources/1.0.2.json)
records the development commit the bundle was built from beside that tag, a manifest's `campaign.file_sha256` is
that of the campaign file as it stood at its run's commit, and the library commits (`libs.<name>.commit`) are those
of the libraries' own repositories.

**Run identifiers** (the run directory names) are data and are kept as recorded: campaign names are historical labels
and carry no meaning beyond identifying the campaign.

**Recorded inputs.** A few files are inputs, not outputs: the commands below read them and do not regenerate them
from this release's runs. They ship as recorded:
- `data/processed/e2/e2_flight_size.csv`: each cell's largest handshake flight per MTU, which `scripts/e2_run.sh`
  checks each run against (`python -m orchestrator.e2_flight_size --crosscheck` compares it with every flight this
  release's runs recorded);
- `data/processed/qualified_at.csv` and `data/processed/e2/planned_tags.csv`: when each component was qualified, and
  the campaign tags as planned;
- `data/processed/e2/paper1_p3/` and `data/processed/e2/wolfssl_report/` (`host_repro/`, `hrr_repro/`,
  `hrr_repro_master_20261115/`): host reproductions of the two wolfSSL cases the submitted paper reports;
- the 18 earlier-campaign run segments under `data/raw/e2/` whose medians the submitted paper's Table 4 reproduces
  (`papers/dtls13-reliability/README.md`).

## Clone and set up

```sh
git clone --recurse-submodules https://github.com/pqmark-lab/testbed.git pqmark-testbed
cd pqmark-testbed
python3 -m venv .venv          # Python 3.12 to 3.14
.venv/bin/pip install -r requirements.txt
```

The libraries are git submodules under `libs/`, pinned at the commits listed in [`NOTICE`](NOTICE), and are never
modified. `libs/pico-sdk`'s own submodules are not needed: `git submodule update --init libs/pico-sdk` without
`--recursive` skips them. This release has no archive of its own. Starting from release 1.0.1's archive instead of a
clone (it has no `.git` directory and no library files), fetch each library into `libs/<name>/` from the repository
`.gitmodules` names, at the commit that its `release/sources/1.0.1.json` lists under `submodules` (the same commits as
[`release/sources/1.0.2.json`](release/sources/1.0.2.json)).

Toolchains (pinned in `orchestrator/registry/toolchains.yaml`, release and archive SHA-256):
- Arm GNU Toolchain 13.3.Rel1 (`arm-none-eabi`), in `/opt/arm-gnu-toolchain-13.3.rel1`: every Cortex-M image;
- xPack GNU RISC-V Embedded GCC 15.2.0-1 (`riscv-none-elf`), in `~/toolchains/xpack-riscv-none-elf-gcc-15.2.0-1`
  (`RISCV_GCC_DIR` overrides): the Pico 2's Hazard3 images; the RISC-V build test is skipped without it;
- for board runs only: OpenOCD 0.12.0 (the NUCLEOs' ST-LINK) and the Raspberry Pi build of OpenOCD with
  `target/rp2350.cfg` (the Pico 2 through its Debug Probe).

## How to run

From the repository root, in a clone with its submodules and `.venv` (above). The release's clean-room test runs every
command in this section, in this order, in a fresh clone.

**Tests (no hardware).**

```sh
make -C firmware/harness test
make -C firmware/e2_client test
.venv/bin/python -m pytest -q
```

The C unit tests of the harness and of the E2 client, then the Python suite. A test whose input is not in the tree
(a board image, the development history) is skipped and says which input it needs.

**Regenerate the processed data and the reports from `data/raw`.**

```sh
.venv/bin/python -m orchestrator.dropped_rows
.venv/bin/python -m orchestrator.index --db data/index.sqlite --summaries
bash scripts/regen_reports.sh
.venv/bin/python -m orchestrator.e4_report --check
```

The first three rewrite `data/processed/` and the generated blocks of `docs/`; on an unmodified checkout `git status`
shows no change afterwards. Each generator also takes `--check`, which regenerates in memory and exits 1 if a
committed file differs (the last line is one example). Among them, `orchestrator.e2_ch2_first_fragment` counts, from the
released E2 runs' link captures, whether the server answered a fragmented second ClientHello before its first fragment
(the one with the cookie) arrived, and what a lost first fragment cost (`data/processed/e2/e2_ch2_first_fragment.md`).

**The data bundle** (every result row, with its run, seed and firmware hashes):

```sh
.venv/bin/python -m orchestrator.bundle runs/bundle --source release/sources/1.0.2.json
```

**The paper's host reproductions** (about 25 minutes, no hardware):

```sh
bash scripts/reproduce_host.sh
```

It builds the ground server and the host E2 client with and without the resend throttle, runs the three cases over
the emulated link five times each, and compares each run's outcome and error code with
`data/processed/e2/paper1_p3.csv`. Times are wall clock; they differ from the recorded ones by milliseconds, and the
script prints both.

**A board run** needs:

- the board: NUCLEO-L4R5ZI-P, NUCLEO-L552ZE-Q or Raspberry Pi Pico 2;
- its probe: the NUCLEO's own ST-LINK, or a Raspberry Pi Debug Probe for the Pico 2;
- the data link: an FTDI USB-serial adapter;
- for energy, a Nordic PPK2;
- for E2 to E4, the ground station (`docs/ground.md`).

Wiring: `docs/wiring_l552zeq.md` and `docs/wiring_pico2.md`. Each file in `campaigns/final/` is one run group. With
`--dry-run` the runner lists the runs and their time estimate and touches no device:

```sh
.venv/bin/python -m orchestrator.run campaigns/final/final_e1_l552_open.yaml --dry-run
```

Without `--dry-run` it builds each image at the checkout's commit, flashes it, and records each run under `data/raw/`
with its manifest.

## Licence

- **Code, Apache License 2.0** ([`LICENSE`](LICENSE)): `firmware/`, `emulator/`, `ground/`, `orchestrator/`, `scripts/`,
  `tests/`, `campaigns/` and `release/`.
- **Data and text, Creative Commons Attribution 4.0** ([`LICENSE-DATA`](LICENSE-DATA)): `data/`, the data bundle, `docs/`
  and `papers/`.
- The libraries under `libs/` keep their own licences; [`NOTICE`](NOTICE) lists them with the licence texts that ship
  with the firmware images.

## Releases

There are two kinds of release:
- **Data release** (x.y): adds or changes measurements, runs or rows; a Zenodo version with its own DOI and archive.
- **Patch release** (x.y.z): no measurement, run or file under `data/` changes; a repository tag only, citing the DOI
  of the data release whose data it carries.

Release 1.0.2 is the first patch release, with one exception: the title line of [`NOTICE`](NOTICE) no longer names a
version, and `data/raw/NOTICE`, its copy, changes with it. From then on nothing under `data/` changes between data
releases. Each patch release is checked against the release before it:
1. `git diff --stat v1.0.1 v1.0.2 -- data/` shows `data/raw/NOTICE` only, and only its title line (for a later patch
   release, nothing);
2. the two tags list the same files under `data/` with the same contents (`git ls-tree -r <tag> -- data/`), apart from
   check 1's exception;
3. the data bundle's rows files are byte-identical and its run index is the same;
4. the bundle's `source.dataset_doi` is the DOI of the data release whose data it carries;
5. no file names a DOI or an archive for the patch release itself.

| release | tag | kind | DOI |
| --- | --- | --- | --- |
| 1.0 | `v1.0` | the first release | [10.5281/zenodo.25175173](https://doi.org/10.5281/zenodo.25175173) |
| 1.0.1 | `v1.0.1` | names and wording corrected, one note; its own Zenodo version (before these two kinds were defined) | [10.5281/zenodo.25531425](https://doi.org/10.5281/zenodo.25531425) |
| 1.0.2 | `v1.0.2` | patch release: two findings, these notes | none of its own: its data are release 1.0.1's |

## How to cite

N. Quadar and A. Chehri, "PQMark Dataset: post-quantum cryptography on constrained microcontrollers over emulated
satellite, IoT and industrial links", version 1.0.1, Zenodo, 2026. https://doi.org/10.5281/zenodo.25531425

Release 1.0.2 has no archive of its own: cite release 1.0.1's DOI above for the data, and the tag `v1.0.2` of
https://github.com/pqmark-lab/testbed for the code and text. [`CITATION.cff`](CITATION.cff) gives the same in
machine-readable form.
