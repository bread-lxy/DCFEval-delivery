"""Serialize manually read source facts; this does not infer valuation assumptions."""
from pathlib import Path
from decimal import Decimal
import hashlib
import json
import re

ROOT = Path(__file__).resolve().parent
MANIFEST = json.loads((ROOT / 'source_manifest.json').read_text(encoding='utf-8'))
SOURCES = {entry['source_id']: entry for entry in MANIFEST}
PAGES = {key: json.loads((ROOT / 'sources' / (key + '.pages.json')).read_text(encoding='utf-8'))
         for key in SOURCES if 'pdf_pages' in SOURCES[key]}
FACTS = []


def citation(source_id, pdf_page, section, table, row, column):
    source = SOURCES[source_id]
    offset = 46 if source_id == 'siemens_2024_annual' else 2
    return dict(source_id=source_id, title=source['title'], url=source['url'],
                pdf_page=pdf_page, printed_page=None if source_id == 'siemens_2025_cfs' and pdf_page == 3 else str(pdf_page-offset),
                section=section, table=table, row_label=row, column_label=column)


def add(metric, year, value, source_id, page, section, row, scope='consolidated_continuing',
        unit='EUR million', kind='duration', table=None, column=None, note=None,
        raw=None):
    factors = {'EUR million': (1000000, 'EUR'), 'shares thousand': (1000, 'shares'),
               'shares million': (1000000, 'shares'), 'shares': (1, 'shares'),
               'percent': (Decimal('.01'), 'ratio'), 'EUR billion': (1000000000, 'EUR')}
    factor, norm_unit = factors[unit]
    number = Decimal(str(value))
    normalized = number * factor
    normalized = int(normalized) if normalized == int(normalized) else float(normalized)
    display = f'{abs(number):,}'
    if number < 0:
        display = '(' + display + ')'
    period = dict(kind=kind, end=f'{year}-09-30', fiscal_year=year)
    if kind == 'duration':
        period['start'] = f'{year-1}-10-01'
    item = dict(fact_id=f'{scope}.{metric}.FY{year}', metric=metric, scope=scope,
                period=period, reported_value=raw or display, reported_unit=unit,
                value=value, normalized_value=normalized, normalized_unit=norm_unit,
                provenance='reported',
                source=citation(source_id, page, section, table or section,
                                row, column or str(year)),
                available_information_set='annual_2025_12_03' if source_id.startswith('siemens_2025') else 'annual_2024_12_04')
    if unit == 'EUR million':
        item['reporting_rounding_increment'] = 1000000
    if note:
        item['note'] = note
    FACTS.append(item)


def series(metric, values, row, family, scope='consolidated_continuing', note=None):
    pages = {'income': (5,49), 'balance': (6,50), 'cash': (7,51)}
    sections = {'income':'1. Consolidated Statements of Income',
                'balance':'3. Consolidated Statements of Financial Position',
                'cash':'4. Consolidated Statements of Cash Flows'}
    for year, value in zip([2025,2024,2023], values):
        source_id = 'siemens_2025_cfs' if year >= 2024 else 'siemens_2024_annual'
        page = pages[family][0 if year >= 2024 else 1]
        add(metric, year, value, source_id, page, sections[family], row,
            scope=scope, kind='instant' if family == 'balance' or metric == 'cash_at_end_before_disposal_reclass' else 'duration', note=note)


INCOME = [
 ('revenue',[78914,75930,74882],'Revenue'),
 ('cost_of_sales',[-48515,-46107,-45766],'Cost of sales'),
 ('gross_profit',[30399,29823,29117],'Gross profit'),
 ('research_and_development',[-6559,-6276,-6113],'Research and development expenses'),
 ('selling_general_administrative',[-14827,-13984,-13553],'Selling and general administrative expenses'),
 ('other_operating_income',[981,544,572],'Other operating income'),
 ('other_operating_expenses',[-400,-514,-447],'Other operating expenses'),
 ('equity_method_income',[397,827,906],'Income (loss) from investments accounted for using the equity method, net'),
 ('interest_income',[2765,2833,2402],'Interest income'),
 ('interest_expenses',[-1640,-1785,-1369],'Interest expenses'),
 ('other_financial_income_expenses',[-287,-240,-388],'Other financial income (expenses), net'),
 ('income_before_income_taxes',[10830,11227,11126],'Income from continuing operations before income taxes'),
 ('income_tax_expense',[-2501,-2320,-2600],'Income tax expenses'),
 ('net_income_continuing',[8328,8907,8525],'Income from continuing operations'),
]
for metric, values, row in INCOME:
    series(metric, values, row, 'income')
