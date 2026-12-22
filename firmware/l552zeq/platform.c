/*
 * platform.c - bench_platform.h for the NUCLEO-L552ZE-Q (STM32L552ZET6Q).
 *
 * Non-secure only: TrustZone is disabled in the option bytes (TZEN = 0), so
 * all peripherals are used at their non-secure addresses (RM0438).
 *
 * Clock, chosen at build time (Makefile CLOCK=, default ref):
 *   ref      HSI16 -> PLL (M = 1, N = 10, R = /8) = 20 MHz, voltage range 1,
 *            flash 0 wait states. The same SYSCLK and wait states as the
 *            L4R5ZI's (pqm4's CLOCK_BENCHMARK), so cycle counts compare
 *            across the two boards.
 *   nominal  HSI16 -> PLL (M = 4, N = 55, R = /2) = 110 MHz, the L552's
 *            maximum: voltage range 0, flash 5 wait states (RM0438 Table 30).
 *   hsi16    HSI16 straight to SYSCLK = 16 MHz, PLL off; otherwise as ref
 *            (range 1, 0 wait states). For the idle-floor measurement: the
 *            difference to ref is 4 MHz of core plus the PLL.
 * All: AHB, APB1, APB2 undivided; ICACHE on (2-way, the reset default).
 * The L5 has no flash prefetch or data cache; the ICACHE serves all C-bus
 * reads from flash, code and constants alike.
 *
 * Data link, chosen at build time (Makefile UART=, default vcp); 8N1,
 * BENCH_UART_BAUD (115200) either way:
 *   vcp   LPUART1 on PG7 (TX) / PG8 (RX), AF8, which UM2581 wires to the
 *         ST-LINK virtual COM port. PG7/PG8 are on VDDIO2, so PWR_CR2.IOSV
 *         is set.
 *   ftdi  USART2 on PD5 (TX, Zio CN9 pin 6) / PD6 (RX, CN9 pin 4), AF7
 *         (UM2581 Table 19), to the FTDI Friend (docs/wiring_l552zeq.md).
 *
 * Trigger: PF15, Zio D2 on CN10 pin 12 (UM2581 Table 20), to the PPK2
 * logic port. High during each measured operation. Not PC7: on this board
 * PC7 reaches only the ST morpho footprint (CN12 pin 19, not populated) and
 * drives LD1's transistor, an extra load on the measured supply.
 *
 * SysTick: processor clock, reload 2^24 - 1 (0.84 s at 20 MHz, 0.15 s at
 * 110 MHz), handler calls bench_counter_poll() so the 64-bit extension of
 * DWT->CYCCNT never misses a wrap.
 *
 * Supply: bench_platform_vdd_mv() measures VDDA once from VREFINT (ADC1
 * channel 0): VDDA = 3000 mV * VREFINT_CAL / reading, VREFINT_CAL being
 * the factory reading at VDDA = 3.0 V (+/- 10 mV), 30 C, at 0x0BFA05AA
 * (DS12737 Table 15). ADC clock HCLK/4 (<= 27.5 MHz, limit 80 MHz),
 * sampling time 640.5 ADC cycles (>= 23 us, DS12737 Table 32 asks >= 4 us),
 * 64 conversions averaged after the buffer's 12 us start time; then the
 * ADC, its regulator and VREFINT are switched off again. VDDA is VDD on the
 * NUCLEO (UM2581). Uncertainty: the calibration's +/- 10 mV (0.33 %) plus
 * VREFINT's drift from 30 C and its voltage coefficient (Table 32), about
 * 0.5 % in all.
 *
 * Registers are addressed directly; no CMSIS or HAL.
 */
#include "bench.h"
#include "bench_platform.h"

/* BENCH_UART_BAUD: bench_platform.h (one default; options.tsv BAUD) */

/* Set by the Makefile (board_config.h): CLOCK=nominal defines it. */
#if defined(BENCH_CLOCK_NOMINAL)
#define BENCH_SYSCLK_HZ 110000000u
#elif defined(BENCH_CLOCK_HSI16)
#define BENCH_SYSCLK_HZ 16000000u
#else
#define BENCH_SYSCLK_HZ 20000000u
#endif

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
#define RCC_CCIPR1 REG(RCC_BASE + 0x88u)

