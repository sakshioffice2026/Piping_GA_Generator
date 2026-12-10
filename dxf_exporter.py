import zlib

import ezdxf


class DXFExporter:
    """Exports piping GA drawing data to a DXF file."""

    def __init__(self):
        self.doc = None
        self.msp = None

        self.line_colors = [
            1, 2, 3, 4, 5, 6, 30, 40, 50, 70, 90, 110, 130,
            150, 170, 190, 210, 230, 250, 10, 20, 60, 100, 140
        ]

    def create_document(self):
        """Create a new DXF document and model space."""
        self.doc = ezdxf.new("R2013")
        self.msp = self.doc.modelspace()
        self.doc.units = 4   # millimetres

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
                zlib.crc32(str(line_number).encode("utf-8"))
                % len(self.line_colors)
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

    def add_sheet_border(self, sheet_width, sheet_height, margin):
        """Draw the outer sheet edge and the inner drawing border."""
        if self.doc is None:
            self.create_document()

        if "GA-BORDER" not in self.doc.layers:
            self.doc.layers.new(
                name="GA-BORDER",
                dxfattribs={"color": 7}
            )

        self.msp.add_lwpolyline(
            [
                (0, 0),
                (sheet_width, 0),
                (sheet_width, sheet_height),
                (0, sheet_height)
            ],
            close=True,
            dxfattribs={"layer": "GA-BORDER"}
        )

        self.msp.add_lwpolyline(
            [
                (margin, margin),
                (sheet_width - margin, margin),
                (sheet_width - margin, sheet_height - margin),
                (margin, sheet_height - margin)
            ],
            close=True,
            dxfattribs={"layer": "GA-BORDER"}
        )

    def add_scale_note(self, scale_denominator, margin):
        """Write the drawing scale in the bottom margin."""
        if self.doc is None:
            self.create_document()

        self.msp.add_text(
            f"SCALE 1:{int(scale_denominator)}",
            dxfattribs={
                "layer": "GA-TEXT",
                "height": 5.0
            }
        ).set_placement((margin, margin / 2.0 - 2.5))

    def add_title_block(
        self,
        sheet_width,
        sheet_height,
        margin,
        fields
    ):
        """
        Draw a title block in the bottom-right corner of the border.

        fields: list of (label, value) pairs, drawn top to bottom.
        """
        if self.doc is None:
            self.create_document()

        if "GA-BORDER" not in self.doc.layers:
            self.doc.layers.new(
                name="GA-BORDER",
                dxfattribs={"color": 7}
            )

        block_width = 180.0
        row_height = 9.0

        right = sheet_width - margin
        bottom = margin
        left = right - block_width
        top = bottom + row_height * len(fields)

        self.msp.add_lwpolyline(
            [
                (left, bottom),
                (right, bottom),
                (right, top),
                (left, top)
            ],
            close=True,
            dxfattribs={"layer": "GA-BORDER"}
        )

        label_width = 45.0

        self.msp.add_line(
            (left + label_width, bottom),
            (left + label_width, top),
            dxfattribs={"layer": "GA-BORDER"}
        )

        for index, (label, value) in enumerate(fields):

            row_top = top - index * row_height
            row_bottom = row_top - row_height

            if index > 0:
                self.msp.add_line(
                    (left, row_top),
                    (right, row_top),
                    dxfattribs={"layer": "GA-BORDER"}
                )

            text_y = row_bottom + 2.8

            self.msp.add_text(
                str(label),
                dxfattribs={"layer": "GA-TEXT", "height": 2.5}
            ).set_placement((left + 2.0, text_y))

            self.msp.add_text(
                str(value),
                dxfattribs={"layer": "GA-TEXT", "height": 3.5}
            ).set_placement((left + label_width + 2.0, text_y))

    def export_legend(
        self,
        legend,
        x_left,
        y_top,
        y_bottom,
        column_width=100.0,
        title="LINE LIST"
    ):
        """
        Draw a numbered line list ("1 = LINE NAME") beside a view.

        legend: list of (number, name). Rows continue in a new column to
        the right when y_bottom is reached.
        """
        if self.doc is None:
            self.create_document()

        row_height = 4.5

        self.msp.add_text(
            title,
            dxfattribs={"layer": "GA-TEXT", "height": 4.0}
        ).set_placement((x_left, y_top))

        y = y_top - 8.0
        x = x_left

        for number, name in legend:

            if y < y_bottom:
                x += column_width
                y = y_top - 8.0

            self.msp.add_text(
                f"{number} = {name}",
                dxfattribs={"layer": "GA-TEXT", "height": 2.5}
            ).set_placement((x, y))

            y -= row_height
    def save(self, file_path):
        """Save the DXF document."""
        if self.doc is None:
            raise RuntimeError("No DXF drawing has been created.")

        self.doc.saveas(file_path)
        return file_path