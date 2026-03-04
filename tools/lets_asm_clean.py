#!/usr/bin/env python3
import sys
from pathlib import Path

def main():
    if len(sys.argv) != 3:
        print("Usage: python3 lets_asm_clean.py input.s output.s")
        sys.exit(1)

    infile = Path(sys.argv[1])
    outfile = Path(sys.argv[2])

    lines = infile.read_text().splitlines(True)

    out = []
    removed = 0

    for line in lines:
        s = line.strip()

        # Retire directives debug/unwind (non exécutées)
        if s.startswith(".cfi_"):
            removed += 1
            continue

        # Optionnel: retirer d'autres directives si tu veux un ASM minimal
        # if s.startswith(".file") or s.startswith(".loc") or s.startswith(".ident"):
        #     removed += 1
        #     continue

        out.append(line)

    outfile.write_text("".join(out))
    print(f"Written: {outfile}")
    print(f"Removed lines: {removed}")

if __name__ == "__main__":
    main()