#define RCC_CR_HSION (1u << 8)
#define RCC_CR_HSIRDY (1u << 10)
#define RCC_CR_PLLON (1u << 24)
#define RCC_CR_PLLRDY (1u << 25)

/* PWR */
#define PWR_BASE 0x40007000u
#define PWR_CR1 REG(PWR_BASE + 0x00u)
#define PWR_CR2 REG(PWR_BASE + 0x04u)
#define PWR_SR2 REG(PWR_BASE + 0x14u)
#define PWR_CR2_IOSV (1u << 9) /* VDDIO2 valid: required for port G */
#define PWR_SR2_VOSF (1u << 10)

/* FLASH, ICACHE */
#define FLASH_ACR REG(0x40022000u)
#define ICACHE_CR REG(0x40030400u)
#define ICACHE_CR_EN (1u << 0)

/* GPIO */
#define GPIOD_BASE 0x42020C00u
#define GPIOF_BASE 0x42021400u
#define GPIOG_BASE 0x42021800u
#define GPIO_MODER(b) REG((b) + 0x00u)
#define GPIO_OSPEEDR(b) REG((b) + 0x08u)
#define GPIO_PUPDR(b) REG((b) + 0x0Cu)
#define GPIO_BSRR(b) REG((b) + 0x18u)
#define GPIO_AFRL(b) REG((b) + 0x20u)
#define GPIO_AFRH(b) REG((b) + 0x24u)

/* LPUART1 (vcp) or USART2 (ftdi): same register offsets (RM0438). */
#if defined(BENCH_UART_FTDI)
#define UART_BASE 0x40004400u /* USART2 */
#else
#define UART_BASE 0x40008000u /* LPUART1 */
#endif
#define UART_CR1 REG(UART_BASE + 0x00u)
#define UART_BRR REG(UART_BASE + 0x0Cu)
#define UART_ISR REG(UART_BASE + 0x1Cu)
#define UART_TDR REG(UART_BASE + 0x28u)
#define UART_ISR_TC (1u << 6)
#define UART_ISR_TXE (1u << 7)
#if defined(BENCH_RNG_ACK) && BENCH_RNG_ACK
/* The receive side, for R1's acknowledged transport only (RM0438, USART/LPUART registers): FIFO mode (CR1.FIFOEN,
 * written while UE is 0) gives an 8-entry RX FIFO, so a late "A<seq>\n" that arrives while the image writes a resend
 * is not overrun in a single RDR; with FIFOEN, ISR bit 5 is RXFNE and bit 7 TXFNF (the transmit loop is unchanged). */
#define UART_ICR REG(UART_BASE + 0x20u)
#define UART_RDR REG(UART_BASE + 0x24u)
#define UART_CR1_FIFOEN (1u << 29)
#define UART_ISR_RXFNE (1u << 5)
#define UART_ISR_ERR 0xFu /* PE, FE, NE, ORE (bits 0-3); ICR clears them at the same positions */
#define UART_CR1_EXTRA UART_CR1_FIFOEN
#else
#define UART_CR1_EXTRA 0u
#endif

/* SysTick */
#define SYST_CSR REG(0xE000E010u)
#define SYST_RVR REG(0xE000E014u)
#define SYST_CVR REG(0xE000E018u)

#define TRIGGER_PIN 15u /* PF15 */

/* PWR_CR1.VOS: 0 = range 0, 1 = range 1, 2 = range 2 (the L5 reset value). */
static void set_voltage_range(uint32_t vos)
{
    PWR_CR1 = (PWR_CR1 & ~(3u << 9)) | (vos << 9);
    while (PWR_SR2 & PWR_SR2_VOSF) {
    }
}

