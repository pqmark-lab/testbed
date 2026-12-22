# wolfSSL DTLS 1.3: endless Finished/ACK loop on a slow link

> **Correction, 2026-10-25.** The loop described below forms only in a client built with `NO_ASN_TIME`, which compiles out wolfSSL's 1 s DTLS 1.3 resend throttle (`DTLS13_MIN_RTX_INTERVAL`). Every client measurement on this page is such a build (`throttle=off`). With the throttle compiled in (`THROTTLE=on`, the default since 2026-10-25) the host reproduction completes in 4.04 s and 20.3 s, and on the board every handshake completes; the record-number window is then a 2 % effect. The throttle matrix is in the section "With the throttle compiled in (e2_throttle, 2026-10-25)" below and in `data/processed/e2/e2_pair_throttle_*.md`. The body is left as written.

Status: reproduced on the host on 2026-10-20 and first seen on the NUCLEO-L552ZE-Q (E2 spike, leo_narrow). The cause is traced in wolfSSL's source to a breach of RFC 9147 §7.2 (below, 2026-10-21). Reported upstream as wolfSSL issue [#12022](https://github.com/wolfSSL/wolfssl/issues/12022) (closed).

## Symptom

After a loss in the server's flight, a DTLS 1.3 client keeps resending its
Finished (82 B datagram). The server answers each copy with an ACK (40 B).
On a slow link the exchange never ends: `wolfSSL_connect()` does not
return. The client timeout here is 120 s, and on the bench the pass ends
first.

## Versions

| Item | Version |
| --- | --- |
| wolfSSL | `v5.9.4-stable`, commit `3c5eead44904df64e6a5a1f4ebdce377d35a849a` (`libs/wolfssl`, unmodified) |
| Client | `firmware/e2_client` host build (`e2_client_host_slip`), `user_settings.h` of this repository (CRYPTO=generic on the host), cell (a): X25519MLKEM768 + ECDSA P-256, one cipher suite TLS13-AES256-GCM-SHA384, `wolfSSL_dtls_set_mtu(256)` |
| Server | wolfSSL's example server, built natively with CMake (`scripts/e2_server.sh build`): `-u 256 -v 4 -b -d -e -i -l TLS13-AES256-GCM-SHA384 --pqc X25519MLKEM768` plus the P-256 test certificate, HRR cookie on (default) |
| Link | `python -m emulator` (this repository), SLIP over a pty, profile [`wolfssl_ack_loop.yaml`](wolfssl_ack_loop.yaml) |
| Host | gcc 15.2.0 (Ubuntu 15.2.0-16ubuntu1), Python 3.14.4, OpenSSL 3.5.5 (certificates), Linux 6.18.54.1-microsoft-standard-WSL2 (WSL2, Ubuntu 26.04) |

## The profile

[`wolfssl_ack_loop.yaml`](wolfssl_ack_loop.yaml):
- 9600 bit/s, 8 ms one-way delay;
- MTU 256 B and a 64 KiB queue, as leo_narrow;
- no random loss;
- one injected loss, `drop_frames: {ground_to_mcu: [9]}`.

That frame is the server's 9th datagram: the first encrypted record of its
flight after the cookie HelloRetryRequest, which holds the certificate.
(`drop_frames` is the emulator's deterministic loss injection, 1-based per
direction.)

## Steps

```sh
bash scripts/e2_server.sh build                     # example server, out of tree in build/wolfssl-host/
make -C firmware/e2_client host                     # build/e2_client/host/e2_client_host_slip
python -m orchestrator.e2_host --cell a --profile docs/wolfssl_ack_loop.yaml \
    --trials 1 --mtu 256 --timeout 120 --out runs/ack/stock/client.log
```

