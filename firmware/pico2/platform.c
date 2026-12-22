/*
 * platform.c - Raspberry Pi Pico 2 (RP2350) board port for the harness: both the Cortex-M33 (BOARD=pico2) and the
 * Hazard3 RISC-V (BOARD=pico2_rv) builds (2026-11-05, compile-only: no image has run on a board yet;
 * docs/pico2_bringup.md decisions D2-D4, D6).
 *
 * Register-level, against the pinned pico-sdk's register headers (libs/pico-sdk 2.3.1, hardware_regs only; no SDK
 * runtime). RP2350 Datasheet chapters: Resets, Clocks (XOSC, PLL), UART (PL011), GPIO / pads (IO_BANK0, PADS_BANK0;
 * pads start isolated after reset and need ISO cleared), SIO.
 *
 *   Clocks (D4): XOSC 12 MHz -> PLL_SYS.
 *     CLOCK=ref     20 MHz: VCO 1200 MHz (FBDIV 100), POSTDIV1 6, POSTDIV2 5 = 40 MHz, clk_sys divided by 2.
 *     CLOCK=nominal 150 MHz: VCO 1500 MHz (FBDIV 125), POSTDIV1 5, POSTDIV2 2 (the board's default system clock).
 *     clk_peri (the UART's clock) = clk_sys.
 *   Data link (D2): UART0 on GPIO0 (TX) / GPIO1 (RX), function UART, BENCH_UART_BAUD 8N1 to the FTDI Friend.
 *   Trigger: GPIO2 (SIO output), for the PPK2's D0 once D5 (energy wiring) is settled.
 *   Counter: M33: DWT CYCCNT (bench.c) extended by SysTick calling bench_counter_poll() every 2^24 cycles; whether
 *     the RP2350's M33 implements CYCCNT is checked on the board (bring-up step 2). Hazard3: 64-bit mcycle
 *     (bench.c), counting enabled at reset (startup.c clears mcountinhibit); no tick.
 *   Supply and temperature: not implemented (0 / BENCH_TEMP_NONE), as on the L4R5.
 */
#include <stddef.h>
#include <stdint.h>

#include "bench.h"
#include "bench_platform.h"

#include "hardware/regs/addressmap.h"
#include "hardware/regs/clocks.h"
#include "hardware/regs/io_bank0.h"
#include "hardware/regs/pads_bank0.h"
#include "hardware/regs/pll.h"
#include "hardware/regs/resets.h"
#include "hardware/regs/sio.h"
#include "hardware/regs/uart.h"
#include "hardware/regs/xosc.h"

#ifndef BENCH_BOARD_HZ
#error "platform.c: BENCH_BOARD_HZ (board_config.h) not defined"
#endif
/* BENCH_UART_BAUD: bench_platform.h (one default; options.tsv BAUD) */
#define BOARD_XOSC_HZ 12000000u /* the Pico 2 crystal */
#define TRIGGER_GPIO 2u

#define REG(addr) (*(volatile uint32_t *)(uintptr_t)(addr))
/* Atomic register aliases (RP2350 Datasheet, "Atomic register access"): +0x2000 set, +0x3000 clear. */
#define REG_SET(addr) REG((addr) + 0x2000u)
#define REG_CLR(addr) REG((addr) + 0x3000u)

static void unreset(uint32_t bits)
{
    REG_CLR(RESETS_BASE + RESETS_RESET_OFFSET) = bits;
    while ((REG(RESETS_BASE + RESETS_RESET_DONE_OFFSET) & bits) != bits) {
    }
}

static void xosc_start(void)
{
    /* the startup delay in units of 256 cycles of the crystal, x64 (pico-sdk's RP2350 multiplier) */
    REG(XOSC_BASE + XOSC_STARTUP_OFFSET) = ((BOARD_XOSC_HZ / 1000u + 128u) / 256u) * 64u;
    REG(XOSC_BASE + XOSC_CTRL_OFFSET) = (XOSC_CTRL_FREQ_RANGE_VALUE_1_15MHZ << XOSC_CTRL_FREQ_RANGE_LSB) |
                                        (XOSC_CTRL_ENABLE_VALUE_ENABLE << XOSC_CTRL_ENABLE_LSB);
    while (!(REG(XOSC_BASE + XOSC_STATUS_OFFSET) & XOSC_STATUS_STABLE_BITS)) {
    }
}

