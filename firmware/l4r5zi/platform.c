/*
 * platform.c - bench_platform.h for the NUCLEO-L4R5ZI-P (STM32L4R5ZIT6P).
 *
 * Clock: the same tree as pqm4's CLOCK_BENCHMARK for this board
 * (libs/pqm4/common/hal-opencm3.c), so cycle counts are comparable:
 *   HSI16 -> PLL (M = 1, N = 10, R = /8) -> SYSCLK = HCLK = PCLK1/2 = 20 MHz,
 *   voltage range 1, flash 0 wait states, I-cache + D-cache + prefetch on.
 * pqm4 additionally runs HSI48 and the TRNG; the harness uses neither (its
 * randomness is the seeded bench_rng), which does not change CPU timing.
 *
 * Data link: LPUART1 on PG7 (TX) / PG8 (RX), which the NUCLEO-144 routes to
 * the ST-LINK virtual COM port (/dev/ttyACM0). This is for bring-up only;
 * the FTDI link replaces it once wired. 8N1, BENCH_UART_BAUD (115200).
 *
 * Trigger: PC7, which also drives LD1 (green LED). High during each
 * measured operation.
 *
 * SysTick: processor clock, reload 2^24 - 1 (one tick every 0.84 s at
 * 20 MHz), handler calls bench_counter_poll() so the 64-bit extension of
 * DWT->CYCCNT never misses a wrap. pqm4 runs SysTick with the same reload.
 *
 * Registers are addressed directly (RM0432); no CMSIS or libopencm3.
 */
#include "bench.h"
#include "bench_platform.h"

/* BENCH_UART_BAUD: bench_platform.h (one default; options.tsv BAUD) */

#define BENCH_SYSCLK_HZ 20000000u

#define REG(addr) (*(volatile uint32_t *)(addr))

/* RCC */
#define RCC_BASE 0x40021000u
#define RCC_CR REG(RCC_BASE + 0x00u)
#define RCC_CFGR REG(RCC_BASE + 0x08u)
#define RCC_PLLCFGR REG(RCC_BASE + 0x0Cu)
#define RCC_AHB2ENR REG(RCC_BASE + 0x4Cu)
#define RCC_APB1ENR1 REG(RCC_BASE + 0x58u)
#define RCC_APB1ENR2 REG(RCC_BASE + 0x5Cu)
#define RCC_APB2ENR REG(RCC_BASE + 0x60u)
#define RCC_CCIPR REG(RCC_BASE + 0x88u)

#define RCC_CR_HSION (1u << 8)
#define RCC_CR_HSIRDY (1u << 10)
#define RCC_CR_PLLON (1u << 24)
#define RCC_CR_PLLRDY (1u << 25)

/* PWR */
#define PWR_BASE 0x40007000u
#define PWR_CR1 REG(PWR_BASE + 0x00u)
#define PWR_CR2 REG(PWR_BASE + 0x04u)
#define PWR_SR2 REG(PWR_BASE + 0x14u)
#define PWR_CR2_IOSV (1u << 9)  /* VDDIO2 valid: required for port G */
#define PWR_SR2_VOSF (1u << 10)

/* FLASH */
#define FLASH_ACR REG(0x40022000u)
#define FLASH_ACR_PRFTEN (1u << 8)
#define FLASH_ACR_ICEN (1u << 9)
#define FLASH_ACR_DCEN (1u << 10)

/* GPIO */
#define GPIOC_BASE 0x48000800u
#define GPIOG_BASE 0x48001800u
#define GPIO_MODER(b) REG((b) + 0x00u)
#define GPIO_OSPEEDR(b) REG((b) + 0x08u)
#define GPIO_PUPDR(b) REG((b) + 0x0Cu)
#define GPIO_BSRR(b) REG((b) + 0x18u)
#define GPIO_AFRL(b) REG((b) + 0x20u)
#define GPIO_AFRH(b) REG((b) + 0x24u)

