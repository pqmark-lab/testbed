# NUCLEO-L552ZE-Q wiring: PPK2 (E3) and FTDI data link

![L552 wiring: PPK2 source meter on JP5 pin 2, trigger on PF15, FTDI on USART2](wiring_l552zeq.svg)

Diagram: [`wiring_l552zeq.svg`](wiring_l552zeq.svg) (the maintainer, 2026-10-26 UTC).

Status, 2026-10-19: wired and meter-checked. JP5 pin 2 is the MCU side
(0 V with the jumper out and the board on USB); pin 1 is the board 3V3 side
(3.306 V).

Pins were checked against UM2581 Rev 5 (May 2022). The manual is ST's
UM2581 (st.com).
Tables cited: Table 4 (default jumpers), Table 15 (jumpers), Table 16
(solder bridges), Tables 19 and 20 (Zio CN9 and CN10) and Table 21 (ST morpho).

The firmware build is `make -C firmware/harness BOARD=l552zeq LIB=... UART=ftdi`.
It uses USART2 for the data link and toggles the trigger on PF15.

## Connections

Unplug the board (USB) and switch the PPK2 output off while wiring.

| Signal | Board | PPK2 / FTDI |
| ------ | ----- | ----------- |
| MCU supply | JP5 (IDD): remove the jumper. **Pin 2 is the MCU side (VDD_MCU)**, pin 1 the board 3V3 side (meter-checked, below). | PPK2 VOUT → JP5 pin 2. Pin 1 stays open. |
| Ground | CN10 pin 17 (GND). It sits in the odd row, beside pin 18 (D42); D0 is pin 16 in the even row. | PPK2 GND and FTDI GND |
| Trigger | **PF15 = Zio D2, CN10 pin 12** (the harness drives it high during each measured operation) | PPK2 logic port D0 |
| Logic reference | the measured rail: PPK2 VOUT / JP5 pin 2 | PPK2 logic port VCC |
| Logic ground | a board GND | PPK2 logic port GND |
| Data link TX | USART2 TX = PD5, CN9 pin 6 (D53, USART_B_TX) | FTDI RX |
| Data link RX | USART2 RX = PD6, CN9 pin 4 (D52, USART_B_RX) | FTDI TX |
| FTDI VCC | — | not connected |

Other GND pins on CN10 are 5, 22 and 27. On CN9 they are 12 and 23.

Other jumpers stay at their defaults (UM2581 Table 4):

| Jumper | Setting | Meaning |
| ------ | ------- | ------- |
| JP4 | [1-2] | VDD_MCU = 3V3 |
| JP6 | [1-2] | 5 V from the ST-LINK USB |
| JP3 | on | T_NRST |
| CN4 | [1-2] and [3-4] | on-board ST-LINK to the MCU |

UM2581 §6.4 says to remove JP3 when the board runs from external 3V3. That
applies when the ST-LINK is unpowered. Here the board USB still powers the
ST-LINK, so JP3 stays on.

## PPK2 settings

- **Mode:** source meter, 3.300 V, into JP5 pin 2.
- **Logic port:** D0 to the trigger, logic VCC to VOUT (JP5 pin 2), logic
  GND to a board GND. The logic port's level shifters need their VCC
  reference even in source-meter mode: with only D0 wired (2026-10-19, first
  try) all eight logic bits read 0 while PF15 toggled. Logic VCC goes on the
  measured rail, not the board 3V3 on JP5 pin 1, so the two supplies never
  meet; the reference draws microamps, inside the measurement.
- **Ground:** PPK2 GND to CN10 pin 17.

## FTDI settings

- **VCC:** not connected. The board is powered by its USB (ST-LINK side)
  and the MCU by the PPK2.
- **Logic level:** 3.3 V on the FTDI Friend (its default).

## Power-up and power-down order

**Power up:**
1. Switch the PPK2 output on (3.300 V on JP5 pin 2).
2. Plug in the board USB (CN1, ST-LINK).
3. Plug in the FTDI's USB.

**Power down:** the reverse. Unplug the FTDI USB, then the board USB, then
switch the PPK2 output off.

Why this order: the ST-LINK's SWD and VCP lines and the FTDI's TX line idle
high once their USB is powered. If the MCU is still unpowered, each of those
lines back-feeds VDD_MCU through the pin's protection diode, which falsifies
the first samples and stresses the pin. The PPK2 output has to come up first.

## JP5 pin sides (meter-checked)

Measured 2026-10-19 by the maintainer, JP5 out, board on USB only: pin 1 reads
3.306 V (board 3V3, from the LDO), pin 2 reads 0 V (VDD_MCU). So the PPK2
VOUT goes on pin 2, which agrees with Table 15 ("the external 3V3 source can
be connected on pin 2") and contradicts the reading of §6.4.1 below.

UM2581 never draws JP5's pins, and its text points both ways:

- §6.4.1 lists "JP5 pin 2" with CN8 pin 7 and CN11 pin 16 as the board's
  3V3 net. Read literally, that makes pin 2 the board side; the meter says
  otherwise.
- Table 15 says that with JP5 off, "the external 3V3 source can be
  connected on pin 2".

Which pin is the square pad is not stated anywhere in the manual.

The check, for another board:
1. Remove JP5 and plug in the board USB, with nothing else connected.
2. Measure each JP5 pin against GND.
   - The pin at about 3.3 V is the board 3V3 side, fed by the LDO. Leave it open.
   - The pin near 0 V is the MCU side. Connect the PPK2 VOUT there.
3. Unplug the USB before connecting the PPK2.

The board's schematic (MB1361) settles it. It is not in the UM.

## What the PPK2 measures

The default solder bridges (UM2581 Table 9 and Table 16) tie these supplies
to VDD / VDD_MCU:

| Supply | Solder bridge |
| ------ | ------------- |
| VDD | (direct) |
| VDDSMPS | SB4 |
| VDDA | SB150 |
| VBAT | SB146 |
| VDD_USB | SB132 |
| VDDIO2 (PG2–PG15) | SB133 |

So the measured current covers the whole MCU. The PG7/PG8 VCP pins sit on
VDDIO2 and are unused with `UART=ftdi`.

UM2581 §6.8 says JP4 also carries the U100 level shifter's supply. Whether
JP5 does is not stated; confirm it on the schematic.

The trigger left PC7 because:
- PC7 drives LD1's transistor, an extra load on the measured supply;
- PC7 reaches only the unpopulated ST morpho footprint (CN12 pin 19).

PF15 drives nothing else on the board.
