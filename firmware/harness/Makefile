# firmware/harness/Makefile - benchmark harness, one crypto library per build.
#
#   make LIB=pqclean host          build the hosted harness (build/harness/host-pqclean/harness_host)
#   make LIB=pqclean run           build and run it once (ALGS, CSV on stdout)
#   make test                      host unit tests (SLIP, stack meter, CSV), no crypto library
#   make BOARD=l4r5zi LIB=...      board build (l4r5zi, l552zeq; pico2 not yet); see Boards below
#   make clean
#
# LIB selects the single adapter compiled in:
#   pqclean       PQClean clean C (archived reference, read-only since 2026-08-04)  ML-KEM-512/768/1024, ML-DSA-44/65/87
#   mlkem_native  mlkem-native, C backend   ML-KEM-512/768/1024, one per build
#   mldsa_native  mldsa-native, C backend   ML-DSA-44/65/87, one per build, + sign_mu
#   pqm4          pqm4 (stub, no algorithms yet)
#   wolfcrypt     wolfCrypt from libs/wolfssl with the E2 client's user_settings.h (wolfcrypt/user_settings.h
#                 re-enables the sets and ML-DSA signing E2 compiles out); CRYPTO=asm|generic as the E2 client
#                 (boards; the host build is generic); all six sets, + sign_mu
#   libcrux       libcrux (Cryspen), the C its release ships, portable: ML-KEM-768/1024 (C) or ML-DSA-65
#                 (C++17 extraction, via libcrux/mldsa65_glue.cc); one family per build (ALGS)
#   frodokem      FrodoKEM's reference implementation (microsoft/PQCrypto-LWEKE), upstream's portable C
#                 (_FAST_GENERIC_), SHAKE128 for A: ISO FrodoKEM-640/976-SHAKE (salted) and eFrodoKEM-640/976-SHAKE
#                 (ephemeral), through frodokem/frodokem_unit.c; one parameter set per build (ALGS)
# ALGS lists the algorithms a build carries and a board image runs, default
# "ML-KEM-768 ML-DSA-65". PQClean compiles only the listed schemes; the
# native libraries take their one parameter set from it (an algorithm of
# the other family gives an "unsupported" row, as before). A non-default
# ALGS is part of the build directory name (-ml-kem-512, ...).
# Nothing under libs/ is written: library sources are compiled straight into
# build/harness/<target>-<lib>/.

LIB ?= pqclean
SUPPORTED_LIBS := pqclean mlkem_native mldsa_native pqm4 wolfcrypt libcrux frodokem
ifeq ($(filter $(LIB),$(SUPPORTED_LIBS)),)
$(error LIB=$(LIB) is not one of: $(SUPPORTED_LIBS))
endif

FRODO_ALGS     := FrodoKEM-640-SHAKE FrodoKEM-976-SHAKE eFrodoKEM-640-SHAKE eFrodoKEM-976-SHAKE
SUPPORTED_ALGS := ML-KEM-512 ML-KEM-768 ML-KEM-1024 ML-DSA-44 ML-DSA-65 ML-DSA-87 $(FRODO_ALGS)
DEFAULT_ALGS   := ML-KEM-768 ML-DSA-65
ALGS ?= $(DEFAULT_ALGS)
ifneq ($(filter-out $(SUPPORTED_ALGS),$(ALGS)),)
$(error ALGS: $(filter-out $(SUPPORTED_ALGS),$(ALGS)) not in: $(SUPPORTED_ALGS))
endif
lc = $(shell echo '$(1)' | tr A-Z a-z)
empty :=
space := $(empty) $(empty)
comma := ,
ifeq ($(strip $(ALGS)),$(DEFAULT_ALGS))
  ALGS_VARIANT :=
else
  ALGS_VARIANT := -$(subst $(space),+,$(call lc,$(strip $(ALGS))))
endif
# One parameter set per native-library build: the ALGS entry of its family.
MLKEM_SET := $(patsubst ML-KEM-%,%,$(filter ML-KEM-%,$(ALGS)))
MLDSA_SET := $(patsubst ML-DSA-%,%,$(filter ML-DSA-%,$(ALGS)))

HERE  := $(patsubst %/,%,$(dir $(abspath $(lastword $(MAKEFILE_LIST)))))
ROOT  := $(abspath $(HERE)/../..)
# The options, their defaults and their allowed values: firmware/harness/options.tsv, the one table (the clean-up,
# 2026-11-29); options.mk is generated from it (python -m orchestrator.options); `make options` lists them. Included
# here, before any line reads an option (a review of 2026-11-30: KAT, FRODO_PROF and T1_SRC were read before it).
include $(HERE)/options.mk
LIBS  := $(ROOT)/libs

Q ?= @

# ---------------------------------------------------------------------------
# Harness sources (target-independent) and identity
# ---------------------------------------------------------------------------
HARNESS_SRC := crypto_iface.c bench.c bench_rng.c bench_suite.c slip.c t1_suite.c
# -dirty as orchestrator/manifest.py judges it: derived data and the ledgers (rewritten by the
# campaign runner's reindex between runs) do not change the code an image is built from.
# The commit, always as 12 hex (2026-11-07: `git describe` returns an annotated tag's name, final-2026-11-07, which
# orchestrator/provenance.py cannot match against HEAD, and refused every image built after the tag).
FW_COMMIT   := $(shell git -C $(ROOT) rev-parse --short=12 HEAD 2>/dev/null || echo unknown)$(shell \
                 test -n "$$(git -C $(ROOT) status --porcelain --untracked-files=no -- . ':(exclude)data/processed' \
                 ':(exclude)data/run_validity.csv' ':(exclude)data/archive_index.csv' 2>/dev/null)" && echo -dirty)

HARNESS_CFLAGS := -std=c99 -Wall -Wextra -Wpedantic -Werror -Wshadow -Wmissing-prototypes \
                  -Wstrict-prototypes -Wconversion -Wno-sign-conversion
# Library code is compiled with its own conventions, without -Werror.
LIB_WARN := -std=c99 -Wall -Wno-unused-function

