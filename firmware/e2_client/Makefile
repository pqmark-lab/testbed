# firmware/e2_client/Makefile - the E2 DTLS 1.3 client (wolfSSL), stage 8 spike.
#
#   make -C firmware/e2_client host                 host builds, all six cells: UDP link, and SLIP over a pty
#   make -C firmware/e2_client test                 link + client unit tests (no hardware)
#   make -C firmware/e2_client BOARD=l552zeq CELL=a [CRYPTO=asm|generic TRIALS=5 FIRST_TRIAL=0 SEED=1 MTU=1400 BAUD=115200 RTO_MS=1000 RETRANS_RN=3|16|255 THROTTLE=off|on]
#                                                   board image for one cell (a-h)
#   make -C firmware/e2_client BOARD=l552zeq PRIM=1 [CRYPTO=asm|generic PRIM_ITERS=10]
#                                                   per-primitive timing image (e2_prim.c)
#   make -C firmware/e2_client BOARD=l552zeq CELL=a STLINK_SERIAL=... flash
#   make -s -C firmware/e2_client BOARD=l552zeq CELL=a elf-path
#
# wolfSSL (libs/wolfssl, never modified) is compiled out of tree with
# -DWOLFSSL_USER_SETTINGS and user_settings.h from this directory. The
# trust anchors are converted from data/certs/test/*/ca.pem (TEST ONLY) at
# build time. CRYPTO=asm (default on the board) enables wolfSSL's Cortex-M /
# Thumb-2 assembly, CRYPTO=generic the portable C of the first spike
# (user_settings.h); the host build is always generic. The L552 image always
# runs CLOCK=nominal (110 MHz): banner and
# result lines on the VCP (LPUART1), DTLS over SLIP on USART2 (FTDI).
# THROTTLE=on (host and board; the default since 2026-10-25) keeps wolfSSL's
# ASN time, from a time source on the cycle counter, so its DTLS 1.3 resend
# throttle is compiled in; off (every E2 run before 2026-10-25) is
# NO_ASN_TIME, which compiles the throttle out (user_settings.h).

HERE  := $(patsubst %/,%,$(dir $(abspath $(lastword $(MAKEFILE_LIST)))))
ROOT  := $(abspath $(HERE)/../..)
LIBS  := $(ROOT)/libs
WOLF  := $(LIBS)/wolfssl
HARNESS := $(ROOT)/firmware/harness
COMMON  := $(ROOT)/firmware/common
CERTS   := $(ROOT)/data/certs/test

Q ?= @

# -dirty as orchestrator/manifest.py judges it: derived data and the ledgers (rewritten by the
# campaign runner's reindex between runs) do not change the code an image is built from.
# The commit, always as 12 hex (2026-11-07: `git describe` returns an annotated tag's name, final-2026-11-07, which
# orchestrator/provenance.py cannot match against HEAD, and refused every image built after the tag).
FW_COMMIT   := $(shell git -C $(ROOT) rev-parse --short=12 HEAD 2>/dev/null || echo unknown)$(shell \
                 test -n "$$(git -C $(ROOT) status --porcelain --untracked-files=no -- . ':(exclude)data/processed' \
                 ':(exclude)data/run_validity.csv' ':(exclude)data/archive_index.csv' 2>/dev/null)" && echo -dirty)
WOLF_COMMIT := $(shell git -C $(WOLF) rev-parse --short=12 HEAD 2>/dev/null || echo unknown)
WOLF_TAG    := $(shell git -C $(WOLF) describe --tags --exact-match 2>/dev/null || echo untagged)

