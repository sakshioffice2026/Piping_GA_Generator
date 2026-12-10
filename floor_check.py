"""
floor_check.py - READ-ONLY. Lists the largest flat solids of group "0"
(candidates for the floor slab), sizes in metres.

Run (PowerShell, from D:\\Piping_GA_Generator):
    python floor_check.py "D:\\path\\to\\model.fbx"

Saved to: output\\floor_check.txt
"""

import os
import sys

import numpy as np

from fbx_loader import FBXLoader

TOP = 20


def main():
    if len(sys.argv) < 2:
        print('Usage: python floor_check.py "path\\to\\model.fbx"')
        sys.exit(1)

    model = FBXLoader().load(sys.argv[1])
    k = model.unit_meters
    parts = model.unassigned_parts

    out = []

    def say(text=""):
        print(text)
        out.append(text)

    say(f"unit_meters = {k}")
    say(f"parts in group 0 = {len(parts)}")

    rows = []
    for i, p in enumerate(parts):
        v = p.vertices
        if len(v) == 0:
            continue
        mn = v.min(axis=0) * k
        mx = v.max(axis=0) * k
        size = mx - mn
        rows.append((i, p.component, len(v), len(p.triangles), mn, mx, size))

    say("")
    say(f"TOP {TOP} BY FOOTPRINT (size X * size Y), metres")
    say(f"{'#':>5} {'component':14} {'verts':>6} {'tris':>6} "
        f"{'sizeX':>8} {'sizeY':>8} {'sizeZ':>8} {'zMin':>8} {'zMax':>8}")
    say("-" * 84)

    rows.sort(key=lambda r: r[6][0] * r[6][1], reverse=True)
    for i, comp, nv, nt, mn, mx, size in rows[:TOP]:
        say(f"{i:5} {comp[:14]:14} {nv:6} {nt:6} "
            f"{size[0]:8.2f} {size[1]:8.2f} {size[2]:8.2f} "
            f"{mn[2]:8.2f} {mx[2]:8.2f}")

    flat = [r for r in rows
            if r[6][2] < 0.5 and r[6][0] * r[6][1] > 25.0]
    say("")
    say(f"FLAT PARTS (sizeZ < 0.5 m and footprint > 25 m2): {len(flat)}")
    flat.sort(key=lambda r: r[6][0] * r[6][1], reverse=True)
    for i, comp, nv, nt, mn, mx, size in flat[:TOP]:
        say(f"{i:5} {comp[:14]:14} {nv:6} {nt:6} "
            f"{size[0]:8.2f} {size[1]:8.2f} {size[2]:8.2f} "
            f"{mn[2]:8.2f} {mx[2]:8.2f}")

    os.makedirs("output", exist_ok=True)
    with open(os.path.join("output", "floor_check.txt"), "w") as f:
        f.write("\n".join(out))
    say("")
    say("Saved to output\\floor_check.txt")


if __name__ == "__main__":
    main()
