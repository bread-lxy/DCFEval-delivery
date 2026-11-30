"""Connect prepared financial artifacts to the official Harbor task packager."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from .harbor_tasks import HarborEnvironment, HarborTaskSpec, TaskFile, write_harbor_tasks


VERIFIER_MODULES = (
    '__init__.py', '_native_workbook_worker.py', 'calibration.py', 'calibration_io.py',
    'discounting.py', 'equity_bridge.py', 'evaluation.py', 'financial_policies.py',
    'harbor_verifier.py', 'interventions.py', 'model.py', 'native_workbook.py',
    'task_interface.py', 'tax_losses.py', 'valuation.py', 'workbook_bindings.py', 'workbook_scoring.py',
)


def _sha(path: Path) -> str:
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def _read(path: Path):
    return json.loads(path.read_text(encoding='utf-8'))


def package_prepared_tasks(repository: Path, prepared: Path, destination: Path, *,
                           agent_timeout: float = 3600, scenario_timeout: float = 60,
                           task_version: str | None = None):
    """Package only recorded originals and explicit private verification files.

    Run this adapter in the environment pinned to Harbor 0.27.0. Generation and
    financial reference calculation can use their separately pinned runtime.
    The manifest owns the package version; legacy manifests denote 1.0.0.
    An explicit version confirms that identity and cannot relabel the inputs.
    """
    repository, prepared = Path(repository).resolve(), Path(prepared).resolve()
    manifest = _read(prepared / 'generation_manifest.json')
    generated_version = manifest.get('task_version', '1.0.0')
    if task_version is not None and task_version != generated_version:
        raise ValueError(f'Explicit task version {task_version!r} conflicts with generation version {generated_version!r}')
    task_version = generated_version
    runtime_recipe = _read(repository / 'environment/harbor_runtime_recipe.json')
    runtime_files = []
    for item in runtime_recipe['runtime_files']:
        source = repository / item['source']
        if _sha(source) != item['sha256']:
            raise ValueError(f'Public runtime file changed: {item["source"]}')
        runtime_files.append(TaskFile(source, item['destination']))
    modules = tuple(TaskFile(repository / 'dcfbench' / name, 'dcfbench/' + name) for name in VERIFIER_MODULES)
    specifications = []
    for record in manifest['tasks']:
        task_dir = prepared / record['task_id']
        for relative, digest in record['files'].items():
            if _sha(task_dir / relative) != digest:
                raise ValueError(f'Prepared material changed: {record["task_id"]}/{relative}')
        public_dir, reference_dir = task_dir / 'public', task_dir / 'reference'
        author_record = _read(reference_dir / 'provenance.json')
        if author_record['request_sha256'] != record['files']['private/reference_request.json']:
            raise ValueError('Reference workbook was authored from another request')
        for name in ('reference.xlsx', 'bindings.json'):
            if _sha(reference_dir / name) != author_record['files'][name]:
                raise ValueError(f'Authored reference file changed: {record["task_id"]}/{name}')
        public = tuple(TaskFile(public_dir / relative.removeprefix('public/'), relative.removeprefix('public/'))
                       for relative in sorted(record['files']) if relative.startswith('public/'))
        solution = tuple(TaskFile(reference_dir / name, name) for name in ('reference.xlsx', 'bindings.json'))
        solution += (TaskFile(repository / 'scripts/harbor/solve.sh', 'solve.sh'),)
        tests = modules + (TaskFile(task_dir / 'private/verification.json', 'verification.json'),
                           TaskFile(repository / 'scripts/harbor/test.sh', 'test.sh'))
        # Each condition gets a full fresh-engine deadline. Allow an additional
        # two minutes for private-contract loading, artifact inspection and logs.
        verification_timeout = record['scenario_count'] * scenario_timeout + 120
        if scenario_timeout != 60:
            raise ValueError('The packaged test entrypoint currently declares a 60-second scenario deadline')
        environment = HarborEnvironment(runtime_recipe['base_image'], agent_timeout,
            verification_timeout, cpus=2, memory_mb=4096,
            runtime_files=tuple(runtime_files), runtime_build_script=runtime_recipe['runtime_build_script'])
        specifications.append(HarborTaskSpec(record['task_id'].lower(),
            (public_dir / 'instruction.md').read_text(encoding='utf-8'), public, solution, tests,
            environment, verification_copies=tuple(item.destination for item in public), metadata={
                'title': record['title'], 'category': 'financial-modeling',
                'commission_id': record['task_id'],
                'profile': record['profile'], 'source_families': record['source_families'],
                'difficulty': 'empirical_validation_pending', 'blank_workbook': True,
                'scenarios_are_independent_tasks': False,
            }, task_version=task_version))
    return write_harbor_tasks(tuple(specifications), Path(destination))
