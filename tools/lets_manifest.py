#!/usr/bin/env python3
import sys
import json
import re
from pathlib import Path

def main():
    if len(sys.argv) != 5:
        print("Usage: python3 lets_manifest.py <final.s> <state_map.json> <cfile> <out.json>")
        sys.exit(1)

    final_s = Path(sys.argv[1])
    state_map = Path(sys.argv[2])
    cfile = sys.argv[3]
    out_json = Path(sys.argv[4])

    asm = final_s.read_text()

    # Ignore comments for “forbidden pattern” checks
    asm_nocomment_lines = []
    for line in asm.splitlines():
        asm_nocomment_lines.append(line.split("#", 1)[0])
    asm_nc = "\n".join(asm_nocomment_lines)

    # Counts
    stack_elim_count = asm.count("stack-elim:")
    state_elim_count = asm.count("state-elim:")


    # Forbidden patterns (ignoring comments)
    has_sp_mem = bool(re.search(r'^\s*(lw|sw)\b.*\(\s*sp\s*\)', asm_nc, flags=re.M))
    has_s0_stack = bool(re.search(r'-\d+\(s0\)', asm_nc))
    has_x_globals = bool(re.search(r'%lo\(x[1-4]\)', asm_nc))

    mp = json.loads(state_map.read_text())

    manifest = {
        "cfile": cfile,
        "final_asm": str(final_s),
        "state_map": str(state_map),
        "state_registers": mp,
        "counts": {
            "stack_elim_replacements": stack_elim_count,
            "state_elim_replacements": state_elim_count,
        },
        "forbidden_patterns": {
            "mem_via_sp": has_sp_mem,
            "stack_slots_via_s0": has_s0_stack,
            "x1_x4_memory_access": has_x_globals
        }
    }

    out_json.write_text(json.dumps(manifest, indent=2))
    print(f"Written manifest: {out_json}")

if __name__ == "__main__":
    main()