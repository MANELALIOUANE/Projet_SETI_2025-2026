#!/usr/bin/env python3
import argparse, json, re
from pathlib import Path

STATE_RE = re.compile(r'^\s*@x(\d+)\s*=')

def find_state_symbols(ll_text: str):
    # détecte @x1, @x2, ... déclarés dans le .ll
    out = []
    for line in ll_text.splitlines():
        m = STATE_RE.match(line)
        if m:
            out.append("x" + m.group(1))
    # garde l'ordre + unique
    seen=set()
    uniq=[]
    for s in out:
        if s not in seen:
            seen.add(s)
            uniq.append(s)
    return uniq

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("input_ll", type=Path)
    ap.add_argument("output_map", type=Path)
    ap.add_argument("--regs", default=None,
                    help="Comma-separated regs (legacy mode), e.g. s6,s7,s8,s9")
    ap.add_argument("--state-base", type=int, default=None,
                    help="If set, map xN -> R(state_base + i). Example: --state-base 200")
    args = ap.parse_args()

    ll = args.input_ll.read_text(encoding="utf-8", errors="replace")
    syms = find_state_symbols(ll)

    if not syms:
        data = {}
        args.output_map.write_text(json.dumps(data, indent=2) + "\n")
        print("== State detect ==")
        print("Found: 0 symbols")
        print("Output:", args.output_map)
        return

    if args.state_base is not None:
        mapping = { syms[i]: f"R{args.state_base + i}" for i in range(len(syms)) }
        print("== State detect ==")
        print("Found: ", len(syms), "symbols:", ", ".join(syms))
        print("Mode:  state-base =", args.state_base)
        print("Output:", args.output_map)
    else:
        if not args.regs:
            raise SystemExit("ERROR: provide --regs or --state-base")
        regs = [r.strip() for r in args.regs.split(",") if r.strip()]
        if len(regs) < len(syms):
            raise SystemExit(f"ERROR: not enough regs provided ({len(regs)}) for {len(syms)} symbols")
        mapping = { syms[i]: regs[i] for i in range(len(syms)) }
        print("== State detect ==")
        print("Found: ", len(syms), "symbols:", ", ".join(syms))
        print("Regs:  ", len(regs), "provided (using first", len(syms), ")")
        print("Output:", args.output_map)

    args.output_map.write_text(json.dumps(mapping, indent=2) + "\n")

if __name__ == "__main__":
    main()