"""
fbx_loader.py - loads an FBX piping model with ufbx and returns piping lines.

Rules (derived from the real plant model):
  * A top-level group is a PIPING LINE when at least half of its direct children
    are ACPPPIPE / ACPPPIPEINLINEASSET / ACPPCONNECTOR objects, or when its name
    starts with "CIP-" (and it is not a supports group).
  * A top-level group whose name ends with "_Supports" / "_Support" is a
    SUPPORT group. It is attached to the line with the same name (without the suffix).
  * The catch-all group "0" is NOT a line. Its parts go to LoadedModel.unassigned_parts.
  * The groups "PIPE RACK" and "A-COLS" are loaded as pseudo lines "PIPE RACK" and "COLUMNS".
  * The floor slab (largest thin solid of group "0") is loaded as a pseudo line "FLOOR".
  * Everything else (ducts, cameras...) is skipped for now.

All vertices are returned in WORLD space, in the file's own units
(see LoadedModel.unit_meters; 0.001 means millimetres).

Test from PowerShell:
    python fbx_loader.py "D:\\path\\to\\model.fbx"
"""

import os
import sys
import time
from dataclasses import dataclass, field

import numpy as np

SUPPORT_SUFFIXES = ("_supports", "_support")
PIPE_COMPONENT_PREFIXES = ("acpppipe", "acppconnector")   # ACPPPIPE, ACPPPIPEINLINEASSET, ACPPCONNECTOR
SUPPORT_COMPONENT_PREFIX = "acppsupport"
UNASSIGNED_GROUP_NAMES = ("0",)   # AutoCAD default layer: pipes/equipment/valves not assigned to any line
# top-level group (lower case) -> name of the pseudo line it is drawn as
STRUCTURE_GROUPS = {
    "pipe rack": "PIPE RACK",
    "a-cols": "COLUMNS",
}
FLOOR_LINE_NAME = "FLOOR"
FLOOR_MAX_THICKNESS_M = 1.0     # floor slab: thinner than this ...
FLOOR_MIN_FOOTPRINT_M2 = 100.0  # ... and at least this big (X * Y)
MIN_PIPE_CHILD_RATIO = 0.5     # a group is a piping line if >= 50% of its direct children are pipe components


# --------------------------------------------------------------------------
# data classes
# --------------------------------------------------------------------------
@dataclass
class MeshPart:
    name: str
    component: str                 # e.g. ACPPPIPE, ACPPCONNECTOR, ACPPSUPPORT
    vertices: np.ndarray           # (N, 3) float64, world space
    triangles: np.ndarray          # (M, 3) int32, indices into vertices


@dataclass
class PipingLine:
    name: str
    parts: list = field(default_factory=list)           # pipe geometry (MeshPart)
    support_parts: list = field(default_factory=list)   # support geometry (MeshPart)


@dataclass
class LoadedModel:
    file: str
    unit_meters: float
    lines: list = field(default_factory=list)            # PipingLine
    orphan_supports: list = field(default_factory=list)  # support groups with no matching line
    unassigned_parts: list = field(default_factory=list) # MeshPart objects from the catch-all group "0"
    skipped_groups: list = field(default_factory=list)   # names of top-level groups ignored
    skipped_info: list = field(default_factory=list)     # (name, child count, pipe-component child count)
    load_seconds: float = 0.0

    def get_line(self, name):
        for line in self.lines:
            if line.name == name:
                return line
        return None


# --------------------------------------------------------------------------
# name rules
# --------------------------------------------------------------------------
def is_support_group_name(name):
    return name.lower().endswith(SUPPORT_SUFFIXES)


def support_base_name(name):
    for suffix in SUPPORT_SUFFIXES:
        if name.lower().endswith(suffix):
            return name[: -len(suffix)]
    return name


def is_pipe_component_name(name):
    return name.lower().startswith(PIPE_COMPONENT_PREFIXES)


def is_support_component_name(name):
    n = name.lower()
    return n.startswith(SUPPORT_COMPONENT_PREFIX) or is_support_group_name(name)


# --------------------------------------------------------------------------
# geometry helpers
# --------------------------------------------------------------------------
def _world_vertices(node, mesh):
    local = np.array([(v.x, v.y, v.z) for v in mesh.vertices], dtype=np.float64)
    m = node.geometry_to_world
    c0 = np.array([m.c0.x, m.c0.y, m.c0.z])
    c1 = np.array([m.c1.x, m.c1.y, m.c1.z])
    c2 = np.array([m.c2.x, m.c2.y, m.c2.z])
    c3 = np.array([m.c3.x, m.c3.y, m.c3.z])
    return local[:, 0:1] * c0 + local[:, 1:2] * c1 + local[:, 2:3] * c2 + c3


