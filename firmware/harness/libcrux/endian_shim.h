/*
 * libcrux/endian_shim.h - the four 16-bit byte-order macros karamel's endianness.h expects from the
 * platform (included with -include for libcrux's sources; libs/libcrux is never modified).
 *
 * arm-none-eabi's newlib is not one of the platforms karamel/endianness.h recognises, so its generic
 * branch is taken; that branch defines the 32- and 64-bit macros itself but not le16toh / htole16 /
 * be16toh / htobe16. The Cortex-M targets here are little-endian (checked below).
 */
#ifndef LIBCRUX_ENDIAN_SHIM_H
#define LIBCRUX_ENDIAN_SHIM_H

#if !defined(__BYTE_ORDER__) || __BYTE_ORDER__ != __ORDER_LITTLE_ENDIAN__
#error "libcrux/endian_shim.h assumes a little-endian target"
#endif
#if !defined(le16toh)
#define htole16(x) ((uint16_t)(x))
#define le16toh(x) ((uint16_t)(x))
#define htobe16(x) __builtin_bswap16((uint16_t)(x))
#define be16toh(x) __builtin_bswap16((uint16_t)(x))
#endif

#endif /* LIBCRUX_ENDIAN_SHIM_H */
