import math


class ProjectionEngine:

    VIEW_AXES = {
        "PLAN": (0, 1),
        "FRONT": (0, 2),
        "SIDE": (1, 2)
    }

    def __init__(self):
        self.projected_data = {}

    def iso_point(self, point):
        """Isometric projection, Z up. All three axes are drawn at true length."""

        x = float(point[0])
        y = float(point[1])
        z = float(point[2])

        u = (x - y) * math.cos(math.radians(30.0))
        v = z + (x + y) * math.sin(math.radians(30.0))

        return (u, v)

    def project(self, line_geometry, view="PLAN"):

        view = view.upper()

        if view != "ISO" and view not in self.VIEW_AXES:
            raise ValueError(
                "Invalid view. Use PLAN, FRONT, SIDE or ISO."
            )

        self.projected_data = {}

        for line_number, data in line_geometry.items():

            vertices_3d = data.get("vertices", [])
            edges = data.get("edges", [])

            vertices_2d = []

            for point in vertices_3d:

                if view == "ISO":

                    vertices_2d.append(self.iso_point(point))

                else:

                    axis_x, axis_y = self.VIEW_AXES[view]

                    vertices_2d.append((
                        float(point[axis_x]),
                        float(point[axis_y])
                    ))

            projected_edges = []

            for start, end in edges:

                if (
                    start < 0 or end < 0
                    or start >= len(vertices_2d)
                    or end >= len(vertices_2d)
                ):
                    continue

                projected_edges.append((
                    vertices_2d[start],
                    vertices_2d[end]
                ))

            bounds = self.calculate_bounds(
                vertices_2d
            )

            self.projected_data[line_number] = {
                "line_number": line_number,
                "view": view,
                "vertices": vertices_2d,
                "edges": projected_edges,
                "bounds": bounds
            }

        return self.projected_data

    def calculate_bounds(self, vertices):

        if not vertices:
            return None

        min_x = min(p[0] for p in vertices)
        min_y = min(p[1] for p in vertices)

        max_x = max(p[0] for p in vertices)
        max_y = max(p[1] for p in vertices)

        return {
            "min": (min_x, min_y),
            "max": (max_x, max_y),
            "width": max_x - min_x,
            "height": max_y - min_y
        }

    def generate_all_views(self, line_geometry):

        return {
            "PLAN": self.project(line_geometry, "PLAN"),
            "FRONT": self.project(line_geometry, "FRONT"),
            "SIDE": self.project(line_geometry, "SIDE"),
            "ISO": self.project(line_geometry, "ISO")
        }

    def get_summary(self):

        summary = {}

        for line_number, data in self.projected_data.items():

            summary[line_number] = {
                "view": data["view"],
                "vertices": len(data["vertices"]),
                "edges": len(data["edges"]),
                "bounds": data["bounds"]
            }

        return summary