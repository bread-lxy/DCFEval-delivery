"""Extract stated Microsoft facts using the saved HTML and original DOCX.

The row/column selections below refer to fixed, hashed source snapshots.
Financial classifications and forecast assumptions are deliberately not inferred.
"""
from __future__ import annotations

import csv
from datetime import datetime, timezone
from decimal import Decimal
import hashlib
import json
from pathlib import Path

from bs4 import BeautifulSoup
from docx import Document

ROOT = Path(__file__).resolve().parent
MANIFEST = json.loads((ROOT / "source_manifest.json").read_text(encoding="utf-8"))
SOURCES = {item["source_id"]: item for item in MANIFEST["sources"]}
SOUPS = {}
for year in (2025, 2024):
    source = SOURCES[f"msft_ar{year}"]
    path = ROOT / source["local_path"]
    if hashlib.sha256(path.read_bytes()).hexdigest() != source["sha256"]:
        raise ValueError("Source snapshot changed")
    SOUPS[year] = BeautifulSoup(path.read_text(encoding="utf-8"), "html.parser")

FACTS = []


def number(text: str) -> int | float:
    """Normalize a selected numeric cell using Decimal; retain its reported sign."""
    cleaned = text.replace("$", "").replace(",", "").replace("%", "").strip()
    negative = cleaned.startswith("(") and cleaned.endswith(")")
    value = Decimal(cleaned.strip("()")) * (-1 if negative else 1)
    return int(value) if value == value.to_integral_value() else float(value)


def add_table(metric, chinese, table_index, row_index, report_year=2025,
              years=(2025, 2024, 2023), unit="USD_millions", kind="duration", caution=None):
    soup = SOUPS[report_year]
    table = soup.find_all("table")[table_index]
    rows = table.find_all("tr")
    row = [cell.get_text(" ", strip=True) for cell in rows[row_index].find_all(["th", "td"], recursive=False)]
    heading = table.find_previous(["h1", "h2", "h3", "h4"]).get_text(" ", strip=True)
    anchor = table.find_previous(id=True)["id"]
    source = SOURCES[f"msft_ar{report_year}"]
    for offset, year in enumerate(years):
        column = 1 + offset * 2
        raw = row[column]
        if not raw:
            raise ValueError(f"Unexpected empty cell: {metric}, {year}")
        value = number(raw)
        resolution = 0.01 if unit == "USD_per_share" else (0.1 if unit == "percent" else 1)
        fact = dict(
            fact_id=f"{metric}_{year}", metric=metric, name_zh=chinese,
            fiscal_year=year, period_end=f"{year}-06-30", period_type=kind,
            original_text=raw, original_unit=unit, normalized_value=value,
            reported_unit_label=rows[0].get_text(" ", strip=True) or "Percent signs in reported cells",
            normalized_unit=unit, reporting_resolution=resolution,
            status="reported", source_id=source["source_id"], source_title=source["title"],
            source_url=source["requested_url"] + "#" + anchor,
            source_sha256=source["sha256"], section=heading, row_label=row[0],
            locator=dict(format="HTML", table_index_zero_based=table_index,
                         row_index_zero_based=row_index, cell_index_zero_based=column,
                         period_column_label=str(year), section_anchor=anchor),
        )
        if kind == "duration":
            fact["period_start"] = f"{year - 1}-07-01"
        if caution:
            fact["interpretation_note_zh"] = caution
        FACTS.append(fact)


INCOME = [
    (3,"product_revenue","产品收入"),(4,"service_other_revenue","服务及其他收入"),
    (5,"revenue","总收入"),(7,"product_cost_of_revenue","产品收入成本"),
    (8,"service_other_cost_of_revenue","服务及其他收入成本"),
    (9,"cost_of_revenue","收入成本合计"),(10,"gross_profit","毛利润"),
    (11,"research_development_expense","研发费用"),(12,"sales_marketing_expense","销售及营销费用"),
    (13,"general_administrative_expense","一般及管理费用"),(14,"operating_income","营业利润"),
    (15,"other_income_expense_net","其他收入或费用净额"),(16,"pretax_income","所得税前利润"),
    (17,"income_tax_expense","所得税费用"),(18,"net_income","净利润"),
]
for row, metric, chinese in INCOME:
    add_table(metric, chinese, 15, row)