static void clock_setup(void)
{
    RCC_APB1ENR1 |= (1u << 28); /* PWREN */
    RCC_APB2ENR |= (1u << 0);   /* SYSCFGEN */
    (void)RCC_APB2ENR;

    /* Range 1 first (the L5 boots in range 2, max 26 MHz), then range 0
     * for the nominal clock. */
    set_voltage_range(1u);
#if defined(BENCH_CLOCK_NOMINAL)
    set_voltage_range(0u);
#endif

    RCC_CR |= RCC_CR_HSION;
    while (!(RCC_CR & RCC_CR_HSIRDY)) {
    }

    RCC_CR &= ~RCC_CR_PLLON;
    while (RCC_CR & RCC_CR_PLLRDY) {
    }
#if defined(BENCH_CLOCK_HSI16)
    /* No PLL: SYSCLK = HSI16, 0 wait states, AHB/APB /1. */
    FLASH_ACR = (FLASH_ACR & ~0xFu) | 0u;
    while ((FLASH_ACR & 0xFu) != 0u) {
    }
    ICACHE_CR |= ICACHE_CR_EN;
    RCC_CFGR &= ~((0xFu << 4) | (7u << 8) | (7u << 11));
    RCC_CFGR = (RCC_CFGR & ~3u) | 1u; /* SW = HSI16 */
    while (((RCC_CFGR >> 2) & 3u) != 1u) {
    }
    return;
#endif
#if defined(BENCH_CLOCK_NOMINAL)
    /* HSI16 / 4 = 4 MHz in, x55 = VCO 220 MHz, R = /2: PLLCLK 110 MHz. */
    RCC_PLLCFGR = (2u << 0)     /* PLLSRC: HSI16 */
                  | (3u << 4)   /* PLLM - 1 */
                  | (55u << 8)  /* PLLN */
                  | (1u << 24)  /* PLLREN */
                  | (0u << 25); /* PLLR: /2 */
#else
    /* HSI16 / 1 = 16 MHz in, x10 = VCO 160 MHz, R = /8: PLLCLK 20 MHz.
     * The L4R5ZI's settings (firmware/l4r5zi/platform.c). */
    RCC_PLLCFGR = (2u << 0)     /* PLLSRC: HSI16 */
                  | (0u << 4)   /* PLLM - 1 */
                  | (10u << 8)  /* PLLN */
                  | (1u << 24)  /* PLLREN */
                  | (3u << 25); /* PLLR: /8 */
#endif
    RCC_CR |= RCC_CR_PLLON;
    while (!(RCC_CR & RCC_CR_PLLRDY)) {
    }

#if defined(BENCH_CLOCK_NOMINAL)
#define FLASH_LATENCY 5u /* range 0, 100-110 MHz */
#else
#define FLASH_LATENCY 0u /* range 1, up to 20 MHz */
#endif
    FLASH_ACR = (FLASH_ACR & ~0xFu) | FLASH_LATENCY;
    while ((FLASH_ACR & 0xFu) != FLASH_LATENCY) {
    }
    ICACHE_CR |= ICACHE_CR_EN;

#if defined(BENCH_CLOCK_NOMINAL)
    /* Above 80 MHz, switch with AHB at /2 and wait >= 1 us before going to
     * /1 (RM0438 "Clock configuration"). */
    RCC_CFGR = (RCC_CFGR & ~((0xFu << 4) | (7u << 8) | (7u << 11))) | (8u << 4);
#else
    RCC_CFGR &= ~((0xFu << 4) | (7u << 8) | (7u << 11)); /* AHB, APB1, APB2 /1 */
#endif
    RCC_CFGR = (RCC_CFGR & ~3u) | 3u; /* SW = PLL */
    while (((RCC_CFGR >> 2) & 3u) != 3u) {
    }
#if defined(BENCH_CLOCK_NOMINAL)
    {
        volatile uint32_t i;
        for (i = 0; i < 200u; i++) { /* > 1 us at 55 MHz */
        }
    }
    RCC_CFGR &= ~(0xFu << 4);
#endif
}

