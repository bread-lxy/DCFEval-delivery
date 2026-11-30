"""Complete commissions from explicit economic profiles.

Historical observations come from archived company source packets. Customer
budgets and ownership scenarios are declared conditions, not new company facts.
The recipes contain primitive references only; no operating value is an input.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from pathlib import Path
from collections.abc import Iterable

from .calibration import (
    InputRef, SignedInput, SignedAmounts, ProportionalAllocation, DirectRevenue,
    CapitalCostInputs, AnnualEBITInputs, MarginSchedule, IndustrialSegmentInputs,
    TaxGroupInputs, IndustrialInputs, RequiredEquityInputs, CashProfitPeriodInputs,
    CashProfitTerminalInputs, CashProfitInputs, ClaimInputs, OwnershipInputs,
    DistributionInputs, TaxLossInputs, CalibrationSpec, compile_valuation, required_inputs,
)
from .equity_bridge import DistributionConditions
from .commission_catalog import CommissionCatalog, CommissionDefinition, DistributionDefinition, load_commissions
from .financial_policies import AnnualTiming, RunRateTiming
from .source_catalog import ArchivedFactCatalog, SourceFact
from .task_interface import output_layout
from .task_materials import PublicInput, PublicTask, PolicySection, validate_public_task
from .task_policy_text import common_sections, usd_sections, eur_sections, tax_loss_sections


@dataclass(frozen=True, slots=True)
class GeneratedTask:
    recipe: CalibrationSpec
    raw_inputs: dict[str, Decimal]
    public: PublicTask
    source_files: dict[str, Path]
    source_provenance: dict[str, dict]
    profile: str
    source_families: tuple[str, ...]
    fixed_inputs: frozenset[str]


def sums(*terms: tuple[str, str]) -> SignedAmounts:
    return SignedAmounts(tuple(SignedInput(InputRef(key), sign) for key, sign in terms))


def one(key: str) -> SignedAmounts:
    return sums((key, 'add'))


class _Inputs:
    def __init__(self, catalog: ArchivedFactCatalog, currency: str):
        self.catalog, self.currency = catalog, currency
        self.values: dict[str, Decimal] = {}
        self.metadata: dict[str, PublicInput] = {}
        self.facts: dict[str, SourceFact] = {}

    def fact(self, key, family, fact_id, label, *, period=None):
        fact = self.catalog.get(family, fact_id, key, label, period=period)
        self._add(key, fact.value, fact.public_input)
        self.facts[key] = fact
        return InputRef(key)

    def parameter(self, key, value, label, unit='fraction', period='客户条件：估值日及相关预测期', notes='客户给定分析条件；不代表公司披露或管理层预测。'):
        number = Decimal(str(value))
        self._add(key, number, PublicInput(key, label, unit, 'client_assumption', period, notes, number))
        return InputRef(key)

    def series(self, prefix, values, label, years, unit='fraction'):
        if len(values) != len(years):
            raise ValueError('Schedule must match its declared fiscal years')
        return tuple(self.parameter(f'{prefix}.{year}', value, f'{label} FY{year}', unit, f'FY{year}')
                     for year, value in zip(years, values, strict=True))

    def _add(self, key, value, metadata):
        if key in self.values:
            raise ValueError(f'Duplicate primitive input: {key}')
        self.values[key], self.metadata[key] = value, metadata

    def finish(self, spec, task_id, title, commission, policies, labels, profile, families, fixed_inputs=frozenset()):
        wanted = required_inputs(spec)
        missing = set(wanted) - self.values.keys()
        if missing:
            raise ValueError(f'Missing generated primitive inputs: {sorted(missing)}')
        # Only used observations become candidate inputs. Archived unrelated facts
        # and later documents never enter the public packet through this adapter.
        raw = {key: self.values[key] for key in wanted}
        if not fixed_inputs.issubset(raw):
            raise ValueError('Fixed primitive input must be registered in this task')
        plan = compile_valuation(raw, spec).plan
        facts = {key: self.facts[key] for key in wanted if key in self.facts}
        sources = {x.source.source_id: x.source for x in facts.values()}
        # The Siemens management report corroborates the SI disposal's inclusion
        # in segment Profit; it is evidence even though the amount comes from CFS.
        original_paths = {x.source.source_id: x.original_path for x in facts.values()}
        if 'siemens_fy2025' in families:
            source, path = self.catalog._source('siemens_fy2025', 'siemens_2025_management')
            sources[source.source_id], original_paths[source.source_id] = source, path
        public = PublicTask(task_id, title, commission, spec.valuation_date, spec.valuation_date,
                            tuple(sources.values()), tuple(self.metadata[k] for k in wanted),
                            tuple(policies), output_layout(plan, labels))
        validate_public_task(public)
        if set(raw) != {x.input_id for x in public.inputs}:
            raise AssertionError('Public and private primitive input contracts differ')
        return GeneratedTask(spec, raw, public, original_paths,
                             {key: fact.provenance for key, fact in facts.items()}, profile, families, fixed_inputs)


def _distribution(inputs: _Inputs, definition: DistributionDefinition | None,
                  ownership: tuple[OwnershipInputs, ...]) -> DistributionInputs | None:
    if definition is None:
        return None
    holding = next(item for item in ownership if item.business_id == definition.business_id)
    if definition.fraction > inputs.values[holding.parent_ownership.input_id]:
        raise ValueError('Distributed ownership cannot exceed the parent holding')
    part = inputs.parameter('client.distribution.fraction', definition.fraction, '向母公司原股东分配的目标业务全部普通股比例')
    inputs.parameter('client.distribution.fee', definition.fee, '母公司支付的一次性税费与交易费用', inputs.currency + ' million', '估值日同日分配')
    return DistributionInputs(definition.business_id, part,
                              ClaimInputs('distribution_fee', one('client.distribution.fee'), 'subtract'),
                              DistributionConditions(True, True, True, True, True))


def _usd(catalog: ArchivedFactCatalog, definition: CommissionDefinition) -> GeneratedTask:
    b = _Inputs(catalog, 'USD')
    val = date(2025, 7, 31)
    mf = 'msft_fy2025'
    fact_map = {
        'revenue': ('revenue_2025', 'Microsoft FY2025收入'),
        'profit': ('operating_income_2025', 'Microsoft FY2025经营利润'),
        'depreciation': ('depreciation_expense_rounded_2025', 'Microsoft FY2025固定资产折旧'),
        'amortization': ('intangibles_amortization_expense_rounded_2025', 'Microsoft FY2025无形资产摊销'),
        'cash_ppe': ('cash_additions_property_equipment_2025', 'Microsoft现金购置固定资产流出，保留负号'),
        'new_finance_lease': ('finance_lease_rou_obtained_2025', 'Microsoft新增融资租赁使用权资产'),
        'capital_payables': ('ppe_purchases_in_accounts_payable_rounded_2025', 'Microsoft FY2025期末资本应付款'),
        'prior_capital_payables': ('ppe_purchases_in_accounts_payable_rounded_2024', 'Microsoft FY2024期末资本应付款'),
        'receivables': ('accounts_receivable_net_2025', 'Microsoft应收账款净额'),
        'inventory': ('inventories_2025', 'Microsoft存货'),
        'other_current_assets': ('other_current_assets_2025', 'Microsoft其他流动资产'),
        'payables': ('accounts_payable_2025', 'Microsoft应付账款'),
        'compensation': ('accrued_compensation_2025', 'Microsoft应付薪酬'),
        'unearned': ('current_unearned_revenue_2025', 'Microsoft短期递延收入'),
        'other_current_liabilities': ('other_current_liabilities_2025', 'Microsoft其他流动负债'),
        'operating_lease_current': ('operating_lease_liabilities_current_2025', 'Microsoft经营租赁流动负债'),
        'finance_lease_current': ('finance_lease_liabilities_current_2025', 'Microsoft融资租赁流动负债'),
        'cash': ('cash_equivalents_2025', 'Microsoft现金及等价物'),
        'securities': ('short_term_investments_2025', 'Microsoft短期投资'),
        'other_investments': ('equity_other_investments_2025', 'Microsoft权益及其他投资'),
        'short_debt': ('short_term_debt_2025', 'Microsoft短期借款'),
        'debt_current': ('current_long_term_debt_2025', 'Microsoft长期借款当期部分'),
        'debt_long': ('long_term_debt_2025', 'Microsoft长期借款非流动部分'),
        'finance_lease_long': ('finance_lease_liabilities_noncurrent_2025', 'Microsoft融资租赁非流动负债'),
    }
    for key, (fact, label) in fact_map.items():
        b.fact('facts.msft.' + key, mf, fact, label)
    key = lambda k: 'facts.msft.' + k
    ms_years = list(range(2026, 2036))
    growth = b.series('client.msft.growth', ['.12','.11','.10','.09','.08','.07','.06','.05','.04','.035'], 'Microsoft全年收入增长率', ms_years)
    p = lambda name, value, label: b.parameter('client.msft.' + name, value, label)
    cost = CapitalCostInputs(p('risk_free','.042','无风险利率'), p('equity_premium','.048','股权风险溢价'),
        p('initial_beta','1.20','Microsoft首年杠杆贝塔'), p('final_beta','1.00','Microsoft末年杠杆贝塔'),
        p('debt_cost','.051','税前债务成本'), p('debt_weight','.10','债务市场价值目标权重'),
        p('debt_tax_shield','.21','债务利息税盾率'))
    annual = AnnualEBITInputs('msft', val, val, date(2025,6,30), tuple(date(y,6,30) for y in ms_years),
        DirectRevenue(InputRef(key('revenue'))), one(key('profit')),
        sums((key('depreciation'),'add'),(key('amortization'),'add')),
        sums((key('cash_ppe'),'subtract'),(key('new_finance_lease'),'add'),(key('capital_payables'),'add'),(key('prior_capital_payables'),'subtract')),
        sums(*[(key(k),s) for k,s in [('receivables','add'),('inventory','add'),('other_current_assets','add'),('payables','subtract'),('capital_payables','add'),('compensation','subtract'),('unearned','subtract'),('other_current_liabilities','subtract'),('operating_lease_current','add'),('finance_lease_current','add')]]),
        growth, p('cash_tax','.21','Microsoft经营现金税率'),p('final_margin','.42','Microsoft末年经营利润率'),
        p('final_da','.095','Microsoft末年合格折旧摊销率'),p('final_investment','.12','Microsoft末年经济资本投入率'),cost,
        p('terminal_growth','.025','Microsoft长期收入增长率'),p('terminal_roic','.20','Microsoft稳定期新增资本回报率'))
    am_map = {'revenue': 'revenue', 'cash': 'cash_and_equivalents', 'securities':'marketable_securities',
              'short_debt':'other_short_term_borrowings','debt_current':'current_portion_long_term_debt',
              'debt_long':'long_term_debt_noncurrent','finance_lease_current':'finance_lease_current',
              'finance_lease_long':'finance_lease_noncurrent','financing_current':'financing_obligations_current',
              'financing_long':'financing_obligations_noncurrent'}
    am_labels = {'revenue':'收入','cash':'现金及等价物','securities':'可交易证券','short_debt':'其他短期借款',
                 'debt_current':'长期债务当期部分','debt_long':'长期债务非流动部分','finance_lease_current':'融资租赁流动负债',
                 'finance_lease_long':'融资租赁非流动负债','financing_current':'其他融资义务当期部分','financing_long':'其他融资义务长期部分'}
    for key_am,fact in am_map.items():
        b.fact('facts.amazon.'+key_am,'amazon_fy2024_update',fact,'Amazon FY2024 '+am_labels[key_am],period='FY2024' if key_am=='revenue' else '2024-12-31')
    amazon = _cash_budget(b, 'amazon', DirectRevenue(InputRef('facts.amazon.revenue')),
        AnnualTiming(val,date(2024,12,31),tuple(date(y,12,31) for y in range(2025,2035)),tuple(f'FY{y}' for y in range(2025,2035)),'actual_365'),
        ['.10','.095','.09','.085','.08','.07','.06','.05','.04','.035'],
        ['.18','.185','.19','.195','.20','.205','.21','.21','.21','.21'],
        ['.05','.052','.054','.056','.058','.06','.06','.06','.06','.06'],
        ['.14','.135','.13','.125','.12','.115','.11','.105','.10','.095'],
        '-.04','.25','.09','.03','.21','.06','.09')
    for name,value,label in [('operating_cash','12000','Amazon保留经营现金'),('nonmarketable','20000','Amazon非上市非经营资产整体条件价值'),
                             ('capital_payables','10000','Amazon估值日期初资本应付款'),('existing_awards','18000','Amazon存量奖励税后净请求权')]:
        b.parameter('client.amazon.'+name,value,label,'USD million')
    ms_claims = (
        ClaimInputs('ms_cash',sums((key('cash'),'add'),(key('securities'),'add')),'add'),
        ClaimInputs('ms_investments',one(key('other_investments')),'add'),
        ClaimInputs('ms_borrowings',sums(*[(key(k),'add') for k in ['short_debt','debt_current','debt_long']]),'subtract'),
        ClaimInputs('ms_finance_leases',sums((key('finance_lease_current'),'add'),(key('finance_lease_long'),'add')),'subtract'),
        ClaimInputs('ms_capital_payables',one(key('capital_payables')),'subtract'))
    am_claims = (
        ClaimInputs('am_excess_cash',sums(('facts.amazon.cash','add'),('client.amazon.operating_cash','subtract')),'add'),
        ClaimInputs('am_securities',one('facts.amazon.securities'),'add'),
        ClaimInputs('am_nonmarketable',one('client.amazon.nonmarketable'),'add'),
        ClaimInputs('am_borrowings',sums(*[('facts.amazon.'+k,'add') for k in ['short_debt','debt_current','debt_long']]),'subtract'),
        ClaimInputs('am_finance_leases',sums(('facts.amazon.finance_lease_current','add'),('facts.amazon.finance_lease_long','add')),'subtract'),
        ClaimInputs('am_other_financing',sums(('facts.amazon.financing_current','add'),('facts.amazon.financing_long','add')),'subtract'),
        ClaimInputs('am_capital_payables',one('client.amazon.capital_payables'),'subtract'),
        ClaimInputs('am_awards',one('client.amazon.existing_awards'),'subtract'))
    ownership = (OwnershipInputs('msft',b.parameter('client.parent.msft_ownership','.60','平台持有Microsoft全部普通股比例'),ms_claims),
                 OwnershipInputs('amazon',b.parameter('client.parent.amazon_ownership','.40','平台持有Amazon全部普通股比例'),am_claims))
    b.parameter('client.parent.issued_shares','1000000000','平台已发行普通股','shares')
    b.parameter('client.parent.treasury_shares','20000000','平台库存股','shares')
    b.parameter('client.parent.cash','1500','平台独立超额现金','USD million')
    b.parameter('client.parent.debt','5000','平台独立融资债权','USD million')
    event = _distribution(b, definition.distribution, ownership)
    spec = CalibrationSpec(val,'USD','millions',sums(('client.parent.issued_shares','add'),('client.parent.treasury_shares','subtract')),
        '客户给定平台期末已发行股数减库存股，单位为股；无额外稀释',None,(annual,),(amazon,),(),ownership,
        (ClaimInputs('platform_cash',one('client.parent.cash'),'add'),ClaimInputs('platform_debt',one('client.parent.debt'),'subtract')),event)
    commission = '为客户设定的美元持股平台建立完整条件估值。平台持有 Microsoft 与 Amazon 的指定普通股比例；请分别完成两家全部经营现金预测、终值和全部普通股估值，再计入平台自身现金、债权与实际净股数。' + ('同时计算所述同日股份分配后平台与原股东的价值。' if event else '')
    normalized_signs = any(fact.sign_convention != 'reported_sign' for fact in b.facts.values())
    return b.finish(spec,definition.task_id,definition.title,commission,
                    common_sections(event is not None, normalize_fact_signs=normalized_signs)+usd_sections(event.business_id if event else None),
                    {'msft':'Microsoft全部业务','amazon':'Amazon全部业务'},definition.profile,definition.source_families)


def _cash_budget(b, business_id, revenue, timing, growth, margins, tax_da, investment,
                 nwc, tax, wacc, terminal_g, terminal_margin, terminal_da, terminal_investment):
    years = [d.year for d in timing.cash_dates]
    prefix = 'client.' + business_id
    vectors = [b.series(prefix+'.'+name, values, business_id+' '+label,years)
               for name,values,label in [('growth',growth,'全年收入增长率'),('margin',margins,'现金经营利润率'),
                                        ('tax_da',tax_da,'税务折旧率'),('investment',investment,'经济净资本投入率'),
                                        ('nwc',[nwc]*len(years),'非现金经营营运资本率')]]
    periods = tuple(CashProfitPeriodInputs(*row) for row in zip(*vectors,strict=True))
    p=lambda name,value,label: b.parameter(prefix+'.'+name,value,business_id+' '+label)
    return CashProfitInputs(business_id,timing,revenue,p('base_nwc',nwc,'基期营运资本率'),periods,
        p('cash_tax',tax,'现金税率'),p('wacc',wacc,'企业现金流折现率'),
        CashProfitTerminalInputs(p('terminal_growth',terminal_g,'稳定增长率'),p('terminal_margin',terminal_margin,'稳定期现金利润率'),
                                 p('terminal_tax_da',terminal_da,'稳定期税务折旧率'),p('terminal_investment',terminal_investment,'稳定期经济投入率'),
                                 vectors[4][-1]))


def _eur(catalog: ArchivedFactCatalog, definition: CommissionDefinition) -> GeneratedTask:
    b = _Inputs(catalog,'EUR')
    val, years = date(2025,12,4), list(range(2026,2032))
    timing = RunRateTiming(val,tuple(date(y,9,30) for y in years),tuple(f'FY{y}' for y in years))
    stress = definition.profile == 'eur_industrial_loss'
    capital_calls = definition.profile == 'eur_financial_capital'
    family = 'siemens_fy2025'
    names = {'di':'digital_industries','si':'smart_infrastructure','mobility':'mobility','healthineers':'healthineers'}
    labels = {'di':'Digital Industries','si':'Smart Infrastructure','mobility':'Mobility','healthineers':'Healthineers'}
    growths = {'di':['.08','.07','.06','.05','.04','.025'],'si':['.07','.065','.055','.045','.035','.025'],
               'mobility':['.09','.08','.065','.05','.035','.025'],'healthineers':['.055','.05','.045','.035','.025','.02']}
    increments = {'di':['.005','.01','.015','.02','.02','.02'],
                  'si':['0','.0025','.005','.0075','.01','.01'],'mobility':['0','.0025','.005','.0075','.01','.01'],
                  'healthineers':['0','.0025','.005','.0075','.01','.01']}
    ratios={'di':('.018','.025','.12'),'si':('.016','.023','.10'),'mobility':('.020','.028','.08'),'healthineers':('.035','.042','.10')}
    b.fact('facts.si.disposal_gain',family,'smart_infrastructure.china_wiring_disposal_gain_before_tax.FY2025','SI中国配线业务处置税前收益')
    segments=[]
    for short,scope in names.items():
        revenue = b.fact('facts.'+short+'.revenue',family,scope+'.external_revenue.FY2025',labels[short]+' FY2025外部收入')
        profit = b.fact('facts.'+short+'.profit',family,scope+'.segment_profit.FY2025',labels[short]+' FY2025分部Profit')
        normalized = sums((profit.input_id,'add'),('facts.si.disposal_gain','subtract')) if short=='si' else one(profit.input_id)
        mode='absolute' if stress and short=='di' else 'base_increment'
        margin_values=['-.05','-.02','.06','.13','.16','.17'] if mode=='absolute' else increments[short]
        margin_label='绝对经营利润率预算' if mode=='absolute' else '相对正常化基期的利润率增量（百分点）'
        margin = MarginSchedule(mode,b.series('client.'+short+'.margin',margin_values,labels[short]+' '+margin_label,years))
        r=[b.parameter('client.'+short+'.'+name,value,labels[short]+' '+label) for name,value,label in
           zip(('da','investment','nwc'),ratios[short],('可加回折旧摊销率','经济资本投入率','非现金经营营运资本率'),strict=True)]
        segments.append(IndustrialSegmentInputs(short,revenue,normalized,
            b.series('client.'+short+'.growth',growths[short],labels[short]+' 年度化收入增长率',years),margin,*r))
    for key,fact,label in [('innovation','reconciliation.innovation_profit.FY2025','Innovation费用，保留负号'),
                           ('governance','reconciliation.governance_profit.FY2025','Governance费用，保留负号')]:
        b.fact('facts.central.'+key,family,fact,label)
    total_cost=sums(('facts.central.innovation','subtract'),('facts.central.governance','subtract'))
    central_growth=b.series('client.central.growth',['0','.02','.02','.02','.025','.025'],'中央现金费用增长率',years)
    core_tax=b.parameter('client.core.tax','.28','核心工业现金税率')
    core_wacc=b.parameter('client.core.wacc','.085','核心工业企业现金流折现率')
    core_g=b.parameter('client.core.terminal_growth','.025','核心工业及中央费用稳定增长率')
    if stress:
        members=tuple(InputRef('facts.'+s+'.revenue') for s in ('di','si','mobility'))
        groups=(TaxGroupInputs('di_core',('di',),core_tax,core_wacc,core_g,
                    ProportionalAllocation('central_expenses',total_cost,members[:1],members),central_growth),
                TaxGroupInputs('other_core',('si','mobility'),core_tax,core_wacc,core_g,
                    ProportionalAllocation('central_expenses',total_cost,members[1:],members),central_growth))
    else:
        groups=(TaxGroupInputs('core',('di','si','mobility'),core_tax,core_wacc,core_g,total_cost,central_growth),)
    groups += (TaxGroupInputs('healthineers',('healthineers',),b.parameter('client.h.tax','.25','Healthineers现金税率'),
        b.parameter('client.h.wacc','.08','Healthineers企业现金流折现率'),b.parameter('client.h.terminal_growth','.02','Healthineers稳定增长率'),
        SignedAmounts(()),central_growth),)
    sfs_k=b.fact('facts.sfs.capital',family,'sfs.allocated_equity.FY2025','SFS FY2025期末allocated equity')
    b.fact('facts.sfs.profit',family,'sfs.segment_profit_including_interest.FY2025','SFS FY2025 Profit／税前利润')
    b.fact('facts.sfs.disposal_gain',family,'sfs.india_equity_disposal_gain_before_tax.FY2025','SFS印度权益投资处置税前收益')
    sfs=RequiredEquityInputs('sfs',timing,sfs_k,sums(('facts.sfs.profit','add'),('facts.sfs.disposal_gain','subtract')),
        b.parameter('client.sfs.tax','.25','SFS正常化基期现金税率'),
        b.series('client.sfs.return_increment',['.01','.02','.025','.03','.035','.04'],'SFS相对基期税后资本收益率的增量',years),
        b.series('client.sfs.capital_growth',['.22','.18','.09','.06','.04','.01'] if capital_calls else ['.05','.05','.04','.035','.03','.025'],'SFS所需权益增长率',years),
        b.parameter('client.sfs.cost_of_equity','.105','SFS股权现金流折现率'),b.parameter('client.sfs.terminal_growth','.025','SFS稳定期资本和利润增长率'))
    other_rev=b.parameter('client.other_operations.base_revenue','2400','其余经营活动基期完整年度收入预算','EUR million','FY2025客户预算口径',
        '客户独立预算；覆盖其余中央经营单位及内部交易消除后的现金范围，排除四工业分部、SFS、Innovation和Governance；不得称为披露收入。')
    other=_cash_budget(b,'other_operations',DirectRevenue(other_rev),AnnualTiming(val,date(2025,9,30),timing.cash_dates,timing.period_ids,'actual_365'),
        ['.04','.04','.035','.03','.025','.025'],['.12','.125','.13','.13','.13','.13'],['.02']*6,['.035','.034','.033','.032','.03','.03'],
        '.08','.28','.085','.025','.13','.02','.03')
    bridge_facts = {
        'debt_current':('consolidated_balance_sheet.current_debt.FY2025','集团短期债务与长期债务当期部分'),
        'debt_long':('consolidated_balance_sheet.noncurrent_debt.FY2025','集团长期债务'),
        'cash':('consolidated_balance_sheet.cash_and_equivalents.FY2025','集团现金及等价物'),
        'pensions':('consolidated_balance_sheet.pension_provisions.FY2025','养老金及类似义务准备'),
        'guarantees':('capital_management.credit_guarantees_addition.FY2025','工业净债务中的信用担保加项'),
        'tradable_deduction':('capital_management.current_tradeable_debt_deduction.FY2025','流动可交易计息债务工具调节扣项，保留负号'),
        'energy':('noncurrent_financial_assets.siemens_energy_investment_carrying_amount.FY2025','Siemens Energy投资账面金额'),
        'sfs_debt':('sfs.debt.FY2025','SFS分配债务'),
        'issued_shares':('parent_shares.issued_shares.FY2025','母公司期末已发行股数'),
        'treasury_shares':('parent_shares.treasury_shares.FY2025','母公司期末库存股'),
    }
    for name,(fact,label) in bridge_facts.items(): b.fact('facts.group.'+name,family,fact,label)
    h_own=b.fact('facts.h.ownership',family,'healthineers.announced_ownership','2025-11-12公告时Healthineers持股比例')
    for name,value,label in [('h_debt','12000','H全部融资债权'),('h_cash','3000','H超额现金'),('sfs_cash','2000','SFS经营现金分配'),
                             ('core_nci','1500','核心及其余经营范围外部股东权益'),('h_subsidiary_nci','300','H合并子公司外部股东权益'),
                             ('other_assets','600','其余非经营权益净值')]:
        b.parameter('client.bridge.'+name,value,label,'EUR million')
    full=b.parameter('client.parent.full_ownership','1','核心及其余经营活动母公司持股比例',
        notes='固定结构条件：保持100%，用于母公司集中承担相关融资债权；不作为独立变化参数。')
    ownership=tuple(OwnershipInputs(g.group_id,full,()) for g in groups if g.group_id!='healthineers')
    ownership += (OwnershipInputs('healthineers',h_own,(
        ClaimInputs('h_cash',one('client.bridge.h_cash'),'add'),ClaimInputs('h_debt',one('client.bridge.h_debt'),'subtract'),
        ClaimInputs('h_nci',one('client.bridge.h_subsidiary_nci'),'subtract'))),
        OwnershipInputs('sfs',b.parameter('client.parent.sfs_ownership','.85' if capital_calls else '1','SFS母公司持股比例'),()),
        OwnershipInputs('other_operations',full,()))
    parent_claims=(
        ClaimInputs('core_excess_cash',sums(('facts.group.cash','add'),('client.bridge.sfs_cash','subtract'),('client.bridge.h_cash','subtract')),'add'),
        ClaimInputs('core_financing',sums(('facts.group.debt_current','add'),('facts.group.debt_long','add'),('facts.group.sfs_debt','subtract'),('client.bridge.h_debt','subtract')),'subtract'),
        ClaimInputs('core_pensions',one('facts.group.pensions'),'subtract'),ClaimInputs('core_guarantees',one('facts.group.guarantees'),'subtract'),
        ClaimInputs('core_nci',one('client.bridge.core_nci'),'subtract'),ClaimInputs('energy_investment',one('facts.group.energy'),'add'),
        ClaimInputs('tradable_instruments',sums(('facts.group.tradable_deduction','subtract')),'add'),ClaimInputs('other_nonoperating',one('client.bridge.other_assets'),'add'))
    event = _distribution(b, definition.distribution, ownership)
    event_target = event.business_id if event else None
    spec=CalibrationSpec(val,'EUR','millions',sums(('facts.group.issued_shares','add'),('facts.group.treasury_shares','subtract')),
        'FY2025已发行股数减库存股，客户沿用至估值日；单位为股，无额外稀释',IndustrialInputs(timing,tuple(segments),groups),(),(other,),(sfs,),ownership,parent_claims,event)
    commission='使用 Siemens FY2025 披露作为历史起点，为客户条件下的全部业务组合估值。范围包括四项工业业务、SFS、明确预算的其余经营活动，以及所列集团资产、融资与其他股东请求权。请给出母公司普通股及每股价值。'
    if event: commission+='同时计算所述同日股份分配后母公司价值、分配给原股东的资产价值及原股东合计价值。'
    business_labels={'core':'核心工业合并税组','di_core':'Digital Industries独立税组','other_core':'SI与Mobility合并税组',
                     'healthineers':'Healthineers全部业务','sfs':'SFS全部业务','other_operations':'其余经营活动客户预算'}
    business_labels={x.business_id:business_labels[x.business_id] for x in ownership}
    return b.finish(spec,definition.task_id,definition.title,commission,common_sections(event is not None)+eur_sections(stress,capital_calls,event_target),
                    business_labels,definition.profile,definition.source_families,frozenset({'client.parent.full_ownership'}))


def _tax_loss(catalog: ArchivedFactCatalog, definition: CommissionDefinition) -> GeneratedTask:
    conditions = definition.tax_loss
    b = _Inputs(catalog, 'USD')
    val = date(2026, 3, 31)
    budget, business = conditions.budget, conditions.business_id
    years = tuple(range(2027, 2027 + len(budget.revenue_growth)))
    timing = AnnualTiming(val, val, tuple(date(year, 3, 31) for year in years),
                          tuple(f'Y{index}' for index in range(1, len(years) + 1)), 'actual_fiscal_year')
    refs = {key: b.fact(f'facts.{business}.{key}', conditions.source_family,
                       selected.fact_id, selected.label)
            for key, selected in conditions.facts.items()}
    refs.update({key: b.parameter(f'client.{business}.{key}', amount.value, amount.label, 'USD million')
                 for key, amount in conditions.client_amounts.items()})

    share_keys = {term.input_key for term in conditions.share_terms}
    for key, reference in refs.items():
        expected_unit = 'shares' if key in share_keys else 'USD million'
        if b.metadata[reference.input_id].unit != expected_unit:
            raise ValueError(f'Primitive {key} requires {expected_unit} for its declared use')
    money_keys = {conditions.revenue_key, conditions.opening_loss_key}
    money_keys.update(term.input_key for claim in conditions.claims for term in claim.terms)
    if share_keys & money_keys:
        raise ValueError('A primitive cannot be both a share count and a monetary amount')

    def amount(terms):
        return SignedAmounts(tuple(SignedInput(refs[term.input_key], term.treatment) for term in terms))

    def parameter(name, value, label):
        return b.parameter(f'client.{business}.{name}', value, conditions.business_label + ' ' + label)

    series = []
    for name, label in (
        ('revenue_growth', '完整年度收入增长率'), ('cash_margin', '现金经营利润率'),
        ('tax_depreciation_ratio', '税务折旧摊销率'), ('investment_ratio', '经济净资本投入率'),
        ('nwc_ratio', '非现金经营营运资本率'),
    ):
        series.append(tuple(b.parameter(f'client.{business}.{name}.{period}', value,
            f'{conditions.business_label} {end.isoformat()}年度 {label}', period=f'完整年度截至{end.isoformat()}')
            for period, end, value in zip(timing.period_ids, timing.cash_dates, getattr(budget, name), strict=True)))
    policy = CashProfitInputs(business, timing, DirectRevenue(refs[conditions.revenue_key]),
        parameter('base_nwc_ratio', budget.base_nwc_ratio, '估值日经营营运资本占基准收入的比例'),
        tuple(CashProfitPeriodInputs(*row) for row in zip(*series, strict=True)),
        parameter('cash_tax_rate', budget.cash_tax_rate, '单一税池现金税率'),
        parameter('discount_rate', budget.discount_rate, '经营现金及税款节省共同折现率'),
        CashProfitTerminalInputs(
            parameter('terminal_growth', budget.terminal_growth, '长期增长率'),
            parameter('terminal_cash_margin', budget.terminal_cash_margin, '稳定期现金经营利润率'),
            parameter('terminal_tax_depreciation_ratio', budget.terminal_tax_depreciation_ratio, '稳定期税务折旧摊销率'),
            parameter('terminal_investment_ratio', budget.terminal_investment_ratio, '稳定期经济净资本投入率'),
            series[4][-1]),
        TaxLossInputs(refs[conditions.opening_loss_key],
            parameter('max_offset_fraction', budget.max_offset_fraction, '正税务所得的最大亏损抵扣比例'),
            conditions.max_transition_years))
    ownership = b.parameter(f'client.{business}.ownership', '1', '本委托全部经营范围归入母公司价值',
                           notes='固定结构条件：100%；合并范围内其他股东的权益按指定债权桥单独扣除。')
    claims = tuple(ClaimInputs(claim.item_id, amount(claim.terms), claim.treatment) for claim in conditions.claims)
    spec = CalibrationSpec(val, 'USD', 'millions', amount(conditions.share_terms),
        '按指定期末实际发行在外股份及客户范围计算，沿用至估值日；单位为股',
        None, (), (policy,), (), (OwnershipInputs(business, ownership, claims),), ())
    public_conditions = tax_loss_sections(conditions, timing, refs)
    commission = (f'使用{conditions.business_label}的原始披露作为历史起点，完成客户条件下的现金流折现估值。'
        '请计算经营现金、跨期亏损抵扣、正常纳税前的过渡期价值，以及全部普通股和每股价值。'
        '从空白工作簿开始，自行组织计算和支持表。')
    return b.finish(spec, definition.task_id, definition.title, commission,
                    common_sections(False, has_tax_losses=True) + public_conditions,
                    {business: conditions.business_label}, definition.profile, definition.source_families,
                    frozenset({ownership.input_id}))


def generate_tasks(repository: Path, definitions: Iterable[CommissionDefinition] | None = None) -> tuple[GeneratedTask, ...]:
    """Deterministic full compilation; no per-task user input or network request."""
    if definitions is None:
        definitions = load_commissions(Path(repository) / 'config/commissions.json')
    validated = CommissionCatalog(version=1, commissions=tuple(definitions)).commissions
    catalog = ArchivedFactCatalog(repository)
    builders = {'usd_dual_calendar': _usd, 'eur_standard': _eur,
                'eur_industrial_loss': _eur, 'eur_financial_capital': _eur,
                'usd_tax_loss_recovery': _tax_loss}
    return tuple(builders[definition.profile](catalog, definition) for definition in validated)
