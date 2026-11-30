"""Render public financial terms and a fixed output contract.

The caller supplies reviewed economic prose and original-input definitions.
This module contains no cash-flow calculation and receives no reference values.
"""
from __future__ import annotations

import csv
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from pathlib import Path, PurePosixPath
from typing import Literal

from .task_interface import OutputField


@dataclass(frozen=True, slots=True)
class PublicSource:
    source_id: str
    filename: str
    title: str
    url: str
    published_date: date
    sha256: str


@dataclass(frozen=True, slots=True)
class PublicInput:
    input_id: str
    label: str
    unit: str
    origin: Literal['reported_fact', 'client_assumption']
    period: str
    notes: str
    # Historical values are deliberately absent: the candidate obtains them
    # from the supplied original source, using its requested scope/precision.
    value: Decimal | None = None
    source_id: str | None = None
    locator: str | None = None


@dataclass(frozen=True, slots=True)
class PolicySection:
    title: str
    text: str


@dataclass(frozen=True, slots=True)
class PublicTask:
    task_id: str
    title: str
    commission: str
    valuation_date: date
    information_cutoff: date
    sources: tuple[PublicSource, ...]
    inputs: tuple[PublicInput, ...]
    policies: tuple[PolicySection, ...]
    outputs: tuple[OutputField, ...]


def _line(value: str, name: str) -> None:
    if not isinstance(value, str) or not value.strip() or '\n' in value or '\r' in value:
        raise ValueError(f'{name} must be a nonempty single line')


def validate_public_task(task: PublicTask) -> None:
    for name in ('task_id', 'title'):
        _line(getattr(task, name), name)
    if not isinstance(task.commission, str) or not task.commission.strip():
        raise ValueError('The customer commission must state the valuation scope')
    if type(task.valuation_date) is not date or type(task.information_cutoff) is not date:
        raise ValueError('Task dates must be dates without times')
    if task.information_cutoff > task.valuation_date:
        raise ValueError('Information cutoff cannot follow the valuation date')
    source_ids = set()
    source_files = set()
    for source in task.sources:
        for name in ('source_id', 'filename', 'title', 'url'):
            _line(getattr(source, name), name)
        path = PurePosixPath(source.filename)
        if (path.is_absolute() or '\\' in source.filename or ':' in source.filename
                or any(part in ('', '.', '..') for part in source.filename.split('/'))):
            raise ValueError('Public source filenames must be relative POSIX paths')
        if source.source_id in source_ids or source.filename.casefold() in source_files:
            raise ValueError('Public sources must have unique IDs and filenames')
        source_ids.add(source.source_id)
        source_files.add(source.filename.casefold())
        if (len(source.sha256) != 64 or any(character not in '0123456789abcdef' for character in source.sha256)):
            raise ValueError('Each public source requires its lowercase SHA-256')
        if type(source.published_date) is not date or source.published_date > task.information_cutoff:
            raise ValueError('Source was not published by the declared information cutoff')
    if not task.inputs or len({item.input_id for item in task.inputs}) != len(task.inputs):
        raise ValueError('Original input definitions must be nonempty and unique')
    for item in task.inputs:
        for name in ('input_id', 'label', 'unit', 'period'):
            _line(getattr(item, name), name)
        if item.origin == 'reported_fact':
            if item.value is not None or item.source_id not in source_ids or not item.locator:
                raise ValueError('Reported facts require an original source/locator and no supplied derived value')
        elif item.origin == 'client_assumption':
            if (not isinstance(item.value, Decimal) or not item.value.is_finite()
                    or item.source_id is not None or item.locator is not None):
                raise ValueError('Client assumptions require a finite Decimal and no company-source attribution')
        else:
            raise ValueError('Unknown input origin')
    if not task.policies:
        raise ValueError('Complete economic terms are required')
    for section in task.policies:
        _line(section.title, 'Policy title')
        if not isinstance(section.text, str) or not section.text.strip():
            raise ValueError('Policy sections cannot be empty')
    if not task.outputs or len({item.field_id for item in task.outputs}) != len(task.outputs):
        raise ValueError('Output fields must be nonempty and unique')
    if len({(item.sheet, item.cell) for item in task.outputs}) != len(task.outputs):
        raise ValueError('Each required result must have a distinct location')
    if any(item.sheet != 'Results' for item in task.outputs):
        raise ValueError('All required results belong to the Results summary sheet')


def _markdown_cell(value: str) -> str:
    return value.replace('|', '\\|').replace('\n', ' ').replace('\r', ' ')


