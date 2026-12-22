/*
 * startup.c - reset and boot block for the RP2350, both cores (BOARD=pico2: Cortex-M33; BOARD=pico2_rv: Hazard3
 * RISC-V). Compile-only so far (2026-11-05); nothing here has run on a board.
 *
 * The image lives in the external QSPI flash (XIP, 0x10000000), so it survives the power cycles of an energy run.
 * The boot ROM looks for an IMAGE_DEF block in the first 4 kB of flash (RP2350 Datasheet, boot ROM: "Image
 * definitions"; the layout of pico-sdk's crt0 embedded_start_block.inc.S): `embedded_block` below, placed by the
 * linker scripts right after the vectors.
 *
 * Two layouts (docs/pico2_bringup.md D3):
 *   pico2.ld (default, the measurement images): reset_handler runs from flash (section .boot), copies .text, .rodata
 *     and .data to SRAM, zeroes .bss and calls main in SRAM: cycle counts do not depend on the XIP cache.
 *   pico2_xip.ld (XIP=1, the labelled XIP run): code stays in flash and runs through the 16 kB XIP cache; only .data
 *     is copied.
 * The stack reserve goes in one SRAM region (the B1 policy; orchestrator/manifest.py SRAM_REGIONS["pico2"]): by default
 * the bottom of SRAM4-7 (STACK_REGION=sram4_7, measured fastest by campaign pico2_stack, 2026-11-05), or the bottom
 * of SRAM0-3 (STACK_REGION=sram0_3, and the XIP layout).
 */
#include <stdint.h>

#include "boot/picobin.h"

extern uint32_t _stext_lma, _stext, _etext, _sidata, _sdata, _edata, _sbss, _ebss, _estack;

int main(void);
void reset_handler(void);

/* Runs from flash before anything is in SRAM: no calls into SRAM-resident code. */
__attribute__((section(".boot"), noinline)) static void crt_init(void)
{
    uint32_t *src, *dst;
    for (src = &_stext_lma, dst = &_stext; dst < &_etext;) { /* empty in the XIP layout (_stext == _etext) */
        *dst++ = *src++;
    }
    for (src = &_sidata, dst = &_sdata; dst < &_edata;) {
        *dst++ = *src++;
    }
    for (dst = &_sbss; dst < &_ebss;) {
        *dst++ = 0u;
    }
}

#if defined(__arm__)
/* ---- Cortex-M33 ---------------------------------------------------------------------------------------------- */
#define SCB_CPACR (*(volatile uint32_t *)0xE000ED88u)

void default_handler(void);
/* An image that reports faults (V1: v1_suite.c, the project on, 2026-11-20) defines bench_platform_fault; in
 * every other image it is absent and the handler only stops, as before. */
void bench_platform_fault(void) __attribute__((weak));

__attribute__((section(".boot"))) void default_handler(void)
{
    if (bench_platform_fault != 0) {
        bench_platform_fault();
    }
    for (;;) {
    }
}
void SysTick_Handler(void); /* platform.c */

/* Only the 16 core exception vectors: the harness enables no peripheral interrupt (as the L552's startup.c). */
typedef void (*vector_t)(void);
__attribute__((section(".vectors"), used)) const vector_t vectors[16] = {
    (vector_t)(uintptr_t)&_estack, reset_handler, default_handler, default_handler, default_handler,
    default_handler, default_handler, default_handler, 0, 0, 0, default_handler, default_handler, 0,
    default_handler, SysTick_Handler,
};

