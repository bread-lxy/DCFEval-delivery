"""Resolve task fields to workbook cells without imposing a worksheet layout.

Bindings identify where the candidate placed declared inputs and outputs. They
do not establish that the cells contain correct values or depend on each other;
those claims require native recalculation and separate financial checks.
"""
from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path
from typing import Mapping

from jsonschema import Draft202012Validator
from openpyxl.worksheet.cell_range import CellRange

BINDING_SCHEMA = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "type": "object", "required": ["version", "inputs", "outputs"], "additionalProperties": False,
    "properties": {
        "version": {"const": 1},
        "inputs": {"type": "object", "additionalProperties": {"$ref": "#/$defs/cell"}},
        "outputs": {"type": "object", "additionalProperties": {"$ref": "#/$defs/cell"}},
    },
    "$defs": {"cell": {"type": "object", "required": ["sheet", "cell"], "additionalProperties": False,
                       "properties": {"sheet": {"type": "string", "minLength": 1, "maxLength": 31},
                                      "cell": {"type": "string", "minLength": 1, "maxLength": 20}}}},
}


@dataclass(frozen=True, slots=True)
class CellBinding:
    sheet: str
    cell: str

    def read(self, workbook):
        if self.sheet not in workbook.sheetnames:
            raise ValueError(f"Bound worksheet does not exist: {self.sheet}")
        return workbook[self.sheet][self.cell]


@dataclass(frozen=True, slots=True)
class WorkbookBindings:
    inputs: Mapping[str, CellBinding]
    outputs: Mapping[str, CellBinding]

    def validate_workbook(self, workbook) -> None:
        for binding in (*self.inputs.values(), *self.outputs.values()):
            binding.read(workbook)


def _binding(raw: dict) -> CellBinding:
    # CellRange is openpyxl's Excel-address parser. No formula evaluation or
    # manually maintained address grammar is needed here.
    try:
        region = CellRange(raw["cell"])
    except (TypeError, ValueError) as error:
        raise ValueError("Cell binding must be a valid single-cell address") from error
    if (region.title is not None or any(value is None for value in region.bounds)
            or region.min_row != region.max_row or region.min_col != region.max_col):
        raise ValueError("Each binding must identify one cell; worksheet names use the separate sheet field")
    if region.max_col > 16384 or region.max_row > 1048576:
        raise ValueError("Cell binding exceeds XLSX worksheet bounds")
    return CellBinding(raw["sheet"], region.coord)


def bindings_from_mapping(data: dict, *, input_fields: set[str], output_fields: set[str]) -> WorkbookBindings:
    errors = sorted(Draft202012Validator(BINDING_SCHEMA).iter_errors(data), key=lambda error: str(list(error.path)))
    if errors:
        raise ValueError("Invalid bindings: " + errors[0].message)
    resolved = {}
    for group, fields in (("inputs", input_fields), ("outputs", output_fields)):
        observed = set(data[group])
        if observed != fields:
            raise ValueError(f"{group} fields differ; missing={sorted(fields-observed)}, unexpected={sorted(observed-fields)}")
        resolved[group] = {name: _binding(raw) for name, raw in data[group].items()}
    # Independent primitive inputs must remain independently editable. Output
    # aliases are allowed: two economic summaries can be equal by definition.
    input_cells = [(binding.sheet.casefold(), binding.cell) for binding in resolved["inputs"].values()]
    if len(input_cells) != len(set(input_cells)):
        raise ValueError("Distinct primitive input fields cannot share a cell")
    return WorkbookBindings(**resolved)


def read_bindings(path: Path, *, input_fields: set[str], output_fields: set[str]) -> WorkbookBindings:
    def reject_constant(value):
        raise ValueError(f"Nonstandard JSON numeric constant: {value}")
    def unique_object(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError(f"Duplicate JSON member: {key}")
            result[key] = value
        return result
    data = json.loads(path.read_text(encoding="utf-8-sig"), parse_constant=reject_constant,
                      object_pairs_hook=unique_object)
    return bindings_from_mapping(data, input_fields=input_fields, output_fields=output_fields)
