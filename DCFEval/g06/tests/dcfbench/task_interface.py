"""The task's fixed result locations, independent of internal model layout."""
from dataclasses import dataclass
from decimal import Decimal
from typing import Mapping

from .equity_bridge import AMOUNT_SCALES
from .valuation import ValuationPlan, value_valuation


@dataclass(frozen=True, slots=True)
class OutputField:
    field_id: str
    label: str
    sheet: str
    cell: str
    unit: str
    absolute_tolerance: Decimal
    relative_tolerance: Decimal


def output_layout(plan: ValuationPlan, business_labels: Mapping[str, str]) -> tuple[OutputField, ...]:
    """Place parent results first, followed by business values and cash flows.

    Only this summary interface is fixed. The candidate creates its workbook
    and chooses all input, calculation and supporting-schedule locations.
    A task publishes the same field/cell table that its verifier consumes.
    """
    result = value_valuation(plan)
    if set(business_labels) != set(result.business_values):
        raise ValueError('Every included business needs exactly one display label')
    if any(not isinstance(label, str) or not label.strip() for label in business_labels.values()):
        raise ValueError('Business display labels must be nonempty strings')
    amount = f'{plan.currency} {plan.amount_unit}'
    price = f'{plan.currency} per share'
    fraction = 'decimal fraction'
    definitions = [
        ('parent.equity_value', '归属于母公司普通股股东的权益价值', amount),
        ('parent.value_per_share', '母公司每股价值', price),
    ]
    if plan.distribution is not None:
        definitions.extend([
            ('distribution.retained_parent_ownership', '分配后母公司保留的业务持股比例', fraction),
            ('distribution.equity_value', '向原股东分配的业务权益价值', amount),
            ('distribution.parent_equity_value_after', '分配及费用支付后的母公司权益价值', amount),
            ('distribution.parent_value_per_share_after', '分配及费用支付后的母公司每股价值', price),
            ('distribution.value_per_original_share', '每股原母公司股票取得的分配价值', price),
            ('distribution.combined_value_per_original_share', '每股原母公司股票的合计持有价值', price),
        ])
    for identifier, business in result.business_values.items():
        label = business_labels[identifier]
        prefix = f'business.{identifier}'
        if business.value_basis == 'enterprise':
            definitions.append((f'{prefix}.enterprise_value', f'{label}：经营资产价值', amount))
        definitions.extend([
            (f'{prefix}.equity_value', f'{label}：计入本业务专属调整后、母公司统一调整前的全部普通股权益价值', amount),
            (f'{prefix}.parent_owned_value', f'{label}：母公司统一调整前、按持股比例归属于母公司的权益价值', amount),
            (f'{prefix}.forecast_present_value', f'{label}：明确预测期现金流现值', amount),
            (f'{prefix}.terminal.cash_flow', f'{label}：稳定期第一年自由现金流', amount),
            (f'{prefix}.terminal.value', f'{label}：最后明确预测期末的终值', amount),
            (f'{prefix}.terminal.present_value', f'{label}：终值在估值日的现值', amount),
        ])
        cash_name = '股权自由现金流' if business.value_basis == 'equity' else '企业自由现金流'
        for period, end in zip(business.period_ids, business.cash_dates, strict=True):
            # The exact payment date is authoritative; FY-style IDs are stable
            # field names and do not infer an issuer's fiscal-year convention.
            date_label = end.isoformat()
            definitions.extend([
                (f'{prefix}.forecast.{period}.cash_flow', f'{label}：{date_label} {cash_name}', amount),
                (f'{prefix}.forecast.{period}.present_value', f'{label}：{date_label} 现金流现值', amount),
            ])
            if business.tax_forecast is not None:
                tax_labels = {
                    'taxable_income_before_losses': '亏损抵扣前税务所得',
                    'opening_tax_loss': '期初可结转亏损', 'new_tax_loss': '当期新增税务亏损',
                    'tax_loss_used': '当期使用的亏损抵扣', 'closing_tax_loss': '期末可结转亏损',
                    'taxable_income': '亏损抵扣后应税所得', 'cash_tax': '实际现金所得税',
                }
                definitions.extend((f'{prefix}.forecast.{period}.{name}',
                                    f'{label}：{date_label} {description}', amount)
                                   for name, description in tax_labels.items())
        if business.tax_terminal is not None:
            terminal_labels = {
                'normal_cash_tax': '无亏损抵扣时第一稳定年的正常现金税',
                'normal_fcff': '无亏损抵扣时第一稳定年的正常自由现金流',
                'opening_tax_loss': '显性预测期末尚未使用的亏损',
                'first_year_tax_loss_used': '第一稳定年使用的亏损抵扣',
                'closing_tax_loss': '第一稳定年末尚未使用的亏损',
                'normal_tax_value': '显性预测期末计量的正常纳税持续价值',
                'tax_benefit_value': '显性预测期末计量的后续亏损抵扣税款节省现值',
            }
            definitions.extend((f'{prefix}.terminal.{name}', f'{label}：{description}', amount)
                               for name, description in terminal_labels.items())
    identifiers = [identifier for identifier, _, _ in definitions]
    if len(set(identifiers)) != len(identifiers) or set(identifiers) != set(result.outputs()):
        raise ValueError('Result layout and economic output interface differ')
    # Monetary absolute tolerance is one currency unit, converted to the
    # declared amount unit. Relative tolerance handles double-precision engine
    # propagation. Display rounding is independent and never a score input.
    tolerances = {
        amount: (Decimal(1) / AMOUNT_SCALES[plan.amount_unit], Decimal('1e-8')),
        price: (Decimal('1e-8'), Decimal('1e-8')),
        fraction: (Decimal('1e-10'), Decimal('1e-10')),
    }
    return tuple(OutputField(identifier, label, 'Results', f'D{row}', unit, *tolerances[unit])
                 for row, (identifier, label, unit) in enumerate(definitions, start=8))