__attribute__((section(".boot"), noreturn)) void reset_handler(void)
{
    crt_init();
    SCB_CPACR |= 0xFu << 20; /* CP10 / CP11: the build uses the FPU (-mfloat-abi=softfp +fp) */
    __asm__ volatile("dsb\n\tisb" ::: "memory");
    main();
    for (;;) {
    }
}
#define IMAGE_CPU ARM
#elif defined(__riscv)
/* ---- Hazard3 ------------------------------------------------------------------------------------------------- */
void crt_c(void);
__attribute__((section(".boot"), noreturn)) void crt_c(void)
{
    crt_init();
    main();
    for (;;) {
    }
}
/* gp and sp, a trap that parks the core, mcycle counting on (mcountinhibit = 0: bench.c reads mcycle), then C. */
__asm__(".section .boot, \"ax\"\n"
        ".global reset_handler\n"
        "reset_handler:\n"
        "  .option push\n  .option norelax\n  la gp, __global_pointer$\n  .option pop\n"
        "  la sp, _estack\n"
        "  la t0, 1f\n  csrw mtvec, t0\n"
        "  csrw mcountinhibit, zero\n"
        "  j crt_c\n"
        "  .p2align 2\n"
        "1: j 1b\n");
#define IMAGE_CPU RISCV
#else
#error "startup.c: Cortex-M33 or Hazard3 only"
#endif

/* The IMAGE_DEF block (pico-sdk embedded_start_block.inc.S): IMAGE_TYPE (EXE, Secure on Arm, the CPU, RP2350);
 * on Arm the VECTOR_TABLE item, on RISC-V the ENTRY_POINT item (entry and stack); LAST; a link to itself
 * (a single-block loop); the end marker. */
#define IMAGE_TYPE_ITEM_VALUE_ARM                                                                                       \
    (PICOBIN_IMAGE_TYPE_IMAGE_TYPE_AS_BITS(EXE) | PICOBIN_IMAGE_TYPE_EXE_SECURITY_AS_BITS(S) |                          \
     PICOBIN_IMAGE_TYPE_EXE_CPU_AS_BITS(ARM) | PICOBIN_IMAGE_TYPE_EXE_CHIP_AS_BITS(RP2350))
#define IMAGE_TYPE_ITEM_VALUE_RISCV                                                                                     \
    (PICOBIN_IMAGE_TYPE_IMAGE_TYPE_AS_BITS(EXE) | PICOBIN_IMAGE_TYPE_EXE_CPU_AS_BITS(RISCV) |                           \
     PICOBIN_IMAGE_TYPE_EXE_CHIP_AS_BITS(RP2350))
#define ITEM(type, words, hword) ((uint32_t)(type) | ((uint32_t)(words) << 8) | ((uint32_t)(hword) << 16))

__attribute__((section(".embedded_block"), used, aligned(4))) const uint32_t embedded_block[] = {
    PICOBIN_BLOCK_MARKER_START,
#if defined(__arm__)
    ITEM(PICOBIN_BLOCK_ITEM_1BS_IMAGE_TYPE, 1, IMAGE_TYPE_ITEM_VALUE_ARM),
    ITEM(PICOBIN_BLOCK_ITEM_1BS_VECTOR_TABLE, 2, 0),
    (uint32_t)(uintptr_t)vectors,
    /* LAST: the items' size in words (IMAGE_TYPE 1 + VECTOR_TABLE 2) */
    (uint32_t)PICOBIN_BLOCK_ITEM_2BS_LAST | (3u << 8),
#else
    ITEM(PICOBIN_BLOCK_ITEM_1BS_IMAGE_TYPE, 1, IMAGE_TYPE_ITEM_VALUE_RISCV),
    ITEM(PICOBIN_BLOCK_ITEM_1BS_ENTRY_POINT, 3, 0),
    (uint32_t)(uintptr_t)reset_handler,
    (uint32_t)(uintptr_t)&_estack,
    /* LAST: the items' size in words (IMAGE_TYPE 1 + ENTRY_POINT 3) */
    (uint32_t)PICOBIN_BLOCK_ITEM_2BS_LAST | (4u << 8),
#endif
    0u, /* the next block, relative: 0 = this one (a loop of one) */
    PICOBIN_BLOCK_MARKER_END,
};
