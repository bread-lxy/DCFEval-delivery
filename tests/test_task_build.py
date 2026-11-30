"""Generation contracts for preserved single checks and explicit joint checks."""
from dataclasses import asdict
from decimal import Decimal
import json
from pathlib import Path
from unittest.mock import patch

import pytest

from dcfbench.calibration_io import dumps_calibration
from dcfbench.harbor_verifier import loads_verification
from dcfbench.interventions import (
    JointInterventionPlan, JointRelation, build_interventions,
)
from dcfbench.task_build import prepare_tasks, sha256
from dcfbench.task_generation import generate_tasks


ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope='module')
def tasks():
    return generate_tasks(ROOT)


@pytest.fixture(scope='module')
def generation(tasks, tmp_path_factory):
    directory = tmp_path_factory.mktemp('generation-parent') / 'prepared'
    manifest = prepare_tasks(tasks, directory)
    return directory, manifest


def test_generated_revision_keeps_single_contracts_and_adds_typed_pairs(tasks, generation):
    directory, manifest = generation
    assert manifest['task_version'] == '1.2.0'
    assert sum(row['base_and_single_scenario_count'] for row in manifest['tasks']) == 1493
    assert sum(row['joint_scenario_count'] for row in manifest['tasks']) == 22
    assert sum(row['scenario_count'] for row in manifest['tasks']) == 1515
    assert manifest['source_connected_groups'] == [['G01', 'G02', 'G03'],
        ['G04', 'G05', 'G06', 'G07', 'G08', 'G09', 'G10']]
    for task, row in zip(tasks, manifest['tasks'], strict=True):
        private = directory / task.public.task_id / 'private'
        contract = json.loads((private / 'verification.json').read_bytes())
        relations = json.loads((private / 'joint_interventions.json').read_bytes())
        integers = frozenset(row['integer_inputs'])
        original = build_interventions(task.raw_inputs, task.recipe,
            fixed_inputs=task.fixed_inputs, integer_inputs=integers)
        old_scenarios = json.loads(json.dumps([asdict(item) for item in original.scenarios], default=str))
        assert contract['scenarios'][:len(old_scenarios)] == old_scenarios
        assert contract['scenarios'][len(old_scenarios):] == relations['scenarios']
        assert contract['calibration_document'] == json.loads(dumps_calibration(task.recipe))
        assert {key: Decimal(value) for key, value in contract['raw_inputs'].items()} == task.raw_inputs
        assert not any(item['status'] == 'uncovered' for item in relations['relations'])
        assert len(loads_verification(json.dumps(contract)).scenarios) == row['scenario_count']
        assert all(set(item) == {'scenario_id', 'overrides', 'rationale'} for item in contract['scenarios'])
        for relative, expected in row['files'].items():
            assert sha256(directory / task.public.task_id / relative) == expected


def test_joint_scope_is_public_and_response_metadata_covers_every_nonbaseline_condition(generation):
    directory, manifest = generation
    for row in manifest['tasks']:
        task_dir = directory / row['task_id']
        instruction = (task_dir / 'public/instruction.md').read_text(encoding='utf-8')
        assert '检查可以同时改变多个可编辑原始输入' in instruction
        contract = json.loads((task_dir / 'private/verification.json').read_bytes())
        responses = json.loads((task_dir / 'private/intervention_responses.json').read_bytes())
        assert [item['scenario_id'] for item in responses] == [item['scenario_id'] for item in contract['scenarios'][1:]]
        assert all(len(item['input_ids']) == 2 for item in responses if item['scenario_id'].startswith('joint_'))
        assert (task_dir / 'private/joint_interventions.json').is_file()
        assert not (task_dir / 'public/joint_interventions.json').exists()


def test_uncovered_joint_stops_generation_and_preserves_rejection_evidence(tasks, tmp_path):
    directory = tmp_path / 'rejected'
    rejected = JointInterventionPlan((), (
        JointRelation('ownership.control', 'ownership', 'uncovered', 'shared_primitive_dependencies'),))
    with patch('dcfbench.task_build.build_joint_interventions', return_value=rejected):
        with pytest.raises(ValueError, match='Uncovered declared joint relations'):
            prepare_tasks((tasks[0],), directory)
    private = directory / tasks[0].public.task_id / 'private'
    evidence = json.loads((private / 'joint_interventions.json').read_bytes())
    assert evidence['relations'][0]['reason'] == 'shared_primitive_dependencies'
    assert not (private / 'verification.json').exists()
    assert not (directory / 'generation_manifest.json').exists()


def test_existing_generation_directory_cannot_be_replaced(tasks, generation):
    directory, manifest = generation
    original = (directory / 'generation_manifest.json').read_bytes()
    with pytest.raises(FileExistsError):
        prepare_tasks(tasks, directory)
    assert (directory / 'generation_manifest.json').read_bytes() == original
