# firmware/l552zeq: NUCLEO-L552ZE-Q board support

Board support for the shared harness (`firmware/harness/`) on the
NUCLEO-L552ZE-Q (STM32L552ZET6Q, Cortex-M33F, Armv8-M Mainline, 512 KiB
flash, 256 KiB SRAM).

| file | role |
| ---- | ---- |
| `startup.c` | 16-entry vector table, reset handler (.data copy, .bss zero, FPU on), default handler |
| `l552zeq.ld` | flash at 0x08000000, SRAM1 + SRAM2 as one 256 KiB block at 0x20000000; asserts ≥ 144 KiB left for the stack |
| `platform.c` | `bench_platform.h`: clock (`CLOCK=ref|nominal`), trigger pin, UART, SysTick |

## Build, flash, run

```sh
make -C firmware/harness BOARD=l552zeq LIB=mlkem_native ITERATIONS=1000 SEED=1 MSG_BYTES=59
bash scripts/e1_harness.sh clockcheck l552zeq        # measure the core clock first
bash scripts/e1_harness.sh run l552zeq mlkem_native  # build + flash + capture into data/raw/e1/
```

## Configuration (and why)

- **TrustZone off, non-secure only.** The option bytes read TZEN = 0
  (`FLASH_OPTR` = 0x7feff8aa on 2026-10-18: RDP level 0, dual-bank), checked
  with OpenOCD (`flash info 0`). With TZEN = 0 there is no secure world: the
  image runs from 0x08000000 and every peripheral is used at its
  non-secure address. Nothing here sets TZEN; if a board reads TZEN = 1,
  clear it (RDP regression) before using this code.
- **Clock, `CLOCK=ref` (default): 20 MHz.** HSI16 → PLL (M = 1, N = 10,
  R = /8), voltage range 1, flash 0 wait states, ICACHE on. This is the
  L4R5ZI's SYSCLK and wait-state setting (pqm4's `CLOCK_BENCHMARK`), so
  cycle counts compare across the two cores without flash latency in
  them. The L5 boots in range 2 (max 26 MHz, and 0 wait states only up to
  8 MHz), so range 1 is set explicitly.
- **Clock, `CLOCK=nominal`: 110 MHz,** the L552's maximum. HSI16 / 4 = 4 MHz
  → ×55 = 220 MHz VCO → R = /2. Voltage range 0 (entered through range 1),
  flash 5 wait states (RM0438: range 0, 100–110 MHz), and the switch is made
  with AHB at /2 for more than 1 µs, as for any SYSCLK above 80 MHz.
- **Measured** on 2026-10-18 against the host clock
  (`orchestrator/clockcheck.py`): see the notebook. Both settings run
  0.15–0.2 % fast on this board, i.e. the HSI16 trim (datasheet: ±1 %).
- **ICACHE.** The L5 has no flash prefetch or data cache (the L4+ has an
  ART accelerator); its 8 KiB ICACHE on the C-bus caches code and constants
  read from flash. On at both clocks; at 0 wait states it changes nothing.
- **Data link, `UART=vcp` (default, bring-up).** LPUART1 on PG7 (TX) /
  PG8 (RX), AF8, wired to the ST-LINK virtual COM port on this board
  (UM2581), 115200 8N1. PG7/PG8 sit on VDDIO2, so `PWR_CR2.IOSV` is set.
- **Data link, `UART=ftdi`.** USART2 on PD5 (TX, Zio CN9 pin 6) / PD6 (RX,
  CN9 pin 4), AF7, to the FTDI Friend; same baud and framing. Wiring:
  `docs/wiring_l552zeq.md`.
- **Trigger.** PF15, Zio D2 (CN10 pin 12), high during each measured
  operation; it goes to the PPK2 logic port. Until 2026-10-19 it was PC7,
  which on this board reaches only the unpopulated ST morpho footprint
  (CN12 pin 19) and drives LD1's transistor; LD1 no longer lights during
  operations. Every run before then (fw ≤ 9dd1a3a) toggled PC7.
- **SysTick.** Core clock, reload 2^24 − 1 (0.84 s at 20 MHz), handler
  calls `bench_counter_poll()`, so the 64-bit DWT extension never misses a
  wrap.
- **Stack.** 128 KiB painted (`BENCH_STACK_PAINT_BYTES`): ML-DSA-65 sign
  needs about 80 KB with PQClean.

## Debug probe

The on-board probe enumerates as ST-LINK V2.1 (0483:374B, firmware
V2J34M25), not an STLINK-V3E. OpenOCD's `target/stm32l5x.cfg` works with
the plain `interface/stlink.cfg` (hla) and notes that this adapter cannot
debug the secure state, which TZEN = 0 makes moot.

## USB note

The ST-LINK is attached to WSL (`usbipd`), as the USB policy in
the project's rules have it (2026-10-19) for the ST-LINK, the PPK2 and the FTDI.
