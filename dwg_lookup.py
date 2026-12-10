"""
dwg_lookup.py
Maps an ISO line label (model line name) to the DWG NUMBER in
lines_spec.xlsx, sheet "PIPE LINE SUMMARY" (column I).

Put lines_spec.xlsx in the project folder (next to this file).

Drawing file names: the finished per-line isometric DXFs are read from the
folder D:\\dxf (or a folder "dxf" next to this file). The DWG number written
in each drawing's title block (50_xxx_xxxxx) links the drawing to its line,
so get_name() returns the drawing file name (without .dxf).
"""

import os
import re
import difflib
import warnings

import openpyxl

DRAWING_DIRS = (r"D:\dxf", "dxf")     # "dxf" is relative to this file
DWG_PATTERN = re.compile(r"50_\d{3}_\d{5}")
_DRAWING_CACHE = {}

SHEET_NAME = "PIPE LINE SUMMARY"
NAME_COL = 1     # column A
DWG_COL = 9      # column I

# model line label -> Excel row in sheet "PIPE LINE SUMMARY"
ROW_MAP = {
    "CIP-01 OR CIP-52-R": 283,
    "CIP-02-R": 285,
    "CIP-02-S": 281,
    "CIP-03-S": 284,
    "CIP-05-S": 119,
    "CIP-1.1": 293,
    "CIP-1.1-STO UNIT 211": 204,
    "CIP-2.3": 294,
    "CIP-41-R": 112,
    "CIP-41-S": 40,
    "CIP-42-R": 120,
    "CIP-42-S": 113,
    "CIP-50-R": 203,
    "CIP-50-S": 205,
    "CIP-51-R": 25,
    "CIP-52-R": 156,
    "CIP-53-R (UNIT-203)": 55,
    "CIP-54-R (UNIT204B)": 88,
    "CIP-54-R_ CIP-03-R (UNIT-210)": 194,
    "CIP-55-R": 100,
    "CIP-56-R": 133,
    "CIP-57-R": 186,
    "CIP-60-S": 196,
    "CIP-R-1.1": 291,
    "CIP-R-2.3": 234,
    "DEM WHEY OR CIP-05-S": 132,
    "ED BRINE OR DETERGENTS OR CIP-S4": 87,
    "ED DEMIN WHEY TO PASTEURIZER": 61,
    "EFFLUENT FEED OR CIP-03-S": 169,
    "EFFLUENT OR CIP-03-S": 193,
    "HCL 33% FOOD GRADE TO UNIT 204 A-311": 72,
    "HCL 33% FOOD GRADE TO UNIT 204 A-311(CAUSTIC)": 72,
    "HCL 33% FOOD GRADE TO UNIT 208-800": 153,
    "N-614 TO N-613 UNIT 206": 292,
    "NF PERM FROM NF MODULE OR CIP-03": 83,
    "NF PERMEATE OR CIP-03": 84,
    "NF RETENTATE OR CIP-43": 41,
    "NITRIC ACID_ HNO3 50%": 277,
    "NITRIC ACID_ HNO3 50% (CAUSTIC)": 277,
    "NITRIC ACID_ HNO3 50% 204B-401": 81,
    "NITRIC ACID_ HNO3 50%-205-505": 103,
    "NaOH": 268,
    "NaOH (CAUSTIC)": 268,
    "NaOH-204A-310": 71,
    "NaOH-205-506": 104,
    "NaOH-208-801": 154,
    "PAST WHEY TO ANION BALANCE TANK OR CIP-04-S": 99,
    "PASTEURIZED WHEY_ CIP-01-S_ CIP-49-S": 11,
    "RO WATER FROM STORAGE OR CIP-57-S": 215,
    "RO WATER OR CIP-49-S": 5,
    "RO WATER OR CIP-51-S": 18,
    "RO WATER OR CIP-52 TO CHEM DILL (UNIT-208)": 208,
    "RO WATER OR CIP-53-S": 42,
    "RO WATER OR CIP-54-S FROM UNIT 211": 67,
    "RO WATER OR CIP-55-S": 105,
    "RO WATER OR CIP-56-S": 157,
    "RO WATER OR CIP-58 TO DENIM WHEY TANKS": 213,
    "RO WATER OR CIP-59-S": 280,
    "RO WATER TO STORAGE OR CIP-60-S": 167,
    "RO WATER_ CHEMICAL OR CIP-52-S (DIRTY-1.1-S)": 27,
    "RO WATER_ CHEMICALS OR CIP-56 TO UNIT-206": 122,
    "SOFT-WATER-714 TO 701": 239,
    "SOFT-WATER-715 TO 304": 240,
    "SOFT-WATER-715 TO 308": 69,
    "SOFT-WATER-715 TO 402": 82,
    "SOFT-WATER-716 TO 209": 47,
    "SOFT-WATER-716 TO 216": 52,
    "SOFT-WATER-720 TO 910": 176,
    "SOFT-WATER-720 TO 916": 182,
    "SOFT-WATER-724 TO 686": 191,
    "SOFT-WATER-725 TO 945": 201,
    "SOFT-WATER-726 TO 664": 232,
    "SOFT-WATER-IN-712": 238,
    "SPECIAL REGENERATION": 136,
    "ULTRASIL-110": 45,
    "ULTRASIL-110 TO 209": 174,
    "ULTRASIL-67": 43,
    "ULTRASIL-67 TO 204A": 74,
    "ULTRASIL-67 TO 209": 172,
    "ULTRASIL-69": 44,
    "ULTRASIL-69 TO 204A": 73,
    "ULTRASIL-69 TO 209": 173,
}


