# wolfSSL DTLS 1.3, cookie off: a lost HelloRetryRequest stalls the handshake

Status: reported upstream as wolfSSL issue [#12136](https://github.com/wolfSSL/wolfssl/issues/12136) (closed), which gives the datagram sizes and the failure time quoted here.

## Symptom

- **Setup:** cell (a), cookie off (example server `-J n`, `wolfSSL_disable_hrr_cookie()`; ground server `--cookie off`). The client's CH1 carries no key share, and the server answers it with a 77 B HelloRetryRequest (issue [#12136](https://github.com/wolfSSL/wolfssl/issues/12136)). A ServerHello with an X25519MLKEM768 share would be over 1 kB, so a 77 B reply can only be the HRR.
- **What happens when that HRR is lost:**
  - The client resends CH1 after its 1 s timer.
  - The server answers the resend with a single 47 B datagram, not the HRR.
  - The client then sends nothing more, and `wolfSSL_connect()` fails with -308 (`SOCKET_ERROR_E`) about 127 s later (issue [#12136](https://github.com/wolfSSL/wolfssl/issues/12136)). That is 1 + 2 + … + 64 s, the point where wolfSSL's doubling timeout passes `DTLS_TIMEOUT_MAX`.

## Versions

As in [wolfssl_ack_loop.md](wolfssl_ack_loop.md): wolfSSL `v5.9.4-stable` (`3c5eead44904`, unmodified), the `firmware/e2_client` host build (CRYPTO=generic), and wolfSSL's example server. Since 2026-10-21 there is one server process per trial (`orchestrator/e2_servers.py`), so a stuck earlier session plays no part.

## Steps

Profile [`wolfssl_hrr_loss.yaml`](wolfssl_hrr_loss.yaml):
- 9600 bit/s, 8 ms one-way delay, MTU 256, no random loss;
- one injected loss, `drop_frames: {ground_to_mcu: [1]}`, the server's first datagram.

```sh
bash scripts/e2_server.sh build
make -C firmware/e2_client host
python -m orchestrator.e2_host --cell a --profile docs/wolfssl_hrr_loss.yaml --trials 1 --mtu 256 \
    --cookie off --timeout 240 --out runs/hrr/off/client.log
```

The outcomes of these steps with and without the cookie, on the wolfSSL versions tried, are in issue [#12136](https://github.com/wolfSSL/wolfssl/issues/12136).

## The 47 B reply, decoded

Issue [#12136](https://github.com/wolfSSL/wolfssl/issues/12136) decodes the 47 B reply. A review of 2026-10-21 reproduced the stall with the ground server (cell a, cookie off, MTU 256, first server datagram dropped) and captured the reply:

```
1a fefd 0000 000000000001 0022 | 0020 {epoch 0, seq 0} {epoch 0, seq 1}
```

- **The record header:** a DTLSPlaintext record (13 B header) of content type 26 (`ack`), epoch 0, sequence number 1, length 34.
- **The ACK:** a 2 B length (32), then two record numbers of 16 B each. They are the two copies of CH1.
- **What the hypothesis predicted:** the server acknowledges both ClientHello copies explicitly and never resends its HelloRetryRequest. The client, with CH1 acknowledged, has nothing left to retransmit, and the handshake waits until wolfSSL's timer gives up.
- **Dissector:** tshark 4.6.4 flags the record as malformed, but its bytes are well-formed.

**Not established:** whether acknowledging a ClientHello that was answered by a HelloRetryRequest conforms to RFC 9147. §7.1 makes the server's HRR an implicit acknowledgement of CH1, but the RFC was not checked further for this case.

## Practical consequence

Cookie-off runs over lossy links lose a whole trial (and over two minutes of a pass) whenever the HRR is lost. Cookie-on runs recover.
