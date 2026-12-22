# e2_client: DTLS 1.3 client with ML-KEM (wolfSSL), E2 feasibility spike

One trial is:
1. a trial marker to the link emulator (`link_mark()`: the emulator restarts
   the pass phase and reseeds its loss models; `emulator/trials.py`);
2. a DTLS 1.3 handshake as client;
3. one 64-byte application record and its echo. DTLS never resends
   application data, so the client sends the record again up to 3 times,
   every `RTO_MS`, until the echo arrives or `APP_TIMEOUT_MS` (30 s) has
   passed since the first copy. Both bound every wait inside the read loop
   (stage 9; before, a lost echo cost 127-156 s of wolfSSL's doubling
   timeouts). The row reports `hs_result`, `app_result` and `app_retries`
   apart from `result`;
4. close.


Every datagram on a SLIP link (board, `e2_client_host_slip`) is a frame
with a CRC-16; frames from the emulator that fail it are dropped and
counted (`rx_crc_dropped`).

The same code (`e2_client.c`) runs on the NUCLEO-L552ZE-Q and on the host.
It sees the transport only through `firmware/common/link_iface.h`.

| Build | Link under `link_iface.h` | Output |
| ----- | ------------------------- | ------ |
| host (`make host`): `e2_client_host` | `link_udp_host.c`: a UDP socket to the server | stdout |
| host: `e2_client_host_slip` | `link_slip_uart.c` + `port_host_fd.c`: SLIP on a pty, then the link emulator, then UDP | stdout |
| board (`make BOARD=l552zeq CELL=a`) | `link_slip_uart.c` + `port_l552_usart2.c`: SLIP on USART2 to the FTDI, then the link emulator, then UDP | VCP (LPUART1) |

## Library

wolfSSL `v5.9.4-stable` (`libs/wolfssl`, never modified) is compiled out
of tree. Its whole configuration is `user_settings.h`:
- DTLS 1.3, client only;
- groups X25519MLKEM768, ML-KEM-768 (pure) and X25519;
- ECDSA P-256 and ML-DSA-44/65 verify;
- PSK;
- one suite: TLS13-AES256-GCM-SHA384;
- `WOLFSSL_SMALL_STACK`;
- no filesystem, sockets or OS;
- custom I/O callbacks and allocator hooks.

**Measurement-only settings: a restricted, test-only TLS 1.3 / DTLS 1.3 profile.** These change what a production client would do, so state them with any E2 figure:
- **Seeded randomness:** wolfSSL's DRBG is seeded from a deterministic stream, `SEED + trial` (`CUSTOM_RAND_GENERATE_SEED = e2_seed`). This is for reproducibility. Wire byte counts and formats are unaffected, and so is the timing of the client's operations: key generation, encapsulation and verification do not depend on the random values. The ground server is seeded the same way. Production firmware must not do this; it must seed from a hardware TRNG (`orchestrator/schema.md`, "Seeded randomness").
- **Certificate dates and the resend throttle (`THROTTLE`, 2026-10-25):** certificate validity dates are never checked (no wall clock). How this is done changes wolfSSL's retransmission:

  | `THROTTLE` | Defines | Certificate dates | DTLS 1.3 resend throttle (`DTLS13_MIN_RTX_INTERVAL`, 1000 ms, `Dtls13RtxSendBuffered`) | Runs |
  | --- | --- | --- | --- | --- |
  | `off` | `NO_ASN_TIME` | not checked | compiled out (it sits under `#ifndef NO_ASN_TIME`) | every E2 run before 2026-10-25 |
  | `on` (default since 2026-10-25) | `TIME_OVERRIDES`: `XTIME` = `e2_time()`, seconds from 2026-01-01T00:00:00Z on the cycle counter that SysTick extends; `XGMTIME` = `e2_gmtime()` (`gmtime_r`); `NO_ASN_TIME_CHECK` | not checked | compiled in, as wolfSSL ships it | `e2_throttle` and later |

  The banner and `e2.csv` say which (`throttle`); host builds with `THROTTLE=on` go to `build/e2_client/host-thr/`, board images get `-thr` in their build directory. The ground server is a standard CMake build of wolfSSL and always has the throttle.
