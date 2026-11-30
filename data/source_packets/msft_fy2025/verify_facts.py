"""Verify source identities, stated totals, and independent document formats."""
from collections import defaultdict
from decimal import Decimal
import hashlib
import json
from pathlib import Path

from bs4 import BeautifulSoup
from docx import Document

ROOT = Path(__file__).resolve().parent
packet = json.loads((ROOT / "facts.json").read_text(encoding="utf-8"))
manifest = json.loads((ROOT / "source_manifest.json").read_text(encoding="utf-8"))
facts = {item["fact_id"]: item for item in packet["facts"]}
checks = []


def record(name, actual, expected):
    passed = actual == expected
    checks.append(dict(check=name, passed=passed, actual=actual, expected=expected))
    if not passed:
        raise ValueError(name)


def v(metric, year):
    return facts[f"{metric}_{year}"]["normalized_value"]


def sum_check(year, total, parts):
    record(f"{total}_{year}", sum(v(metric, year) for metric in parts), v(total, year))


for source in manifest["sources"]:
    if source["status"] == "saved":
        record("source_sha256:" + source["source_id"],
               hashlib.sha256((ROOT / source["local_path"]).read_bytes()).hexdigest(), source["sha256"])
for year in (2023, 2024, 2025):
    sum_check(year, "revenue", ["product_revenue", "service_other_revenue"])
    record(f"gross_profit_{year}", v("revenue",year)-v("cost_of_revenue",year), v("gross_profit",year))
    record(f"operating_income_{year}", v("gross_profit",year)-sum(v(x,year) for x in
           ("research_development_expense","sales_marketing_expense","general_administrative_expense")),v("operating_income",year))
    record(f"net_income_{year}",v("pretax_income",year)-v("income_tax_expense",year),v("net_income",year))
    sum_check(year,"current_assets",["cash_equivalents","short_term_investments","accounts_receivable_net","inventories","other_current_assets"])
    sum_check(year,"current_liabilities",["accounts_payable","short_term_debt","current_long_term_debt","accrued_compensation","current_income_taxes","current_unearned_revenue","other_current_liabilities"])
    sum_check(year,"assets",["current_assets","property_equipment_net","operating_lease_rou_assets","equity_other_investments","goodwill","intangibles_net","other_long_term_assets"])
    sum_check(year,"liabilities_equity",["liabilities","stockholders_equity"])
    record(f"balance_sheet_balances_{year}",v("assets",year),v("liabilities_equity",year))
    sum_check(year,"operating_cash_flow",["net_income","cf_depreciation_amortization_other","stock_based_compensation","cf_recognized_investment_derivative_losses","cf_deferred_income_taxes","cf_change_accounts_receivable","cf_change_inventories","cf_change_other_current_assets","cf_change_other_long_term_assets","cf_change_accounts_payable","cf_change_unearned_revenue","cf_change_income_taxes","cf_change_other_current_liabilities","cf_change_other_long_term_liabilities"])
    sum_check(year,"financing_cash_flow",["debt_short_maturity_net_cash_flow","debt_issuance_cash_flow","debt_repayment_cash_flow","common_stock_issuance_cash_flow","share_repurchases_cash_flow","dividends_cash_flow","financing_other_net_cash_flow"])
    sum_check(year,"investing_cash_flow",["cash_additions_property_equipment","acquisitions_intangibles_other_assets_cash_flow","investment_purchases_cash_flow","investment_maturities_cash_flow","investment_sales_cash_flow","investing_other_net_cash_flow"])
    sum_check(year,"net_change_cash",["operating_cash_flow","financing_cash_flow","investing_cash_flow","fx_effect_cash"])
    sum_check(year,"cash_end_period",["cash_beginning_period","net_change_cash"])
    record(f"cash_statement_matches_balance_{year}",v("cash_end_period",year),v("cash_equivalents",year))
    sum_check(year,"finance_lease_liabilities_total",["finance_lease_liabilities_current","finance_lease_liabilities_noncurrent"])
    sum_check(year,"operating_lease_liabilities_total",["operating_lease_liabilities_current","operating_lease_liabilities_noncurrent"])
for year in (2024,2025):
    sum_check(year,"debt_carrying_value",["current_long_term_debt","long_term_debt"])
    sum_check(year,"debt_carrying_value",["debt_face_value","debt_unamortized_discount_costs","debt_hedge_fair_value_adjustments","debt_exchange_premium"])

# Independently parse the official Word file and compare its numeric cells with
# the annual-report HTML facts. Word stores closing parentheses in adjacent cells.
document=Document(ROOT/'sources/msft_fy2025_10k.docx')
html=BeautifulSoup((ROOT/'sources/msft_ar2025.html').read_text(encoding='utf-8'),'html.parser')
cross_format=[]
for html_index,docx_index in ((15,22),(17,24),(18,25)):
    html_rows=html.find_all('table')[html_index].find_all('tr')
    row_indices=defaultdict(list)
    for index,row in enumerate(document.tables[docx_index].rows):
        label=' '.join(row.cells[0].text.split())
        row_indices[label].append(index)
    for fact in packet['facts']:
        locator=fact['locator']
        if fact['source_id']!='msft_ar2025' or locator.get('table_index_zero_based')!=html_index:
            continue
        if locator.get('cell_index_zero_based')==0:
            continue
        row_index=locator['row_index_zero_based']
        label=' '.join(fact['row_label'].split())
        preceding=sum(' '.join(row.find_all(['th','td'],recursive=False)[0].get_text(' ',strip=True).split())==label
                      for row in html_rows[:row_index])
        index=row_indices[label][preceding]
        row=document.tables[docx_index].rows[index]
        offset=(2025-fact['fiscal_year'])*4
        raw=row.cells[3+offset].text.strip()+row.cells[4+offset].text.strip()
        cleaned=raw.replace('$','').replace(',','').strip()
        sign=-1 if cleaned.startswith('(') else 1
        amount=Decimal(cleaned.strip('()'))*sign
        record('docx_vs_html:'+fact['fact_id'],float(amount),fact['normalized_value'])
        cross_format.append(dict(fact_id=fact['fact_id'],docx_table_index_zero_based=docx_index,
                                 docx_row_index_zero_based=index,docx_value_cell_index_zero_based=3+offset,
                                 docx_original_text=raw))

result=dict(status='passed',fact_count=len(facts),check_count=len(checks),
    checks=checks,docx_html_crosschecks=cross_format,
    scope='Source SHA, stated accounting identities, and independent HTML/DOCX extraction; no forecast, DCF correctness, or professional review is certified.')
(ROOT/'verification.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print(json.dumps(dict(status='passed',facts=len(facts),checks=len(checks),docx_html_crosschecks=len(cross_format))))
