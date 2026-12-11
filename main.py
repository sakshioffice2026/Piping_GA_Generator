import datetime
import os
import sys
import traceback

from PySide6.QtWidgets import (
    QApplication,
    QMainWindow,
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QPushButton,
    QLabel,
    QLineEdit,
    QFileDialog,
    QTextEdit,
    QMessageBox,
    QGroupBox,
    QProgressBar
)

from PySide6.QtCore import Qt, QThread, Signal


# ----------------------------------------------------------------------
# background tasks
# ----------------------------------------------------------------------
class Worker(QThread):

    log = Signal(str)
    progress = Signal(int)
    done = Signal(object)
    failed = Signal(str)

    def __init__(self, function):
        super().__init__()
        self.function = function

    def run(self):
        try:
            result = self.function(self.log.emit, self.progress.emit)
            self.done.emit(result)
        except Exception as exc:
            self.failed.emit(f"{exc}\n\n{traceback.format_exc()}")


def load_task(fbx_path):

    def task(log, progress):

        from fbx_loader import FBXLoader

        def report(message, fraction):
            progress(int(fraction * 100))

        log("Loading FBX model...")
        model = FBXLoader().load(fbx_path, progress=report)

        log(f"Units: 1 file unit = {model.unit_meters} m")
        log(f"Piping lines found: {len(model.lines)}")
        log(f"Pipe parts: {sum(len(l.parts) for l in model.lines)}")
        log(f"Support parts: {sum(len(l.support_parts) for l in model.lines)}")
        log(f"Load time: {model.load_seconds:.1f} s")

        progress(100)
        return model

    return task


def generate_task(model, fbx_path, out_dir, cut_elevations):

    def task(log, progress):

        from geometry_engine import GeometryEngine
        from projection_engine import ProjectionEngine
        from ga_generator import GAGenerator
        from dxf_exporter import DXFExporter
        from level_engine import LevelEngine
        from run_levels import write_sheet

        os.makedirs(out_dir, exist_ok=True)

        stem = os.path.splitext(os.path.basename(fbx_path))[0].replace(" ", "_")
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

        # ---- main GA sheet: Plan / Front / Side ---------------------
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
            ]
        )

        ga_path = os.path.join(out_dir, f"{stem}_GA_{tag}.dxf")
        exporter.save(ga_path)
        written.append(ga_path)
        log(f"Saved: {os.path.basename(ga_path)}  (1:{int(ga.scale_denominator)})")

        # ---- level plans --------------------------------------------
        if cut_elevations:

            log("Splitting pipes into elevation levels...")
            progress(50)

            levels = LevelEngine(
                cut_elevations_m=cut_elevations
            ).split(geometry, model.unit_meters)

            for number, level in enumerate(levels):

                plan = projector.project(level["geometry"], "PLAN")

                path = os.path.join(
                                    out_dir, f"{stem}_{level['name'].replace(' ', '_')}_{tag}.dxf"
                )

                title = f"PLAN - {level['name']} ({level['label']})"

                scale, _ = write_sheet(plan, title, path)

                written.append(path)
                log(f"Saved: {os.path.basename(path)}  (1:{int(scale)})")

                progress(50 + int(35 * (number + 1) / max(len(levels), 1)))

        # ---- isometric sheet ----------------------------------------
        log("Writing isometric sheet...")
        progress(90)

        iso_path = os.path.join(out_dir, f"{stem}_ISO_{tag}.dxf")
        scale, _ = write_sheet(
            views["ISO"], "ISOMETRIC VIEW", iso_path, numbered=True
        )

        written.append(iso_path)
        log(f"Saved: {os.path.basename(iso_path)}  (1:{int(scale)})")

        progress(100)
        return written

    return task