#if defined(BENCH_UART_FTDI)
static void uart_setup(void)
{
    RCC_AHB2ENR |= (1u << 3);   /* GPIODEN */
    RCC_APB1ENR1 |= (1u << 17); /* USART2EN */
    RCC_CCIPR1 &= ~(3u << 2);   /* USART2 kernel clock = PCLK1 */
    (void)RCC_APB1ENR1;

    /* PD5, PD6: alternate function 7, very high speed, no pull. */
    GPIO_MODER(GPIOD_BASE) = (GPIO_MODER(GPIOD_BASE) & ~((3u << 10) | (3u << 12))) | (2u << 10) | (2u << 12);
    GPIO_OSPEEDR(GPIOD_BASE) |= (3u << 10) | (3u << 12);
    GPIO_PUPDR(GPIOD_BASE) &= ~((3u << 10) | (3u << 12));
    GPIO_AFRL(GPIOD_BASE) = (GPIO_AFRL(GPIOD_BASE) & ~((0xFu << 20) | (0xFu << 24))) | (7u << 20) | (7u << 24);

    UART_CR1 = 0;
    /* USART, oversampling by 16: BRR = f_ck / baud (RM0438 "USART baud rate
     * generation"); PRESC keeps its reset value (/1). */
    UART_BRR = (BENCH_SYSCLK_HZ + BENCH_UART_BAUD / 2u) / BENCH_UART_BAUD;
#if defined(BENCH_RNG_ACK) && BENCH_RNG_ACK
    UART_CR1 = UART_CR1_FIFOEN; /* FIFOEN before UE (RM0438: writable only while the UART is disabled) */
#endif
    UART_CR1 = UART_CR1_EXTRA | (1u << 3) | (1u << 2) | (1u << 0); /* TE, RE, UE */
}
#else
static void uart_setup(void)
{
    RCC_AHB2ENR |= (1u << 6);  /* GPIOGEN */
    RCC_APB1ENR2 |= (1u << 0); /* LPUART1EN */
    PWR_CR2 |= PWR_CR2_IOSV;
    RCC_CCIPR1 &= ~(3u << 10); /* LPUART1 kernel clock = PCLK1 */
    (void)RCC_APB1ENR2;

    /* PG7, PG8: alternate function 8, very high speed, no pull. */
    GPIO_MODER(GPIOG_BASE) = (GPIO_MODER(GPIOG_BASE) & ~((3u << 14) | (3u << 16))) | (2u << 14) | (2u << 16);
    GPIO_OSPEEDR(GPIOG_BASE) |= (3u << 14) | (3u << 16);
    GPIO_PUPDR(GPIOG_BASE) &= ~((3u << 14) | (3u << 16));
    GPIO_AFRL(GPIOG_BASE) = (GPIO_AFRL(GPIOG_BASE) & ~(0xFu << 28)) | (8u << 28);
    GPIO_AFRH(GPIOG_BASE) = (GPIO_AFRH(GPIOG_BASE) & ~0xFu) | 8u;

    UART_CR1 = 0;
    /* LPUART: BRR = 256 * f_ck / baud (RM0438 "LPUART baud rate"); PRESC
     * keeps its reset value (/1). */
    UART_BRR = (uint32_t)(((uint64_t)BENCH_SYSCLK_HZ * 256u + BENCH_UART_BAUD / 2u) / BENCH_UART_BAUD);
#if defined(BENCH_RNG_ACK) && BENCH_RNG_ACK
    UART_CR1 = UART_CR1_FIFOEN; /* FIFOEN before UE (RM0438: writable only while the UART is disabled) */
#endif
    UART_CR1 = UART_CR1_EXTRA | (1u << 3) | (1u << 2) | (1u << 0); /* TE, RE, UE */
}
#endif

static void trigger_setup(void)
{
    RCC_AHB2ENR |= (1u << 5); /* GPIOFEN */
    (void)RCC_AHB2ENR;
    GPIO_BSRR(GPIOF_BASE) = 1u << (TRIGGER_PIN + 16u); /* low */
    GPIO_MODER(GPIOF_BASE) = (GPIO_MODER(GPIOF_BASE) & ~(3u << (2u * TRIGGER_PIN))) | (1u << (2u * TRIGGER_PIN));
    GPIO_OSPEEDR(GPIOF_BASE) |= 3u << (2u * TRIGGER_PIN);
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
    GPIO_BSRR(GPIOF_BASE) = high ? (1u << TRIGGER_PIN) : (1u << (TRIGGER_PIN + 16u));
}

void bench_platform_write(const uint8_t *data, size_t len)
{
    size_t i;
    for (i = 0; i < len; i++) {
        while (!(UART_ISR & UART_ISR_TXE)) {
        }
        UART_TDR = data[i];
    }
    while (!(UART_ISR & UART_ISR_TC)) {
    }
}

