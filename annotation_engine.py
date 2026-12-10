
class AnnotationEngine:
    """Creates line-number labels and leader-line data for GA views."""

    def __init__(self):
        self.label_offset = 12.0
        self.leader_length = 18.0

    def create_annotations(self, arranged_view):
        """
        Create one annotation for each piping line in an arranged view.

        Expected input:
            {
                "name": "PLAN",
                "edges": [
                    {
                        "line_number": "CIP-100",
                        "start": (x1, y1),
                        "end": (x2, y2)
                    }
                ]
            }
        """
        annotations = []
        grouped_edges = {}

        for edge in arranged_view.get("edges", []):
            line_number = edge.get("line_number", "UNKNOWN")
            grouped_edges.setdefault(line_number, []).append(edge)

        for line_number, edges in grouped_edges.items():
            points = []

            for edge in edges:
                points.append(edge["start"])
                points.append(edge["end"])

            if not points:
                continue

            center_x = sum(point[0] for point in points) / len(points)
            center_y = sum(point[1] for point in points) / len(points)

            label_x = center_x + self.label_offset
            label_y = center_y + self.label_offset

            leader_start = (center_x, center_y)
            leader_end = (
                label_x - 2.0,
                label_y - 2.0
            )

            annotations.append({
                "line_number": line_number,
                "anchor": leader_start,
                "label_position": (label_x, label_y),
                "leader_start": leader_start,
                "leader_end": leader_end
            })

        return {
            "view_name": arranged_view.get("name", "UNKNOWN"),
            "annotations": annotations
        }