- **No hostname check:** no `wolfSSL_check_domain_name` / SNI; the chain is verified against the cell's test CA only.
- **`WOLFSSL_DTLS_CH_FRAG`:** a ClientHello larger than the MTU is fragmented. wolfSSL then sends CH1 with an empty key share when the share would not fit, which costs an HRR round trip (cell (e), and every ML-KEM cell at MTU 256).
- **`GCM_SMALL`:** smaller, slower GHASH.
- **One suite (TLS13-AES256-GCM-SHA384), P-256 only, no RSA:** the RFC 8446 §9.1 mandatory-to-implement set is not offered. Offering a subset is legal; the client is a restricted profile.
- **Advertised lists are wolfSSL's defaults:** the ClientHello also lists signature algorithms the image cannot verify (0x0503, 0x0603, ML-DSA-87 0x0906) and `psk_ke`, 6 B in every CH.

Two crypto variants (`CRYPTO=`, the `crypto` column of the E2 rows):

| Variant | P-256 | Curve25519 | ML-KEM, Keccak, SHA-2, AES |
| ------- | ----- | ---------- | -------------------------- |
| `asm` (board default since stage 8b) | SP math + Cortex-M assembly (`sp_cortexm.c`) | Thumb-2 assembly (`thumb2-curve25519.S`) | wolfCrypt's ML-KEM with Thumb-2 polynomial arithmetic and Keccak (`thumb2-mlkem-asm.S`, `thumb2-sha3-asm.S`), Thumb-2 SHA-256/512, AES |
| `generic` (stage 8) | SP math all, small | `CURVE25519_SMALL` | portable C |

The host build is always `generic`.

## Cells (stage 8, g/h from 8b)

| Cell | Key exchange | Server authentication |
| ---- | ------------ | --------------------- |
| a | X25519MLKEM768 | ECDSA P-256 certificate |
| b | X25519MLKEM768 | ML-DSA-44 certificate |
| c | X25519MLKEM768 | ML-DSA-65 certificate |
| d | ML-KEM-768 | ECDSA P-256 |
| e | X25519MLKEM768 | PSK (psk_dhe_ke), no certificate |
| f | X25519 | ECDSA P-256 (classical reference) |
| g | ML-KEM-768 | PSK (psk_dhe_ke), no certificate |
| h | ML-KEM-768 | ML-DSA-44 certificate |

Trust anchors come from `data/certs/test/<alg>/ca.pem` (TEST ONLY,
`scripts/e2_certs.sh`); the build converts them to DER (`ca_to_c.py`).

## Host build and test

```sh
make -C ground/e2_server                           # the ground server (ground/e2_server/README.md)
bash scripts/e2_server.sh build                    # wolfSSL's example server too (SERVER=example, tests)
make -C firmware/e2_client host test               # host client + link unit test
build/ground/e2_server/e2_server --cell a --port 11111 &
build/e2_client/host/e2_client_host --cell a --port 11111 --trials 5
.venv/bin/python -m pytest -q tests/e2             # all six cells, MTU 1400 and 256
```

## Board image (NUCLEO-L552ZE-Q)

```sh
make -C firmware/e2_client BOARD=l552zeq CELL=a [TRIALS=5 SEED=1 MTU=1400 BAUD=115200 RTO_MS=1000 RETRANS_RN=3]
bash scripts/e2_run.sh board a ideal       # flash, run, capture, rows, manifest
```