# ---------------------------------------------------------------------------
# Adapter selection: ADAPTER_SRC, LIB_SRC (absolute), LIB_CFLAGS, LIB_DIR
# ---------------------------------------------------------------------------
ifeq ($(LIB),pqclean)
  LIB_DIR     := $(LIBS)/PQClean
  ADAPTER_SRC := adapter_pqclean.c
  PQCLEAN_SCHEMES := $(foreach a,$(ALGS),$(if $(filter ML-KEM-%,$(a)),crypto_kem,crypto_sign)/$(call lc,$(a))/clean)
  LIB_SRC     := $(LIB_DIR)/common/fips202.c \
                 $(foreach s,$(PQCLEAN_SCHEMES),$(wildcard $(LIB_DIR)/$(s)/*.c))
  LIB_CFLAGS  := -I$(LIB_DIR) -I$(LIB_DIR)/common $(foreach a,$(ALGS),-DPQCLEAN_$(subst -,_,$(a)))
else ifeq ($(LIB),mlkem_native)
  LIB_DIR     := $(LIBS)/mlkem-native
  ADAPTER_SRC := adapter_mlkem_native.c
  LIB_SRC     := $(LIB_DIR)/mlkem/mlkem_native.c
  ifneq ($(words $(MLKEM_SET)),1)
    $(error LIB=mlkem_native builds one ML-KEM parameter set; ALGS has: $(or $(filter ML-KEM-%,$(ALGS)),none))
  endif
  LIB_CFLAGS  := -I$(LIB_DIR)/mlkem -DMLK_CONFIG_PARAMETER_SET=$(MLKEM_SET) -DMLK_CONFIG_NAMESPACE_PREFIX=mlkem$(MLKEM_SET)
else ifeq ($(LIB),mldsa_native)
  LIB_DIR     := $(LIBS)/mldsa-native
  ADAPTER_SRC := adapter_mldsa_native.c
  LIB_SRC     := $(LIB_DIR)/mldsa/mldsa_native.c
  ifneq ($(words $(MLDSA_SET)),1)
    $(error LIB=mldsa_native builds one ML-DSA parameter set; ALGS has: $(or $(filter ML-DSA-%,$(ALGS)),none))
  endif
  LIB_CFLAGS  := -I$(LIB_DIR)/mldsa -DMLD_CONFIG_PARAMETER_SET=$(MLDSA_SET) -DMLD_CONFIG_NAMESPACE_PREFIX=mldsa$(MLDSA_SET)
else ifeq ($(LIB),pqm4)
  LIB_DIR     := $(LIBS)/pqm4
  ADAPTER_SRC := adapter_pqm4.c
  LIB_SRC     :=
  LIB_CFLAGS  :=
else ifeq ($(LIB),wolfcrypt)
  # The E2 client's wolfSSL tree and configuration (firmware/e2_client/user_settings.h through
  # wolfcrypt/user_settings.h). firmware/e2_client is never on the include path: it holds E2's own
  # user_settings.h, and every unit must see the overlay. e2_alloc.c (E2's counting allocator) is
  # compiled from there as an extra library unit.
  CRYPTO      ?= asm
  ifeq ($(filter $(CRYPTO),asm generic),)
    $(error CRYPTO=$(CRYPTO) is not one of: asm generic)
  endif
  LIB_DIR     := $(LIBS)/wolfssl
  ADAPTER_SRC := adapter_wolfcrypt.c
  LIB_SRC     := $(filter-out $(LIB_DIR)/wolfcrypt/src/misc.c,$(wildcard $(LIB_DIR)/wolfcrypt/src/*.c))
  LIB_EXTRA_SRC := $(ROOT)/firmware/e2_client/e2_alloc.c
  LIB_CFLAGS  := -DWOLFSSL_USER_SETTINGS -isystem $(HERE)/wolfcrypt -isystem $(LIB_DIR) \
                 -DWOLFCRYPT_IMPL=\"wolfcrypt_$(CRYPTO)\" $(if $(filter asm,$(CRYPTO)),-DE2_CRYPTO_ASM)
  LIB_WARN    := -std=gnu99 -w
  # Host link: drop what the harness never calls (asn.c's certificate code refers to TLS symbols), as the
  # board link always does.
  HOST_LIB_OPT := -ffunction-sections -fdata-sections
  HOST_LDFLAGS := -Wl,--gc-sections
  LIB_ASM_SRC := $(if $(filter asm,$(CRYPTO)),$(wildcard $(LIB_DIR)/wolfcrypt/src/port/arm/thumb2-*.S))
  ifeq ($(CRYPTO),asm)
    HOST_REFUSED := LIB=wolfcrypt CRYPTO=asm is Thumb-2 assembly; the host build is CRYPTO=generic, as the E2 client's
  endif
else ifeq ($(LIB),libcrux)
  # The C code libcrux's release ships, portable implementations, compiled as shipped (libs/libcrux is
  # never modified): ML-KEM-768/1024 from libcrux-ml-kem/extracts/c/generated (C), ML-DSA-65 from
  # libcrux-ml-dsa/cg (header-only, C++ syntax, wrapped by libcrux/mldsa65_glue.cc). The other sets have
  # no C in the release. One family per build: each extraction carries its own SHA-3.
  LIB_DIR     := $(LIBS)/libcrux
  ADAPTER_SRC := adapter_libcrux.c
  LCX_KEM     := $(LIB_DIR)/libcrux-ml-kem/extracts/c/generated
  LCX_DSA     := $(LIB_DIR)/libcrux-ml-dsa/cg
  ifeq ($(MLKEM_SET)$(MLDSA_SET),)
    $(error LIB=libcrux: ALGS has no ML-KEM or ML-DSA set)
  endif
  ifneq ($(and $(MLKEM_SET),$(MLDSA_SET)),)
    $(error LIB=libcrux builds one family; ALGS has both: $(ALGS))
  endif
  ifneq ($(MLKEM_SET),)
    LIB_SRC    := $(addprefix $(LCX_KEM)/,libcrux_core.c libcrux_sha3_portable.c libcrux_mlkem_portable.c \
                  libcrux_mlkem768_portable.c libcrux_mlkem1024_portable.c)
    LIB_CFLAGS := -DLIBCRUX_FAMILY_KEM $(foreach n,$(MLKEM_SET),-DLIBCRUX_ML_KEM_$(n)) -D_DEFAULT_SOURCE -isystem $(LCX_KEM) -isystem $(LCX_KEM)/internal \
                  -isystem $(LCX_KEM)/karamel/include -isystem $(LCX_KEM)/karamel/krmllib/dist/minimal
  else
    LIB_SRC    :=
    LIB_CXX_SRC := $(HERE)/libcrux/mldsa65_glue.cc
    LIB_CFLAGS := -DLIBCRUX_FAMILY_DSA
    LIB_CXXFLAGS := -std=gnu++17 -fno-exceptions -fno-rtti -I$(HERE)/libcrux -isystem $(LCX_DSA) \
                    -isystem $(LCX_DSA)/internal -isystem $(LCX_DSA)/karamel
  endif
  LIB_WARN    := -std=gnu11 -w
  # LCX_OPT=Os: the labelled size build (impl libcrux_os). libcrux's own C build documents -O3 (Release) and
  # -Og (Debug) only; -Os goes on the library objects alone, after the harness's -O3, so the harness is unchanged.
  LCX_OPT     ?= O3
  ifeq ($(LCX_OPT),Os)
    LIB_BOARD_OPT := -Os
    LIB_CFLAGS    += -DLIBCRUX_IMPL=\"libcrux_os\"
    LIB_CXXFLAGS  += -DLIBCRUX_IMPL=\"libcrux_os\"
  else ifneq ($(LCX_OPT),O3)
    $(error LCX_OPT=$(LCX_OPT): O3 (default) or Os)
  endif
else ifeq ($(LIB),frodokem)
  # FrodoKEM's reference implementation, microsoft/PQCrypto-LWEKE (MIT; libs/ never modified). Upstream's
  # own build options for ARM: _FAST_GENERIC_ (portable C; its Makefile's choice for ARCH=ARM), SHAKE128
  # for A (_SHAKE128_FOR_A_), NIX. frodokem/frodokem_unit.c includes the set's unit (frodo640.c, efrodo976.c,
  # ...) as upstream compiles it, gives the library its own randombytes (frodokem_randombytes: upstream's
  # takes an unsigned long long length) and exposes eFrodoKEM's keypair and encaps, which upstream keeps
  # static behind crypto_kem_keypair_enc. util.c and fips202.c are separate units, as upstream builds them.
  # One set per build: every set's unit defines the same global symbols (CDF_TABLE, frodo_mul_*).
  LIB_DIR     := $(LIBS)/PQCrypto-LWEKE
  ADAPTER_SRC := adapter_frodokem.c
  ifneq ($(words $(ALGS)),1)
    $(error LIB=frodokem builds one parameter set; ALGS has: $(ALGS))
  endif
  ifeq ($(filter $(ALGS),$(FRODO_ALGS)),)
    $(error LIB=frodokem provides $(FRODO_ALGS), not $(ALGS))
  endif
  FRODO_EPHEMERAL := $(if $(filter eFrodoKEM-%,$(ALGS)),1,0)
  FRODO_VARIANT   := $(if $(filter 1,$(FRODO_EPHEMERAL)),eFrodoKEM,FrodoKEM)
  FRODO_SET       := $(word 2,$(subst -, ,$(strip $(ALGS))))
  LIB_SRC     := $(LIB_DIR)/$(FRODO_VARIANT)/src/util.c $(LIB_DIR)/common/sha3/fips202.c
  LIB_EXTRA_SRC := $(HERE)/frodokem/frodokem_unit.c
  # The harness buffers hold the largest set (FrodoKEM-976: pk 15,632, sk 31,296, ct 15,792 B) in every
  # FrodoKEM image, so the four images' RAM layout differs only in the library's code.
  LIB_CFLAGS  := -I$(LIB_DIR)/$(FRODO_VARIANT)/src -include $(HERE)/frodokem/frodokem_target.h \
                 -DNIX -D_FAST_GENERIC_ -D_SHAKE128_FOR_A_ \
                 -DFRODOKEM_SET=$(FRODO_SET) -DFRODOKEM_EPHEMERAL=$(FRODO_EPHEMERAL) \
                 -DBENCH_MAX_PK=15632u -DBENCH_MAX_SK=31296u -DBENCH_MAX_CT=15792u
  LIB_WARN    := -std=gnu11 -Wall -Wno-unused-function
  # FRODO_PROF=1: the matrix-routine profile image (impl fast_generic_prof), never an E1 measurement image.
  # The library unit and fips202.c are compiled -finstrument-functions (FRODO_INSTR_<source file>, used by
  # the library rules below); frodokem/frodokem_prof.c times the four matrix routines and KeccakF1600.
  ifeq ($(FRODO_PROF),1)
    LIB_EXTRA_SRC += $(HERE)/frodokem/frodokem_prof.c
    LIB_CFLAGS    += -DFRODOKEM_PROF -I$(HERE)
    FRODO_INSTR_frodokem_unit.c := -finstrument-functions
    FRODO_INSTR_fips202.c       := -finstrument-functions
  endif
endif

ifndef LIB_COMMIT
  LIB_COMMIT := $(shell git -C $(LIB_DIR) rev-parse --short=12 HEAD 2>/dev/null || echo unknown)
endif
ADAPTER_DEF := -DCRYPTO_ADAPTER_$(shell echo $(LIB) | tr a-z A-Z) -DCRYPTO_LIB_COMMIT=\"$(LIB_COMMIT)\"

# ---------------------------------------------------------------------------
# Host target
# ---------------------------------------------------------------------------
HOST_CC     ?= cc
HOST_OPT    ?= -O2
HOST_BUILD  := $(ROOT)/build/harness/host-$(LIB)$(ALGS_VARIANT)$(if $(filter 1,$(FRODO_PROF)),-prof)$(if $(T1_SRC),-t1tab$(shell sha256sum $(T1_SRC) | cut -c1-8))
HOST_BIN    := $(HOST_BUILD)/harness_host
HOST_DEFS   := -include $(HOST_BUILD)/fw_commit.h -DBENCH_STACK_PAINT_BYTES=262144u $(if $(T1_SRC),-DT1_TABLE)

HOST_HARNESS_OBJ := $(addprefix $(HOST_BUILD)/harness/,$(HARNESS_SRC:.c=.o) $(ADAPTER_SRC:.c=.o) kat.o platform_host.o main_host.o)
HOST_LIB_OBJ     := $(if $(T1_SRC),$(HOST_BUILD)/t1/t1_inputs.o) $(patsubst $(LIBS)/%.c,$(HOST_BUILD)/libs/%.o,$(LIB_SRC)) \
                    $(patsubst $(ROOT)/%.c,$(HOST_BUILD)/extra/%.o,$(LIB_EXTRA_SRC)) \
                    $(patsubst $(ROOT)/%.cc,$(HOST_BUILD)/extra/%.o,$(LIB_CXX_SRC))
HOST_CXX    ?= c++

.PHONY: replay all host run test clean help FORCE
all: host

host: $(HOST_BIN)
	@echo "built $(HOST_BIN)  (LIB=$(LIB) $(LIB_COMMIT), fw $(FW_COMMIT))"

run: $(HOST_BIN)
	$(HOST_BIN)

# ML-DSA signing attempts by replay (replay/mldsa_attempts.c), one set per
# build: make replay ALGS=ML-DSA-44  ->  build/harness/replay-ml-dsa-44/mldsa_attempts
# (or REPLAY_SET=44, which ignores ALGS). Host only; the board build is untouched.
REPLAY_SET   ?= $(patsubst ML-DSA-%,%,$(filter ML-DSA-%,$(ALGS)))
REPLAY_BUILD := $(ROOT)/build/harness/replay-ml-dsa-$(REPLAY_SET)
REPLAY_BIN   := $(REPLAY_BUILD)/mldsa_attempts
REPLAY_FLAGS := -I$(HERE) -I$(HERE)/replay -I$(LIBS)/mldsa-native/mldsa -DMLD_CONFIG_PARAMETER_SET=$(REPLAY_SET) \
                -DMLD_CONFIG_NAMESPACE_PREFIX=mldsa$(REPLAY_SET) -DMLD_CONFIG_FILE='"mldsa_attempts_config.h"'

replay: $(REPLAY_BIN)
	@echo "built $(REPLAY_BIN)  (mldsa-native $$(git -C $(LIBS)/mldsa-native rev-parse --short=12 HEAD))"

$(REPLAY_BIN): $(HERE)/replay/mldsa_attempts.c $(HERE)/replay/mldsa_attempts_config.h $(HERE)/bench_rng.c \
               $(HERE)/bench_rng.h $(HERE)/bench.h FORCE
	$(if $(filter 1,$(words $(REPLAY_SET))),,$(error make replay needs one ML-DSA set: ALGS=ML-DSA-<44|65|87> or REPLAY_SET))
	@mkdir -p $(REPLAY_BUILD)
	$(Q)$(HOST_CC) $(HOST_OPT) $(REPLAY_FLAGS) -c -o $(REPLAY_BUILD)/mldsa_native.o $(LIBS)/mldsa-native/mldsa/mldsa_native.c $(LIB_WARN)
	$(Q)$(HOST_CC) $(HOST_OPT) $(HARNESS_CFLAGS) $(REPLAY_FLAGS) -o $@ $(HERE)/replay/mldsa_attempts.c $(HERE)/bench_rng.c \
	    $(REPLAY_BUILD)/mldsa_native.o

$(HOST_BUILD)/t1/t1_inputs.o: $(T1_SRC)
	@mkdir -p $(dir $@)
	$(Q)$(HOST_CC) $(HOST_OPT) $(HARNESS_CFLAGS) -c -o $@ $<

$(HOST_BIN): $(HOST_HARNESS_OBJ) $(HOST_LIB_OBJ)
	$(if $(HOST_REFUSED),$(error $(HOST_REFUSED)))
	$(Q)$(HOST_CC) $(HOST_OPT) $(HOST_LDFLAGS) -o $@ $^

$(HOST_BUILD)/harness/%.o: $(HERE)/%.c $(wildcard $(HERE)/*.h) $(HOST_BUILD)/fw_commit.h
	$(if $(HOST_REFUSED),$(error $(HOST_REFUSED)))
	@mkdir -p $(dir $@)
	$(Q)$(HOST_CC) $(HOST_OPT) $(HARNESS_CFLAGS) $(HOST_DEFS) $(ADAPTER_DEF) $(LIB_CFLAGS) -c -o $@ $<

$(HOST_BUILD)/libs/%.o: $(LIBS)/%.c
	@mkdir -p $(dir $@)
	$(Q)$(HOST_CC) $(HOST_OPT) $(HOST_LIB_OPT) $(LIB_WARN) $(LIB_CFLAGS) $(FRODO_INSTR_$(notdir $<)) -c -o $@ $<

$(HOST_BUILD)/extra/%.o: $(ROOT)/%.c $(wildcard $(HERE)/frodokem/*.h)
	@mkdir -p $(dir $@)
	$(Q)$(HOST_CC) $(HOST_OPT) $(HOST_LIB_OPT) $(LIB_WARN) $(LIB_CFLAGS) $(FRODO_INSTR_$(notdir $<)) -c -o $@ $<

# Library C++ (libcrux's ML-DSA extraction): freestanding in use, no exceptions or RTTI.
$(HOST_BUILD)/extra/%.o: $(ROOT)/%.cc $(wildcard $(HERE)/libcrux/*.h)
	@mkdir -p $(dir $@)
	$(Q)$(HOST_CXX) $(HOST_OPT) -w $(LIB_CXXFLAGS) -c -o $@ $<

# The repo commit goes into the CSV `fw` column. The header is rewritten only
# when the commit changes, so that is also the only time the harness rebuilds.
$(HOST_BUILD)/fw_commit.h: FORCE
	@mkdir -p $(dir $@)
	@echo '#define BENCH_FW_COMMIT "$(FW_COMMIT)"' > $@.tmp
	@cmp -s $@.tmp $@ || mv $@.tmp $@
	@rm -f $@.tmp

FORCE:

# ---------------------------------------------------------------------------
# Host unit tests (no crypto library linked)
# ---------------------------------------------------------------------------
TEST_BUILD := $(ROOT)/build/harness/test
TESTS      := test_slip test_bench test_counter test_trng_suite test_trng_ack test_v1_suite test_t1_suite test_l552_check

test: $(addprefix $(TEST_BUILD)/,$(TESTS))
	$(Q)for t in $^; do $$t || exit 1; done

$(TEST_BUILD)/test_slip: $(HERE)/tests/test_slip.c $(HERE)/slip.c $(HERE)/slip.h
	@mkdir -p $(dir $@)
	$(Q)$(HOST_CC) $(HOST_OPT) $(HARNESS_CFLAGS) -I$(HERE) -o $@ $(HERE)/tests/test_slip.c $(HERE)/slip.c

$(TEST_BUILD)/test_bench: $(HERE)/tests/test_bench.c $(HERE)/bench.c $(HERE)/slip.c $(HERE)/platform_host.c $(wildcard $(HERE)/*.h)
	@mkdir -p $(dir $@)
	$(Q)$(HOST_CC) $(HOST_OPT) $(HARNESS_CFLAGS) -I$(HERE) -DBENCH_STACK_PAINT_BYTES=65536u -o $@ \
		$(HERE)/tests/test_bench.c $(HERE)/bench.c $(HERE)/slip.c $(HERE)/platform_host.c

# trng_suite.c against a scripted generator that enforces bench_trng.h's call order (R1).
$(TEST_BUILD)/test_trng_suite: $(HERE)/tests/test_trng_suite.c $(HERE)/trng_suite.c $(HERE)/bench.c $(HERE)/slip.c $(HERE)/platform_host.c $(wildcard $(HERE)/*.h)
	@mkdir -p $(dir $@)
	$(Q)$(HOST_CC) $(HOST_OPT) $(HARNESS_CFLAGS) -I$(HERE) -DBENCH_STACK_PAINT_BYTES=65536u -o $@ \
		$(HERE)/tests/test_trng_suite.c $(HERE)/trng_suite.c $(HERE)/bench.c $(HERE)/slip.c $(HERE)/platform_host.c

$(TEST_BUILD)/test_trng_ack: $(HERE)/tests/test_trng_ack.c $(HERE)/trng_suite.c $(HERE)/bench.c $(HERE)/slip.c $(HERE)/platform_host.c $(wildcard $(HERE)/*.h)
	@mkdir -p $(dir $@)
	$(Q)$(HOST_CC) $(HOST_OPT) $(HARNESS_CFLAGS) -I$(HERE) -DBENCH_STACK_PAINT_BYTES=65536u -DBENCH_RNG_ACK=1 -DBENCH_RNG_ROW_GAP_MS=2u -o $@ \
		$(HERE)/tests/test_trng_ack.c $(HERE)/trng_suite.c $(HERE)/bench.c $(HERE)/slip.c $(HERE)/platform_host.c

$(TEST_BUILD)/test_l552_check: $(HERE)/tests/test_l552_check.c $(ROOT)/firmware/l552zeq/trng_check.h
	@mkdir -p $(dir $@)
	$(Q)$(HOST_CC) $(HOST_OPT) $(HARNESS_CFLAGS) -o $@ $(HERE)/tests/test_l552_check.c

$(TEST_BUILD)/test_v1_suite: $(HERE)/tests/test_v1_suite.c $(HERE)/v1_suite.c $(HERE)/crypto_iface.c $(HERE)/bench.c $(HERE)/slip.c $(HERE)/platform_host.c $(wildcard $(HERE)/*.h)
	@mkdir -p $(dir $@)
	$(Q)$(HOST_CC) $(HOST_OPT) $(HARNESS_CFLAGS) -I$(HERE) -DBENCH_STACK_PAINT_BYTES=65536u -o $@ \
		$(HERE)/tests/test_v1_suite.c $(HERE)/v1_suite.c $(HERE)/crypto_iface.c $(HERE)/bench.c $(HERE)/slip.c $(HERE)/platform_host.c

$(TEST_BUILD)/test_t1_suite: $(HERE)/tests/test_t1_suite.c $(HERE)/t1_suite.c $(HERE)/crypto_iface.c $(HERE)/bench.c $(HERE)/bench_rng.c $(HERE)/slip.c $(HERE)/platform_host.c $(wildcard $(HERE)/*.h)
	@mkdir -p $(dir $@)
	$(Q)$(HOST_CC) $(HOST_OPT) $(HARNESS_CFLAGS) -I$(HERE) -DBENCH_STACK_PAINT_BYTES=65536u -o $@ \
		$(HERE)/tests/test_t1_suite.c $(HERE)/t1_suite.c $(HERE)/crypto_iface.c $(HERE)/bench.c $(HERE)/bench_rng.c $(HERE)/slip.c $(HERE)/platform_host.c

# bench.c with a simulated 32-bit counter in place of DWT->CYCCNT (wrap tests).
$(TEST_BUILD)/test_counter: $(HERE)/tests/test_counter.c $(HERE)/bench.c $(HERE)/slip.c $(HERE)/platform_host.c $(wildcard $(HERE)/*.h)
	@mkdir -p $(dir $@)
	$(Q)$(HOST_CC) $(HOST_OPT) $(HARNESS_CFLAGS) -I$(HERE) -DBENCH_COUNTER_SIM -DBENCH_STACK_PAINT_BYTES=4096u -o $@ \
		$(HERE)/tests/test_counter.c $(HERE)/bench.c $(HERE)/slip.c $(HERE)/platform_host.c

# ---------------------------------------------------------------------------
# Boards. Each implemented board has firmware/<board>/ with startup.c,
# platform.c (bench_platform.h) and <board>.ld.
#
#   make BOARD=l4r5zi LIB=pqclean          build (also: make LIB=pqclean l4r5zi)
#   make BOARD=l4r5zi LIB=pqclean flash    program it with OpenOCD
#   make BOARD=l4r5zi LIB=pqclean ITERATIONS=100 SEED=1 MSG_BYTES=32 SLIP=0
#   make BOARD=l4r5zi LIB=pqclean FIPS202=pqm4      diagnostic: pqm4's Keccak
#   make BOARD=l4r5zi LIB=mldsa_native ALGS=ML-DSA-87   another parameter set
#   make BOARD=l4r5zi LIB=... elf-path     print the ELF path for these settings
#   make BOARD=l4r5zi CLOCK_CHECK=1        clock-check image instead of the suite
#   make BOARD=l4r5zi LIB=... KAT=1        known-answer self-test image (kat.c; KAT_VECTORS=10 seeds)
#   make BOARD=l552zeq CLOCK=nominal       110 MHz instead of the 20 MHz reference
#   make BOARD=l552zeq CLOCK=hsi16         16 MHz from HSI16, PLL off (idle-floor check)
#   make BOARD=l552zeq STLINK_SERIAL=...   flash: pick one ST-LINK when several are attached
#   make BOARD=l552zeq UART=ftdi           data link on USART2 (PD5/PD6) to the FTDI Friend
#   make BOARD=l552zeq IDLE_MS=3000        idle 3 s after the header (PPK2 idle current)
#
# CLOCK=ref (default) is 20 MHz with 0 flash wait states on every STM32
# board (pqm4's CLOCK_BENCHMARK on the L4R5ZI), so cycle counts compare
# across boards. CLOCK=nominal is the board's rated maximum (l552zeq only).
#
# UART=vcp (default) is LPUART1 to the ST-LINK virtual COM port; UART=ftdi
# is the board's header UART to the FTDI Friend (l552zeq: USART2, PD5/PD6;
# docs/wiring_l552zeq.md). Same baud and framing either way.
#
# Flags follow pqm4's benchmark builds so cycle counts are comparable: -O3,
# -ffreestanding, library code in gnu99, full newlib (nosys.specs, not nano).
# ---------------------------------------------------------------------------
BOARDS_IMPLEMENTED := l4r5zi l552zeq pico2 pico2_rv
BOARDS_PLANNED     :=

ARM_GCC_DIR ?= $(firstword $(dir $(wildcard /opt/arm-gnu-toolchain-13.3.rel1/bin/arm-none-eabi-gcc)))
CROSS       ?= $(ARM_GCC_DIR)arm-none-eabi-

BOARD_l4r5zi_CPU := -mcpu=cortex-m4 -mthumb -mfloat-abi=hard -mfpu=fpv4-sp-d16
BOARD_l552zeq_CPU := -mcpu=cortex-m33 -mthumb -mfloat-abi=hard -mfpu=fpv5-sp-d16
# Raspberry Pi Pico 2 (RP2350, 2026-11-05, compile-only: docs/pico2_bringup.md): pico2 = a Cortex-M33 core (FPv5-SP,
# DSP; built as the L552), pico2_rv = a Hazard3 core (RV32IMAC + Zba/Zbb/Zbs/Zbkb, the RP2350 Datasheet's Hazard3
# ISA; the custom Xh3 extensions unused) with the pinned xPack RISC-V GCC (D6).
BOARD_pico2_CPU    := -mcpu=cortex-m33 -mthumb -mfloat-abi=hard -mfpu=fpv5-sp-d16
BOARD_pico2_rv_CPU := -march=rv32imac_zicsr_zifencei_zba_zbb_zbs_zbkb -mabi=ilp32
# Stack painted per measurement; must fit inside each board's stack region.
BOARD_l4r5zi_STACK := 131072u
BOARD_l552zeq_STACK := 131072u
BOARD_pico2_STACK  := 131072u
BOARD_pico2_rv_STACK := 131072u
BOARD_l4r5zi_OPENOCD_TARGET  := target/stm32l4x.cfg
BOARD_l552zeq_OPENOCD_TARGET := target/stm32l5x.cfg
# SYSCLK per CLOCK= value; an empty one is not supported on that board.
BOARD_l4r5zi_HZ_ref      := 20000000
BOARD_l552zeq_HZ_ref     := 20000000
BOARD_l552zeq_HZ_nominal := 110000000
BOARD_l552zeq_HZ_hsi16   := 16000000
BOARD_pico2_HZ_ref         := 20000000
BOARD_pico2_HZ_nominal     := 150000000
BOARD_pico2_rv_HZ_ref      := 20000000
BOARD_pico2_rv_HZ_nominal  := 150000000
# Data links per UART= value.
BOARD_l4r5zi_UARTS  := vcp
BOARD_l552zeq_UARTS := vcp ftdi
BOARD_pico2_UARTS    := ftdi
BOARD_pico2_rv_UARTS := ftdi

# The options: included at the top (see there).
# Removed at the clean-up (2026-11-30; tag pre-cleanup-2026-12 has them, LAB_NOTEBOOK.md lists the runs that used them):
# RNG_HOLD_ROWS, RNG_DISCARD_FIRST, RNG_NO_TRIGGER, RNG_STREAM_MEASURE, RNG_STREAM_REENABLE, the RP2350 diagnostics of
# 2026-11-24/25. Given one, make refuses (below).

ifneq ($(BOARD),)
ifeq ($(filter $(BOARD),$(BOARDS_IMPLEMENTED) $(BOARDS_PLANNED)),)
$(error BOARD=$(BOARD) is not one of: $(BOARDS_IMPLEMENTED) $(BOARDS_PLANNED))
endif
.DEFAULT_GOAL := board
endif

ifeq ($(FIPS202),pqm4)
  ifneq ($(LIB),pqclean)
    $(error FIPS202=pqm4 only applies to LIB=pqclean)
  endif
  # Cross-validation build: PQClean's scheme code with pqm4's Keccak (mupq
  # fips202.c + the Cortex-M4 assembly permutation), i.e. what pqm4 runs as
  # "clean". Rows say impl=pqclean_m4keccak.
  # Read from libs/pqm4, compiled out of tree.
  BOARD_LIB_SRC    := $(filter-out $(LIB_DIR)/common/fips202.c,$(LIB_SRC)) \
                      $(LIBS)/pqm4/mupq/common/fips202.c $(LIBS)/pqm4/common/keccakf1600.S
  BOARD_LIB_CFLAGS := -I$(LIB_DIR) -I$(LIBS)/pqm4/mupq/common -I$(LIB_DIR)/common \
                      $(foreach a,$(ALGS),-DPQCLEAN_$(subst -,_,$(a)))
  BOARD_IMPL_DEF   := -DPQCLEAN_IMPL_TAG=\"pqclean_m4keccak\"
  BOARD_VARIANT    := -pqm4keccak
else ifeq ($(FIPS202),pqclean)
  BOARD_LIB_SRC    := $(LIB_SRC)
  BOARD_LIB_CFLAGS := $(LIB_CFLAGS)
  BOARD_IMPL_DEF   :=
  BOARD_VARIANT    :=
else
  $(error FIPS202=$(FIPS202) is not one of: pqclean pqm4)
endif
ifneq ($(BOARD),)
  BOARD_HZ := $(BOARD_$(BOARD)_HZ_$(CLOCK))
  ifeq ($(BOARD_HZ),)
    $(error CLOCK=$(CLOCK) is not supported on BOARD=$(BOARD))
  endif
  ifeq ($(filter $(UART),$(BOARD_$(BOARD)_UARTS)),)
    $(error UART=$(UART) is not supported on BOARD=$(BOARD) (supported: $(BOARD_$(BOARD)_UARTS)))
  endif
endif
BOARD_VARIANT := $(BOARD_VARIANT)$(ALGS_VARIANT)
ifneq ($(CLOCK),ref)
  BOARD_VARIANT := $(BOARD_VARIANT)-$(CLOCK)
endif
ifneq ($(UART),vcp)
  BOARD_VARIANT := $(BOARD_VARIANT)-$(UART)
endif
ifeq ($(LIB),wolfcrypt)
  BOARD_VARIANT := $(BOARD_VARIANT)-$(CRYPTO)
  BOARD_LIB_SRC += $(LIB_ASM_SRC)
  # WOLFSSL_SMALL_STACK keeps wolfCrypt's stack near 1.3 KiB and puts its temporaries on the heap (up to
  # 130 KB, ML-DSA-87 sign). The default 128 KiB painted region (144 KiB reserve, sized for PQClean's
  # ML-DSA-87 stack) leaves the L552 too little heap, so wolfcrypt paints 4 KiB with an 8 KiB reserve
  # on both boards (its deepest painted stack is under 1 KiB); a deeper stack would still show as
  # stack_saturated. Larger reserves were not enough on the L552: newlib's arena fragments under the
  # 130 KB ML-DSA-87 signature peak, and from the second signature on MEMORY_E (32 / 48 KiB: KAT,
  # fw 3d6df3cf; 16 / 24 KiB: the measurement suite, wc_smoke at 309c6ab; both ledgered).
  BOARD_$(BOARD)_STACK := 4096u
  BOARD_LDFLAGS := -Wl,--defsym=_min_stack_bytes=8192
endif
ifeq ($(LIB)-$(LCX_OPT),libcrux-Os)
  BOARD_VARIANT := $(BOARD_VARIANT)-os
endif
ifeq ($(LIB)-$(if $(MLDSA_SET),dsa),libcrux-dsa)
  # libcrux's ML-DSA-65 extraction keeps its polynomial vectors on the stack (host peaks at -O2: keygen
  # 140 KB, sign 223 KB, verify 112 KB; at -O3 sign saturated a 224 KiB painted region on both boards,
  # lcx_smoke 2026-10-27). L4R5 (640 KiB SRAM): 376 KiB painted, 384 KiB reserve (SRAM3). L552 (256 KiB SRAM,
  # ~239 KB above .bss): 228 KiB painted, 232 KiB reserve, the most it holds; a deeper operation is
  # recorded as unsupported (stack exceeds the painted region).
  ifeq ($(BOARD),l4r5zi)
    # 376 KiB painted, 384 KiB reserve: the whole of SRAM3 (stage 15: one SRAM region; was 384 / 392 KiB,
    # whose last 8 KiB of reserve lay in SRAM2, never reached: deepest measured frame 233 KB).
    BOARD_$(BOARD)_STACK := 385024u
    BOARD_LDFLAGS := -Wl,--defsym=_min_stack_bytes=393216
  else
    BOARD_$(BOARD)_STACK := 233472u
    BOARD_LDFLAGS := -Wl,--defsym=_min_stack_bytes=237568
  endif
endif
ifeq ($(LIB),frodokem)
  # FrodoKEM keeps its matrices on the stack: host peaks at -O2 (2026-10-28) keygen / encaps / decaps
  # 36,864 / 62,592 / 83,232 B (640) and 55,728 / 95,568 / 126,960 B (976), the last within 4 KiB of the
  # default 128 KiB painted region. Both boards paint 160 KiB with a 168 KiB reserve; the L552 image's
  # .bss (74,240 B, the harness buffers sized for FrodoKEM-976) leaves 187,876 B above it.
  BOARD_$(BOARD)_STACK := 163840u
  BOARD_LDFLAGS := -Wl,--defsym=_min_stack_bytes=172032
endif
ifeq ($(CLOCK_CHECK),1)
  BOARD_VARIANT := $(BOARD_VARIANT)-clockcheck
endif
# KAT=1: the known-answer self-test image (kat.c, docs/ONBOARDING.md), not a measurement.
ifeq ($(KAT),1)
  BOARD_VARIANT := $(BOARD_VARIANT)-kat
endif
ifeq ($(RNG),1)
  # the board's sources' directory, as BOARD_DIR below (pico2_rv builds from firmware/pico2)
  RNG_BOARD_DIR := firmware/$(if $(filter pico2_rv,$(BOARD)),pico2,$(BOARD))
  ifeq ($(wildcard $(ROOT)/$(RNG_BOARD_DIR)/trng.c),)
    $(error RNG=1: $(RNG_BOARD_DIR)/trng.c does not exist yet)
  endif
  # TRNG_CONFIG names a configuration of the L552's RNG (RM0438 Table 223); the L4R5's has none (RM0432 chapter 32)
  ifeq ($(BOARD),l552zeq)
    ifeq ($(filter $(TRNG_CONFIG),A B C),)
      $(error TRNG_CONFIG=$(TRNG_CONFIG) is not one of: A B C)
    endif
    BOARD_VARIANT := $(BOARD_VARIANT)-rng$(TRNG_CONFIG)$(if $(filter-out 0,$(RNG_STREAM_BYTES)),-stream)$(if $(filter-out 0,$(RNG_IDLE)),-idle$(RNG_IDLE)t$(RNG_IDLE_TICKS))$(if $(filter 1,$(RNG_RESET)),-reset)$(if $(filter-out all,$(RNG_TRIGGER_OPS)),-trig$(subst +,_,$(subst rng_,,$(RNG_TRIGGER_OPS))))
  else
    ifneq ($(origin TRNG_CONFIG),file)
      $(error TRNG_CONFIG applies to BOARD=l552zeq only; $(BOARD)'s generator has one configuration)
    endif
    BOARD_VARIANT := $(BOARD_VARIANT)-rng$(if $(filter-out 0,$(RNG_STREAM_BYTES)),-stream)$(if $(filter-out 0,$(RNG_IDLE)),-idle$(RNG_IDLE)t$(RNG_IDLE_TICKS))$(if $(filter 1,$(RNG_RESET)),-reset)$(if $(filter-out all,$(RNG_TRIGGER_OPS)),-trig$(subst +,_,$(subst rng_,,$(RNG_TRIGGER_OPS))))
  endif
endif
ifeq ($(FRODO_PROF),1)
  BOARD_VARIANT := $(BOARD_VARIANT)-prof
endif
ifneq ($(BAUD),)
  BOARD_VARIANT := $(BOARD_VARIANT)-b$(BAUD)
endif
# Stack placement (stage 15, 2026-10-29): data on the stack costs less in the L552's SRAM1 than in its
# SRAM2 (KeccakF1600 16,086 against ~20,430 cycles per permutation, campaign frodo_prof_sp), so every
# measurement image puts its whole stack reserve in one SRAM region, recorded in the run manifest
# (stack_region). L552: STACK_REGION=sram1 (default; l552zeq.ld puts the reserve at the bottom of SRAM1) or
# top (the layout before the policy: the first 64 KiB of stack in SRAM2, deeper frames in SRAM1; for paired
# comparisons and old-row reproduction only). L4R5: the stack sits at the top of SRAM3 (384 KiB) in its
# only layout, STACK_REGION=sram3.
ifeq ($(BOARD),l552zeq)
  STACK_REGION ?= sram1
  ifeq ($(STACK_REGION),sram1)
    BOARD_LDFLAGS += -Wl,--defsym=_stack_low=1
  else ifneq ($(STACK_REGION),top)
    $(error BOARD=l552zeq: STACK_REGION is sram1 (default) or top, not $(STACK_REGION))
  endif
  BOARD_VARIANT := $(BOARD_VARIANT)-stk$(STACK_REGION)
else ifeq ($(BOARD),l4r5zi)
  # sram1 (default from 2026-10-30, the policy: the fastest region, l4r5_stack: 11-13 % below SRAM3): the
  # whole reserve at the bottom of SRAM1. sram3: the stack at the top of SRAM3, the layout of every L4R5 run
  # before and of pqm4's own benchmark (the pqm4 agreement check runs labelled sram3). sram2: the placement
  # test only; it holds 64 KiB, so it paints 56 KiB (a deeper operation reads stack_saturated).
  STACK_REGION ?= sram1
  ifeq ($(STACK_REGION),sram1)
    BOARD_LDFLAGS += -Wl,--defsym=_stack_low=1
  else ifeq ($(STACK_REGION),sram2)
    BOARD_$(BOARD)_STACK := 57344u
    BOARD_LDFLAGS := $(filter-out -Wl$(comma)--defsym=_min_stack_bytes=%,$(BOARD_LDFLAGS)) \
                     -Wl,--defsym=_min_stack_bytes=65536 -Wl,--defsym=_stack_sram2=1
  else ifneq ($(STACK_REGION),sram3)
    $(error BOARD=l4r5zi: STACK_REGION is sram3 (default), sram1 or sram2, not $(STACK_REGION))
  endif
  ifneq ($(STACK_REGION),sram3)
    BOARD_VARIANT := $(BOARD_VARIANT)-stk$(STACK_REGION)
  endif
else ifneq ($(filter pico2 pico2_rv,$(BOARD)),)
  # Pico 2 (B1, 2026-11-05; docs/pico2_bringup.md section 1): sram4_7 (the default, the policy: B1's pico2_stack
  # measured it 4.2-5.0 % faster on the M33 and 2.4-3.8 % on Hazard3 than sram0_3, paired) puts the whole reserve at
  # the bottom of SRAM4-7 with code, data and .bss in SRAM0-3; sram0_3, the reserve at the bottom of SRAM0-3 below the
  # code (the layout before the policy; paired comparisons only, and the XIP=1 layout's only one).
  STACK_REGION ?= $(if $(filter 1,$(XIP)),sram0_3,sram4_7)
  ifeq ($(STACK_REGION),sram4_7)
    ifeq ($(XIP),1)
      $(error BOARD=$(BOARD): STACK_REGION=sram4_7 is for the SRAM layout, not XIP=1)
    endif
    BOARD_LDFLAGS += -Wl,--defsym=_stack_sram4_7=1
  else ifeq ($(STACK_REGION),sram0_3)
    ifneq ($(XIP),1)
      BOARD_VARIANT := $(BOARD_VARIANT)-stk$(STACK_REGION)
    endif
  else
    $(error BOARD=$(BOARD): STACK_REGION is sram4_7 (default) or sram0_3, not $(STACK_REGION))
  endif
  # CODE_REGION (B1's extra arm, 2026-11-05): sram0_3 (default) or sram4_7, where code, data, .bss and the heap go.
  CODE_REGION ?= sram0_3
  ifeq ($(CODE_REGION),sram4_7)
    ifeq ($(XIP),1)
      $(error BOARD=$(BOARD): CODE_REGION is for the SRAM layout, not XIP=1)
    endif
    BOARD_LDFLAGS += -Wl,--defsym=_code_sram4_7=1
    BOARD_VARIANT := $(BOARD_VARIANT)-code$(CODE_REGION)
  else ifneq ($(CODE_REGION),sram0_3)
    $(error BOARD=$(BOARD): CODE_REGION is sram0_3 (default) or sram4_7, not $(CODE_REGION))
  endif
endif

BOARD_OPENOCD := -f interface/stlink.cfg $(if $(STLINK_SERIAL),-c "adapter serial $(STLINK_SERIAL)") \
                 -f $(BOARD_$(BOARD)_OPENOCD_TARGET)

BOARD_DIR   := $(ROOT)/firmware/$(if $(filter pico2_rv,$(BOARD)),pico2,$(BOARD))
# Pico 2: one port directory for both cores; the SRAM layout, or the labelled XIP one (XIP=1); pico-sdk's register
# and boot-block headers (libs/pico-sdk, pinned; no SDK runtime); the RISC-V GCC (pinned xPack 15.2.0-1).
ifneq ($(filter pico2 pico2_rv,$(BOARD)),)
  BOARD_LD := $(BOARD_DIR)/pico2$(if $(filter 1,$(XIP)),_xip).ld
  BOARD_VARIANT := $(BOARD_VARIANT)$(if $(filter 1,$(XIP)),-xip)
  PICO_SDK := $(LIBS)/pico-sdk
  BOARD_PICO_INC := -I$(PICO_SDK)/src/rp2350/hardware_regs/include -I$(PICO_SDK)/src/common/boot_picobin_headers/include
  BOARD_UF2_FAMILY := $(if $(filter pico2_rv,$(BOARD)),rp2350-riscv,rp2350-arm-s)
  # the SRAM layout runs code from RAM by design (copied there at reset): its RAM segment is RWX
  BOARD_LDFLAGS += $(if $(filter 1,$(XIP)),,-Wl,--no-warn-rwx-segments)
else
  BOARD_LD := $(BOARD_DIR)/$(BOARD).ld
endif
ifeq ($(BOARD),pico2_rv)
  RISCV_GCC_DIR ?= $(firstword $(dir $(wildcard $(HOME)/toolchains/xpack-riscv-none-elf-gcc-15.2.0-1/bin/riscv-none-elf-gcc)))
  CROSS := $(RISCV_GCC_DIR)riscv-none-elf-
endif
ifneq ($(T1_SRC),)
  ifeq ($(wildcard $(T1_SRC)),)
    $(error T1_SRC=$(T1_SRC) does not exist (orchestrator/t1_inputs.py writes it))
  endif
  T1_SRC_SHA := $(shell sha256sum $(T1_SRC) | cut -c1-8)
endif
$(foreach o,RNG_HOLD_ROWS RNG_DISCARD_FIRST RNG_NO_TRIGGER RNG_STREAM_MEASURE RNG_STREAM_REENABLE,\
  $(if $(filter-out 0,$(strip $($(o)))),$(error $(o) was removed at the clean-up (2026-11-30); build the runs that used it at their own commit (tag pre-cleanup-2026-12 has it))))
ifneq ($(RNG_ROW_GAP_MS),0)
  BOARD_VARIANT := $(BOARD_VARIANT)-gap$(RNG_ROW_GAP_MS)
endif
ifeq ($(RNG_ACK),1)
  ifeq ($(filter $(BOARD),pico2 l552zeq),)
    $(error RNG_ACK=1 needs a board with a receive path on its data link (bench_platform_read): pico2, l552zeq)
  endif
  BOARD_VARIANT := $(BOARD_VARIANT)-ack
endif
# a Pico RNG image with another SAMPLE_CNT1: its own build directory
ifneq ($(filter pico2 pico2_rv,$(BOARD)),)
  ifneq ($(strip $(TRNG_SAMPLE_CNT1)),25)
    BOARD_VARIANT := $(BOARD_VARIANT)-sc$(strip $(TRNG_SAMPLE_CNT1))
  endif
endif
# T1 images: their own build directory per test, count and seed
ifeq ($(T1),1)
  ifneq ($(words $(ALGS)),1)
    $(error T1=1 times one set: ALGS has $(words $(ALGS)))
  endif
  ifeq ($(filter $(T1_TEST),kem_ct kem_key dsa_msg dsa_key kem_rej kem_null_ff kem_null_rr kem_ct_f2 kem_rej_b0 kem_rej_bl kem_rej_otherkey kem_rej_b0_f2 dsa_msg_f2 dsa_key_f2 dsa_null_ff dsa_null_rr),)
    $(error T1_TEST=$(T1_TEST) is not one of: kem_ct kem_key dsa_msg dsa_key kem_rej kem_null_ff kem_null_rr kem_ct_f2 kem_rej_b0 kem_rej_bl kem_rej_otherkey kem_rej_b0_f2 dsa_msg_f2 dsa_key_f2 dsa_null_ff dsa_null_rr)
  endif
  BOARD_VARIANT := $(BOARD_VARIANT)-t1_$(T1_TEST)-n$(T1_N)-s$(T1_SEED)$(if $(T1_SRC),-tab$(T1_SRC_SHA))
endif
# V1 images: their own build directory per generated source and first test (set before BOARD_BUILD)
ifeq ($(V1),1)
  ifeq ($(wildcard $(V1_SRC)),)
    $(error V1=1: V1_SRC=$(V1_SRC) does not exist (orchestrator/v1_vectors.py writes it))
  endif
  V1_SRC_SHA := $(shell sha256sum $(V1_SRC) | cut -c1-8)
  BOARD_VARIANT := $(BOARD_VARIANT)-v1_$(V1_SRC_SHA)-f$(V1_FIRST)
endif
BOARD_BUILD := $(ROOT)/build/harness/$(BOARD)-$(LIB)$(BOARD_VARIANT)
BOARD_ELF   := $(BOARD_BUILD)/harness_$(BOARD).elf
BOARD_CPU   := $(BOARD_$(BOARD)_CPU)
BOARD_DEFS  := -include $(BOARD_BUILD)/fw_commit.h -include $(BOARD_BUILD)/board_config.h -include $(BOARD_BUILD)/build_id.h
BOARD_CC    := $(CROSS)gcc
# Source paths in the image and its debug info relative to the checkout (__FILE__ in asserts, DWARF): no
# absolute build path in the bytes, the release's build_path kind (orchestrator/release.py; the decision of 2026-11-16).
# -ffile-prefix-map implies -fdebug-prefix-map and -fmacro-prefix-map (GCC 8 and later).
PREFIX_MAP := -ffile-prefix-map=$(ROOT)/=
BOARD_COMMON := $(BOARD_OPT) $(BOARD_CPU) -ffreestanding -fno-common -ffunction-sections -fdata-sections -g3 $(PREFIX_MAP)

BOARD_HARNESS_OBJ := $(addprefix $(BOARD_BUILD)/harness/,$(HARNESS_SRC:.c=.o) $(ADAPTER_SRC:.c=.o) main_board.o \
                       $(if $(filter 1,$(KAT)),kat.o) $(if $(filter 1,$(RNG)),trng_suite.o) \
                       $(if $(filter 1,$(V1)),v1_suite.o)) \
                     $(if $(filter 1,$(V1)),$(BOARD_BUILD)/v1/v1_vectors.o) \
                     $(if $(T1_SRC),$(BOARD_BUILD)/t1/t1_inputs.o) \
                     $(BOARD_BUILD)/board/startup.o $(BOARD_BUILD)/board/platform.o $(BOARD_EXTRA_OBJ) \
                     $(if $(filter 1,$(RNG)),$(or $(BOARD_TRNG_OBJ),$(BOARD_BUILD)/board/trng.o))
BOARD_LIB_OBJ     := $(patsubst $(LIBS)/%,$(BOARD_BUILD)/libs/%.o,$(BOARD_LIB_SRC)) \
                     $(patsubst $(ROOT)/%.c,$(BOARD_BUILD)/extra/%.o,$(LIB_EXTRA_SRC)) \
                     $(patsubst $(ROOT)/%.cc,$(BOARD_BUILD)/extra/%.o,$(LIB_CXX_SRC))
# Library code: its own conventions, without -Werror (wolfcrypt: as the E2 client builds wolfSSL).
BOARD_LIB_WARN    := $(if $(filter wolfcrypt,$(LIB)),-std=gnu99 -w,$(if $(filter libcrux,$(LIB)),-std=gnu11 -w,$(if \
                       $(filter frodokem,$(LIB)),-std=gnu11 -Wall -Wno-unused-function,-std=gnu99 -Wall -Wno-unused-function)))

.PHONY: board flash elf-path $(BOARDS_IMPLEMENTED) $(BOARDS_PLANNED)

elf-path:
	@echo $(BOARD_ELF)

board: $(BOARD_ELF)
	$(Q)$(CROSS)size $<
	@echo "built $(BOARD_ELF)  (LIB=$(LIB) $(LIB_COMMIT), fw $(FW_COMMIT), $(BOARD_OPT), CLOCK=$(CLOCK) $(BOARD_HZ) Hz, UART=$(UART), IDLE_MS=$(IDLE_MS), ITERATIONS=$(ITERATIONS) SEED=$(SEED) FIPS202=$(FIPS202) ALGS=$(ALGS))"

$(BOARD_ELF): $(BOARD_HARNESS_OBJ) $(BOARD_LIB_OBJ) $(BOARD_LIB_ARCHIVE) $(BOARD_LD)
	$(Q)$(BOARD_CC) $(BOARD_CPU) -nostartfiles --specs=nosys.specs -T$(BOARD_LD) $(BOARD_LDFLAGS) \
		-Wl,--gc-sections -Wl,-Map=$(BOARD_BUILD)/harness_$(BOARD).map -o $@ $(BOARD_HARNESS_OBJ) $(BOARD_LIB_OBJ) \
		$(BOARD_LIB_ARCHIVE)
	$(Q)$(CROSS)objcopy -O ihex $@ $(@:.elf=.hex)
	$(if $(and $(BOARD_UF2_FAMILY),$(shell command -v picotool)),$(Q)picotool uf2 convert --quiet $@ $(@:.elf=.uf2) --family $(BOARD_UF2_FAMILY))

$(BOARD_BUILD)/harness/%.o: $(HERE)/%.c $(wildcard $(HERE)/*.h) $(BOARD_BUILD)/fw_commit.h $(BOARD_BUILD)/board_config.h $(BOARD_BUILD)/build_id.h
	@mkdir -p $(dir $@)
	$(Q)$(BOARD_CC) $(BOARD_COMMON) $(HARNESS_CFLAGS) $(BOARD_DEFS) $(ADAPTER_DEF) $(BOARD_IMPL_DEF) $(BOARD_LIB_CFLAGS) -c -o $@ $<

# V1's generated vectors (data only): with the harness's headers and defines.
$(BOARD_BUILD)/t1/t1_inputs.o: $(T1_SRC) $(BOARD_BUILD)/board_config.h
	@mkdir -p $(dir $@)
	$(Q)$(BOARD_CC) $(BOARD_COMMON) $(HARNESS_CFLAGS) -I$(HERE) $(BOARD_DEFS) -c -o $@ $<

$(BOARD_BUILD)/v1/v1_vectors.o: $(V1_SRC) $(HERE)/v1_suite.h $(BOARD_BUILD)/board_config.h
	@mkdir -p $(dir $@)
	$(Q)$(BOARD_CC) $(BOARD_COMMON) $(HARNESS_CFLAGS) -I$(HERE) $(BOARD_DEFS) -c -o $@ $<


$(BOARD_BUILD)/board/%.o: $(BOARD_DIR)/%.c $(wildcard $(HERE)/*.h) $(BOARD_BUILD)/board_config.h $(BOARD_BUILD)/build_id.h
	@mkdir -p $(dir $@)
	$(Q)$(BOARD_CC) $(BOARD_COMMON) $(HARNESS_CFLAGS) -I$(HERE) $(BOARD_PICO_INC) $(BOARD_DEFS) -c -o $@ $<

$(BOARD_BUILD)/libs/%.c.o: $(LIBS)/%.c $(BOARD_BUILD)/board_config.h
	@mkdir -p $(dir $@)
	$(Q)$(BOARD_CC) $(BOARD_COMMON) $(LIB_BOARD_OPT) $(BOARD_LIB_WARN) $(BOARD_LIB_CFLAGS) $(FRODO_INSTR_$(notdir $<)) -c -o $@ $<

$(BOARD_BUILD)/extra/%.o: $(ROOT)/%.c $(BOARD_BUILD)/board_config.h $(wildcard $(HERE)/frodokem/*.h)
	@mkdir -p $(dir $@)
	$(Q)$(BOARD_CC) $(BOARD_COMMON) $(BOARD_LIB_WARN) $(BOARD_LIB_CFLAGS) $(FRODO_INSTR_$(notdir $<)) -c -o $@ $<

# libcrux's ML-DSA C++: newlib is not a platform karamel's endianness.h knows (libcrux/endian_shim.h);
# hosted (no -ffreestanding), so <stdlib.h> declares the malloc its glue names.
$(BOARD_BUILD)/extra/%.o: $(ROOT)/%.cc $(BOARD_BUILD)/board_config.h $(wildcard $(HERE)/libcrux/*.h)
	@mkdir -p $(dir $@)
	$(Q)$(CROSS)g++ $(filter-out -ffreestanding,$(BOARD_COMMON)) $(LIB_BOARD_OPT) -w -include $(HERE)/libcrux/endian_shim.h $(LIB_CXXFLAGS) -c -o $@ $<

# Assembly gets the library's defines too (wolfSSL's Thumb-2 .S include its settings).
$(BOARD_BUILD)/libs/%.S.o: $(LIBS)/%.S
	@mkdir -p $(dir $@)
	$(Q)$(BOARD_CC) $(BOARD_CPU) $(BOARD_LIB_CFLAGS) -c -o $@ $<

# Run parameters are compiled in; the header changes (and the harness
# rebuilds) only when one of them does.
$(BOARD_BUILD)/board_config.h: FORCE
	@mkdir -p $(dir $@)
	@{ echo '#define BENCH_STACK_PAINT_BYTES $(BOARD_$(BOARD)_STACK)'; \
	   echo '#define BENCH_BOARD_ITERATIONS $(ITERATIONS)u'; \
	   echo '#define BENCH_BOARD_SEED $(SEED)u'; \
	   echo '#define BENCH_BOARD_MSG_BYTES $(MSG_BYTES)u'; \
	   echo '#define BENCH_BOARD_SLIP $(SLIP)'; \
	   echo '#define BENCH_BOARD_ALGS $(foreach a,$(ALGS),"$(a)",)'; \
	   echo '#define BENCH_CLOCK_CHECK_CYCLES $(BOARD_HZ)u'; \
	   echo '#define BENCH_BOARD_HZ $(BOARD_HZ)u'; \
	   echo '#define BENCH_BOARD_IDLE_MS $(IDLE_MS)u'; \
	   if [ "$(CLOCK)" = nominal ]; then echo '#define BENCH_CLOCK_NOMINAL 1'; fi; \
	   if [ "$(CLOCK)" = hsi16 ]; then echo '#define BENCH_CLOCK_HSI16 1'; fi; \
	   if [ "$(UART)" = ftdi ]; then echo '#define BENCH_UART_FTDI 1'; fi; \
	   if [ "$(CLOCK_CHECK)" = 1 ]; then echo '#define BENCH_CLOCK_CHECK 1'; fi; \
	   if [ "$(KAT)" = 1 ]; then echo '#define BENCH_KAT 1'; echo '#define BENCH_KAT_VECTORS $(KAT_VECTORS)u'; fi; \
	   if [ "$(V1)" = 1 ]; then echo '#define BENCH_V1 1'; echo '#define V1_FIRST $(V1_FIRST)u'; fi; \
	   if [ -n "$(T1_SRC)" ]; then echo '#define T1_TABLE 1'; fi; \
	   if [ "$(T1)" = 1 ]; then echo '#define BENCH_T1 1'; echo '#define BENCH_T1_ALG "$(strip $(ALGS))"'; \
	     echo '#define BENCH_T1_TEST "$(T1_TEST)"'; echo '#define BENCH_T1_N $(T1_N)u'; echo '#define BENCH_T1_SEED $(T1_SEED)u'; fi; \
	   if [ "$(RNG)" = 1 ]; then echo '#define BENCH_RNG 1'; \
	     if [ "$(BOARD)" = l552zeq ]; then echo '#define TRNG_CONFIG_$(TRNG_CONFIG) 1'; fi; \
	     if [ "$(BOARD)" = pico2 ] || [ "$(BOARD)" = pico2_rv ]; then echo '#define BENCH_TRNG_SAMPLE_CNT1 $(TRNG_SAMPLE_CNT1)'; fi; \
	     echo '#define BENCH_RNG_ACK $(RNG_ACK)'; echo '#define BENCH_RNG_ROW_GAP_MS $(RNG_ROW_GAP_MS)u'; \
	     echo '#define BENCH_RNG_STARTUP $(RNG_STARTUP)u'; echo '#define BENCH_RNG_STREAM_BYTES $(RNG_STREAM_BYTES)u'; \
	     echo '#define BENCH_RNG_IDLE $(RNG_IDLE)'; echo '#define BENCH_RNG_RESET $(RNG_RESET)'; $(foreach o,$(subst +, ,$(RNG_TRIGGER_OPS)),echo '#define BENCH_RNG_TRIG_$(o) 1';) echo '#define BENCH_RNG_IDLE_TICKS $(RNG_IDLE_TICKS)u'; fi; \
	   if [ -n "$(BAUD)" ]; then echo '#define BENCH_UART_BAUD $(BAUD)u'; fi; } > $@.tmp
	@cmp -s $@.tmp $@ || mv $@.tmp $@
	@rm -f $@.tmp

# A start marker unique to the build (the decision of 2026-11-18): 16 hex digits of the SHA-256 of the
# board, the variant, the firmware commit and board_config.h. The RNG image prints "#start,<id>" as its first line, and
# the parsers read from the marker of the image the manifest names (scripts/e1_harness.sh rng: manifest --build-id).
$(BOARD_BUILD)/build_id.h: $(BOARD_BUILD)/fw_commit.h $(BOARD_BUILD)/board_config.h
	@{ echo '$(BOARD) $(LIB)$(BOARD_VARIANT)'; cat $(BOARD_BUILD)/fw_commit.h $(BOARD_BUILD)/board_config.h; } \
	   | sha256sum | cut -c1-16 | sed 's/.*/#define BENCH_BUILD_ID "&"/' > $@.tmp
	@cmp -s $@.tmp $@ || mv $@.tmp $@
	@rm -f $@.tmp

$(BOARD_BUILD)/fw_commit.h: FORCE
	@mkdir -p $(dir $@)
	@echo '#define BENCH_FW_COMMIT "$(FW_COMMIT)"' > $@.tmp
	@cmp -s $@.tmp $@ || mv $@.tmp $@
	@rm -f $@.tmp

flash: $(BOARD_ELF)
	openocd $(BOARD_OPENOCD) -c "program $(BOARD_ELF) verify reset exit"

$(BOARDS_IMPLEMENTED):
	$(MAKE) -f $(HERE)/Makefile BOARD=$@ LIB=$(LIB) CLOCK=$(CLOCK) UART=$(UART) ALGS="$(ALGS)" board

$(BOARDS_PLANNED):
	@echo "board '$@' (LIB=$(LIB)): not implemented yet."
	@echo "  needs firmware/$@/ with startup.c, platform.c (bench_platform.h) and $@.ld."
	@echo "  planned flags: $(CROSS)gcc $(BOARD_$@_CPU) -DBENCH_STACK_PAINT_BYTES=$(BOARD_$@_STACK)"
	@exit 1

clean:
	rm -rf $(ROOT)/build/harness

help:
	@sed -n '2,16p' $(HERE)/Makefile | sed 's/^# \{0,1\}//'
