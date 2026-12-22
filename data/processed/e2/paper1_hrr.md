# Paper 1: the lost HelloRetryRequest (arm B3; orchestrator/paper1_hrr.py)

Runs `paper1_run-85230a6-0018` (cookie off) and `-0019` (cookie on): cell a, leo_narrow phase 0, rate limit on. The HelloRetryRequest is the server's first datagram of each trial as the server recorded it; whether it reached the client is the link emulator's record. Trials flagged late (their first datagrams reached the previous trial's server, `late_server.csv`) are counted apart. Per-trial rows: `paper1_hrr.csv`.

| run | cookie | trials | late | on time | HelloRetryRequest bytes | lost: completed | lost: failed | forwarded: completed | forwarded: failed | failures: error, handshake s (min-max) |
| --- | --- | --: | --: | --: | --- | --: | --: | --: | --: | --- |
| `paper1_run-85230a6-0018` | off | 100 | 33 | 67 | 77 B (67) | 0 | 4 | 63 | 0 | -308 (4); 155.0-155.3 |
| `paper1_run-85230a6-0019` | on | 100 | 11 | 89 | 168 B (89) | 5 | 0 | 84 | 0 | – |
