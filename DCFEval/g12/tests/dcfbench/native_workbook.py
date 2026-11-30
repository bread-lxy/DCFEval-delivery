"""Inspect and recalculate candidate workbooks in a trusted Linux verifier.

The module does not calculate financial reference values or assign rewards.
It launches a separate trusted worker so a blocking UNO call has a process
deadline. Inputs and output locations come from the caller's task contract.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shutil
import signal
import stat
import subprocess
import sys
import time
from typing import Literal, Mapping
from xml.etree import ElementTree
from zipfile import ZipFile

import openpyxl
from openpyxl.formula.tokenizer import Tokenizer, Token
from openpyxl.worksheet.cell_range import CellRange
from pydantic import BaseModel, ConfigDict, Field


class SubmissionError(ValueError):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


class _Cell(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    sheet: str = Field(min_length=1, max_length=31)
    cell: str = Field(min_length=1, max_length=20)


class _Bindings(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    version: Literal[2]
    inputs: dict[str, _Cell]


@dataclass(frozen=True)
class Submission:
    xlsx: Path
    source_sha256: str
    input_bindings: dict[str, dict[str, str]]
    output_bindings: dict[str, dict[str, str]]


def _sha(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def _regular(path: Path) -> Path:
    path = Path(path).absolute()
    try:
        info = path.lstat()
    except OSError as exc:
        raise SubmissionError("missing_file", f"Required file is unavailable: {path.name}") from exc
    if not stat.S_ISREG(info.st_mode):
        raise SubmissionError("not_regular_file", f"Required file must be a regular file: {path.name}")
    for parent in path.parents:
        if parent.is_symlink() or (hasattr(parent, "is_junction") and parent.is_junction()):
            raise SubmissionError("linked_parent", "Submission parent directories cannot be links")
    return path


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise SubmissionError("duplicate_json_key", f"Repeated JSON member: {key}")
        result[key] = value
    return result


def _reject_constant(value):
    raise SubmissionError("invalid_json_number", f"Nonstandard JSON constant: {value}")


def _cell(raw: Mapping) -> dict[str, str]:
    try:
        parsed = _Cell.model_validate(raw, strict=True)
        region = CellRange(parsed.cell)
        if (region.title is not None or any(value is None for value in region.bounds)
                or region.min_row != region.max_row or region.min_col != region.max_col
                or region.max_col > 16384 or region.max_row > 1048576):
            raise ValueError("Expected one XLSX cell")
        if any(char in parsed.sheet for char in "[]:*?/\\") or any(ord(char) < 32 for char in parsed.sheet):
            raise ValueError("Invalid worksheet name")
        return {"sheet": parsed.sheet, "cell": region.coord}
    except (ValueError, TypeError) as exc:
        raise SubmissionError("invalid_cell_binding", str(exc)) from exc


def read_input_bindings(source: Path | Mapping, required_inputs: set[str]) -> dict[str, dict[str, str]]:
    """Validate the same version 2 envelope from a Mapping or a JSON file."""
    try:
        if isinstance(source, Mapping):
            raw = dict(source)
        else:
            path = _regular(Path(source))
            if path.stat().st_size > 2 * 1024 * 1024:
                raise SubmissionError("bindings_too_large", "Bindings JSON exceeds 2 MiB")
            raw = json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=_unique, parse_constant=_reject_constant)
        if not isinstance(raw, Mapping) or type(raw.get("version")) is not int:
            raise SubmissionError("invalid_bindings", "Bindings version must be an integer")
        data = _Bindings.model_validate(raw, strict=True)
    except (ValueError, TypeError) as exc:
        if isinstance(exc, SubmissionError):
            raise
        raise SubmissionError("invalid_bindings", str(exc)) from exc
    if set(data.inputs) != set(required_inputs):
        raise SubmissionError("input_fields_differ", "Input fields must match the task contract exactly")
    return _normalize_inputs({name: item.model_dump() for name, item in data.inputs.items()})


def _normalize_inputs(bindings: Mapping[str, Mapping]) -> dict[str, dict[str, str]]:
    normalized = {name: _cell(value) for name, value in bindings.items()}
    destinations = [(value["sheet"].casefold(), value["cell"]) for value in normalized.values()]
    if len(set(destinations)) != len(destinations):
        raise SubmissionError("duplicate_input_cell", "Primitive inputs must occupy distinct editable cells")
    return normalized


def _check_formula_external(formula: str) -> None:
    """Recognize external formula mechanisms; this is not a formula evaluator."""
    try:
        tokens = Tokenizer(formula).items
    except Exception as exc:
        raise SubmissionError("uninspectable_formula", f"Formula tokenizer failed: {exc}") from exc
    for token in tokens:
        if token.type == Token.FUNC and token.subtype == Token.OPEN:
            name = token.value[:-1].rsplit(".", 1)[-1].upper()
            if name in {"DDE", "RTD", "WEBSERVICE"}:
                raise SubmissionError("external_formula", f"External-data function is unsupported: {name}")
        if token.type == Token.OPERAND and token.subtype == Token.RANGE:
            # Structured table references do not start with a workbook prefix.
            # This detector runs after openpyxl tokenization; it does not parse
            # or evaluate Excel expressions itself.
            if re.match(r"^'?(?:[^\[]*[\\/])?\[[^\]]+\][^!]*!", token.value):
                raise SubmissionError("external_formula", "External workbook formula reference is unsupported")
            if "|" in token.value and "!" in token.value and not token.value.startswith("'"):
                raise SubmissionError("external_formula", "Unquoted DDE-style reference is unsupported")


def inspect_submission(
    xlsx_path: Path, bindings: Path | Mapping, required_inputs: set[str],
    fixed_outputs: Mapping[str, Mapping],
) -> Submission:
    """Validate files and locations, without trusting candidate formula caches."""
    source = _regular(xlsx_path)
    if source.suffix.lower() != ".xlsx":
        raise SubmissionError("wrong_workbook_type", "The submitted workbook must be XLSX")
    if source.stat().st_size > 128 * 1024 * 1024:
        raise SubmissionError("workbook_too_large", "XLSX exceeds the 128 MiB operational limit")
    inputs = read_input_bindings(bindings, required_inputs)
    outputs = {name: _cell(value) for name, value in fixed_outputs.items()}
    if not outputs:
        raise SubmissionError("missing_output_contract", "The trusted task must specify output cells")
    before = _sha(source)
    try:
        with ZipFile(source) as archive:
            if sum(info.file_size for info in archive.infolist()) > 512 * 1024 * 1024:
                raise SubmissionError("expanded_workbook_too_large", "Expanded XLSX exceeds 512 MiB")
            names = [name.lower() for name in archive.namelist()]
            if len(names) != len(set(names)):
                raise SubmissionError("duplicate_zip_member", "XLSX contains duplicate package members")
            content_types = ElementTree.fromstring(archive.read("[Content_Types].xml"))
            types = [element.attrib.get("ContentType", "").lower() for element in content_types]
            if any("vbaproject" in kind or "macroenabled" in kind for kind in types) or any(name.endswith("vbaproject.bin") for name in names):
                raise SubmissionError("macros_not_allowed", "Macro content is not accepted")
            if any(name.startswith("xl/externallinks/") for name in names):
                raise SubmissionError("external_workbook_links", "External workbook links are not accepted")
            if "xl/connections.xml" in names or any(name.startswith("xl/querytables/") for name in names):
                raise SubmissionError("external_data_connections", "External data connections and query tables are unsupported")
            if any(name.startswith(("xl/embeddings/", "xl/macrosheets/", "xl/dialogsheets/")) for name in names):
                raise SubmissionError("embedded_or_legacy_active_content", "Embedded OLE/package objects and legacy macro sheets are unsupported")
            for name in archive.namelist():
                if name.lower().endswith(".rels"):
                    relationships = ElementTree.fromstring(archive.read(name))
                    for relation in relationships:
                        kind = relation.attrib.get("Type", "").rsplit("/", 1)[-1].lower()
                        external = relation.attrib.get("TargetMode", "").lower() == "external"
                        if kind in {"oleobject", "externallink", "externallinkpath", "connections", "querytable"} or (external and kind != "hyperlink"):
                            raise SubmissionError("external_relationship", "Only ordinary hyperlink external relationships are accepted")
                # Stream real XML nodes rather than traversing the worksheet's
                # claimed rectangular dimensions, which can contain huge gaps.
                if name.lower().startswith("xl/worksheets/") and name.lower().endswith(".xml") or name.lower() == "xl/workbook.xml":
                    with archive.open(name) as stream:
                        for _, element in ElementTree.iterparse(stream, events=("end",)):
                            local_name = element.tag.rsplit("}", 1)[-1]
                            if local_name in {"f", "definedName"} and element.text:
                                _check_formula_external("=" + element.text.lstrip("="))
                            element.clear()
        workbook = openpyxl.load_workbook(source, read_only=True, data_only=False, keep_links=True)
        try:
            if workbook._external_links:
                raise SubmissionError("external_workbook_links", "External workbook links are not accepted")
            for item in (*inputs.values(), *outputs.values()):
                if item["sheet"] not in workbook.sheetnames:
                    raise SubmissionError("missing_sheet", f"Bound worksheet is absent: {item['sheet']}")
                workbook[item["sheet"]][item["cell"]]
            # Static outputs and array/spill child cells remain acceptable here.
            # Numerical behavior under task changes is checked by the caller.
        finally:
            workbook.close()
    except SubmissionError:
        raise
    except Exception as exc:
        raise SubmissionError("unreadable_workbook", f"{type(exc).__name__}: {exc}") from exc
    if _sha(source) != before:
        raise SubmissionError("source_changed", "Workbook changed during inspection")
    return Submission(source, before, inputs, outputs)


def _finish_group(pid: int) -> None:
    try:
        os.killpg(pid, signal.SIGTERM)
    except ProcessLookupError:
        return
    time.sleep(0.2)
    try:
        os.killpg(pid, signal.SIGKILL)
    except ProcessLookupError:
        pass


def recalculate_submission(
    submission: Submission, overrides: Mapping[str, float | int | None], output_dir: Path,
    deadline_sec: float = 60.0,
) -> dict:
    """Run a fresh isolated worker; return engineering and cell observations."""
    if sys.platform != "linux":
        raise RuntimeError("Native workbook execution requires the documented Linux verifier")
    if isinstance(deadline_sec, bool) or not isinstance(deadline_sec, (int, float)) or not math.isfinite(deadline_sec) or deadline_sec <= 0:
        raise ValueError("deadline_sec must be finite and positive")
    edits = []
    for name, value in overrides.items():
        if name not in submission.input_bindings:
            raise SubmissionError("unknown_override", f"Undeclared input override: {name}")
        if value is not None:
            try:
                valid = not isinstance(value, bool) and isinstance(value, (int, float)) and math.isfinite(float(value))
            except (OverflowError, ValueError):
                valid = False
            if not valid:
                raise SubmissionError("invalid_override", "Input overrides must be finite spreadsheet numbers or null")
        edits.append({"field": name, **submission.input_bindings[name], "value": value})
    _regular(submission.xlsx)
    if _sha(submission.xlsx) != submission.source_sha256:
        raise SubmissionError("source_changed", "Workbook changed after inspection")
    directory = Path(output_dir).absolute()
    if directory.exists() or directory.is_symlink():
        raise ValueError("Native result directory must not already exist")
    if not directory.parent.is_dir() or any(parent.is_symlink() for parent in directory.parents):
        raise ValueError("Native result parent must be an existing trusted directory")
    directory.mkdir()
    working = directory / "working.xlsx"
    shutil.copyfile(submission.xlsx, working)
    copied_hash = _sha(working)
    if copied_hash != submission.source_sha256:
        raise SubmissionError("copy_changed", "Working copy does not match the inspected source")
    job = {"input": str(working), "output": str(directory / "recalculated.xlsx"),
           "result": str(directory / "worker_result.json"), "directory": str(directory),
           "inputs": submission.input_bindings, "outputs": submission.output_bindings, "overrides": edits}
    (directory / "job.json").write_text(json.dumps(job, allow_nan=False, indent=2) + "\n")
    trusted_package_root = Path(__file__).resolve().parent.parent
    bootstrap = "import sys;sys.path.insert(0,sys.argv[1]);from dcfbench._native_workbook_worker import main;main(sys.argv[2])"
    command = [sys.executable, "-I", "-c", bootstrap, str(trusted_package_root), str(directory / "job.json")]
    env = {"PATH": "/usr/bin:/bin", "HOME": str(directory), "LANG": "C.UTF-8", "LC_ALL": "C.UTF-8"}
    started_wall = time.time()
    started = time.monotonic()
    timed_out = False
    with (directory / "worker_stdout.txt").open("wb") as stdout, (directory / "worker_stderr.txt").open("wb") as stderr:
        process = subprocess.Popen(command, cwd=directory, env=env, stdout=stdout, stderr=stderr, start_new_session=True)
        try:
            return_code = process.wait(timeout=deadline_sec)
        except subprocess.TimeoutExpired:
            timed_out = True
            _finish_group(process.pid)
            return_code = process.wait(timeout=5)
        finally:
            # Also remove descendants left by a worker that exited unexpectedly.
            _finish_group(process.pid)
    elapsed = time.monotonic() - started
    wall_elapsed = time.time() - started_wall
    try:
        source_unchanged = _sha(submission.xlsx) == submission.source_sha256
    except OSError:
        source_unchanged = False
    record = {"status": "timeout" if timed_out or max(elapsed, wall_elapsed) > deadline_sec else "worker_failure", "worker_pid": process.pid,
              "return_code": return_code, "deadline_sec": deadline_sec, "elapsed_seconds": elapsed,
              "wall_elapsed_seconds": wall_elapsed, "source_sha256": submission.source_sha256,
              "working_copy_sha256": copied_hash, "command": command, "environment_keys": sorted(env),
              "source_unchanged": source_unchanged}
    worker_result = directory / "worker_result.json"
    if worker_result.is_file():
        record["worker"] = json.loads(worker_result.read_text())
        if record["status"] != "timeout" and return_code == 0:
            record["status"] = record["worker"]["status"]
    if not record["source_unchanged"]:
        record["status"] = "source_changed"
    result_file = directory / "recalculated.xlsx"
    if result_file.is_file():
        record["output_sha256"] = _sha(result_file)
    (directory / "result.json").write_text(json.dumps(record, ensure_ascii=False, indent=2, allow_nan=False) + "\n")
    return record
