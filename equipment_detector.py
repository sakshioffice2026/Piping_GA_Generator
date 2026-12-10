
class EquipmentDetector:
    """Detects equipment objects in an FBX scene."""

    EQUIPMENT_KEYWORDS = (
        "pump",
        "vessel",
        "tank",
        "exchanger",
        "compressor",
        "column",
        "reactor",
        "filter",
        "blower",
        "boiler",
        "equipment"
    )

    def detect(self, scene_objects):
        """
        Identify equipment using object names.

        Expected input:
            [
                {
                    "name": "Pump-101",
                    "vertices": [(x, y, z), ...]
                }
            ]
        """
        equipment = []

        for obj in scene_objects:
            name = obj.get("name", "")
            normalized_name = name.lower()

            if any(
                keyword in normalized_name
                for keyword in self.EQUIPMENT_KEYWORDS
            ):
                vertices = obj.get("vertices", [])

                if vertices:
                    center = self.calculate_center(vertices)
                else:
                    center = (0.0, 0.0, 0.0)

                equipment.append({
                    "name": name,
                    "center": center,
                    "source_object": name
                })

        return equipment

    @staticmethod
    def calculate_center(vertices):
        """Calculate the centre of an object's bounding box."""
        min_x = min(point[0] for point in vertices)
        max_x = max(point[0] for point in vertices)

        min_y = min(point[1] for point in vertices)
        max_y = max(point[1] for point in vertices)

        min_z = min(point[2] for point in vertices)
        max_z = max(point[2] for point in vertices)

        return (
            (min_x + max_x) / 2,
            (min_y + max_y) / 2,
            (min_z + max_z) / 2
        )
