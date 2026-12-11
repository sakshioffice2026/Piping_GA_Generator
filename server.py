import datetime
import json
import os
import re
import sys
import threading
import time
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

ROOT = os.path.dirname(os.path.abspath(__file__))
UI_DIR = os.path.join(ROOT, "ui")
UPLOAD_DIR = os.path.join(ROOT, "uploads")
sys.path.insert(0, ROOT)

PORT = 8000
PREVIEW_WIDTH = 1000.0
PREVIEW_MAX_SEGMENTS = 120000

STATE = {
    "state": "idle",
    "progress": 0,
    "log": [],
    "stats": {"lines": None, "pipe_parts": None, "support_parts": None},
    "files": [],
    "error": "",
    "preview": 0,
}
MODEL = {"model": None, "path": ""}
PREVIEW = {}
LOCK = threading.Lock()


def log(message):
    with LOCK:
        STATE["log"].append(message)


def progress(value):
    with LOCK:
        STATE["progress"] = int(value)


def set_state(value):
    with LOCK:
        STATE["state"] = value


def begin(state_name, keep_stats):
    with LOCK:
        STATE["state"] = state_name
        STATE["progress"] = 0
        STATE["log"] = []
        STATE["files"] = []
        STATE["error"] = ""
        STATE["preview"] = 0
        if not keep_stats:
            STATE["stats"] = {"lines": None, "pipe_parts": None, "support_parts": None}
    PREVIEW.clear()


def build_svg(view_data):
    segments = []
    for line_data in view_data.values():
        for start, end in line_data.get("edges", []):
            segments.append((start[0], start[1], end[0], end[1]))

    if not segments:
        return (
            '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100">'
            '</svg>'
        )

    min_x = min(min(s[0], s[2]) for s in segments)
    max_x = max(max(s[0], s[2]) for s in segments)
    min_y = min(min(s[1], s[3]) for s in segments)
    max_y = max(max(s[1], s[3]) for s in segments)

    width = max(max_x - min_x, 1e-9)
    height = max(max_y - min_y, 1e-9)
    scale = PREVIEW_WIDTH / max(width, height)

    view_w = width * scale
    view_h = height * scale

    seen = set()
    parts = []
    for x1, y1, x2, y2 in segments:
        a = (round((x1 - min_x) * scale, 1), round((max_y - y1) * scale, 1))
        b = (round((x2 - min_x) * scale, 1), round((max_y - y2) * scale, 1))
        if a == b:
            continue
        key = (a, b) if a <= b else (b, a)
        if key in seen:
            continue
        seen.add(key)
        parts.append(f"M{a[0]} {a[1]}L{b[0]} {b[1]}")

    if len(parts) > PREVIEW_MAX_SEGMENTS:
        step = len(parts) / float(PREVIEW_MAX_SEGMENTS)
        parts = [parts[int(i * step)] for i in range(PREVIEW_MAX_SEGMENTS)]

    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" '
        f'viewBox="-5 -5 {view_w + 10:.1f} {view_h + 10:.1f}" '
        f'preserveAspectRatio="xMidYMid meet">'
        f'<path d="{"".join(parts)}" fill="none" stroke="#2b4a5e" '
        f'stroke-width="1" vector-effect="non-scaling-stroke" '
        f'stroke-linecap="round"/>'
        f'</svg>'
    )


def run_load(fbx_path):
    try:
        from fbx_loader import FBXLoader

        def report(message, fraction):
            progress(int(fraction * 100))

        log("Loading FBX model...")
        model = FBXLoader().load(fbx_path, progress=report)

        MODEL["model"] = model
        MODEL["path"] = fbx_path

        with LOCK:
            STATE["stats"] = {
                "lines": len(model.lines),
                "pipe_parts": sum(len(l.parts) for l in model.lines),
                "support_parts": sum(len(l.support_parts) for l in model.lines),
            }

        log(f"Units: 1 file unit = {model.unit_meters} m")
        log(f"Piping lines found: {STATE['stats']['lines']}")
        log(f"Pipe parts: {STATE['stats']['pipe_parts']}")
        log(f"Support parts: {STATE['stats']['support_parts']}")
        log(f"Load time: {model.load_seconds:.1f} s")
        progress(100)
        set_state("loaded")

    except Exception as exc:
        with LOCK:
            STATE["error"] = f"{exc}\n{traceback.format_exc()}"
            STATE["state"] = "error"


