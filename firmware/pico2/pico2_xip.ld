/*
 * pico2_xip.ld - Raspberry Pi Pico 2 (RP2350), both cores: the labelled XIP layout (docs/pico2_bringup.md D3: one XIP run
 * per library, recorded like the NUCLEOs' CLOCK=nominal runs; Makefile XIP=1). Compile-only so far (2026-11-05).
 *
 * Everything as pico2.ld except that .text / .rodata stay in flash and run through the 16 kB XIP cache (only .data
 * is copied to SRAM); _stext == _etext, so reset_handler's code copy is empty.
 *
 * SRAM (RP2350 Datasheet, address map): SRAM0-3 0x20000000-0x2003FFFF and SRAM4-7 0x20040000-0x2007FFFF, each 256 kB
 * word-striped over four banks; SRAM8 / SRAM9 4 kB each at 0x20080000 / 0x20081000 (unused here). The stack reserve
 * is the bottom of SRAM0-3 (the B1 policy: one region; it must fit 256 kB), growing down towards 0x20000000; code,
 * data, .bss and newlib's heap above it, to the end of SRAM4-7.
 */
ENTRY(reset_handler)

MEMORY
{
    FLASH (rx)  : ORIGIN = 0x10000000, LENGTH = 4M
    RAM   (rwx) : ORIGIN = 0x20000000, LENGTH = 512K
}

_min_stack = DEFINED(_min_stack_bytes) ? _min_stack_bytes : 144K;
_estack = ORIGIN(RAM) + _min_stack;

SECTIONS
{
    .boot : {
        KEEP(*(.vectors))
        KEEP(*(.embedded_block))
        *(.boot*)
        . = ALIGN(4);
    } > FLASH

    .stack (NOLOAD) : {
        . = . + _min_stack;
    } > RAM

    .text : {
        *(.text*)
        *(.rodata*)
        *(.srodata*)
        . = ALIGN(4);
    } > FLASH
    _stext = 0; _etext = 0; _stext_lma = 0;  /* no code copy */

    .ARM.exidx : {
        *(.ARM.exidx*)
    } > FLASH

    _sidata = LOADADDR(.data);
    .data : {
        . = ALIGN(4);
        _sdata = .;
        *(.data*)
        *(.sdata*)
        . = ALIGN(4);
        _edata = .;
    } > RAM AT > FLASH
    __global_pointer$ = _sdata + 0x800;

    .bss (NOLOAD) : {
        . = ALIGN(4);
        _sbss = .;
        *(.sbss*)
        *(.bss*)
        *(COMMON)
        . = ALIGN(4);
        _ebss = .;
    } > RAM

    end = _ebss;
    _heap_limit = ORIGIN(RAM) + LENGTH(RAM);

    ASSERT(ADDR(.boot) == ORIGIN(FLASH), "pico2_xip.ld: the vectors and IMAGE_DEF block must start the flash image")
    ASSERT(embedded_block - ORIGIN(FLASH) < 4096, "pico2_xip.ld: the IMAGE_DEF block must be in the first 4 kB of flash")
    ASSERT(_estack <= 0x20040000, "pico2_xip.ld: the stack reserve exceeds SRAM0-3 (256 kB)")
    ASSERT(_ebss <= ORIGIN(RAM) + LENGTH(RAM), "pico2_xip.ld: code, data and .bss overflow SRAM0-7")
}
