# Campaigns

A campaign is a YAML file here, `campaigns/<name>.yaml`. A run is a function of that file and a commit:
- **Run ids:** `python -m orchestrator.run campaigns/<name>.yaml` expands the file into runs with every parameter explicit and names them `<name>-<commit7>-<index>`.
- **State:** progress is kept in `campaigns/<name>.state.json`, git-ignored, so the same command resumes after any interruption.
- **Dry run:** `python -m orchestrator.campaign campaigns/<name>.yaml` (or `orchestrator.run --dry-run`) prints the expanded list and the estimated board time without touching the hardware.

## Annotated example

```yaml
name: smoke                    # must equal the file name; [a-z0-9_-]+
description: >                 # free text, kept in every manifest's notes
  ...
valid_from_commit: d89f55e     # a run is valid only at this commit or a descendant:
                               # the runner refuses older checkouts
seed_base: 1                   # client and server seed of trial 0 (trial t: seed_base + t);
                               # a block may set its own seed_base
link_seed: 1                   # emulator --seed; its loss models are reseeded per trial (link_seed:trial)
defaults:                      # per experiment, merged under every block of that experiment
  e1: {lib: mlkem_native, impl: c, clock: ref, iterations: 100, msg_bytes: 59, energy: false, idle_ms: 0}
  e2:
    crypto: asm                # wolfSSL variant: asm | generic (registry: libraries.wolfssl.impls)
    cookie: "on"               # quoted: YAML would read on/off as booleans
    client_rto_ms: 2000        # client initial DTLS timer (whole seconds)
    server_rto_ms: 2000        # ground server's (own server only; the example server is fixed at 1000)
    client_retrans_rn: 3       # DTLS13_RETRANS_RN_SIZE of the client image: 3 | 16
    server_retrans_rn: 3       # of the ground server build: 3 | 16
    mtu: auto                  # min(1400, the profile's MTU)
    baud: 921600               # USART2 / FTDI data link
    trials: 3                  # per run (one image, one emulator, one server per trial)
    server: own                # own (ground/e2_server) | example
    allow_rto_collapse: false  # true to run a link where one datagram takes more than RTO/2
    app_timeout_ms: 30000      # echo deadline
blocks:
  - experiment: e1
    board: l552zeq             # registry: orchestrator/registry/boards.yaml
    fixed: {algs: [ML-KEM-768]}  # one algorithm per image for the native libraries
  - experiment: e2
    board: l552zeq
    sweep:                     # the block expands to the product, in this order
      cell: [a, g]
      profile: [ideal, leo_narrow]
      pass_phase: [0, 240]     # seconds into the pass (or "seeded"); a continuous profile
                               # (ideal) gets one run with pass_phase null
```

**Parameters.**
- **e1:** `lib, impl, algs, clock, iterations, msg_bytes, energy, idle_ms`.
- **e2:** `cell, crypto, cookie, client_rto_ms, server_rto_ms, client_retrans_rn, server_retrans_rn, mtu, baud, profile, pass_phase, trials, server, allow_rto_collapse, app_timeout_ms`.
- **Errors:** a missing parameter is an error; nothing is filled in silently.
- **e3:** validates, but the runner refuses it (not implemented).

**Images.** Runs that differ only in host-side parameters (profile, pass phase, server RTO and window, cookie) share one firmware image, keyed by `image_key` and built once.

## Extension campaign: the Pico 2 as a second E3/E4 terminal (planned)

the maintainer's decision (2026-11-07), the decision (2026-11-08 03:00Z); not part of `campaigns/final/`, after its
`final-2026-11-07-complete` tag and the first archive; tag `ext-pico2-e3e4-<date>`.

- **Why:** E2-E4 measure the link and the stack on one terminal; a second terminal from a second vendor tests whether
  the energy structure (idle dominates; the handshake at most 1 %) and the E4 structure (verify in ms, delivery in
  minutes) hold on other silicon and other sleep modes. The Pico's idle floors are the new data.
- **E3 on the Pico 2 (M33):** the E2 client ported to the RP2350 (wolfSSL, as the L552 client; UART0 to FTDI #2 as the
  data link to the Pi, FTDI #1's twin path; the PPK2 on the Pico as at D5); idle states busy, wfi and the RP2350's
  sleep / dormant modes; cells a, g, f, h on ideal and leo_narrow phase 240, 30 trials; the E3 report's pass budget
  beside the L552's.
- **E4 on the Pico 2:** the four verifiers' verify times and stack on both cores from the E4 harness; delivery with
  resume (ECDSA and SLH-DSA on leo_narrow, 10 trials) only if the client port exists.
- **Rig:** about 2 days; one bench step (the PPK2 back on the Pico, the D5 meter check).