for metric, values, row, scope in [
 ('net_income',[2059,85,3],'Income from discontinued operations, net of income taxes','consolidated_discontinued'),
 ('net_income',[10387,8992,8529],'Net income','consolidated_total'),
 ('net_income_attributable_nci',[767,691,579],'Attributable to: Non-controlling interests','consolidated_total'),
 ('net_income_attributable_parent',[9620,8301,7949],'Attributable to: Shareholders of Siemens AG','consolidated_total')]:
    series(metric,values,row,'income',scope=scope)

BALANCE = [
 ('cash_and_equivalents',[14495,9156,10084],'Cash and cash equivalents'),
 ('trade_other_receivables',[16628,16963,17405],'Trade and other receivables'),
 ('other_current_financial_assets',[11523,10492,10605],'Other current financial assets'),
 ('contract_assets',[8141,7985,7581],'Contract assets'),
 ('inventories',[10582,10923,11548],'Inventories'),
 ('assets_held_for_disposal',[36,2433,99],'Assets classified as held for disposal'),
 ('goodwill',[40670,31384,32224],'Goodwill'),
 ('other_intangible_assets',[12199,9593,10641],'Other intangible assets'),
 ('property_plant_equipment',[13023,12242,11938],'Property, plant and equipment'),
 ('equity_method_investments',[866,980,3014],'Investments accounted for using the equity method'),
 ('other_noncurrent_financial_assets',[30670,27388,22855],'Other financial assets'),
 ('total_assets',[166202,147812,145071],'Total assets'),
 ('current_debt',[11174,6598,7483],'Short-term debt and current maturities of long-term debt'),
 ('trade_payables',[9183,8843,10130],'Trade payables'),
 ('other_current_financial_liabilities',[1896,2006,1613],'Other current financial liabilities'),
 ('contract_liabilities',[12761,12855,12571],'Contract liabilities'),
 ('other_current_liabilities',[7945,7833,8182],'Other current liabilities'),
 ('liabilities_held_for_disposal',[20,1245,50],'Liabilities associated with assets classified as held for disposal'),
 ('noncurrent_debt',[44841,41321,39113],'Long-term debt'),
 ('pension_provisions',[732,912,1426],'Provisions for pensions and similar obligations'),
 ('total_liabilities',[97830,91581,92019],'Total liabilities'),
 ('parent_equity',[62244,51264,47782],'Total equity attributable to shareholders of Siemens AG'),
 ('noncontrolling_equity',[6127,4967,5270],'Non-controlling interests'),
 ('total_equity',[68371,56231,53052],'Total equity'),
]
for metric,values,row in BALANCE:
    series(metric,values,row,'balance',scope='consolidated_balance_sheet')

