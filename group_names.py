"""
group_names.py - READ-ONLY. Shows what is inside one top-level group of the FBX:
how often each direct-child name occurs, and what the first few kinds contain.

Run (PowerShell, from D:\\Piping_GA_Generator):
    python group_names.py "D:\\path\\to\\model.fbx" "0"

Saved to: output\\group_names.txt
"""

import os
import sys
from collections import Counter

import ufbx

from fbx_loader import FBXLoader

TOP_KINDS = 40
DETAIL_KINDS = 6


def count_meshes_and_verts(loader, rec):
    meshes = 0
    verts = 0
    stack = [rec]
    while stack:
        r = stack.pop()
        m = r["node"].mesh
        loader._keepalive.append(m)
        if m is not None:
            meshes += 1
            verts += m.num_vertices
        stack.extend(r["kids"])
    return meshes, verts


def main():
    if len(sys.argv) < 3:
        print('Usage: python group_names.py "path\\to\\model.fbx" "GROUP NAME"')
        sys.exit(1)

    path, group_name = sys.argv[1], sys.argv[2]
    if not os.path.isfile(path):
        print(f"File not found: {path}")
        sys.exit(1)

    loader = FBXLoader()
    scene = ufbx.load_file(path)
    loader._keepalive.append(scene)
    tops = loader._build_tree(scene.root_node)["kids"]

    matches = [t for t in tops if t["name"] == group_name]
    out = []
    add = out.append
    if not matches:
        add(f"No top-level group named {group_name!r}.")
    for t in matches:
        kids = t["kids"]
        meshes, verts = count_meshes_and_verts(loader, t)
        add(f"GROUP {group_name!r}: direct children={len(kids)}  meshes below={meshes}  vertices below={verts}")
        add("")
        add("DIRECT CHILD NAMES (count)")
        add("-" * 60)
        counter = Counter(k["name"] for k in kids)
        for name, n in counter.most_common(TOP_KINDS):
            add(f"{n:6}  {name!r}")
        if len(counter) > TOP_KINDS:
            add(f"... {len(counter) - TOP_KINDS} more distinct names")
        add("")
        add("WHAT THE MOST COMMON KINDS CONTAIN (names one level down)")
        add("-" * 60)
        for name, _ in counter.most_common(DETAIL_KINDS):
            sample = next(k for k in kids if k["name"] == name)
            sub = Counter(g["name"] for g in sample["kids"])
            m, v = count_meshes_and_verts(loader, sample)
            add(f"{name!r}: first instance has meshes={m} verts={v}; children: "
                + ", ".join(f"{n}x {nm!r}" for nm, n in sub.most_common(6)))

    out_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "output")
    os.makedirs(out_dir, exist_ok=True)
    out_path = os.path.join(out_dir, "group_names.txt")
    with open(out_path, "w", encoding="utf-8") as f:
        f.write("\n".join(out))
    print("\n".join(out))
    print(f"\nSaved to: {out_path}")


if __name__ == "__main__":
    main()