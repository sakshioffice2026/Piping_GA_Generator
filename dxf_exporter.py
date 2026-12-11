import re
import zlib

import ezdxf
from ezdxf.math import Vec2
from ezdxf.render import mleader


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
        layer_name = re.sub(r'[<>/\\":;?*|=`,]', "_", str(line_number))

        if layer_name not in self.doc.layers:
            self.doc.layers.new(
                name=layer_name,
                dxfattribs={"color": color}
            )

        return layer_name

    def _block_name(self, line_number):
        """Valid, unique DXF block name for a piping line."""
        base = "PIPE_" + re.sub(r'[<>/\\":;?*|=`,\s]', "_", str(line_number))
        base = base[:200]
        name = base
        counter = 2
        while name in self.doc.blocks:
            name = f"{base}_{counter}"
            counter += 1
        return name

    def export_view(self, arranged_view):
        """Draw the projected pipe edges, one DXF block per piping line."""
        if self.doc is None:
            self.create_document()

        try:
            from dwg_lookup import DwgLookup
            if getattr(self, "_dwg", None) is None:
                self._dwg = DwgLookup()
        except Exception:
            self._dwg = None

        by_line = {}
        for edge in arranged_view.get("edges", []):
            line_number = edge.get("line_number", "UNKNOWN")
            by_line.setdefault(line_number, []).append(edge)

        for line_number, edges in by_line.items():
            color_index = (
                zlib.crc32(str(line_number).encode("utf-8"))
                % len(self.line_colors)
            )

            layer = self.get_line_layer(
                line_number,
                self.line_colors[color_index]
            )

            block = self.doc.blocks.new(
                name=self._block_name(line_number)
            )

            for edge in edges:
                block.add_line(
                    edge["start"],
                    edge["end"],
                    dxfattribs={"layer": layer}
                )

            dwg_number = ""
            if self._dwg is not None and self._dwg.available:
                dwg_number = self._dwg.get(line_number)

            block.add_attdef(
                "LINE_NAME",
                (0, 0),
                str(line_number),
                dxfattribs={"layer": layer, "height": 2.5, "flags": 1}
            )
            block.add_attdef(
                "DWG_NUMBER",
                (0, -4),
                dwg_number,
                dxfattribs={"layer": layer, "height": 2.5, "flags": 1}
            )

            insert = self.msp.add_blockref(
                block.name,
                (0, 0),
                dxfattribs={"layer": layer}
            )
            insert.add_auto_attribs({
                "LINE_NAME": str(line_number),
                "DWG_NUMBER": dwg_number,
            })

        self.add_view_title(
            arranged_view.get("name", "VIEW"),
            arranged_view.get("area", {})
        )

    def export_annotations(self, annotation_data):
        """Draw each line number as one MLEADER (arrow at pipe + number)."""
        if self.doc is None:
            self.create_document()

        for annotation in annotation_data.get(
            "annotations", []
        ):
            anchor = annotation["leader_start"]
            end = annotation["leader_end"]
            line_number = annotation["line_number"]

            on_left = anchor[0] < end[0]

            builder = self.msp.add_multileader_mtext("Standard")
            builder.set_content(
                str(line_number),
                char_height=annotation_data.get("text_height", 3.0),
                alignment=(
                    mleader.TextAlignment.left
                    if on_left
                    else mleader.TextAlignment.right
                ),
            )
            builder.set_arrow_properties(
                size=annotation_data.get("text_height", 3.0) * 2.0 / 3.0
            )
            builder.add_leader_line(
                (
                    mleader.ConnectionSide.left
                    if on_left
                    else mleader.ConnectionSide.right
                ),
                [Vec2(anchor[0], anchor[1])],
            )

            builder.build(insert=Vec2(end[0], end[1]))
            builder.multileader.dxf.layer = "GA-LEADERS"
            builder.multileader.dxf.has_text_frame = 1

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
        column_width=110.0,
        title="LINE LIST"
    ):
        """
        Draw the line list as a ruled table beside a view.

        legend rows: (number, name)
                  or (number, name, dwg_number)
                  or (number, name, dwg_number, drawing_name)
        Columns: NO | LINE NUMBER | DWG NAME | DWG NUMBER | COUNT
        COUNT = how many rows of this sheet share the same DWG NAME
        (1 for a single row, and 1 for rows without a drawing name).
        """
        if self.doc is None:
            self.create_document()

        w_no = 6.0
        w_line = 40.0
        w_dname = 38.0
        w_dwg = 17.0
        w_count = column_width - (w_no + w_line + w_dname + w_dwg)
        row_h = 3.5
        text_h = 1.6
        name_h = 1.3

        x_line = w_no
        x_dname = x_line + w_line
        x_dwg = x_dname + w_dname
        x_count = x_dwg + w_dwg

        # count rows sharing the same drawing name
        name_counts = {}
        for row in legend:
            dname = row[3] if len(row) > 3 else ""
            if dname:
                name_counts[dname] = name_counts.get(dname, 0) + 1

        def line(x1, y1, x2, y2):
            self.msp.add_line(
                (x1, y1), (x2, y2), dxfattribs={"layer": "GA-TEXT"}
            )

        def text(value, x, y, height, cell_w=None):
            value = str(value)
            factor = 0.85
            if cell_w is not None and value:
                avail = cell_w - 1.5
                need = len(value) * height * 1.1
                if need * factor > avail:
                    factor = avail / need
                    if factor < 0.4:
                        factor = 0.4
                        height = avail / (len(value) * 1.1 * factor)
            self.msp.add_text(
                value,
                dxfattribs={
                    "layer": "GA-TEXT",
                    "height": height,
                    "width": factor
                }
            ).set_placement((x, y))

        self.msp.add_text(
            title,
            dxfattribs={"layer": "GA-TEXT", "height": 4.0}
        ).set_placement((x_left, y_top))

        table_top = y_top - 6.0
        available = table_top - y_bottom
        rows_per_column = max(1, int(available // row_h) - 1)

        columns = [
            legend[i:i + rows_per_column]
            for i in range(0, len(legend), rows_per_column)
        ]

        x = x_left

        for chunk in columns:

            y = table_top
            line(x, y, x + column_width, y)

            # header row
            ty = y - row_h + 1.0
            text("NO", x + 1.0, ty, text_h, w_no)
            text("LINE NUMBER", x + x_line + 1.0, ty, text_h, w_line)
            text("DWG NAME", x + x_dname + 1.0, ty, text_h, w_dname)
            text("DWG NUMBER", x + x_dwg + 1.0, ty, text_h, w_dwg)
            text("COUNT", x + x_count + 1.0, ty, text_h, w_count)
            y -= row_h
            line(x, y, x + column_width, y)

            # data rows
            for row in chunk:
                number = row[0]
                name = row[1]
                dwg = row[2] if len(row) > 2 else ""
                dname = row[3] if len(row) > 3 else ""
                count = name_counts.get(dname, 1) if dname else 1

                y_next = y - row_h
                ty = y_next + 1.0

                text(number, x + 1.0, ty, text_h, w_no)
                text(name, x + x_line + 1.0, ty, text_h, w_line)
                if dname:
                    text(dname, x + x_dname + 1.0, ty + 0.15, name_h, w_dname)
                text(dwg, x + x_dwg + 1.0, ty, text_h, w_dwg)
                text(count, x + x_count + 1.0, ty, text_h, w_count)

                line(x, y_next, x + column_width, y_next)
                y = y_next

            # vertical lines
            for xx in (
                x,
                x + x_line,
                x + x_dname,
                x + x_dwg,
                x + x_count,
                x + column_width
            ):
                line(xx, table_top, xx, y)

            x += column_width + 5.0

    def save(self, file_path):
        """Save the DXF document."""
        if self.doc is None:
            raise RuntimeError("No DXF drawing has been created.")

        self.doc.saveas(file_path)
        return file_path