def run_generate(out_dir, cut_elevations):
    try:
        from geometry_engine import GeometryEngine
        from projection_engine import ProjectionEngine
        from ga_generator import GAGenerator
        from dxf_exporter import DXFExporter
        from level_engine import LevelEngine
        from run_levels import write_sheet

        model = MODEL["model"]
        fbx_path = MODEL["path"]

        os.makedirs(out_dir, exist_ok=True)
        stem = os.path.splitext(os.path.basename(fbx_path))[0].replace(" ", "_")
        written = []
        run_no = 1
        for existing in os.listdir(out_dir):
            found = re.match(re.escape(stem) + r"_.*_(\d{3})\.dxf$", existing)
            if found:
                run_no = max(run_no, int(found.group(1)) + 1)
        tag = f"{run_no:03d}"
        log("Extracting pipe geometry...")
        progress(5)
        geometry = GeometryEngine().extract(model)

        log("Creating Plan, Front, Side and Isometric projections...")
        progress(20)
        projector = ProjectionEngine()
        views = projector.generate_all_views(geometry)

        log("Building drawing preview...")
        for view_name in ("PLAN", "FRONT", "SIDE"):
            PREVIEW[view_name] = build_svg(views[view_name])
        with LOCK:
            STATE["preview"] = int(time.time() * 1000)

        log("Writing general arrangement sheet...")
        progress(35)
        ga = GAGenerator()
        layout = ga.generate(views)

        exporter = DXFExporter()
        exporter.create_document()
        exporter.add_sheet_border(ga.sheet_width, ga.sheet_height, ga.margin)
        for view_name in ("PLAN", "FRONT", "SIDE"):
            exporter.export_view(layout[view_name])
        exporter.add_scale_note(ga.scale_denominator, ga.margin)
        exporter.add_title_block(
            ga.sheet_width,
            ga.sheet_height,
            ga.margin,
            [
                ("PROJECT", "PIPING GENERAL ARRANGEMENT"),
                ("DRAWING", "GENERAL ARRANGEMENT - PLAN / FRONT / SIDE"),
                ("SCALE", f"1:{int(ga.scale_denominator)}"),
                ("UNITS", "MILLIMETRES"),
                ("DATE", datetime.date.today().strftime("%d-%m-%Y")),
            ],
        )
        ga_path = os.path.join(out_dir, f"{stem}_GA_{tag}.dxf")
        exporter.save(ga_path)
        written.append(ga_path)
        log(f"Saved: {os.path.basename(ga_path)}  (1:{int(ga.scale_denominator)})")

        if cut_elevations:
            log("Splitting pipes into elevation levels...")
            progress(50)
            levels = LevelEngine(cut_elevations_m=cut_elevations).split(
                geometry, model.unit_meters
            )
            for number, level in enumerate(levels):
                plan = projector.project(level["geometry"], "PLAN")
                path = os.path.join(
                out_dir, f"{stem}_{level['name'].replace(' ', '_')}_{tag}.dxf"
                )
                title = f"PLAN - {level['name']} ({level['label']})"
                scale, _ = write_sheet(plan, title, path, numbered=True)
                written.append(path)
                log(f"Saved: {os.path.basename(path)}  (1:{int(scale)})")
                progress(50 + int(35 * (number + 1) / max(len(levels), 1)))

        log("Writing isometric sheet...")
        progress(90)
        iso_path = os.path.join(out_dir, f"{stem}_ISO_{tag}.dxf")
        scale, _ = write_sheet(views["ISO"], "ISOMETRIC VIEW", iso_path, numbered=True)
        written.append(iso_path)
        log(f"Saved: {os.path.basename(iso_path)}  (1:{int(scale)})")

        progress(100)
        with LOCK:
            STATE["files"] = written
        set_state("done")

    except Exception as exc:
        with LOCK:
            STATE["error"] = f"{exc}\n{traceback.format_exc()}"
            STATE["state"] = "error"


def safe_name(name):
    name = os.path.basename(name.replace("\\", "/"))
    name = re.sub(r"[^A-Za-z0-9._ -]", "_", name).strip(" .")
    return name or "model.fbx"


