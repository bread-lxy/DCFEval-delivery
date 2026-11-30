"""Strict versioned JSON for the finite financial calibration recipes."""
import json
from typing import Literal

from pydantic import BaseModel, ConfigDict

from .calibration import CalibrationSpec, required_inputs


class CalibrationDocument(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True, allow_inf_nan=False)

    version: Literal[1]
    specification: CalibrationSpec


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f'Duplicate JSON member: {key}')
        result[key] = value
    return result


def _reject_constant(value):
    raise ValueError(f'Nonstandard JSON constant: {value}')


def loads_calibration(text: str | bytes) -> CalibrationSpec:
    raw = json.loads(text, object_pairs_hook=_unique_object, parse_constant=_reject_constant)
    if not isinstance(raw, dict) or type(raw.get('version')) is not int:
        raise ValueError('Calibration document requires an integer version')
    document = CalibrationDocument.model_validate_json(text, strict=True, extra='forbid')
    required_inputs(document.specification)
    return document.specification


def dumps_calibration(specification: CalibrationSpec) -> str:
    required_inputs(specification)
    return CalibrationDocument(version=1, specification=specification).model_dump_json(indent=2) + '\n'


def calibration_json_schema() -> dict:
    return CalibrationDocument.model_json_schema(mode='serialization')
