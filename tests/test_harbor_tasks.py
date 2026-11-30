"""Packaging controls only: no DCF tasks, model calls, or container execution."""

from dataclasses import replace
import hashlib
from importlib.metadata import PackageNotFoundError, version
import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

from dcfbench.harbor_tasks import (
    HarborEnvironment, HarborTaskSpec, PackagingError, TaskFile, write_harbor_tasks,
)


class HarborTaskPackagingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            version("harbor")
        except PackageNotFoundError:
            raise unittest.SkipTest("Run packaging checks in the documented harbor==0.27.0 environment")

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.inputs = self.root / "controls"
        self.inputs.mkdir()
        for name, text in {
            "facts.txt": "original public control data\n",
            "reference.txt": "private control answer\n",
            "solve.sh": "#!/bin/sh\nset -eu\ncp /solution/reference.txt /app/control.txt\n",
            "test.sh": "#!/bin/sh\nset -eu\npython /tests/check_control.py\n",
            "check_control.py": (
                "from pathlib import Path\n"
                "assert Path('/app/control.txt').read_bytes() == Path('/tests/expected.txt').read_bytes()\n"
                "Path('/logs/verifier/reward.txt').write_text('1')\n"
            ),
            "build.sh": "#!/bin/sh\nset -eu\npython --version\n",
        }.items():
            (self.inputs / name).write_text(text, encoding="utf-8")
        # Deliberately non-runnable image digest: these tests inspect packaging,
        # and never pass this control task to Docker or count it as a DCF task.
        environment = HarborEnvironment(
            "docker.io/library/ubuntu@sha256:" + "a" * 64,
            agent_timeout_sec=1800, verifier_timeout_sec=600,
            runtime_files=(self.file("build.sh"),), runtime_build_script="build.sh",
        )
        self.spec = HarborTaskSpec(
            task_id="packaging_control",
            instruction="包装控制材料。财务规则未在此定义；不得计为DCF任务。\n",
            public_files=(self.file("facts.txt", "sources/facts.txt"),),
            solution_files=(self.file("solve.sh"), self.file("reference.txt")),
            test_files=(self.file("test.sh"), self.file("check_control.py"), self.file("reference.txt", "expected.txt")),
            environment=environment,
            verification_copies=("sources/facts.txt",),
            artifact_paths=("/app/control.txt",),
            metadata={"purpose": "packaging_control_not_dcf"},
        )
        self.output = self.root / "packaged_controls"

    def file(self, name, destination=None):
        return TaskFile(self.inputs / name, destination or name)

    def reject(self, spec, code):
        with self.assertRaises(PackagingError) as caught:
            write_harbor_tasks([spec], self.output)
        self.assertEqual(caught.exception.code, code)
        self.assertFalse(self.output.exists())

    def test_official_models_accept_structure_and_private_files_are_separate(self):
        from harbor.models.task.task import Task

        source_before = {p.name: p.read_bytes() for p in self.inputs.iterdir()}
        package, = write_harbor_tasks([self.spec], self.output)
        task = Task(package.path)
        self.assertTrue(Task.is_valid_dir(package.path))
        self.assertEqual(task.name, "dcfeval/packaging_control")
        self.assertEqual(task.config.task.version, "1.0.0")
        self.assertEqual(task.config.verifier.network_mode.value, "no-network")
        self.assertEqual(task.config.verifier.environment_mode.value, "separate")
        self.assertEqual(task.config.verifier.environment.network_mode.value, "no-network")
        self.assertEqual(task.config.agent.timeout_sec, 1800)
        self.assertEqual(task.config.verifier.timeout_sec, 600)
        self.assertEqual(task.config.artifacts, ["/app/control.txt"])
        env_files = {p.relative_to(package.path / "environment").as_posix() for p in (package.path / "environment").rglob("*") if p.is_file()}
        self.assertEqual(env_files, {"Dockerfile", "public/sources/facts.txt", "runtime/build.sh"})
        dockerfile = (package.path / "environment/Dockerfile").read_text()
        self.assertNotIn("COPY .", dockerfile)
        self.assertIn('RUN ["/bin/sh", "/opt/dcfeval-runtime/build.sh"]', dockerfile)
        verifier_dockerfile = (package.path / "tests/Dockerfile").read_text()
        self.assertIn("COPY . /tests/", verifier_dockerfile)
        self.assertNotIn("COPY public/ /app/", verifier_dockerfile)
        self.assertEqual((package.path / "tests/runtime/build.sh").read_bytes(), (self.inputs / "build.sh").read_bytes())
        for p in (package.path / "environment").rglob("*"):
            if p.is_file():
                self.assertNotIn(b"private control answer", p.read_bytes())
        self.assertEqual(source_before, {p.name: p.read_bytes() for p in self.inputs.iterdir()})
        manifest_path = package.path / "packaging_manifest.json"
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        self.assertEqual(manifest["financial_validation"], "not_performed_by_packager")
        self.assertEqual(hashlib.sha256(manifest_path.read_bytes()).hexdigest(), package.manifest_sha256)

    def test_explicit_task_revision_is_preserved_by_official_configuration(self):
        from harbor.models.task.task import Task

        package, = write_harbor_tasks([replace(self.spec, task_version="1.1.0")], self.output)
        self.assertEqual(Task(package.path).config.task.version, "1.1.0")

    def test_missing_task_version_is_rejected_before_publication(self):
        for task_version in (None, "", " "):
            with self.subTest(task_version=task_version):
                self.reject(replace(self.spec, task_version=task_version), "invalid_task_version")

    def test_trusted_snapshot_is_not_changed_with_candidate_public_file(self):
        package, = write_harbor_tasks([self.spec], self.output)
        public = package.path / "environment/public/sources/facts.txt"
        snapshot = package.path / "tests/input_snapshot/sources/facts.txt"
        self.assertEqual(public.read_bytes(), snapshot.read_bytes())
        public.write_text("candidate modification", encoding="utf-8")
        self.assertEqual(snapshot.read_bytes(), (self.inputs / "facts.txt").read_bytes())

    def test_existing_output_and_duplicate_ids_do_not_overwrite(self):
        self.output.mkdir()
        sentinel = self.output / "original.txt"
        sentinel.write_bytes(b"keep")
        with self.assertRaises(PackagingError) as caught:
            write_harbor_tasks([self.spec], self.output)
        self.assertEqual(caught.exception.code, "output_exists")
        self.assertEqual(sentinel.read_bytes(), b"keep")
        another = self.root / "duplicates"
        with self.assertRaises(PackagingError) as caught:
            write_harbor_tasks([self.spec, self.spec], another)
        self.assertEqual(caught.exception.code, "duplicate_task_id")
        self.assertFalse(another.exists())

    def test_path_traversal_and_windows_aliases_are_rejected(self):
        for destination in ("../escape.txt", "/absolute.txt", "C:/escape.txt", "a\\b.txt", "con.txt", "a//b.txt", "a/./b.txt", "x.", "a:stream.txt"):
            with self.subTest(destination=destination):
                self.reject(replace(self.spec, public_files=(self.file("facts.txt", destination),)), "unsafe_path")
        for task_id in ("../escape", "TASK", "con", "a/b"):
            with self.subTest(task_id=task_id):
                self.reject(replace(self.spec, task_id=task_id), "invalid_task_id")

    def test_case_and_ancestor_destination_collisions_are_rejected(self):
        for names in (("facts.txt", "FACTS.txt"), ("facts.txt", "facts.txt/child.txt")):
            with self.subTest(names=names):
                files = tuple(self.file("facts.txt", name) for name in names)
                self.reject(replace(self.spec, public_files=files), "destination_collision")

    def test_private_answer_cannot_be_renamed_into_public_or_runtime(self):
        self.reject(replace(self.spec, public_files=(self.file("reference.txt", "disclosure.txt"),), verification_copies=()), "private_file_in_public")
        environment = replace(self.spec.environment, runtime_files=(self.file("reference.txt", "build.sh"),))
        self.reject(replace(self.spec, environment=environment), "private_file_in_public")

    def test_public_workbooks_scripts_and_output_bindings_are_not_accepted(self):
        for name in ("input.xlsx", "source.py", "sources.zip", "bindings.json"):
            with self.subTest(name=name):
                self.reject(replace(self.spec, public_files=(self.file("facts.txt", name),)), "public_file_type")

    def test_verification_snapshot_channel_only_accepts_declared_public_files(self):
        for copies in (("../reference.txt",), ("private/reference.txt",), ("sources/facts.txt", "sources/facts.txt")):
            with self.subTest(copies=copies):
                code = "unsafe_path" if ".." in copies[0] else "invalid_verification_copy"
                self.reject(replace(self.spec, verification_copies=copies), code)
        tests = (*self.spec.test_files, self.file("facts.txt", "input_snapshot/sources/facts.txt"))
        self.reject(replace(self.spec, test_files=tests), "reserved_destination")

    def test_verifier_public_runtime_cannot_be_overridden_by_private_files(self):
        tests = (*self.spec.test_files, self.file("reference.txt", "runtime/build.sh"))
        self.reject(replace(self.spec, test_files=tests), "reserved_destination")

    def test_separate_verifier_rejects_runtime_download(self):
        (self.inputs / "test.sh").write_text("#!/bin/sh\ncurl https://example.com/check.py -o /tmp/check.py\n", encoding="utf-8")
        self.reject(self.spec, "invalid_harbor_task")

    def test_real_entrypoints_and_fixed_environment_are_required(self):
        self.reject(replace(self.spec, test_files=()), "missing_entrypoint")
        self.reject(replace(self.spec, solution_files=()), "missing_entrypoint")
        self.reject(replace(self.spec, environment=replace(self.spec.environment, base_image="ubuntu:24.04")), "unpinned_image")
        self.reject(replace(self.spec, environment=replace(self.spec.environment, verifier_timeout_sec=float("nan"))), "invalid_environment")
        self.reject(replace(self.spec, artifact_paths=("/tests/expected.txt",)), "unsafe_artifact")

    def test_build_script_selection_and_private_environment_overrides(self):
        environment = replace(self.spec.environment, runtime_build_script="other.sh")
        self.reject(replace(self.spec, environment=environment), "missing_build_script")
        environment = replace(self.spec.environment, runtime_files=())
        self.reject(replace(self.spec, environment=environment), "missing_build_script")
        files = (*self.spec.test_files, self.file("facts.txt", "Dockerfile"))
        self.reject(replace(self.spec, test_files=files), "reserved_destination")
        environment = replace(self.spec.environment, runtime_files=(), runtime_build_script=None)
        package, = write_harbor_tasks([replace(self.spec, environment=environment)], self.output)
        self.assertNotIn("RUN", (package.path / "environment/Dockerfile").read_text())

    def test_official_validation_rejection_publishes_no_partial_dataset(self):
        canary_only = "<!-- benchmark canary -->\n"
        second = replace(self.spec, task_id="empty_control", instruction=canary_only)
        with self.assertRaises(PackagingError) as caught:
            write_harbor_tasks([self.spec, second], self.output)
        self.assertEqual(caught.exception.code, "invalid_harbor_task")
        self.assertFalse(self.output.exists())
        self.assertFalse(list(self.root.glob(".harbor-package-*")))

    def test_changed_source_bytes_are_rejected_before_publication(self):
        copyfile = shutil.copyfile
        def changed_copy(source, destination):
            if Path(source) == self.inputs / "facts.txt":
                Path(source).write_text("changed during packaging", encoding="utf-8")
            return copyfile(source, destination)
        with patch("dcfbench.harbor_tasks.shutil.copyfile", side_effect=changed_copy):
            self.reject(self.spec, "source_changed")

    def test_symbolic_source_link_is_rejected(self):
        link = self.inputs / "linked.txt"
        try:
            link.symlink_to(self.inputs / "facts.txt")
        except OSError as exc:
            self.skipTest(f"This Windows account cannot create test symlinks: {exc}")
        self.reject(replace(self.spec, public_files=(TaskFile(link, "linked.txt"),)), "linked_path")

    def test_unverified_harbor_version_is_not_silently_used(self):
        with patch("dcfbench.harbor_tasks.version", return_value="0.28.0"):
            self.reject(self.spec, "harbor_dependency")


if __name__ == "__main__":
    unittest.main()
