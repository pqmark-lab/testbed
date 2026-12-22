# e2_server: the E2 ground server (DTLS 1.3 echo, wolfSSL)

Stage 9 replaced wolfSSL's example server with this one. It takes the client's run parameters as options, so both sides of a handshake run with the same settings:

| Parameter | Client (`firmware/e2_client`) | Server |
| --- | --- | --- |
| HRR cookie | — | `--cookie on\|off` (`wolfSSL_disable_hrr_cookie()`) |
| Initial retransmission timeout | `RTO_MS` | `--rto-s` (whole seconds, `wolfSSL_dtls_set_timeout_init()`) |
| Retransmission window (`DTLS13_RETRANS_RN_SIZE`) | `RETRANS_RN=3\|16` | build variant: `make RETRANS_RN=3\|16` |
| Cipher suite | TLS13-AES256-GCM-SHA384 | `--suite` (same default) |
| Certificate or PSK, group | the cell (`e2_cells.c`) | `--cell a..h`, or `--cert p256\|mldsa44\|mldsa65`, `--psk`, `--group` |
| DRBG seed (TEST ONLY) | `SEED + trial` | `--seed` (`orchestrator.e2_servers`: `SEED + trial`) |
| MTU | `MTU` | `--mtu` |

```sh
make -C ground/e2_server                     # build/ground/e2_server/e2_server
make -C ground/e2_server RETRANS_RN=16       # build/ground/e2_server-rn16/e2_server
build/ground/e2_server/e2_server --port 11111 --cell a --cookie on --rto-s 1 --mtu 256 --seed 1
```

## Build

wolfSSL (`libs/wolfssl`, never modified) is configured with CMake exactly as for the example server (`scripts/e2_server.sh build`), without examples and tests. Two flags reach every wolfSSL unit:
- **Seed hook:** `-include e2s_seed.h -DCUSTOM_RAND_GENERATE_SEED=e2s_seed`. The DRBG's seed comes from `--seed` through splitmix64, so the server's half of a handshake is reproducible. This matters for ML-DSA signing, whose rejection loop depends on the transcript. TEST ONLY.
- **RN variant:** with `RETRANS_RN=16`, also `-DDTLS13_RETRANS_RN_SIZE=16`.

Each `RETRANS_RN` value has its own wolfSSL tree, `build/ground/wolfssl[-rn16]`, because the value sizes a struct inside the library.

The binary is not copied into `data/raw` (no binaries other than the flashed ELF). `scripts/e2_run.sh` records its SHA-256 and build command in the manifest.

## Behaviour

- **Socket:** the server owns one UDP socket on `--bind:--port`, with its own I/O callbacks. The receive callback waits the DTLS timeout wolfSSL asks for (a quarter of it for DTLS 1.3's quick timeout), as the client's does.
- **Sessions:** a session starts with a datagram from a new peer, then runs `wolfSSL_accept()`. Every application record is echoed until close_notify, an error, or SIGTERM. Sessions follow one another; `orchestrator.e2_servers` starts a fresh process for each trial and stops it with SIGTERM after the trial's row.
- **Cell (f) on the wire:** our server limits its supported groups to the cell's one group. wolfSSL's example server, run without `--pqc` for cell (f), lists its default groups in EncryptedExtensions, so its server flight is 30 B larger (881 B against 851 B at MTU 1400). The other cells match the example server within the ±2 B of an ECDSA signature's DER encoding.

## Output (stdout, line-buffered; `server_t<NN>.log` in a run)

```
#e2_server,impl=e2_server,fw=...,wolfssl=5.9.4,lib_commit=...,cell=a,group=X25519MLKEM768,auth=p256,suite=...,cookie=on,rto_s=1,retrans_rn=3,mtu=256,bind=127.0.0.1,port=11111,seed=1
#sflight_header,session,idx,phase,dir,datagrams,bytes,records,t_first_ns,t_last_ns
#srow_header,session,start_utc,result,err,handshake_ns,app_records,app_bytes,timeouts,retx_rounds,retx_datagrams,retx_bytes,datagrams_up,datagrams_down,bytes_up,bytes_down,flight_overflow,peer
#sflight,...   one per flight, as the client's #flight (dir up = client to server)
#srow,...      one per session
#end_server,<sessions>
```

- **Times:** `CLOCK_MONOTONIC` nanoseconds from the session's first datagram.
- **Retransmissions:** `retx_rounds` and `retx_datagrams` count what the server sent after one of its receive timeouts, as on the client.
- **Session results:** `ok`, `hs_fail`, `app_fail`, `app_idle_after_echo`, `stopped_hs`, `stopped_app`, `stopped_after_echo`, `closed_no_data`, `setup_fail` (meanings in `orchestrator/schema.md`, E2 `server_result`).
- **In the E2 rows:** `orchestrator/e2_capture.py` puts the server's view of each trial into `e2.csv` (`server_*`) and its flights into `e2_server_flights.csv`.