for row, metric, chinese in [(20,"basic_eps","基本每股收益"),(21,"diluted_eps","稀释每股收益")]:
    add_table(metric, chinese, 15, row, unit="USD_per_share")
for row, metric, chinese in [(23,"weighted_average_basic_shares","加权平均基本股数"),
                              (24,"weighted_average_diluted_shares","加权平均稀释股数")]:
    add_table(metric, chinese, 15, row, unit="shares_millions",
              caution="期间加权平均股数；不等于资产负债表日或提交日的实际流通股数。")

BALANCE = [
    (4,"cash_equivalents","现金及现金等价物"),(5,"short_term_investments","短期投资"),
    (6,"cash_equivalents_short_term_investments","现金、现金等价物及短期投资合计"),
    (7,"accounts_receivable_net","应收账款净额"),(8,"inventories","存货"),
    (9,"other_current_assets","其他流动资产"),(10,"current_assets","流动资产合计"),
    (11,"property_equipment_net","不动产及设备净额"),(12,"operating_lease_rou_assets","经营租赁使用权资产"),
    (13,"equity_other_investments","权益及其他投资"),(14,"goodwill","商誉"),
    (15,"intangibles_net","无形资产净额"),(16,"other_long_term_assets","其他长期资产"),
    (17,"assets","资产合计"),(20,"accounts_payable","应付账款"),
    (21,"short_term_debt","短期债务"),(22,"current_long_term_debt","长期债务当期部分"),
    (23,"accrued_compensation","应计薪酬"),(24,"current_income_taxes","短期所得税负债"),
    (25,"current_unearned_revenue","短期未实现收入"),(26,"other_current_liabilities","其他流动负债"),
    (27,"current_liabilities","流动负债合计"),(28,"long_term_debt","长期债务非流动部分"),
    (29,"long_term_income_taxes","长期所得税负债"),(30,"long_term_unearned_revenue","长期未实现收入"),
    (31,"deferred_income_tax_liabilities","递延所得税负债"),(32,"operating_lease_liabilities_noncurrent","非流动经营租赁负债"),
    (33,"other_long_term_liabilities","其他长期负债"),(34,"liabilities","负债合计"),
    (37,"common_stock_paid_in_capital","普通股及实收资本"),(38,"retained_earnings","留存收益"),
    (39,"accumulated_other_comprehensive_loss","累计其他综合损失"),
    (40,"stockholders_equity","股东权益合计"),(41,"liabilities_equity","负债及股东权益合计"),
]
for row, metric, chinese in BALANCE:
    caution = None
    if metric == "other_current_liabilities":
        caution = "附注13显示其中包含经营租赁及融资租赁流动负债；不能未经拆分就全部计为经营性营运资本。"
    for report, years, table in [(2025,(2025,2024),17),(2024,(2024,2023),18)]:
        before = len(FACTS)
        add_table(metric, chinese, table, row, report, years, kind="instant", caution=caution)
        if report == 2024:
            del FACTS[before]  # FY2024 is already taken from the later report.