CASH = [
 ('depreciation_amortization_impairment',[3389,3158,3544],'Amortization, depreciation and impairments'),
 ('change_contract_assets',[-477,-723,-383],'Change in operating net working capital from: Contract assets'),
 ('change_inventories',[91,-81,-1311],'Change in operating net working capital from: Inventories'),
 ('change_trade_other_receivables',[10,-694,-1613],'Change in operating net working capital from: Trade and other receivables'),
 ('change_trade_payables',[539,-458,170],'Change in operating net working capital from: Trade payables'),
 ('change_contract_liabilities',[239,1159,1006],'Change in operating net working capital from: Contract liabilities'),
 ('operating_lessor_asset_additions',[-428,-400,-444],'Additions to assets leased to others in operating leases'),
 ('other_assets_liabilities_change',[497,865,3171],'Change in other assets and liabilities'),
 ('tax_paid',[-2648,-3463,-2767],'Income taxes paid'),
 ('dividends_received',[281,294,258],'Dividends received'),
 ('interest_received',[2591,2683,2205],'Interest received'),
 ('cash_from_operations',[13448,11814,12293],'Cash flows from operating activities – continuing operations'),
 ('cash_capex',[-2445,-2088,-2146],'Additions to intangible assets and property, plant and equipment'),
 ('acquisitions_net_cash',[-14236,-413,-407],'Acquisitions of businesses, net of cash acquired'),
 ('purchase_investments',[-1304,-942,-723],'Purchase of investments and financial assets for investment purposes'),
 ('change_financing_receivables',[-1496,-1150,-1461],'Change in receivables from financing activities'),
 ('disposal_intangible_ppe',[186,237,236],'Disposal of intangibles and property, plant and equipment'),
 ('disposal_businesses_net_cash',[553,60,368],'Disposal of businesses, net of cash disposed'),
 ('disposal_investments',[4211,1158,746],'Disposal of investments and financial assets for investment purposes'),
 ('cash_from_investing',[-14530,-3138,-3387],'Cash flows from investing activities – continuing operations'),
 ('interest_paid',[-1733,-1462,-1208],'Interest paid'),
 ('dividends_paid_parent',[-4093,-3709,-3362],'Dividends paid to shareholders of Siemens AG'),
 ('dividends_paid_nci',[-382,-389,-389],'Dividends attributable to non-controlling interests'),
]
for metric,values,row in CASH:
    note = None
    if metric == 'depreciation_amortization_impairment':
        note = 'Includes impairments net of reversals; do not relabel this as pure depreciation and amortization.'
    if metric == 'cash_capex':
        note = 'Cash-flow investing line; negative is cash outflow. Operating-lessor asset additions are separately included in operating cash flow.'
    series(metric,values,row,'cash',note=note)
for metric,values,row,scope in [
 ('cash_from_operations',[-192,-149,-54],'Cash flows from operating activities – discontinued operations','consolidated_discontinued'),
 ('cash_from_operations',[13257,11665,12239],'Cash flows from operating activities – continuing and discontinued operations','consolidated_total'),
 ('cash_from_investing',[3216,-144,210],'Cash flows from investing activities – discontinued operations','consolidated_discontinued'),
 ('cash_at_end_before_disposal_reclass',[14502,9368,10084],'Cash and cash equivalents at end of period','consolidated_total')]:
    series(metric,values,row,'cash',scope=scope)

for scope, rows in [
 ('industrial_business',[
   ('external_revenue',[75923,72879,71871],'External revenue'),
   ('total_revenue',[76596,73687,72812],'Total revenue'),
   ('segment_profit',[11766,11390,11316],'Profit'),
   ('segment_free_cash_flow',[11894,10899,10303],'Free cash flow'),
   ('cash_capex_positive',[1655,1497,1690],'Additions to intangible assets and property, plant & equipment'),
   ('depreciation_amortization_impairment',[2579,2371,2760],'Amortization, depreciation & impairments'),
   ('segment_assets_net_capital_employed',[64224,52601,53568],'Assets')]),
 ('sfs',[
   ('external_revenue',[348,390,442],'External revenue'),
   ('total_revenue',[370,414,468],'Total revenue'),
   ('segment_profit_including_interest',[622,637,563],'Profit'),
   ('segment_free_cash_flow',[747,785,852],'Free cash flow'),
   ('cash_capex_positive',[13,29,32],'Additions to intangible assets and property, plant & equipment'),
   ('depreciation_amortization_impairment',[140,158,175],'Amortization, depreciation & impairments'),
   ('segment_total_assets',[33110,32841,32915],'Assets')]),
 ('consolidated_continuing',[
   ('management_defined_free_cash_flow',[11004,9726,10146],'Free cash flow')])]:
    for metric,values,label in rows:
        for year,value in zip([2025,2024,2023],values):
            sid,page=('siemens_2025_cfs',42) if year>=2024 else ('siemens_2024_annual',85)
            add(metric,year,value,sid,page,'Note 29 Segment information',
                'Industrial Business' if scope=='industrial_business' else ('Siemens Financial Services' if scope=='sfs' else 'Siemens (continuing operations)'),
                scope=scope,table='Segment information',column=f'{label}; {year}',
                kind='instant' if 'assets' in metric else 'duration',
                note='See Note 29 measurement definitions. Industrial segment profit and SFS profit have different interest treatment. Segment FCF excludes income taxes; consolidated FCF includes them.')

