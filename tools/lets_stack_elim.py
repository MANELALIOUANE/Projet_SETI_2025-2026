#!/usr/bin/env python3
import sys
import re
from pathlib import Path
import argparse

def main():
    ap = argparse.ArgumentParser(description="Eliminate stack slots -XX(s0) by mapping them to registers.")
    ap.add_argument("input_s", type=Path, help="Input assembly .s")
    ap.add_argument("output_s", type=Path, help="Output assembly .s")
    ap.add_argument("--reg-base", type=int, default=32,
                    help="First virtual register index for stack slots (default: 32 -> R32, R33, ...)")
    args = ap.parse_args()

    infile = args.input_s
    outfile = args.output_s
    reg_base = args.reg_base

    lines = infile.read_text(encoding="utf-8", errors="replace").splitlines(True)

    # 1) détecter les offsets stack du type -XX(s0)
    offsets = []
    for line in lines:
        m = re.search(r'(-\d+)\(s0\)', line)
        if m:
            off = m.group(1)
            if off not in offsets:
                offsets.append(off)

    # mapping stack slot -> registre virtuel Rxxx
    mapping = {off: f"R{reg_base + i}" for i, off in enumerate(offsets)}

    print("== Stack slot mapping (-XX(s0) -> reg) ==")
    for off, r in mapping.items():
        print(f"  {off}(s0) -> {r}")
    print()

    # 2) réécrire l'ASM : supprimer prologue/épilogue stack + remplacer lw/sw sur -XX(s0)
    out = []
    removed_prologue = 0
    replaced_mem = 0

    for line in lines:
        # supprimer prologue/épilogue stack frame
        if re.search(r'\baddi\s+sp,\s*sp,\s*-\d+\b', line):
            removed_prologue += 1
            continue
        if re.search(r'\baddi\s+sp,\s*sp,\s*\d+\b', line):
            removed_prologue += 1
            continue
        if "Folded Spill" in line or "Folded Reload" in line:
            removed_prologue += 1
            continue
        if re.search(r'\baddi\s+s0,\s*sp,\s*\d+\b', line):
            removed_prologue += 1
            continue

        # Remplacement lw/sw vers -XX(s0)
        m = re.search(r'(-\d+)\(s0\)', line)
        if m:
            off = m.group(1)
            reg = mapping.get(off)
            if reg:
                stripped = line.strip()

                # lw dst, -XX(s0)  -> mv dst, Rxxx
                if re.match(r'\s*lw\b', line):
                    dst = line.split()[1].rstrip(",")
                    out.append(f"\tmv\t{dst}, {reg}\t\t# stack-elim: {stripped}\n")
                    replaced_mem += 1
                    continue

                # sw src, -XX(s0) -> mv Rxxx, src
                if re.match(r'\s*sw\b', line):
                    src = line.split()[1].rstrip(",")
                    out.append(f"\tmv\t{reg}, {src}\t\t# stack-elim: {stripped}\n")
                    replaced_mem += 1
                    continue

        out.append(line)

    outfile.write_text("".join(out), encoding="utf-8")
    print(f"Written: {outfile}")
    print(f"Removed prologue/epilogue-ish lines: {removed_prologue}")
    print(f"Replaced stack lw/sw occurrences: {replaced_mem}")

if __name__ == "__main__":
    main()