def _triangles(mesh):
    """Fan-triangulate all faces. Returns (M, 3) int32."""
    corner = np.array(list(mesh.vertex_indices), dtype=np.int64)
    begins = []
    counts = []
    for face in mesh.faces:
        begins.append(face.index_begin)
        counts.append(face.num_indices)
    if not begins:
        return np.zeros((0, 3), dtype=np.int32)

    begins = np.array(begins, dtype=np.int64)
    counts = np.array(counts, dtype=np.int64)

    parts = []
    for k in range(1, int(counts.max()) - 1):
        sel = counts >= k + 2
        b = begins[sel]
        parts.append(np.stack([corner[b], corner[b + k], corner[b + k + 1]], axis=1))
    if not parts:
        return np.zeros((0, 3), dtype=np.int32)
    return np.vstack(parts).astype(np.int32)


# --------------------------------------------------------------------------
# loader
# --------------------------------------------------------------------------
class FBXLoader:

    def __init__(self):
        self.model = None
        self._keepalive = []   # ufbx 0.0.5 frees shared objects too early without strong references

    def validate_file(self, file_path):
        if not file_path:
            raise ValueError("No FBX file selected.")
        if not os.path.isfile(file_path):
            raise FileNotFoundError("FBX file does not exist.")
        if not file_path.lower().endswith(".fbx"):
            raise ValueError("Selected file is not an FBX file.")
        return True

    def load(self, file_path, progress=None):
        """progress, if given, is called as progress(message, fraction 0..1)."""
        self.validate_file(file_path)

        try:
            import ufbx
        except ImportError as exc:
            raise RuntimeError("ufbx is not installed in this Python environment.") from exc

        started = time.time()
        self._keepalive = []

        def report(msg, frac):
            if progress:
                progress(msg, frac)

        report("Reading FBX file...", 0.0)
        try:
            scene = ufbx.load_file(file_path)
        except Exception as exc:
            raise RuntimeError(f"Unable to load FBX file: {exc}") from exc
        self._keepalive.append(scene)

        model = LoadedModel(
            file=os.path.basename(file_path),
            unit_meters=float(scene.settings.unit_meters),
        )

        # ufbx 0.0.5 crashes if the same node is reached twice via .children,
        # so the tree is read exactly ONCE here and everything else uses these records.
        report("Reading hierarchy...", 0.02)
        tops = self._build_tree(scene.root_node)["kids"]

        lines_by_name = {}
        support_groups = []     # (base_name, group_name, [MeshPart])

        total = max(len(tops), 1)
        for n, top in enumerate(tops):
            name = top["name"]
            report(f"Reading group: {name}", 0.05 + 0.9 * n / total)
            child_names = [k["name"] for k in top["kids"]]

            if name in UNASSIGNED_GROUP_NAMES:
                model.unassigned_parts.extend(self._collect_parts(top, default_component="UNASSIGNED"))
                continue

            if is_support_group_name(name):
                parts = self._collect_parts(top, default_component="ACPPSUPPORT")
                support_groups.append((support_base_name(name), name, parts))
                continue

            if name.lower() in STRUCTURE_GROUPS:
                struct_name = STRUCTURE_GROUPS[name.lower()]
                struct = lines_by_name.get(struct_name)
                if struct is None:
                    struct = PipingLine(name=struct_name)
                    lines_by_name[struct_name] = struct
                    model.lines.append(struct)
                struct.parts.extend(
                    self._collect_parts(top, default_component="ACPPSTRUCTUREBEAM")
                )
                continue

            pipe_kids = sum(1 for c in child_names if is_pipe_component_name(c))
            mostly_pipe = len(child_names) > 0 and pipe_kids / len(child_names) >= MIN_PIPE_CHILD_RATIO
            if mostly_pipe or name.lower().startswith("cip-"):
                line = lines_by_name.get(name)
                if line is None:
                    line = PipingLine(name=name)
                    lines_by_name[name] = line
                    model.lines.append(line)
                for part in self._collect_parts(top, default_component="ACPPPIPE"):
                    if is_support_component_name(part.component):
                        line.support_parts.append(part)
                    else:
                        line.parts.append(part)
                continue

            model.skipped_groups.append(name)
            model.skipped_info.append((name, len(child_names), pipe_kids))

        for base, group_name, parts in support_groups:
            line = lines_by_name.get(base)
            if line is not None:
                line.support_parts.extend(parts)
            else:
                model.orphan_supports.append((group_name, parts))

        self._extract_floor(model)

        model.load_seconds = time.time() - started
        self.model = model
        report("Done.", 1.0)
        return model

    def _extract_floor(self, model):
        """Move the floor slab (largest thin solid of group "0") to a line "FLOOR"."""
        best = None
        best_area = 0.0
        k = model.unit_meters

        for part in model.unassigned_parts:
            if len(part.vertices) == 0:
                continue
            size = (part.vertices.max(axis=0) - part.vertices.min(axis=0)) * k
            area = size[0] * size[1]
            if size[2] <= FLOOR_MAX_THICKNESS_M and area >= FLOOR_MIN_FOOTPRINT_M2:
                if area > best_area:
                    best = part
                    best_area = area

        if best is None:
            return

        model.unassigned_parts = [p for p in model.unassigned_parts if p is not best]
        floor = PipingLine(name=FLOOR_LINE_NAME)
        floor.parts.append(best)
        model.lines.append(floor)

    def _build_tree(self, node):
        """Read one node and all its descendants exactly once into plain records."""
        kids = node.children
        self._keepalive.extend([node, kids])
        return {
            "node": node,
            "name": node.name,
            "kids": [self._build_tree(child) for child in kids],
        }

    def _collect_parts(self, group, default_component):
        """All meshes below a top-level group record, as world-space MeshPart objects."""
        parts = []

        def visit(rec, component, is_group):
            node = rec["node"]

            # the first level under the group names the component type (ACPPPIPE...)
            if not is_group and component is None:
                component = rec["name"]

            mesh = node.mesh
            self._keepalive.append(mesh)
            if mesh is not None and mesh.num_vertices > 0:
                self._keepalive.append(mesh.vertices)
                parts.append(
                    MeshPart(
                        name=rec["name"],
                        component=component or default_component,
                        vertices=_world_vertices(node, mesh),
                        triangles=_triangles(mesh),
                    )
                )
            for child in rec["kids"]:
                visit(child, component, False)

        visit(group, None, True)
        return parts

    # ---- summaries -------------------------------------------------------
    def get_summary(self):
        m = self.model
        if m is None:
            return {}
        return {
            "file": m.file,
            "unit_meters": m.unit_meters,
            "lines": len(m.lines),
            "pipe_parts": sum(len(l.parts) for l in m.lines),
            "support_parts": sum(len(l.support_parts) for l in m.lines),
            "orphan_support_groups": len(m.orphan_supports),
            "unassigned_parts": len(m.unassigned_parts),
            "skipped_groups": len(m.skipped_groups),
            "load_seconds": round(m.load_seconds, 1),
        }