# Every top-level wolfSSL source: files the configuration disables compile
# to nothing, and --gc-sections drops what the client never calls.
# (src/ssl_*.c, bio.c, x509*.c, pk.c, ... are #included by ssl.c; built
# alone they are empty under WOLFSSL_IGNORE_FILE_WARN.)
WOLF_SRC := $(wildcard $(WOLF)/src/*.c) $(filter-out $(WOLF)/wolfcrypt/src/misc.c,$(wildcard $(WOLF)/wolfcrypt/src/*.c))
THROTTLE ?= on
ifeq ($(filter $(THROTTLE),on off),)
$(error THROTTLE=$(THROTTLE) is not one of: off on)
endif
WOLF_CFLAGS = -DWOLFSSL_USER_SETTINGS -DE2_THROTTLE=$(if $(filter on,$(THROTTLE)),1,0) -I$(HERE) -I$(WOLF) $(WOLF_LMS)

# E4's verifier libraries (stage 17): defined before the object lists, which expand them at once
SLH := $(ROOT)/libs/slhdsa-c
MLDSA := $(ROOT)/libs/mldsa-native/mldsa
E2_SRC      := e2_client.c e2_cells.c e2_alloc.c e2_prim.c e2_wctest.c
# TEST=1 (board): wolfCrypt's own test suite (libs/wolfssl/wolfcrypt/test/test.c, unchanged) with this
# user_settings.h, as the stack's known-answer self-test (docs/ONBOARDING.md item 4); e2_wctest.c.
TEST ?= 0
HARNESS_SRC := bench.c bench_rng.c slip.c

STRICT := -std=c99 -Wall -Wextra -Wpedantic -Werror -Wshadow -Wmissing-prototypes \
          -Wstrict-prototypes -Wconversion -Wno-sign-conversion
# wolfSSL's headers trip -Wpedantic/-Wconversion; our files include them.
E2_WARN := -std=gnu99 -Wall -Wextra -Werror -Wshadow -Wmissing-prototypes -Wstrict-prototypes
WOLF_WARN := -std=gnu99 -w

CELLS := a b c d e f g h
CA_ALL := p256 mldsa44 mldsa65
CA_FOR_a := p256
CA_FOR_b := mldsa44
CA_FOR_c := mldsa65
CA_FOR_d := p256
CA_FOR_e :=
CA_FOR_f := p256
CA_FOR_g :=
CA_FOR_h := mldsa44

E2_DEFS = -DE2_LIB_COMMIT=\"$(WOLF_TAG)-$(WOLF_COMMIT)\"

# ---------------------------------------------------------------- host ----

HOST_CC    ?= cc
HOST_OPT   ?= -O2
HOST_BUILD := $(ROOT)/build/e2_client/host$(if $(filter on,$(THROTTLE)),-thr)$(if $(filter-out none,$(E4)),-e4$(E4))$(if $(filter 1,$(E4_RESUME)),-resume)
HOST_BIN   := $(HOST_BUILD)/e2_client_host
HOST_DEFS  := -include $(HOST_BUILD)/fw_commit.h -DE2_COUNTER_HZ=1000000000u -DBENCH_STACK_PAINT_BYTES=262144u \
              -D_POSIX_C_SOURCE=200809L -DE2_CRYPTO_NAME=\"generic\"

HOST_SLIP_BIN := $(HOST_BUILD)/e2_client_host_slip
HOST_SHARED := $(addprefix $(HOST_BUILD)/e2/,$(E2_SRC:.c=.o)) \
               $(addprefix $(HOST_BUILD)/harness/,$(HARNESS_SRC:.c=.o) platform_host.o) \
               $(patsubst $(WOLF)/%.c,$(HOST_BUILD)/wolfssl/%.o,$(WOLF_SRC))
HOST_SHARED += $(if $(filter-out none,$(E4)),$(HOST_BUILD)/e4/e4_verify.o) \
               $(if $(filter mldsa44%,$(E4)),$(HOST_BUILD)/e4/mldsa_native.o) \
               $(if $(filter slhdsa128s,$(E4)),$(patsubst $(SLH)/%.c,$(HOST_BUILD)/e4/slh/%.o,$(filter-out %/cbmc.c,$(wildcard $(SLH)/*.c))))
HOST_OBJ := $(HOST_SHARED) $(HOST_BUILD)/e2/main_host.o $(HOST_BUILD)/e2/link_udp_host.o
HOST_SLIP_OBJ := $(HOST_SHARED) $(HOST_BUILD)/e2/main_host_slip.o $(HOST_BUILD)/e2/port_host_fd.o \
                 $(HOST_BUILD)/common/link_slip_uart.o

.PHONY: all host test clean board flash elf-path FORCE
all: host

ifneq ($(filter host,$(MAKECMDGOALS)),)
endif
host: $(HOST_BIN) $(HOST_SLIP_BIN)
	@echo "built $(HOST_BIN) and $(HOST_SLIP_BIN)  (wolfSSL $(WOLF_TAG) $(WOLF_COMMIT), fw $(FW_COMMIT), THROTTLE=$(THROTTLE))"

$(HOST_BIN): $(HOST_OBJ)
	$(Q)$(HOST_CC) $(HOST_OPT) -o $@ $^

$(HOST_SLIP_BIN): $(HOST_SLIP_OBJ)
	$(Q)$(HOST_CC) $(HOST_OPT) -o $@ $^

$(HOST_BUILD)/e2/main_host_slip.o: $(HERE)/main_host.c $(wildcard $(HERE)/*.h) $(HOST_BUILD)/fw_commit.h
	@mkdir -p $(dir $@)
	$(Q)$(HOST_CC) $(HOST_OPT) $(E2_WARN) $(HOST_DEFS) -DE2_HOST_SLIP $(E2_DEFS) $(WOLF_CFLAGS) $(E4_DEFS) -I$(HOST_BUILD) -I$(HARNESS) -I$(COMMON) -c -o $@ $<

$(HOST_BUILD)/common/%.o: $(COMMON)/%.c $(COMMON)/link_iface.h $(COMMON)/link_port.h $(HARNESS)/slip.h
	@mkdir -p $(dir $@)
	$(Q)$(HOST_CC) $(HOST_OPT) $(STRICT) -I$(COMMON) -I$(HARNESS) -c -o $@ $<

$(HOST_BUILD)/e2/%.o: $(HERE)/%.c $(wildcard $(HERE)/*.h) $(COMMON)/link_iface.h $(HOST_BUILD)/fw_commit.h $(HOST_BUILD)/e2_ca.h \
                      $(HOST_BUILD)/e2_vectors.h
	@mkdir -p $(dir $@)
	$(Q)$(HOST_CC) $(HOST_OPT) $(E2_WARN) $(HOST_DEFS) $(E2_DEFS) $(WOLF_CFLAGS) $(E4_DEFS) -I$(HOST_BUILD) -I$(HARNESS) -I$(COMMON) -c -o $@ $<

# E4 on the host (the delivery protocol tested over loopback before the board)
$(HOST_BUILD)/e4_vectors.h: $(ROOT)/orchestrator/e4_header.py $(wildcard $(ROOT)/ground/e4_vectors/*.hex)
	@mkdir -p $(dir $@)
	$(Q)cd $(ROOT) && .venv/bin/python -m orchestrator.e4_header --scheme $(E4) --out $@
$(HOST_BUILD)/e4/e4_verify.o: $(HERE)/e4_verify.c $(HERE)/e4_verify.h $(HOST_BUILD)/e4_vectors.h $(HOST_BUILD)/fw_commit.h
	@mkdir -p $(dir $@)
	$(Q)$(HOST_CC) $(HOST_OPT) $(E2_WARN) $(HOST_DEFS) $(E2_DEFS) $(WOLF_CFLAGS) $(E4_DEFS) -I$(HOST_BUILD) -I$(HARNESS) -c -o $@ $<
$(HOST_BUILD)/e4/mldsa_native.o: $(MLDSA)/mldsa_native.c
	@mkdir -p $(dir $@)
	$(Q)$(HOST_CC) $(HOST_OPT) $(E4_DEFS) -c -o $@ $<
$(HOST_BUILD)/e4/slh/%.o: $(SLH)/%.c
	@mkdir -p $(dir $@)
	$(Q)$(HOST_CC) $(HOST_OPT) -I$(SLH) -c -o $@ $<

$(HOST_BUILD)/harness/%.o: $(HARNESS)/%.c $(wildcard $(HARNESS)/*.h) $(HOST_BUILD)/fw_commit.h
	@mkdir -p $(dir $@)
	$(Q)$(HOST_CC) $(HOST_OPT) $(STRICT) $(HOST_DEFS) -I$(HARNESS) -c -o $@ $<

$(HOST_BUILD)/wolfssl/%.o: $(WOLF)/%.c $(HERE)/user_settings.h
	@mkdir -p $(dir $@)
	$(Q)$(HOST_CC) $(HOST_OPT) $(WOLF_WARN) $(WOLF_CFLAGS) -c -o $@ $<

$(HOST_BUILD)/e2_vectors.h: $(HERE)/prim_vectors.py $(CERTS)/SHA256SUMS
	@mkdir -p $(dir $@)
	$(Q)python3 $< $@ $(CERTS)

$(HOST_BUILD)/e2_ca.h: $(HERE)/ca_to_c.py $(foreach c,$(CA_ALL),$(CERTS)/$(c)/ca.pem)
	$(Q)python3 $< $@ $(foreach c,$(CA_ALL),$(c)=$(CERTS)/$(c)/ca.pem)

# ---------------------------------------------------------------- tests ---

TEST_BUILD := $(ROOT)/build/e2_client/test

test: $(TEST_BUILD)/test_link_slip
	$(Q)$<

$(TEST_BUILD)/test_link_slip: $(COMMON)/tests/test_link_slip.c $(COMMON)/link_slip_uart.c $(HARNESS)/slip.c \
                              $(COMMON)/link_iface.h $(COMMON)/link_port.h $(HARNESS)/slip.h
	@mkdir -p $(dir $@)
	$(Q)$(HOST_CC) $(HOST_OPT) $(STRICT) -I$(COMMON) -I$(HARNESS) -o $@ \
		$(COMMON)/tests/test_link_slip.c $(COMMON)/link_slip_uart.c $(HARNESS)/slip.c

# ---------------------------------------------------------------- board ---

BOARD  ?=
CELL   ?= a
TRIALS ?= 5
FIRST_TRIAL ?= 0
SEED   ?= 1
MTU    ?= 1400
BAUD   ?= 115200
GAP_MS ?= 1000
START_MS ?= 3000
APP_TIMEOUT_MS ?= 30000
# E3 session (stage 16): SESSION_MS 0 keeps the E2 trial; otherwise the session lasts SESSION_MS after the
# handshake, with an echo every ECHO_MS and a DTLS 1.3 key update KU_MS after the handshake (0: none).
SESSION_MS ?= 0
ECHO_MS ?= 10000
KU_MS ?= 0
RTO_MS ?= 1000
RETRANS_RN ?= 3
STACK_PAINT ?= 65536
# Stack placement (stage 15, 2026-10-30): sram1 (default) puts the whole stack reserve at the bottom of
# the L552's SRAM1; top is the layout of every E2 run before, the reserve at the top of RAM (SRAM2). The
# run manifest records where it lies (stack_region).
# Idle state between link events (E3, stage 16, 2026-11-01): busy (default; the loop spins, as every run before)
# or wfi (the core sleeps in WFI, woken by the USART2 receive interrupt or a 1 ms SysTick; port_l552_usart2.c).
IDLE ?= busy
ifeq ($(filter $(IDLE),busy wfi stop1 stop1lp),)
  $(error IDLE is busy (default), wfi, stop1 or stop1lp, not $(IDLE))
endif
# stop1 (E3b, 2026-11-02): Stop 1 between link events, USART2 on HSI16 kept on in Stop, LPTIM1 on LSE ticking every
# 5 ms, the PLL re-locked on each wake (port_l552_usart2.c).
STACK_REGION ?= sram1
ifeq ($(STACK_REGION),sram1)
  STACK_LDFLAGS := -Wl,--defsym=_stack_low=1
else ifeq ($(STACK_REGION),top)
  STACK_LDFLAGS :=
else
  $(error STACK_REGION is sram1 (default) or top, not $(STACK_REGION))
endif
CRYPTO ?= asm
PRIM   ?= 0
PRIM_ITERS ?= 10
# E4 (stage 17, 2026-11-02): the firmware-signature verifier of one scheme (e4_verify.c, docs/qualification/
# e4_verifiers.md): none (default: no verifier, every image before E4), mldsa44, mldsa44_extmu, slhdsa128s, lms, ecdsa.
# E4_SELFTEST=1: the image runs the on-target self-test of that verifier (the committed vectors, valid and one bit
# flipped) instead of trials.
E4 ?= none
E4_SELFTEST ?= 0
# E4_RESUME=1 (e4_resume campaigns, 2026-11-03): a delivery whose link is lost (no progress for the app timeout: the
# pass ended) is resumed in a new session (a new handshake) from the first chunk not yet received, up to 4 sessions
E4_RESUME ?= 0
E4_SCHEMES := mldsa44 mldsa44_extmu slhdsa128s lms ecdsa
ifeq ($(filter $(E4),none $(E4_SCHEMES)),)
  $(error E4 is none or one of: $(E4_SCHEMES), not $(E4))
endif
ifneq ($(E4),none)
  E4_UP := $(shell echo $(E4) | tr a-z A-Z)
  E4_DEFS := -DE4_SCHEME_$(E4_UP) -DE4_SCHEME_NAME=\"$(E4)\" $(if $(filter 1,$(E4_SELFTEST)),-DE4_SELFTEST) $(if $(filter 1,$(E4_RESUME)),-DE4_RESUME=1)
  E4_DEFS += $(if $(filter mldsa44%,$(E4)),-I$(MLDSA) -DMLD_CONFIG_PARAMETER_SET=44 -DMLD_CONFIG_NAMESPACE_PREFIX=mldsa44 -DMLD_CONFIG_NO_RANDOMIZED_API)
  E4_DEFS += $(if $(filter slhdsa128s,$(E4)),-I$(SLH))
  # LMS: wolfCrypt's own, verify only, in this image's wolfSSL build
  WOLF_LMS := $(if $(filter lms,$(E4)),-DWOLFSSL_HAVE_LMS -DWOLFSSL_WC_LMS -DWOLFSSL_LMS_VERIFY_ONLY)
endif
STLINK_SERIAL ?=
BOARD_OPT ?= -O3

BOARDS_IMPLEMENTED := l552zeq

ifneq ($(BOARD),)
ifeq ($(filter $(BOARD),$(BOARDS_IMPLEMENTED)),)
$(error BOARD=$(BOARD): the E2 client runs on: $(BOARDS_IMPLEMENTED))
endif
ifeq ($(filter $(CELL),$(CELLS)),)
$(error CELL=$(CELL) is not one of: $(CELLS))
endif
ifeq ($(filter $(CRYPTO),asm generic),)
$(error CRYPTO=$(CRYPTO) is not one of: asm generic)
endif
ifneq ($(shell expr $(FIRST_TRIAL) \< $(TRIALS)),1)
$(error FIRST_TRIAL=$(FIRST_TRIAL) must be below TRIALS=$(TRIALS))
endif
ifeq ($(filter $(RETRANS_RN),3 16 255),)
$(error RETRANS_RN=$(RETRANS_RN) is not one of: 3 16 255)
endif
ifneq ($(shell expr $(RTO_MS) % 1000 = 0 \& $(RTO_MS) \>= 1000),1)
$(error RTO_MS=$(RTO_MS): wolfSSL's DTLS timer counts whole seconds; give a multiple of 1000)
endif
.DEFAULT_GOAL := board
endif

ARM_GCC_DIR ?= $(firstword $(dir $(wildcard /opt/arm-gnu-toolchain-13.3.rel1/bin/arm-none-eabi-gcc)))
CROSS       ?= $(ARM_GCC_DIR)arm-none-eabi-

BOARD_HZ    := 110000000
BOARD_CPU   := -mcpu=cortex-m33 -mthumb -mfloat-abi=hard -mfpu=fpv5-sp-d16
BOARD_DIR   := $(ROOT)/firmware/$(BOARD)
ifeq ($(CRYPTO),asm)
  CRYPTO_DEFS := -DE2_CRYPTO_ASM -DE2_CRYPTO_NAME=\"asm\"
  CRYPTO_ASM  := $(wildcard $(WOLF)/wolfcrypt/src/port/arm/thumb2-*.S)
else
  CRYPTO_DEFS := -DE2_CRYPTO_NAME=\"generic\"
  CRYPTO_ASM  :=
endif
CRYPTO_DEFS += -DE2_RETRANS_RN=$(RETRANS_RN) -DE2_IDLE_WFI=$(if $(filter wfi,$(IDLE)),1,0) -DE2_IDLE_STOP1=$(if $(filter stop1 stop1lp,$(IDLE)),1,0) -DE2_IDLE_STOP1LP=$(if $(filter stop1lp,$(IDLE)),1,0) -DE2_IDLE_NAME=\"$(IDLE)\"
BOARD_BUILD := $(ROOT)/build/e2_client/$(BOARD)-$(if $(filter 1,$(TEST)),wctest,$(if $(filter 1,$(PRIM)),prim,cell$(CELL)))-$(CRYPTO)$(if $(filter-out 1400,$(MTU)),-mtu$(MTU))$(if $(filter-out 115200,$(BAUD)),-b$(BAUD))$(if $(filter-out 1000,$(RTO_MS)),-rto$(RTO_MS))$(if $(filter-out 3,$(RETRANS_RN)),-rn$(RETRANS_RN))$(if $(filter on,$(THROTTLE)),-thr)$(if $(filter-out 0,$(FIRST_TRIAL)),-from$(FIRST_TRIAL))$(if $(filter-out -O3,$(BOARD_OPT)),$(subst -,,$(BOARD_OPT)))$(if $(filter top,$(STACK_REGION)),-stktop)$(if $(filter-out busy,$(IDLE)),-$(IDLE))$(if $(filter-out 0,$(SESSION_MS)),-s$(SESSION_MS)e$(ECHO_MS)k$(KU_MS))$(if $(filter-out none,$(E4)),-e4$(E4)$(if $(filter 1,$(E4_SELFTEST)),-selftest)$(if $(filter 1,$(E4_RESUME)),-resume))
BOARD_ELF   := $(BOARD_BUILD)/e2_client_$(BOARD).elf
BOARD_CC    := $(CROSS)gcc
# Source paths in the image and its debug info relative to the checkout (__FILE__ in asserts, DWARF): no
# absolute build path in the bytes, the release's build_path kind (orchestrator/release.py; the decision of 2026-11-16).
# -ffile-prefix-map implies -fdebug-prefix-map and -fmacro-prefix-map (GCC 8 and later).
PREFIX_MAP := -ffile-prefix-map=$(ROOT)/=
BOARD_COMMON := $(BOARD_OPT) $(BOARD_CPU) -ffreestanding -fno-common -ffunction-sections -fdata-sections -g3 $(PREFIX_MAP)
BOARD_DEFS  := -include $(BOARD_BUILD)/fw_commit.h -include $(BOARD_BUILD)/board_config.h
BOARD_OPENOCD := -f interface/stlink.cfg $(if $(STLINK_SERIAL),-c "adapter serial $(STLINK_SERIAL)") -f target/stm32l5x.cfg

BOARD_OBJ := $(addprefix $(BOARD_BUILD)/e2/,$(E2_SRC:.c=.o) main_board.o port_l552_usart2.o startup.o syscalls.o) \
             $(addprefix $(BOARD_BUILD)/harness/,$(HARNESS_SRC:.c=.o)) \
             $(BOARD_BUILD)/common/link_slip_uart.o $(BOARD_BUILD)/board/platform.o \
             $(patsubst $(WOLF)/%.c,$(BOARD_BUILD)/wolfssl/%.o,$(WOLF_SRC)) \
             $(patsubst $(WOLF)/%.S,$(BOARD_BUILD)/wolfssl/%.S.o,$(CRYPTO_ASM)) \
             $(if $(filter 1,$(TEST)),$(BOARD_BUILD)/wctest/test.o) \
             $(if $(filter-out none,$(E4)),$(BOARD_BUILD)/e4/e4_verify.o) \
             $(if $(filter mldsa44%,$(E4)),$(BOARD_BUILD)/e4/mldsa_native.o) \
             $(if $(filter slhdsa128s,$(E4)),$(patsubst $(SLH)/%.c,$(BOARD_BUILD)/e4/slh/%.o,$(filter-out %/cbmc.c,$(wildcard $(SLH)/*.c))))

elf-path:
	@echo $(BOARD_ELF)

board: $(BOARD_ELF)
	$(Q)$(CROSS)size $<
	@echo "built $(BOARD_ELF)  ($(if $(filter 1,$(PRIM)),PRIM=1,cell $(CELL)), CRYPTO=$(CRYPTO), wolfSSL $(WOLF_TAG) $(WOLF_COMMIT), fw $(FW_COMMIT), $(BOARD_OPT), $(BOARD_HZ) Hz, TRIALS=$(TRIALS) SEED=$(SEED) MTU=$(MTU) BAUD=$(BAUD) RTO_MS=$(RTO_MS) RETRANS_RN=$(RETRANS_RN) THROTTLE=$(THROTTLE) IDLE=$(IDLE))"

$(BOARD_ELF): $(BOARD_OBJ) $(HERE)/e2_l552zeq.ld
	$(Q)$(BOARD_CC) $(BOARD_CPU) -nostartfiles --specs=nano.specs --specs=nosys.specs -T$(HERE)/e2_l552zeq.ld \
		-Wl,--defsym=_stack_reserve=$$(( $(STACK_PAINT) + 8192 )) \
		$(STACK_LDFLAGS) \
		-Wl,--gc-sections -Wl,-Map=$(BOARD_BUILD)/e2_client_$(BOARD).map -o $@ $(BOARD_OBJ)
	$(Q)$(CROSS)objcopy -O ihex $@ $(@:.elf=.hex)

# E4: the verifier, its library, the vectors header (the scheme's public key; with E4_SELFTEST the image and signature)
$(BOARD_BUILD)/e4_vectors.h: $(ROOT)/orchestrator/e4_header.py $(wildcard $(ROOT)/ground/e4_vectors/*.hex)
	@mkdir -p $(dir $@)
	$(Q)cd $(ROOT) && .venv/bin/python -m orchestrator.e4_header --scheme $(E4) $(if $(filter 1,$(E4_SELFTEST)),--selftest) --out $@
$(BOARD_BUILD)/e4/e4_verify.o: $(HERE)/e4_verify.c $(HERE)/e4_verify.h $(BOARD_BUILD)/e4_vectors.h $(BOARD_BUILD)/fw_commit.h $(BOARD_BUILD)/board_config.h
	@mkdir -p $(dir $@)
	$(Q)$(BOARD_CC) $(BOARD_COMMON) $(E2_WARN) $(BOARD_DEFS) $(E2_DEFS) $(CRYPTO_DEFS) $(WOLF_CFLAGS) $(E4_DEFS) -I$(BOARD_BUILD) -I$(HARNESS) -c -o $@ $<
$(BOARD_BUILD)/e4/mldsa_native.o: $(MLDSA)/mldsa_native.c
	@mkdir -p $(dir $@)
	$(Q)$(BOARD_CC) $(BOARD_COMMON) $(E4_DEFS) -c -o $@ $<
$(BOARD_BUILD)/e4/slh/%.o: $(SLH)/%.c
	@mkdir -p $(dir $@)
	$(Q)$(BOARD_CC) $(BOARD_COMMON) -I$(SLH) -c -o $@ $<
$(BOARD_BUILD)/e2/%.o: $(HERE)/%.c $(wildcard $(HERE)/*.h) $(COMMON)/link_iface.h $(COMMON)/link_port.h \
                       $(BOARD_BUILD)/fw_commit.h $(BOARD_BUILD)/board_config.h $(BOARD_BUILD)/e2_ca.h \
                       $(BOARD_BUILD)/e2_vectors.h
	@mkdir -p $(dir $@)
	$(Q)$(BOARD_CC) $(BOARD_COMMON) $(E2_WARN) $(BOARD_DEFS) $(E2_DEFS) $(CRYPTO_DEFS) $(WOLF_CFLAGS) $(E4_DEFS) -I$(BOARD_BUILD) -I$(HARNESS) -I$(COMMON) -c -o $@ $<

$(BOARD_BUILD)/harness/%.o: $(HARNESS)/%.c $(wildcard $(HARNESS)/*.h) $(BOARD_BUILD)/fw_commit.h $(BOARD_BUILD)/board_config.h
	@mkdir -p $(dir $@)
	$(Q)$(BOARD_CC) $(BOARD_COMMON) $(STRICT) $(BOARD_DEFS) -I$(HARNESS) -c -o $@ $<

$(BOARD_BUILD)/common/%.o: $(COMMON)/%.c $(COMMON)/link_iface.h $(COMMON)/link_port.h $(HARNESS)/slip.h
	@mkdir -p $(dir $@)
	$(Q)$(BOARD_CC) $(BOARD_COMMON) $(STRICT) -I$(COMMON) -I$(HARNESS) -c -o $@ $<

# The harness's L552 platform, unchanged: clocks (nominal), trigger PF15,
# SysTick -> bench_counter_poll, and LPUART1 (VCP) for the text lines.
$(BOARD_BUILD)/board/%.o: $(BOARD_DIR)/%.c $(wildcard $(HARNESS)/*.h) $(BOARD_BUILD)/board_config.h
	@mkdir -p $(dir $@)
	$(Q)$(BOARD_CC) $(BOARD_COMMON) $(STRICT) -I$(HARNESS) $(BOARD_DEFS) -c -o $@ $<

$(BOARD_BUILD)/wolfssl/%.o: $(WOLF)/%.c $(HERE)/user_settings.h
	@mkdir -p $(dir $@)
	$(Q)$(BOARD_CC) $(BOARD_COMMON) $(WOLF_WARN) $(CRYPTO_DEFS) $(WOLF_CFLAGS) -c -o $@ $<

$(BOARD_BUILD)/wctest/test.o: $(WOLF)/wolfcrypt/test/test.c $(HERE)/user_settings.h $(HERE)/e2_wctest.h
	@mkdir -p $(dir $@)
	$(Q)$(BOARD_CC) $(BOARD_COMMON) $(WOLF_WARN) $(CRYPTO_DEFS) $(WOLF_CFLAGS) -include $(HERE)/e2_wctest.h \
		-DXPRINTF=e2_wctest_printf -I$(WOLF)/wolfcrypt/test -c -o $@ $<

$(BOARD_BUILD)/wolfssl/%.S.o: $(WOLF)/%.S $(HERE)/user_settings.h
	@mkdir -p $(dir $@)
	$(Q)$(BOARD_CC) $(BOARD_CPU) $(CRYPTO_DEFS) $(WOLF_CFLAGS) -c -o $@ $<

$(BOARD_BUILD)/e2_vectors.h: $(HERE)/prim_vectors.py $(CERTS)/SHA256SUMS
	@mkdir -p $(dir $@)
	$(Q)python3 $< $@ $(CERTS)

$(BOARD_BUILD)/e2_ca.h: $(HERE)/ca_to_c.py $(foreach c,$(CA_FOR_$(CELL)),$(CERTS)/$(c)/ca.pem) FORCE
	@mkdir -p $(dir $@)
	$(Q)python3 $< $@.tmp $(foreach c,$(CA_FOR_$(CELL)),$(c)=$(CERTS)/$(c)/ca.pem)
	@cmp -s $@.tmp $@ || mv $@.tmp $@
	@rm -f $@.tmp

$(BOARD_BUILD)/board_config.h: FORCE
	@mkdir -p $(dir $@)
	@{ echo '#define BENCH_STACK_PAINT_BYTES $(STACK_PAINT)u'; \
	   echo '#define BENCH_CLOCK_NOMINAL 1'; \
	   echo '#define BENCH_BOARD_HZ $(BOARD_HZ)u'; \
	   echo '#define E2_COUNTER_HZ $(BOARD_HZ)u'; \
	   echo "#define E2_CELL '$(CELL)'"; \
	   echo '#define E2_TRIALS $(TRIALS)u'; \
	   echo '#define E2_FIRST_TRIAL $(FIRST_TRIAL)u'; \
	   echo '#define E2_SEED $(SEED)u'; \
	   echo '#define E2_MTU $(MTU)u'; \
	   echo '#define E2_BAUD $(BAUD)u'; \
	   echo '#define E2_GAP_MS $(GAP_MS)u'; \
	   echo '#define E2_START_MS $(START_MS)u'; \
	   echo '#define E2_APP_TIMEOUT_MS $(APP_TIMEOUT_MS)u'; \
	   echo '#define E2_SESSION_MS $(SESSION_MS)u'; \
	   echo '#define E2_ECHO_MS $(ECHO_MS)u'; \
	   echo '#define E2_KU_MS $(KU_MS)u'; \
	   echo '#define E2_RTO_MS $(RTO_MS)u'; \
	   echo '#define E2_PRIM_ITERS $(PRIM_ITERS)u'; \
	   if [ "$(PRIM)" = 1 ]; then echo '#define E2_PRIM 1'; fi; \
	   if [ "$(TEST)" = 1 ]; then echo '#define E2_WCTEST 1'; fi; } > $@.tmp
	@cmp -s $@.tmp $@ || mv $@.tmp $@
	@rm -f $@.tmp

flash: $(BOARD_ELF)
	openocd $(BOARD_OPENOCD) -c "program $(BOARD_ELF) verify reset exit"

# ---------------------------------------------------------------- common --

$(HOST_BUILD)/fw_commit.h $(BOARD_BUILD)/fw_commit.h: FORCE
	@mkdir -p $(dir $@)
	@echo '#define BENCH_FW_COMMIT "$(FW_COMMIT)"' > $@.tmp
	@cmp -s $@.tmp $@ || mv $@.tmp $@
	@rm -f $@.tmp

FORCE:

clean:
	rm -rf $(ROOT)/build/e2_client
