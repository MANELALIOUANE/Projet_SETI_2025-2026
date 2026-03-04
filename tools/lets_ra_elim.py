import argparse
import re
from pathlib import Path

def main():
    ap = argparse.ArgumentParser(description="Replace stack save/restore of ra with register moves (memory-less).")
    ap.add_argument("input", help="input .s")
    ap.add_argument("output", help="output .s")
    ap.add_argument("--link-reg", default="s11", help="register used to save/restore ra (default: s11)")
    args = ap.parse_args()

    inp = Path(args.input)
    outp = Path(args.output)
    link = args.link_reg

    lines = inp.read_text().splitlines(True)

    removed_sp = 0
    replaced_ra = 0
    replaced_s0 = 0

    # Patterns we target
    # Typical:
    #   addi sp, sp, -16
    #   sw ra, 12(sp)
    #   lw ra, 12(sp)
    #   addi sp, sp, 16
    #
    # We only rewrite the ra save/restore.
    # Optionally we can comment-out the stack frame if it's only used for ra/s0.
    #
    # For now: safe rewrite of ra stores/loads to mv.

    new_lines = []
    for ln in lines:
        # Replace store/load ra to/from stack
        if re.search(r'^\s*sw\s+ra,\s*\d+\(sp\)', ln):
            new_lines.append(f"\tmv\t{link}, ra\t\t# ra-elim: {ln}")
            replaced_ra += 1
            continue
        if re.search(r'^\s*lw\s+ra,\s*\d+\(sp\)', ln):
            new_lines.append(f"\tmv\tra, {link}\t\t# ra-elim: {ln}")
            replaced_ra += 1
            continue

        # Optional: If you want later to also eliminate s0 save/restore,
        # keep as-is for now (safer).
        new_lines.append(ln)

    outp.write_text("".join(new_lines))

    print(f"Written: {outp}")
    print(f"Replaced ra stack save/restore: {replaced_ra}")

if __name__ == "__main__":
    main()