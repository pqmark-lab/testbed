/*
 * l552zeq.ld - NUCLEO-L552ZE-Q (STM32L552ZET6Q): 512 KiB flash, 256 KiB SRAM.
 *
 * TrustZone is disabled (TZEN = 0), so flash and SRAM are used through their
 * non-secure addresses. SRAM1 (192 KiB at 0x20000000) and SRAM2 (64 KiB at
 * 0x20030000) form one contiguous 256 KiB block.
 *
 * Stack placement (stage 15, 2026-10-29): data on the stack costs less in SRAM1
 * than in SRAM2 on this part (KeccakF1600: 16,086 against ~20,430 cycles per
 * permutation, campaign frodo_prof_sp), so where the stack falls changes the
 * measurement. Two layouts, chosen by the harness Makefile (STACK_REGION):
 *   sram1 (the policy default; --defsym _stack_low=1): the whole stack reserve at
 *         the bottom of SRAM1, [0x20000000, 0x20000000 + _min_stack), growing down
 *         towards 0x20000000; .data, .bss and newlib's heap above it. The reserve
 *         must fit in SRAM1 (192 KiB).
 *   top   (the layout of every run before the policy): the stack starts at the top
 *         of RAM, so its first 64 KiB are SRAM2 and deeper frames SRAM1.
 * The stack must hold BENCH_STACK_PAINT_BYTES plus call frames. The run manifest
 * records the region the reserve covers (orchestrator/manifest.py, stack_region).
 */
ENTRY(reset_handler)

MEMORY
{
    FLASH (rx)  : ORIGIN = 0x08000000, LENGTH = 512K
    RAM   (rwx) : ORIGIN = 0x20000000, LENGTH = 256K
}

/* Room reserved for the stack: the painted region plus 16 KiB of frames. */
/* 144 KiB by default; a build may give its own (harness Makefile, LIB=wolfcrypt: --defsym _min_stack_bytes). */
_min_stack = DEFINED(_min_stack_bytes) ? _min_stack_bytes : 144K;
_stack_at_bottom = DEFINED(_stack_low) ? 1 : 0;
_estack = _stack_at_bottom ? ORIGIN(RAM) + _min_stack : ORIGIN(RAM) + LENGTH(RAM);

SECTIONS
{
    .text : {
        KEEP(*(.vectors))
        *(.text*)
        *(.rodata*)
        . = ALIGN(4);
    } > FLASH

    .ARM.exidx : {
        *(.ARM.exidx*)
    } > FLASH

    /* sram1 layout: the stack reserve comes first in RAM; .data and .bss follow it. */
    .stack (NOLOAD) : {
        . = . + (_stack_at_bottom ? _min_stack : 0);
    } > RAM

    _sidata = LOADADDR(.data);
    .data : {
        . = ALIGN(4);
        _sdata = .;
        *(.data*)
        . = ALIGN(4);
        _edata = .;
    } > RAM AT > FLASH

    .bss (NOLOAD) : {
        . = ALIGN(4);
        _sbss = .;
        *(.bss*)
        *(COMMON)
        . = ALIGN(4);
        _ebss = .;
    } > RAM

    /* newlib's heap (sbrk) starts here and grows up, towards the stack.
     * Only PQClean's C fips202.c allocates (small Keccak contexts). */
    end = _ebss;
    /* The heap's ceiling (adapter_wolfcrypt.c's bounded _sbrk): the stack reserve in the top layout,
     * the end of RAM in the sram1 layout (the heap grows away from the stack). */
    _heap_limit = _stack_at_bottom ? ORIGIN(RAM) + LENGTH(RAM) : _estack - _min_stack;

    ASSERT(_stack_at_bottom || _estack - _ebss >= _min_stack, "l552zeq.ld: not enough RAM left for the stack")
    ASSERT(!_stack_at_bottom || _estack <= 0x20030000, "l552zeq.ld: STACK_REGION=sram1: the stack reserve exceeds SRAM1 (192 KiB)")
    ASSERT(!_stack_at_bottom || _ebss <= ORIGIN(RAM) + LENGTH(RAM), "l552zeq.ld: .data/.bss overflow RAM above the stack")
}
