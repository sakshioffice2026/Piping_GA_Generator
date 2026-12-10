"""
run_ga.py - end-to-end command-line test of the existing modules.

FBX -> fbx_loader -> geometry_engine -> projection_engine -> ga_generator
    -> dxf_exporter -> DXF file

Usage (PowerShell, from D:\\Piping_GA_Generator):
    python run_ga.py "D:\\path\\to\\model.fbx" "output\\test_ga.dxf"
"""

import os
import sys
import time


def main():

    if len(sys.argv) < 3:
        print('Usage: python run_ga.py "path\\to\\model.fbx" "output\\result.dxf"')
        sys.exit(1)

    fbx_path = sys.argv[1]
    dxf_path = sys.argv[2]

    from fbx_loader import FBXLoader
    from geometry_engine import GeometryEngine
    from projection_engine import ProjectionEngine
    from ga_generator import GAGenerator
    from dxf_exporter import DXFExporter

    t0 = time.time()

    print("1/5 Loading FBX...")
    model = FBXLoader().load(fbx_path)
    print(f"    lines={len(model.lines)}  ({time.time() - t0:.1f}s)")

    print("2/5 Extracting geometry...")
    engine = GeometryEngine()
    line_geometry = engine.extract(model)
    print(f"    lines with geometry={len(line_geometry)}  errors={len(engine.errors)}")

    print("3/5 Projecting views...")
    views = ProjectionEngine().generate_all_views(line_geometry)
    for name, data in views.items():
        edges = sum(len(d["edges"]) for d in data.values())
        print(f"    {name}: edges={edges}")

    print("4/5 Arranging GA sheet...")
    ga = GAGenerator()
    layout = ga.generate(views)
    ga.print_summary()

    print("5/5 Writing DXF...")
    exporter = DXFExporter()
    exporter.create_document()
    for view_name in ("PLAN", "FRONT", "SIDE"):
        exporter.export_view(layout[view_name])

    os.makedirs(os.path.dirname(os.path.abspath(dxf_path)), exist_ok=True)
    exporter.save(dxf_path)

    size_kb = os.path.getsize(dxf_path) / 1024.0
    print("")
    print(f"DXF saved : {os.path.abspath(dxf_path)}")
    print(f"DXF size  : {size_kb:.0f} KB")
    print(f"Layers    : {len(exporter.doc.layers)}")
    print(f"Total time: {time.time() - t0:.1f}s")


if __name__ == "__main__":
    main()
