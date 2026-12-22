# Documentation for "Beyond Packet Counts"

This file documents one paper's use of the PQMark Dataset. The paper is *Beyond Packet Counts: How DTLS 1.3 Reliability Mechanisms Fail Under Post-Quantum Handshakes on Narrow Satellite Links* submitted and not yet published. Where the paper refers to "the dataset documentation", it means this file. Section, table and figure numbers below are those of the submitted text.

This folder's map gives the source in the release of every number in the paper. This file gives the details the paper leaves out:

1. Implementation details of the studied stack
2. Link model and experimental details
3. Disclosure record
4. Artifact description
5. Byte counts: the paper's flight size and the dataset's bytes received

Licence: CC BY 4.0, like the rest of `papers/`.

---

## 1. Implementation details of the studied stack

All statements in this section describe wolfSSL v5.9.4-stable, the version measured.

**Rate limit (Section 4.1).**
- The stack suppresses a DTLS 1.3 retransmission if the previous one was less than `DTLS13_MIN_RTX_INTERVAL` ago. This is a constant of 1,000 ms, fixed at build time and independent of the run-time retransmission timer.
- The check sits at the top of `Dtls13RtxSendBuffered()` in `src/dtls13.c`. It reads `TimeNowInMilliseconds()` and is enclosed in `#ifndef NO_ASN_TIME`.
- The option `NO_ASN_TIME` is documented for removing ASN.1 time handling. Integrators use it to drop certificate-validity dates on a device without a calendar.
- The narrower option `NO_ASN_TIME_CHECK` disables only the date comparison and leaves the rate limit in place, provided the platform supplies a millisecond counter (for example from SysTick).

**Per-record response (Section 4.1).**
- For each record of a peer flight it has already processed, the client sets a retransmission flag, and `Dtls13DoScheduledWork()` resends its last flight. After the handshake's final message, that flight is the Finished message alone.
- The resend loop in `Dtls13RtxSendBuffered()` sends every buffered record of the flight in one pass. The limit of ten records per transmission recommended by RFC 9147 (Section 5.8.3) is not implemented.

**Acknowledgement memory (Section 4.2).**
- `DTLS13_RETRANS_RN_SIZE` is 3 (`wolfssl/internal.h`, guarded by `#ifndef`).
- Each transmission of a message stores its record number at a wrapping index `rnIdx`. `Dtls13RtxIsTrackedByRn()` searches only entries `0` to `rnIdx - 1`, so after a wrap the effective memory is one to three entries. This is our reading of the code; it has not been reported upstream.
- `rnIdx` is a byte: a window of 256 makes the wrap test always false, so 255 is the largest value that works as written.

**HelloRetryRequest (Section 4.4).**
- The cookie exchange is disabled with `wolfSSL_disable_hrr_cookie()`, or the example server's option `-J n`.
- With it disabled, the server answers a repeated ClientHello with a 47-byte ACK record naming both copies of the ClientHello, instead of resending the HelloRetryRequest. This happens in our ground server and in the stack's stock example server, both on v5.9.4-stable and on the development branch.
- The client's timer then doubles up to `DTLS_TIMEOUT_MAX` before `wolfSSL_connect()` returns −308.

**Build used.**
- Stack: wolfSSL v5.9.4-stable, commit `3c5eead4`; DTLS 1.3; `WOLFSSL_DTLS_MTU`, with `wolfSSL_dtls_set_mtu(256)`.
- Key exchange: X25519MLKEM768 and ML-KEM-768.
- Certificates: ML-DSA-44, ML-DSA-65 and ECDSA P-256.
- wolfSSL's Cortex-M assembly for P-256, X25519, ML-KEM's polynomial arithmetic, Keccak, SHA-2 and AES; the rest in C.
- Toolchain: Arm GNU Toolchain 13.3, `-O3`.

---

## 2. Link model and experimental details

**Testbed.**
- The terminal's datagrams cross a serial line at 921,600 bit/s, framed with SLIP and protected by a CRC-16 per frame, into the link emulator. The emulator forwards them to the server over UDP.
- The serial segment is two orders of magnitude faster than the emulated link.
- Every run records the firmware image, toolchain, stack commit and build options in a manifest.
- The terminal's random-number generator is seeded for reproducibility. This is a property of the measurement build only.

**Link model.** With e(t) = sin(πt/480), where t is the time into the eight-minute pass in seconds:
- the rate is 2,400 + 7,200·e bit/s;
- the one-way delay is 8 − 5·e ms;
- the mean loss is 0.08 − 0.06·e.

Each direction follows a two-state Gilbert–Elliott model (E. N. Gilbert, 1960; E. O. Elliott, 1963):
- The transitions are fixed: good to bad 0.02, bad to good 0.2. The bad state therefore holds 9.1% of frames, in bursts of five on average.
- The loss in the bad state falls from 0.5 to 0.15 with elevation.
- The loss in the good state is set so that the stationary loss meets the mean.