for metric,values,row,kind,unit,page25,page23 in [
 ('issued_shares',[800,800,800],'issued capital divided into registered shares','instant','shares million',28,72),
 ('treasury_shares',[19735802,15130836,10079918],'treasury shares as of September 30','instant','shares',28,72),
 ('basic_weighted_average_shares',[785093,788674,791538],'Weighted average shares outstanding - basic','duration','shares thousand',41,84),
 ('diluted_weighted_average_shares',[793781,798915,801342],'Weighted average shares outstanding - diluted','duration','shares thousand',41,84)]:
    for year,value in zip([2025,2024,2023],values):
        sid,page=('siemens_2025_cfs',page25) if year>=2024 else ('siemens_2024_annual',page23)
        add(metric,year,value,sid,page,'Note 19 Equity' if page25==28 else 'Note 28 Earnings per share',row,scope='parent_shares',unit=unit,kind=kind)

for metric,values,row,column in [
 ('current_lease_liability',[749,725,693],'Lease liabilities','Current debt'),
 ('noncurrent_lease_liability',[2498,2337,2230],'Lease liabilities','Non-current debt'),
 ('lease_interest_expense',[111,95,71],'interest expenses on lease liabilities','narrative'),
 ('variable_lease_expense_not_in_liability',[139,110,99],'variable lease payments not included in measurement of lease liabilities','narrative')]:
    for year,value in zip([2025,2024,2023],values):
        sid,page=('siemens_2025_cfs',22) if year>=2024 else ('siemens_2024_annual',65)
        add(metric,year,value,sid,page,'Note 16 Debt',row,scope='consolidated_leases',column=f'{column}; {year}',
            kind='instant' if 'liability' in metric and 'expense' not in metric else 'duration')

for metric,values,row,scope in [
 ('reported_net_debt',[40022,36896,34843],'Net debt','capital_management'),
 ('allocated_sfs_debt_deduction',[-28898,-28699,-28756],'Less: SFS debt','capital_management'),
 ('reported_industrial_net_debt',[12160,9421,7924],'Industrial net debt','capital_management'),
 ('current_tradeable_debt_deduction',[-1024,-1060,-1047],'Less: Current tradeable interest-bearing debt instruments','capital_management')]:
    for year,value in zip([2025,2024,2023],values):
        sid,page=('siemens_2025_cfs',29) if year>=2024 else ('siemens_2024_annual',72)
        add(metric,year,value,sid,page,'Note 20 Additional capital disclosures',row,scope=scope,kind='instant',
            note='Management capital-structure definition. Do not substitute for a DCF equity bridge without specifying asset/debt scope.')

for metric,values,row in [
 ('interest_income',[2213,2320,2005],'Profit of SFS includes interest income'),
 ('interest_expense',[1216,1317,1048],'Profit of SFS includes interest expenses')]:
    for year,value in zip([2025,2024,2023],values):
        sid,page=('siemens_2025_cfs',44) if year>=2024 else ('siemens_2024_annual',87)
        add(metric,year,value,sid,page,'Note 29 Additional segment information',row,scope='sfs')

