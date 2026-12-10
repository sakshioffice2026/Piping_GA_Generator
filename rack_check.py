"""
rack_check.py - READ-ONLY. Shows what the PIPE RACK parts look like
(sizes, triangles, feature edges, edge lengths).

Run (PowerShell, from D:\\Piping_GA_Generator):
    python rack_check.py "D:\\path\\to\\model.fbx"

Saved to: output\\rack_check.txt
"""

import os
import sys

import numpy as np

from fbx_loader import FBXLoader
from geometry_engine import feature_edges


def main():
    if len(sys.argv) < 2:
        print('Usage: python rack_check.py "path\\to\\model.fbx"')
        sys.exit(1)

    model = FBXLoader().load(sys.argv[1])
    rack = model.get_line("PIPE RACK")
    if rack is None:
        print("PIPE RACK not found in model.lines")
        sys.exit(1)

    out = []

    def say(text=""):
        print(text)
        out.append(text)

    say(f"unit_meters = {model.unit_meters}")
    say(f"rack parts  = {len(rack.parts)}")
    say("")
    say(f"{'#':>4} {'component':22} {'verts':>6} {'uniq':>6} {'tris':>6} "
        f"{'edges':>6} {'size X':>9} {'size Y':>9} {'size Z':>9} "
        f"{'minLen':>8} {'maxLen':>9}")
    say("-" * 118)

    big = 0
    tiny = 0
    zero_edge_parts = 0
    max_dims = []

    for i, part in enumerate(rack.parts):
        v = part.vertices
        size = v.max(axis=0) - v.min(axis=0)
        uniq = len(np.unique(np.round(v, 3), axis=0))
        e = feature_edges(v, part.triangles, 30.0)

        if len(e):
            lens = np.linalg.norm(v[e[:, 0]] - v[e[:, 1]], axis=1)
            mn, mx = lens.min(), lens.max()
        else:
            mn = mx = 0.0
            zero_edge_parts += 1

        dim = float(size.max())
        max_dims.append(dim)
        if dim >= 500:
            big += 1
        if dim < 50:
            tiny += 1

        if i < 15:
            say(f"{i:4} {part.component[:22]:22} {len(v):6} {uniq:6} "
                f"{len(part.triangles):6} {len(e):6} "
                f"{size[0]:9.1f} {size[1]:9.1f} {size[2]:9.1f} "
                f"{mn:8.1f} {mx:9.1f}")

    md = np.array(max_dims)
    say("")
    say(f"parts with largest side >= 500 : {big}")
    say(f"parts with largest side <  50  : {tiny}")
    say(f"parts with zero feature edges  : {zero_edge_parts}")
    say(f"largest side  min / median / max : "
        f"{md.min():.1f} / {np.median(md):.1f} / {md.max():.1f}")

    os.makedirs("output", exist_ok=True)
    with open(os.path.join("output", "rack_check.txt"), "w") as f:
        f.write("\n".join(out))
    say("")
    say("Saved to output\\rack_check.txt")


if __name__ == "__main__":
    main()