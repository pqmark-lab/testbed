/*
 * l4r5zi.ld - NUCLEO-L4R5ZI-P (STM32L4R5ZIT6P): 2 MiB flash, 640 KiB SRAM.
 *
 * SRAM1 (192 KiB at 0x20000000), SRAM2 (64 KiB, aliased at 0x20030000) and
 * SRAM3 (384 KiB at 0x20040000) form one contiguous 640 KiB block, which is
 * how pqm4's nucleo-l4r5zi.ld uses them too. The stack must hold
 * BENCH_STACK_PAINT_BYTES plus call frames.
 *
 * Stack placement (stage 15, 2026-10-30), chosen by the harness Makefile (STACK_REGION):
 *   sram3 (the layout of every L4R5 run): the stack starts at the top of RAM, inside SRAM3.
 *   sram1 (--defsym _stack_low=1): the whole reserve at the bottom of SRAM1, .data/.bss above it.
 *   sram2 (--defsym _stack_sram2=1): the stack from the top of SRAM2 (0x20040000) down; the reserve
 *         must fit SRAM2 (64 KiB).
 * sram1 and sram2 exist to test whether the M4 part shows the L552's SRAM1/SRAM2 difference.
 */
ENTRY(reset_handler)

MEMORY
{
    FLASH (rx)  : ORIGIN = 0x08000000, LENGTH = 2048K
    RAM   (rwx) : ORIGIN = 0x20000000, LENGTH = 640K
}

/* Room reserved for the stack: the painted region plus 16 KiB of frames. */
/* 144 KiB by default; a build may give its own (harness Makefile, LIB=wolfcrypt: --defsym _min_stack_bytes). */
_min_stack = DEFINED(_min_stack_bytes) ? _min_stack_bytes : 144K;
_stack_at_bottom = DEFINED(_stack_low) ? 1 : 0;
_stack_in_sram2 = DEFINED(_stack_sram2) ? 1 : 0;
_estack = _stack_at_bottom ? ORIGIN(RAM) + _min_stack : (_stack_in_sram2 ? 0x20040000 : ORIGIN(RAM) + LENGTH(RAM));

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

    /* newlib's sbrk is never used (no malloc in the harness); `end` keeps
     * the nosys stubs linkable. */
    end = _ebss;
    /* The heap's ceiling (adapter_wolfcrypt.c's bounded _sbrk): the stack reserve; the end of RAM when
     * the stack sits below the heap (sram1). */
    _heap_limit = _stack_at_bottom ? ORIGIN(RAM) + LENGTH(RAM) : _estack - _min_stack;

    ASSERT(_stack_at_bottom || _estack - _ebss >= _min_stack, "l4r5zi.ld: not enough RAM left for the stack")
    ASSERT(!_stack_at_bottom || _estack <= 0x20030000, "l4r5zi.ld: STACK_REGION=sram1: the stack reserve exceeds SRAM1 (192 KiB)")
    ASSERT(!_stack_in_sram2 || _min_stack <= 64K, "l4r5zi.ld: STACK_REGION=sram2: the stack reserve exceeds SRAM2 (64 KiB)")
}