/* LPUART1 */
#define LPUART1_BASE 0x40008000u
#define LPUART_CR1 REG(LPUART1_BASE + 0x00u)
#define LPUART_BRR REG(LPUART1_BASE + 0x0Cu)
#define LPUART_ISR REG(LPUART1_BASE + 0x1Cu)
#define LPUART_TDR REG(LPUART1_BASE + 0x28u)
#define LPUART_ISR_TC (1u << 6)
#define LPUART_ISR_TXE (1u << 7)

/* SysTick */
#define SYST_CSR REG(0xE000E010u)
#define SYST_RVR REG(0xE000E014u)
#define SYST_CVR REG(0xE000E018u)

#define TRIGGER_PIN 7u /* PC7 */

static void clock_setup(void)
{
    RCC_APB1ENR1 |= (1u << 28); /* PWREN */
    RCC_APB2ENR |= (1u << 0);   /* SYSCFGEN */
    (void)RCC_APB2ENR;

    /* Voltage range 1 (the reset default, set explicitly as pqm4 does). */
    PWR_CR1 = (PWR_CR1 & ~(3u << 9)) | (1u << 9);
    while (PWR_SR2 & PWR_SR2_VOSF) {
    }

    RCC_CR |= RCC_CR_HSION;
    while (!(RCC_CR & RCC_CR_HSIRDY)) {
    }

    /* AHB, APB1, APB2 undivided. */
    RCC_CFGR &= ~((0xFu << 4) | (7u << 8) | (7u << 11));

    RCC_CR &= ~RCC_CR_PLLON;
    while (RCC_CR & RCC_CR_PLLRDY) {
    }
    /* PLLSRC = HSI16, M = 1, N = 10, PLLPDIV = 2, Q = /2, R = /8, R enabled:
     * VCO 160 MHz, PLLCLK 20 MHz. Identical to pqm4's
     * _rcc_set_main_pll(HSI16, 1, 10, 2, PLLQ_DIV2, PLLR_DIV8). */
    RCC_PLLCFGR = (2u << 0)      /* PLLSRC: HSI16 */
                  | (0u << 4)    /* PLLM - 1 */
                  | (10u << 8)   /* PLLN */
                  | (0u << 21)   /* PLLQ: /2 */
                  | (1u << 24)   /* PLLREN */
                  | (3u << 25)   /* PLLR: /8 */
                  | (2u << 27);  /* PLLPDIV */
    RCC_CR |= RCC_CR_PLLON;
    while (!(RCC_CR & RCC_CR_PLLRDY)) {
    }

    /* Caches and prefetch on, 0 wait states (valid up to 20 MHz in range 1). */
    FLASH_ACR = (FLASH_ACR & ~0xFu) | FLASH_ACR_DCEN | FLASH_ACR_ICEN | FLASH_ACR_PRFTEN;
    while ((FLASH_ACR & 0xFu) != 0u) {
    }

    RCC_CFGR = (RCC_CFGR & ~3u) | 3u; /* SW = PLL */
    while (((RCC_CFGR >> 2) & 3u) != 3u) {
    }
}

static void uart_setup(void)
{
    RCC_AHB2ENR |= (1u << 6);   /* GPIOGEN */
    RCC_APB1ENR2 |= (1u << 0);  /* LPUART1EN */
    PWR_CR2 |= PWR_CR2_IOSV;
    RCC_CCIPR &= ~(3u << 10);   /* LPUART1 kernel clock = PCLK1 */
    (void)RCC_APB1ENR2;

    /* PG7, PG8: alternate function 8, very high speed, no pull. */
    GPIO_MODER(GPIOG_BASE) = (GPIO_MODER(GPIOG_BASE) & ~((3u << 14) | (3u << 16))) | (2u << 14) | (2u << 16);
    GPIO_OSPEEDR(GPIOG_BASE) |= (3u << 14) | (3u << 16);
    GPIO_PUPDR(GPIOG_BASE) &= ~((3u << 14) | (3u << 16));
    GPIO_AFRL(GPIOG_BASE) = (GPIO_AFRL(GPIOG_BASE) & ~(0xFu << 28)) | (8u << 28);
    GPIO_AFRH(GPIOG_BASE) = (GPIO_AFRH(GPIOG_BASE) & ~0xFu) | 8u;

    LPUART_CR1 = 0;
    /* LPUART: BRR = 256 * f_ck / baud (RM0432 51.4.7). */
    LPUART_BRR = (uint32_t)(((uint64_t)BENCH_SYSCLK_HZ * 256u + BENCH_UART_BAUD / 2u) / BENCH_UART_BAUD);
    LPUART_CR1 = (1u << 3) | (1u << 2) | (1u << 0); /* TE, RE, UE */
}

