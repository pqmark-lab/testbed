/*
 * port_l552_usart2.c - link_port.h on the NUCLEO-L552ZE-Q's USART2 (FTDI).
 *
 * USART2 on PD5 (TX, Zio CN9 pin 6) / PD6 (RX, CN9 pin 4), AF7, 8N1 at
 * E2_BAUD, the same pins as the harness's UART=ftdi (docs/wiring_l552zeq.md).
 * Kernel clock PCLK1 = SYSCLK (110 MHz, CLOCK=nominal).
 *
 * Receive is interrupt driven: the USART2 IRQ (62) moves each byte into a
 * 16 KiB ring, so the server's flight keeps arriving while the CPU is in an
 * X25519, ML-KEM or certificate operation (a byte every 87 us at 115200
 * baud, 11 us at 921600; polling would overrun). The ring holds a whole
 * server flight (12 KB for ML-DSA-65): the first board runs, with 4 KiB,
 * lost 1.6-5.3 KB per handshake in cell (c) while the client computed
 * (LAB_NOTEBOOK 2026-10-20). A full ring or a hardware overrun (ORE) is counted in
 * link_port_overruns(), never hidden. Transmit polls TXE: the client sends
 * while it has nothing else to do.
 *
 * Registers as in firmware/l552zeq/platform.c (RM0438, non-secure aliases,
 * TZEN = 0); no CMSIS or HAL.
 */
#include <stdint.h>

#include "e2_client.h"
#include "link_port.h"

#ifndef E2_BAUD
#define E2_BAUD 115200u
#endif
#ifndef BENCH_BOARD_HZ
#error "BENCH_BOARD_HZ (board_config.h)"
#endif

#define REG(addr) (*(volatile uint32_t *)(addr))

#define RCC_BASE 0x40021000u
#define RCC_AHB2ENR REG(RCC_BASE + 0x4Cu)
#define RCC_APB1ENR1 REG(RCC_BASE + 0x58u)
#define RCC_CCIPR1 REG(RCC_BASE + 0x88u)

#define GPIOD_BASE 0x42020C00u
#define GPIO_MODER(b) REG((b) + 0x00u)
#define GPIO_OSPEEDR(b) REG((b) + 0x08u)
#define GPIO_PUPDR(b) REG((b) + 0x0Cu)
#define GPIO_AFRL(b) REG((b) + 0x20u)

#define USART2_BASE 0x40004400u
#define U_CR1 REG(USART2_BASE + 0x00u)
#define U_CR3 REG(USART2_BASE + 0x08u)
#define U_BRR REG(USART2_BASE + 0x0Cu)
#define U_ISR REG(USART2_BASE + 0x1Cu)
#define U_ICR REG(USART2_BASE + 0x20u)
#define U_RDR REG(USART2_BASE + 0x24u)
#define U_TDR REG(USART2_BASE + 0x28u)

#define ISR_PE (1u << 0)
#define ISR_FE (1u << 1)
#define ISR_NE (1u << 2)
#define ISR_ORE (1u << 3)
#define ISR_RXNE (1u << 5)
#define ISR_TC (1u << 6)
#define ISR_TXE (1u << 7)

#define CR1_UE (1u << 0)
#define CR1_RE (1u << 2)
#define CR1_TE (1u << 3)
#define CR1_RXNEIE (1u << 5)

/* NVIC: USART2 is IRQ 62 (RM0438 vector table). */
#define USART2_IRQN 62u
/* SysTick (the IDLE=wfi build's 1 ms tick). */
#define SYST_RVR REG(0xE000E014u)
#define SYST_CVR REG(0xE000E018u)
#ifndef E2_IDLE_WFI
#define E2_IDLE_WFI 0
#endif
#ifndef E2_IDLE_STOP1
#define E2_IDLE_STOP1 0
#endif
#ifndef E2_IDLE_STOP1LP
#define E2_IDLE_STOP1LP 0 /* with E2_IDLE_STOP1: HSIKERON off, start-bit wake, 50 ms tick (E3b variant, the decisions log) */
#endif
#define NVIC_ISER(n) REG(0xE000E100u + 4u * (n))

#define RING 16384u /* power of two */

static volatile uint8_t ring[RING];
static volatile uint32_t head; /* written by the IRQ */
static volatile uint32_t tail; /* written by link_port_getc */
static volatile uint32_t overruns;
#if E2_IDLE_STOP1LP
static volatile uint32_t last_rx_cyc; /* DWT_CYCCNT at the last USART2 receive interrupt */
#endif