# ----------------------------------------------------------------------
# main window
# ----------------------------------------------------------------------
class PipingGAApplication(QMainWindow):

    def __init__(self):
        super().__init__()

        self.setWindowTitle("Piping GA Generator")
        self.setMinimumSize(1000, 700)

        self.fbx_path = ""
        self.output_folder = os.path.join(
            os.path.dirname(os.path.abspath(__file__)), "output"
        )

        self.model = None
        self.worker = None

        self.setup_ui()

    def setup_ui(self):

        central_widget = QWidget()
        self.setCentralWidget(central_widget)

        main_layout = QVBoxLayout(central_widget)

        title = QLabel("PIPING GENERAL ARRANGEMENT GENERATOR")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title.setStyleSheet(
            "font-size: 22px; font-weight: bold; padding: 15px;"
        )

        main_layout.addWidget(title)

        # FBX selection section
        fbx_group = QGroupBox("3D Model Input")
        fbx_layout = QHBoxLayout()

        self.fbx_input = QLineEdit()
        self.fbx_input.setPlaceholderText("Select FBX model...")
        self.fbx_input.setReadOnly(True)

        browse_fbx = QPushButton("Browse FBX")
        browse_fbx.clicked.connect(self.select_fbx)

        fbx_layout.addWidget(self.fbx_input)
        fbx_layout.addWidget(browse_fbx)

        fbx_group.setLayout(fbx_layout)
        main_layout.addWidget(fbx_group)

        # Output selection section
        output_group = QGroupBox("Drawing Output")
        output_layout = QHBoxLayout()

        self.output_input = QLineEdit(self.output_folder)
        self.output_input.setReadOnly(True)

        browse_output = QPushButton("Browse Folder")
        browse_output.clicked.connect(self.select_output)

        output_layout.addWidget(self.output_input)
        output_layout.addWidget(browse_output)

        output_group.setLayout(output_layout)
        main_layout.addWidget(output_group)

        # Level settings
        level_group = QGroupBox("Level Plans")
        level_layout = QHBoxLayout()

        level_layout.addWidget(
            QLabel("Cut elevations in metres (comma separated, empty = no level plans):")
        )

        self.cuts_input = QLineEdit("2.5, 3.1")
        level_layout.addWidget(self.cuts_input)

        level_group.setLayout(level_layout)
        main_layout.addWidget(level_group)

        # Main operations
        operation_layout = QHBoxLayout()

        self.load_button = QPushButton("Load FBX Model")
        self.load_button.clicked.connect(self.load_model)

        self.generate_button = QPushButton("Generate Piping GA")
        self.generate_button.clicked.connect(self.generate_ga)
        self.generate_button.setEnabled(False)

        operation_layout.addWidget(self.load_button)
        operation_layout.addWidget(self.generate_button)

        main_layout.addLayout(operation_layout)

        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        main_layout.addWidget(self.progress_bar)

        # Status display
        status_group = QGroupBox("Application Status")
        status_layout = QVBoxLayout()

        self.status_display = QTextEdit()
        self.status_display.setReadOnly(True)

        status_layout.addWidget(self.status_display)
        status_group.setLayout(status_layout)

        main_layout.addWidget(status_group)

        self.log("Piping GA Generator initialized.")
        self.log("Select an FBX model to begin.")

    def log(self, message):

        self.status_display.append(message)

    def set_busy(self, busy):

        self.load_button.setEnabled(not busy)
        self.generate_button.setEnabled((not busy) and self.model is not None)

    def select_fbx(self):

        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "Select FBX Model",
            "",
            "FBX Files (*.fbx)"
        )

        if file_path:
            self.fbx_path = file_path
            self.fbx_input.setText(file_path)

            self.model = None
            self.generate_button.setEnabled(False)

            self.log("FBX selected: " + os.path.basename(file_path))

    def select_output(self):

        folder = QFileDialog.getExistingDirectory(
            self,
            "Select Output Folder"
        )

        if folder:
            self.output_folder = folder
            self.output_input.setText(folder)

            self.log("Output folder selected: " + folder)

    def start_worker(self, function, on_done):

        self.progress_bar.setValue(0)
        self.set_busy(True)

        self.worker = Worker(function)
        self.worker.log.connect(self.log)
        self.worker.progress.connect(self.progress_bar.setValue)
        self.worker.done.connect(on_done)
        self.worker.failed.connect(self.on_failed)
        self.worker.start()

    def on_failed(self, message):

        self.log("ERROR: " + message)
        self.set_busy(False)

        QMessageBox.critical(self, "Error", message.split("\n")[0])

    def load_model(self):

        if not self.fbx_path:
            QMessageBox.warning(
                self,
                "Missing FBX",
                "Please select an FBX file first."
            )
            return

        self.start_worker(load_task(self.fbx_path), self.on_loaded)

    def on_loaded(self, model):

        self.model = model
        self.set_busy(False)
        self.log("Model loaded. Ready to generate.")

    def parse_cuts(self):

        text = self.cuts_input.text().replace(",", " ").split()

        try:
            return [float(item) for item in text]
        except ValueError:
            return None

    def generate_ga(self):

        if self.model is None:
            QMessageBox.warning(
                self,
                "Model not loaded",
                "Please load the FBX model first."
            )
            return

        if not self.output_folder:
            QMessageBox.warning(
                self,
                "Missing Output",
                "Please select an output folder."
            )
            return

        cuts = self.parse_cuts()

        if cuts is None:
            QMessageBox.warning(
                self,
                "Invalid elevations",
                "Cut elevations must be numbers, e.g. 2.5, 3.1"
            )
            return

        self.log("Generating drawings...")

        self.start_worker(
            generate_task(
                self.model,
                self.fbx_path,
                self.output_folder,
                cuts
            ),
            self.on_generated
        )

    def on_generated(self, files):

        self.set_busy(False)
        self.log(f"Done. {len(files)} DXF files written to: {self.output_folder}")

        QMessageBox.information(
            self,
            "Finished",
            f"{len(files)} DXF files written to:\n{self.output_folder}"
        )


def main():

    app = QApplication(sys.argv)

    window = PipingGAApplication()
    window.show()

    sys.exit(app.exec())


if __name__ == "__main__":
    main()