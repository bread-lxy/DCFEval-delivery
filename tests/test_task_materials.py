import csv
from dataclasses import replace
from datetime import date
from decimal import Decimal as D
from pathlib import Path
import tempfile
import unittest

from dcfbench.task_interface import output_layout
from dcfbench.task_materials import (
    PolicySection, PublicInput, PublicSource, PublicTask, instruction_text,
    validate_public_task, write_public_materials,
)
from test_task_interface import LABELS
from test_valuation import analytical_plan


def public_packet():
    return PublicTask(
        'material_control', '公开材料格式控制', '客户给定条件的估值材料渲染控制。',
        date(2024, 12, 31), date(2024, 12, 31),
        (PublicSource('annual_report', 'annual.pdf', 'Original annual report',
                      'https://example.invalid/annual.pdf', date(2024, 12, 1), 'a' * 64),),
        (PublicInput('facts.revenue', '年度收入', 'USD millions', 'reported_fact', '2023-01-01至2023-12-31',
                     '使用原列报精度', source_id='annual_report', locator='第10页，收入表'),
         PublicInput('client.tax', '现金税率', 'decimal fraction', 'client_assumption', '各预测年度',
                     '客户给定，不是历史披露', D('.21'))),
        (PolicySection('现金税条件', '按给定税率处理本控制的经营税款。'),),
        output_layout(analytical_plan(), LABELS),
    )


class PublicMaterialTests(unittest.TestCase):
    def test_instruction_and_csv_use_the_same_fixed_output_locations(self):
        task = public_packet()
        with tempfile.TemporaryDirectory() as temporary:
            destination = Path(temporary) / 'packet'
            paths = write_public_materials(task, destination)
            self.assertEqual(len(paths), 5)
            text = (destination / 'instruction.md').read_text(encoding='utf-8')
            with (destination / 'required_outputs.csv').open(encoding='utf-8-sig', newline='') as stream:
                rows = list(csv.DictReader(stream))
            self.assertEqual({row['field_id'] for row in rows}, {item.field_id for item in task.outputs})
            for item in task.outputs:
                self.assertIn(f'|{item.field_id}|{item.label}|{item.sheet}|{item.cell}|', text)
            self.assertIn('从空白工作簿开始', text)
            self.assertIn('"version":2', text)
            self.assertNotIn('"outputs":', text)

    def test_original_fact_values_are_not_written_into_public_input_tables(self):
        task = public_packet()
        with tempfile.TemporaryDirectory() as temporary:
            destination = Path(temporary) / 'packet'
            write_public_materials(task, destination)
            with (destination / 'required_inputs.csv').open(encoding='utf-8-sig', newline='') as stream:
                rows = list(csv.DictReader(stream))
            self.assertNotIn('数值', rows[0])
            self.assertEqual(rows[0]['原件定位'], '第10页，收入表')
            with (destination / 'client_inputs.csv').open(encoding='utf-8-sig', newline='') as stream:
                client = list(csv.DictReader(stream))
            self.assertEqual(client[0]['数值'], '0.21')

    def test_fact_and_customer_assumption_attribution_cannot_be_swapped(self):
        task = public_packet()
        invalid = [replace(task.inputs[0], value=D(1000)), replace(task.inputs[0], source_id='missing'),
                   replace(task.inputs[0], locator=None), replace(task.inputs[1], source_id='annual_report'),
                   replace(task.inputs[1], value=None), replace(task.inputs[1], value=D('NaN'))]
        for item in invalid:
            with self.subTest(item=item), self.assertRaises(ValueError):
                validate_public_task(replace(task, inputs=(item,)))

    def test_future_source_and_duplicate_identifiers_fail_generation(self):
        task = public_packet()
        bad = [replace(task, sources=(replace(task.sources[0], published_date=date(2025, 1, 1)),)),
               replace(task, inputs=task.inputs + (task.inputs[0],)),
               replace(task, sources=task.sources * 2), replace(task, outputs=task.outputs * 2)]
        for item in bad:
            with self.subTest(item=item.task_id), self.assertRaises(ValueError):
                validate_public_task(item)

    def test_material_generation_does_not_overwrite_a_previous_packet(self):
        with tempfile.TemporaryDirectory() as temporary:
            destination = Path(temporary) / 'packet'
            write_public_materials(public_packet(), destination)
            before = (destination / 'instruction.md').read_bytes()
            with self.assertRaises(FileExistsError):
                write_public_materials(public_packet(), destination)
            self.assertEqual(before, (destination / 'instruction.md').read_bytes())

    def test_unsafe_source_paths_are_rejected(self):
        task = public_packet()
        for path in ('../annual.pdf', '/annual.pdf', 'C:/annual.pdf', 'sources\\annual.pdf'):
            with self.subTest(path=path), self.assertRaises(ValueError):
                instruction_text(replace(task, sources=(replace(task.sources[0], filename=path),)))


if __name__ == '__main__':
    unittest.main()