CASH_FLOW = [
    (5,"cf_depreciation_amortization_other","现金流调节项：折旧、摊销及其他"),
    (6,"stock_based_compensation","股份支付费用"),
    (7,"cf_recognized_investment_derivative_losses","现金流调节项：投资及衍生品确认损失"),
    (8,"cf_deferred_income_taxes","现金流调节项：递延所得税"),
    (10,"cf_change_accounts_receivable","经营现金流中应收账款变动"),
    (11,"cf_change_inventories","经营现金流中存货变动"),
    (12,"cf_change_other_current_assets","经营现金流中其他流动资产变动"),
    (13,"cf_change_other_long_term_assets","经营现金流中其他长期资产变动"),
    (14,"cf_change_accounts_payable","经营现金流中应付账款变动"),
    (15,"cf_change_unearned_revenue","经营现金流中未实现收入变动"),
    (16,"cf_change_income_taxes","经营现金流中所得税变动"),
    (17,"cf_change_other_current_liabilities","经营现金流中其他流动负债变动"),
    (18,"cf_change_other_long_term_liabilities","经营现金流中其他长期负债变动"),
    (19,"operating_cash_flow","经营活动现金净额"),
    (21,"debt_short_maturity_net_cash_flow","期限90天及以内债务发行或偿还净额"),
    (22,"debt_issuance_cash_flow","债务发行现金流"),(23,"debt_repayment_cash_flow","债务偿还现金流"),
    (24,"common_stock_issuance_cash_flow","普通股发行现金流"),
    (25,"share_repurchases_cash_flow","普通股回购现金流"),
    (26,"dividends_cash_flow","普通股现金股利支付"),
    (27,"financing_other_net_cash_flow","其他筹资现金流净额"),
    (28,"financing_cash_flow","筹资活动现金净额"),
    (30,"cash_additions_property_equipment","购置不动产及设备的现金流"),
    (31,"acquisitions_intangibles_other_assets_cash_flow","收购及购置无形资产等的现金流"),
    (32,"investment_purchases_cash_flow","购置投资的现金流"),
    (33,"investment_maturities_cash_flow","投资到期现金流"),
    (34,"investment_sales_cash_flow","出售投资现金流"),
    (35,"investing_other_net_cash_flow","其他投资现金流净额"),
    (36,"investing_cash_flow","投资活动现金净额"),
    (37,"fx_effect_cash","汇率变动对现金的影响"),(38,"net_change_cash","现金及现金等价物净变动"),
    (39,"cash_beginning_period","期初现金及现金等价物"),(40,"cash_end_period","期末现金及现金等价物"),
]
for row, metric, chinese in CASH_FLOW:
    caution = None
    if metric == "cf_depreciation_amortization_other":
        caution = "原始项目含 other，不能将整项自动改名为纯折旧摊销；附注6和9另有取整后的折旧与无形资产摊销数据。"
    if metric == "cash_additions_property_equipment":
        caution = "保留现金流量表流出负号；不包括以新增租赁义务换取使用权资产的非现金交易。"
    add_table(metric, chinese, 18, row, caution=caution)

for row, metric, chinese in [(2,"interest_dividend_income","利息及股息收入"),
                              (3,"interest_expense_signed","利息费用（原始费用负号）")]:
    add_table(metric,chinese,21,row)
for row, metric, chinese in [(2,"statutory_us_tax_rate","美国联邦法定税率"),
                              (11,"reported_effective_tax_rate","披露的有效所得税率")]:
    add_table(metric,chinese,46,row,unit="percent",
              caution="历史披露税率；不是自动适用的预测边际税率。")
for row, metric, chinese in [(2,"operating_lease_cost","经营租赁费用"),
    (4,"finance_lease_rou_amortization","融资租赁使用权资产摊销"),
    (5,"finance_lease_interest_expense","融资租赁负债利息"),
    (6,"finance_lease_cost","融资租赁费用合计"),
    (11,"operating_lease_operating_cash_paid","经营租赁经营现金支付"),
    (12,"finance_lease_operating_cash_paid","融资租赁经营现金支付"),
    (13,"finance_lease_financing_cash_paid","融资租赁筹资现金支付"),
    (15,"operating_lease_rou_obtained","新增经营租赁使用权资产换取的租赁义务"),
    (16,"finance_lease_rou_obtained","新增融资租赁使用权资产换取的租赁义务")]:
    add_table(metric,chinese,51,row)
