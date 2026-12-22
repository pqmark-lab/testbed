# firmware/pico2: Raspberry Pi Pico 2 (RP2350) port of the harness

On the bench since 2026-11-05 and qualified for E1 on both cores the same day. The final E1 rows come from
`campaigns/final/final_e1_pico2_m33.yaml`, `final_e1_pico2_m33_energy.yaml` and `final_e1_pico2_rv.yaml`. Wiring:
`docs/wiring_pico2.md`.

| file | what |
|---|---|
| `startup.c` | reset for both cores (the M33 vector table; Hazard3 in inline assembly: gp, sp, mtvec, mcycle counting on), the copy of code and data to SRAM, and the boot ROM's IMAGE_DEF block (the layout of pico-sdk's `embedded_start_block.inc.S`) |
| `platform.c` | clocks (XOSC 12 MHz → PLL_SYS: CLOCK=ref 20 MHz, nominal 150 MHz), UART0 on GPIO0/1 to the FTDI (D2), the trigger on GPIO2, SysTick → `bench_counter_poll` on the M33 |
| `pico2.ld` | the measurement layout: stored in flash, run from SRAM (D3); the stack reserve at the bottom of SRAM0–3 (B1) |
| `pico2_xip.ld` | the labelled XIP layout (`XIP=1`): code runs from flash through the 16 kB XIP cache |

Builds (`firmware/harness/Makefile`):

```sh
make -C firmware/harness BOARD=pico2    LIB=mlkem_native             # Cortex-M33, Arm GNU 13.3.Rel1
make -C firmware/harness BOARD=pico2_rv LIB=pqclean                  # Hazard3, xPack RISC-V GCC 15.2.0-1
make -C firmware/harness BOARD=pico2    LIB=mlkem_native CLOCK=nominal XIP=1
```

Each gives `harness_<board>.elf`, `.hex` and, where picotool is installed, `.uf2` (`rp2350-arm-s` / `rp2350-riscv`).
`picotool info -a <uf2>` shows the IMAGE_DEF block the boot ROM will find. The runner flashes the board over SWD
through the Raspberry Pi Debug Probe with Raspberry Pi's OpenOCD (`orchestrator/capture.py`, `orchestrator/manifest.py`
`BOARDS`); BOOTSEL and a UF2 copy remain a fallback.
Toolchains and the pico-sdk pin: `orchestrator/registry/toolchains.yaml`; tests: `tests/orchestrator/test_pico2_build.py`.
