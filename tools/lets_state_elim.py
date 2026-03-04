#!/usr/bin/env python3
import argparse, json, re
from pathlib import Path

# match %lo(x12) dans l’ASM
LO_RE = re.compile(r'%lo\((x\d+)\)')

def load_map(path: Path):
    txt = path.read_text(encoding="utf-8", errors="replace").strip()
    if not txt:
        raise SystemExit(f"ERROR: empty map file: {path}")
    data = json.loads(txt)
    # normalise keys as "xN"
    mp = {}
    for k,v in data.items():
        k = k.strip()
        if k.startswith("@"):
            k = k[1:]
        mp[k] = str(v).strip()
    return mp

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--map", dest="map_path", required=True)
    ap.add_argument("input_s", type=Path)
    ap.add_argument("output_s", type=Path)
    args = ap.parse_args()

    mp = load_map(Path(args.map_path))
    lines = args.input_s.read_text(encoding="utf-8", errors="replace").splitlines(True)

    replaced = 0
    out = []

    for line in lines:
        # ignore comment-only
        code = line.split("#",1)[0]

        # remplace lw/sw qui touchent %lo(xN)
        m = LO_RE.search(code)
        if not m:
            out.append(line)
            continue

        sym = m.group(1)  # xN
        if sym not in mp:
            out.append(line)
            continue

        target = mp[sym]  # ex: s6 OR R200 OR x200

        s = line
        stripped = line.strip()

        # cas lw reg, %lo(xN)(base)
        if stripped.startswith("lw") or stripped.startswith("ld"):
            # récupère dest entre opcode et virgule
            # ex: lw a1, %lo(x1)(a6)
            dest = stripped.split()[1].rstrip(",")
            new = f"\tmv\t{dest}, {target}\t\t# state-elim: {stripped}\n"
            out.append(new)
            replaced += 1
            continue

        # cas sw reg, %lo(xN)(base)
        if stripped.startswith("sw") or stripped.startswith("sd"):
            src = stripped.split()[1].rstrip(",")
            new = f"\tmv\t{target}, {src}\t\t# state-elim: {stripped}\n"
            out.append(new)
            replaced += 1
            continue

        out.append(line)

    args.output_s.write_text("".join(out), encoding="utf-8")
    print(f"Written: {args.output_s}")
    print(f"Replaced mapped state memory accesses: {replaced}")

if __name__ == "__main__":
    main()