import re

LINE_NUMBER_PATTERN = re.compile(
    r"CIP-(?:[A-Z]-)?\d+(?:\.\d+)?(?:-[A-Z](?![A-Za-z0-9]))?",
    re.IGNORECASE
)


class AnnotationEngine:
    """Creates line labels and leader-line data for GA views.

    The leader anchor is the middle of the line's longest edge, so it always
    touches the pipe. Labels are placed next to the anchor and moved outward
    until they no longer overlap other labels.

    numbered=False : label is the CIP line number found in the name.
    numbered=True  : label is 1, 2, 3 ... and a legend (number -> full name)
                     is returned for drawing beside the view.
    """

    def __init__(self):
        self.text_height = 3.0
        self.char_width_factor = 0.65
        self.padding = 1.0
        self.distances = (6.0, 10.0, 15.0, 21.0, 28.0, 36.0, 46.0, 58.0, 72.0, 90.0)

    def text_width(self, text):
        return len(str(text)) * self.text_height * self.char_width_factor

    def display_label(self, name):
        """Short drawing label: the CIP line number(s) found in the name."""

        found = []

        for match in LINE_NUMBER_PATTERN.finditer(str(name)):
            text = match.group(0).upper()
            if text not in found:
                found.append(text)

        if found:
            return "/".join(found)

        return str(name)

    def find_anchor(self, edges):
        """Midpoint of the longest edge of one line."""

        best = None
        best_length = -1.0

        for edge in edges:
            x1, y1 = edge["start"]
            x2, y2 = edge["end"]
            length = (x2 - x1) ** 2 + (y2 - y1) ** 2

            if length > best_length:
                best_length = length
                best = ((x1 + x2) / 2.0, (y1 + y2) / 2.0)

        return best

    def boxes_overlap(self, a, b):
        pad = self.padding
        return not (
            a[2] + pad <= b[0]
            or b[2] + pad <= a[0]
            or a[3] + pad <= b[1]
            or b[3] + pad <= a[1]
        )

    def candidate_boxes(self, anchor, width, height, distance):
        """Eight positions around the anchor, preferred order first."""

        ax, ay = anchor
        d = distance

        origins = [
            (ax + d, ay + d),                    # up-right
            (ax + d, ay - d - height),           # down-right
            (ax - d - width, ay + d),            # up-left
            (ax - d - width, ay - d - height),   # down-left
            (ax + d, ay - height / 2.0),         # right
            (ax - d - width, ay - height / 2.0), # left
            (ax - width / 2.0, ay + d),          # up
            (ax - width / 2.0, ay - d - height), # down
        ]

        return [(x, y, x + width, y + height) for x, y in origins]

    def place_label(self, anchor, text, placed):

        width = self.text_width(text)
        height = self.text_height

        fallback = None

        for distance in self.distances:

            for box in self.candidate_boxes(anchor, width, height, distance):

                if fallback is None:
                    fallback = box

                if not any(self.boxes_overlap(box, other) for other in placed):
                    return box

        return fallback

    def create_annotations(self, arranged_view, numbered=False):
        """
        Expected input:
            {
                "name": "PLAN",
                "edges": [
                    {"line_number": "CIP-100", "start": (x1, y1), "end": (x2, y2)}
                ]
            }
        """

        grouped_edges = {}

        for edge in arranged_view.get("edges", []):
            line_number = edge.get("line_number", "UNKNOWN")
            grouped_edges.setdefault(line_number, []).append(edge)

        annotations = []
        legend = []
        placed = []

        for index, line_number in enumerate(sorted(grouped_edges), start=1):

            anchor = self.find_anchor(grouped_edges[line_number])

            if anchor is None:
                continue

            if numbered:
                label = str(index)
                legend.append((label, str(line_number)))
            else:
                label = self.display_label(line_number)

            box = self.place_label(anchor, label, placed)
            placed.append(box)

            # Leader ends on the label box point nearest to the anchor.
            end_x = min(max(anchor[0], box[0]), box[2])
            end_y = min(max(anchor[1], box[1]), box[3])

            annotations.append({
                "line_number": label,
                "anchor": anchor,
                "label_position": (box[0], box[1]),
                "leader_start": anchor,
                "leader_end": (end_x, end_y)
            })

        return {
            "view_name": arranged_view.get("name", "UNKNOWN"),
            "annotations": annotations,
            "legend": legend,
            "text_height": self.text_height
        }