**Result:** exit status 3, the client was still in `wolfSSL_connect()` at 120 s.
- **Traffic:** the emulator's frame log holds 1709 frames up and 1702 down.
- **Last minute:** after t = 60 s, only 82 B up (898) and 40 B down (897); issue [#12022](https://github.com/wolfSSL/wolfssl/issues/12022) gives these figures.

The control, the same client built with a larger retransmission-record
window:

```sh
make -C firmware/e2_client host HOST_BUILD=$PWD/runs/ack/rn16 HOST_OPT="-O2 -DDTLS13_RETRANS_RN_SIZE=16"
python -m orchestrator.e2_host --cell a --profile docs/wolfssl_ack_loop.yaml \
    --trials 1 --mtu 256 --timeout 120 --client runs/ack/rn16/e2_client_host_slip --out runs/ack/rn16/client.log
```

**Result:** ok, with the handshake done in 4.04 s over 27 frames up and 24 down (issue [#12022](https://github.com/wolfSSL/wolfssl/issues/12022)).
`-DDTLS13_RETRANS_RN_SIZE=16` changes only the client.

## When it happens

From single-loss sweeps of cell (a), down frames 1-14:
- **9600 bit/s, MTU 256:** down frames 9 and 10 trap the handshake; every other single loss recovers.
- **2400 bit/s, MTU 256:** the loop starts *without any loss*. CH2 (1576 B) needs 5.3 s on the link, and the client's retransmissions queue behind the first copy (626 up / 605 down frames in 180 s). The RN_SIZE=16 build completes in 19.9 s (issue [#12022](https://github.com/wolfSSL/wolfssl/issues/12022)).
- **`ideal`, and 100-300 ms delay without a rate limit:** no single loss (up 1-8 or down 1-8) and no delay produced the loop; recovery is one timeout-driven retransmission.

It needs a link slow enough that more than three copies of the client's
retransmitted flight are queued at once.

## Cause: wolfSSL breaches RFC 9147 §7.2

**The clause.** RFC 9147 (DTLS 1.3), §7.2 "Receiving ACKs":

> Implementations MUST treat a record as having been acknowledged if it appears in any ACK; this prevents spurious retransmission in cases where a flight is very large and the receiver is forced to elide acknowledgements for records which have already been ACKed.

and, just before it: "Note that this requires implementations to track which messages appear in which records."

**The code.** wolfSSL `v5.9.4-stable`, commit `3c5eead44904df64e6a5a1f4ebdce377d35a849a`:
- **The window:** `wolfssl/internal.h:6480-6482` sets `DTLS13_RETRANS_RN_SIZE` to 3, `#ifndef`-guarded. `wolfssl/internal.h:6496` gives each retransmission record (`Dtls13RtxRecord`) `w64wrapper seq[DTLS13_RETRANS_RN_SIZE]`.
- **Sending:** `src/dtls13.c:1728-1737`, in the retransmission path. Each time a message is (re)sent, its new record number goes into that array at `rnIdx`. When `rnIdx` reaches `DTLS13_RETRANS_RN_SIZE` it wraps to 0, so the fourth copy overwrites the record number of the first.
- **Receiving an ACK:** `src/dtls13.c:2787-2799`, `Dtls13RtxIsTrackedByRn()`, compares the ACKed (epoch, sequence number) only with the entries still in the array (`src/dtls13.c:2853`). An ACK naming a record whose number was overwritten does not acknowledge the message.

So once a message has gone out more than three times, an ACK for one of its first copies is ignored, and the message stays queued for retransmission. That breaks the MUST above.

**How the loop follows.** On a slow link the ACKs that arrive are for the oldest copies, the ones still queued ahead. The Finished is resent, which elicits another ACK, for a copy the client has also forgotten. The loop ends only when an ACK names one of the last three copies, or at the client's timeout.

**What this means for our data.**
- `RETRANS_RN=16` (Makefile; `DTLS13_RETRANS_RN_SIZE=16` for client and ground server) widens the window. It is a labelled variant (`retrans_rn`, `server_retrans_rn`), not a fix: any window can be outrun.
- The as-shipped value 3 stays the default, and its data are reported as wolfSSL's behaviour.

## Window and throttle

The effect of the retransmission window and of the throttle on the board is described in wolfSSL issue [#12022](https://github.com/wolfSSL/wolfssl/issues/12022) and in the paper.

## Not done

- With the client's 1 s retransmission throttle compiled in (`THROTTLE=on`, 2026-10-25), the host reproduction completes: 4.04 s at 9600 bit/s with server frame 9 dropped, 20.3 s at 2400 bit/s without loss (window 3; without the throttle: still looping at 120 s and 180 s; issue [#12022](https://github.com/wolfSSL/wolfssl/issues/12022)).
- The server side was not changed; whether its own ACK processing has the same window was not tested.
- No other wolfSSL version was tried.
