"""Package explicit task materials using Harbor 0.27.0's own task schema.

This module copies files and checks packaging boundaries. It does not create
financial assumptions, reference answers, workbooks, tests, or rewards.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
import hashlib
from importlib.metadata import PackageNotFoundError, version
import json
import math
from pathlib import Path, PurePosixPath, PureWindowsPath
import re
import shutil
import tempfile
import unicodedata
from typing import Any


HARBOR_VERSION = "0.27.0"
_PUBLIC_SUFFIXES = {".pdf", ".html", ".htm", ".docx", ".xml", ".xbrl", ".csv", ".tsv", ".txt", ".md", ".json"}


class PackagingError(ValueError):
    """A packaging rejection, distinct from any financial/model score."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


@dataclass(frozen=True)
class TaskFile:
    source: Path
    destination: str


@dataclass(frozen=True)
class HarborEnvironment:
    base_image: str
    agent_timeout_sec: float
    verifier_timeout_sec: float
    cpus: int | float = 2
    memory_mb: int = 4096
    runtime_files: tuple[TaskFile, ...] = ()
    runtime_build_script: str | None = None
    build_timeout_sec: float = 3600


@dataclass(frozen=True)
class HarborTaskSpec:
    task_id: str
    instruction: str
    public_files: tuple[TaskFile, ...]
    solution_files: tuple[TaskFile, ...]
    test_files: tuple[TaskFile, ...]
    environment: HarborEnvironment
    verification_copies: tuple[str, ...] = ()
    artifact_paths: tuple[str, ...] = ("/app/output.xlsx", "/app/bindings.json")
    metadata: Mapping[str, Any] = field(default_factory=dict)
    task_version: str = "1.0.0"


@dataclass(frozen=True)
class PackagedTask:
    task_id: str
    path: Path
    manifest_sha256: str


@dataclass(frozen=True)
class _Input:
    source: Path
    destination: str
    sha256: str
    role: str


def _reject(code: str, message: str) -> None:
    raise PackagingError(code, message)


def _sha256(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def _key(value: str) -> str:
    return unicodedata.normalize("NFC", value).casefold()


def _relative_path(value: str) -> str:
    if not isinstance(value, str) or not value or "\\" in value:
        _reject("unsafe_path", "File destinations must be nonempty POSIX relative paths")
    path = PurePosixPath(value)
    if path.is_absolute() or PureWindowsPath(value).drive:
        _reject("unsafe_path", f"Absolute file destination is not allowed: {value!r}")
    for part in value.split("/"):
        if (
            part in {"", ".", ".."}
            or part != part.rstrip(". ")
            or PureWindowsPath(part).is_reserved()
            or any(ord(char) < 32 or char in '<>:"|?*' for char in part)
        ):
            _reject("unsafe_path", f"Unsafe file destination: {value!r}")
    return value


def _no_links(path: Path) -> Path:
    absolute = path.absolute()
    for item in (absolute, *absolute.parents):
        if item.is_symlink() or item.is_junction():
            _reject("linked_path", f"Symbolic links and junctions are not accepted: {item}")
    return absolute.resolve()


def _inputs(files: Sequence[TaskFile], role: str) -> tuple[_Input, ...]:
    prepared = []
    keys: set[str] = set()
    for item in files:
        destination = _relative_path(item.destination)
        key = _key(destination)
        if key in keys or any(key.startswith(old + "/") or old.startswith(key + "/") for old in keys):
            _reject("destination_collision", f"File destinations overlap in {role}: {destination}")
        keys.add(key)
        source = _no_links(Path(item.source))
        if not source.is_file():
            _reject("missing_file", f"Expected an explicitly selected regular file: {source}")
        prepared.append(_Input(source, destination, _sha256(source), role))
    return tuple(prepared)


def _official_api():
    try:
        installed = version("harbor")
    except PackageNotFoundError as exc:
        raise PackagingError("harbor_dependency", "Use an environment with harbor==0.27.0 installed") from exc
    if installed != HARBOR_VERSION:
        _reject("harbor_dependency", f"Expected harbor=={HARBOR_VERSION}; found {installed}")
    from harbor.lint import lint_task
    from harbor.lint.models import LintRule
    from harbor.models.task.config import TaskConfig
    from harbor.models.task.task import Task

    return TaskConfig, Task, lint_task, LintRule


def _configuration(spec: HarborTaskSpec, TaskConfig):
    env = spec.environment
    if not isinstance(spec.task_version, str) or not spec.task_version.strip():
        _reject("invalid_task_version", "Task package version must be an explicit nonempty string")
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:/-]*@sha256:[0-9a-f]{64}", env.base_image):
        _reject("unpinned_image", "Use an explicit registry image reference pinned to a sha256 digest")
    for name, value in (("agent_timeout_sec", env.agent_timeout_sec), ("verifier_timeout_sec", env.verifier_timeout_sec),
                        ("build_timeout_sec", env.build_timeout_sec), ("cpus", env.cpus)):
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value <= 0:
            _reject("invalid_environment", f"{name} must be finite and positive")
    if isinstance(env.memory_mb, bool) or not isinstance(env.memory_mb, int) or env.memory_mb <= 0:
        _reject("invalid_environment", "memory_mb must be a positive integer")
    for value in spec.artifact_paths:
        if not isinstance(value, str) or not value.startswith("/app/"):
            _reject("unsafe_artifact", "Collected candidate artifacts must be inside /app/")
        _relative_path(value.removeprefix("/app/"))
    try:
        return TaskConfig.model_validate({
            "schema_version": "1.4",
            "task": {"name": "dcfeval/" + spec.task_id, "version": spec.task_version},
            "metadata": dict(spec.metadata),
            "agent": {"timeout_sec": env.agent_timeout_sec},
            "verifier": {
                "timeout_sec": env.verifier_timeout_sec, "network_mode": "no-network",
                "environment_mode": "separate",
                "environment": {"os": "linux", "network_mode": "no-network", "cpus": env.cpus,
                                "memory_mb": env.memory_mb, "build_timeout_sec": env.build_timeout_sec},
            },
            "environment": {"os": "linux", "network_mode": "public", "cpus": env.cpus,
                            "memory_mb": env.memory_mb, "build_timeout_sec": env.build_timeout_sec},
            "artifacts": list(spec.artifact_paths),
        })
    except (ValueError, TypeError) as exc:
        raise PackagingError("invalid_harbor_config", str(exc)) from exc


