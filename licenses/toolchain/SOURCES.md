# licenses/toolchain: the toolchains' runtime-library licence texts

What the compilers link into the firmware images (a review, the ok, 2026-11-15): newlib's
libc.a and libgloss's libnosys.a, and libgcc. Copied verbatim from the installed toolchains (registry
`orchestrator/registry/toolchains.yaml`); each file's SHA-256 is listed here, to compare with
the installed toolchain's own.

| file | from | bytes | sha256 |
| --- | --- | --: | --- |
| `arm-gnu-toolchain-13.3.rel1-newlib-libgloss.txt` | /opt/arm-gnu-toolchain-13.3.rel1/license.txt, the section "Contains code from project NEWLIB and LIBGLOSS" up to the ZLIB section, byte for byte | 95,428 | `a0929659eaf3a4c8b16f1e8a590ced8ca9a6d1b1df918a32bd4d9e6c9baa55e9` |
| `xpack-riscv-15.2.0-1-newlib-COPYING.NEWLIB` | xpack-riscv-none-elf-gcc-15.2.0-1/distro-info/licenses/newlib-4.5.0.20241231/COPYING.NEWLIB | 78,261 | `fcfb5ec69b6ab52676dcc4dab7cf4338c8000ef97812dadd35b8592a640a8419` |
| `xpack-riscv-15.2.0-1-newlib-COPYING.LIBGLOSS` | xpack-riscv-none-elf-gcc-15.2.0-1/distro-info/licenses/newlib-4.5.0.20241231/COPYING.LIBGLOSS | 24,242 | `bdaffd5fff30cb5fc7a239a4fa0b95f703590f7b3813ca7f4e76ff46437aeb81` |
| `gcc-COPYING.RUNTIME` | xpack-riscv-none-elf-gcc-15.2.0-1/distro-info/licenses/gcc-15.2.0/COPYING.RUNTIME (the GCC Runtime Library Exception 3.1) | 3,324 | `9d6b43ce4d8de0c878bf16b54d8e7a10d9bd42b75178153e3af6a815bdc90f74` |
