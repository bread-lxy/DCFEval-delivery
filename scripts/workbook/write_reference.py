"""Write the SDK-free JS reference plan with openpyxl; no finance calculations.

This public reproduction backend consumes a plan emitted by plan_reference.mjs.
It writes formulas verbatim. Recalculation is an explicit, separate engine step.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path

import openpyxl
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.workbook.properties import CalcProperties

AMOUNT = '#,##0.00;(#,##0.00);"-"'
RATE = '0.00%;(0.00%);"-"'
INTEGER = '#,##0;(#,##0);"-"'
DARK, TEXT, GREEN, BLUE = '1F3D5B', '111827', '008000', '0000FF'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def lines(text, width):
    return max(1, math.ceil(sum(2 if ord(c) > 255 else 1 for c in text) / width))


def numeric_format(unit):
    return RATE if unit in ('fraction', 'decimal fraction') else INTEGER if unit == 'shares' else AMOUNT


def put(sheet, row, column, value, *, color=TEXT, bold=False, italic=False, fmt=None, wrap=False):
    cell = sheet.cell(row, column, value)
    # Metadata beginning with '=' must remain text; only formula-plan fields are
    # deliberately converted to formula type below by put_formula.
    if isinstance(value, str):
        cell.data_type = 's'
    cell.font = Font(name='Arial', size=10, color=color, bold=bold, italic=italic)
    cell.alignment = Alignment(vertical='center', wrap_text=wrap)
    if fmt:
        cell.number_format = fmt
    return cell


def put_formula(sheet, row, column, formula, fmt, color=TEXT):
    if not isinstance(formula, str) or (formula and not formula.startswith('=')):
        raise ValueError('Formula-plan cell requires an Excel formula or intentional blank')
    cell = put(sheet, row, column, formula or None, fmt=fmt, color=color, italic=fmt == RATE)
    if formula:
        cell.data_type = 'f'


def make_sheet(book, name, title):
    sheet = book.create_sheet(name)
    sheet.sheet_view.showGridLines = False
    sheet.sheet_format.defaultRowHeight = 23
    sheet.column_dimensions['A'].width = 3
    sheet.column_dimensions['B'].width = 3
    put(sheet, 2, 3, title, bold=True).font = Font(name='Arial', size=14, bold=True, color=TEXT)
    return sheet


def widths(sheet, values):
    for column, width in values.items():
        sheet.column_dimensions[column].width = width


def header(sheet, row, start, labels):
    for column, label in enumerate(labels, start):
        cell = put(sheet, row, column, label, color='FFFFFF', bold=True)
        cell.fill = PatternFill('solid', fgColor=DARK)
        cell.alignment = Alignment(horizontal='center', vertical='center')
        cell.border = Border(right=Side(style='thin', color='FFFFFF'))
    sheet.row_dimensions[row].height = 26


def write_reference(plan_path: Path, destination: Path):
    plan_bytes = plan_path.read_bytes()
    plan = json.loads(plan_bytes)
    if plan['version'] != 1 or plan['formula_plan']['version'] != 1:
        raise ValueError('Unsupported reference plan version')
    formula = plan['formula_plan']
    valuation, calibration = formula['valuation'], formula['calibration']
    book = openpyxl.Workbook()
    book.remove(book.active)
    book.calculation = CalcProperties(calcId=0, fullCalcOnLoad=True, forceFullCalc=True)
    results = make_sheet(book, 'Results', plan['title'])
    inputs = make_sheet(book, 'Inputs', '原始事实与客户条件')
    sources = make_sheet(book, 'Sources', '原始资料目录')
    results.sheet_properties.tabColor = DARK
    inputs.sheet_properties.tabColor = '507291'
    widths(results, dict(C=66, D=22, E=24, F=3, G=64))
    put(results, 3, 3, f"估值日期：{valuation['valuation_date']}；金额和股份单位见对应行")
    put(results, 5, 3, '颜色说明：原始输入为蓝色；计算表跨表引用为绿色；汇总结果为黑色')
    header(results, 7, 3, ['估值结果', '数值', '单位'])
    put(results, 7, 7, '字段标识', color='64748B')
    for item in formula['results']:
        row = int(item['cell'][1:])
        put(results, row, 3, item['label'], wrap=True)
        put_formula(results, row, 4, item['formula'], numeric_format(item['unit']))
        put(results, row, 5, item['unit'])
        put(results, row, 7, item['field_id'], color='64748B')
        results.row_dimensions[row].height = max(23, lines(item['label'], 60) * 15 + 7)
        if item['field_id'].startswith(('parent.', 'distribution.')):
            for cell in results[row][2:5]:
                cell.fill = PatternFill('solid', fgColor='E8EEF5')
                cell.font = Font(name='Arial', size=10, bold=True, color=TEXT)
    widths(inputs, dict(C=51, D=22, E=22, F=34, G=14, H=30, I=64, J=70, K=55))
    put(inputs, 3, 3, '每个原始数值仅登记一个位置；正常化与分配金额在 Calibration 表计算')
    put(inputs, 5, 3, '来源资料与客户条件按类别标明；披露单位已换算为本表注明的单位')
    header(inputs, 7, 3, ['输入名称', '数值', '单位', '期间或时点', '类别', '来源标识', '原件定位', '口径说明', '输入标识'])
    for row, item in enumerate(plan['inputs'], 8):
        value = plan['numbers'][item['input_id']]
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
            raise ValueError('Invalid planned primitive number')
        values = [item['label'], value, item['unit'], item['period'],
                  '原始披露' if item['origin'] == 'reported_fact' else '客户条件',
                  item['source_id'] or '', item['locator'] or '', item['notes'], item['input_id']]
        for column, value in enumerate(values, 3):
            put(inputs, row, column, value, color=BLUE if column == 4 else TEXT,
                italic=item['unit'] == 'fraction' and column in (3, 4),
                fmt=numeric_format(item['unit']) if column == 4 else None,
                wrap=column in (3, 6, 8, 9, 10, 11))
        count = max(lines(item['label'], 45), lines(item['period'], 31), lines(item['locator'] or '', 58),
                    lines(item['notes'], 64), lines(item['input_id'], 50))
        inputs.row_dimensions[row].height = max(23, count * 15 + 7)
    results.freeze_panes = inputs.freeze_panes = 'A8'
    widths(sources, dict(C=30, D=50, E=50, F=18, G=100, H=68))
    put(sources, 3, 3, '来源文件与公开信息；金额定位见 Inputs 表')
    header(sources, 7, 3, ['来源标识', '文件名', '文件名称', '公开日期', '原始链接', '文件 SHA256'])
    for row, item in enumerate(plan['sources'], 8):
        values = [item['source_id'], item['filename'], item['title'], datetime.fromisoformat(item['published_date']), item['url'], item['sha256']]
        for column, value in enumerate(values, 3):
            put(sources, row, column, value, fmt='yyyy-mm-dd' if column == 6 else None, wrap=True)
        sources.row_dimensions[row].height = max(30, 15 * max(lines(item['filename'], 45), lines(item['title'], 45), lines(item['url'], 90)) + 7)
    cal = make_sheet(book, 'Calibration', 'Source and policy calibration')
    widths(cal, dict(C=56, D=20, E=55, F=70))
    put(cal, 3, 3, f"{calibration['currency']}; amounts in {calibration['amount_unit']}; shares in individual shares")
    header(cal, 7, 3, ['Calibration quantity', 'Value', 'Primitive dependencies', 'Valuation target paths'])
    for item in calibration['rows']:
        row = item['row']
        put(cal, row, 3, item['label'])
        color = GREEN if '!' in item['formula'].replace("'Calibration'!", '') else TEXT
        put_formula(cal, row, 4, item['formula'], item['format'], color)
        targets = ', '.join(pointer for pointer, ref in calibration['numericReferences'].items() if ref == f"'Calibration'!$D${row}")
        dependencies = ', '.join(item['input_ids'])
        put(cal, row, 5, dependencies, wrap=True)
        put(cal, row, 6, targets, wrap=True)
        cal.row_dimensions[row].height = min(400, max(23, max(lines(dependencies, 50), lines(targets, 64)) * 15 + 7))
    cal.freeze_panes = 'A8'
    for schedule in valuation['schedules']:
        sheet = make_sheet(book, schedule['name'], schedule['title'])
        widths(sheet, {'C': 54, **{get_column_letter(i): 19 for i in range(4, len(schedule['dates']) + 6)}})
        put(sheet, 3, 3, f"{valuation['currency']}; amounts in {valuation['amount_unit']}; shares in individual shares", italic=True, color='4B5563')
        date_values = [datetime.fromisoformat(valuation['valuation_date']),
                       *[datetime.fromisoformat(d) for d in schedule['dates']]]
        header(sheet, 5, 3, ['Cash date / valuation date', *date_values, *(['Stable year'] if schedule['dates'] else [])])
        for column in range(4, 4 + len(date_values)):
            sheet.cell(5, column).number_format = 'dd-mmm-yy'
        if schedule['dates']:
            sheet.freeze_panes = 'A6'
        for item in schedule['rows']:
            row = item['row']
            sheet.row_dimensions[row].height = 19
            put(sheet, row, 3, item['label'], italic=item.get('format') == RATE)
            if item.get('heading'):
                for column in range(3, max(5, 6 + len(schedule['dates']))):
                    cell = sheet.cell(row, column)
                    cell.fill = PatternFill('solid', fgColor='E5EDF5')
                    cell.font = Font(name='Arial', size=10, bold=True, color=TEXT)
            else:
                quoted_name = "'" + schedule['name'].replace("'", "''") + "'!"
                for column, expression in enumerate(item['formulas'][0], item['startColumn'] + 1):
                    color = GREEN if '!' in expression.replace(quoted_name, '') else TEXT
                    put_formula(sheet, row, column, expression, item['format'], color)
    destination.mkdir(parents=True, exist_ok=False)
    book.save(destination / 'reference.xlsx')
    for name, value in (('bindings.json', plan['bindings']), ('formula_plan.json', formula)):
        (destination / name).write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    if plan_path.read_bytes() != plan_bytes:
        raise ValueError('Plan changed during writing')
    provenance = dict(created_utc=datetime.now(timezone.utc).isoformat(), backend='openpyxl',
        openpyxl_version=openpyxl.__version__, writer_sha256=sha(Path(__file__)), plan_sha256=sha(plan_path),
        request_sha256=plan['provenance']['request_sha256'], modules=plan['provenance']['modules'],
        inputs=len(plan['inputs']), outputs=len(formula['results']), sheets=book.sheetnames,
        raw_input_order=[item['input_id'] for item in plan['inputs']], private_reference=True,
        planning_provenance=plan['provenance'], artifact_sdk_used=False,
        financial_formulas_written_verbatim=True, formula_cache_populated=False,
        native_recalculation_performed=False, expected_outputs_supplied=False,
        files={p.name: sha(p) for p in destination.iterdir() if p.is_file()})
    (destination / 'provenance.json').write_text(json.dumps(provenance, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    return dict(output=str(destination), sheets=len(book.sheetnames), inputs=len(plan['inputs']), outputs=len(formula['results']))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('plan', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    print(json.dumps(write_reference(args.plan, args.output)))