/* ADC1 (non-secure) and its common registers */
#define ADC1_BASE 0x42028000u
#define ADC_ISR REG(ADC1_BASE + 0x00u)
#define ADC_CR REG(ADC1_BASE + 0x08u)
#define ADC_SMPR1 REG(ADC1_BASE + 0x14u)
#define ADC_SQR1 REG(ADC1_BASE + 0x30u)
#define ADC_DR REG(ADC1_BASE + 0x40u)
#define ADC_CCR REG(ADC1_BASE + 0x308u)
#define ADC_ISR_ADRDY (1u << 0)
#define ADC_ISR_EOC (1u << 2)
#define ADC_CR_ADEN (1u << 0)
#define ADC_CR_ADDIS (1u << 1)
#define ADC_CR_ADSTART (1u << 2)
#define ADC_CR_ADVREGEN (1u << 28)
#define ADC_CR_DEEPPWD (1u << 29)
#define ADC_CR_ADCAL (1u << 31)
#define ADC_CCR_CKMODE_HCLK4 (3u << 16)
#define ADC_CCR_VREFEN (1u << 22)
#define RCC_AHB2ENR_ADCEN (1u << 13)
#define VREFINT_CAL_ADDR 0x0BFA05AAu
#define VDD_SAMPLES 64u
#define ADC_SMPR2 REG(ADC1_BASE + 0x18u)
#define ADC_CCR_CH17SEL (1u << 23)     /* the temperature sensor (VTS) on ADC1 channel 17, RM0438 21.7 */
#define TS_CAL1_ADDR 0x0BFA05A8u       /* VTS reading at 30 C, VDDA 3.0 V (DS12737 Table 14) */
#define TS_CAL2_ADDR 0x0BFA05CAu       /* VTS reading at 130 C */

static void delay_us(uint32_t us)
{
    uint64_t t0 = bench_counter_now();
    while (bench_counter_now() - t0 < (uint64_t)us * (BENCH_SYSCLK_HZ / 1000000u)) {
    }
}

uint32_t bench_platform_vdd_mv(uint32_t *sum_out, uint32_t *n_out, uint32_t *cal_out)
{
    uint32_t cal = *(volatile const uint16_t *)VREFINT_CAL_ADDR;
    uint32_t sum = 0, i;

    RCC_AHB2ENR |= RCC_AHB2ENR_ADCEN;
    (void)RCC_AHB2ENR;
    ADC_CCR = (ADC_CCR & ~(3u << 16)) | ADC_CCR_CKMODE_HCLK4 | ADC_CCR_VREFEN;
    ADC_CR &= ~ADC_CR_DEEPPWD;
    ADC_CR |= ADC_CR_ADVREGEN;
    delay_us(25); /* regulator start-up */
    ADC_CR |= ADC_CR_ADCAL; /* single-ended calibration */
    while (ADC_CR & ADC_CR_ADCAL) {
    }
    delay_us(1);
    ADC_ISR = ADC_ISR_ADRDY;
    ADC_CR |= ADC_CR_ADEN;
    while (!(ADC_ISR & ADC_ISR_ADRDY)) {
    }
    ADC_SMPR1 = 7u; /* channel 0: 640.5 cycles */
    ADC_SQR1 = 0u;  /* one conversion, channel 0 (VREFINT) */
    delay_us(20);   /* VREFINT buffer start time (<= 12 us) */
    for (i = 0; i < VDD_SAMPLES; i++) {
        ADC_CR |= ADC_CR_ADSTART;
        while (!(ADC_ISR & ADC_ISR_EOC)) {
        }
        sum += ADC_DR & 0xFFFu; /* reading DR clears EOC */
    }
    ADC_CR |= ADC_CR_ADDIS;
    while (ADC_CR & ADC_CR_ADEN) {
    }
    ADC_CCR &= ~ADC_CCR_VREFEN;
    ADC_CR &= ~ADC_CR_ADVREGEN;
    ADC_CR |= ADC_CR_DEEPPWD;
    RCC_AHB2ENR &= ~RCC_AHB2ENR_ADCEN;

    if (sum_out != NULL) {
        *sum_out = sum;
    }
    if (n_out != NULL) {
        *n_out = VDD_SAMPLES;
    }
    if (cal_out != NULL) {
        *cal_out = cal;
    }
    if (sum == 0u) {
        return 0u;
    }
    return (uint32_t)((3000ull * cal * VDD_SAMPLES + sum / 2u) / sum);
}