def _copy(item: _Input, target: Path) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists():
        _reject("destination_collision", f"Refusing to overwrite {target}")
    shutil.copyfile(item.source, target)
    if _sha256(target) != item.sha256:
        _reject("source_changed", f"Input changed while packaging: {item.source}")


def write_harbor_tasks(specs: Sequence[HarborTaskSpec], output_dir: Path) -> tuple[PackagedTask, ...]:
    """Write a new dataset directory; existing paths are never updated.

    ``verification_copies`` explicitly names public destinations to duplicate
    under ``tests/input_snapshot/``. They are trusted original bytes, independent
    of the candidate's later changes to /app. All other public/private duplicate
    content is rejected. Caller review remains necessary for the semantic
    classification of public sources, runtime scripts, and financial tests.
    """
    TaskConfig, Task, lint_task, LintRule = _official_api()
    output = _no_links(Path(output_dir))
    if output.exists():
        _reject("output_exists", f"Output directory already exists: {output}")
    if not output.parent.is_dir():
        _reject("missing_parent", "Create the intended output parent directory explicitly")
    if not specs:
        _reject("empty_dataset", "No task specifications supplied")
    prepared = []
    ids = set()
    private_hashes = set()
    public_inputs = []
    for spec in specs:
        if not isinstance(spec.task_id, str) or not re.fullmatch(r"[a-z][a-z0-9_-]{0,79}", spec.task_id) or PureWindowsPath(spec.task_id).is_reserved():
            _reject("invalid_task_id", "task_id must be a portable lowercase ASCII directory name")
        if spec.task_id in ids:
            _reject("duplicate_task_id", f"Duplicate task_id: {spec.task_id}")
        ids.add(spec.task_id)
        if not isinstance(spec.instruction, str) or not spec.instruction.strip():
            _reject("missing_instruction", f"Instruction is empty for {spec.task_id}")
        public = _inputs(spec.public_files, "public")
        runtime = _inputs(spec.environment.runtime_files, "runtime")
        solution = _inputs(spec.solution_files, "solution")
        tests = _inputs(spec.test_files, "tests")
        if not public:
            _reject("missing_public_files", "Select the public source files explicitly")
        for item in public:
            public_path = PurePosixPath(item.destination)
            if public_path.suffix.lower() not in _PUBLIC_SUFFIXES or public_path.name.casefold() == "bindings.json":
                _reject("public_file_type", "Public files are original documents/conditions; do not supply workbooks, output bindings, executables, or archives")
        if "solve.sh" not in {p.destination for p in solution} or "test.sh" not in {p.destination for p in tests}:
            _reject("missing_entrypoint", "Caller must supply solution/solve.sh and tests/test.sh")
        for item in (*solution, *tests):
            if item.destination in {"solve.sh", "test.sh"} and not item.source.stat().st_size:
                _reject("missing_entrypoint", "Execution entrypoints must not be empty")
        for item in tests:
            if _key(item.destination).split("/")[0] in {"input_snapshot", "runtime"}:
                _reject("reserved_destination", "tests/input_snapshot and tests/runtime are owned by the packager")
        for item in (*solution, *tests):
            if PurePosixPath(item.destination).name.casefold() in {".harborignore", "dockerfile", "docker-compose.yaml", ".dockerignore"}:
                _reject("reserved_destination", "Private task files cannot redefine environment builds or exclude supplied verification files")
        build_script = spec.environment.runtime_build_script
        if runtime:
            if build_script is None or not build_script.endswith(".sh") or _relative_path(build_script) not in {p.destination for p in runtime}:
                _reject("missing_build_script", "runtime_files require an explicitly selected runtime_build_script")
        elif build_script is not None:
            _reject("missing_build_script", "No runtime files contain the requested build script")
        public_map = {p.destination: p for p in public}
        copies = tuple(_relative_path(p) for p in spec.verification_copies)
        if len({_key(p) for p in copies}) != len(copies) or any(p not in public_map for p in copies):
            _reject("invalid_verification_copy", "verification_copies must name distinct declared public destinations")
        private_hashes.update(p.sha256 for p in (*solution, *tests))
        public_inputs.extend((*public, *runtime))
        prepared.append((spec, _configuration(spec, TaskConfig), public, runtime, solution, tests, copies))
    for item in public_inputs:
        if item.sha256 in private_hashes:
            _reject("private_file_in_public", f"Public/runtime bytes also classified as private: {item.destination}; use verification_copies for original facts")

    selected_rules = {
        LintRule.INVALID_TASK_CONFIG, LintRule.UNKNOWN_CONFIG_FIELD, LintRule.INVALID_TASK_FILES,
        LintRule.UNUSED_HARBORIGNORE, LintRule.UNPINNED_IMAGE, LintRule.UNPINNED_PYTHON_DEPENDENCY,
        LintRule.OVERLAPPING_ARTIFACTS, LintRule.ARTIFACT_LOG_OVERLAP,
        LintRule.AGENT_IMAGE_TEST_LEAK, LintRule.VERIFIER_RUNTIME_INSTALL, LintRule.VERIFIER_NETWORK_DOWNLOAD,
        LintRule.SHARED_VERIFIER,
    }
    manifests = []
    # Only this new temporary directory is removed on failure; caller data stay intact.
    with tempfile.TemporaryDirectory(prefix=".harbor-package-", dir=output.parent) as temporary:
        stage = Path(temporary) / "dataset"
        stage.mkdir()
        for spec, config, public, runtime, solution, tests, copies in prepared:
            task = stage / spec.task_id
            task.mkdir()
            (task / "instruction.md").write_text(spec.instruction, encoding="utf-8")
            (task / "task.toml").write_text(config.model_dump_toml(), encoding="utf-8")
            for group, prefix in ((public, "environment/public"), (runtime, "environment/runtime"), (runtime, "tests/runtime"), (solution, "solution"), (tests, "tests")):
                for item in group:
                    _copy(item, task / prefix / item.destination)
            public_map = {p.destination: p for p in public}
            for name in copies:
                _copy(public_map[name], task / "tests/input_snapshot" / name)
            dockerfile = ["FROM " + spec.environment.base_image]
            if runtime:
                dockerfile.append("COPY runtime/ /opt/dcfeval-runtime/")
                dockerfile.append("WORKDIR /opt/dcfeval-runtime")
                dockerfile.append("RUN " + json.dumps(["/bin/sh", "/opt/dcfeval-runtime/" + spec.environment.runtime_build_script]))
            dockerfile.append("WORKDIR /app")
            (task / "environment/Dockerfile").write_text("\n".join([*dockerfile, "COPY public/ /app/"]) + "\n", encoding="utf-8")
            # Harbor builds this context independently and expects /tests/test.sh
            # to be present in the image. Candidate runtime mutations are not copied.
            (task / "tests/Dockerfile").write_text("\n".join([*dockerfile, "COPY . /tests/"]) + "\n", encoding="utf-8")
            try:
                parsed = Task(task)
                valid = Task.is_valid_dir(task)
                findings = lint_task(task, selected_rules=selected_rules)
                if not valid or not parsed.instruction.strip() or findings:
                    details = "; ".join(f"{p.rule}: {p.message}" for p in findings)
                    _reject("invalid_harbor_task", details or "Official task validation failed")
            except (OSError, ValueError, RuntimeError) as exc:
                if isinstance(exc, PackagingError):
                    raise
                raise PackagingError("invalid_harbor_task", str(exc)) from exc
            inventory = {p.relative_to(task).as_posix(): _sha256(p) for p in sorted(task.rglob("*")) if p.is_file()}
            manifest = {"version": 1, "task_id": spec.task_id, "harbor_version": HARBOR_VERSION,
                        "format_validation": "TaskConfig, Task, Task.is_valid_dir, selected official lint rules",
                        "financial_validation": "not_performed_by_packager",
                        "verifier_environment_mode": "separate",
                        "files": inventory, "verification_copies": {p: "tests/input_snapshot/" + p for p in copies}}
            path = task / "packaging_manifest.json"
            path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
            manifests.append((spec.task_id, _sha256(path)))
        # Reserve a new destination before moving; this cannot replace an existing path.
        _no_links(output)
        try:
            output.mkdir(exist_ok=False)
        except FileExistsError as exc:
            raise PackagingError("output_exists", f"Output appeared during packaging: {output}") from exc
        try:
            for task_id, _ in manifests:
                (stage / task_id).rename(output / task_id)
        except OSError:
            # Keep any published files for diagnosis. Never recursively delete a caller path.
            raise
        (output / "packaging_manifest.json").write_text(json.dumps({
            "version": 1, "harbor_version": HARBOR_VERSION,
            "tasks": {task_id: digest for task_id, digest in manifests},
            "financial_validation": "not_performed_by_packager",
        }, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return tuple(PackagedTask(task_id, output / task_id, digest) for task_id, digest in manifests)
