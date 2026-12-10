"""
spec_lookup.py
Maps an ISO line label (model line name) to the Excel line number from
lines_spec.xlsx, sheet "LINES SPECIFICATION".

Put lines_spec.xlsx in the project folder (next to this file).
"""

import os
import re
import difflib
import warnings

import openpyxl

SHEET_NAME = "LINES SPECIFICATION"

# model line label -> Excel row in sheet "LINES SPECIFICATION"
ROW_MAP = {
    "CIP-01 OR CIP-52-R": 32,
    "CIP-02-R": 35,
    "CIP-02-S": 34,
    "CIP-03-S": 36,
    "CIP-05-S": 106,
    "CIP-1.1-STO UNIT 211": 170,
    "CIP-2.3": 169,
    "CIP-41-R": 90,
    "CIP-41-S": 41,
    "CIP-42-R": 107,
    "CIP-42-S": 91,
    "CIP-50-R": 168,
    "CIP-50-S": 169,
    "CIP-51-R": 25,
    "CIP-52-R": 130,
    "CIP-53-R (UNIT-203)": 49,
    "CIP-54-R (UNIT204B)": 82,
    "CIP-54-R_ CIP-03-R (UNIT-210)": 159,
    "CIP-55-R": 92,
    "CIP-56-R": 112,
    "CIP-57-R": 142,
    "CIP-60-S": 161,
    "DEM WHEY OR CIP-05-S": 111,
    "ED BRINE OR DETERGENTS OR CIP-S4": 158,
    "ED DEMIN WHEY TO PASTEURIZER": 71,
    "EFFLUENT FEED OR CIP-03-S": 139,
    "EFFLUENT OR CIP-03-S": 164,
    "HCL 33% FOOD GRADE TO UNIT 204 A-311": 68,
    "HCL 33% FOOD GRADE TO UNIT 204 A-311(CAUSTIC)": 68,
    "HCL 33% FOOD GRADE TO UNIT 208-800": 230,
    "NF PERM FROM NF MODULE OR CIP-03": 80,
    "NF PERMEATE OR CIP-03": 54,
    "NF RETENTATE OR CIP-43": 56,
    "NITRIC ACID_ HNO3 50%": 95,
    "NITRIC ACID_ HNO3 50% (CAUSTIC)": 95,
    "NITRIC ACID_ HNO3 50% 204B-401": 77,
    "NITRIC ACID_ HNO3 50%-205-505": 95,
    "NaOH": 96,
    "NaOH (CAUSTIC)": 96,
    "NaOH-204A-310": 67,
    "NaOH-205-506": 96,
    "NaOH-208-801": 137,
    "PAST WHEY TO ANION BALANCE TANK OR CIP-04-S": 103,
    "PASTEURIZED WHEY_ CIP-01-S_ CIP-49-S": 20,
    "RO WATER FROM STORAGE OR CIP-57-S": 141,
    "RO WATER OR CIP-49-S": 12,
    "RO WATER OR CIP-51-S": 24,
    "RO WATER OR CIP-52 TO CHEM DILL (UNIT-208)": 129,
    "RO WATER OR CIP-53-S": 42,
    "RO WATER OR CIP-54-S FROM UNIT 211": 62,
    "RO WATER OR CIP-55-S": 97,
    "RO WATER OR CIP-56-S": 131,
    "RO WATER OR CIP-58 TO DENIM WHEY TANKS": 179,
    "RO WATER OR CIP-59-S": 33,
    "RO WATER TO STORAGE OR CIP-60-S": 155,
    "RO WATER_ CHEMICAL OR CIP-52-S (DIRTY-1.1-S)": 28,
    "RO WATER_ CHEMICALS OR CIP-56 TO UNIT-206": 108,
    "SOFT-WATER-714 TO 701": 120,
    "SOFT-WATER-715 TO 304": 64,
    "SOFT-WATER-715 TO 308": 65,
    "SOFT-WATER-715 TO 402": 78,
    "SOFT-WATER-716 TO 209": 47,
    "SOFT-WATER-716 TO 216": 48,
    "SOFT-WATER-720 TO 910": 152,
    "SOFT-WATER-720 TO 916": 153,
    "SOFT-WATER-724 TO 686": 162,
    "SOFT-WATER-725 TO 945": 167,
    "SOFT-WATER-726 TO 664": 211,
    "SOFT-WATER-IN-712": 195,
    "SPECIAL REGENERATION": 115,
    "ULTRASIL-110": 220,
    "ULTRASIL-110 TO 209": 221,
    "ULTRASIL-67": 214,
    "ULTRASIL-67 TO 204A": 216,
    "ULTRASIL-67 TO 209": 215,
    "ULTRASIL-69": 217,
    "ULTRASIL-69 TO 204A": 219,
    "ULTRASIL-69 TO 209": 218,
}


def _norm(text):
    return re.sub(r"[^A-Z0-9]", "", str(text).upper())


def _flange(value):
    """'715, DN50' -> '715'; 'FROM CENTRAL LINE' -> ''"""
    if value is None:
        return ""
    token = str(value).split(",")[0].strip()
    return token if re.fullmatch(r"[0-9]+[A-Za-z]?", token) else ""


class SpecLookup:

    def __init__(self, xlsx_path=None):
        if xlsx_path is None:
            xlsx_path = os.path.join(
                os.path.dirname(os.path.abspath(__file__)),
                "lines_spec.xlsx"
            )

        self.rows = {}
        self.available = False

        if os.path.isfile(xlsx_path):
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                wb = openpyxl.load_workbook(xlsx_path, data_only=True)
            if SHEET_NAME in wb.sheetnames:
                ws = wb[SHEET_NAME]
                for row_no in set(ROW_MAP.values()):
                    self.rows[row_no] = (
                        ws.cell(row=row_no, column=5).value,
                        ws.cell(row=row_no, column=6).value,
                        ws.cell(row=row_no, column=8).value,
                    )
                self.available = True

        self.keys = {_norm(k): v for k, v in ROW_MAP.items()}

    def _find_row(self, label):
        key = _norm(label)
        if key in self.keys:
            return self.keys[key]
        close = difflib.get_close_matches(
            key, list(self.keys), n=1, cutoff=0.9
        )
        return self.keys[close[0]] if close else None

    def get(self, label):
        """Excel line number text for an ISO label ('' if not found)."""
        if not self.available:
            return ""

        row_no = self._find_row(label)
        if row_no is None or row_no not in self.rows:
            return ""

        start, end, number = self.rows[row_no]

        if number and str(number).strip():
            return str(number).strip()

        a = _flange(start)
        b = _flange(end)
        if a or b:
            return f"{a or '-'}>{b or '-'} (R{row_no})"
        return f"(R{row_no})"
