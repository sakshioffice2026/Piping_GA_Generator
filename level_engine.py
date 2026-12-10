"""
level_engine.py - splits piping geometry into elevation levels so that each
level can be drawn as its own plan view.

Two modes:
  * MANUAL: cut_elevations_m=[2.5, 3.1]  -> 3 levels (below 2.5, 2.5-3.1, above 3.1)
  * AUTO  : clusters of long horizontal pipe separated by min_gap_m.

Vertical edges are never drawn in a level plan. Each other edge goes to the
level band that contains its middle point.

Each level holds a geometry dict in the same format as GeometryEngine output,
so ProjectionEngine.project(level["geometry"], "PLAN") works directly.

Test from PowerShell:
    python level_engine.py "D:\\path\\to\\model.fbx" 2.5 3.1
"""

import sys

import numpy as np


class LevelEngine:

    def __init__(
        self,
        cut_elevations_m=None,
        min_gap_m=0.6,
        bin_m=0.05,
        min_weight_fraction=0.01,
        vertical_ratio=0.9,
        min_edge_m=0.5
    ):
        self.cut_elevations_m = sorted(cut_elevations_m) if cut_elevations_m else []
        self.min_gap_m = min_gap_m
        self.bin_m = bin_m
        self.min_weight_fraction = min_weight_fraction
        self.vertical_ratio = vertical_ratio
        self.min_edge_m = min_edge_m

        self.levels = []

        self._hist = None
        self._hist_z_min = 0.0
        self._bin_units = 1.0

    # ------------------------------------------------------------------
    def split(self, line_geometry, unit_meters=0.001):
        """Returns a list of levels, lowest first."""

        self.levels = []
        self._hist = None

        per_line = {}
        mid_z_all = []
        weight_all = []

        min_edge_units = self.min_edge_m / unit_meters

        for name, data in line_geometry.items():

            verts = np.asarray(data.get("vertices", []), dtype=np.float64)
            edges = np.asarray(data.get("edges", []), dtype=np.int64)

            if len(verts) == 0 or len(edges) == 0:
                continue

            a = verts[edges[:, 0]]
            b = verts[edges[:, 1]]

            delta = b - a
            length = np.linalg.norm(delta, axis=1)
            dz = np.abs(delta[:, 2])

            not_vertical = dz < self.vertical_ratio * np.maximum(length, 1e-12)
            mid_z = (a[:, 2] + b[:, 2]) / 2.0

            per_line[name] = (verts, edges, mid_z, not_vertical)

            horizontal = (
                (dz < 0.05 * np.maximum(length, 1e-12))
                & (length >= min_edge_units)
            )

            mid_z_all.append(mid_z[horizontal])
            weight_all.append(length[horizontal])

        if not per_line:
            return self.levels

        z = np.concatenate(mid_z_all) if mid_z_all else np.zeros(0)
        w = np.concatenate(weight_all) if weight_all else np.zeros(0)

        has_hist = len(z) > 0 and w.sum() > 0

        if has_hist:
            bin_units = self.bin_m / unit_meters
            z_min = float(z.min())
            idx = np.floor((z - z_min) / bin_units).astype(np.int64)
            hist = np.bincount(idx, weights=w)

            self._hist = hist
            self._hist_z_min = z_min
            self._bin_units = bin_units

        if self.cut_elevations_m:
            boundaries = self._make_manual_levels(unit_meters)
        else:
            if not has_hist:
                return self.levels
            boundaries = self._make_auto_levels(unit_meters)

        if not self.levels:
            return self.levels

        # ---- assign edges to levels ---------------------------------
        for name, (verts, edges, mid_z, not_vertical) in per_line.items():

            band = np.searchsorted(boundaries, mid_z, side="right")

            for level_index, level in enumerate(self.levels):

                sel = (band == level_index) & not_vertical

                if not sel.any():
                    continue

                chosen = edges[sel]
                used = np.unique(chosen.ravel())

                remap = np.full(len(verts), -1, dtype=np.int64)
                remap[used] = np.arange(len(used))

                new_edges = remap[chosen]

                level["geometry"][name] = {
                    "line_number": name,
                    "vertices": [tuple(p) for p in verts[used].tolist()],
                    "edges": [tuple(e) for e in new_edges.tolist()],
                }

                level["edge_count"] += len(new_edges)

        return self.levels

    # ------------------------------------------------------------------
    def _make_manual_levels(self, unit_meters):

        cuts = self.cut_elevations_m

        for i in range(len(cuts) + 1):

            lo = None if i == 0 else cuts[i - 1]
            hi = None if i == len(cuts) else cuts[i]

            if lo is None:
                label = f"BELOW EL +{hi:.2f} m"
                elev = hi
            elif hi is None:
                label = f"ABOVE EL +{lo:.2f} m"
                elev = lo
            else:
                label = f"EL +{lo:.2f} TO +{hi:.2f} m"
                elev = (lo + hi) / 2.0

            self.levels.append({
                "name": f"LEVEL {i + 1}",
                "label": label,
                "elevation": elev / unit_meters,
                "elevation_m": elev,
                "band_lo": -np.inf if lo is None else lo / unit_meters,
                "band_hi": np.inf if hi is None else hi / unit_meters,
                "geometry": {},
                "edge_count": 0,
            })

        return np.array(cuts, dtype=np.float64) / unit_meters

    # ------------------------------------------------------------------
    def _make_auto_levels(self, unit_meters):

        hist = self._hist
        z_min = self._hist_z_min
        bin_units = self._bin_units

        gap_bins = max(int(round(self.min_gap_m / self.bin_m)), 1)

        occupied = np.nonzero(hist > 0)[0]

        clusters = []
        start = occupied[0]
        prev = occupied[0]

        for b in occupied[1:]:
            if b - prev > gap_bins:
                clusters.append((start, prev))
                start = b
            prev = b

        clusters.append((start, prev))

        total_weight = hist.sum()
        kept = []

        for first, last in clusters:

            weight = hist[first:last + 1].sum()

            if weight < self.min_weight_fraction * total_weight:
                continue

            bins = np.arange(first, last + 1)
            centre = (
                (hist[first:last + 1] * (bins + 0.5)).sum() / weight
            ) * bin_units + z_min

            kept.append({
                "z_lo": z_min + first * bin_units,
                "z_hi": z_min + (last + 1) * bin_units,
                "elevation": float(centre),
            })

        if not kept:
            return np.zeros(0)

        kept.sort(key=lambda c: c["elevation"])

        boundaries = np.array(
            [
                (kept[i]["z_hi"] + kept[i + 1]["z_lo"]) / 2.0
                for i in range(len(kept) - 1)
            ],
            dtype=np.float64
        )

        for number, info in enumerate(kept, start=1):

            self.levels.append({
                "name": f"LEVEL {number}",
                "label": f"EL +{info['elevation'] * unit_meters:.2f} m",
                "elevation": info["elevation"],
                "elevation_m": info["elevation"] * unit_meters,
                "band_lo": (
                    -np.inf if number == 1 else float(boundaries[number - 2])
                ),
                "band_hi": (
                    np.inf if number == len(kept) else float(boundaries[number - 1])
                ),
                "geometry": {},
                "edge_count": 0,
            })

        return boundaries

    # ------------------------------------------------------------------
    def print_summary(self):

        print("\nPIPE LEVELS")
        print("=" * 78)
        print(f"{'LEVEL':9} {'RANGE':30} {'LINES':>6} {'EDGES':>8}")
        print("-" * 78)

        for level in self.levels:

            print(
                f"{level['name']:9} "
                f"{level['label']:30} "
                f"{len(level['geometry']):6} "
                f"{level['edge_count']:8}"
            )

    def print_histogram(self, unit_meters, step_m=0.25):
        """Text histogram of long horizontal pipe length per elevation."""

        if self._hist is None:
            print("No histogram data.")
            return

        print("\nELEVATION HISTOGRAM (row = from this elevation up to +0.25 m)")
        print("=" * 78)

        rows = {}

        for i, weight in enumerate(self._hist):

            if weight <= 0:
                continue

            z_units = self._hist_z_min + (i + 0.5) * self._bin_units
            key = int(np.floor(z_units * unit_meters / step_m))
            rows[key] = rows.get(key, 0.0) + float(weight)

        peak = max(rows.values())

        for key in sorted(rows):

            bar = "#" * max(int(50 * rows[key] / peak), 1)

            print(f"{key * step_m:7.2f} m  {rows[key] * unit_meters:9.1f} m  {bar}")


def _main():

    if len(sys.argv) < 2:
        print('Usage: python level_engine.py "path\\to\\model.fbx" [cut1_m cut2_m ...]')
        sys.exit(1)

    from fbx_loader import FBXLoader
    from geometry_engine import GeometryEngine

    cuts = [float(x) for x in sys.argv[2:]]

    model = FBXLoader().load(sys.argv[1])
    geometry = GeometryEngine().extract(model)

    engine = LevelEngine(cut_elevations_m=cuts)
    engine.split(geometry, model.unit_meters)
    engine.print_summary()
    engine.print_histogram(model.unit_meters)


if __name__ == "__main__":
    _main()