static void pll_sys_start(uint32_t fbdiv, uint32_t post1, uint32_t post2)
{
    unreset(RESETS_RESET_PLL_SYS_BITS);
    REG(PLL_SYS_BASE + PLL_CS_OFFSET) = 1u << PLL_CS_REFDIV_LSB; /* 12 MHz reference */
    REG(PLL_SYS_BASE + PLL_FBDIV_INT_OFFSET) = fbdiv;
    REG_CLR(PLL_SYS_BASE + PLL_PWR_OFFSET) = PLL_PWR_PD_BITS | PLL_PWR_VCOPD_BITS;
    while (!(REG(PLL_SYS_BASE + PLL_CS_OFFSET) & PLL_CS_LOCK_BITS)) {
    }
    REG(PLL_SYS_BASE + PLL_PRIM_OFFSET) = (post1 << PLL_PRIM_POSTDIV1_LSB) | (post2 << PLL_PRIM_POSTDIV2_LSB);
    REG_CLR(PLL_SYS_BASE + PLL_PWR_OFFSET) = PLL_PWR_POSTDIVPD_BITS;
}

static void clock_setup(void)
{
    xosc_start();
    /* clk_ref from the crystal; clk_sys from clk_ref (glitchless) while the PLL is (re)started */
    REG(CLOCKS_BASE + CLOCKS_CLK_REF_CTRL_OFFSET) = CLOCKS_CLK_REF_CTRL_SRC_VALUE_XOSC_CLKSRC << CLOCKS_CLK_REF_CTRL_SRC_LSB;
    while (!(REG(CLOCKS_BASE + CLOCKS_CLK_REF_SELECTED_OFFSET) & (1u << CLOCKS_CLK_REF_CTRL_SRC_VALUE_XOSC_CLKSRC))) {
    }
    REG_CLR(CLOCKS_BASE + CLOCKS_CLK_SYS_CTRL_OFFSET) = CLOCKS_CLK_SYS_CTRL_SRC_BITS; /* SRC = clk_ref */
    while (!(REG(CLOCKS_BASE + CLOCKS_CLK_SYS_SELECTED_OFFSET) & 1u)) {
    }
#if defined(BENCH_CLOCK_NOMINAL)
    pll_sys_start(125u, 5u, 2u); /* 150 MHz */
    REG(CLOCKS_BASE + CLOCKS_CLK_SYS_DIV_OFFSET) = 1u << CLOCKS_CLK_SYS_DIV_INT_LSB;
#else
    pll_sys_start(100u, 6u, 5u); /* 40 MHz, divided by 2 below: 20 MHz */
    REG(CLOCKS_BASE + CLOCKS_CLK_SYS_DIV_OFFSET) = 2u << CLOCKS_CLK_SYS_DIV_INT_LSB;
#endif
    REG(CLOCKS_BASE + CLOCKS_CLK_SYS_CTRL_OFFSET) =
        (CLOCKS_CLK_SYS_CTRL_AUXSRC_VALUE_CLKSRC_PLL_SYS << CLOCKS_CLK_SYS_CTRL_AUXSRC_LSB) |
        (CLOCKS_CLK_SYS_CTRL_SRC_VALUE_CLKSRC_CLK_SYS_AUX << CLOCKS_CLK_SYS_CTRL_SRC_LSB);
    while (!(REG(CLOCKS_BASE + CLOCKS_CLK_SYS_SELECTED_OFFSET) &
             (1u << CLOCKS_CLK_SYS_CTRL_SRC_VALUE_CLKSRC_CLK_SYS_AUX))) {
    }
    REG(CLOCKS_BASE + CLOCKS_CLK_PERI_CTRL_OFFSET) =
        CLOCKS_CLK_PERI_CTRL_ENABLE_BITS | (CLOCKS_CLK_PERI_CTRL_AUXSRC_VALUE_CLK_SYS << CLOCKS_CLK_PERI_CTRL_AUXSRC_LSB);
}