for row, metric, chinese in [(4,"operating_lease_liabilities_current","流动经营租赁负债"),
    (6,"operating_lease_liabilities_total","经营租赁负债合计"),
    (8,"finance_lease_ppe_cost","融资租赁不动产及设备原值"),
    (9,"finance_lease_accumulated_depreciation","融资租赁累计折旧（抵减项）"),
    (10,"finance_lease_ppe_net","融资租赁不动产及设备净额"),
    (11,"finance_lease_liabilities_current","流动融资租赁负债"),
    (12,"finance_lease_liabilities_noncurrent","非流动融资租赁负债"),
    (13,"finance_lease_liabilities_total","融资租赁负债合计")]:
    for report, years, table in [(2025,(2025,2024),52),(2024,(2024,2023),58)]:
        before=len(FACTS)
        add_table(metric,chinese,table,row,report,years,kind="instant")
        if report == 2024:
            del FACTS[before]

for row, metric, chinese in [(14,"debt_face_value","长期债务面值（含流动部分）"),
    (15,"debt_unamortized_discount_costs","债务未摊销折价及发行成本"),
    (16,"debt_hedge_fair_value_adjustments","债务套期公允价值调整"),
    (17,"debt_exchange_premium","债务交换溢价的账面调整"),
    (18,"debt_carrying_value","长期债务账面值（含流动部分）")]:
    add_table(metric,chinese,42,row,years=(2025,2024),kind="instant",
              caution="附注10债务表，不含附注13单列的租赁负债；此处Total debt也不包含单列的短期商业票据。")

def paragraph_facts(metric,chinese,needle,raw_values,years=(2025,2024,2023),kind="duration",anchor="property-equipment"):
    paragraphs=SOUPS[2025].find_all('p')
    matches=[(i,p.get_text(' ',strip=True)) for i,p in enumerate(paragraphs) if needle in p.get_text(' ',strip=True)]
    if len(matches)!=1:
        raise ValueError((metric,'nonunique paragraph locator'))
    index,text=matches[0]
    source=SOURCES['msft_ar2025']
    for year,raw in zip(years,raw_values):
        if raw not in text:
            raise ValueError((metric,'raw number not present',raw))
        value=Decimal(raw.replace('$','').strip())*1000
        fact=dict(fact_id=f'{metric}_{year}',metric=metric,name_zh=chinese,
            fiscal_year=year,period_end=f'{year}-06-30',period_type=kind,
            original_text=raw,original_unit='USD_billions',normalized_value=int(value),
            reported_unit_label='Dollar amounts in billions in the identified paragraph',
            normalized_unit='USD_millions',reporting_resolution=100,status='reported_rounded',
            source_id=source['source_id'],source_title=source['title'],source_sha256=source['sha256'],
            source_url=source['requested_url']+'#'+anchor,
            section=anchor,row_label=chinese,
            locator=dict(format='HTML',paragraph_index_zero_based=index,section_anchor=anchor),
            interpretation_note_zh='原始文本以十亿美元保留一位小数；换算不增加原披露精度。')
        if kind=='duration':fact['period_start']=f'{year-1}-07-01'
        FACTS.append(fact)

paragraph_facts('depreciation_expense_rounded','折旧费用（取整披露）','During fiscal years 2025, 2024, and 2023, depreciation expense',('22.0','15.2','11.0'))
paragraph_facts('intangibles_amortization_expense_rounded','无形资产摊销费用（取整披露）','Intangible assets amortization expense was',('6.0','4.8','2.5'),anchor='intangible-assets')
paragraph_facts('ppe_purchases_in_accounts_payable_rounded','应付账款中尚未支付的固定资产购置额（取整披露）','purchases of property and equipment remaining in accounts payable',('6.9','4.3','3.8'),kind='instant')
paragraph_facts('cash_interest_paid_debt_rounded','债务利息现金支付（取整披露）','Cash paid for interest on our debt for fiscal years',('1.6','1.7','1.7'),anchor='debt')
paragraph_facts('uncommenced_lease_commitments_rounded','尚未开始的额外租赁承诺（取整披露）','had additional leases, primarily for datacenters, that had not yet commenced',('92.7',),years=(2025,),kind='instant',anchor='leases')

