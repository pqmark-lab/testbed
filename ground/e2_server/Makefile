# ground/e2_server/Makefile - the E2 ground server (stage 9), host build.
#
#   make -C ground/e2_server [RETRANS_RN=3|16]    build/ground/e2_server[-rn16]/e2_server
#   make -s -C ground/e2_server [RETRANS_RN=16] bin-path
#
# wolfSSL (libs/wolfssl, never modified) is configured with CMake exactly
# as for wolfSSL's example server (scripts/e2_server.sh build: the client's
# feature set plus the server side), without examples and tests, plus two
# compile flags for every unit: the seed hook (CUSTOM_RAND_GENERATE_SEED =
# e2s_seed, e2s_seed.h; TEST ONLY) and, for RETRANS_RN=16,
# -DDTLS13_RETRANS_RN_SIZE=16. Each RETRANS_RN value has its own wolfSSL
# build tree, because the value sizes a struct inside the library.
# WOLFSSL_BASE64_ENCODE=yes is wolfSSL's default on x86-64 but not on Linux
# aarch64 (its CMake matches "arm64" only); explicit, so every ground builds
# the same options.h (docs/ground_station.md).

HERE  := $(patsubst %/,%,$(dir $(abspath $(lastword $(MAKEFILE_LIST)))))
ROOT  := $(abspath $(HERE)/../..)
WOLF  := $(ROOT)/libs/wolfssl

RETRANS_RN ?= 3
ifeq ($(filter $(RETRANS_RN),3 16 255),)
$(error RETRANS_RN=$(RETRANS_RN) is not one of: 3 16 255)
endif
SUFFIX    := $(if $(filter-out 3,$(RETRANS_RN)),-rn$(RETRANS_RN))
BUILD     := $(ROOT)/build/ground/e2_server$(SUFFIX)
WOLF_BUILD := $(ROOT)/build/ground/wolfssl$(SUFFIX)
BIN       := $(BUILD)/e2_server
LIBWOLF   := $(WOLF_BUILD)/libwolfssl.a

# The commit, always as 12 hex (not `git describe`, which returns an annotated tag's name: 2026-11-07).
FW_COMMIT   := $(shell git -C $(ROOT) rev-parse --short=12 HEAD 2>/dev/null || echo unknown)$(shell \
                 test -n "$$(git -C $(ROOT) status --porcelain --untracked-files=no 2>/dev/null)" && echo -dirty)
WOLF_COMMIT := $(shell git -C $(WOLF) rev-parse --short=12 HEAD 2>/dev/null || echo unknown)
WOLF_TAG    := $(shell git -C $(WOLF) describe --tags --exact-match 2>/dev/null || echo untagged)

# Source paths relative to the checkout, as in the board images (2026-11-16)
PREFIX_MAP := -ffile-prefix-map=$(ROOT)/=
WOLF_CFLAGS := -O2 $(PREFIX_MAP) -include $(HERE)/e2s_seed.h -DCUSTOM_RAND_GENERATE_SEED=e2s_seed \
               $(if $(filter-out 3,$(RETRANS_RN)),-DDTLS13_RETRANS_RN_SIZE=$(RETRANS_RN))
CC ?= cc
CFLAGS := -O2 -std=c99 -Wall -Wextra -Werror -Wshadow $(PREFIX_MAP)

.PHONY: all bin-path clean FORCE
all: $(BIN)
	@echo "built $(BIN)  (wolfSSL $(WOLF_TAG) $(WOLF_COMMIT), RETRANS_RN=$(RETRANS_RN), fw $(FW_COMMIT))"

bin-path:
	@echo $(BIN)

$(LIBWOLF): $(HERE)/e2s_seed.h $(HERE)/Makefile
	@mkdir -p $(WOLF_BUILD)
	cmake -S $(WOLF) -B $(WOLF_BUILD) -DCMAKE_BUILD_TYPE=Release -DBUILD_SHARED_LIBS=no \
	  -DWOLFSSL_DTLS=yes -DWOLFSSL_TLS13=yes -DWOLFSSL_DTLS13=yes -DWOLFSSL_DTLS_MTU=yes \
	  -DWOLFSSL_MLKEM=yes -DWOLFSSL_TLS_NO_MLKEM_STANDALONE=no -DWOLFSSL_PQC_HYBRIDS=yes \
	  -DWOLFSSL_MLDSA=yes -DWOLFSSL_PSK=yes -DWOLFSSL_CURVE25519=yes -DWOLFSSL_ECC=yes \
	  -DWOLFSSL_EXAMPLES=no -DWOLFSSL_CRYPT_TESTS=no \
	  -DWOLFSSL_CERTGEN=yes -DWOLFSSL_KEYGEN=yes -DWOLFSSL_CERTEXT=yes -DWOLFSSL_BASE64_ENCODE=yes \
	  -DCMAKE_C_FLAGS="$(WOLF_CFLAGS)" >$(WOLF_BUILD).cmake.log 2>&1
	cmake --build $(WOLF_BUILD) -j$$(nproc) --target wolfssl >$(WOLF_BUILD).build.log 2>&1

$(BIN): $(HERE)/e2_server.c $(HERE)/e2s_seed.h $(LIBWOLF) $(BUILD)/fw_commit.h
	@mkdir -p $(BUILD)
	$(CC) $(CFLAGS) -include $(BUILD)/fw_commit.h -DE2S_RETRANS_RN=$(RETRANS_RN) \
	  -DE2S_LIB_COMMIT=\"$(WOLF_TAG)-$(WOLF_COMMIT)\" -I$(WOLF_BUILD) -I$(WOLF) -I$(HERE) \
	  -o $@ $(HERE)/e2_server.c $(LIBWOLF) -lm -lpthread

$(BUILD)/fw_commit.h: FORCE
	@mkdir -p $(BUILD)
	@echo '#define E2S_FW_COMMIT "$(FW_COMMIT)"' > $@.tmp
	@cmp -s $@.tmp $@ || mv $@.tmp $@
	@rm -f $@.tmp

FORCE:

clean:
	rm -rf $(BUILD) $(WOLF_BUILD) $(WOLF_BUILD).cmake.log $(WOLF_BUILD).build.log
