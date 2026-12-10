"""
geometry_engine.py - converts a LoadedModel (from fbx_loader.py) into clean
drawing edges per piping line.

Only FEATURE edges are kept (boundary edges and edges where adjacent
triangles differ by more than FEATURE_ANGLE_DEG). Flat triangulation
diagonals and smooth cylinder facets are dropped.

Pipe geometry and support geometry are kept separately.

Test from PowerShell:
    python geometry_engine.py "D:\\path\\to\\model.fbx"
"""

import sys
import time

import numpy as np

FEATURE_ANGLE_DEG = 30.0
STRUCTURE_COMPONENT = "ACPPSTRUCTUREBEAM"   # steel members are drawn as centre-lines


def feature_edges(vertices, triangles, angle_deg):
    """Return (E, 2) int array of feature edges (indices into vertices)."""
    empty = np.zeros((0, 2), dtype=np.int64)

    if len(triangles) == 0 or len(vertices) == 0:
        return empty

    tris = triangles.astype(np.int64)
    count_v = len(vertices)

    v0 = vertices[tris[:, 0]]
    v1 = vertices[tris[:, 1]]
    v2 = vertices[tris[:, 2]]

    normals = np.cross(v1 - v0, v2 - v0)
    lengths = np.linalg.norm(normals, axis=1)
    good = lengths > 1e-12
    normals[good] /= lengths[good][:, None]

    face_count = len(tris)

    all_edges = np.concatenate(
        [tris[:, [0, 1]], tris[:, [1, 2]], tris[:, [2, 0]]], axis=0
    )
    face_ids = np.tile(np.arange(face_count), 3)

    all_edges.sort(axis=1)

    keep = all_edges[:, 0] != all_edges[:, 1]
    all_edges = all_edges[keep]
    face_ids = face_ids[keep]

    if len(all_edges) == 0:
        return empty

    keys = all_edges[:, 0] * count_v + all_edges[:, 1]
    order = np.argsort(keys, kind="stable")

    keys_sorted = keys[order]
    edges_sorted = all_edges[order]
    faces_sorted = face_ids[order]

    _, start, counts = np.unique(
        keys_sorted, return_index=True, return_counts=True
    )

    unique_edges = edges_sorted[start]

    result = []

    # Boundary edges (used by one triangle).
    boundary = counts == 1
    result.append(unique_edges[boundary])

    # Non-manifold edges (used by more than two triangles).
    non_manifold = counts > 2
    result.append(unique_edges[non_manifold])

    # Shared edges: keep only if the angle between faces is large enough.
    two = counts == 2
    first = start[two]
    f1 = faces_sorted[first]
    f2 = faces_sorted[first + 1]

    dots = np.einsum("ij,ij->i", normals[f1], normals[f2])
    sharp = dots < np.cos(np.radians(angle_deg))
    result.append(unique_edges[two][sharp])

    return np.concatenate(result, axis=0)


class GeometryEngine:

    def __init__(self, feature_angle=FEATURE_ANGLE_DEG):

        self.feature_angle = feature_angle
        self.line_geometry = {}
        self.errors = []

    def extract(self, model):
        """model is a fbx_loader.LoadedModel."""

        self.line_geometry = {}
        self.errors = []

        for line in model.lines:

            vertices, edges = self._collect(line.parts)
            sup_vertices, sup_edges = self._collect(line.support_parts)

            self.line_geometry[line.name] = {
                "line_number": line.name,
                "vertices": [tuple(p) for p in vertices.tolist()],
                "edges": [tuple(e) for e in edges.tolist()],
                "support_vertices": [tuple(p) for p in sup_vertices.tolist()],
                "support_edges": [tuple(e) for e in sup_edges.tolist()],
                "bounds": self.calculate_bounds(vertices),
                "vertex_count": len(vertices),
                "edge_count": len(edges),
                "support_edge_count": len(sup_edges),
            }

        return self.line_geometry

    def _collect(self, parts):
        """Merge feature edges of all parts into one vertex/edge set."""

        all_vertices = []
        all_edges = []
        offset = 0

        for part in parts:

            try:
                if part.component == STRUCTURE_COMPONENT:
                    start, end = self._centreline(part.vertices)
                    if start is None:
                        continue
                    all_vertices.append(np.array([start, end]))
                    all_edges.append(np.array([[offset, offset + 1]]))
                    offset += 2
                    continue

                edges = feature_edges(
                    part.vertices, part.triangles, self.feature_angle
                )

                if len(edges) == 0:
                    continue

                used = np.unique(edges.ravel())
                remap = np.full(len(part.vertices), -1, dtype=np.int64)
                remap[used] = np.arange(len(used))

                all_vertices.append(part.vertices[used])
                all_edges.append(remap[edges] + offset)
                offset += len(used)

            except Exception as exc:
                self.errors.append(f"{part.name}: {exc}")

        if not all_vertices:
            return (
                np.zeros((0, 3), dtype=np.float64),
                np.zeros((0, 2), dtype=np.int64),
            )

        return np.vstack(all_vertices), np.vstack(all_edges)

    def _centreline(self, vertices):
        """Axis of a steel member: (start, end) or (None, None)."""

        if vertices is None or len(vertices) < 2:
            return None, None

        centre = vertices.mean(axis=0)
        shifted = vertices - centre

        _, _, vt = np.linalg.svd(shifted, full_matrices=False)
        axis = vt[0]

        t = shifted @ axis
        start = centre + axis * t.min()
        end = centre + axis * t.max()

        if np.linalg.norm(end - start) < 1e-6:
            return None, None

        return start, end

    def calculate_bounds(self, vertices):

        if vertices is None or len(vertices) == 0:
            return None

        arr = np.asarray(vertices, dtype=np.float64)
        mn = arr.min(axis=0)
        mx = arr.max(axis=0)

        return {
            "min": tuple(float(x) for x in mn),
            "max": tuple(float(x) for x in mx),
            "size": tuple(float(x) for x in (mx - mn)),
        }

    def get_summary(self):

        summary = {}

        for line_number, data in self.line_geometry.items():

            summary[line_number] = {
                "vertices": data["vertex_count"],
                "edges": data["edge_count"],
                "support_edges": data["support_edge_count"],
                "bounds": data["bounds"],
            }

        return summary

    def print_summary(self):

        print("\n3D GEOMETRY EXTRACTION")
        print("=" * 72)
        print(f"{'LINE':50} {'verts':>7} {'edges':>7} {'supp.e':>7}")
        print("-" * 72)

        for line_number, data in self.line_geometry.items():

            print(
                f"{line_number[:50]:50} "
                f"{data['vertex_count']:7} "
                f"{data['edge_count']:7} "
                f"{data['support_edge_count']:7}"
            )

        if self.errors:

            print("\nGeometry errors:")

            for error in self.errors:
                print(error)


def _main():

    if len(sys.argv) < 2:
        print('Usage: python geometry_engine.py "path\\to\\model.fbx"')
        sys.exit(1)

    from fbx_loader import FBXLoader

    model = FBXLoader().load(sys.argv[1])

    started = time.time()
    engine = GeometryEngine()
    engine.extract(model)
    elapsed = time.time() - started

    engine.print_summary()

    total_edges = sum(d["edge_count"] for d in engine.line_geometry.values())
    total_tris = sum(
        len(p.triangles) for l in model.lines for p in l.parts
    )

    print("")
    print(f"Triangles in pipe parts : {total_tris}")
    print(f"Feature edges kept      : {total_edges}")
    print(f"Errors                  : {len(engine.errors)}")
    print(f"Extraction seconds      : {elapsed:.1f}")


if __name__ == "__main__":
    _main()