for metric,values,row in [
 ('loans_receivable',[13972,14559,14917],'Loans receivable'),
 ('finance_lease_receivables',[4908,4823,4606],'Receivables from finance leases'),
 ('equity_instruments',[10137,5909,1360],'Equity instruments')]:
    for year,value in zip([2025,2024,2023],values):
        sid,page=('siemens_2025_cfs',21) if year>=2024 else ('siemens_2024_annual',65)
        add(metric,year,value,sid,page,'Note 14 Other financial assets',row,scope='noncurrent_financial_assets',kind='instant')

for metric,values,row,kind in [
 ('defined_benefit_obligation',[26874,28671],'Balance at fiscal year-end; Defined benefit obligation','instant'),
 ('fair_value_plan_assets',[27422,29063],'Balance at fiscal year-end; Fair value of plan assets','instant'),
 ('asset_ceiling',[666,563],'Balance at fiscal year-end; Effects of asset ceiling','instant'),
 ('net_defined_benefit_balance',[119,171],'Balance at fiscal year-end; Net defined benefit balance','instant'),
 ('net_defined_benefit_assets',[614,778],'thereof net defined benefit assets (presented in Other assets)','instant'),
 ('note_pension_provisions',[732,949],'thereof provisions for pensions and similar obligations','instant'),
 ('current_service_cost',[421,387],'Current service cost','duration'),
 ('employer_contributions',[237,941],'Employer contributions; Fair value of plan assets','duration')]:
    for year,value in zip([2025,2024],values):
        add(metric,year,value,'siemens_2025_cfs',26,'Note 17 Post-employment benefits',row,scope='pension_note',kind=kind,
            note='Note-table scope. FY2024 note pension provisions 949 differ from balance-sheet line 912; exact reconciliation is not inferred in this packet.')

for year,values in [(2025,[2788,994,823]),(2024,[2729,1119,764])]:
    for metric,value,row,kind in zip(['right_of_use_assets','right_of_use_additions','right_of_use_depreciation'],values,
        ['Carrying amount of right-of-use assets','Additions to right-of-use assets','Depreciation of right-of-use assets'],['instant','duration','duration']):
        add(metric,year,value,'siemens_2025_cfs',21,'Note 13 Other intangible assets and property, plant and equipment',row,scope='consolidated_leases',kind=kind)

for year,value in [(2025,8680),(2024,4522)]:
    add('siemens_energy_investment_carrying_amount',year,value,'siemens_2025_cfs',21,
        'Note 14 Other financial assets','Siemens Energy equity investment carrying amount',scope='noncurrent_financial_assets',kind='instant')

for metric,value,row in [
 ('innomotics_cash_consideration',3175,'cash consideration'),
 ('innomotics_gain_before_tax',2326,'pre-tax gain'),
 ('innomotics_tax_expense',-254,'income tax expense'),
 ('innomotics_intracompany_debt_settlement',322,'settlement of former intercompany debt')]:
    add(metric,2025,value,'siemens_2025_cfs',15,'Note 3 Discontinued operations',row,scope='disposal_innomotics')


def reference(source_id,page,section):
    return citation(source_id,page,section,section,'narrative','')


