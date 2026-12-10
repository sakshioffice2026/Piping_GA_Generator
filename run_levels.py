"""
run_levels.py - writes one DXF sheet per pipe level plan and one isometric sheet.

Usage (PowerShell, from D:\\Piping_GA_Generator):
    python run_levels.py "D:\\path\\to\\model.fbx" "output" 2.5 3.1

Arguments after the output folder are the cut elevations in metres.
Output files:
    <output>\\<model>_LEVEL_1.dxf, <model>_LEVEL_2.dxf, ... and <model>_ISO.dxf
"""

import os
import sys
import time


def write_sheet(view_data, title, file_path, numbered=False):

    from ga_generator import GAGenerator
    from dxf_exporter import DXFExporter
    from annotation_engine import AnnotationEngine
    ga = GAGenerator()

    if numbered:
        ga.legend_width = 110.0
    layout = ga.generate({"PLAN": view_data, "FRONT": {}, "SIDE": {}})

    main_view = layout["PLAN"]
    main_view["name"] = title

    exporter = DXFExporter()
    exporter.create_document()
    exporter.add_sheet_border(ga.sheet_width, ga.sheet_height, ga.margin)
    exporter.export_view(main_view)
    annotations = AnnotationEngine().create_annotations(
        main_view, numbered=numbered
    )
    exporter.export_annotations(annotations)

    if numbered and annotations["legend"]:
        from dwg_lookup import DwgLookup
        dwg = DwgLookup()
        legend_rows = [
            (number, name, dwg.get(name), dwg.get_name(name))
            for number, name in annotations["legend"]
        ]
        area = main_view["area"]
        exporter.export_legend(
            legend_rows,
            area["x"] + area["width"] + 10.0,
            ga.sheet_height - ga.margin - 15.0,
            ga.margin + 50.0
        )
    exporter.add_scale_note(ga.scale_denominator, ga.margin)
    exporter.save(file_path)
    import datetime

    exporter.add_title_block(
        ga.sheet_width,
        ga.sheet_height,
        ga.margin,
        [
            ("PROJECT", "PIPING GENERAL ARRANGEMENT"),
            ("DRAWING", title),
            ("SCALE", f"1:{int(ga.scale_denominator)}"),
            ("UNITS", "MILLIMETRES"),
            ("DATE", datetime.date.today().strftime("%d-%m-%Y")),
        ]
    )
    return ga.scale_denominator, len(main_view["edges"])


def main():

    if len(sys.argv) < 3:
        print('Usage: python run_levels.py "model.fbx" "output_folder" [cut1_m cut2_m ...]')
        sys.exit(1)

    fbx_path = sys.argv[1]
    out_dir = sys.argv[2]
    cuts = [float(x) for x in sys.argv[3:]]

    from fbx_loader import FBXLoader
    from geometry_engine import GeometryEngine
    from level_engine import LevelEngine
    from projection_engine import ProjectionEngine

    os.makedirs(out_dir, exist_ok=True)

    stem = os.path.splitext(os.path.basename(fbx_path))[0].replace(" ", "_")

    t0 = time.time()

    print("Loading FBX...")
    model = FBXLoader().load(fbx_path)

    print("Extracting geometry...")
    geometry = GeometryEngine().extract(model)

    projector = ProjectionEngine()

    print("Splitting levels...")
    levels = LevelEngine(cut_elevations_m=cuts).split(
        geometry, model.unit_meters
    )

    results = []

    for level in levels:

        plan = projector.project(level["geometry"], "PLAN")

        file_path = os.path.join(
            out_dir, f"{stem}_{level['name'].replace(' ', '_')}.dxf"
        )

        title = f"PLAN - {level['name']} ({level['label']})"

        scale, edges = write_sheet(
            plan, title, file_path, numbered=True
        )
        results.append((file_path, scale, edges))

    print("Writing isometric view...")
    iso = projector.project(geometry, "ISO")
    iso_path = os.path.join(out_dir, f"{stem}_ISO.dxf")
    scale, edges = write_sheet(iso, "ISOMETRIC VIEW", iso_path, numbered=True)
    results.append((iso_path, scale, edges))

    print("")
    print(f"{'FILE':60} {'SCALE':>8} {'EDGES':>8}")
    print("-" * 78)

    for file_path, scale, edges in results:
        print(f"{os.path.basename(file_path):60} 1:{int(scale):<6} {edges:8}")

    print(f"\nTotal time: {time.time() - t0:.1f}s")


if __name__ == "__main__":
    main()