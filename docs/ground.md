# Ground station

The ground side of experiments E2 to E4 runs on a Raspberry Pi 4. It hosts the link emulator and the DTLS 1.3 ground
server. The board under test, its debug probe and the power analyser stay on the bench computer. Every run records
the ground's state in its manifest (`ground` block), so the setting below can be checked run by run.

## Hardware

- Raspberry Pi 4 Model B Rev 1.4, 8 GB (BCM2711, 4 x Cortex-A72 at 1.8 GHz), with a heatsink.
- Root file system on a 57 GB USB 3.2 flash drive (ext4).
- Powered directly from its USB-C supply, with no inline switch.
- The data link: an FTDI FT232R USB-serial adapter (Adafruit FTDI Friend, 3.3 V logic), plugged into the Pi.
- A direct Gigabit Ethernet cable between the Pi and the bench computer, with no router and no other host on it.

## OS and packages

- Raspberry Pi OS (Debian 13 trixie), kernel `6.18.50+rpt-rpi-v8` (aarch64).
- From the distribution: gcc 14.2, CMake 3.31, Ninja 1.12, Python 3.13, OpenSSL 3.5, git, sqlite3, chrony 4.6, rsync.
- Python packages: `requirements.txt`, installed in `.venv/` (`python3 -m venv .venv && .venv/bin/pip install -r requirements.txt`).
- Settings that make the Pi a measurement instrument:
  - **CPU governor `performance`**, set at boot by a oneshot systemd unit that writes it to every `cpufreq/policy*`;
    the clock holds 1.8 GHz.
  - **chrony** keeps the clock synchronised; run stamps are UTC.
  - **Persistent journal** (`Storage=persistent`), so an unplanned stop leaves a trace.
  - **Cooling:** no throttling. `vcgencmd get_throttled` reads 0x0 under a full test load (peak 58.4 °C); a 3-minute
    4-core load peaks at 66.2 °C.
- FTDI `latency_timer`: the `ftdi_sio` default is 16 ms. Each run's manifest records the value it ran with
  (`ftdi_latency_timer_ms`).

## Wiring

- The board's data-link UART goes to the FTDI: board TX to FTDI RX, board RX to FTDI TX, and a common ground. FTDI VCC is
  not connected.
- Pins for the NUCLEO-L552ZE-Q: [wiring_l552zeq.md](wiring_l552zeq.md). The link runs SLIP framing; its baud rate is set per campaign and recorded in each run's manifest (the emulator's `--baud`).
- The board's USB (flashing and its text log) and the power analyser connect to the bench computer, not to the Pi.

## Server build

On the Pi, in the repository:

```sh
make -C ground/e2_server                  # the ground server (DTLS 1.3 echo, wolfSSL from libs/wolfssl at its pin)
make -C ground/e2_server RETRANS_RN=16    # the retransmission-window variant, where a campaign asks for it
bash scripts/e2_server.sh build           # wolfSSL's example server, for the host tests
```

The server's options mirror the client's run parameters (cell, cookie, initial retransmission timeout, MTU, seed);
see [ground/e2_server/README.md](../ground/e2_server/README.md). Each run's manifest records the server binary's SHA-256.

## The measured path

```
board UART --SLIP--> FTDI on the Pi --> link emulator (--serial) --UDP over loopback--> ground server (one per trial)
board text log --> bench computer --(lines over the direct cable)--> server controller on the Pi
```

- The emulator and the server share the Pi, so the UDP hop between them stays on loopback.
- With the FTDI on the Pi, no network carries link traffic.
- The direct cable carries only the board's text-log lines. The server controller follows them to start a fresh
  server for each trial, and the client's 1 s gap between trials covers that delay.
- Measured round trip on the cable: about 0.9 ms average from the bench computer, at 1000 Mb/s full duplex.
- `python -m orchestrator.e2_ground` runs the ground half of a run: the emulator, the server controller and its
  servers. It stops when its input closes and leaves its logs (`server.csv`, `server_tNN.log`, `link.csv` with its
  metadata, `emulator.log`, `ground.json`) in the run directory.
- Nothing runs as a daemon.
