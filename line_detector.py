
class LineDetector:

    SUPPORT_SUFFIXES = (
        "_support",
        "_supports"
    )

    LINE_PREFIX = "CIP-"

    def __init__(self):
        self.lines = {}
        self.support_objects = []
        self.unassigned_objects = []

    def is_support(self, name):

        name = str(name).strip().lower()

        return any(
            name.endswith(suffix)
            for suffix in self.SUPPORT_SUFFIXES
        )

    def is_line_group(self, name):

        name = str(name).strip()

        return name.upper().startswith(self.LINE_PREFIX)

    def detect(self, objects):

        self.lines = {}
        self.support_objects = []
        self.unassigned_objects = []

        # Create a parent lookup.
        object_lookup = {
            obj.name: obj
            for obj in objects
        }

        # Identify all piping line groups.
        line_groups = [
            obj for obj in objects
            if self.is_line_group(obj.name)
        ]

        for line in line_groups:

            line_number = line.name.strip()

            self.lines[line_number] = {
                "line_number": line_number,
                "objects": [],
                "supports": []
            }

        # Assign each object to its nearest
        # recognised parent piping line.
        for obj in objects:

            if self.is_support(obj.name):

                self.support_objects.append(obj)
                continue

            current = obj
            assigned_line = None
            visited = set()

            while current is not None:

                if current.name in visited:
                    break

                visited.add(current.name)

                if self.is_line_group(current.name):
                    assigned_line = current.name
                    break

                parent_name = getattr(
                    current, "parent", ""
                )

                current = object_lookup.get(parent_name)

            if assigned_line:

                self.lines[assigned_line]["objects"].append(obj)

            elif not self.is_line_group(obj.name):

                self.unassigned_objects.append(obj)

        return self.get_results()

    def get_results(self):

        return {
            "total_lines": len(self.lines),
            "lines": self.lines,
            "support_objects": self.support_objects,
            "unassigned_objects": self.unassigned_objects
        }

    def print_summary(self):

        print("\nPIPING LINE IDENTIFICATION")
        print("=" * 45)

        for line_number, data in self.lines.items():

            print(
                f"{line_number}: "
                f"{len(data['objects'])} objects"
            )

        print("\nSupport objects:",
              len(self.support_objects))

        print("Unassigned objects:",
              len(self.unassigned_objects))
