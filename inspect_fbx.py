"""
inspect_fbx.py  -  READ-ONLY diagnostic for FBX piping models.

Usage (PowerShell, from D:\\Piping_GA_Generator):
    D:\\Piping_GA_Generator\\.venv\\Scripts\\python.exe inspect_fbx.py "D:\\path\\to\\model.fbx"

It does NOT change the model. It prints:
  1. scene units and axis orientation
  2. the object hierarchy (names, mesh or empty, vertex counts)
  3. detected CIP- lines and *_Support / *_Supports objects
  4. the overall world-space bounding box of the pipe meshes

The full report is also saved to:  output\\fbx_report.txt

NOTE: the ufbx Python package (0.0.5) can crash Python if the same node is
reached by different routes (scene.nodes AND .children/.parent). So this script
walks the tree ONCE from the root and copies everything it needs into plain
Python records. Keep that pattern in the real loader too.
"""

import os
import sys

import numpy as np
import ufbx

CONSOLE_TREE_LIMIT = 120   # tree lines shown on screen (the full tree goes to the file)


def is_support(name):
    n = name.lower()
    return n.endswith("_support") or n.endswith("_supports")


def is_line_group(name):
    return name.lower().startswith("cip-")


def to_world(node, mesh):
    """Mesh vertices converted to world space (N x 3 numpy array)."""
    local = np.array([(v.x, v.y, v.z) for v in mesh.vertices], dtype=float)
    m = node.geometry_to_world            # stored as 4 columns c0..c3
    c0 = np.array([m.c0.x, m.c0.y, m.c0.z])
    c1 = np.array([m.c1.x, m.c1.y, m.c1.z])
    c2 = np.array([m.c2.x, m.c2.y, m.c2.z])
    c3 = np.array([m.c3.x, m.c3.y, m.c3.z])
    return local[:, 0:1] * c0 + local[:, 1:2] * c1 + local[:, 2:3] * c2 + c3


def collect(scene):
    """Single walk from the root. Returns a list of plain-Python records."""
    records = []
    keepalive = []   # strong references: the ufbx binding frees shared objects too early otherwise

    def visit(node, depth, parent_index):
        mesh = node.mesh
        kids = node.children
        keepalive.extend([node, mesh, kids])
        if mesh is not None:
            keepalive.append(mesh.vertices)
        rec = {
            "name": node.name,
            "depth": depth,
            "parent": parent_index,
            "is_mesh": mesh is not None,
            "verts": mesh.num_vertices if mesh is not None else 0,
            "tris": mesh.num_triangles if mesh is not None else 0,
            "world": to_world(node, mesh) if mesh is not None and mesh.num_vertices else None,
        }
        index = len(records)
        records.append(rec)
        for child in kids:
            visit(child, depth + 1, index)

    # the root node is a technical container; start from its children
    root_kids = scene.root_node.children
    keepalive.append(root_kids)
    for child in root_kids:
        visit(child, 0, -1)
    return records, keepalive


def ancestors(records, i):
    """Indices of all ancestors of record i (nearest first)."""
    out = []
    p = records[i]["parent"]
    while p != -1:
        out.append(p)
        p = records[p]["parent"]
    return out


def parent_name(records, i):
    p = records[i]["parent"]
    return records[p]["name"] if p != -1 else "(root)"


