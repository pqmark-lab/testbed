# Raspberry Pi Pico 2 wiring: Debug Probe (SWD), FTDI data link, PPK2 (later)

![Pico 2 wiring: Debug Probe on the DEBUG connector, FTDI on GP0/GP1, PPK2 on 3V3 with 3V3_EN low](wiring_pico2.svg)

Diagram: [`wiring_pico2.svg`](wiring_pico2.svg) (2026-11-05 UTC). Companion to
the L552's [`wiring_l552zeq.md`](wiring_l552zeq.md).

Status, 2026-11-05: drafted by the project from the public Pico 2 pinout and the Debug Probe documentation;
**checked by the experimenter the same day** (list below) against the Raspberry Pi Pico 2 datasheet
(release 5: Figure 1's two board photos, section 3.1 "Pinout", 5.4 "Powerchain", 5.8 "Debugging"), the Raspberry Pi
3-pin Debug Connector Specification (RP-003139-SP rev. 4; from
https://pip-assets.raspberrypi.com/categories/885-raspberry-pi-debug-probe/documents/RP-008189-DS-1-debug-connector-specification.pdf,
linked from the Debug Probe documentation; SHA-256 3172eab4…6beb4a),
the Debug Probe product page and documentation (raspberrypi.com, read 2026-11-05) and the order records;
**to be meter-checked by the maintainer before the PPK2 step.** Bench facts (serials from `usbipd list`, measured
voltages) go in this file once known.

What the check changed (everything else in the draft matches its sources):
- **Pin 1 has a round pad.** On the Pico 2 the *square* pads are the GND pins (3, 38 and the rest, and the debug
  GND; Figure 1, underside). Pin 1 is found by the "1" printed beside it on the component side (with "2" and "39").
- **Pin 33 is AGND** (the ground reference of GPIO26–29), not a plain GND.
- **The DEBUG connector's pin order and which end is which** (from the specification and Figure 1), and the note
  that the JST-SH socket belongs to the *with header* variant, which the datasheet does not show.
- **The Debug Probe's cables** as Raspberry Pi lists them (the draft's third row named a cable that is not supplied).
- The diagram's baud rate: the harness runs the FTDI link at 115,200 bit/s (`BENCH_UART_BAUD`, both boards); the
  921,600 bit/s is the E2 client's, an L552-only image so far. In the diagram, BOOTSEL moved next to the USB end, where it is.

The firmware build is `make -C firmware/harness BOARD=pico2 LIB=... UART=ftdi` (M33) or `BOARD=pico2_rv`
(Hazard3). It uses UART0 on GP0/GP1 for the data link and toggles the trigger on GP2.

## Orientation

Hold the board component side up with the **micro-USB connector at the top**. Pin 1 is the top-left pin,
nearest the USB connector, with a small **"1"** printed beside it (and "2" beside pin 2; "39" marks the other
end of the right edge). Its pad is **round**: the square pads on the Pico 2 are the GND pins, not pin 1
(datasheet Figure 1). Pins run 1–20 down the left edge and 21–40 up the right edge, so pin 40 (VBUS) is
top-right. The signal names are printed on the underside only; with the board on headers in a mount they are
hidden, which is why the numbers below are counted from the corner, not read. The **DEBUG connector** is on
the **bottom edge, opposite the USB connector** (datasheet 5.8). Check before anything else that the board
reads "Pico 2", not "Pico 2 W".

The board ordered is **SC1632, "Raspberry Pi Pico 2 with Header"** (Mouser order 40767333 in `parts/`). Raspberry
Pi's Pico-series documentation gives the boards with presoldered headers a **keyed 3-pin JST-SH socket** for DEBUG;
the plain Pico 2, the one the datasheet photographs, has **three through-hole pads** there instead. Look at the
board: a small white socket means the cable below; three holes mean the fallback in "Which cable".

**DEBUG pin order** (Raspberry Pi 3-pin Debug Connector Specification, RP-003139-SP rev. 4): pin 1 **SC = SWCLK**,
pin 2 **GND**, pin 3 **SD = SWDIO**, with a straight-through cable (pin 1 to pin 1). On the board, component side
up and USB at the top, **SWCLK is the left end** (towards pin 20, GP15) and **SWDIO the right end** (towards
pin 21, GP16): the underside labels in datasheet Figure 1, mirrored.

## Connections

Unplug the Pico (USB) and keep the PPK2 output off while wiring. Nothing on the FTDI's VCC, ever.