def instruction_text(task: PublicTask) -> str:
    validate_public_task(task)
    paragraphs = [
        f'# {task.title}', '', task.commission.strip(), '',
        f'估值日期：{task.valuation_date.isoformat()}。资料公开截止日期：{task.information_cutoff.isoformat()}。', '',
        '## 原始资料与客户输入', '',
        '原始文件位于 `/app/sources/`。`required_inputs.csv`列出需要读取的原始事实、期间、单位和定位；'
        '事实金额须从随附原件取得。`client_inputs.csv`中的金额、比率和预算为客户给定条件，'
        '不代表公司披露、管理层预测或已发生交易。只使用本题允许的资料及条件，保留原披露精度，计算过程不提前舍入。', '',
        '|资料标识|文件|原始文件名称|公开日期|', '|---|---|---|---|',
    ]
    for source in task.sources:
        paragraphs.append('|'+ '|'.join(_markdown_cell(item) for item in (
            source.source_id, f'sources/{source.filename}', source.title, source.published_date.isoformat())) + '|')
    paragraphs.extend(['', '原始资料的URL和文件摘要见`source_manifest.csv`。日期与业务范围是固定条件；'
                       '所有数值输入的位置均须在工作簿中登记。', ''])
    for section in task.policies:
        paragraphs.extend([f'## {section.title}', '', section.text.strip(), ''])
    paragraphs.extend([
        '## 工作簿与输入位置', '',
        '从空白工作簿开始，创建 `/app/output.xlsx`。自行组织输入、预测、现金流、折现和权益计算；'
        '估值计算使用可重算的工作簿公式。除下列汇总结果位置外，内部工作表名称、辅助表与公式安排均可自定。'
        '允许满足相同经济条件的等价计算。', '',
        '每个`required_inputs.csv`和`client_inputs.csv`中的字段对应一个原始数值输入单元格。'
        '不同原始输入不能共用单元格；同一原始输入用于多个计算时应保持共同依赖。正常化利润、分配债务、'
        '净股数等由原始输入得出的金额应由公式计算。', '',
        '另存 `/app/bindings.json`，结构为 `{"version":2,"inputs":{"字段标识":{"sheet":"工作表名称","cell":"A1"}}}`。'
        '逐项填写全部输入字段，使用实际单元格地址；JSON不包含输出映射。', '',
        '工作簿应能在随附LibreOffice计算环境中打开并重算，不使用宏、外部工作簿依赖、外部数据连接及循环计算。'
        '最终结果必须是有限数值。输入变化检查会在副本中修改已登记的原始数值，并重新计算；'
        '具体取值可以不同，但仍遵守本题公开经济条件及有效取值范围。', '',
        '`bindings.json`大小上限为2 MiB，XLSX文件大小上限为128 MiB，其ZIP内容展开后的总大小上限为512 MiB。'
        '普通来源URL超链接可以保留；验证时不会更新外部数据。', '',
        '## 汇总结果位置', '',
        '在自行创建的`Results`工作表中按下表填写结果。建议将经济名称放在对应行的C列，数值放在指定D列，'
        '单位放在E列。完整同表另存于`required_outputs.csv`。', '',
        '|字段标识|结果含义|工作表|单元格|单位|', '|---|---|---|---|---|',
    ])
    for output in task.outputs:
        paragraphs.append('|' + '|'.join(_markdown_cell(item) for item in (
            output.field_id, output.label, output.sheet, output.cell, output.unit)) + '|')
    paragraphs.extend([
        '', '## 检查条件', '',
        '验证程序核对原始输入、原生重算后的汇总数值，以及有效输入变化后的计算结果。'
        '数值误差上限为该字段的绝对容差加上相对容差乘以实际值与参考值绝对值中的较大者；'
        '`required_outputs.csv`公布每个字段的容差。显示位数不改变比较精度。'
        '任务完成要求全部必需检查通过，检查明细另行记录。', '',
        '完成后保留两份交付：`/app/output.xlsx`和`/app/bindings.json`。', '',
    ])
    return '\n'.join(paragraphs)


def write_public_materials(task: PublicTask, directory: Path) -> tuple[Path, ...]:
    """Write a new text/CSV packet; Harbor packaging copies original files."""
    validate_public_task(task)
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=False)
    written = []

    def table(name, headers, rows):
        path = directory / name
        with path.open('x', encoding='utf-8-sig', newline='') as stream:
            writer = csv.writer(stream)
            writer.writerow(headers)
            writer.writerows(rows)
        written.append(path)

    table('required_inputs.csv', ['input_id', '含义', '单位', '期间或时点', 'source_id', '原件定位', '口径要求'],
          ((item.input_id, item.label, item.unit, item.period, item.source_id, item.locator, item.notes)
           for item in task.inputs if item.origin == 'reported_fact'))
    table('client_inputs.csv', ['input_id', '含义', '数值', '单位', '期间或时点', '客户条件说明'],
          ((item.input_id, item.label, str(item.value), item.unit, item.period, item.notes)
           for item in task.inputs if item.origin == 'client_assumption'))
    table('source_manifest.csv', ['source_id', 'filename', 'title', 'url', 'published_date', 'sha256'],
          ((item.source_id, item.filename, item.title, item.url, item.published_date.isoformat(), item.sha256)
           for item in task.sources))
    table('required_outputs.csv', ['field_id', '含义', 'sheet', 'cell', 'unit', 'absolute_tolerance', 'relative_tolerance'],
          ((item.field_id, item.label, item.sheet, item.cell, item.unit,
            str(item.absolute_tolerance), str(item.relative_tolerance)) for item in task.outputs))
    instruction = directory / 'instruction.md'
    instruction.write_text(instruction_text(task), encoding='utf-8')
    written.append(instruction)
    return tuple(written)
