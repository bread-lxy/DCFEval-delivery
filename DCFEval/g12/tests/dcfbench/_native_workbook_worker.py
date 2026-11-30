"""Trusted Linux UNO worker, launched only by native_workbook.

No financial formulas, scoring, downloads, or candidate Python imports.
"""
from pathlib import Path
import json
import math
import subprocess
import time
import uuid


def _save(path, record):
    pending = path.with_suffix(".pending")
    pending.write_text(json.dumps(record, ensure_ascii=False, indent=2, allow_nan=False) + "\n")
    pending.replace(path)


def _snapshot(cell):
    kind = cell.getType().value
    error = cell.getError()
    result_type = int(cell.getPropertyValue("FormulaResultType2")) if kind == "FORMULA" else None
    if error:
        state, value = "error", None
    elif kind == "EMPTY":
        state, value = "empty", None
    elif kind == "VALUE" or (kind == "FORMULA" and result_type == 1):
        value = cell.getValue()
        state = "number" if math.isfinite(value) else "nonfinite"
        if not math.isfinite(value):
            value = None
    else:
        state, value = "text", cell.getString()
    return {"type": kind, "state": state, "value": value, "text": cell.getString(),
            "formula": cell.getFormula() if kind == "FORMULA" else None,
            "formula_result_type": result_type, "error_code": error}


def main(job_path):
    # A JSON file created by the trusted parent is the only job source.
    job = json.loads(Path(job_path).read_text())
    directory = Path(job["directory"])
    result_path = Path(job["result"])
    record = {"status": "running", "phase": "import", "errors": [], "overrides": []}
    _save(result_path, record)
    process = document = desktop = None
    stdout = stderr = None
    try:
        import uno
        from com.sun.star.beans import PropertyValue
        from com.sun.star.document.MacroExecMode import NEVER_EXECUTE
        from com.sun.star.document.UpdateDocMode import NO_UPDATE

        def prop(name, value):
            item = PropertyValue()
            item.Name, item.Value = name, value
            return item

        pipe = "dcfeval_" + uuid.uuid4().hex
        stdout = (directory / "libreoffice_stdout.txt").open("wb")
        stderr = (directory / "libreoffice_stderr.txt").open("wb")
        process = subprocess.Popen([
            "/usr/bin/libreoffice", "--headless", "--norestore", "--nodefault", "--nolockcheck",
            "-env:UserInstallation=" + (directory / "lo_profile").as_uri(),
            "--accept=pipe,name=" + pipe + ";urp;StarOffice.ComponentContext",
        ], stdout=stdout, stderr=stderr)
        record.update(phase="connect", libreoffice_pid=process.pid, transport="private UNO pipe",
                      load_policy={"MacroExecutionMode": "NEVER_EXECUTE", "UpdateDocMode": "NO_UPDATE", "ReadOnly": False},
                      iteration_enabled=False)
        _save(result_path, record)
        context = uno.getComponentContext()
        resolver = context.ServiceManager.createInstanceWithContext("com.sun.star.bridge.UnoUrlResolver", context)
        while True:
            if process.poll() is not None:
                raise RuntimeError("LibreOffice exited before UNO was ready")
            try:
                remote = resolver.resolve("uno:pipe,name=" + pipe + ";urp;StarOffice.ComponentContext")
                break
            except Exception:
                time.sleep(0.1)  # The parent owns the process deadline.
        desktop = remote.ServiceManager.createInstanceWithContext("com.sun.star.frame.Desktop", remote)
        record["phase"] = "load"
        _save(result_path, record)
        document = desktop.loadComponentFromURL(
            Path(job["input"]).as_uri(), "_blank", 0,
            (prop("Hidden", True), prop("ReadOnly", False), prop("MacroExecutionMode", NEVER_EXECUTE),
             prop("UpdateDocMode", NO_UPDATE)),
        )
        if document is None:
            raise RuntimeError("LibreOffice returned no spreadsheet")
        document.IsIterationEnabled = False
        if document.IsIterationEnabled:
            raise RuntimeError("LibreOffice did not disable iterative calculation")
        document.enableAutomaticCalculation(False)
        # Formula-backed primitive inputs may have stale saved caches or a
        # manual calculation mode. Observe their calculated original values.
        record["phase"] = "calculate_original"
        _save(result_path, record)
        document.calculateAll()
        record["original_recalculated"] = True

        def cell(binding):
            return document.Sheets.getByName(binding["sheet"]).getCellRangeByName(binding["cell"])

        # Resolve every target before the first edit.
        targets = [(edit, cell(edit)) for edit in job["overrides"]]
        record["inputs_before"] = {name: _snapshot(cell(binding)) for name, binding in job["inputs"].items()}
        record["phase"] = "apply_inputs"
        _save(result_path, record)
        for edit, target in targets:
            change = {**edit, "before": _snapshot(target)}
            if edit["value"] is None:
                target.setFormula("")
            else:
                target.setValue(float(edit["value"]))
            after = _snapshot(target)
            expected_state = "empty" if edit["value"] is None else "number"
            expected_value = None if edit["value"] is None else float(edit["value"])
            change.update(after=after, verified=after["state"] == expected_state and after["value"] == expected_value)
            record["overrides"].append(change)
            _save(result_path, record)
            if not change["verified"]:
                raise RuntimeError(f"Input override did not take effect: {edit['field']}")
        record["phase"] = "calculate"
        _save(result_path, record)
        document.calculateAll()
        record["inputs_after"] = {name: _snapshot(cell(binding)) for name, binding in job["inputs"].items()}
        record["outputs"] = {name: _snapshot(cell(binding)) for name, binding in job["outputs"].items()}
        record["phase"] = "save"
        _save(result_path, record)
        document.storeToURL(Path(job["output"]).as_uri(),
                            (prop("FilterName", "Calc MS Excel 2007 XML"), prop("Overwrite", False)))
        # A formula error is a cell observation, not a failed UNO engine call.
        record["status"] = "success"
    except Exception as exc:
        record["status"] = "scenario_setup_failure" if record["phase"] == "apply_inputs" else "engine_failure"
        record["errors"].append({"phase": record["phase"], "type": type(exc).__name__, "message": str(exc)})
    finally:
        if document is not None:
            try:
                document.close(True)
            except Exception as exc:
                record["status"] = "engine_failure"
                record["errors"].append({"phase": "close", "type": type(exc).__name__, "message": str(exc)})
        if desktop is not None:
            try:
                desktop.terminate()
            except Exception:
                pass
        if process is not None and process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=2)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=2)
        for stream in (stdout, stderr):
            if stream is not None:
                stream.close()
        record["phase"] = "complete"
        _save(result_path, record)
