
#!/usr/bin/env python3
import argparse
import re
from pathlib import Path

ADDR_SP_RE = re.compile(r'^-?\d+\(sp\)$')

def strip_comment(line: str) -> str:
    return line.split('#', 1)[0]

def normalize_ws(s: str) -> str:
    s = s.replace('\t', ' ')
    s = re.sub(r'\s+', ' ', s)
    return s.strip()

def parse_mem_op(code: str):
    """
    Parse:  sw ra, 12(sp)
    Return: ("sw", "ra", "12(sp)")
    If not matching mem op format, return None.
    """
    code = normalize_ws(code)
    if not code:
        return None
    parts = code.split(' ', 1)
    if len(parts) != 2:
        return None
    op, rest = parts[0], parts[1].strip()
    if op not in ("sw", "lw", "sd", "ld"):
        return None
    # split operands by comma
    ops = [x.strip() for x in rest.split(',')]
    if len(ops) != 2:
        return None
    reg = ops[0]
    addr = ops[1]
    return op, reg, addr

def is_addi_sp_frame(code: str) -> bool:
    # addi sp, sp, -16  OR addi sp,sp,16 etc.
    code = normalize_ws(code)
    if not code.startswith("addi "):
        return False
    # operands: addi rd, rs, imm
    after = code[5:].strip()
    ops = [x.strip() for x in after.split(',')]
    if len(ops) != 3:
        return False
    rd, rs, imm = ops
    return (rd == "sp" and rs == "sp" and re.fullmatch(r'-?\d+', imm) is not None)

def main():
    ap = argparse.ArgumentParser(description="Eliminate ra/s0 save/restore via sp using fixed register slots.")
    ap.add_argument("input_s")
    ap.add_argument("output_s")
    ap.add_argument("--ra-save", default="s11", help="register used to save ra (default s11)")
    ap.add_argument("--s0-save", default="", help="optional register used to save s0 (default empty = don't handle s0)")
    ap.add_argument("--drop-sp-frame", action="store_true", help="comment-out addi sp,sp,imm lines")
    args = ap.parse_args()

    inp = Path(args.input_s)
    outp = Path(args.output_s)

    lines = inp.read_text(encoding="utf-8", errors="replace").splitlines(True)
    out_lines = []

    rep_ra = 0
    rep_s0 = 0
    drop_sp = 0

    for line in lines:
        code_only = strip_comment(line)
        code_norm = normalize_ws(code_only)

        if args.drop_sp_frame and is_addi_sp_frame(code_only):
            out_lines.append(f"# call-save-elim: drop-sp-frame: {line}")
            drop_sp += 1
            continue

        parsed = parse_mem_op(code_only)
        if parsed:
            op, reg, addr = parsed
            # We only rewrite stack-based saves/restores via sp
            if ADDR_SP_RE.match(addr):
                if reg == "ra" and op in ("sw", "sd"):
                    out_lines.append(f"\tmv\t{args.ra_save}, ra\t\t# call-save-elim: {line}")
                    rep_ra += 1
                    continue
                if reg == "ra" and op in ("lw", "ld"):
                    out_lines.append(f"\tmv\tra, {args.ra_save}\t\t# call-save-elim: {line}")
                    rep_ra += 1
                    continue

                if args.s0_save:
                    if reg == "s0" and op in ("sw", "sd"):
                        out_lines.append(f"\tmv\t{args.s0_save}, s0\t\t# call-save-elim: {line}")
                        rep_s0 += 1
                        continue
                    if reg == "s0" and op in ("lw", "ld"):
                        out_lines.append(f"\tmv\ts0, {args.s0_save}\t\t# call-save-elim: {line}")
                        rep_s0 += 1
                        continue

        out_lines.append(line)

    outp.write_text("".join(out_lines), encoding="utf-8")
    if not outp.exists() or outp.stat().st_size == 0:
        raise SystemExit(f"ERROR: failed to write output file: {outp}")

    print(f"Written: {outp}")
    print(f"Replaced ra save/restore via sp: {rep_ra}")
    print(f"Replaced s0 save/restore via sp: {rep_s0}")
    print(f"Commented-out addi sp frame lines: {drop_sp}")

if __name__ == "__main__":
    main()