DISCLOSURES = [
 dict(id='accounting_basis',statement_zh='德国注册的 Siemens AG 集团，按照欧盟采纳的 IFRS 与 HGB 第315e(1)条编制，同时符合 IASB 发布的 IFRS；报告货币为欧元。英语文件是德语法定文件的译本。',sources=[reference('siemens_2025_cfs',9,'Note 1'),reference('siemens_2025_cfs',3,'Translation notice')]),
 dict(id='fy2023_comparative',statement_zh='FY2023 的利润和现金流来自 FY2024 年报比较栏。Innomotics 在 FY2024 被列为终止经营，FY2024 年报已重列所有呈列期间的利润表。不能直接拼接原 FY2023 年报持续经营数据。',sources=[reference('siemens_2024_annual',58,'Note 3'),reference('siemens_2024_annual',49,'Income statement')]),
 dict(id='rounding',statement_zh='公司说明由于四舍五入，各分项可能不等于公布合计。保留公布值，不为满足精确恒等式修改原始值。FY2025 税前利润10830减税2501为8329，而公布持续经营净利润为8328，单位均为百万欧元。',sources=[reference('siemens_2025_cfs',9,'Note 1'),reference('siemens_2025_cfs',5,'Income statement')]),
 dict(id='sfs_profit_definition',statement_zh='SFS 为客户及其他企业提供贷款、租赁、营运资金融资、结构融资和股权投资。SFS Profit 包含利息收入和利息费用；其他业务分部 Profit 排除利息、部分养老金成本、所得税以及收购无形资产摊销。Industrial Business Profit 不能直接命名为统一 IFRS EBIT。',sources=[reference('siemens_2025_cfs',43,'Note 29'),reference('siemens_2025_cfs',44,'Note 29')]),
 dict(id='sfs_cash_flow_definition',statement_zh='分部自由现金流为经营现金流减资本支出，但分部口径不包含所得税。SFS 分部自由现金流包含相关融资利息收付；其他分部通常排除融资利息。SFS 融资应收款变动在集团投资现金流。SFS 报告自由现金流不是可直接用企业自由现金流模型折现的完整流量。',sources=[reference('siemens_2025_cfs',44,'Note 29 Free cash flow definition'),reference('siemens_2025_cfs',7,'Cash flow statement'),reference('siemens_2025_management',20,'Liquidity')]),
 dict(id='sfs_capital_allocation',statement_zh='集团公布 Industrial net debt 时扣除 SFS debt；该定义服务于资本结构与信用评级。SFS 的分部资产为总资产，工业分部资产为净占用资本，两列不能直接相减以取得完整工业业务资产负债表。',sources=[reference('siemens_2025_cfs',29,'Note 20'),reference('siemens_2025_cfs',44,'Note 29 Asset measurement principles')]),
 dict(id='interest_cash_classification',statement_zh='利息收款和股息收款列入经营现金流；利息付款列入融资现金流；经营租赁出租资产新增列入经营现金流。计算企业自由现金流前必须明确这些项目的调整方法。',sources=[reference('siemens_2025_cfs',7,'Cash flow statement')]),
 dict(id='altair_dotmatics',statement_zh='2025年3月收购 Altair，对价约95亿欧元；2025年7月收购 Dotmatics，对价约33亿欧元。两项购买价分摊均为暂定。FY2025 合并报表只包含收购后贡献；附注还给出假设自年初收购的备考数据，不能把备考数值当作实际历史数值。Dotmatics 另有约9亿欧元贷款偿还计入收购现金流。',sources=[reference('siemens_2025_cfs',14,'Note 3 Acquisitions')]),
 dict(id='innomotics_disposal',statement_zh='Innomotics 于2024年10月处置，其收益与现金流属于终止经营。出售收入、处置收益、以前集团内部债务结算是不同项目。',sources=[reference('siemens_2025_cfs',15,'Note 3 Discontinued operations')]),
 dict(id='healthineers_control',statement_zh='FY2025 出售约7% Siemens Healthineers 股份后，年末持股约69%，继续合并。出售股份总对价约37亿欧元，其中约1亿欧元年末尚未收到；交易作为股权交易处理。2025年11月12日宣布拟分拆30%股份，公告时持股约67%；这一日后信息不能改写9月30日实际合并范围。',sources=[reference('siemens_2025_cfs',15,'Note 3 Changes in ownership'),reference('siemens_2025_cfs',46,'Note 34 Subsequent events')]),
 dict(id='pension_netting',statement_zh='养老金总义务、计划资产、资产上限、净养老金余额、资产负债表养老金准备及养老金资产是不同项目。不能同时扣除总义务和养老金准备，也不能无条件把计划资产视作股东可支配现金。FY2024 附注准备949与资产负债表912存在口径差异，本事实包未推断其精确桥接。',sources=[reference('siemens_2025_cfs',26,'Note 17'),reference('siemens_2025_cfs',6,'Balance sheet')]),
 dict(id='leases',statement_zh='租赁负债已包含在短期和长期债务中；现金资本支出、使用权资产新增以及折旧摊销减值分别披露。估值任务必须指定租赁费用、租赁负债与再投资的统一处理，以防重复计算。',sources=[reference('siemens_2025_cfs',22,'Note 16'),reference('siemens_2025_cfs',21,'Note 13'),reference('siemens_2025_cfs',7,'Cash flow statement')]),
 dict(id='share_denominators',statement_zh='发行股数与库存股数是期末时点数据。每股收益分母是期间加权平均股数，披露单位为千股。每股估值分母需要明确是否采用期末实际流通股数以及如何处理稀释。',sources=[reference('siemens_2025_cfs',28,'Note 19'),reference('siemens_2025_cfs',41,'Note 28')]),
 dict(id='financial_assets',statement_zh='其他金融资产包含 SFS 长期贷款、融资租赁应收款、股权投资和衍生工具。不能把全部金融资产或资产负债表现金都当作非经营性盈余现金。Siemens Energy 投资计入金融资产，业务及其债务不纳入 Siemens 全部合并。',sources=[reference('siemens_2025_cfs',21,'Note 14'),reference('siemens_2025_cfs',43,'Note 29')]),
 dict(id='sfs_impairment_valuation_basis',statement_zh='商誉减值附注解释工业业务折现率采用加权平均资本成本，SFS 则采用其特定股权资本成本。该披露直接说明金融业务和工业业务折现率的口径差异；附注中的减值测试参数不自动成为本评测的估值假设。',sources=[reference('siemens_2025_cfs',20,'Note 12 Goodwill')]),
]

