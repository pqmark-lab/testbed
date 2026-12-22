# Paper 1, P-3: the host reproductions at the dedicated run's commit (85230a61)

Three cases, five runs each: `loop2400` (the stock client, rate limit off), `loop2400_on` (rate limit on) and `hrr`
(the lost HelloRetryRequest, cookie off). Drivers: `run_p3.sh` (the loop and HelloRetryRequest cases) and
`run_p3_on.sh` (the rate-limit-on arm); the summary is `../paper1_p3.csv` (`orchestrator/paper1_p3.py`).

**To reproduce them:** `bash scripts/reproduce_host.sh` builds the two host clients and the ground server, runs the
three cases five times each from any checkout, and compares each run's outcome and error code with `../paper1_p3.csv`.
The handshake and kill times are wall clock: they come out within milliseconds of the recorded ones, not identical.
`run_p3.sh` and `run_p3_on.sh` are kept as the drivers that produced these logs, with the paths of the machine they
ran on.

**The five runs of a case are repeats of a deterministic case, not samples.** The emulator's seed is 1 in all fifteen
(the runs' seeds 1 to 5 reach the client and the server only) and there is no random loss, so the runs of a case agree
to a few milliseconds: they show the case is reproducible, not how it varies. (A review of 2026-12-02.)

The loop cases ran with `--allow-rto-collapse`: at 2,400 bit/s one 256 B datagram takes 853 ms against the client's
1 s initial timer.