def _norm(text):
    return re.sub(r"[^A-Z0-9]", "", str(text).upper())


def _texts_of(entities):
    """Yield every text string found in a DXF entity list."""
    for e in entities:
        kind = e.dxftype()
        if kind == "TEXT":
            yield e.dxf.text
        elif kind == "MTEXT":
            yield e.text
        elif kind == "INSERT":
            for a in e.attribs:
                yield a.dxf.text
        elif kind == "ATTDEF":
            yield e.dxf.text


def _scan_drawings(folder, known):
    """{dwg number: drawing file name} for every DXF in the folder."""
    key = (folder, tuple(sorted(known)))
    if key in _DRAWING_CACHE:
        return _DRAWING_CACHE[key]

    import ezdxf

    found = {}
    for file_name in sorted(os.listdir(folder)):
        if not file_name.lower().endswith(".dxf"):
            continue
        stem = os.path.splitext(file_name)[0]
        path = os.path.join(folder, file_name)

        number = None
        try:
            doc = ezdxf.readfile(path)
            sources = [layout for layout in doc.layouts]
            sources += [block for block in doc.blocks]
            candidates = []
            for source in sources:
                for text in _texts_of(source):
                    candidates += DWG_PATTERN.findall(text or "")
            for c in candidates:
                if c in known:
                    number = c
                    break
            if number is None and candidates:
                number = candidates[0]
        except Exception:
            pass

        if number is None:
            m = DWG_PATTERN.search(stem)
            number = m.group(0) if m else None

        if number and number not in found:
            found[number] = stem

    _DRAWING_CACHE[key] = found
    return found


class DwgLookup:

    def __init__(self, xlsx_path=None, drawings_dir=None):
        if xlsx_path is None:
            xlsx_path = os.path.join(
                os.path.dirname(os.path.abspath(__file__)),
                "lines_spec.xlsx"
            )

        self.available = False
        self.dwg_by_row = {}
        self.by_name = {}

        if os.path.isfile(xlsx_path):
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                wb = openpyxl.load_workbook(xlsx_path, data_only=True)
            if SHEET_NAME in wb.sheetnames:
                ws = wb[SHEET_NAME]
                for row_no, row in enumerate(
                    ws.iter_rows(values_only=True), start=1
                ):
                    name = row[NAME_COL - 1]
                    dwg = row[DWG_COL - 1]
                    if name and dwg and str(dwg).strip().startswith("50_"):
                        self.dwg_by_row[row_no] = str(dwg).strip()
                        self.by_name.setdefault(
                            _norm(re.sub(r"\(.*?\)", "", str(name))),
                            str(dwg).strip()
                        )
                self.available = True

        self.keys = {_norm(k): v for k, v in ROW_MAP.items()}

        self.name_by_dwg = {}
        folders = [drawings_dir] if drawings_dir else [
            DRAWING_DIRS[0],
            os.path.join(os.path.dirname(os.path.abspath(__file__)),
                         DRAWING_DIRS[1]),
        ]
        for folder in folders:
            if folder and os.path.isdir(folder):
                try:
                    self.name_by_dwg.update(
                        _scan_drawings(folder, set(self.dwg_by_row.values()))
                    )
                except Exception:
                    pass

    def get_name(self, label):
        """Drawing file name (no .dxf) of the line's isometric, '' if none."""
        return self.name_by_dwg.get(self.get(label), "")

    def get(self, label):
        """DWG NUMBER for an ISO label ('' if not found)."""
        if not self.available:
            return ""

        key = _norm(label)

        row_no = self.keys.get(key)
        if row_no is None:
            close = difflib.get_close_matches(
                key, list(self.keys), n=1, cutoff=0.92
            )
            if close:
                row_no = self.keys[close[0]]
        if row_no is not None:
            return self.dwg_by_row.get(row_no, "")

        plain = _norm(re.sub(r"\(.*?\)", "", str(label)))
        if plain in self.by_name:
            return self.by_name[plain]
        close = difflib.get_close_matches(
            plain, list(self.by_name), n=1, cutoff=0.85
        )
        return self.by_name[close[0]] if close else ""