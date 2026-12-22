# firmware/l4r5zi: NUCLEO-L4R5ZI-P board support

Board support for the shared harness (`firmware/harness/`) on the
NUCLEO-L4R5ZI-P (STM32L4R5ZIT6P, Cortex-M4F, 2 MiB flash, 640 KiB SRAM).
pqm4 uses the same board as its reference platform.

| file | role |
| ---- | ---- |
| `startup.c` | 16-entry vector table, reset handler (.data copy, .bss zero, FPU on), default handler |
| `l4r5zi.ld` | flash at 0x08000000, the 640 KiB SRAM as one block at 0x20000000; asserts ≥ 144 KiB left for the stack |
| `platform.c` | `bench_platform.h`: clock, trigger pin, UART, SysTick |

## Build, flash, run

```sh
make -C firmware/harness BOARD=l4r5zi LIB=pqclean ITERATIONS=1000 SEED=1 MSG_BYTES=59
bash scripts/e1_l4r5zi.sh harness            # build + flash + capture into data/raw/e1/
```

The run is fixed at build time: `ITERATIONS`, `SEED`, `MSG_BYTES`, `SLIP`
(0 = text lines, 1 = SLIP frames). `CLOCK_CHECK=1` builds an image that
prints `#clk,<k>` every 20 M cycles instead, to check the core clock against
the host's.

## Configuration (and why)

- **Clock, 20 MHz.** HSI16 → PLL (M = 1, N = 10, R = /8), voltage range 1,
  flash 0 wait states, I-cache + D-cache + prefetch on. This is pqm4's
  `CLOCK_BENCHMARK` for this board (`libs/pqm4/common/hal-opencm3.c`), so the
  cycle counts can be compared directly. Zero wait states keep flash latency
  out of the counts. pqm4's README says 24 MHz, but its code configures
  20 MHz. Measured on 2026-10-18: 20.002 MHz against the host clock (±0.1 %,
  USB timing jitter).
- **Data link, bring-up only.** LPUART1 on PG7/PG8 (AF8), which the
  NUCLEO-144 wires to the ST-LINK virtual COM port (`/dev/ttyACM0`), at
  115200 8N1. PG7/PG8 sit on VDDIO2, so `PWR_CR2.IOSV` is set. This is the
  same UART pqm4 uses (at 38400). The FTDI link replaces it once wired.
- **Trigger.** PC7, which also drives LD1 (green LED); high during each
  measured operation.
- **SysTick.** Core clock, reload 2^24 − 1 (0.84 s), handler calls
  `bench_counter_poll()`, so the 64-bit DWT extension never misses a wrap.
  pqm4 runs SysTick with the same reload for its own timer.
- **Not used:** HSI48 and the TRNG (pqm4 enables them for `randombytes`).
  The harness's randomness is the seeded `bench_rng`.

## Compiler flags

The Makefile follows pqm4's benchmark builds: `-O3 -mcpu=cortex-m4 -mthumb
-mfloat-abi=hard -mfpu=fpv4-sp-d16 -ffreestanding`, with library code in
`-std=gnu99`, and links full newlib (`--specs=nosys.specs`, as pqm4 does;
newlib-nano's string functions are built for size, not speed). Toolchain: Arm GNU Toolchain 13.3.Rel1 (gcc 13.3.1).
pqm4's published numbers used gcc 11.3.1.

## USB note

The ST-LINK is attached to WSL (`usbipd`), as the USB policy in
the project's rules have it (2026-10-19) for the ST-LINK, the PPK2 and the FTDI.
