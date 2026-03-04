# =========================
# Toolchain configuration
# =========================
CLANG=clang
OPT=opt
DOT=dot
LLC=llc

SYSROOT=/opt/riscv/riscv32-unknown-elf
GCC_TOOLCHAIN=/opt/riscv
TARGET=riscv32
MARCH=rv32i
LD=/opt/riscv/bin/riscv32-unknown-elf-ld

# Default C file (set from CLI: make CFILE=Foo.c ...)
CFILE ?= Convolution.c
SRC_DIR ?= src
CFILE_PATH := $(SRC_DIR)/$(CFILE)

LLFILE=$(CFILE:.c=.ll)
ASMFILE=$(CFILE:.c=.s)
EXEC=$(CFILE:.c=)

DOT_DIR=dot_files
PNG_DIR=png_files

# When building LETS, compile without main
lets: CDEFS += -DLETS_NO_MAIN

# ✅ Default to auto map so "make test" works out of the box
STATE_MAP ?= auto

# ===== Auto state map (R200+) =====
STATE_MAP_AUTO := state_map.auto.json
STATE_DETECT = python3 tools/lets_state_detect.py

# Pick which map file is actually used
ifeq ($(STATE_MAP),auto)
  STATE_MAP_USED := $(STATE_MAP_AUTO)
else
  STATE_MAP_USED := $(STATE_MAP)
endif

# Generate auto map when requested
$(STATE_MAP_AUTO): $(LLFILE) tools/lets_state_detect.py
	$(STATE_DETECT) $(LLFILE) $@ --state-base 200

# =========================
# LETS toolchain (memory-less ASM)
# =========================
LETS_STACK_ELIM = python3 tools/lets_stack_elim.py
LETS_ASM_CLEAN  = python3 tools/lets_asm_clean.py
LETS_STATE_ELIM = python3 tools/lets_state_elim.py

LETS_ASM         = $(CFILE:.c=.lets.s)
LETS_ASM_CLEANED = $(CFILE:.c=.lets.clean.s)
LETS_FINAL_ASM   = $(CFILE:.c=.final.s)

LETS_MANIFEST      = $(CFILE:.c=.manifest.json)
LETS_MANIFEST_TOOL = python3 tools/lets_manifest.py

CALLGRAPH_JSON = $(CFILE:.c=.callgraph.json)
LETS_CALLGRAPH = python3 tools/lets_callgraph.py
ENTRY ?= main

# =========================
# Default target
# =========================
all: $(EXEC) build-png

# =========================
# Build: C -> LLVM IR (.ll)
# =========================
$(LLFILE): $(CFILE_PATH)
	$(CLANG) -O2 -S -emit-llvm $(CDEFS) \
	  --sysroot=$(SYSROOT) --gcc-toolchain=$(GCC_TOOLCHAIN) \
	  --target=$(TARGET) -march=$(MARCH) $< -o $@

# =========================
# Build CFG graphs
# =========================
$(DOT_DIR):
	mkdir -p $(DOT_DIR)

build-dot: $(LLFILE) | $(DOT_DIR)
	$(OPT) -passes=dot-cfg $< -o /dev/null
	@if find . -maxdepth 1 -name "*.dot" -o -name ".*.dot" | grep -q dot; then \
		find . -maxdepth 1 -name "*.dot" -exec mv {} $(DOT_DIR)/ \; ; \
		find . -maxdepth 1 -name ".*.dot" -exec mv {} $(DOT_DIR)/ \; ; \
	else \
		echo "No .dot files generated."; \
	fi

$(PNG_DIR):
	mkdir -p $(PNG_DIR)

$(PNG_DIR)/%.png: $(DOT_DIR)/%.dot | $(PNG_DIR)
	$(DOT) -Tpng -o $@ $<

