#!/usr/bin/env python3
import argparse, json, re
from pathlib import Path
from collections import defaultdict, deque

# LLVM IR patterns (simple + robust enough for our kernels)
RE_DEFINE = re.compile(r'^\s*define\b.*@([A-Za-z0-9_.$]+)\s*\(')
RE_DECLARE = re.compile(r'^\s*declare\b.*@([A-Za-z0-9_.$]+)\s*\(')
RE_CALL = re.compile(r'\bcall\b.*@([A-Za-z0-9_.$]+)\s*\(')

def load_lines(path: Path):
    return path.read_text(encoding="utf-8", errors="replace").splitlines()

def main():
    ap = argparse.ArgumentParser(description="Build callgraph + max call depth from LLVM .ll (no recursion allowed).")
    ap.add_argument("input_ll", type=Path)
    ap.add_argument("output_json", type=Path)
    ap.add_argument("--entry", default="main", help="entry function name (default: main)")
    ap.add_argument("--allow-external", action="store_true",
                    help="do not error if calls target undeclared/undefined (treat as external)")
    args = ap.parse_args()

    lines = load_lines(args.input_ll)

    defined = set()
    declared = set()
    functions_order = []

    current_fn = None
    edges = defaultdict(set)  # caller -> callees

    # Pass 1: collect defined/declared and calls within each defined function
    for line in lines:
        m = RE_DEFINE.match(line)
        if m:
            current_fn = m.group(1)
            defined.add(current_fn)
            functions_order.append(current_fn)
            continue
        m = RE_DECLARE.match(line)
        if m:
            declared.add(m.group(1))
            continue

        if current_fn is not None:
            for cm in RE_CALL.finditer(line):
                callee = cm.group(1)
                edges[current_fn].add(callee)

        # End of function in IR (rough): a line with "}" at column 0/after spaces
        if current_fn is not None and line.strip() == "}":
            current_fn = None

    # Build set of "known" functions
    known = defined | declared

    # Validate callees existence (optional)
    unknown_calls = []
    for caller, callees in edges.items():
        for callee in callees:
            if callee not in known:
                unknown_calls.append((caller, callee))
    if unknown_calls and not args.allow_external:
        msg = "ERROR: unknown callees found (use --allow-external to ignore):\n"
        msg += "\n".join([f"  {c} -> {d}" for c, d in unknown_calls[:40]])
        raise SystemExit(msg)

    # Consider unknown callees as external nodes if allowed
    if args.allow_external:
        for _, callee in unknown_calls:
            known.add(callee)
            declared.add(callee)

    # Detect recursion / cycles in callgraph among known nodes (focus on defined functions)
    # We'll detect cycles in the subgraph induced by defined functions + their callees that are defined.
    sub_edges = {f: set([g for g in edges.get(f, set()) if g in defined]) for f in defined}

    # Kahn topological sort to detect cycles
    indeg = {f: 0 for f in defined}
    for f in defined:
        for g in sub_edges.get(f, set()):
            indeg[g] += 1
    q = deque([f for f in defined if indeg[f] == 0])
    topo = []
    while q:
        u = q.popleft()
        topo.append(u)
        for v in sub_edges.get(u, set()):
            indeg[v] -= 1
            if indeg[v] == 0:
                q.append(v)
    has_cycle = (len(topo) != len(defined))

    cycle_note = None
    if has_cycle:
        # Find a simple cycle witness via DFS
        visiting = set()
        visited = set()
        parent = {}

        def dfs(u):
            visiting.add(u)
            for v in sub_edges.get(u, set()):
                if v in visiting:
                    # back-edge u->v found; reconstruct cycle
                    cyc = [v]
                    cur = u
                    while cur != v and cur in parent:
                        cyc.append(cur)
                        cur = parent[cur]
                    cyc.append(v)
                    cyc.reverse()
                    return cyc
                if v not in visited:
                    parent[v] = u
                    c = dfs(v)
                    if c:
                        return c
            visiting.remove(u)
            visited.add(u)
            return None

        witness = None
        for f in defined:
            if f not in visited:
                parent.clear()
                w = dfs(f)
                if w:
                    witness = w
                    break
        cycle_note = {"has_cycle": True, "witness_cycle": witness}
        raise SystemExit(
            "ERROR: recursion/cycle detected in callgraph (academic mode forbids recursion).\n"
            f"Cycle witness: {witness}"
        )

    # Compute max call depth from entry over defined-defined edges (DAG assumption).
    entry = args.entry
    if entry not in defined and entry in declared:
        raise SystemExit(f"ERROR: entry '{entry}' is only declared, not defined in IR.")
    if entry not in known:
        raise SystemExit(f"ERROR: entry '{entry}' not found in IR.")

    # DP on topo order (restricted to defined subgraph) to compute longest path starting at entry.
    # Depth definition: number of active frames (entry=1). Longest call chain length in frames.
    depth = {f: None for f in defined}
    # Initialize all to 0 frames; we'll compute frames count from entry reachable set.
    depth_val = {f: 0 for f in defined}
    depth_val[entry] = 1 if entry in defined else 0

    # Need topo that starts from entry-reachable; since DAG, we can process topo and relax.
    # First compute reachable from entry in defined-subgraph
    reachable = set()
    if entry in defined:
        stack = [entry]
        while stack:
            u = stack.pop()
            if u in reachable: 
                continue
            reachable.add(u)
            for v in sub_edges.get(u, set()):
                stack.append(v)

    for u in topo:
        if u not in reachable:
            continue
        for v in sub_edges.get(u, set()):
            if v in reachable:
                # v depth is max(current, u depth + 1)
                if depth_val[v] < depth_val[u] + 1:
                    depth_val[v] = depth_val[u] + 1

    max_depth = max([depth_val[f] for f in reachable], default=1)

    out = {
        "input_ll": str(args.input_ll),
        "entry": entry,
        "defined_functions": sorted(list(defined)),
        "declared_functions": sorted(list(declared - defined)),
        "call_edges": {k: sorted(list(v)) for k, v in edges.items() if k in defined},
        "defined_to_defined_edges": {k: sorted(list(v)) for k, v in sub_edges.items()},
        "recursion": {"has_cycle": False},
        "reachable_defined": sorted(list(reachable)),
        "max_call_depth_frames": int(max_depth),
        "notes": {
            "depth_definition": "max number of simultaneously active frames along any call chain from entry (entry counts as 1)",
            "academic_assumptions": ["no recursion/cycles", "static callgraph", "bounded depth"]
        }
    }

    args.output_json.write_text(json.dumps(out, indent=2), encoding="utf-8")
    print(f"Written callgraph: {args.output_json}")
    print(f"Entry: {entry}")
    print(f"Reachable defined: {len(reachable)}")
    print(f"Max call depth (frames): {max_depth}")

if __name__ == "__main__":
    main()
