/*
 * bench_platform.h - what each board must provide to the harness.
 *
 * One implementation per target: platform_host.c for the host, and
 * firmware/<board>/platform.c for each board (not written yet). Everything
 * board-specific (clocks, GPIO, UART) stays behind these four functions.
 *
 * One duty goes the other way: on a Cortex-M board, whose DWT->CYCCNT is 32
 * bit, bench_platform_init() must start a periodic interrupt (SysTick is
 * the natural choice) whose handler calls bench_counter_poll() (bench.h).
 * The period must stay below 2^32 cycles; anything up to SysTick's maximum
 * 24-bit reload (2^24 cycles, 0.14 s at 120 MHz) is far inside that. Each
 * tick adds a few tens of cycles to whatever operation it interrupts:
 * about 3 ppm at a 2^24-cycle period. The host and RISC-V counters are
 * 64 bit and need no tick.
 */
#ifndef BENCH_PLATFORM_H
#define BENCH_PLATFORM_H

/* The data link's baud rate: make BAUD=N (options.tsv; board_config.h, force-included first), else the platforms'
 * one default, here and nowhere else (a review of 2026-11-30). */
#ifndef BENCH_UART_BAUD
#define BENCH_UART_BAUD 115200u
#endif

#include <stddef.h>
#include <stdint.h>

/* Clocks, the trigger GPIO (driven low) and the data UART (FTDI link). */
void bench_platform_init(void);

/* Drive the measurement trigger pin: non-zero = high. The PPK2 logic input
 * watches this pin to attribute energy to each measured operation. */
void bench_platform_trigger(int high);

/* Blocking write of raw bytes to the data link (UART to the FTDI Friend). */
void bench_platform_write(const uint8_t *data, size_t len);

/* Copy up to cap bytes already received on the data link into buf without waiting; return how many (0: none yet).
 * Only boards with a receive path define it (the Pico 2's UART0; the nRF54L15's UARTE20 and the L552's LPUART1/USART2 in RNG_ACK=1 images; the host
 * build, through bench_host_read_hook): R1's
 * acknowledged block transport (make RNG_ACK=1) is the one caller, and the Makefile refuses RNG_ACK elsewhere. */
size_t bench_platform_read(uint8_t *buf, size_t cap);

/* Board identifier written to the CSV `board` column: "host", "l4r5zi", ... */
const char *bench_platform_board(void);

/* The MCU's supply, measured once at boot: VDDA in mV from the internal
 * reference (VREFINT) and its factory calibration, or 0 where the board
 * does not implement it (host, l4r5zi). `sum` and `n` give the raw ADC
 * readings (their sum over n conversions), `cal` the calibration word, so
 * the host can recompute the value. Any of the pointers may be NULL. The
 * ADC is switched off again before returning (no idle current added). */
uint32_t bench_platform_vdd_mv(uint32_t *sum, uint32_t *n, uint32_t *cal);

/* The die temperature in tenths of a degree C from the internal sensor and its factory calibration, or
 * BENCH_TEMP_NONE where the board does not implement it (host, l4r5zi). Read between measurements only: the ADC
 * is switched on and off again around it (2026-11-02, the project: temperature per trial, to test the
 * idle-current drift seen in E3b). */
#define BENCH_TEMP_NONE (-32768)
int32_t bench_platform_temp_c10(void);

/* Idle states (R1's start-up-after-idle rows; the decision of 2026-11-17). Enter `state` for about `ticks` of
 * the board's wake-up timer (stated by each platform: SysTick periods for WFI; the L552's LPTIM1 on the LSE for Stop)
 * and return with every clock as it was before entry: SYSCLK's source and the PLL, HSI48 if it was on (its restart
 * completed before return, so a caller's next timing does not contain it), the UART's divider. The function checks
 * these against their values before entry itself and reports a difference, never a silently different clock.
 * The caller makes sure nothing is in flight (the generator disabled; the data link idle). */
#define BENCH_IDLE_WFI 1
#define BENCH_IDLE_STOP1 2
#define BENCH_IDLE_STOP1LP 3   /* Stop 1 with HSI16 not kept on for the UART (the E3 stop1lp state) */
#define BENCH_IDLE_OK 0
#define BENCH_IDLE_NOT_EXPRESSIBLE (-1)  /* the board has no such state: the row reads "not expressible on this board" */
#define BENCH_IDLE_CLOCK_CHANGED (-2)    /* a clock differs after return from its value before entry */
#define BENCH_IDLE_NO_WAKE (-3)          /* the wake-up timer did not fire within the implementation's bound */
int bench_platform_idle(int state, uint32_t ticks);

/* Core cycles the last bench_platform_idle spent restarting HSI48 after a Stop state (0 if none): the restart an
 * implementer waking from Stop also pays, reported by itself and kept out of rng_startup (the project, 23:56Z, (b)). */
uint32_t bench_platform_idle_hsi48_cycles(void);

#endif /* BENCH_PLATFORM_H */