LIMITATIONS = [
 dict(field='standalone_industrial_fcff',status='not_determinable_without_policy_and_allocations',reason_zh='现有分部披露未提供可直接套用的完整工业业务税后现金流。需要确定中央成本、集团税、养老金、利息、SFS 与工业往来及资产债务分配。'),
 dict(field='unified_comparable_ebit',status='not_reported_as_such',reason_zh='集团利润表给出税前利润及各收入费用项目；工业分部 Profit 和 SFS Profit 定义不同。需要明确重分类和调整规则，不能自动生成唯一可比 EBIT。'),
 dict(field='standalone_sfs_equity_valuation_inputs',status='incomplete',reason_zh='需要明确金融业务估值方法、必要资本和利润分配政策；年报 SFS debt 或分部 FCF 不能单独决定 SFS 股权价值。'),
 dict(field='cash_and_investment_excess_amount',status='policy_dependent',reason_zh='必须识别业务维持所需现金、受限或金融业务现金、可单独估值投资以及相关税费。'),
 dict(field='nci_market_value',status='not_equal_to_book_equity',reason_zh='NCI账面权益6127百万欧元是可查事实。全额合并现金流转为母公司股权价值时需要与估值口径一致的少数股东权益价值。'),
 dict(field='publication_intraday_time',status='not_verified',reason_zh='核查到发布日及年报分发日，未取得精确首次公开时刻的历史网页存档。当天盘中时点任务不能自动假定资料已可用。'),
 dict(field='original_historical_bytes',status='current_download_not_archived_original',reason_zh='保存的是2026年11月26日从原始发布方下载的文件字节及SHA256，不能证明发布日网页字节完全一致。'),
 dict(field='redistribution_rights',status='no_open_licence_established',reason_zh='来源可公开下载，但未确认可随开放评测集再分发的许可；原文仅本地核查保留。'),
]

