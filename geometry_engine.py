
import math


class GeometryEngine:

    def __init__(self):

        self.line_geometry = {}
        self.errors = []

    def extract(self, detected_lines):

        self.line_geometry = {}
        self.errors = []

        lines = detected_lines.get("lines", {})

        for line_number, line_data in lines.items():

            line_vertices = []
            line_edges = []

            for obj in line_data.get("objects", []):

                if getattr(obj, "object_type", "") != "MESH":
                    continue

                try:

                    vertices = obj.vertices
                    triangles = obj.triangles

                    offset = len(line_vertices)

                    # Store vertices.
                    for vertex in vertices:

                        point = (
                            float(vertex[0]),
                            float(vertex[1]),
                            float(vertex[2])
                        )

                        line_vertices.append(point)

                    # Extract unique triangle edges.
                    for triangle in triangles:

                        if len(triangle) < 3:
                            continue

                        a, b, c = triangle[:3]

                        edges = [
                            (a, b),
                            (b, c),
                            (c, a)
                        ]

                        for start, end in edges:

                            start = int(start) + offset
                            end = int(end) + offset

                            if start == end:
                                continue

                            line_edges.append(
                                (start, end)
                            )

                except Exception as exc:

                    self.errors.append(
                        f"{obj.name}: {exc}"
                    )

            # Remove duplicate edges.
            unique_edges = set()

            for start, end in line_edges:

                edge = tuple(sorted((start, end)))
                unique_edges.add(edge)

            line_edges = sorted(unique_edges)

            bounds = self.calculate_bounds(
                line_vertices
            )

            self.line_geometry[line_number] = {
                "line_number": line_number,
                "vertices": line_vertices,
                "edges": line_edges,
                "bounds": bounds,
                "vertex_count": len(line_vertices),
                "edge_count": len(line_edges)
            }

        return self.line_geometry

    def calculate_bounds(self, vertices):

        if not vertices:
            return None

        min_x = min(p[0] for p in vertices)
        min_y = min(p[1] for p in vertices)
        min_z = min(p[2] for p in vertices)

        max_x = max(p[0] for p in vertices)
        max_y = max(p[1] for p in vertices)
        max_z = max(p[2] for p in vertices)

        return {
            "min": (min_x, min_y, min_z),
            "max": (max_x, max_y, max_z),
            "size": (
                max_x - min_x,
                max_y - min_y,
                max_z - min_z
            )
        }

    def get_summary(self):

        summary = {}

        for line_number, data in self.line_geometry.items():

            summary[line_number] = {
                "vertices": data["vertex_count"],
                "edges": data["edge_count"],
                "bounds": data["bounds"]
            }

        return summary

    def print_summary(self):

        print("\n3D GEOMETRY EXTRACTION")
        print("=" * 45)

        for line_number, data in self.line_geometry.items():

            print(f"\nLine: {line_number}")
            print(f"Vertices: {data['vertex_count']}")
            print(f"Edges: {data['edge_count']}")
            print(f"Bounds: {data['bounds']}")

        if self.errors:

            print("\nGeometry errors:")

            for error in self.errors:
                print(error)