# --------------------------------------------------------------------------
# command-line test
# --------------------------------------------------------------------------
def _main():
    if len(sys.argv) < 2:
        print('Usage: python fbx_loader.py "path\\to\\model.fbx"')
        sys.exit(1)

    loader = FBXLoader()
    model = loader.load(sys.argv[1])
    s = loader.get_summary()

    print("FBX LOADER TEST")
    print("=" * 60)
    for k, v in s.items():
        print(f"{k:24}: {v}")

    print("")
    print(f"{'LINE':50} {'pipe':>5} {'supp':>5} {'verts':>8}")
    print("-" * 72)
    for line in model.lines:
        nv = sum(len(p.vertices) for p in line.parts)
        print(f"{line.name[:50]:50} {len(line.parts):5} {len(line.support_parts):5} {nv:8}")

    if model.unassigned_parts:
        from collections import Counter
        counts = Counter(p.component for p in model.unassigned_parts)
        print("")
        print("UNASSIGNED GROUP '0' (parts by component type)")
        for comp, n in counts.most_common(15):
            print(f"  {n:6}  {comp}")

    if model.orphan_supports:
        print("")
        print("SUPPORT GROUPS WITHOUT A MATCHING LINE:")
        for name, parts in model.orphan_supports:
            print(f"  {name!r}  parts={len(parts)}")

    print("")
    print("SKIPPED TOP-LEVEL GROUPS (name, children, pipe-type children)")
    for name, n_kids, n_pipe in model.skipped_info:
        print(f"  {name[:50]!r:54} children={n_kids:5} pipe-type={n_pipe}")

    allp = [p.vertices for l in model.lines for p in l.parts if len(p.vertices)]
    if allp:
        a = np.vstack(allp)
        mn, mx = a.min(axis=0), a.max(axis=0)
        print("")
        print("PIPE BOUNDING BOX (file units)")
        print(f"min: {mn[0]:.1f} {mn[1]:.1f} {mn[2]:.1f}")
        print(f"max: {mx[0]:.1f} {mx[1]:.1f} {mx[2]:.1f}")


if __name__ == "__main__":
    _main()