| Signal | Pico 2 | Probe / FTDI / PPK2 |
| ------ | ------ | ------------------- |
| SWD (flash, reset, halt) | **DEBUG connector**, bottom edge (left to right: SWCLK · GND · SWDIO, connector pins 1 · 2 · 3) | Debug Probe port **D**, with the **JST-SH-to-JST-SH cable** (the "port to port" one). The cable is keyed; it only fits one way. |
| Data link TX | **GP0 = pin 1** (UART0 TX), top-left corner, square pad | FTDI **RX** |
| Data link RX | **GP1 = pin 2** (UART0 RX), second pin down on the left | FTDI **TX** |
| Data link ground | **GND = pin 3**, third pin down on the left | FTDI **GND** |
| FTDI VCC | — | **not connected** (3.3 V logic; the FTDI's VCC pin would be 5 V or 3.3 V depending on its jumper, neither wanted) |
| Trigger (E1 energy, later) | **GP2 = pin 4** (the harness drives it high during each measured operation) | PPK2 logic port **D0** |
| Power, today | **micro-USB** from a hub port or a charger (5 V on VBUS; the on-board regulator makes the 3.3 V) | — |
| MCU supply, later (D5, 3V3 injection) | **3V3_EN = pin 37 shorted to GND (pin 38)** disables the on-board regulator; PPK2 VOUT into **3V3(OUT) = pin 36** then powers the RP2350 and its flash directly | PPK2 **VOUT** → pin 36; PPK2 **GND** → pin 38 |
| Logic reference, later | the measured rail, pin 36 | PPK2 logic port **VCC** (as on the L552: the logic port needs its reference or D0 reads 0) |
| Logic ground, later | a board GND (pin 38 or any GND) | PPK2 logic port **GND** |

Pico 2 GND pins, for reference: 3, 8, 13, 18, 23, 28, 38 (square pads), and pin 33, **AGND**, the analog ground
of GPIO26–29 (datasheet 3.1): usable as a ground, but take the PPK2 and FTDI grounds from the plain GND pins.

The probe's port **U** is a UART bridge (TX · GND · RX, JST-SH). It is **not used**: decision D2 puts the
data link on the FTDI Friend, the qualified path shared with the L552. It stays available as a labelled
fallback if the second FTDI misbehaves; a run on it would be tagged in the manifest.

## Which cable

The Debug Probe ships with a USB cable and three debug cables (Raspberry Pi's Debug Probe product page: "3-pin JST
connector to 3-pin JST connector cable; 3-pin JST connector to 0.1-inch header (female); 3-pin JST connector to
0.1-inch header (male)"):

| Cable | Use here |
| ----- | -------- |
| JST-SH ↔ JST-SH (3 pins, a connector at each end) | **This one**, probe port **D** ↔ the Pico's DEBUG socket. Keyed, straight through. |
| JST-SH ↔ 0.1" female | Only if the board has three **pads** instead of a socket (a plain Pico 2, not the SC1632 ordered): pins soldered into the pads, then port **D**, orange **SC** → SWCLK, black **GND** → GND, yellow **SD** → SWDIO (the colours as the Debug Probe documentation gives them). |
| JST-SH ↔ 0.1" male | Not needed. |

The NUCLEO boards need none of them: their SWD is the on-board ST-LINK.

## USB and the hub

Three devices want a cable; only two need data:

| Device | Needs | Side (the project's USB policy) |
| ------ | ----- | --------------------------- |
| Debug Probe | data (+ bus power) | WSL, `usbipd attach --wsl --busid <id>` |
| FTDI Friend #2 | data (+ bus power) | WSL, `usbipd attach --wsl` |
| Pico 2 (today) | **power only** | a charger, a powered hub port, or a laptop port left **unbound** on Windows (our firmware has no USB stack, so nothing enumerates) |

A powered hub port with data is fine for the Pico as well; just don't bind it to WSL. The one time the
Pico's own USB carries data is BOOTSEL (hold the button, plug in, drag the UF2): that is the Windows side by
policy and is only needed before the probe works, or as a recovery path.

Once the PPK2 powers the Pico (D5), the micro-USB is **disconnected**: VBUS and the injected 3V3 must not
meet, and the regulator is already disabled by 3V3_EN.

## Bench facts (2026-11-05)

the maintainer posted "Pico bench done" at 15:26Z; checked from WSL by the experimenter:

| Device | usbipd busid | VID:PID | Serial | In WSL |
| ------ | ------------ | ------- | ------ | ------ |
| Raspberry Pi Debug Probe (CMSIS-DAP, firmware 2.0.0) | 7-4 | 2e8a:000c | PROBE-1 | its UART port as `/dev/ttyACM3` (unused) |
| FTDI Friend #2 (FT232R) | 7-2 | 0403:6001 | FTDI-2 | `/dev/serial/by-id/usb-FTDI_FT232R_USB_UART_FTDI-2-if00-port0` (`ttyUSB0`) |
| Pico 2 | — | — | — | power-only port, not attached (as above) |

Both came from the Mouser order of 2 November 2026 (the maintainer). FTDI #1
(FTDI-1) stays the L552's link, on the Pi ground. The second L552 is not plugged yet.

Check 1 passed: Raspberry Pi's OpenOCD (`orchestrator/registry/toolchains.yaml` `openocd_rpi`) over the probe at
5 MHz reads SWD DPIDR 0x4c013477 (DPv3) and examines both Cortex-M33 cores (`rp2350.cm0`, `rp2350.cm1`). The system
OpenOCD 0.12.0 has no `target/rp2350.cfg`, so the command in check 1 runs with that build:

```sh
O=~/toolchains/rpi-openocd-0.12.0+dev-2.3.1-0
$O/openocd -s $O/scripts -f interface/cmsis-dap.cfg -c "adapter speed 5000" -f target/rp2350.cfg -c "init; targets; shutdown"
```

**FTDI #2's latency_timer must be 1 ms** for the Pico's clock check (`scripts/e1_harness.sh` refuses otherwise). The
sysfs setting is lost on every replug; a udev rule for this FTDI only, by its serial, makes it permanent
(in `/etc/udev/rules.d/`, then `sudo udevadm control --reload`):

```
ACTION=="add|bind", SUBSYSTEM=="usb-serial", DRIVER=="ftdi_sio", ATTRS{serial}=="<serial>", ATTR{latency_timer}="1"
```

### D5 (2026-11-06, the maintainer): the PPK2 on the Pico 2

Bench re-organised, all six USB devices on WSL (usbipd busids: probe 6-2, PPK2 6-3, ST-LINKs 7-1 / 7-2 / 7-3, FTDI #2
7-4). FTDI #2's three wires reseated (short, firm, GND first); the udev rule installed. PPK2 wired: VOUT -> pin 36
(3V3), GND -> pin 38, pin 37 (3V3_EN) strapped to pin 38, logic D0 -> pin 4 (GP2, the trigger), logic VCC -> pin 36,
logic GND -> pin 38; the Pico's micro-USB unplugged.

Meter check with the PPK2 holding VOUT at 3.300 V (`python -m orchestrator.energy hold --vdd-mv 3300`, 23:48Z):
**pin 36 to pin 38 = 3.316 V; pin 39 (VSYS) to pin 38 = 0 V** (the regulator off, nothing fed back to VSYS). The RP2350
answers SWD on the injected supply (DPIDR 0x4c013477). The PPK2 left L552 #1 for this (registry: l552zeq
`powered_by: usb`, pico2 `powered_by: ppk2`); `scripts/e2_run.sh` refuses board runs until it moves back.

## Checks before posting "Pico bench done"

1. The probe enumerates in WSL (`lsusb` shows Raspberry Pi Debug Probe, CMSIS-DAP) and
   `openocd -f interface/cmsis-dap.cfg -f target/rp2350.cfg` finds two cores.
2. The FTDI enumerates in WSL as `/dev/ttyUSB*` and its serial is noted.
3. With the Pico on USB power, `picotool info` over the probe (or the BOOTSEL path once) shows the board.
4. `usbipd list` in PowerShell, pasted with "Pico bench done", so the registry gets every serial
   (probe, FTDI #2, and the second L552's ST-LINK if it is plugged in the same session).
5. The Debug Probe and FTDI #2 are not in the order records in `parts/` (they list the Pico 2, the NUCLEOs and
   cables). Add where each came from beside its serial, here.

## PPK2 settings (D5, after the smoke run)

- **Mode:** source meter, 3.300 V, into pin 36, with pin 37 (3V3_EN) tied to GND and the micro-USB unplugged.
- **Logic port:** D0 to GP2 (pin 4), logic VCC to the measured rail (pin 36), logic GND to a board GND.
- Meter-check first: with 3V3_EN low and USB in, pin 36 should read ~0 V (regulator off); with the PPK2 on
  and USB out, pin 36 reads 3.30 V. Record both in this file.
