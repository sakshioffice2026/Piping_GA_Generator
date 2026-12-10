
import ezdxf


class DXFExporter:
    """Exports piping GA drawing data to a DXF file."""

    def __init__(self):
        self.doc = None
        self.msp = None

        self.line_colors = [
            1, 2, 3, 4, 5, 6, 30, 140, 160, 200
        ]

    def create_document(self):
        """Create a new DXF document and model space."""
        self.doc = ezdxf.new("R2013")
        self.msp = self.doc.modelspace()

        self.doc.layers.new(
            name="GA-TEXT",
            dxfattribs={"color": 7}
        )

        self.doc.layers.new(
            name="GA-LEADERS",
            dxfattribs={"color": 7}
        )

    def get_line_layer(self, line_number, color):
        """Create or retrieve a layer for a piping line."""
        layer_name = str(line_number)

        if layer_name not in self.doc.layers:
            self.doc.layers.new(
                name=layer_name,
                dxfattribs={"color": color}
            )

        return layer_name

    def export_view(self, arranged_view):
        """Draw the projected pipe edges."""
        if self.doc is None:
            self.create_document()

        for edge in arranged_view.get("edges", []):
            line_number = edge.get("line_number", "UNKNOWN")
            color_index = (
                abs(hash(line_number)) % len(self.line_colors)
            )

            layer = self.get_line_layer(
                line_number,
                self.line_colors[color_index]
            )

            self.msp.add_line(
                edge["start"],
                edge["end"],
                dxfattribs={"layer": layer}
            )

        self.add_view_title(
            arranged_view.get("name", "VIEW"),
            arranged_view.get("area", {})
        )

    def export_annotations(self, annotation_data):
        """Draw line labels and their leader lines."""
        if self.doc is None:
            self.create_document()

        for annotation in annotation_data.get(
            "annotations", []
        ):
            start = annotation["leader_start"]
            end = annotation["leader_end"]
            label_position = annotation["label_position"]
            line_number = annotation["line_number"]

            self.msp.add_line(
                start,
                end,
                dxfattribs={"layer": "GA-LEADERS"}
            )

            self.msp.add_text(
                line_number,
                dxfattribs={
                    "layer": "GA-TEXT",
                    "height": 3.0
                }
            ).set_placement(label_position)

    def add_view_title(self, view_name, area):
        """Add the title above each projected view."""
        if not area:
            return

        x = area.get("x", 0)
        y = area.get("y", 0)
        height = area.get("height", 0)

        self.msp.add_text(
            view_name,
            dxfattribs={
                "layer": "GA-TEXT",
                "height": 5.0
            }
        ).set_placement((x, y + height + 5))

    def save(self, file_path):
        """Save the DXF document."""
        if self.doc is None:
            raise RuntimeError("No DXF drawing has been created.")

        self.doc.saveas(file_path)
        return file_path
