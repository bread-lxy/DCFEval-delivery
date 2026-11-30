"""Prepare, author, or package the original DCFEval commissions."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    prepare = commands.add_parser('prepare', help='Generate new public packets and private contracts')
    prepare.add_argument('--output', type=Path, required=True)
    prepare.add_argument('--commissions', type=Path, action='append',
                         help='Explicit commission catalog; repeat to combine catalogs; omitted uses the ten default definitions')
    reference = commands.add_parser('references', help='Create formula workbooks from the shared financial plans')
    reference.add_argument('--prepared', type=Path, required=True)
    reference.add_argument('--node', type=Path, required=True)
    reference.add_argument('--backend', choices=('artifact', 'openpyxl'), default='artifact',
                           help='Use openpyxl in public environments without the artifact SDK')
    reference.add_argument('--writer-python', type=Path, default=Path(sys.executable))
    reference.add_argument('--task', action='append', help='Explicit task IDs; omitted means all tasks')
    package = commands.add_parser('package', help='Create Harbor tasks from prepared artifacts')
    package.add_argument('--prepared', type=Path, required=True)
    package.add_argument('--output', type=Path, default=ROOT / 'DCFEval')
    package.add_argument('--agent-timeout', type=float, default=3600)
    package.add_argument('--task-version', help='Confirm the generation manifest version; omitted inherits it (legacy: 1.0.0)')
    args = parser.parse_args()
    if args.command == 'prepare':
        from dcfbench.task_generation import generate_tasks
        from dcfbench.task_build import prepare_tasks
        from dcfbench.commission_catalog import load_commissions
        definitions = (tuple(definition for path in args.commissions for definition in load_commissions(path))
                       if args.commissions else None)
        result = prepare_tasks(generate_tasks(ROOT, definitions), args.output)
        print(json.dumps({'tasks': len(result['tasks']), 'source_families': result['source_families'],
                          'source_connected_groups': result['source_connected_groups'],
                          'output': str(args.output.resolve())}, ensure_ascii=False))
    elif args.command == 'references':
        from dcfbench.task_build import sha256, write_json
        prepared = args.prepared.resolve()
        manifest = json.loads((prepared / 'generation_manifest.json').read_text(encoding='utf-8'))
        selected = set(args.task) if args.task else {row['task_id'] for row in manifest['tasks']}
        if not selected <= {row['task_id'] for row in manifest['tasks']}:
            raise ValueError('Requested task is absent from this generation manifest')
        for row in manifest['tasks']:
            if row['task_id'] not in selected:
                continue
            directory = prepared / row['task_id']
            execution_path = directory / 'reference_execution.json'
            if execution_path.exists():
                raise FileExistsError(f'Use a new generation directory; execution record already exists: {execution_path}')
            request = directory / 'private/reference_request.json'
            if sha256(request) != row['files']['private/reference_request.json']:
                raise ValueError('Reference author request differs from generation manifest')
            target = directory / 'reference'
            if target.exists():
                raise FileExistsError(f'Use a new generation directory; reference already exists: {target}')
            if args.backend == 'artifact':
                commands_to_run = [[str(args.node.resolve()), str(ROOT / 'scripts/workbook/build_reference.mjs'), str(request), str(target)]]
            else:
                plan_path = directory / 'private/reference_plan.json'
                if plan_path.exists():
                    raise FileExistsError(f'Reference plan already exists: {plan_path}')
                commands_to_run = [
                    [str(args.node.resolve()), str(ROOT / 'scripts/workbook/plan_reference.mjs'), str(request), str(plan_path)],
                    [str(args.writer_python.resolve()), str(ROOT / 'scripts/workbook/write_reference.py'), str(plan_path), str(target)],
                ]
            started = datetime.now(timezone.utc).isoformat()
            executions = []
            startup_error = None
            exit_code = None
            for command in commands_to_run:
                try:
                    process = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, encoding='utf-8', errors='replace')
                except OSError as error:
                    startup_error = error
                    exit_code = None
                    executions.append(dict(command=command, exit_code=None, stdout='', stderr='',
                                           error_type=type(error).__name__, error_message=str(error)))
                    break
                exit_code = process.returncode
                executions.append(dict(command=command, exit_code=process.returncode,
                                       stdout=process.stdout, stderr=process.stderr))
                if process.returncode:
                    break
            write_json(execution_path, dict(backend=args.backend, executions=executions,
                started_utc=started, finished_utc=datetime.now(timezone.utc).isoformat(),
                exit_code=exit_code,
                request_sha256=sha256(request)))
            if startup_error is not None:
                raise RuntimeError(f'Reference author could not start for {row["task_id"]}; execution record retained') from startup_error
            if exit_code:
                raise RuntimeError(f'Reference author failed for {row["task_id"]}; execution record retained')
            print(json.dumps({'task_id': row['task_id'], 'reference': str(target), 'status': 'authored'}, ensure_ascii=False), flush=True)
    else:
        from dcfbench.task_packaging import package_prepared_tasks
        result = package_prepared_tasks(ROOT, args.prepared, args.output, agent_timeout=args.agent_timeout,
                                        task_version=args.task_version)
        print(json.dumps({'packaged_tasks': len(result), 'output': str(args.output.resolve()),
                          'financial_oracle_validation': 'not_run'}, ensure_ascii=False))


if __name__ == '__main__':
    main()
