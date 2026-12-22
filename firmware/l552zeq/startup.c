/*
 * startup.c - vector table and reset handler for the STM32L552 (Cortex-M33F).
 *
 * TrustZone is disabled (TZEN = 0 in the option bytes), so the core runs
 * non-secure only and the Armv8-M SecureFault vector (slot 7) stays empty.
 *
 * Only the 16 core exception vectors are populated: the harness enables no
 * peripheral interrupt, so no IRQ vector is ever taken. The reset handler
 * copies .data, zeroes .bss, enables the FPU (the build uses
 * -mfloat-abi=hard) and calls main().
 */
#include <stdint.h>

extern uint32_t _sidata, _sdata, _edata, _sbss, _ebss, _estack;

int main(void);
void reset_handler(void);
/* An image that reports faults (V1: v1_suite.c, the project on, 2026-11-20) defines bench_platform_fault; in
 * every other image it is absent and the handler only stops, as before. */
void bench_platform_fault(void) __attribute__((weak));

void default_handler(void);
void SysTick_Handler(void); /* platform.c */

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
    if (bench_platform_fault != 0) {
        bench_platform_fault();
    }
    for (;;) {
    }
}

typedef void (*vector_t)(void);

__attribute__((section(".vectors"), used)) static const vector_t vector_table[16] = {
    (vector_t)(uintptr_t)&_estack, /* initial stack pointer */
    reset_handler,
    default_handler, /* NMI */
    default_handler, /* HardFault */
    default_handler, /* MemManage */
    default_handler, /* BusFault */
    default_handler, /* UsageFault */
    0, 0, 0, 0,
    default_handler, /* SVCall */
    default_handler, /* DebugMonitor */
    0,
    default_handler, /* PendSV */
    SysTick_Handler,
};