static void uart_setup(void)
{
    /* PL011 divisor in 64ths: clk_peri * 4 / baud = IBRD * 64 + FBRD (rounded) */
    uint32_t div = (uint32_t)((8u * (uint64_t)BENCH_BOARD_HZ / BENCH_UART_BAUD + 1u) / 2u);
    unreset(RESETS_RESET_IO_BANK0_BITS | RESETS_RESET_PADS_BANK0_BITS | RESETS_RESET_UART0_BITS);
    REG(UART0_BASE + UART_UARTIBRD_OFFSET) = div >> 6;
    REG(UART0_BASE + UART_UARTFBRD_OFFSET) = div & 0x3fu;
    REG(UART0_BASE + UART_UARTLCR_H_OFFSET) = (3u << UART_UARTLCR_H_WLEN_LSB) | UART_UARTLCR_H_FEN_BITS; /* 8N1, FIFOs */
    REG(UART0_BASE + UART_UARTCR_OFFSET) = UART_UARTCR_UARTEN_BITS | UART_UARTCR_TXE_BITS | UART_UARTCR_RXE_BITS;
    /* GPIO0 = UART0 TX, GPIO1 = UART0 RX (function 2); pads: un-isolate, RX input enabled */
    REG(IO_BANK0_BASE + IO_BANK0_GPIO0_CTRL_OFFSET) = IO_BANK0_GPIO0_CTRL_FUNCSEL_VALUE_UART0_TX;
    REG(IO_BANK0_BASE + IO_BANK0_GPIO1_CTRL_OFFSET) = IO_BANK0_GPIO1_CTRL_FUNCSEL_VALUE_UART0_RX;
    REG_SET(PADS_BANK0_BASE + PADS_BANK0_GPIO1_OFFSET) = PADS_BANK0_GPIO1_IE_BITS;
    REG_CLR(PADS_BANK0_BASE + PADS_BANK0_GPIO0_OFFSET) = PADS_BANK0_GPIO0_ISO_BITS;
    REG_CLR(PADS_BANK0_BASE + PADS_BANK0_GPIO1_OFFSET) = PADS_BANK0_GPIO1_ISO_BITS;
}

static void trigger_setup(void)
{
    REG(SIO_BASE + SIO_GPIO_OUT_CLR_OFFSET) = 1u << TRIGGER_GPIO;
    REG(SIO_BASE + SIO_GPIO_OE_SET_OFFSET) = 1u << TRIGGER_GPIO;
    REG(IO_BANK0_BASE + IO_BANK0_GPIO2_CTRL_OFFSET) = IO_BANK0_GPIO2_CTRL_FUNCSEL_VALUE_SIO_2;
    REG_CLR(PADS_BANK0_BASE + PADS_BANK0_GPIO2_OFFSET) = PADS_BANK0_GPIO2_ISO_BITS;
}

#if defined(__arm__)
/* SysTick (Armv8-M core peripheral): a 2^24-cycle period extends the 32-bit DWT CYCCNT (bench_platform.h). */
#define SYST_CSR (*(volatile uint32_t *)0xE000E010u)
#define SYST_RVR (*(volatile uint32_t *)0xE000E014u)
#define SYST_CVR (*(volatile uint32_t *)0xE000E018u)

static void systick_setup(void)
{
    SYST_RVR = 0x00FFFFFFu;
    SYST_CVR = 0u;
    SYST_CSR = 7u; /* processor clock, interrupt, enable */
}

void SysTick_Handler(void);
void SysTick_Handler(void)
{
    bench_counter_poll();
}
#endif

void bench_platform_init(void)
{
    clock_setup();
    uart_setup();
    trigger_setup();
#if defined(__arm__)
    systick_setup();
#endif
}

void bench_platform_trigger(int high)
{
    if (high) {
        REG(SIO_BASE + SIO_GPIO_OUT_SET_OFFSET) = 1u << TRIGGER_GPIO;
    } else {
        REG(SIO_BASE + SIO_GPIO_OUT_CLR_OFFSET) = 1u << TRIGGER_GPIO;
    }
}

