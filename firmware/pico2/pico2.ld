/*
 * pico2.ld - Raspberry Pi Pico 2 (RP2350), both cores: the measurement layout (docs/pico2_bringup.md D3, run from
 * SRAM; pico-sdk's copy_to_ram model). Compile-only so far (2026-11-05).
 *
 * The image is stored in the external flash (4 MB on the Pico 2, XIP window at 0x10000000) so it survives a power
 * cycle; the vectors, the IMAGE_DEF block (in the first 4 kB, where the boot ROM looks) and the reset code (.boot)
 * run from flash; reset_handler copies .text / .rodata and .data to SRAM, zeroes .bss and calls main in SRAM, so
 * the measured code never runs through the 16 kB XIP cache.
 *
 * SRAM (RP2350 Datasheet, address map): SRAM0-3 0x20000000-0x2003FFFF and SRAM4-7 0x20040000-0x2007FFFF, each 256 kB
 * word-striped over four banks; SRAM8 / SRAM9 4 kB each at 0x20080000 / 0x20081000 (unused here). The stack reserve
 * is the bottom of SRAM0-3 (the B1 policy: one region; it must fit 256 kB), growing down towards 0x20000000; code,
 * data, .bss and newlib's heap above it, to the end of SRAM4-7.
 *
 * STACK_REGION=sram4_7 (harness Makefile, the default since B1, 2026-11-05: 4.2-5.0 % faster on the M33 and
 * 2.4-3.8 % on Hazard3, campaign pico2_stack; -Wl,--defsym=_stack_sram4_7=1): the stack reserve at the bottom of
 * SRAM4-7 (0x20040000) instead, and code, data, .bss and the heap from 0x20000000 up to 0x20040000 (_heap_limit),
 * so the code is in SRAM0-3 in both layouts and only the stack's region differs. Without the symbol (STACK_REGION=
 * sram0_3), the layout described above.
 *
 * CODE_REGION=sram4_7 (-Wl,--defsym=_code_sram4_7=1; B1's extra arm, the project on, 2026-11-05: placement or
 * bank contention?): code, data, .bss and the heap in SRAM4-7 instead: from 0x20040000 with the stack in SRAM0-3, or
 * right above the stack with the stack in SRAM4-7 too; the heap up to 0x20080000.
 */
ENTRY(reset_handler)

MEMORY
{
    FLASH (rx)  : ORIGIN = 0x10000000, LENGTH = 4M
    RAM   (rwx) : ORIGIN = 0x20000000, LENGTH = 512K
}

_min_stack = DEFINED(_min_stack_bytes) ? _min_stack_bytes : 144K;
_stack_origin = DEFINED(_stack_sram4_7) ? 0x20040000 : ORIGIN(RAM);
_estack = _stack_origin + _min_stack;
_code_origin = DEFINED(_code_sram4_7) ? (DEFINED(_stack_sram4_7) ? _estack : 0x20040000)
                                      : (DEFINED(_stack_sram4_7) ? ORIGIN(RAM) : _estack);

SECTIONS
{
    .boot : {
        KEEP(*(.vectors))
        KEEP(*(.embedded_block))
        *(.boot*)
        . = ALIGN(4);
    } > FLASH

    .stack _stack_origin (NOLOAD) : {
        . = . + _min_stack;
    } > RAM

    .text _code_origin : {
        _stext = .;
        *(.text*)
        *(.rodata*)
        *(.srodata*)
        . = ALIGN(4);
        _etext = .;
    } > RAM AT > FLASH
    _stext_lma = LOADADDR(.text);

    .ARM.exidx : {
        *(.ARM.exidx*)
    } > RAM AT > FLASH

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
    _heap_limit = (DEFINED(_stack_sram4_7) && !DEFINED(_code_sram4_7)) ? 0x20040000 : ORIGIN(RAM) + LENGTH(RAM);

    ASSERT(ADDR(.boot) == ORIGIN(FLASH), "pico2.ld: the vectors and IMAGE_DEF block must start the flash image")
    ASSERT(embedded_block - ORIGIN(FLASH) < 4096, "pico2.ld: the IMAGE_DEF block must be in the first 4 kB of flash")
    ASSERT(DEFINED(_stack_sram4_7) || _estack <= 0x20040000, "pico2.ld: the stack reserve exceeds SRAM0-3 (256 kB)")
    ASSERT(!DEFINED(_stack_sram4_7) || _estack <= 0x20080000, "pico2.ld: the stack reserve exceeds SRAM4-7 (256 kB)")
    ASSERT(!DEFINED(_stack_sram4_7) || DEFINED(_code_sram4_7) || _ebss <= 0x20040000, "pico2.ld (stack sram4_7): code, data and .bss overflow SRAM0-3")
    ASSERT(!DEFINED(_code_sram4_7) || (_stext >= 0x20040000 && _ebss <= 0x20080000), "pico2.ld (code sram4_7): code, data and .bss outside SRAM4-7")
    ASSERT(_ebss <= ORIGIN(RAM) + LENGTH(RAM), "pico2.ld: code, data and .bss overflow SRAM0-7")
}
