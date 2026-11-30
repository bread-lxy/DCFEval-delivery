"""Version identity through real prepared files and Harbor's official writer.

The small control packets exercise packaging only. Their reference workbook
is copied from an existing artifact; no financial author or engine is run.
"""
import contextlib
import hashlib
import importlib.util
from importlib.metadata import PackageNotFoundError, version
import io
import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

from dcfbench.harbor_tasks import PackagingError
from dcfbench.task_packaging import VERIFIER_MODULES, package_prepared_tasks


ROOT = Path(__file__).resolve().parents[1]


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


class PreparedTaskVersionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            installed = version('harbor')
        except PackageNotFoundError:
            raise unittest.SkipTest('Use the documented harbor==0.27.0 environment')
        if installed != '0.27.0':
            raise unittest.SkipTest('Use the documented harbor==0.27.0 environment')

    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix='dcfeval-version-control-')
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.repository = self.root / 'repository'
        self.prepared = self.root / 'prepared'
        self.prepared.mkdir()
        self.output = self.root / 'packaged'
        build = self.repository / 'environment/build.sh'
        build.parent.mkdir(parents=True)
        build.write_text('#!/bin/sh\nset -eu\npython --version\n', encoding='utf-8')
        self.write_json(build.parent / 'harbor_runtime_recipe.json', {
            'base_image': 'docker.io/library/ubuntu@sha256:' + 'a' * 64,
            'runtime_build_script': 'build.sh',
            'runtime_files': [{'source': 'environment/build.sh', 'destination': 'build.sh', 'sha256': sha(build)}],
        })
        for relative in (*('dcfbench/' + name for name in VERIFIER_MODULES),
                         'scripts/harbor/solve.sh', 'scripts/harbor/test.sh'):
            destination = self.repository / relative
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / relative, destination)
        self.manifest = {'tasks': []}
        self.add_task('Control01')

    @staticmethod
    def write_json(path, value):
        path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')

    def add_task(self, task_id):
        directory = self.prepared / task_id
        for name in ('public', 'private', 'reference'):
            (directory / name).mkdir(parents=True)
        (directory / 'public/instruction.md').write_text(
            'Version packaging control. These materials are not a financial evaluation task.\n', encoding='utf-8')
        (directory / 'public/facts.csv').write_text('name,value\ncontrol,7\n', encoding='utf-8')
        self.write_json(directory / 'private/reference_request.json', {'packaging_control': task_id})
        self.write_json(directory / 'private/verification.json', {'packaging_control_only': True})
        for name in ('reference.xlsx', 'bindings.json'):
            shutil.copyfile(ROOT / 'DCFEval/g01/solution' / name, directory / 'reference' / name)
        self.write_json(directory / 'reference/provenance.json', {
            'request_sha256': sha(directory / 'private/reference_request.json'),
            'files': {name: sha(directory / 'reference' / name) for name in ('reference.xlsx', 'bindings.json')},
        })
        self.manifest['tasks'].append({
            'task_id': task_id, 'title': 'Version packaging control',
            'profile': 'packaging_control', 'source_families': [], 'scenario_count': 1,
            'files': {file.relative_to(directory).as_posix(): sha(file)
                      for group in ('public', 'private') for file in (directory / group).iterdir()},
        })

    def package(self, **kwargs):
        self.write_json(self.prepared / 'generation_manifest.json', self.manifest)
        before = {file.relative_to(self.prepared): sha(file) for file in self.prepared.rglob('*') if file.is_file()}
        result = package_prepared_tasks(self.repository, self.prepared, self.output, **kwargs)
        self.assertEqual(before, {file.relative_to(self.prepared): sha(file)
                                  for file in self.prepared.rglob('*') if file.is_file()})
        return result

    def assert_versions(self, packages, expected):
        from harbor.models.task.task import Task

        top = json.loads((self.output / 'packaging_manifest.json').read_text(encoding='utf-8'))
        self.assertEqual(set(top['tasks']), {item.task_id for item in packages})
        for item in packages:
            self.assertEqual(Task(item.path).config.task.version, expected)
            manifest_path = item.path / 'packaging_manifest.json'
            self.assertEqual(top['tasks'][item.task_id], sha(manifest_path))
            manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
            self.assertEqual(manifest['files']['task.toml'], sha(item.path / 'task.toml'))

    def test_manifest_version_is_inherited_by_all_ten_tasks(self):
        for index in range(2, 11):
            self.add_task(f'Control{index:02}')
        self.manifest['task_version'] = '1.1.0'
        result = self.package()
        self.assertEqual(len(result), 10)
        self.assert_versions(result, '1.1.0')

    def test_legacy_manifest_defaults_to_original_version(self):
        self.assert_versions(self.package(), '1.0.0')

    def test_matching_explicit_version_confirms_manifest_identity(self):
        self.manifest['task_version'] = '1.1.0'
        self.assert_versions(self.package(task_version='1.1.0'), '1.1.0')

    def test_legacy_manifest_accepts_only_matching_explicit_version(self):
        with self.assertRaisesRegex(ValueError, 'conflicts with generation version'):
            self.package(task_version='1.1.0')
        self.assertFalse(self.output.exists())
        self.assert_versions(self.package(task_version='1.0.0'), '1.0.0')

    def test_explicit_conflict_cannot_publish_a_relabelled_packet(self):
        self.manifest['task_version'] = '1.1.0'
        for requested in ('1.0.0', '1.2.0', '', ' ', 1, True):
            with self.subTest(requested=requested), self.assertRaisesRegex(ValueError, 'conflicts with generation version'):
                self.package(task_version=requested)
            self.assertFalse(self.output.exists())

    def test_null_empty_and_non_string_manifest_versions_do_not_use_legacy_fallback(self):
        for generated in (None, '', ' ', 1, True, [], {}):
            self.manifest['task_version'] = generated
            with self.subTest(generated=generated), self.assertRaises(PackagingError) as caught:
                self.package()
            self.assertEqual(caught.exception.code, 'invalid_task_version')
            self.assertFalse(self.output.exists())

    def test_official_non_semantic_version_support_is_preserved(self):
        self.manifest['task_version'] = 'release-2026.11'
        self.assert_versions(self.package(), 'release-2026.11')

    def run_cli(self, *extra):
        source = ROOT / 'scripts/generate_tasks.py'
        spec = importlib.util.spec_from_file_location('version_packaging_cli_test', source)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        self.write_json(self.prepared / 'generation_manifest.json', self.manifest)
        argv = [str(source), 'package', '--prepared', str(self.prepared), '--output', str(self.output), *extra]
        with patch.object(module, 'ROOT', self.repository), patch.object(sys, 'argv', argv), contextlib.redirect_stdout(io.StringIO()):
            module.main()

    def test_package_cli_omitted_version_inherits_manifest(self):
        from harbor.models.task.task import Task

        self.manifest['task_version'] = '1.1.0'
        self.run_cli()
        self.assertEqual(Task(self.output / 'control01').config.task.version, '1.1.0')

    def test_package_cli_explicit_conflict_is_rejected(self):
        self.manifest['task_version'] = '1.1.0'
        with self.assertRaisesRegex(ValueError, 'conflicts with generation version'):
            self.run_cli('--task-version', '1.0.0')
        self.assertFalse(self.output.exists())


if __name__ == '__main__':
    unittest.main()