void bench_platform_write(const uint8_t *data, size_t len)
{
    size_t i;
    for (i = 0; i < len; i++) {
        while (REG(UART0_BASE + UART_UARTFR_OFFSET) & UART_UARTFR_TXFF_BITS) {
        }
        REG(UART0_BASE + UART_UARTDR_OFFSET) = data[i];
    }
    while (REG(UART0_BASE + UART_UARTFR_OFFSET) & UART_UARTFR_BUSY_BITS) {
    }
}

/* The data link's receive side: UART0's RX FIFO (32 entries), read without waiting (R1's acknowledged transport). */
size_t bench_platform_read(uint8_t *buf, size_t cap)
{
    size_t n = 0;
    while (n < cap && !(REG(UART0_BASE + UART_UARTFR_OFFSET) & UART_UARTFR_RXFE_BITS)) {
        buf[n++] = (uint8_t)REG(UART0_BASE + UART_UARTDR_OFFSET);
    }
    return n;
}

const char *bench_platform_board(void)
{
#if defined(__riscv)
    return "pico2_rv";
#else
    return "pico2";
#endif
}

uint32_t bench_platform_vdd_mv(uint32_t *sum, uint32_t *n, uint32_t *cal)
{
    if (sum) {
        *sum = 0;
    }
    if (n) {
        *n = 0;
    }
    if (cal) {
        *cal = 0;
    }
    return 0;
}

int32_t bench_platform_temp_c10(void)
{
    return BENCH_TEMP_NONE;
}

/* ---- bench_platform_idle (bench_platform.h; the decision of 2026-11-17) ----
 * M33: WFI only; SysTick (above) wakes the core, `ticks` = SysTick periods (2^24 core cycles). The clocks compared
 * before and after: clk_sys's control and divider, PLL_SYS's lock, UART0's divisors. The RP2350's dormant / sleep
 * states are not measured (the plan: Stop 1 on the L552 only), so states 2 and 3 are "not expressible on this board".
 * Hazard3 (pico2_rv): no periodic interrupt is configured on that core (its 64-bit counter needs none), so WFI would
 * not return: not expressible there either (the plan measures the RP2350's generator from the M33). */
uint32_t bench_platform_idle_hsi48_cycles(void)
{
    return 0u;
}

int bench_platform_idle(int state, uint32_t ticks)
{
#if defined(__arm__)
    if (state != BENCH_IDLE_WFI) {
        return BENCH_IDLE_NOT_EXPRESSIBLE;
    }
    const uint32_t ctrl = REG(CLOCKS_BASE + CLOCKS_CLK_SYS_CTRL_OFFSET), div = REG(CLOCKS_BASE + CLOCKS_CLK_SYS_DIV_OFFSET);
    const uint32_t lock = REG(PLL_SYS_BASE + PLL_CS_OFFSET) & PLL_CS_LOCK_BITS;
    const uint32_t ibrd = REG(UART0_BASE + UART_UARTIBRD_OFFSET), fbrd = REG(UART0_BASE + UART_UARTFBRD_OFFSET);
    for (uint32_t i = 0; i < ticks; i++) {
        __asm volatile("wfi" ::: "memory");
    }
    if (REG(CLOCKS_BASE + CLOCKS_CLK_SYS_CTRL_OFFSET) != ctrl || REG(CLOCKS_BASE + CLOCKS_CLK_SYS_DIV_OFFSET) != div ||
        (REG(PLL_SYS_BASE + PLL_CS_OFFSET) & PLL_CS_LOCK_BITS) != lock ||
        REG(UART0_BASE + UART_UARTIBRD_OFFSET) != ibrd || REG(UART0_BASE + UART_UARTFBRD_OFFSET) != fbrd) {
        return BENCH_IDLE_CLOCK_CHANGED;
    }
    return BENCH_IDLE_OK;
#else
    (void)state;
    (void)ticks;
    return BENCH_IDLE_NOT_EXPRESSIBLE;
#endif
}
