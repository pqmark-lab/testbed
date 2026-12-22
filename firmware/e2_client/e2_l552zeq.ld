/*
 * e2_l552zeq.ld - the E2 client on the NUCLEO-L552ZE-Q (STM32L552ZET6Q):
 * 512 KiB flash, 256 KiB SRAM (SRAM1 + SRAM2 contiguous at 0x20000000,
 * TZEN = 0, non-secure addresses), as firmware/l552zeq/l552zeq.ld.
 *
 * The stack reserve is the painted region (BENCH_STACK_PAINT_BYTES, 64 KiB
 * by default) plus 8 KiB of frames. Two layouts (stage 15, 2026-10-30; the
 * Makefile's STACK_REGION), because stack data costs less in SRAM1 than in
 * SRAM2 on this part (firmware/l552zeq/l552zeq.ld):
 *   sram1 (default; --defsym _stack_low=1): the reserve at the bottom of SRAM1
 *         ([0x20000000, + _stack_reserve)), then .data, .bss and the heap up to
 *         the end of RAM.
 *   top   (every E2 run before 2026-10-30): .data, .bss, the heap up to
 *         _heap_limit, then the reserve at the top of RAM (SRAM2).
 * The heap can never reach into the reserve.
 */
ENTRY(reset_handler)

MEMORY
{
    FLASH (rx)  : ORIGIN = 0x08000000, LENGTH = 512K
    RAM   (rwx) : ORIGIN = 0x20000000, LENGTH = 256K
}

/* Set by the Makefile (--defsym): STACK_PAINT + 8 KiB of frames. */
_stack_reserve = DEFINED(_stack_reserve) ? _stack_reserve : 72K;
_min_stack = _stack_reserve; /* the name the run manifest reads (orchestrator/manifest.py, stack_region) */
_stack_at_bottom = DEFINED(_stack_low) ? 1 : 0;
_estack = _stack_at_bottom ? ORIGIN(RAM) + _stack_reserve : ORIGIN(RAM) + LENGTH(RAM);
_heap_limit = _stack_at_bottom ? ORIGIN(RAM) + LENGTH(RAM) : _estack - _stack_reserve;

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

    /* sram1 layout: the stack reserve comes first in RAM. */
    .stack (NOLOAD) : {
        . = . + (_stack_at_bottom ? _stack_reserve : 0);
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
        . = ALIGN(8);
        _ebss = .;
    } > RAM

    end = _ebss;

    ASSERT(_heap_limit - end >= 64K, "e2_l552zeq.ld: less than 64 KiB left for the heap")
    ASSERT(!_stack_at_bottom || _estack <= 0x20030000, "e2_l552zeq.ld: STACK_REGION=sram1: the stack reserve exceeds SRAM1 (192 KiB)")
}