Each direction has a 64 KiB transmit queue, representative of a radio modem buffer. The link closes at the end of the pass.

**Builds (Section 4.1).**
- The build without the rate limit defines `NO_ASN_TIME`, the option integrators use to drop certificate-validity checks on a terminal without a calendar.
- The build with the rate limit instead supplies a millisecond clock and defines `NO_ASN_TIME_CHECK`.
- Certificate dates are unchecked in both.
- All arms of all comparisons were built at one commit and run on one ground station (23 runs). The analysis refuses any pair whose trials differ in seed, link seed or loss seed.

**Seeding.** Seeding fixes the loss draws, not the packets they fall on: once the two arms send different packets, the same draws can hit different ones. Pairing therefore removes the link's variance, but not every interaction between the stack and the loss process.

**Statistics.**
- Bootstrap intervals use 200,000 resamples of the pairs.
- A pair is left out of durations if its handshake completed but its application exchange timed out in either arm. In the window comparison without the rate limit at the start of the pass, the median ratio is 0.338 both over the 29 pairs that remain after the session timeout and over the 27 left once the 2 late pairs are dropped (Table 5's "27 (2)").
- Pooled medians are not compared, because durations on this link are wide and skewed.

**Late trials (Tables 4 and 5).**
- Trials are separated by a restart of the ground server. In part of the runs, the restart could finish after the next trial's first datagram had arrived; that datagram then reached the previous trial's server.
- The harness marks a trial as late when its server was ready less than 100 ms before the trial's first datagram, or after it.
- Late trials are not valid duration samples, so durations pair only trials that are in step in both arms. Completion is reported over all trials. The 13 failures of Section 4.1 and the 6 of Section 4.2 are all in step. Section 4.4 counts only trials in step; the cookie-off run has 24 further failures among its late trials, which it leaves out.
- Tables 4 and 5 give the number of pairs dropped per comparison. In the cookie comparison of Section 4.4, 15 pairs were late.

**Run order.**
- The two arms of a pair ran one after the other, hours apart, and were not interleaved.
- Where a 30-trial run is paired with a 100-trial run, the pair uses the first 30 seeds of the longer run. The window comparison without the rate limit at the zenith therefore repeats the first 30 trials of the central run.
- The 1 s arms of the timer comparison ran in the regime where a single datagram can take longer than the timer, with the emulator's guard against that regime overridden.

**Earlier campaign (Table 4, last column).**
- Every pair in Table 4 repeats one of four earlier campaigns with the same settings and seeds (`e2_throttle` and the related campaigns listed in this folder's map). These ran on a laptop ground station at four firmware commits, and each pair compares two of them.
- The ratios agree within 0.005 in cell b. Over trials 0 to 29 of cell b at the zenith, the same six handshakes fail without the rate limit in both campaigns (handshake completed).
- In cell a at the zenith, the earlier campaign found the rate-limited build faster in 28 of 30 pairs, at a ratio of 0.999; the dedicated run finds 9 of 29, at 1.000. Both are effects of a tenth of a percent or less, and the paper reports no measurable effect in this condition.
- In cell b the rate limit saves a median of 241 s at the start of the pass and 41 s at the zenith.

**Classification of Finished copies (Section 4.1).**

The classification is by arrival timing: each Finished copy is classified by what reached the client in the 1.5 s before it.

*Cell b, window of 255, without the rate limit:*
- Nearly every Finished copy follows a server fragment: 95.4% and 100% of the copies in the two runs.
- Of those, 98.7% (6,071 of 6,153) answered a fragment sent before the client had sent its first Finished.

*Shipped window of three, without the rate limit:*
- Copies preceded by a server fragment are 7.2% at the start of the pass and 11.3% at the zenith (the first Finished of each trial included).
- Copies that followed a server ACK alone are 92.8% of 72,999 copies at the start of the pass, and 88.7% of the 62,644 copies of the completed trials at the zenith.
- For 95.8% and 91.7% of the copies respectively, the client had already sent more than three newer copies when the first server ACK after the copy arrived.
- The 13 failed trials show 87.7% of their 24,744 copies after an ACK alone, and 93.3% beyond the window. The median number of newer copies in flight, q, is 128 in the failed trials against 16.5 in the completed ones.

*With the rate limit, in the same two conditions:*
- Copies sent after a server ACK alone are 0.1 to 1.3% of all copies.
- The median number of Finished copies per trial, with the limit against without it, is 56 against 3,441 at the start of the pass and 8 against 618 at the zenith (completed trials).
- Of the copies that remain, 85.9% and 65.1% are still outside a window of three when the first acknowledgement that could name them arrives.
- 95.5% and 94.1% follow stale server fragments, at no more than one per rate-limit interval.

*Cell a:* the lighter flight produces few copies, 685 over the 30 trials at the start of the pass. At the zenith each handshake sends its Finished once.

**Queue and round trip D (Section 4.1).**
- **Without the rate limit,** the queue builds in the direction toward the ground station, filled by the client's own copies. The median delay there is 6.9 s at the start of the pass and 1.5 s at the zenith; the direction toward the terminal has none.
- **With the rate limit,** the client's queue is empty at the median, and the server's flight waits in the direction toward the terminal: 40.0 s at the start of the pass and 6.6 s at the zenith.
- **Round trip D.** D is the time from a Finished copy's departure to the first server ACK sent after that copy reached the ground. Its median, with the limit against without it, is:
  - 29.4 s against 8.2 s at the start of the pass;
  - 7.5 s against 1.4 s at the zenith.
  
  The 90th percentile reaches up to 68 s.

---

## 3. Disclosure record

Both behaviours were reproduced with the unmodified stack and checked against its development branch. The maintainers' public issue tracker had no existing report describing either one.

| | Rate limit coupled to `NO_ASN_TIME` (Section 4.1) | HelloRetryRequest not resent with the cookie exchange disabled (Section 4.4) |
|---|---|---|
| Report | wolfSSL/wolfssl#12022, 5 November 2026 | wolfSSL/wolfssl#12136, 15 November 2026 |
| Fix | pull request #12205, merged | pull request #12224, merged |
| Closed | 9 December 2026, by commit `245f21d8` | 1 December 2026, by commit `1732ec3174ffa6823b9e97a45d2e031a96cf39b2` |

Each report included the host reproduction scripts and their logs.

**What the merged changes do.**
- **Rate limit (#12205).** A build that would lose the rate limit becomes a compile-time error. The rate limit is kept wherever a millisecond clock exists, and an explicit opt-out remains.
- **HelloRetryRequest (#12224).** With the change, a handshake with the cookie exchange disabled completes when the HelloRetryRequest is lost once, twice or three times. Without it, the client fails with error −308. Each case was run once against the public reproductions, as stall-or-complete evidence.

**Changes we suggested to the maintainers, for discussion.**
1. Decouple the rate limit from certificate-time handling, or rate-limit by the current retransmission timer.
2. Respond once per retransmitted peer flight rather than once per record.
3. Keep every record number per message, or at least search all stored entries after the index wraps.
4. Have a stateful server resend its HelloRetryRequest on a repeated ClientHello.

The stack is licensed under GPLv3 or commercially. Our use of it is measurement. The release ships no firmware image linked with it.

---

## 4. Artifact description

The release holds, for this paper:
- the host reproductions: one build script per finding, and a small relay that serialises each direction of a UDP flow at a given rate and drops chosen datagrams deterministically;
- their logs;
- the link logs of the board trials the paper discusses;
- the paired-comparison tables;
- the campaign files.

Data are released under CC BY 4.0 and code under Apache-2.0, at https://github.com/pqmark-lab/testbed (tag v1.0; DOI 10.5281/zenodo.25175173). The repository's top-level README gives the commands to rerun the host reproductions and to regenerate the tables.

Every number in the paper traces to a run identifier of the form campaign, commit and index, and to that run's manifest. The manifest records the firmware hash, toolchain, stack commit, build options, seeds and clock calibration. This folder's map lists, for each number in the paper, its run and table.

---

## 5. Byte counts: the paper's flight size and the dataset's bytes received

The paper and the dataset count handshake bytes differently.

- **The paper's F** (Table 2 and Equation 2) is the server's largest flight, one copy, at 256-byte datagrams (`WOLFSSL_DTLS_MTU`, with `wolfSSL_dtls_set_mtu(256)`).
- **The dataset's `bytes_down`** counts every server-to-client datagram of the handshake. The board records it on the ideal link at 1,400-byte datagrams. It covers three flights:
  - the HelloRetryRequest (160 B);
  - the server flight;
  - the ACK of the client's Finished (40 B).

**Worked sum, cell b (hybrid key exchange, ML-DSA-44 certificate):**

| | Datagram size | Server flight | `bytes_down` |
|---|---|---|---|
| The paper's F | 256 B | 8,965 B in 38 datagrams | — |
| The dataset | 1,400 B | 7,990 B in 8 datagrams | 160 + 7,990 + 40 = **8,190 B** |

`bytes_down` is below F because, at 256-byte datagrams, each of the 30 extra datagrams carries its own record and fragment headers.

**The other two cells.** The same sum gives 1,051 B for cell f (server flight 851 B) and 2,139 B for cell a (server flight 1,939 B). In cell f, the HelloRetryRequest and ACK (200 B) outweigh the 68 B saved by larger datagrams, so 1,051 B is above that cell's F of 919 B.

**Nothing is cut off.** At 1,400-byte datagrams, the server flight seen on the link equals the board's own `flight_bytes` byte for byte (`e2_flight_size.csv` and `e2_summary.csv`). These ideal runs had no retransmissions, and the 40 B ACK after the flight is counted.