void USART2_IRQHandler(void);
void USART2_IRQHandler(void)
{
    uint32_t isr = U_ISR;
    if (isr & (ISR_ORE | ISR_FE | ISR_NE | ISR_PE)) {
        if (isr & ISR_ORE) {
            overruns++;
        }
        U_ICR = isr & (ISR_ORE | ISR_FE | ISR_NE | ISR_PE);
    }
#if E2_IDLE_STOP1
#if E2_IDLE_STOP1LP
    last_rx_cyc = *(volatile uint32_t *)0xE0001004u; /* DWT_CYCCNT: the line was active now */
#endif
    while (U_ISR & ISR_RXNE) { /* RXFNE: the 8-byte FIFO filled while the core was stopped */
#else
    if (isr & ISR_RXNE) {
#endif
        uint8_t b = (uint8_t)U_RDR;
        uint32_t h = head;
        if (h - tail < RING) {
            ring[h & (RING - 1u)] = b;
            head = h + 1u;
        } else {
            overruns++;
        }
    }
}


#if E2_IDLE_STOP1
/* ---- IDLE=stop1 (E3b, stage 16b, 2026-11-02; design) -------------------------------------------------
 * The core enters Stop 1 (PWR_CR1.LPMS = 001, SLEEPDEEP) wherever the client waits for a byte. RM0438 Rev 8 and
 * DS12737 Rev 6:
 *   - USART2 runs from HSI16 with HSIKERON (RCC_CR bit 9: HSI16 kept on in Stop for the USARTs), UESM and the RX FIFO
 *     (FIFOEN; wake on RX FIFO not empty, EXTI line 27): the link keeps receiving at full speed while stopped, and
 *     the 8 bytes cover the wake (Table 83: 9.2 us, Stop 1 from flash, HSI16) and the PLL re-lock. Baud with HSI16,
 *     oversampling 8: 2 x 16 MHz / 35 = 914 286 Bd (-0.79 %), against 924 370 Bd from the 110 MHz PCLK1.
 *   - LPTIM1 runs from the LSE crystal (32.768 kHz, X2 on the NUCLEO, UM2581 6.9.1) and wakes the core every
 *     STOP1_TICKS (EXTI line 32): the link's timeouts and the session schedule are checked on each wake.
 *   - Wake clock: STOPWUCK = 1, HSI16; the PLL is switched back on (as at boot) and SYSCLK returns to it. VOS is kept
 *     (range 0). The re-lock is timed in DWT cycles at 16 MHz, wake to SWS = PLL.
 *   - Time: DWT does not count in Stop. Each sleep's length in LSE ticks (the wraps counted by the LPTIM interrupt
 *     plus the counter) moves DWT_CYCCNT forward by ticks x hz_lse / 32768, hz_lse being the core clock measured
 *     against the LSE at boot; the harness's 64-bit extension of the counter carries on as before.
 *   - Not while the console (LPUART1, PCLK1) is still sending: then plain WFI, so no line is cut. */
#define LSE_HZ 32768u
#if E2_IDLE_STOP1LP
/* stop1lp (the project, 2026-11-02 16:10Z): HSI16 is not kept on in Stop; a falling edge on RX makes USART2
 * request it (RM0438 44.5.21, "usart_ker_ck is OFF in low-power mode"), so the first byte after a sleep may be
 * damaged while it starts: the ground sends a one-byte wake preamble (SLIP END) before a frame that follows >= 20 ms
 * of silence, and the SLIP CRC counts what is lost. The tick is 50 ms. */
#define STOP1_TICKS 1638u /* 49.99 ms of LSE */
#define CAL_PERIODS 20u   /* 20 x 1638 ticks = 0.9998 s */
/* Stop only after this much receive silence; before it, WFI (HSI16 stays on, the UART keeps receiving). Entering Stop
 * between the bytes of a frame turned the UART's clock off and every next byte was sampled late: every frame from the
 * ground failed its CRC (e3b_lp first attempt and smoke, 2026-11-02). Longer than the ground's 20 ms preamble rule,
 * so a frame that finds the client in Stop is always preceded by the wake preamble. */
#define RX_QUIET_MS 25u
#else
#define STOP1_TICKS 164u /* 5.005 ms of LSE */
#define CAL_PERIODS 200u /* 200 x 164 ticks = 1.001 s of LSE for the boot calibration */
#endif

#define PWR_CR1 REG(0x40007000u)
#define RCC_CR REG(RCC_BASE + 0x00u)
#define RCC_CFGR REG(RCC_BASE + 0x08u)
#define RCC_BDCR REG(RCC_BASE + 0x90u)
#define SCB_SCR REG(0xE000ED10u)
#define DWT_CYCCNT REG(0xE0001004u)
#define CONSOLE_ISR REG(0x40008000u + 0x1Cu) /* LPUART1 */

#define LPTIM1_BASE 0x40007C00u
#define LP_ISR REG(LPTIM1_BASE + 0x00u)
#define LP_ICR REG(LPTIM1_BASE + 0x04u)
#define LP_IER REG(LPTIM1_BASE + 0x08u)
#define LP_CFGR REG(LPTIM1_BASE + 0x0Cu)
#define LP_CR REG(LPTIM1_BASE + 0x10u)
#define LP_ARR REG(LPTIM1_BASE + 0x18u)
#define LP_CNT REG(LPTIM1_BASE + 0x1Cu)
#define LP_ARRM (1u << 1)
#define LP_ARROK (1u << 4)
#define LPTIM1_IRQN 67u

static volatile uint32_t lp_wraps;
static uint32_t hz_lse; /* core cycles per LSE second, measured at boot */
static e2_stop1_stats_t st1;

void LPTIM1_IRQHandler(void);
void LPTIM1_IRQHandler(void)
{
    if (LP_ISR & LP_ARRM) {
        LP_ICR = LP_ARRM;
        lp_wraps++;
    }
}

/* LSE ticks since LPTIM1 started; call with interrupts masked. CNT is read until two reads agree (RM0438 37.4); a
 * wrap whose interrupt is still pending is counted here. */
static uint64_t lse_ticks(void)
{
    uint32_t c1, c2, w;
    do {
        c1 = LP_CNT;
        c2 = LP_CNT;
    } while (c1 != c2);
    w = lp_wraps;
    if ((LP_ISR & LP_ARRM) && c1 < STOP1_TICKS / 2u) {
        w++;
    }
    return (uint64_t)w * STOP1_TICKS + c1;
}

static void stop1_init(void)
{
    uint32_t t0, c0;
    RCC_APB1ENR1 |= (1u << 28) | (1u << 31); /* PWREN, LPTIM1EN */
    (void)RCC_APB1ENR1;
    PWR_CR1 |= (1u << 8);                    /* DBP: the backup domain (RCC_BDCR) writable */
    RCC_BDCR |= (1u << 0);                   /* LSEON */
    while (!(RCC_BDCR & (1u << 1))) {        /* LSERDY (crystal start-up, up to ~2 s) */
    }
    RCC_BDCR |= (1u << 7);                   /* LSESYSEN */
    while (!(RCC_BDCR & (1u << 11))) {       /* LSESYSRDY */
    }
    RCC_CCIPR1 = (RCC_CCIPR1 & ~(3u << 18)) | (3u << 18); /* LPTIM1SEL = LSE */
    LP_CR = 0;
    LP_CFGR = 0;          /* internal clock, prescaler /1 */
    LP_IER = LP_ARRM;     /* written with the timer disabled (RM0438 37.7.3) */
    LP_CR = 1u;           /* ENABLE */
    LP_ARR = STOP1_TICKS - 1u;
    while (!(LP_ISR & LP_ARROK)) {
    }
    LP_ICR = LP_ARROK;
    LP_CR = 1u | (1u << 2); /* CNTSTRT: continuous */
    /* The core clock against the LSE: DWT cycles over CAL_PERIODS autoreload matches, polled on the flag before the
     * LPTIM interrupt is enabled (2026-11-02: the first image measured with interrupts masked, so the wraps the ISR
     * counts never came and the loop never ended; found by halting the board). */
    while (!(LP_ISR & LP_ARRM)) {
    }
    LP_ICR = LP_ARRM;
    c0 = DWT_CYCCNT;
    for (t0 = 0; t0 < CAL_PERIODS; t0++) {
        while (!(LP_ISR & LP_ARRM)) {
        }
        LP_ICR = LP_ARRM;
    }
    hz_lse = (uint32_t)(((uint64_t)(DWT_CYCCNT - c0) * LSE_HZ) / (CAL_PERIODS * STOP1_TICKS));
    lp_wraps = 0;
    NVIC_ISER(LPTIM1_IRQN / 32u) = 1u << (LPTIM1_IRQN % 32u);
    PWR_CR1 = (PWR_CR1 & ~7u) | 1u; /* LPMS = 001: Stop 1 */
    RCC_CFGR |= (1u << 15);         /* STOPWUCK: wake on HSI16 */
}

uint32_t e2_stop1_tick_lse(void)
{
    return STOP1_TICKS;
}

uint32_t e2_stop1_hz_lse(void)
{
    return hz_lse;
}

void e2_stop1_take_stats(e2_stop1_stats_t *out)
{
    __asm volatile("cpsid i" ::: "memory");
    *out = st1;
    st1 = (e2_stop1_stats_t){0};
    __asm volatile("cpsie i" ::: "memory");
}

static void stop1_sleep(void)
{
    uint64_t t0, t1;
    uint32_t c0, cw, cs, relock, w0;
    if (!(CONSOLE_ISR & (1u << 6)) /* the console is still sending: Sleep, not Stop */
#if E2_IDLE_STOP1LP
        || (uint32_t)(DWT_CYCCNT - last_rx_cyc) < hz_lse / 1000u * RX_QUIET_MS /* the line was active recently */
#endif
    ) {
        __asm volatile("dsb\n\twfi" ::: "memory");
        st1.wfi++;
        return;
    }
    t0 = lse_ticks();
    w0 = lp_wraps;
    c0 = DWT_CYCCNT;
    SCB_SCR |= (1u << 2); /* SLEEPDEEP */
    __asm volatile("dsb\n\twfi" ::: "memory");
    cw = DWT_CYCCNT; /* the core runs again, on HSI16 */
    SCB_SCR &= ~(1u << 2);
    __asm volatile("cpsie i" ::: "memory"); /* drain the RX FIFO, count the LPTIM wrap, at 16 MHz */
    RCC_CR |= (1u << 24);                    /* PLLON (its configuration is kept) */
    while (!(RCC_CR & (1u << 25))) {         /* PLLRDY */
    }
    RCC_CFGR = (RCC_CFGR & ~3u) | 3u;        /* SW = PLL */
    while (((RCC_CFGR >> 2) & 3u) != 3u) {
    }
    cs = DWT_CYCCNT;
    __asm volatile("cpsid i" ::: "memory");
    t1 = lse_ticks();
    {   /* Only ever forward: when the WFI returned at once (an interrupt already pending) the ticks are 0 and the
         * sleep's cycles were counted by DWT itself; writing c0 back moved the counter backward, and a SysTick read
         * in between made the harness's 64-bit extension count a whole wrap (+39 s: e3b_main 19517c0b, run 0000
         * trial 1, its session ran 47 s instead of 60 s). */
        uint32_t want = (uint32_t)(((t1 - t0) * (uint64_t)hz_lse) / LSE_HZ);
        uint32_t now = DWT_CYCCNT;
        if (want > now - c0) {
            DWT_CYCCNT = c0 + want;
        }
    }
    relock = cs - cw;
    st1.stops++;
    if (lp_wraps != w0 && head == tail) {
        st1.timer_wakes++;
    }
    st1.relock_cycles_hsi += relock;
    if (relock > st1.relock_cycles_hsi_max) {
        st1.relock_cycles_hsi_max = relock;
    }
    st1.slept_ticks += (uint32_t)(t1 - t0);
}
#endif

int link_port_init(void)
{
    RCC_AHB2ENR |= (1u << 3);   /* GPIODEN */
    RCC_APB1ENR1 |= (1u << 17); /* USART2EN */
#if E2_IDLE_STOP1 && E2_IDLE_STOP1LP
    RCC_CR |= (1u << 8);             /* HSION; not HSIKERON: HSI16 off in Stop, requested by USART2 on a start bit */
    while (!(RCC_CR & (1u << 10))) { /* HSIRDY */
    }
    RCC_CCIPR1 = (RCC_CCIPR1 & ~(3u << 2)) | (2u << 2); /* USART2 kernel clock = HSI16 */
#elif E2_IDLE_STOP1
    RCC_CR |= (1u << 8) | (1u << 9); /* HSION, HSIKERON: HSI16 for USART2, kept on in Stop */
    while (!(RCC_CR & (1u << 10))) { /* HSIRDY */
    }
    RCC_CCIPR1 = (RCC_CCIPR1 & ~(3u << 2)) | (2u << 2); /* USART2 kernel clock = HSI16 */
#else
    RCC_CCIPR1 &= ~(3u << 2);   /* USART2 kernel clock = PCLK1 */
#endif
    (void)RCC_APB1ENR1;

    /* PD5, PD6: alternate function 7, very high speed; pull-up on RX so a
     * disconnected FTDI reads idle, not noise. */
    GPIO_MODER(GPIOD_BASE) = (GPIO_MODER(GPIOD_BASE) & ~((3u << 10) | (3u << 12))) | (2u << 10) | (2u << 12);
    GPIO_OSPEEDR(GPIOD_BASE) |= (3u << 10) | (3u << 12);
    GPIO_PUPDR(GPIOD_BASE) = (GPIO_PUPDR(GPIOD_BASE) & ~((3u << 10) | (3u << 12))) | (1u << 12);
    GPIO_AFRL(GPIOD_BASE) = (GPIO_AFRL(GPIOD_BASE) & ~((0xFu << 20) | (0xFu << 24))) | (7u << 20) | (7u << 24);

    U_CR1 = 0;
    U_CR3 = 0;
#if E2_IDLE_STOP1
    {   /* HSI16, oversampling by 8: USARTDIV = 2 f / baud, BRR = USARTDIV[15:4] | USARTDIV[3:0] >> 1 */
        uint32_t div = (2u * 16000000u + E2_BAUD / 2u) / E2_BAUD;
        U_BRR = (div & 0xFFF0u) | ((div & 0xFu) >> 1);
    }
#else
    U_BRR = (BENCH_BOARD_HZ + E2_BAUD / 2u) / E2_BAUD; /* oversampling by 16 */
#endif
    head = tail = 0;
    overruns = 0;
    U_ICR = ISR_ORE | ISR_FE | ISR_NE | ISR_PE;
#if E2_IDLE_STOP1
    U_CR1 = (1u << 29) | (1u << 15) | CR1_TE | CR1_RE | CR1_RXNEIE | (1u << 1) | CR1_UE; /* FIFOEN, OVER8, UESM */
#else
    U_CR1 = CR1_TE | CR1_RE | CR1_RXNEIE | CR1_UE;
#endif
    NVIC_ISER(USART2_IRQN / 32u) = 1u << (USART2_IRQN % 32u);
#if E2_IDLE_WFI
    /* WFI wakes on the USART2 interrupt or on SysTick; the platform's SysTick runs at its 2^24 reload (0.15 s at
     * 110 MHz), too coarse for the link's timeouts, so the idle build ticks every millisecond. The handler keeps
     * extending DWT->CYCCNT (bench_counter_poll), which the timebase reads. */
    SYST_RVR = BENCH_BOARD_HZ / 1000u - 1u;
    SYST_CVR = 0;
#endif
#if E2_IDLE_STOP1
    stop1_init();
#endif
    return 0;
}

/* IDLE=wfi: sleep until the next interrupt unless a byte is already in the ring. Interrupts are masked around the
 * check, so a byte that arrives after it still wakes WFI (a pending interrupt wakes the core even while masked) and
 * is handled once they are unmasked. IDLE=busy: return at once (the caller spins, as before 2026-11-01). */
void link_port_idle(void)
{
#if E2_IDLE_WFI
    __asm volatile("cpsid i" ::: "memory");
    if (tail == head) {
        __asm volatile("dsb\n\twfi" ::: "memory");
    }
    __asm volatile("cpsie i" ::: "memory");
#elif E2_IDLE_STOP1
    __asm volatile("cpsid i" ::: "memory");
    if (tail == head) {
        stop1_sleep();
    }
    __asm volatile("cpsie i" ::: "memory");
#endif
}

void link_port_write(const uint8_t *data, size_t len)
{
    size_t i;
    for (i = 0; i < len; i++) {
        while (!(U_ISR & ISR_TXE)) {
        }
        U_TDR = data[i];
    }
    while (!(U_ISR & ISR_TC)) {
    }
}

int link_port_getc(void)
{
    uint32_t t = tail;
    int b;
    if (t == head) {
        return -1;
    }
    b = ring[t & (RING - 1u)];
    tail = t + 1u;
    return b;
}

uint32_t link_port_ms(void)
{
    return e2_now_ms();
}

uint32_t link_port_overruns(void)
{
    return overruns;
}