def build_report(scene, records, path):
    out = []
    add = out.append

    add("FBX INSPECTION REPORT")
    add("=" * 60)
    add(f"File : {path}")
    add(f"Size : {os.path.getsize(path) / 1024:.1f} KB")
    add("")

    s = scene.settings
    add("SCENE SETTINGS")
    add("-" * 60)
    add(f"unit_meters (1 file unit = x metres) : {s.unit_meters}")
    add(f"original_unit_meters                 : {s.original_unit_meters}")
    add(f"axes right/up/front                  : {s.axes.right} / {s.axes.up} / {s.axes.front}")
    add(f"original_axis_up                     : {s.original_axis_up}")
    add("")

    meshes = [r for r in records if r["is_mesh"]]
    add("COUNTS")
    add("-" * 60)
    add(f"total nodes   : {len(records)}")
    add(f"mesh nodes    : {len(meshes)}")
    add(f"empty/other   : {len(records) - len(meshes)}")
    add("")

    add("HIERARCHY  (M = mesh, E = empty/group, [S] = support, [LINE] = CIP- group)")
    add("-" * 60)
    tree_start = len(out)
    for r in records:
        tags = ""
        if is_line_group(r["name"]):
            tags += " [LINE]"
        if is_support(r["name"]):
            tags += " [S]"
        extra = f"  verts={r['verts']} tris={r['tris']}" if r["is_mesh"] else ""
        kind = "M" if r["is_mesh"] else "E"
        add(f"{'  ' * r['depth']}{kind} {r['name']!r}{tags}{extra}")
    tree_end = len(out)
    add("")

    line_ids = [i for i, r in enumerate(records) if is_line_group(r["name"])]
    add(f"PIPING LINES  (names starting with 'CIP-'): {len(line_ids)}")
    add("-" * 60)
    for li in line_ids:
        kids = [i for i in range(len(records)) if li in ancestors(records, i)]
        n_mesh = sum(1 for i in kids if records[i]["is_mesh"] and not is_support(records[i]["name"]))
        n_sup = sum(1 for i in kids if is_support(records[i]["name"]))
        add(f"{records[li]['name']!r}  parent={parent_name(records, li)!r}  "
            f"pipe meshes inside={n_mesh}  support objects inside={n_sup}")
    add("")

    sup_ids = [i for i, r in enumerate(records) if is_support(r["name"])]
    add(f"SUPPORT OBJECTS (names ending _Support / _Supports): {len(sup_ids)}")
    add("-" * 60)
    for i in sup_ids[:50]:
        add(f"{records[i]['name']!r}  parent={parent_name(records, i)!r}")
    if len(sup_ids) > 50:
        add(f"... and {len(sup_ids) - 50} more")
    add("")

    pts = [
        r["world"] for i, r in enumerate(records)
        if r["world"] is not None
        and not is_support(r["name"])
        and not any(is_support(records[a]["name"]) for a in ancestors(records, i))
    ]
    add("WORLD BOUNDING BOX OF PIPE MESHES (supports excluded), in file units")
    add("-" * 60)
    if pts:
        allp = np.vstack(pts)
        mn, mx = allp.min(axis=0), allp.max(axis=0)
        add(f"min : x={mn[0]:.3f}  y={mn[1]:.3f}  z={mn[2]:.3f}")
        add(f"max : x={mx[0]:.3f}  y={mx[1]:.3f}  z={mx[2]:.3f}")
        add(f"size: x={mx[0]-mn[0]:.3f}  y={mx[1]-mn[1]:.3f}  z={mx[2]-mn[2]:.3f}")
        add(f"total vertices: {len(allp)}")
    else:
        add("No mesh vertices found.")

    return out, tree_start, tree_end


def main():
    if len(sys.argv) < 2:
        print('Usage: python inspect_fbx.py "path\\to\\model.fbx"')
        sys.exit(1)

    path = sys.argv[1]
    if not os.path.isfile(path):
        print(f"File not found: {path}")
        sys.exit(1)

    try:
        scene = ufbx.load_file(path)
    except Exception as exc:
        print(f"ufbx could not load the file: {exc}")
        sys.exit(1)

    records, keepalive = collect(scene)   # keep "keepalive" referenced until the end of main()
    report, t0, t1 = build_report(scene, records, path)

    out_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "output")
    os.makedirs(out_dir, exist_ok=True)
    report_path = os.path.join(out_dir, "fbx_report.txt")
    with open(report_path, "w", encoding="utf-8") as f:
        f.write("\n".join(report))

    tree_len = t1 - t0
    if tree_len > CONSOLE_TREE_LIMIT:
        shown = (report[:t0 + CONSOLE_TREE_LIMIT]
                 + [f"... tree shortened on screen ({tree_len - CONSOLE_TREE_LIMIT} more lines, see report file) ..."]
                 + report[t1:])
    else:
        shown = report
    print("\n".join(shown))
    print("")
    print(f"Full report saved to: {report_path}")


if __name__ == "__main__":
    main()