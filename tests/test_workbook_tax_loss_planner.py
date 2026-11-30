"""Run the SDK-free Node formula-plan controls as part of the Python suite."""
from pathlib import Path
import shutil
import subprocess


def test_tax_loss_formula_planner():
    node = shutil.which('node')
    assert node is not None, 'Node.js is required for reference workbook planning'
    root = Path(__file__).resolve().parents[1]
    result = subprocess.run(
        [node, '--test', 'tests/test_workbook_tax_losses.mjs'],
        cwd=root, capture_output=True, text=True, encoding='utf-8', timeout=30,
    )
    assert result.returncode == 0, result.stdout + result.stderr
