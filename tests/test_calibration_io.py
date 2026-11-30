"""Persistence checks for the finite tagged financial recipe."""
import json
from pathlib import Path

import pytest

from dcfbench.calibration_io import dumps_calibration,loads_calibration
from dcfbench.task_generation import generate_tasks


@pytest.fixture(scope='module')
def documents():
    return [(task.recipe,dumps_calibration(task.recipe)) for task in generate_tasks(Path(__file__).resolve().parents[1])]


def test_all_generated_recipes_round_trip(documents):
    for recipe,text in documents:
        assert loads_calibration(text)==recipe


@pytest.mark.parametrize('change', ['missing_kind','wrong_kind','unknown_field'])
def test_tagged_union_requires_kind_and_rejects_unknown_fields(documents,change):
    raw=json.loads(documents[0][1])
    revenue=raw['specification']['annual_ebit'][0]['revenue']
    if change=='missing_kind': del revenue['kind']
    elif change=='wrong_kind': revenue['kind']='guessed_revenue'
    else: revenue['unrecognized']=1
    with pytest.raises(ValueError): loads_calibration(json.dumps(raw))


def test_duplicate_member_and_noninteger_version_rejected(documents):
    text=documents[0][1]
    with pytest.raises(ValueError,match='Duplicate JSON'):
        loads_calibration(text.replace('"version": 1','"version": 1, "version": 1',1))
    for version in (True,1.0):
        raw=json.loads(text);raw['version']=version
        with pytest.raises(ValueError,match='integer version'): loads_calibration(json.dumps(raw))