for year,report,table,raw in [(2025,2025,17,'7,434'),(2024,2025,17,'7,434'),(2023,2024,18,'7,432')]:
    source=SOURCES[f'msft_ar{report}']
    row=SOUPS[report].find_all('table')[table].find_all('tr')[37]
    label=row.find_all(['th','td'],recursive=False)[0].get_text(' ',strip=True)
    assert raw in label
    FACTS.append(dict(fact_id=f'common_shares_period_end_{year}',metric='common_shares_period_end',name_zh='期末普通股流通股数',fiscal_year=year,period_type='instant',period_end=f'{year}-06-30',original_text=raw,original_unit='shares_millions',normalized_value=number(raw),normalized_unit='shares_millions',reporting_resolution=1,status='reported',source_id=source['source_id'],source_title=source['title'],source_url=source['requested_url']+'#balance-sheets',source_sha256=source['sha256'],section='BALANCE SHEETS',row_label=label,locator=dict(format='HTML',table_index_zero_based=table,row_index_zero_based=37,cell_index_zero_based=0,period_column_label=str(year)),interpretation_note_zh='股数来自行标签，不是该行的美元金额；以百万股取整。'))

docx_source=SOURCES['msft_2025_10k_docx']
docx_path=ROOT/docx_source['local_path']
assert hashlib.sha256(docx_path.read_bytes()).hexdigest()==docx_source['sha256']
document=Document(docx_path)
assert 'As of July 24, 2025' in document.paragraphs[30].text
assert '7,433,166,379' in document.paragraphs[30].text
FACTS.append(dict(fact_id='common_shares_2025_07_24',metric='common_shares_outstanding_exact',name_zh='2025年7月24日实际普通股流通股数',period_type='instant',period_end='2025-07-24',original_text='7,433,166,379',original_unit='shares',normalized_value=7433166379,normalized_unit='shares',reporting_resolution=1,status='reported',source_id=docx_source['source_id'],source_title=docx_source['title'],source_url=docx_source['requested_url'],source_sha256=docx_source['sha256'],section='Form 10-K cover',row_label='Common stock outstanding',locator=dict(format='DOCX',paragraph_index_zero_based=30),interpretation_note_zh='不同于6月30日期末股数，也不同于全年加权平均稀释股数。'))

ids=[fact['fact_id'] for fact in FACTS]
assert len(ids)==len(set(ids))
result=dict(company='Microsoft Corporation',ticker='MSFT',cik='0000789019',financial_reporting_basis='US GAAP',fiscal_year_end='June 30',information_cutoff_date='2025-07-30',filing=dict(accession='0000950170-25-100235',form='10-K',period_of_report='2025-06-30',filed_date='2025-07-30',accepted_as_displayed='2025-07-30 16:11:40',sec_index_url=SOURCES['sec_2025_filing_index']['requested_url'],verification='SEC index opened with web tool; original index HTML download was unavailable; company DOCX paragraphs 1008 and 1012 independently state the signature date'),generated_utc=datetime.now(timezone.utc).isoformat(),facts=FACTS,interpretation='Reported historical facts only. No forecast, discount-rate assumption, working-capital classification, or valuation oracle is supplied.')
(ROOT/'facts.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
with (ROOT/'facts.csv').open('w',encoding='utf-8-sig',newline='') as stream:
    fields=['fact_id','name_zh','period_end','period_type','original_text','original_unit','normalized_value','normalized_unit','reporting_resolution','source_id','section','row_label','source_url']
    writer=csv.DictWriter(stream,fieldnames=fields,extrasaction='ignore')
    writer.writeheader();writer.writerows(FACTS)
print(json.dumps(dict(facts=len(FACTS),periods=sorted({f['period_end'] for f in FACTS})),ensure_ascii=False))
