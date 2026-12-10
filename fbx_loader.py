
import os
from dataclasses import dataclass, field


@dataclass
class FBXObject:
    name: str
    object_type: str
    parent: str = ""
    children: list = field(default_factory=list)
    vertices: list = field(default_factory=list)
    triangles: list = field(default_factory=list)


class FBXLoader:

    def __init__(self):
        self.file_path = ""
        self.objects = []
        self.scene = None

    def validate_file(self, file_path):

        if not file_path:
            raise ValueError("No FBX file selected.")

        if not os.path.isfile(file_path):
            raise FileNotFoundError("FBX file does not exist.")

        if not file_path.lower().endswith(".fbx"):
            raise ValueError("Selected file is not an FBX file.")

        return True

    def load(self, file_path):

        self.validate_file(file_path)

        self.file_path = file_path
        self.objects = []

        try:
            import ufbx

            # Load FBX scene
            self.scene = ufbx.load_file(file_path)

            self._inspect_scene()

            return {
                "success": True,
                "file": os.path.basename(file_path),
                "object_count": len(self.objects),
                "objects": self.objects
            }

        except ImportError as exc:
            raise RuntimeError(
                "ufbx package is not installed. "
                "Run: pip install ufbx"
            ) from exc

        except Exception as exc:
            raise RuntimeError(
                f"Unable to load FBX file: {exc}"
            ) from exc

    def _inspect_scene(self):

        if self.scene is None:
            return

        # Inspect scene nodes.
        for node in self.scene.nodes:

            name = getattr(node, "name", "") or "Unnamed"

            parent_name = ""

            parent = getattr(node, "parent", None)

            if parent is not None:
                parent_name = getattr(parent, "name", "")

            attributes = getattr(node, "attrib", None)

            object_type = "EMPTY"

            vertices = []
            triangles = []

            if attributes is not None:

                attribute_type = type(attributes).__name__

                if "Mesh" in attribute_type:

                    object_type = "MESH"

                    vertices = self._get_vertices(attributes)
                    triangles = self._get_triangles(attributes)

            self.objects.append(
                FBXObject(
                    name=name,
                    object_type=object_type,
                    parent=parent_name,
                    vertices=vertices,
                    triangles=triangles
                )
            )

    def _get_vertices(self, mesh):

        vertices = []

        try:
            for vertex in mesh.vertices:
                vertices.append(
                    (
                        float(vertex.x),
                        float(vertex.y),
                        float(vertex.z)
                    )
                )

        except Exception:
            pass

        return vertices

    def _get_triangles(self, mesh):

        triangles = []

        try:
            for face in mesh.faces:

                indices = getattr(face, "indices", None)

                if indices is not None:
                    triangles.append(tuple(indices))

        except Exception:
            pass

        return triangles

    def get_object_names(self):

        return [
            obj.name
            for obj in self.objects
        ]

    def get_mesh_objects(self):

        return [
            obj
            for obj in self.objects
            if obj.object_type == "MESH"
        ]

    def get_summary(self):

        mesh_count = len(self.get_mesh_objects())

        return {
            "file": os.path.basename(self.file_path),
            "total_objects": len(self.objects),
            "mesh_objects": mesh_count,
            "empty_objects": len(self.objects) - mesh_count
        }