static void trigger_setup(void)
{
    RCC_AHB2ENR |= (1u << 2); /* GPIOCEN */
    (void)RCC_AHB2ENR;
    GPIO_BSRR(GPIOC_BASE) = 1u << (TRIGGER_PIN + 16u); /* low */
    GPIO_MODER(GPIOC_BASE) = (GPIO_MODER(GPIOC_BASE) & ~(3u << (2u * TRIGGER_PIN))) | (1u << (2u * TRIGGER_PIN));
    GPIO_OSPEEDR(GPIOC_BASE) |= 3u << (2u * TRIGGER_PIN);
}

static void systick_setup(void)
{
    SYST_RVR = 0x00FFFFFFu;
    SYST_CVR = 0;
    SYST_CSR = (1u << 2) | (1u << 1) | (1u << 0); /* processor clock, TICKINT, ENABLE */
}

void SysTick_Handler(void);
void SysTick_Handler(void)
{
    bench_counter_poll();
}

void bench_platform_init(void)
{
    clock_setup();
    uart_setup();
    trigger_setup();
    systick_setup();
}

void bench_platform_trigger(int high)
{
    GPIO_BSRR(GPIOC_BASE) = high ? (1u << TRIGGER_PIN) : (1u << (TRIGGER_PIN + 16u));
}

void bench_platform_write(const uint8_t *data, size_t len)
{
    size_t i;
    for (i = 0; i < len; i++) {
        while (!(LPUART_ISR & LPUART_ISR_TXE)) {
        }
        LPUART_TDR = data[i];
    }
    while (!(LPUART_ISR & LPUART_ISR_TC)) {
    }
}

int32_t bench_platform_temp_c10(void)
{
    return BENCH_TEMP_NONE; /* not implemented on this board */
}

uint32_t bench_platform_vdd_mv(uint32_t *sum, uint32_t *n, uint32_t *cal)
{
    /* Not implemented on this board yet (no energy runs here; the RM0432
     * register details are not in parts/): reported as 0, "not measured". */
    if (sum != NULL) {
        *sum = 0;
    }
    if (n != NULL) {
        *n = 0;
    }
    if (cal != NULL) {
        *cal = 0;
    }
    return 0;
}

const char *bench_platform_board(void)
{
    return "l4r5zi";
}

/* ---- bench_platform_idle (bench_platform.h; the decision of 2026-11-17) ----
 * WFI only: SysTick wakes the core, `ticks` = SysTick periods; Stop states are not measured on the L4R5 (the plan:
 * Stop 1 / stop1lp on the L552 only), so they are "not expressible on this board". The clocks (SYSCLK source, PLL
 * lock, HSI48, the UART divider) are compared before and after. */
#define RCC_CRRCR_IDLE REG(RCC_BASE + 0x98u)

uint32_t bench_platform_idle_hsi48_cycles(void)
{
    return 0u;
}

int bench_platform_idle(int state, uint32_t ticks)
{
    if (state != BENCH_IDLE_WFI) {
        return BENCH_IDLE_NOT_EXPRESSIBLE;
    }
    const uint32_t sws = RCC_CFGR & (3u << 2), pll = RCC_CR & (1u << 25), hsi48 = RCC_CRRCR_IDLE & (1u << 1);
    const uint32_t brr = LPUART_BRR;
    for (uint32_t i = 0; i < ticks; i++) {
        __asm volatile("wfi" ::: "memory");
    }
    if ((RCC_CFGR & (3u << 2)) != sws || (RCC_CR & (1u << 25)) != pll || (RCC_CRRCR_IDLE & (1u << 1)) != hsi48 ||
        LPUART_BRR != brr) {
        return BENCH_IDLE_CLOCK_CHANGED;
    }
    return BENCH_IDLE_OK;
}
