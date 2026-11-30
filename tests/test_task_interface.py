from dataclasses import replace
from decimal import Decimal as D
import unittest

from dcfbench.equity_bridge import DistributionConditions, DistributionPlan
from dcfbench.model import BridgeItem
from dcfbench.task_interface import output_layout
from dcfbench.valuation import value_valuation
from test_valuation import analytical_plan


LABELS = {'industrial': '工业业务', 'annual': '年度经营业务', 'cash': '现金利润业务', 'finance': '金融业务'}


class OutputInterfaceTests(unittest.TestCase):
    def test_each_economic_result_has_one_unambiguous_fixed_location(self):
        plan = analytical_plan()
        layout = output_layout(plan, LABELS)
        self.assertEqual(set(item.field_id for item in layout), set(value_valuation(plan).outputs()))
        self.assertEqual(len({(item.sheet, item.cell) for item in layout}), len(layout))
        self.assertEqual(layout[0].field_id, 'parent.equity_value')
        self.assertEqual(layout[1].cell, 'D9')
        self.assertTrue(all(item.sheet == 'Results' for item in layout))
        self.assertTrue(any('2025-12-31' in item.label for item in layout))

    def test_number_changes_do_not_change_output_locations(self):
        plan = analytical_plan()
        self.assertEqual(output_layout(plan, LABELS), output_layout(replace(plan, share_denominator=D(1234567)), LABELS))

    def test_amount_unit_changes_absolute_currency_tolerance_consistently(self):
        plan = analytical_plan()
        for unit, absolute in (('millions', D('.000001')), ('thousands', D('.001')), ('units', D(1))):
            layout = output_layout(replace(plan, amount_unit=unit), LABELS)
            self.assertEqual(layout[0].absolute_tolerance, absolute)
            self.assertEqual(layout[1].absolute_tolerance, D('1e-8'))

    def test_distribution_is_explicit_and_ratio_has_its_own_unit(self):
        plan = analytical_plan()
        event = DistributionPlan('cash', D('.2'), BridgeItem('cost', D(5), 'subtract'),
                                 DistributionConditions(True, True, True, True, True))
        layout = output_layout(replace(plan, distribution=event), LABELS)
        self.assertEqual(layout[2].unit, 'decimal fraction')
        self.assertEqual(layout[2].field_id, 'distribution.retained_parent_ownership')

    def test_missing_or_empty_business_labels_fail_generation(self):
        for labels in ({}, LABELS | {'cash': ''}, LABELS | {'unknown': '未定义'}):
            with self.subTest(labels=labels), self.assertRaises(ValueError):
                output_layout(analytical_plan(), labels)


if __name__ == '__main__':
    unittest.main()