DOT_FILES := $(wildcard $(DOT_DIR)/*.dot $(DOT_DIR)/.*.dot)
PNG_FILES := $(patsubst $(DOT_DIR)/%.dot, $(PNG_DIR)/%.png, $(DOT_FILES))

build-png: build-dot $(PNG_FILES)

# =========================
# Build: LLVM IR -> ASM (.s)
# =========================
$(ASMFILE): $(LLFILE)
	$(LLC) -filetype=asm $< -o $@

# =========================
# Build: ASM -> Executable (optional host toolchain usage)
# =========================
$(EXEC): $(ASMFILE)
	$(CLANG) -g --sysroot=$(SYSROOT) --gcc-toolchain=$(GCC_TOOLCHAIN) \
	  -fuse-ld=$(LD) --target=$(TARGET) -march=$(MARCH) $< -o $@

# =========================
# LETS pipeline rules
# =========================

# 1) stack -> registers (virtual R32+), remove stack frame (locals/spills via s0)
$(LETS_ASM): $(ASMFILE) tools/lets_stack_elim.py
	$(LETS_STACK_ELIM) $< $@ --reg-base 32

# 2) remove .cfi_* and optional debug directives
$(LETS_ASM_CLEANED): $(LETS_ASM) tools/lets_asm_clean.py
	$(LETS_ASM_CLEAN) $< $@

# 3) replace state globals -> persistent registers (from STATE_MAP_USED)
$(LETS_FINAL_ASM): $(LETS_ASM_CLEANED) tools/lets_state_elim.py $(STATE_MAP_USED)
	$(LETS_STATE_ELIM) --map $(STATE_MAP_USED) $< $@

# Manifest
$(LETS_MANIFEST): $(LETS_FINAL_ASM) $(STATE_MAP_USED) tools/lets_manifest.py
	$(LETS_MANIFEST_TOOL) $(LETS_FINAL_ASM) $(STATE_MAP_USED) $(CFILE) $@

# Convenience target
lets: $(LETS_FINAL_ASM) $(LETS_MANIFEST)

# expanded reg
callgraph: $(LLFILE) tools/lets_callgraph.py
	$(LETS_CALLGRAPH) $(LLFILE) $(CALLGRAPH_JSON) --entry $(ENTRY) --allow-external
	@echo "Wrote: $(CALLGRAPH_JSON)"

# Validation target (ignore comments)
check-lets: $(LETS_FINAL_ASM)
	@echo "== Checking no stack patterns (ignoring comments) =="
	@test -z "$$(grep -nE '^[^#]*(-[0-9]+)\(s0\)|^[^#]*addi[[:space:]]+sp,[[:space:]]*sp' $(LETS_FINAL_ASM) | head)" || (echo "ERROR: stack patterns still present" && exit 1)
	@echo "== Checking no global memory x1..x4 (ignoring comments) =="
	@test -z "$$(grep -n '^[^#]*%lo(x[1-4])' $(LETS_FINAL_ASM) | head)" || (echo "ERROR: global memory access still present" && exit 1)
	@echo "== Checking no state memory ops remain for x1..x4 (ignoring comments) =="
	@test -z "$$(grep -nE '^[^#]*\b(lw|sw|ld|sd)\b.*%lo\(x[1-4]\)' $(LETS_FINAL_ASM) | head)" || (echo "ERROR: state memory op still present" && exit 1)
	@echo "OK   memory-less ASM: $(LETS_FINAL_ASM)"

# =========================
# Calls demo: save/restore ra,s0 without stack
# =========================
CALLS_DEMO = calls_demo
CALLS_LL   = $(CALLS_DEMO).ll
CALLS_S    = $(CALLS_DEMO).s
CALLS_OUT  = $(CALLS_DEMO).callsave.s

calls-demo: $(CALLS_OUT)

$(CALLS_LL): src/$(CALLS_DEMO).c
	$(CLANG) -O0 -S -emit-llvm -DLETS_NO_MAIN \
	  --sysroot=$(SYSROOT) --gcc-toolchain=$(GCC_TOOLCHAIN) \
	  --target=$(TARGET) -march=$(MARCH) $< -o $@

$(CALLS_S): $(CALLS_LL)
	$(LLC) -filetype=asm $< -o $@

$(CALLS_OUT): $(CALLS_S) tools/lets_callsave_elim.py
	python3 tools/lets_callsave_elim.py $< $@ --ra-save s11 --s0-save s10 --drop-sp-frame

check-calls: $(CALLS_OUT)
	@echo "== Checking calls-demo has no sp-memory =="
	@test -z "$$(grep -nE '^[^#]*\b(sw|lw|sd|ld)\b.*\(\s*sp\s*\)' $(CALLS_OUT) | head)" || (echo "ERROR: sp-memory still present" && exit 1)
	@echo "== Checking calls-demo still has calls/ret =="
	@test -n "$$(grep -nE '\b(call|jal|ret)\b' $(CALLS_OUT) | head)" || (echo "ERROR: no call/ret found" && exit 1)
	@echo "OK ✅ calls without stack patterns: $(CALLS_OUT)"

# =========================
# Stack demo: validate stack_elim works (test_stack.c -> test_stack.s -> test_stack.lets.s)
# =========================
STACK_DEMO = test_stack
STACK_C    = $(SRC_DIR)/$(STACK_DEMO).c
STACK_LL   = $(STACK_DEMO).ll
STACK_S    = $(STACK_DEMO).s
STACK_OUT  = $(STACK_DEMO).lets.s

stack-demo: $(STACK_OUT)

$(STACK_LL): $(STACK_C)
	$(CLANG) -O0 -S -emit-llvm -DLETS_NO_MAIN \
	  --sysroot=$(SYSROOT) --gcc-toolchain=$(GCC_TOOLCHAIN) \
	  --target=$(TARGET) -march=$(MARCH) $< -o $@

$(STACK_S): $(STACK_LL)
	$(LLC) -filetype=asm $< -o $@

$(STACK_OUT): $(STACK_S) tools/lets_stack_elim.py
	python3 tools/lets_stack_elim.py $(STACK_S) $(STACK_OUT) --reg-base 32

check-stack-demo: $(STACK_OUT)
	@echo "== Checking stack-demo has no stack frame patterns =="
	@test -z "$$(grep -nE '^[^#]*addi[[:space:]]+sp|^[^#]*-[0-9]+\(\s*s0\s*\)|^[^#]*\(\s*sp\s*\)' $(STACK_OUT) | head)" || (echo "ERROR: stack patterns still present in $(STACK_OUT)" && exit 1)
	@echo "OK ✅ stack-elim validated on: $(STACK_OUT)"

# =========================
# One-shot test target (Milestone: industrialization)
# =========================
test: check-lets check-stack-demo check-calls
	@echo "ALL TESTS PASSED "

# =========================
# Utility targets
# =========================
build-ll: $(LLFILE)
build-asm: $(ASMFILE)

clean:
	rm -f *.ll *.s *.lets.s *.lets.clean.s *.final.s *.manifest.json
	rm -f calls_demo.* test_stack.lets.s
	rm -rf $(DOT_DIR) $(PNG_DIR)

.PHONY: all build-ll build-asm build-dot build-png lets check-lets \
        calls-demo check-calls stack-demo check-stack-demo test clean callgraph