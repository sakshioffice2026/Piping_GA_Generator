
import sys
import os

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
    QGroupBox
)

from PySide6.QtCore import Qt


class PipingGAApplication(QMainWindow):

    def __init__(self):
        super().__init__()

        self.setWindowTitle("Piping GA Generator")
        self.setMinimumSize(1000, 700)

        self.fbx_path = ""
        self.output_folder = ""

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

        browse_fbx = QPushButton("Browse FBX")
        browse_fbx.clicked.connect(self.select_fbx)

        fbx_layout.addWidget(self.fbx_input)
        fbx_layout.addWidget(browse_fbx)

        fbx_group.setLayout(fbx_layout)
        main_layout.addWidget(fbx_group)

        # Output selection section
        output_group = QGroupBox("Drawing Output")
        output_layout = QHBoxLayout()

        self.output_input = QLineEdit()
        self.output_input.setPlaceholderText("Select output folder...")

        browse_output = QPushButton("Browse Folder")
        browse_output.clicked.connect(self.select_output)

        output_layout.addWidget(self.output_input)
        output_layout.addWidget(browse_output)

        output_group.setLayout(output_layout)
        main_layout.addWidget(output_group)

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

    def load_model(self):

        if not self.fbx_path:
            QMessageBox.warning(
                self,
                "Missing FBX",
                "Please select an FBX file first."
            )
            return

        self.log("FBX file selected successfully.")
        self.log("FBX geometry import will be implemented in File 2.")

        QMessageBox.information(
            self,
            "FBX Selected",
            "FBX file is ready for the import module."
        )

        self.generate_button.setEnabled(True)

    def generate_ga(self):

        if not self.fbx_path:
            QMessageBox.warning(
                self,
                "Missing Model",
                "Please select an FBX model."
            )
            return

        if not self.output_folder:
            QMessageBox.warning(
                self,
                "Missing Output",
                "Please select an output folder."
            )
            return

        self.log("GA generation requested.")
        self.log("Geometry and DXF modules are not connected yet.")


def main():

    app = QApplication(sys.argv)

    window = PipingGAApplication()
    window.show()

    sys.exit(app.exec())


if __name__ == "__main__":
    main()
