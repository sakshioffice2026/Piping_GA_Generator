
class GAGenerator:

    def __init__(self):

        self.sheet_width = 841.0
        self.sheet_height = 594.0

        self.margin = 30.0
        self.gap = 35.0

        self.layout = {}
        self.scale = 1.0
        self.STANDARD_SCALES = (
            1, 2, 5, 10, 20, 25, 50, 75, 100, 125, 150, 200,
            250, 300, 400, 500, 750, 1000, 1500, 2000, 5000
        )
        self.MODEL_UNIT_MM = 1.0
        self.TITLE_HEIGHT = 10.0
        self.scale_denominator = 1
        self.legend_width = 0.0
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

        STANDARD_SCALES = (
        1, 2, 5, 10, 20, 25, 50, 75, 100, 125, 150, 200,
        250, 300, 400, 500, 750, 1000, 1500, 2000, 5000
    )

    MODEL_UNIT_MM = 1.0      # 1 model unit = 1 mm (file unit_meters = 0.001)
    TITLE_HEIGHT = 10.0      # sheet mm reserved above the top view for its title

    scale_denominator = 1

    def view_size(self, view_data):

        bounds = self.calculate_bounds(view_data)

        if bounds is None:
            return 0.0, 0.0

        return (
            bounds["max_x"] - bounds["min_x"],
            bounds["max_y"] - bounds["min_y"]
        )

    def choose_scale(self, need_w, need_h, avail_w, avail_h):

        if need_w <= 0 or need_h <= 0:
            self.scale_denominator = 1
            return self.MODEL_UNIT_MM

        fit = min(avail_w / need_w, avail_h / need_h)

        required_n = self.MODEL_UNIT_MM / fit

        for n in self.STANDARD_SCALES:
            if n >= required_n:
                self.scale_denominator = n
                return self.MODEL_UNIT_MM / n

        self.scale_denominator = self.STANDARD_SCALES[-1]
        return self.MODEL_UNIT_MM / self.scale_denominator

    def arrange_view(
        self,
        view_name,
        view_data,
        area,
        scale
    ):

        bounds = self.calculate_bounds(view_data)

        if bounds is None:
            return {
                "name": view_name,
                "edges": [],
                "bounds": None,
                "scale": scale,
                "area": area
            }

        offset_x = area["x"]
        offset_y = area["y"]

        result_edges = []

        for line_number, line_data in view_data.items():

            for edge in line_data.get("edges", []):

                start, end = edge

                result_edges.append({
                    "line_number": line_number,
                    "start": (
                        offset_x + (start[0] - bounds["min_x"]) * scale,
                        offset_y + (start[1] - bounds["min_y"]) * scale
                    ),
                    "end": (
                        offset_x + (end[0] - bounds["min_x"]) * scale,
                        offset_y + (end[1] - bounds["min_y"]) * scale
                    )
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
        title_h = self.TITLE_HEIGHT

        usable_width = self.sheet_width - 2 * margin
        usable_height = self.sheet_height - 2 * margin

        plan_data = projected_views.get("PLAN", {})
        front_data = projected_views.get("FRONT", {})
        side_data = projected_views.get("SIDE", {})

        plan_w, plan_h = self.view_size(plan_data)
        front_w, front_h = self.view_size(front_data)
        side_w, side_h = self.view_size(side_data)

        # Arrangement (one common scale for all three views):
        #
        #   +---------+
        #   |  PLAN   |
        #   +---------+---------+
        #   |  FRONT  |  SIDE   |
        #   +---------+---------+

        left_w = max(plan_w, front_w)

        need_w = left_w + side_w
        need_h = plan_h + max(front_h, side_h)

        avail_w = usable_width - gap - self.legend_width
        avail_h = usable_height - gap - title_h

        scale = self.choose_scale(need_w, need_h, avail_w, avail_h)
        self.scale = scale

        plan_top = self.sheet_height - margin - title_h
        plan_y = plan_top - plan_h * scale

        front_top = plan_y - gap
        front_y = front_top - front_h * scale
        side_y = front_top - side_h * scale

        side_x = margin + left_w * scale + gap

        areas = {
            "PLAN": {
                "x": margin,
                "y": plan_y,
                "width": plan_w * scale,
                "height": plan_h * scale
            },

            "FRONT": {
                "x": margin,
                "y": front_y,
                "width": front_w * scale,
                "height": front_h * scale
            },

            "SIDE": {
                "x": side_x,
                "y": side_y,
                "width": side_w * scale,
                "height": side_h * scale
            }
        }

        views = {
            "PLAN": plan_data,
            "FRONT": front_data,
            "SIDE": side_data
        }

        for view_name, area in areas.items():

            self.layout[view_name] = self.arrange_view(
                view_name,
                views[view_name],
                area,
                scale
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