/* Die temperature: VREFINT (channel 0) for VDDA, then VTS (channel 17), 64 conversions each at 640.5 ADC cycles
 * (>= 23 us; DS12737 asks >= 5 us for the sensor), the sensor and the reference woken together with the ADC
 * (RM0438 21.4.32). T = 30 + 100 (TS x VDDA / 3000 - TS_CAL1) / (TS_CAL2 - TS_CAL1), in tenths of a degree. The ADC,
 * its regulator, the sensor and VREFINT are switched off again. */
int32_t bench_platform_temp_c10(void)
{
    uint32_t vcal = *(volatile const uint16_t *)VREFINT_CAL_ADDR;
    int32_t c1 = *(volatile const uint16_t *)TS_CAL1_ADDR, c2 = *(volatile const uint16_t *)TS_CAL2_ADDR;
    uint32_t sum_ref = 0, sum_ts = 0, i;
    int64_t ts_3v;

    RCC_AHB2ENR |= RCC_AHB2ENR_ADCEN;
    (void)RCC_AHB2ENR;
    ADC_CCR = (ADC_CCR & ~(3u << 16)) | ADC_CCR_CKMODE_HCLK4 | ADC_CCR_VREFEN | ADC_CCR_CH17SEL;
    ADC_CR &= ~ADC_CR_DEEPPWD;
    ADC_CR |= ADC_CR_ADVREGEN;
    delay_us(25);
    ADC_CR |= ADC_CR_ADCAL;
    while (ADC_CR & ADC_CR_ADCAL) {
    }
    delay_us(1);
    ADC_ISR = ADC_ISR_ADRDY;
    ADC_CR |= ADC_CR_ADEN;
    while (!(ADC_ISR & ADC_ISR_ADRDY)) {
    }
    ADC_SMPR1 = 7u;                                  /* channel 0: 640.5 cycles */
    ADC_SMPR2 = (ADC_SMPR2 & ~(7u << 21)) | (7u << 21); /* channel 17: 640.5 cycles */
    delay_us(120);                                   /* sensor and buffer start-up */
    for (i = 0; i < 2u * VDD_SAMPLES; i++) {
        ADC_SQR1 = (i < VDD_SAMPLES ? 0u : 17u) << 6; /* one conversion: channel 0, then 17 */
        ADC_CR |= ADC_CR_ADSTART;
        while (!(ADC_ISR & ADC_ISR_EOC)) {
        }
        if (i < VDD_SAMPLES) {
            sum_ref += ADC_DR & 0xFFFu;
        } else {
            sum_ts += ADC_DR & 0xFFFu;
        }
    }
    ADC_CR |= ADC_CR_ADDIS;
    while (ADC_CR & ADC_CR_ADEN) {
    }
    ADC_CCR &= ~(ADC_CCR_VREFEN | ADC_CCR_CH17SEL);
    ADC_CR &= ~ADC_CR_ADVREGEN;
    ADC_CR |= ADC_CR_DEEPPWD;
    RCC_AHB2ENR &= ~RCC_AHB2ENR_ADCEN;
    if (sum_ref == 0u || c2 <= c1) {
        return BENCH_TEMP_NONE;
    }
    /* TS at VDDA = 3.0 V: TS x VDDA / 3000, with VDDA = 3000 x VREFINT_CAL / ref: TS x VREFINT_CAL / ref */
    ts_3v = ((int64_t)sum_ts * vcal * 1000) / sum_ref; /* x1000, both sums over the same count */
    return (int32_t)(300 + (1000 * (ts_3v - (int64_t)c1 * 1000)) / ((int64_t)(c2 - c1) * 1000));
}

#if defined(BENCH_RNG_ACK) && BENCH_RNG_ACK
/* The data link's receive side (R1's acknowledged transport): the RX FIFO, read without waiting; a parity, framing,
 * noise or overrun flag is cleared so reception goes on (a lost acknowledgement costs a resend, never a hang). */
