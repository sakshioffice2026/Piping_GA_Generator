"""
list_roots.py - READ-ONLY. Lists every top-level group of the FBX with its type,
mesh count, vertex count and the names of its first children.

Run (PowerShell, from D:\\Piping_GA_Generator):
    python list_roots.py "D:\\path\\to\\model.fbx"

Saved to: output\\root_groups.txt
"""

import os
import sys

import ufbx

from inspect_fbx import collect, is_support, is_line_group

PREVIEW_CHILDREN = 6


def main():
    if len(sys.argv) < 2:
        print('Usage: python list_roots.py "path\\to\\model.fbx"')
        sys.exit(1)

    path = sys.argv[1]
    if not os.path.isfile(path):
        print(f"File not found: {path}")
        sys.exit(1)

    scene = ufbx.load_file(path)
    records, keepalive = collect(scene)

    root_of = []
    for i, r in enumerate(records):
        root_of.append(i if r["parent"] == -1 else root_of[r["parent"]])

    children = {}
    for i, r in enumerate(records):
        if r["parent"] != -1:
            children.setdefault(r["parent"], []).append(i)

    totals = {}
    for i, r in enumerate(records):
        t = totals.setdefault(root_of[i], [0, 0, 0])
        t[0] += 1
        if r["is_mesh"]:
            t[1] += 1
            t[2] += r["verts"]

    lines = []
    counts = {"LINE": 0, "SUPPORTS": 0, "OTHER": 0}
    for i, r in enumerate(records):
        if r["parent"] != -1:
            continue
        name = r["name"]
        if is_support(name):
            kind = "SUPPORTS"
        elif is_line_group(name):
            kind = "LINE"
        else:
            kind = "OTHER"
        counts[kind] += 1
        n_nodes, n_mesh, n_vert = totals[i]
        kids = [records[c]["name"] for c in children.get(i, [])]
        shown = ", ".join(repr(k) for k in kids[:PREVIEW_CHILDREN])
        more = f" ... (+{len(kids) - PREVIEW_CHILDREN})" if len(kids) > PREVIEW_CHILDREN else ""
        lines.append(f"[{kind}] {name!r}  nodes={n_nodes} meshes={n_mesh} verts={n_vert}  children: {shown}{more}")

    lines.append("")
    lines.append(f"TOP-LEVEL GROUPS: {sum(counts.values())}  "
                 f"LINE={counts['LINE']}  SUPPORTS={counts['SUPPORTS']}  OTHER={counts['OTHER']}")

    out_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "output")
    os.makedirs(out_dir, exist_ok=True)
    out_path = os.path.join(out_dir, "root_groups.txt")
    with open(out_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))

    print("\n".join(lines))
    print(f"\nSaved to: {out_path}")


if __name__ == "__main__":
    main()