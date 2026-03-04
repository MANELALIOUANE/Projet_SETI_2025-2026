
import argparse
import re
from pathlib import Path

# This pass targets ABI-style save/restore to stack (sp) for call support:
#   - sw ra, off(sp) / lw ra, off(sp)
#   - sw s0, off(sp) / lw s0, off(sp)  (extendable later)
#
# It replaces them with mv to/from dedicated backup registers (configurable).
# Then it optionally removes addi sp prologue/epilogue if the function no longer
# contains any sp-based loads/stores after rewriting.

RE_ADDI_SP_ALLOC = re.compile(r'^\s*addi\s+sp,\s*sp,\s*-(\d+)\s*(#.*)?$')
RE_ADDI_SP_FREE  = re.compile(r'^\s*addi\s+sp,\s*sp,\s*(\d+)\s*(#.*)?$')

def rewrite_line(line: str, ra_save: str, s0_save: str):
    # return (new_line, did_replace)
    # ra
    if re.search(r'^\s*sw\s+ra,\s*\d+\(sp\)', line):
        return f"\tmv\t{ra_save}, ra\t\t# callsave-elim: {line}", True
    if re.search(r'^\s*lw\s+ra,\s*\d+\(sp\)', line):
        return f"\tmv\tra, {ra_save}\t\t# callsave-elim: {line}", True

    # s0
    if re.search(r'^\s*sw\s+s0,\s*\d+\(sp\)', line):
        return f"\tmv\t{s0_save}, s0\t\t# callsave-elim: {line}", True
    if re.search(r'^\s*lw\s+s0,\s*\d+\(sp\)', line):
        return f"\tmv\ts0, {s0_save}\t\t# callsave-elim: {line}", True

    return line, False

def line_has_sp_mem(line: str) -> bool:
    # detect remaining memory ops via sp ignoring comments
    if line.lstrip().startswith("#"):
        return False
    # strip trailing comment
    code = line.split("#", 1)[0]
    return bool(re.search(r'\b(sw|lw|sd|ld)\b.*\(\s*sp\s*\)', code))

def main():
    ap = argparse.ArgumentParser(description="Eliminate ABI save/restore via stack (sp) for calls (ra/s0) using regs.")
    ap.add_argument("input", help="input .s")
    ap.add_argument("output", help="output .s")
    ap.add_argument("--ra-save", default="s11", help="register used to save/restore ra (default: s11)")
    ap.add_argument("--s0-save", default="s10", help="register used to save/restore s0 (default: s10)")
    ap.add_argument("--drop-sp-frame", action="store_true",
                    help="try to remove addi sp prologue/epilogue if no sp-mem remains in each function")
    args = ap.parse_args()

    inp = Path(args.input)
    outp = Path(args.output)

    lines = inp.read_text().splitlines(True)

    replaced_ra = 0
    replaced_s0 = 0
    replaced_total = 0

    # First pass: rewrite the save/restore lines
    rewritten = []
    for ln in lines:
        new_ln, did = rewrite_line(ln, args.ra_save, args.s0_save)
        if did:
            replaced_total += 1
            if re.search(r'^\s*(sw|lw)\s+ra,\s*\d+\(sp\)', ln):
               replaced_ra += 1
            if re.search(r'^\s*(sw|lw)\s+s0,\s*\d+\(sp\)', ln):
               replaced_s0 += 1
        rewritten.append(new_ln)

    # Second pass (optional): remove sp frame alloc/free in functions that no longer use sp memory
    removed_sp = 0
    if args.drop_sp_frame:
        # We'll identify functions by labels "<name>:" and scan until a "ret" line.
        out_lines = []
        i = 0
        while i < len(rewritten):
            ln = rewritten[i]
            # naive function start detection: label at column 0 ending with ':'
            if re.match(r'^[A-Za-z_.$][\w.$]*:\s*(#.*)?$', ln):
                # find function end: next "ret" (works for your kernels)
                start = i
                end = i
                while end < len(rewritten) and not re.search(r'^\s*ret\b', rewritten[end]):
                    end += 1
                if end < len(rewritten):
                    end += 1  # include ret line

                func_block = rewritten[start:end]
                # check if any sp-mem remains
                sp_mem_left = any(line_has_sp_mem(x) for x in func_block)

                if not sp_mem_left:
                    # remove "addi sp, sp, -N" and matching "+N" inside this block
                    new_block = []
                    for x in func_block:
                        if RE_ADDI_SP_ALLOC.match(x) or RE_ADDI_SP_FREE.match(x):
                            new_block.append(f"# callsave-elim: drop sp-frame: {x}")
                            removed_sp += 1
                        else:
                            new_block.append(x)
                    out_lines.extend(new_block)
                else:
                    out_lines.extend(func_block)

                i = end
                continue

            out_lines.append(ln)
            i += 1

        rewritten = out_lines

    outp.write_text("".join(rewritten))

    print(f"Written: {outp}")
    print(f"Replaced ra save/restore via sp: {replaced_ra}")
    print(f"Replaced s0 save/restore via sp: {replaced_s0}")
    print(f"Total replacements: {replaced_total}")
    if args.drop_sp_frame:
        print(f"Commented-out addi sp frame lines: {removed_sp}")

if __name__ == "__main__":
    main()