size_t bench_platform_read(uint8_t *buf, size_t cap)
{
    size_t n = 0;
    while (n < cap && (UART_ISR & UART_ISR_RXFNE)) {
        buf[n++] = (uint8_t)UART_RDR;
    }
    if (UART_ISR & UART_ISR_ERR) {
        UART_ICR = UART_ISR_ERR;
    }
    return n;
}
#endif

const char *bench_platform_board(void)
{
    return "l552zeq";
}

/* ---- bench_platform_idle (R1's start-up-after-idle rows; bench_platform.h; the decision of 2026-11-17) ----
 * WFI: Sleep; SysTick (above, reload 2^24 - 1) wakes the core; `ticks` = SysTick periods.
 * Stop 1 / stop1lp: PWR_CR1.LPMS = 001 with SLEEPDEEP. The wake-up timer is LPTIM1 on the LSE crystal (32.768 kHz,
 * `ticks` = LSE periods, 1 to 65535), routed to the core as an *event* (EXTI line 32, a direct line, RM0438 Table 112;
 * EXTI_EMR2 bit 0, 17.6.20) and waited for with WFE: the harness's vector table holds no peripheral IRQ, and none is
 * enabled. The same LSE / LPTIM1 / Stop 1 settings as the E2 client's IDLE=stop1 (firmware/e2_client/
 * port_l552_usart2.c), which is left as it is (the project, (c)). Wake on HSI16 (RCC_CFGR STOPWUCK); clock_setup() then
 * restores SYSCLK exactly as at boot; HSI48, stopped in Stop, is restarted and waited for before return (its cycles in
 * bench_platform_idle_hsi48_cycles). stop1 keeps HSI16 on in Stop (RCC_CR HSIKERON), stop1lp does not; the data link
 * (USART2 on PCLK1, or LPUART1 on PCLK1) does not use HSI16 here, so the two differ only in that oscillator's power. */
#define DWT_CYCCNT_REG REG(0xE0001004u)
#define SCB_SCR REG(0xE000ED10u)
#define SCB_SCR_SLEEPDEEP (1u << 2)
#define RCC_BDCR REG(RCC_BASE + 0x90u)
#define RCC_CRRCR REG(RCC_BASE + 0x98u)
#define RCC_CRRCR_HSI48ON (1u << 0)
#define RCC_CRRCR_HSI48RDY (1u << 1)
#define RCC_CR_HSIKERON (1u << 9)
#define RCC_CFGR_STOPWUCK (1u << 15)
#define EXTI_EMR2 REG(0x4002F400u + 0x94u)
#define LPTIM1_BASE 0x40007C00u
#define LP_ISR REG(LPTIM1_BASE + 0x00u)
#define LP_ICR REG(LPTIM1_BASE + 0x04u)
#define LP_IER REG(LPTIM1_BASE + 0x08u)
#define LP_CFGR REG(LPTIM1_BASE + 0x0Cu)
#define LP_CR REG(LPTIM1_BASE + 0x10u)
#define LP_ARR REG(LPTIM1_BASE + 0x18u)
#define LP_ARRM (1u << 1)
#define LP_ARROK (1u << 4)
#define IDLE_WAKE_BOUND 1000000u  /* WFE returns more than this many times without the timer: BENCH_IDLE_NO_WAKE */

static uint32_t hsi48_restart_cycles;
static int lse_ready;

uint32_t bench_platform_idle_hsi48_cycles(void)
{
    return hsi48_restart_cycles;
}