class Handler(BaseHTTPRequestHandler):

    def _send(self, code, body, content_type="application/json"):
        data = body if isinstance(body, bytes) else body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()
        self.wfile.write(data)

    def _json(self, code, obj):
        self._send(code, json.dumps(obj))

    def _body(self):
        length = int(self.headers.get("Content-Length", 0))
        if not length:
            return {}
        return json.loads(self.rfile.read(length).decode("utf-8"))

    def do_OPTIONS(self):
        self._send(204, b"")

    def do_GET(self):
        parsed = urlparse(self.path)
        route = parsed.path

        if route == "/api/status":
            with LOCK:
                self._json(200, STATE)
            return

        if route == "/api/preview":
            view = parse_qs(parsed.query).get("view", [""])[0].upper()
            svg = PREVIEW.get(view)
            if svg is None:
                self._send(404, "No preview", "text/plain")
                return
            self._send(200, svg, "image/svg+xml")
            return

        name = "index.html" if route in ("/", "") else route.lstrip("/")
        full = os.path.normpath(os.path.join(UI_DIR, name))
        if not full.startswith(UI_DIR) or not os.path.isfile(full):
            self._send(404, "Not found", "text/plain")
            return
        types = {".html": "text/html; charset=utf-8", ".css": "text/css", ".js": "text/javascript"}
        ext = os.path.splitext(full)[1].lower()
        with open(full, "rb") as f:
            self._send(200, f.read(), types.get(ext, "application/octet-stream"))

    def _upload(self, query):
        if STATE["state"] in ("loading", "generating"):
            self._json(409, {"error": "Busy"})
            return

        name = safe_name(query.get("name", ["model.fbx"])[0])
        if not name.lower().endswith(".fbx"):
            self._json(400, {"error": "Only .fbx files are accepted"})
            return

        length = int(self.headers.get("Content-Length", 0))
        if length <= 0:
            self._json(400, {"error": "Empty file"})
            return

        os.makedirs(UPLOAD_DIR, exist_ok=True)
        final_path = os.path.join(UPLOAD_DIR, name)
        temp_path = final_path + ".part"

        remaining = length
        with open(temp_path, "wb") as f:
            while remaining > 0:
                chunk = self.rfile.read(min(1024 * 1024, remaining))
                if not chunk:
                    break
                f.write(chunk)
                remaining -= len(chunk)

        if remaining > 0:
            os.remove(temp_path)
            self._json(400, {"error": "Upload interrupted"})
            return

        os.replace(temp_path, final_path)
        self._json(200, {"ok": True, "path": final_path})

    def do_POST(self):
        parsed = urlparse(self.path)
        route = parsed.path

        if route == "/api/upload":
            self._upload(parse_qs(parsed.query))
            return

        try:
            data = self._body()
        except Exception:
            self._json(400, {"error": "Bad request"})
            return

        if route == "/api/load":
            fbx_path = str(data.get("path", "")).strip().strip('"')
            if not os.path.isfile(fbx_path):
                self._json(400, {"error": f"File not found: {fbx_path}"})
                return
            if STATE["state"] in ("loading", "generating"):
                self._json(409, {"error": "Busy"})
                return
            begin("loading", keep_stats=False)
            threading.Thread(target=run_load, args=(fbx_path,), daemon=True).start()
            self._json(200, {"ok": True})
            return

        if route == "/api/generate":
            if MODEL["model"] is None:
                self._json(400, {"error": "Load an FBX model first"})
                return
            if STATE["state"] in ("loading", "generating"):
                self._json(409, {"error": "Busy"})
                return
            out_dir = str(data.get("out", "")).strip().strip('"') or os.path.join(ROOT, "output")
            try:
                cuts = [float(c) for c in data.get("cuts", [])]
            except ValueError:
                self._json(400, {"error": "Invalid cut elevation"})
                return
            begin("generating", keep_stats=True)
            threading.Thread(target=run_generate, args=(out_dir, cuts), daemon=True).start()
            self._json(200, {"ok": True})
            return

        self._json(404, {"error": "Unknown endpoint"})

    def log_message(self, fmt, *args):
        pass


if __name__ == "__main__":
    server = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    print(f"Piping GA server running: http://127.0.0.1:{PORT}/")
    print("Press Ctrl+C to stop.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass