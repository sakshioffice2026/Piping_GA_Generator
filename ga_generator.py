
class GAGenerator:

    def __init__(self):

        self.sheet_width = 841.0
        self.sheet_height = 594.0

        self.margin = 30.0
        self.gap = 35.0

        self.layout = {}
        self.scale = 1.0

    def set_sheet_size(self, width, height):

        if width <= 0 or height <= 0:
            raise ValueError("Invalid sheet dimensions.")

        self.sheet_width = float(width)
        self.sheet_height = float(height)

    def calculate_bounds(self, view_data):

        all_points = []

        for line_data in view_data.values():

            for point in line_data.get("vertices", []):
                all_points.append(point)

        if not all_points:
            return None

        return {
            "min_x": min(p[0] for p in all_points),
            "min_y": min(p[1] for p in all_points),
            "max_x": max(p[0] for p in all_points),
            "max_y": max(p[1] for p in all_points)
        }

    def arrange_view(
        self,
        view_name,
        view_data,
        area
    ):

        bounds = self.calculate_bounds(view_data)

        if bounds is None:
            return {
                "name": view_name,
                "edges": [],
                "bounds": None,
                "scale": 1.0
            }

        model_width = bounds["max_x"] - bounds["min_x"]
        model_height = bounds["max_y"] - bounds["min_y"]

        if model_width <= 0:
            model_width = 1.0

        if model_height <= 0:
            model_height = 1.0

        available_width = area["width"] - 20.0
        available_height = area["height"] - 20.0

        scale_x = available_width / model_width
        scale_y = available_height / model_height

        scale = min(scale_x, scale_y)

        drawing_width = model_width * scale
        drawing_height = model_height * scale

        offset_x = (
            area["x"] +
            (area["width"] - drawing_width) / 2.0
        )

        offset_y = (
            area["y"] +
            (area["height"] - drawing_height) / 2.0
        )

        result_edges = []

        for line_number, line_data in view_data.items():

            for edge in line_data.get("edges", []):

                start, end = edge

                start_x = (
                    offset_x +
                    (start[0] - bounds["min_x"]) * scale
                )

                start_y = (
                    offset_y +
                    (start[1] - bounds["min_y"]) * scale
                )

                end_x = (
                    offset_x +
                    (end[0] - bounds["min_x"]) * scale
                )

                end_y = (
                    offset_y +
                    (end[1] - bounds["min_y"]) * scale
                )

                result_edges.append({
                    "line_number": line_number,
                    "start": (start_x, start_y),
                    "end": (end_x, end_y)
                })

        return {
            "name": view_name,
            "edges": result_edges,
            "scale": scale,
            "bounds": bounds,
            "area": area
        }

    def generate(self, projected_views):

        self.layout = {}

        margin = self.margin
        gap = self.gap

        usable_width = self.sheet_width - 2 * margin
        usable_height = self.sheet_height - 2 * margin

        # Drawing arrangement:
        #
        # +-------------------------+
        # |                         |
        # |          PLAN           |
        # |                         |
        # +-------------+-----------+
        # |             |           |
        # |    FRONT    |   SIDE    |
        # |             |           |
        # +-------------+-----------+

        plan_height = usable_height * 0.48

        bottom_height = usable_height - plan_height - gap

        half_width = (usable_width - gap) / 2.0

        areas = {
            "PLAN": {
                "x": margin,
                "y": margin + bottom_height + gap,
                "width": usable_width,
                "height": plan_height
            },

            "FRONT": {
                "x": margin,
                "y": margin,
                "width": half_width,
                "height": bottom_height
            },

            "SIDE": {
                "x": margin + half_width + gap,
                "y": margin,
                "width": half_width,
                "height": bottom_height
            }
        }

        for view_name, area in areas.items():

            view_data = projected_views.get(
                view_name, {}
            )

            self.layout[view_name] = self.arrange_view(
                view_name,
                view_data,
                area
            )

        return self.layout

    def get_summary(self):

        summary = {}

        for view_name, data in self.layout.items():

            summary[view_name] = {
                "edge_count": len(data["edges"]),
                "scale": data["scale"],
                "bounds": data["bounds"]
            }

        return summary

    def print_summary(self):

        print("\nPIPING GA DRAWING LAYOUT")
        print("=" * 45)

        for view_name, data in self.layout.items():

            print(f"\nView: {view_name}")
            print(f"Edges: {len(data['edges'])}")
            print(f"Scale: {data['scale']:.4f}")

        print(
            f"\nSheet: {self.sheet_width} x "
            f"{self.sheet_height} mm"
        )
