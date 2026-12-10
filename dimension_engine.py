
class DimensionEngine:
    """Generates basic overall dimensions for GA views."""

    def __init__(self):
        self.offset = 15.0
        self.text_height = 2.5

    def create_dimensions(self, arranged_view):
        """
        Create overall width and height dimensions.

        Expected input:
            {
                "name": "PLAN",
                "bounds": {
                    "min_x": 0,
                    "max_x": 100,
                    "min_y": 0,
                    "max_y": 80
                }
            }
        """
        bounds = arranged_view.get("bounds", {})

        if not bounds:
            return {
                "view_name": arranged_view.get("name", "VIEW"),
                "dimensions": []
            }

        min_x = bounds.get("min_x", 0)
        max_x = bounds.get("max_x", 0)
        min_y = bounds.get("min_y", 0)
        max_y = bounds.get("max_y", 0)

        width = max_x - min_x
        height = max_y - min_y

        dimensions = []

        if width > 0:
            dimensions.append({
                "type": "horizontal",
                "start": (min_x, min_y),
                "end": (max_x, min_y),
                "dimension_line_y": min_y - self.offset,
                "value": width
            })

        if height > 0:
            dimensions.append({
                "type": "vertical",
                "start": (min_x, min_y),
                "end": (min_x, max_y),
                "dimension_line_x": min_x - self.offset,
                "value": height
            })

        return {
            "view_name": arranged_view.get("name", "VIEW"),
            "dimensions": dimensions
        }