Retransmission parameters (stage 8c), both in the banner and the rows:
- **`RTO_MS`** (default 1000, as shipped): the client's DTLS initial retransmission timeout, `wolfSSL_dtls_set_timeout_init()`. wolfSSL counts whole seconds, so it must be a multiple of 1000. Since stage 9 the ground server takes the same value (`--rto-s`), and it is also the client's app retry interval; wolfSSL's example server (`SERVER=example`) has no option for it and keeps 1 s.
- **`RETRANS_RN`** (3, as shipped, or 16): `DTLS13_RETRANS_RN_SIZE`, the record numbers wolfSSL remembers per retransmitted DTLS 1.3 message. wolfSSL guards it with `#ifndef`, so `user_settings.h` sets it, for wolfSSL's units too, without touching `libs/` (`docs/wolfssl_ack_loop.md`).
- **Build directories:** non-default values add `-rto<ms>` and `-rn16` to the name.

Clock and core:
- **Clock:** always CLOCK=nominal, 110 MHz, from the harness's `firmware/l552zeq/platform.c` (unchanged).
- **Platform code also used:** its trigger (PF15), SysTick (for `bench_counter_poll`) and LPUART1 (VCP) for the text lines.

DTLS link:
- **Wire:** USART2 on PD5/PD6 to the FTDI, the same pins as the harness's UART=ftdi, 8N1 at `BAUD`.
- **Receive:** IRQ 62 fills a 16 KiB ring (`port_l552_usart2.c`), enough for a whole server flight. 4 KiB overran on the board.
- **Vector table:** `startup.c` here adds that IRQ; the harness's own startup is untouched, so E1 images keep their layout.

Memory and timing:
- **RAM** (`e2_l552zeq.ld`): `.data`, then `.bss`, then the heap up to `_heap_limit`, then the stack reserve (STACK_PAINT, 64 KiB painted, plus 8 KiB). The heap never grows into the reserve: `_sbrk` in `syscalls.c` returns ENOMEM and the row shows `heap_failures`.
- **Banner:** reports `heap_capacity` and `stack_paint`.
- **Startup pause:** `START_MS` (3 s) after the banner, so the bridge and the server are up before the first ClientHello.
- **Between trials:** `GAP_MS` (1 s), while stale datagrams are drained.

Footprint at -O3, before the first flash (2026-10-20):

| Cell | text | data | bss |
| ---- | ---- | ---- | --- |
| a | 270 488 | 116 | 12 984 |
| b | 274 088 | 116 | 12 984 |
| c | 275 616 | 116 | 12 984 |
| d, f | 270 480 | 116 | 12 984 |
| e | 270 000 | 116 | 12 984 |

- wolfSSL is about 250 KB of that.
- Every image carries every cell's code; only the trust anchor differs.
- `BOARD_OPT=-Os` gives 181 128 B text for cell (c). Not measured; runs use -O3 like E1.
- The bss holds:
  - the link's frame buffers (1.5 + 3 KiB);
  - the receive ring (4 KiB at the time of this table, now 16 KiB: +12 KiB);
  - the 96-slot flight table (3.8 KiB).

## Per-primitive timing

`make BOARD=l552zeq PRIM=1 CRYPTO=asm|generic` builds an image that times each wolfCrypt call alone (`e2_prim.c`): X25519 keygen and shared secret, ECDSA P-256 verify, ML-KEM-768 keygen/encaps/decaps, ML-DSA-44/65 verify. Vectors come from `prim_vectors.py`: deterministic signatures by the TEST ONLY keys. `scripts/e2_run.sh prim` runs it; `e2_client_host --prim N` does the same on the host.

-Os footprint of cell (c) (stage 8b), flash / static RAM in bytes:

| CRYPTO | -O3 | -Os |
| ------ | --- | --- |
| generic | 275 748 / 25 388 | 181 268 / 25 388 |
| asm | 305 424 / 25 396 | 214 956 / 25 396 |

## Output lines

The banner `#e2_client,...` comes first, then the `e2_raw` header and the
`#flight_header` line. Each trial adds one `#flight` line per flight and
one `e2_raw` row. The run ends with `#end,<trials not ok>`. Times are in
the counter's unit: cycles on the board, ns on the host.

`orchestrator/schema.md` ("E2") defines the columns and how they become E2
rows.
