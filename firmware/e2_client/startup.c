/*
 * startup.c - vector table and reset handler of the E2 client on the L552.
 *
 * As firmware/l552zeq/startup.c (TZEN = 0: non-secure only; .data copy,
 * .bss zero, FPU on, main()), plus the one peripheral vector the client
 * needs: USART2 (IRQ 62, slot 16 + 62), whose handler fills the link's
 * receive ring (port_l552_usart2.c). The harness's own startup stays
 * untouched, so E1 images keep their layout.
 */
#include <stdint.h>

extern uint32_t _sidata, _sdata, _edata, _sbss, _ebss, _estack;

int main(void);
void reset_handler(void);
void default_handler(void);
void SysTick_Handler(void);   /* firmware/l552zeq/platform.c */
void USART2_IRQHandler(void); /* port_l552_usart2.c */
#if E2_IDLE_STOP1
void LPTIM1_IRQHandler(void); /* port_l552_usart2.c, IDLE=stop1 */
#endif

#define SCB_CPACR (*(volatile uint32_t *)0xE000ED88u)

void reset_handler(void)
{
    uint32_t *src = &_sidata;
    uint32_t *dst;

    for (dst = &_sdata; dst < &_edata;) {
        *dst++ = *src++;
    }
    for (dst = &_sbss; dst < &_ebss;) {
        *dst++ = 0;
    }
    SCB_CPACR |= (0xFu << 20); /* CP10, CP11: full access */
    __asm__ volatile("dsb\n\tisb" ::: "memory");

    (void)main();
    for (;;) {
        __asm__ volatile("wfi");
    }
}

/* Any unexpected exception parks here; a debugger shows which one through
 * the IPSR. */
void default_handler(void)
{
    for (;;) {
    }
}

typedef void (*vector_t)(void);

#if E2_IDLE_STOP1
#define N_VECTORS (16u + 68u) /* up to LPTIM1 (IRQ 67), IDLE=stop1 only: the other images keep their layout */
#else
#define N_VECTORS (16u + 63u)
#endif

__attribute__((section(".vectors"), used)) static const vector_t vector_table[N_VECTORS] = {
    [0] = (vector_t)(uintptr_t)&_estack, /* initial stack pointer */
    [1] = reset_handler,
    [2] = default_handler, /* NMI */
    [3] = default_handler, /* HardFault */
    [4] = default_handler, /* MemManage */
    [5] = default_handler, /* BusFault */
    [6] = default_handler, /* UsageFault */
    [11] = default_handler, /* SVCall */
    [12] = default_handler, /* DebugMonitor */
    [14] = default_handler, /* PendSV */
    [15] = SysTick_Handler,
    [16 + 62] = USART2_IRQHandler,
#if E2_IDLE_STOP1
    [16 + 67] = LPTIM1_IRQHandler,
#endif
};
