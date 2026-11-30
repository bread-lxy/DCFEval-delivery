"""Real process-start failures with small children, without financial reruns."""
import hashlib
import importlib.util
import json
from pathlib import Path
import sys

import pytest


@pytest.fixture
def reference_cli(tmp_path, monkeypatch):
    source = Path(__file__).resolve().parents[1] / 'scripts/generate_tasks.py'
    spec = importlib.util.spec_from_file_location('generate_tasks_cli_test', source)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    # Python children exercise the CLI controller; production financial authors
    # are covered by the separate real Node/openpyxl integration evidence.
    repository = tmp_path / 'repository'
    scripts = repository / 'scripts/workbook'
    scripts.mkdir(parents=True)
    (scripts / 'plan_reference.mjs').write_text(
        'import pathlib, sys\n'
        'with pathlib.Path(sys.argv[2]).open("x") as output:\n'
        '    output.write("completed first step\\n")\n'
        'print("plan completed")\n', encoding='utf-8')
    (scripts / 'write_reference.py').write_text(
        'import pathlib, sys\n'
        'pathlib.Path(sys.argv[2]).mkdir()\n'
        'print("writer completed")\n', encoding='utf-8')
    prepared = tmp_path / 'prepared'
    task = prepared / 'Custom'
    request = task / 'private/reference_request.json'
    request.parent.mkdir(parents=True)
    request.write_text('{}\n', encoding='utf-8')
    request_hash = hashlib.sha256(request.read_bytes()).hexdigest()
    (prepared / 'generation_manifest.json').write_text(json.dumps({'tasks': [
        {'task_id': 'Custom', 'files': {'private/reference_request.json': request_hash}}
    ]}), encoding='utf-8')
    monkeypatch.setattr(module, 'ROOT', repository)

    def run(*, node=sys.executable, writer=sys.executable, backend='openpyxl'):
        monkeypatch.setattr(sys, 'argv', [str(source), 'references', '--prepared', str(prepared),
            '--node', str(node), '--writer-python', str(writer), '--backend', backend])
        return module.main()

    return run, task, request_hash


@pytest.mark.parametrize('backend', ['artifact', 'openpyxl'])
def test_missing_first_executable_has_failure_record(reference_cli, tmp_path, backend):
    run, task, request_hash = reference_cli
    missing = tmp_path / 'missing-node.exe'
    assert not missing.exists()
    with pytest.raises(RuntimeError, match='execution record retained') as failure:
        run(node=missing, backend=backend)
    assert isinstance(failure.value.__cause__, FileNotFoundError)
    record = json.loads((task / 'reference_execution.json').read_text(encoding='utf-8'))
    assert record['backend'] == backend and record['exit_code'] is None
    assert record['request_sha256'] == request_hash
    assert len(record['executions']) == 1
    assert record['executions'][0]['error_type'] == 'FileNotFoundError'
    assert record['executions'][0]['error_message']
    assert not (task / 'private/reference_plan.json').exists()
    assert not (task / 'reference').exists()


@pytest.mark.parametrize('existing_unusable_file', [False, True])
def test_second_start_failure_retains_first_success(reference_cli, tmp_path, existing_unusable_file):
    run, task, request_hash = reference_cli
    writer = tmp_path / 'unavailable-writer.exe'
    if existing_unusable_file:
        writer.write_bytes(b'This is not an executable file.\n')
    with pytest.raises(RuntimeError, match='execution record retained') as failure:
        run(writer=writer)
    assert isinstance(failure.value.__cause__, OSError)
    record = json.loads((task / 'reference_execution.json').read_text(encoding='utf-8'))
    assert record['exit_code'] is None
    first, second = record['executions']
    assert first['exit_code'] == 0 and first['stdout'].strip() == 'plan completed'
    assert second['exit_code'] is None and second['error_type'] and second['error_message']
    assert (task / 'private/reference_plan.json').read_text(encoding='utf-8') == 'completed first step\n'
    assert hashlib.sha256((task / 'private/reference_request.json').read_bytes()).hexdigest() == request_hash
    assert not (task / 'reference').exists()


def test_success_keeps_execution_record_contract(reference_cli):
    run, task, _ = reference_cli
    run()
    record = json.loads((task / 'reference_execution.json').read_text(encoding='utf-8'))
    assert set(record) == {'backend', 'executions', 'started_utc', 'finished_utc', 'exit_code', 'request_sha256'}
    assert record['exit_code'] == 0 and len(record['executions']) == 2
    for execution in record['executions']:
        assert set(execution) == {'command', 'exit_code', 'stdout', 'stderr'}
        assert execution['exit_code'] == 0
    assert (task / 'reference').is_dir()


def test_retry_after_first_start_failure_preserves_record_without_starting_author(reference_cli, tmp_path):
    run, task, _ = reference_cli
    with pytest.raises(RuntimeError):
        run(node=tmp_path / 'missing-node.exe')
    record = task / 'reference_execution.json'
    original = record.read_bytes()
    # The valid Python children would create a plan and reference directory if
    # the second invocation reached subprocess.run.
    with pytest.raises(FileExistsError, match='execution record already exists'):
        run()
    assert record.read_bytes() == original
    assert not (task / 'private/reference_plan.json').exists()
    assert not (task / 'reference').exists()