/* The LSE crystal and LPTIM1 on it, once (the LSE starts in up to ~2 s). */
static void lse_lptim_init(void)
{
    if (lse_ready) {
        return;
    }
    RCC_APB1ENR1 |= (1u << 28) | (1u << 31); /* PWREN, LPTIM1EN */
    (void)RCC_APB1ENR1;
    PWR_CR1 |= (1u << 8);                    /* DBP: RCC_BDCR writable */
    RCC_BDCR |= (1u << 0);                   /* LSEON */
    while (!(RCC_BDCR & (1u << 1))) {        /* LSERDY */
    }
    /* The LSE system clock for peripherals other than the RTC (RM0438 Rev 8 p. 334, 9.3.7 steps 2-3; RCC_BDCR on
     * p. 396: bit 7 LSESYSEN, bit 11 LSESYSRDY, set two LSE cycles after LSESYSEN). Without it LPTIM1 never
     * synchronises its ARR write (ARROK stays 0) and Stop is never entered. */

    RCC_BDCR |= (1u << 7);                   /* LSESYSEN */
    while (!(RCC_BDCR & (1u << 11))) {       /* LSESYSRDY */
    }
    RCC_CCIPR1 = (RCC_CCIPR1 & ~(3u << 18)) | (3u << 18); /* LPTIM1SEL = LSE */
    LP_CR = 0;
    LP_CFGR = 0;                             /* internal clock, prescaler /1 */
    LP_IER = LP_ARRM;                        /* the match drives EXTI line 32; written with the timer disabled */
    EXTI_EMR2 |= (1u << 0);                  /* EM32: line 32 as a wake-up event */
    lse_ready = 1;
}

typedef struct {
    uint32_t sws, pllrdy, hsi48rdy, brr;
} clocks_t;

static clocks_t clocks_now(void)
{
    clocks_t c = {RCC_CFGR & (3u << 2), RCC_CR & RCC_CR_PLLRDY, RCC_CRRCR & RCC_CRRCR_HSI48RDY, UART_BRR};
    return c;
}

int bench_platform_idle(int state, uint32_t ticks)
{
    const clocks_t before = clocks_now();
    hsi48_restart_cycles = 0u;
    if (state == BENCH_IDLE_WFI) {
        for (uint32_t i = 0; i < ticks; i++) {
            __asm volatile("wfi" ::: "memory");
        }
    } else if (state == BENCH_IDLE_STOP1 || state == BENCH_IDLE_STOP1LP) {
        if (ticks == 0u || ticks > 65535u) {
            return BENCH_IDLE_NO_WAKE;
        }
        lse_lptim_init();
        while (!(UART_ISR & UART_ISR_TC)) {  /* the data link idle before its clock stops */
        }
        LP_CR = 1u;                          /* ENABLE */
        LP_ARR = ticks - 1u;
        while (!(LP_ISR & LP_ARROK)) {
        }
        LP_ICR = LP_ARROK | LP_ARRM;
        if (state == BENCH_IDLE_STOP1) {
            RCC_CR |= RCC_CR_HSIKERON;
        } else {
            RCC_CR &= ~RCC_CR_HSIKERON;
        }
        RCC_CFGR |= RCC_CFGR_STOPWUCK;       /* wake on HSI16 */
        PWR_CR1 = (PWR_CR1 & ~7u) | 1u;      /* LPMS = 001: Stop 1 */
        SCB_SCR |= SCB_SCR_SLEEPDEEP;
        LP_CR = 1u | (1u << 1);              /* SNGSTRT: one period, then the match */
        __asm volatile("sev\n wfe" ::: "memory");  /* clear the event register */
        uint32_t n = 0;
        while (!(LP_ISR & LP_ARRM)) {
            __asm volatile("wfe" ::: "memory");
            if (++n > IDLE_WAKE_BOUND) {
                break;
            }
        }
        SCB_SCR &= ~SCB_SCR_SLEEPDEEP;
        LP_ICR = LP_ARRM;
        LP_CR = 0;
        clock_setup();                       /* SYSCLK as at boot (from HSI16 after the wake) */
        if (before.hsi48rdy) {               /* HSI48 stops in Stop: restarted here, not inside rng_startup */
            uint32_t t0 = DWT_CYCCNT_REG;
            RCC_CRRCR |= RCC_CRRCR_HSI48ON;
            while (!(RCC_CRRCR & RCC_CRRCR_HSI48RDY)) {
            }
            hsi48_restart_cycles = DWT_CYCCNT_REG - t0;
        }
        if (n > IDLE_WAKE_BOUND) {
            return BENCH_IDLE_NO_WAKE;
        }
    } else {
        return BENCH_IDLE_NOT_EXPRESSIBLE;
    }
    const clocks_t after = clocks_now();
    if (after.sws != before.sws || after.pllrdy != before.pllrdy || after.hsi48rdy != before.hsi48rdy ||
        after.brr != before.brr) {
        return BENCH_IDLE_CLOCK_CHANGED;
    }
    return BENCH_IDLE_OK;
}
