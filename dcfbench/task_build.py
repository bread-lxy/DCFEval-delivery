"""Prepare explicit public materials and private verification contracts.

This layer connects generation to workbook authoring and Harbor packaging. It
does not implement financial formulas or read candidate workbooks.
"""
from __future__ import annotations

from dataclasses import asdict
from datetime import date
from decimal import Decimal
import hashlib
import json
from pathlib import Path
import re
import shutil

from .calibration import compile_valuation
from .calibration_io import dumps_calibration
from .interventions import build_interventions, build_joint_interventions, complete_valuation
from .task_generation import GeneratedTask
from .task_materials import write_public_materials
from .valuation_io import dumps_valuation


GENERATED_TASK_VERSION = '1.2.0'


def sha256(path: Path) -> str:
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def _json_default(value):
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, date):
        return value.isoformat()
    raise TypeError(f'Unsupported JSON value: {type(value).__name__}')


def write_json(path: Path, value) -> None:
    with path.open('x', encoding='utf-8', newline='\n') as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2, sort_keys=True,
                  allow_nan=False, default=_json_default)
        stream.write('\n')


def _source_clusters(tasks: tuple[GeneratedTask, ...]) -> list[list[str]]:
    """Connected tasks sharing any source family belong to one evidence group."""
    groups: list[tuple[set[str], set[str]]] = []
    for task in tasks:
        identifiers, families = {task.public.task_id}, set(task.source_families)
        retained = []
        for old_ids, old_families in groups:
            if families & old_families:
                identifiers |= old_ids
                families |= old_families
            else:
                retained.append((old_ids, old_families))
        groups = retained + [(identifiers, families)]
    return sorted(sorted(identifiers) for identifiers, _ in groups)


def prepare_tasks(tasks: tuple[GeneratedTask, ...], directory: Path) -> dict:
    """Write a new generation record; partial failures remain available to inspect."""
    if not tasks or len({task.public.task_id for task in tasks}) != len(tasks):
        raise ValueError('Task IDs must be nonempty and unique')
    if any(not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]{0,63}', task.public.task_id) for task in tasks):
        raise ValueError('Task IDs must be safe individual directory names')
    directory = Path(directory).absolute()
    if any(path.is_symlink() or path.is_junction() for path in (directory, *directory.parents)):
        raise ValueError('Generation directory cannot contain linked path components')
    directory.mkdir(parents=True, exist_ok=False)
    records = []
    for task in tasks:
        task_dir = directory / task.public.task_id
        task_dir.mkdir()
        public_dir, private_dir = task_dir / 'public', task_dir / 'private'
        write_public_materials(task.public, public_dir)
        private_dir.mkdir()
        for source in task.public.sources:
            original = task.source_files[source.source_id]
            if sha256(original) != source.sha256:
                raise ValueError(f'Original source changed before packaging: {source.source_id}')
            target = public_dir / 'sources' / source.filename
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(original, target)
            if sha256(target) != source.sha256:
                raise ValueError(f'Source copy differs: {source.source_id}')

        integers = frozenset(item.input_id for item in task.public.inputs if item.unit == 'shares')
        intervention_plan = build_interventions(task.raw_inputs, task.recipe,
            fixed_inputs=task.fixed_inputs, integer_inputs=integers)
        if intervention_plan.uncovered_inputs:
            raise ValueError(f'No valid intervention for required fields: {intervention_plan.uncovered_inputs}')
        joint_plan = build_joint_interventions(task.raw_inputs, task.recipe, intervention_plan,
                                              integer_inputs=integers)
        # Preserve unsupported relation evidence even when generation must stop.
        # The richer relation record is separate from the scorer's scenario schema.
        write_json(private_dir / 'joint_interventions.json', asdict(joint_plan))
        if joint_plan.uncovered_relations:
            raise ValueError(f'Uncovered declared joint relations: {joint_plan.uncovered_relations}')
        all_interventions = intervention_plan.scenarios + joint_plan.scenarios
        baseline = complete_valuation(task.raw_inputs, task.recipe).outputs()
        financial_plan = compile_valuation(task.raw_inputs, task.recipe).plan
        calibration = json.loads(dumps_calibration(task.recipe))
        outputs = [asdict(item) for item in task.public.outputs]
        scenarios = [asdict(item) for item in all_interventions]
        contract = dict(version=1, task_id=task.public.task_id, raw_inputs=task.raw_inputs,
            calibration_document=calibration, fixed_inputs=sorted(task.fixed_inputs),
            integer_inputs=sorted(integers), outputs=outputs, scenarios=scenarios)
        write_json(private_dir / 'verification.json', contract)
        write_json(private_dir / 'reference_request.json', dict(
            version=1, title=task.public.title, calibration_document=calibration,
            valuation_document=json.loads(dumps_valuation(financial_plan)), raw_inputs=task.raw_inputs,
            inputs=[asdict(item) for item in task.public.inputs],
            sources=[asdict(item) for item in task.public.sources], outputs=outputs))
        write_json(private_dir / 'source_provenance.json', task.source_provenance)
        # Keep reference targets separate from the workbook author's request.
        # The workbook is built from raw inputs and independently expressed formulas.
        write_json(private_dir / 'baseline_reference.json', baseline)
        response = []
        for scenario in all_interventions[1:]:
            expected = complete_valuation(task.raw_inputs | scenario.overrides, task.recipe).outputs()
            changed = [identifier for identifier in baseline if expected[identifier] != baseline[identifier]]
            response.append(dict(scenario_id=scenario.scenario_id, input_ids=list(scenario.overrides),
                                 changed_output_ids=changed))
        write_json(private_dir / 'intervention_responses.json', response)
        records.append(dict(task_id=task.public.task_id, title=task.public.title,
            profile=task.profile, source_families=list(task.source_families),
            input_count=len(task.raw_inputs), reported_fact_count=len(task.source_provenance),
            output_count=len(outputs), scenario_count=len(scenarios),
            base_and_single_scenario_count=len(intervention_plan.scenarios),
            joint_scenario_count=len(joint_plan.scenarios), joint_rule=joint_plan.rule_version,
            fixed_inputs=sorted(task.fixed_inputs), integer_inputs=sorted(integers),
            no_changed_output_scenarios=[row['scenario_id'] for row in response if not row['changed_output_ids']],
            files={path.relative_to(task_dir).as_posix(): sha256(path)
                   for path in sorted(task_dir.rglob('*')) if path.is_file()}))
    manifest = dict(version=1, task_version=GENERATED_TASK_VERSION, tasks=records,
        source_families=sorted({family for task in tasks for family in task.source_families}),
        source_connected_groups=_source_clusters(tasks),
        scope='Original conditional commissions from archived source families; input interventions are within-task checks, not independent task samples.',
        generation='Deterministic finite policy compilation; no per-question human action or model call.',
        financial_workbook_validation='Not performed by preparation; actual Harbor oracle evidence is required separately.')
    write_json(directory / 'generation_manifest.json', manifest)
    return manifest