DATES = [
 dict(kind='fiscal_year_end',date='2025-09-30',meaning_zh='财务报表计量时点；FY2025期间为2024-10-01至2025-09-30。',sources=[reference('siemens_2025_cfs',6,'Balance sheet'),reference('siemens_2025_cfs',8,'Changes in equity')]),
 dict(kind='results_release',date='2025-11-13',meaning_zh='官方全年业绩新闻稿发布日期。',sources=[dict(source_id='siemens_2025_results_release',url=SOURCES['siemens_2025_results_release']['url'],pdf_page=1,locator='Dateline: Munich, November 13, 2025')]),
 dict(kind='authorization_for_issue',date='2025-12-01',meaning_zh='管理董事会批准财务报表发布；这一日期不等于已向公众发布。',sources=[reference('siemens_2025_cfs',9,'Note 1')]),
 dict(kind='annual_report_distribution',date='2025-12-03',meaning_zh='发行人在EQS平台的2024/2025年度财务报告分发记录日期；不声称已证明官网最早发布分钟。',sources=[dict(source_id='eqs_issuer_report_dates',url=SOURCES['eqs_issuer_report_dates']['url'],locator='3 December 2025 / Annual financial report 2024/2025',linked_report_url='https://www.eqs-news.com/media/document/53433340-4eb8-4612-836a-b20b58ed33de/assets/DE0007236101-JA-2024-EQ-E-00.pdf')]),
]

PACKET = dict(schema_version='1.0',entity=dict(name='Siemens AG',country='Germany',accounting_standard='IFRS (EU-adopted and IASB)',currency='EUR',fiscal_year_end='09-30'),
 dates=DATES,
 information_sets=[
  dict(id='results_2025_11_13',available_date='2025-11-13',allowed_source_ids=['siemens_2025_results_release','siemens_2024_annual'],restriction_zh='本资料包不主张穷尽当日全部公告；只能使用此集合已保存来源。2025年报及附注不得用于当日证据。所有由年报提取的FY2025事实均留在年报集合，未转录为新闻稿事实。'),
  dict(id='annual_2024_12_04',available_date='2024-12-04',allowed_source_ids=['siemens_2024_annual'],restriction_zh='日期来自EQS年度报告列表；FY2023数据采用此年报的比较栏。'),
  dict(id='annual_2025_12_03',available_date='2025-12-03',allowed_source_ids=['siemens_2025_cfs','siemens_2025_management','siemens_2024_annual','siemens_2025_results_release'],restriction_zh='可核查到完整年报分发日。需精确盘中截点时，仍须补充发布时间证据。次日集合可避免假定日内发布时间。')],
 facts=FACTS,disclosures=DISCLOSURES,unresolved_fields=LIMITATIONS)


def validate():
    identifiers=[item['fact_id'] for item in FACTS]
    assert len(identifiers)==len(set(identifiers))
    sha_results=[]
    for source in MANIFEST:
        data=(ROOT / source['local_file']).read_bytes()
        assert hashlib.sha256(data).hexdigest()==source['sha256']
        sha_results.append(source['source_id'])
    number_presence=[]
    for item in FACTS:
        src=item['source']; page=PAGES[src['source_id']][src['pdf_page']-1]
        token=item['reported_value'].replace('(','').replace(')','')
        present=token in page['text']
        number_presence.append(dict(fact_id=item['fact_id'],numeric_token_on_cited_page=present))
    missing=[entry for entry in number_presence if not entry['numeric_token_on_cited_page']]
    result=dict(fact_count=len(FACTS),source_sha256_verified=sha_results,
        numeric_token_presence_checked=len(FACTS),missing_numeric_tokens=missing,
        verification_scope_zh='检查来源字节哈希、事实标识唯一性、数值规范化与页码数值存在。数值存在检查不能证明表格行列关联正确；行列通过逐页读取与核心表图片核对确定。没有独立财务专家复核。',
        visually_reviewed_pdf_pages={'siemens_2025_cfs':[5,6,7,41,42], 'siemens_2024_annual':[49,50,51,84,85]},
        reported_rounding_examples=[dict(expression='10830 - 2501',calculated=8329,reported=8328,unit='EUR million'),dict(expression='13448 - 2445',calculated=11003,reported=11004,unit='EUR million')])
    (ROOT/'verification.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    return result


if __name__ == '__main__':
    (ROOT/'facts.json').write_text(json.dumps(PACKET,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    result=validate()
    print(json.dumps(result,ensure_ascii=False,indent=2))
