# ground/e4_sign: the E4 vector generator (host). make -C ground/e4_sign; then
#   build/ground/e4_sign/e4_sign ground/e4_vectors [seed]
ROOT  := $(abspath $(dir $(lastword $(MAKEFILE_LIST)))/../..)
HERE  := $(ROOT)/ground/e4_sign
OUT   := $(ROOT)/build/ground/e4_sign
WOLF  := $(ROOT)/libs/wolfssl
MLDSA := $(ROOT)/libs/mldsa-native/mldsa
SLH   := $(ROOT)/libs/slhdsa-c
CC    ?= cc
CFLAGS := -O2 -g -ffunction-sections -fdata-sections -DWOLFSSL_USER_SETTINGS -I$(HERE) -I$(WOLF) \
          -I$(MLDSA) -DMLD_CONFIG_PARAMETER_SET=44 -DMLD_CONFIG_NAMESPACE_PREFIX=mldsa44 -DMLD_CONFIG_NO_RANDOMIZED_API \
          -I$(SLH)
WOLF_SRC := $(filter-out $(WOLF)/wolfcrypt/src/misc.c,$(wildcard $(WOLF)/wolfcrypt/src/*.c))
SLH_SRC  := $(filter-out %/cbmc.c,$(wildcard $(SLH)/*.c))
OBJ := $(patsubst $(WOLF)/%.c,$(OUT)/wolf/%.o,$(WOLF_SRC)) $(patsubst $(SLH)/%.c,$(OUT)/slh/%.o,$(SLH_SRC)) \
       $(OUT)/mldsa_native.o $(OUT)/e4_sign.o

$(OUT)/e4_sign: $(OBJ)
	$(CC) -Wl,--gc-sections -o $@ $^ -lm
	@echo "built $@ (wolfssl $$(git -C $(WOLF) rev-parse --short=12 HEAD), mldsa-native $$(git -C $(ROOT)/libs/mldsa-native rev-parse --short=12 HEAD), slhdsa-c $$(git -C $(SLH) rev-parse --short=12 HEAD))"
$(OUT)/wolf/%.o: $(WOLF)/%.c $(HERE)/user_settings.h
	@mkdir -p $(dir $@)
	$(CC) $(CFLAGS) -w -c -o $@ $<
$(OUT)/slh/%.o: $(SLH)/%.c
	@mkdir -p $(dir $@)
	$(CC) -O2 -I$(SLH) -c -o $@ $<
$(OUT)/mldsa_native.o: $(MLDSA)/mldsa_native.c
	@mkdir -p $(dir $@)
	$(CC) $(CFLAGS) -c -o $@ $<
$(OUT)/e4_sign.o: $(HERE)/e4_sign.c $(HERE)/user_settings.h
	@mkdir -p $(dir $@)
	$(CC) $(CFLAGS) -Wall -Wextra -c -o $@ $<
.PHONY: clean
clean:
	rm -rf $(OUT)
