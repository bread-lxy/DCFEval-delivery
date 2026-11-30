/** Finite DCF schedules for artifact-tool workbooks.
 * Numeric inputs come only from JSON-pointer cell references. This module
 * never imports Python calculations, reads reference results, or writes a
 * financial result as a constant. Dates and policy structure are fixed.
 */
const AMOUNT_FORMAT = '#,##0.00;(#,##0.00);"-"';
const RATE_FORMAT = '0.00%;(0.00%);"-"';
const FACTOR_FORMAT = '0.000000';
const quote = name => `'${name.replaceAll("'", "''")}'`;
const column = index => {
  let value = index + 1, text = '';
  while (value) { value--; text = String.fromCharCode(65 + value % 26) + text; value = Math.floor(value / 26); }
  return text;
};
const sum = refs => refs.length ? `SUM(${refs.join(',')})` : '0';
const fixedDate = value => {
  const date = new Date(`${value}T00:00:00Z`);
  if (!Number.isFinite(date.getTime()) || date.toISOString().slice(0, 10) !== value) throw new Error(`Invalid fixed date: ${value}`);
  return date;
};
const dateFormula = value => {
  fixedDate(value);
  const [year, month, day] = value.split('-').map(Number);
  return `DATE(${year},${month},${day})`;
};

// These are formula recipes, not a second numerical evaluator. They are fully
// assembled before any workbook mutation so missing references fail early.
class Schedule {
  constructor(name, title, document, dates = []) {
    this.name = name; this.title = title; this.document = document;
    this.dates = dates; this.rows = []; this.nextRow = 7;
  }
  ref(row, col = 3) { return `${quote(this.name)}!$${column(col)}$${row}`; }
  periodRef(row, index) { return this.ref(row, 4 + index); }
  single(label, expression, format = AMOUNT_FORMAT) {
    const row = this.nextRow++;
    this.rows.push({ row, label, formulas: [[`=${expression}`]], startColumn: 3, format });
    return this.ref(row);
  }
  series(label, expressions, format = AMOUNT_FORMAT) {
    const row = this.nextRow++;
    this.rows.push({ row, label, formulas: [expressions.map(x => x === null ? '' : `=${x}`)], startColumn: 4, format });
    return expressions.map((_, index) => this.periodRef(row, index));
  }
  heading(label) { this.rows.push({ row: this.nextRow++, label, heading: true }); }
  date(index) { return this.periodRef(5, index); }
  fractions(firstDenominator = '365') {
    return this.series('Operating cash fraction', this.dates.map((_, index) => index ? '1' :
      `(${this.date(index)}-${this.ref(5)})/(${firstDenominator})`).concat('1'), FACTOR_FORMAT);
  }
  discounts(rates) {
    const row = this.nextRow;
    return this.series('Actual/365 present value factor', this.dates.map((_, index) => {
      const previousDate = index ? this.date(index - 1) : this.ref(5);
      const previousFactor = index ? this.periodRef(row, index - 1) : '1';
      return `${previousFactor}/(1+${rates[index]})^((${this.date(index)}-${previousDate})/365)`;
    }).concat(this.periodRef(row, this.dates.length - 1)), FACTOR_FORMAT);
  }
}

function inputResolver(references) {
  const read = path => references instanceof Map ? references.get(path) : references[path];
  return path => {
    const ref = read(path);
    // Deliberately accept a single absolute A1 reference, not an expression.
    if (typeof ref !== 'string' || !/^(?:'(?:[^']|'')+'|[A-Za-z_][A-Za-z0-9_]*)!\$[A-Z]{1,3}\$[1-9][0-9]*$/.test(ref)) {
      throw new Error(`Missing or nonabsolute numeric reference: ${path}`);
    }
    return `IF(ISNUMBER(${ref}),${ref},NA())`;
  };
}

function finishCash(schedule, identifier, periodIds, cash, discounts, terminalRate, growth, outputs, extraTerminalCondition = 'TRUE', continuingValue = null) {
  const count = periodIds.length;
  const present = schedule.series('Cash flow present value', periodIds.map((_, index) => `${cash[index]}*${discounts[index]}`).concat(null));
  const forecastPV = schedule.single('Forecast cash present value', sum(present.slice(0, count)));
  const terminalValue = continuingValue ?? schedule.single('Continuing value at final cash date',
    `IF(AND(${terminalRate}>${growth},${growth}>-1,${extraTerminalCondition}),${cash[count]}/(${terminalRate}-${growth}),NA())`);
  const terminalPV = schedule.single('Continuing value present value', `${terminalValue}*${discounts[count - 1]}`);
  const value = schedule.single('Total discounted business value', `${forecastPV}+${terminalPV}`);
  const prefix = `business.${identifier}`;
  periodIds.forEach((period, index) => {
    outputs[`${prefix}.forecast.${period}.cash_flow`] = cash[index];
    outputs[`${prefix}.forecast.${period}.present_value`] = present[index];
  });
  outputs[`${prefix}.terminal.cash_flow`] = cash[count];
  outputs[`${prefix}.terminal.value`] = terminalValue;
  outputs[`${prefix}.terminal.present_value`] = terminalPV;
  outputs[`${prefix}.forecast_present_value`] = forecastPV;
  return value;
}

function buildAnnual(schedule, business, path, input, outputs) {
  const p = business.parameters, count = p.periods.length;
  const revenueBase = schedule.single('Base fiscal-year revenue', input(`${path}/base_revenue`));
  const nwcBase = schedule.single('Base fiscal-year operating working capital', input(`${path}/base_operating_nwc`));
  const fraction = schedule.fractions(`${schedule.date(0)}-${dateFormula(p.base_period_end)}`);
  const terminalPath = `${path}/terminal`;
  const growth = schedule.series('Revenue growth', p.periods.map((_, i) => input(`${path}/periods/${i}/revenue_growth`))
    .concat(input(`${terminalPath}/growth`)), RATE_FORMAT);
  const margin = schedule.series('Operating margin', p.periods.map((_, i) => input(`${path}/periods/${i}/operating_margin`))
    .concat(input(`${terminalPath}/operating_margin`)), RATE_FORMAT);
  const taxRate = schedule.series('Operating cash tax rate', p.periods.map((_, i) => input(`${path}/periods/${i}/cash_tax_rate`))
    .concat(input(`${terminalPath}/cash_tax_rate`)), RATE_FORMAT);
  const daRatio = schedule.series('Eligible depreciation / revenue', p.periods.map((_, i) => input(`${path}/periods/${i}/depreciation_ratio`)).concat(null), RATE_FORMAT);
  const investmentRatio = schedule.series('Economic investment / revenue', p.periods.map((_, i) => input(`${path}/periods/${i}/capex_ratio`)).concat(null), RATE_FORMAT);
  const nwcRatio = schedule.series('Operating working capital / revenue', p.periods.map((_, i) => input(`${path}/periods/${i}/operating_nwc_ratio`)).concat(null), RATE_FORMAT);
  const capitalPaths = p.periods.map((_, i) => `${path}/periods/${i}/capital_cost`).concat(`${terminalPath}/capital_cost`);
  const drivers = {};
  for (const [key, label] of Object.entries({risk_free_rate:'Risk-free rate', equity_risk_premium:'Equity risk premium', levered_beta:'Levered beta',
    debt_weight:'Debt share of financing', pretax_cost_of_debt:'Pretax debt cost', debt_tax_shield_rate:'Debt tax shield rate'})) {
    drivers[key] = schedule.series(label, capitalPaths.map(x => input(`${x}/${key}`)), key === 'levered_beta' ? FACTOR_FORMAT : RATE_FORMAT);
  }
  const rate = schedule.series('Weighted average cost of capital', capitalPaths.map((_, i) =>
    `(1-${drivers.debt_weight[i]})*(${drivers.risk_free_rate[i]}+${drivers.levered_beta[i]}*${drivers.equity_risk_premium[i]})+${drivers.debt_weight[i]}*${drivers.pretax_cost_of_debt[i]}*(1-${drivers.debt_tax_shield_rate[i]})`), RATE_FORMAT);
  const discounts = schedule.discounts(rate);
  let row = schedule.nextRow;
  const revenue = schedule.series('Full-year revenue', growth.map((_, i) => `${i ? schedule.periodRef(row, i - 1) : revenueBase}*(1+${growth[i]})`));
  const profit = schedule.series('Operating profit', revenue.map((r, i) => `${r}*${margin[i]}`));
  const tax = schedule.series('Cash operating tax', profit.map((r, i) => `MAX(${r},0)*${taxRate[i]}`));
  const nopat = schedule.series('Operating profit after cash tax', profit.map((r, i) => `${r}-${tax[i]}`));
  const da = schedule.series('Eligible depreciation', p.periods.map((_, i) => `${revenue[i]}*${daRatio[i]}`).concat(null));
  const investment = schedule.series('Economic capital investment', p.periods.map((_, i) => `${revenue[i]}*${investmentRatio[i]}`).concat(null));
  const nwc = schedule.series('Year-end operating working capital', p.periods.map((_, i) => `${revenue[i]}*${nwcRatio[i]}`).concat(null));
  const change = schedule.series('Full-year working-capital investment', p.periods.map((_, i) => `${nwc[i]}-${i ? nwc[i - 1] : nwcBase}`).concat(null));
  const roic = schedule.single('Stable return on new invested capital', input(`${terminalPath}/return_on_new_invested_capital`), RATE_FORMAT);
  const cash = schedule.series('Free cash flow to the firm', p.periods.map((_, i) =>
    `(${nopat[i]}+${da[i]}-${investment[i]}-${change[i]})*${fraction[i]}`)
    .concat(`IF(${roic}>0,${nopat[count]}-${nopat[count]}*${growth[count]}/${roic},NA())`));
  return finishCash(schedule, business.business_id, p.periods.map(x => `FY${x.period_end.slice(0, 4)}`), cash, discounts, rate[count], growth[count], outputs);
}

function validateTaxLossTiming(p) {
  const {timing,tax_losses:policy} = p;
  if (!policy || !Number.isSafeInteger(policy.max_transition_years)
      || policy.max_transition_years < 1 || policy.max_transition_years > 1000) {
    throw new Error('Tax-loss reference expansion requires 1 to 1000 transition years');
  }
  if (timing.base_period_end !== timing.valuation_date) throw new Error('Tax losses require complete fiscal years from the valuation date');
  const dates = [timing.base_period_end,...timing.cash_dates].map(fixedDate);
  if (!p.periods.length || dates.length !== p.periods.length + 1 || timing.period_ids.length !== p.periods.length
      || dates.slice(1).some((date,i) => date.getUTCFullYear() !== dates[i].getUTCFullYear()+1
        || date.getUTCMonth() !== dates[i].getUTCMonth() || date.getUTCDate() !== dates[i].getUTCDate())) {
    throw new Error('Tax losses require consecutive complete fiscal-year cash dates');
  }
  if (!['actual_365','actual_fiscal_year'].includes(timing.first_period_basis)
      || (timing.first_period_basis === 'actual_365' && (dates[1]-dates[0])/86400000 !== 365)) {
    throw new Error('Tax-loss first-year day-count basis does not cover the complete fiscal year');
  }
}

/** Reflected cumulative capacity, independently of the Python balance update.
 * P and N are mutually exclusive. A accumulates cP-N, H is its running maximum
 * above the initial loss, and H-A is the remaining loss principal.
 */
function cashProfitTaxLosses(schedule, path, input, profit, depreciation) {
  const rawOpening = input(`${path}/tax_losses/opening_loss`);
  const rawFraction = input(`${path}/tax_losses/max_offset_fraction`);
  const initial = schedule.single('Initial tax loss principal', `IF(${rawOpening}>=0,${rawOpening},NA())`);
  const fraction = schedule.single('Maximum tax offset / positive tax base',
    `IF(AND(${rawFraction}>0,${rawFraction}<=1),${rawFraction},NA())`, RATE_FORMAT);
  const income = schedule.series('Taxable income before loss relief', profit.map((ref,i) => `${ref}-${depreciation[i]}`));
  const positive = schedule.series('Positive tax base before loss relief', income.map(ref => `MAX(${ref},0)`));
  const generated = schedule.series('New tax loss principal', income.map(ref => `MAX(-${ref},0)`));
  const capacity = schedule.series('Offset capacity less newly generated losses', positive.map((ref,i) => `${fraction}*${ref}-${generated[i]}`));
  let row = schedule.nextRow;
  const cumulative = schedule.series('Cumulative adjusted offset capacity', capacity.map((ref,i) =>
    `${i ? schedule.periodRef(row,i-1) : '0'}+${ref}`));
  row = schedule.nextRow;
  const highest = schedule.series('Running maximum of cumulative capacity and initial loss', cumulative.map((ref,i) =>
    `MAX(${i ? schedule.periodRef(row,i-1) : initial},${ref})`));
  const closing = schedule.series('Closing tax loss principal', cumulative.map((ref,i) => `${highest[i]}-${ref}`));
  const opening = schedule.series('Opening tax loss principal', closing.map((_,i) => i ? closing[i-1] : initial));
  const used = schedule.series('Tax loss used', positive.map((ref,i) =>
    `${fraction}*${ref}-(${highest[i]}-${i ? highest[i-1] : initial})`));
  const taxable = schedule.series('Taxable income after loss relief', positive.map((ref,i) => `${ref}-${used[i]}`));
  return {fraction,income,positive,generated,opening,used,closing,taxable};
}

/** Independent terminal route: actual annual cash through the fixed horizon,
 * then the normal-tax tail. Usage comes only from cumulative positive capacity.
 * The last balance must be exactly zero; the horizon never expires a tax loss.
 */
function taxLossContinuation(schedule, {opening,firstBase,firstPretax,taxRate,fraction,rate,growth,years,condition}) {
  const normalTax = schedule.single('Normal first stable-year cash tax', `${firstBase}*${taxRate}`);
  const normalCash = schedule.single('Normal first stable-year free cash flow', `${firstPretax}-${normalTax}`);
  const valid = `AND(${firstBase}>0,${growth}>=0,${rate}>${growth},${taxRate}>=0,${taxRate}<=1,${condition})`;
  const normalValue = schedule.single('Normal-tax continuing value', `IF(${valid},${normalCash}/(${rate}-${growth}),NA())`);
  let cumulative = '0', discountedCash = '0', exhausted = '0', closing;
  for (let year=1; year<=years; year++) {
    schedule.heading(`Tax-loss continuation: standard year ${year}`);
    const base = schedule.single(`Year ${year} positive tax base`, `${firstBase}*(1+${growth})^${year-1}`);
    const pretax = schedule.single(`Year ${year} pre-tax free cash flow`, `${firstPretax}*(1+${growth})^${year-1}`);
    const previous = cumulative;
    cumulative = schedule.single(`Year ${year} cumulative offset capacity`, `${previous}+${fraction}*${base}`);
    const used = schedule.single(`Year ${year} loss principal used`, `MIN(${opening},${cumulative})-MIN(${opening},${previous})`);
    closing = schedule.single(`Year ${year} remaining loss principal`, `MAX(${opening}-${cumulative},0)`);
    const tax = schedule.single(`Year ${year} actual cash tax`, `${taxRate}*(${base}-${used})`);
    const cash = schedule.single(`Year ${year} actual free cash flow`, `${pretax}-${tax}`);
    const present = schedule.single(`Year ${year} cash present value at forecast end`, `${cash}/(1+${rate})^${year}`);
    discountedCash = schedule.single(`Year ${year} cumulative actual cash present value`, `${discountedCash}+${present}`);
    exhausted = schedule.single(`Earliest exhaustion year through year ${year}`,
      `IF(${opening}=0,0,IF(${exhausted}>0,${exhausted},IF(${closing}=0,${year},0)))`, '0');
  }
  const exhaustion = schedule.single('Tax loss exhaustion year', `IF(${closing}=0,${exhausted},NA())`, '0');
  const tail = schedule.single('Normal-tax tail after the expanded years',
    `IF(${valid},${normalCash}*(1+${growth})^${years}/(${rate}-${growth})/(1+${rate})^${years},NA())`);
  const value = schedule.single('Continuing value from actual cash and normal-tax tail',
    `IF(AND(${valid},${closing}=0),${discountedCash}+${tail},NA())`);
  const benefit = schedule.single('Tax-loss benefit above normal-tax value', `${value}-${normalValue}`);
  return {normalTax,normalCash,normalValue,benefit,exhaustion,value};
}

function buildCashProfit(schedule, business, path, input, outputs) {
  const p = business.parameters, count = p.periods.length, term = `${path}/terminal`;
  const hasTaxLosses = p.tax_losses != null;
  if (hasTaxLosses) validateTaxLossTiming(p);
  const baseRevenue = schedule.single('Base fiscal-year revenue', input(`${path}/base_revenue`));
  const baseNwcRatio = schedule.single('Base operating working capital / revenue', input(`${path}/base_nwc_ratio`), RATE_FORMAT);
  const firstBasis = p.timing.first_period_basis === 'actual_365' ? '365' : `${schedule.date(0)}-${dateFormula(p.timing.base_period_end)}`;
  const fraction = schedule.fractions(firstBasis);
  const drivers = {};
  for (const [key, label] of Object.entries({revenue_growth:'Revenue growth', cash_margin:'Cash operating profit margin',
    tax_depreciation_ratio:'Tax depreciation / revenue', investment_ratio:'Net economic investment / revenue', nwc_ratio:'Operating working capital / revenue'})) {
    drivers[key] = schedule.series(label, p.periods.map((_, i) => input(`${path}/periods/${i}/${key}`))
      .concat(input(`${term}/${key === 'revenue_growth' ? 'growth' : key}`)), RATE_FORMAT);
  }
  const taxRate = schedule.single('Operating cash tax rate', input(`${path}/cash_tax_rate`), RATE_FORMAT);
  const rate = schedule.single('Cost of operating capital', input(`${path}/discount_rate`), RATE_FORMAT);
  const discounts = schedule.discounts(p.periods.map(() => rate));
  const row = schedule.nextRow;
  const revenue = schedule.series('Full-year revenue', drivers.revenue_growth.map((g, i) => `${i ? schedule.periodRef(row, i - 1) : baseRevenue}*(1+${g})`));
  const profit = schedule.series('Cash operating profit before tax', revenue.map((r, i) => `${r}*${drivers.cash_margin[i]}`));
  const da = schedule.series('Tax depreciation deduction', revenue.map((r, i) => `${r}*${drivers.tax_depreciation_ratio[i]}`));
  const losses = hasTaxLosses ? cashProfitTaxLosses(schedule,path,input,profit,da) : null;
  const tax = schedule.series('Cash operating tax', revenue.map((_, i) => losses
    ? `${losses.taxable[i]}*${taxRate}` : `MAX(${profit[i]}-${da[i]},0)*${taxRate}`));
  const investment = schedule.series('Net economic capital investment', revenue.map((r, i) => `${r}*${drivers.investment_ratio[i]}`));
  const nwc = schedule.series('Year-end operating working capital', revenue.map((r, i) => `${r}*${drivers.nwc_ratio[i]}`));
  const opening = schedule.single('Working capital at valuation date', `${baseRevenue}*${baseNwcRatio}+(${nwc[0]}-${baseRevenue}*${baseNwcRatio})*(1-${fraction[0]})`);
  const change = schedule.series('Remaining working-capital investment', nwc.map((r, i) => `${r}-${i ? nwc[i - 1] : opening}`));
  const cash = schedule.series('Free cash flow to the firm', revenue.map((_, i) => `(${profit[i]}-${tax[i]}-${investment[i]})*${fraction[i]}-${change[i]}`));
  if (losses) {
    const prefix = `business.${business.business_id}`;
    p.timing.period_ids.forEach((period,i) => {
      const quantities = {taxable_income_before_losses:losses.income[i],opening_tax_loss:losses.opening[i],
        new_tax_loss:losses.generated[i],tax_loss_used:losses.used[i],closing_tax_loss:losses.closing[i],
        taxable_income:losses.taxable[i],cash_tax:tax[i]};
      for (const [name,ref] of Object.entries(quantities)) outputs[`${prefix}.forecast.${period}.${name}`] = ref;
    });
    const firstPretax = schedule.single('First stable-year pre-tax free cash flow', `${profit[count]}-${investment[count]}-${change[count]}`);
    const continuation = taxLossContinuation(schedule,{opening:losses.opening[count],firstBase:losses.income[count],firstPretax,
      // One extra calculation year absorbs representational residue at the
      // exact last allowed exhaustion year. Every remaining dollar is still
      // carried forward; no balance is truncated or treated as expired.
      taxRate,fraction:losses.fraction,rate,growth:drivers.revenue_growth[count],years:p.tax_losses.max_transition_years+1,
      condition:`${drivers.nwc_ratio[count]}=${drivers.nwc_ratio[count-1]}`});
    const terminal = {normal_cash_tax:continuation.normalTax,normal_fcff:continuation.normalCash,
      opening_tax_loss:losses.opening[count],first_year_tax_loss_used:losses.used[count],closing_tax_loss:losses.closing[count],
      normal_tax_value:continuation.normalValue,tax_benefit_value:continuation.benefit};
    for (const [name,ref] of Object.entries(terminal)) outputs[`${prefix}.terminal.${name}`] = ref;
    return finishCash(schedule,business.business_id,p.timing.period_ids,cash,discounts,rate,drivers.revenue_growth[count],outputs,'TRUE',continuation.value);
  }
  return finishCash(schedule, business.business_id, p.timing.period_ids, cash, discounts, rate, drivers.revenue_growth[count], outputs,
    `${drivers.nwc_ratio[count]}=${drivers.nwc_ratio[count - 1]}`);
}

function buildRequiredEquity(schedule, business, path, input, outputs) {
  const p = business.parameters, count = p.timing.period_ids.length;
  const capitalBase = schedule.single('Required equity at valuation date', input(`${path}/opening_required_equity`));
  const incomeBase = schedule.single('Normalized annual net income', input(`${path}/normalized_base_net_income`));
  const returnBase = schedule.single('Initial net return on required equity', `${incomeBase}/${capitalBase}`, RATE_FORMAT);
  const fraction = schedule.fractions();
  const increments = schedule.series('Net return increase from the base year', p.return_increments.map((_, i) => input(`${path}/return_increments/${i}`)).concat(null), RATE_FORMAT);
  const growth = schedule.series('Required equity growth', p.capital_growth.map((_, i) => input(`${path}/capital_growth/${i}`)).concat(input(`${path}/terminal_growth`)), RATE_FORMAT);
  const rate = schedule.single('Cost of equity', input(`${path}/cost_of_equity`), RATE_FORMAT);
  const discounts = schedule.discounts(p.timing.period_ids.map(() => rate));
  let row = schedule.nextRow;
  const returns = schedule.series('Net return on beginning required equity', p.timing.period_ids.map((_, i) =>
    `${returnBase}+${increments[i]}`).concat(schedule.periodRef(row, count - 1)), RATE_FORMAT);
  // Opening capital points to the preceding closing balance. It is not an
  // average-capital earnings model, and terminal capital is not liquidated.
  row = schedule.nextRow;
  const opening = schedule.series('Beginning required equity', Array.from({length:count + 1}, (_, i) => i ? schedule.periodRef(row + 1, i - 1) : capitalBase));
  const closing = schedule.series('Ending required equity', opening.map((r, i) => `${r}*(1+${growth[i]}*${fraction[i]})`));
  const income = schedule.series('Net income after financing and tax', opening.map((r, i) => `${r}*${returns[i]}*${fraction[i]}`));
  const increase = schedule.series('New required equity capital', closing.map((r, i) => `${r}-${opening[i]}`));
  const cash = schedule.series('Cash available to shareholders', income.map((r, i) => `${r}-${increase[i]}`));
  return finishCash(schedule, business.business_id, p.timing.period_ids, cash, discounts, rate, growth[count], outputs);
}

function buildIndustrial(schedule, p, input, outputs) {
  const count = p.timing.period_ids.length;
  const fraction = schedule.fractions(), segments = new Map(), businessValues = new Map();
  const groups = new Map();
  p.tax_groups.forEach((group, index) => {
    const path = `/industrial/tax_groups/${index}`;
    schedule.heading(`Tax group ${group.group_id}`);
    const growth = schedule.single('Stable annual growth', input(`${path}/terminal_growth`), RATE_FORMAT);
    const rate = schedule.single('Cost of operating capital', input(`${path}/discount_rate`), RATE_FORMAT);
    const tax = schedule.single('Operating cash tax rate', input(`${path}/cash_tax_rate`), RATE_FORMAT);
    const residual = schedule.single('Additional precomputed operating value (must be zero)', input(`${path}/residual_operating_value`));
    groups.set(group.group_id, {group, path, growth, rate, tax, residual});
  });
  p.segments.forEach((segment, index) => {
    const path = `/industrial/segments/${index}`;
    const owners = [...groups.values()].filter(g => g.group.segment_ids.includes(segment.segment_id));
    if (owners.length !== 1) throw new Error(`Segment must belong to one tax group: ${segment.segment_id}`);
    const group = owners[0];
    schedule.heading(`Operating segment ${segment.segment_id}`);
    const baseRevenue = schedule.single('Revenue run rate at valuation date', input(`${path}/base_revenue`));
    const baseProfit = schedule.single('Normalized annual operating profit', input(`${path}/normalized_base_profit`));
    const baseMargin = schedule.single('Starting operating margin', `${baseProfit}/${baseRevenue}`, RATE_FORMAT);
    const growth = schedule.series('Revenue growth', segment.revenue_growth.map((_, i) => input(`${path}/revenue_growth/${i}`)).concat(group.growth), RATE_FORMAT);
    const increments = schedule.series('Operating margin increase from the base year', segment.margin_increment.map((_, i) => input(`${path}/margin_increment/${i}`)).concat(null), RATE_FORMAT);
    const daRatio = schedule.single('Eligible depreciation / revenue', input(`${path}/eligible_da_ratio`), RATE_FORMAT);
    const investmentRatio = schedule.single('Economic investment / revenue', input(`${path}/investment_ratio`), RATE_FORMAT);
    const nwcRatio = schedule.single('Operating working capital / revenue', input(`${path}/nwc_ratio`), RATE_FORMAT);
    let row = schedule.nextRow;
    const revenue = schedule.series('Revenue run rate at period end', growth.map((g, i) => `${i ? schedule.periodRef(row, i - 1) : baseRevenue}*(1+${g}*${fraction[i]})`));
    row = schedule.nextRow;
    const margin = schedule.series('Operating margin', p.timing.period_ids.map((_, i) => `${baseMargin}+${increments[i]}`)
      .concat(schedule.periodRef(row, count - 1)), RATE_FORMAT);
    const profit = schedule.series('Period operating profit', revenue.map((r, i) => `${r}*${margin[i]}*${fraction[i]}`));
    const da = schedule.series('Period eligible depreciation', revenue.map((r, i) => `${r}*${daRatio}*${fraction[i]}`));
    const investment = schedule.series('Period economic investment', revenue.map((r, i) => `${r}*${investmentRatio}*${fraction[i]}`));
    const nwc = schedule.series('Ending operating working capital', revenue.map(r => `${r}*${nwcRatio}`));
    const change = schedule.series('Working-capital investment', nwc.map((r, i) => `${r}-${i ? nwc[i - 1] : `${baseRevenue}*${nwcRatio}`}`));
    if (segments.has(segment.segment_id)) throw new Error(`Duplicate segment: ${segment.segment_id}`);
    segments.set(segment.segment_id, {profit, da, investment, change});
  });
  for (const [identifier, g] of groups) {
    schedule.heading(`Cash valuation ${identifier}`);
    const members = g.group.segment_ids.map(id => {
      if (!segments.has(id)) throw new Error(`Unknown segment: ${id}`);
      return segments.get(id);
    });
    const baseCost = schedule.single('Central cost run rate at valuation date', input(`${g.path}/central_base_cost`));
    const growth = schedule.series('Central cost growth', g.group.central_cost_growth.map((_, i) => input(`${g.path}/central_cost_growth/${i}`)).concat(g.growth), RATE_FORMAT);
    const row = schedule.nextRow;
    const costRunRate = schedule.series('Central cost run rate at period end', growth.map((r, i) => `${i ? schedule.periodRef(row, i - 1) : baseCost}*(1+${r}*${fraction[i]})`));
    const cost = schedule.series('Central costs in the period', costRunRate.map((r, i) => `${r}*${fraction[i]}`));
    const profit = schedule.series('Tax-group operating profit after central costs', cost.map((r, i) => `${sum(members.map(m => m.profit[i]))}-${r}`));
    const tax = schedule.series('Tax-group operating cash tax', profit.map(r => `MAX(${r},0)*${g.tax}`));
    const cash = schedule.series('Free cash flow to the firm', profit.map((r, i) => `${r}-${tax[i]}+${sum(members.map(m => m.da[i]))}-${sum(members.map(m => m.investment[i]))}-${sum(members.map(m => m.change[i]))}`));
    const discounts = schedule.discounts(p.timing.period_ids.map(() => g.rate));
    const value = finishCash(schedule, identifier, p.timing.period_ids, cash, discounts, g.rate, g.growth, outputs, `${g.residual}=0`);
    if (businessValues.has(identifier)) throw new Error(`Duplicate industrial tax group: ${identifier}`);
    businessValues.set(identifier, {value, basis:'enterprise'});
  }
  return businessValues;
}

function buildEquity(schedule, document, businesses, input, outputs) {
  const shares = schedule.single('Parent ordinary shares', input('/share_denominator'), '#,##0.00');
  const scale = {units:'1', thousands:'1000', millions:'1000000'}[document.amount_unit];
  if (!scale) throw new Error('Unsupported amount unit');
  const seenClaims = new Set(), owned = [], equities = new Map();
  const adjustment = (item, path) => {
    if (seenClaims.has(item.item_id)) throw new Error(`Duplicate claim identifier: ${item.item_id}`);
    seenClaims.add(item.item_id);
    if (!['add','subtract'].includes(item.treatment)) throw new Error('Unknown claim treatment');
    return schedule.single(item.item_id, `${item.treatment === 'subtract' ? '-' : ''}${input(`${path}/amount`)}`);
  };
  document.ownership.forEach((terms, index) => {
    const business = businesses.get(terms.business_id), path = `/ownership/${index}`;
    if (!business) throw new Error(`Ownership has no computed business: ${terms.business_id}`);
    if (equities.has(terms.business_id)) throw new Error(`Duplicate ownership record: ${terms.business_id}`);
    if (business.basis === 'equity' && terms.adjustments.length) throw new Error('Direct equity value cannot receive business financing adjustments');
    schedule.heading(`Equity ownership ${terms.business_id}`);
    const start = schedule.single(business.basis === 'equity' ? 'Computed business equity value' : 'Computed business enterprise value', business.value);
    const items = terms.adjustments.map((item, i) => adjustment(item, `${path}/adjustments/${i}`));
    const equity = schedule.single('Equity value before parent ownership', `${start}+${sum(items)}`);
    const fraction = schedule.single('Parent ownership fraction', input(`${path}/parent_ownership`), RATE_FORMAT);
    const parent = schedule.single('Equity value attributable to parent', `${equity}*${fraction}`);
    const prefix = `business.${terms.business_id}`;
    if (business.basis === 'enterprise') outputs[`${prefix}.enterprise_value`] = business.value;
    outputs[`${prefix}.equity_value`] = equity;
    outputs[`${prefix}.parent_owned_value`] = parent;
    equities.set(terms.business_id, {equity, fraction}); owned.push(parent);
  });
  if (equities.size !== businesses.size) throw new Error('Every computed business needs exactly one ownership record');
  schedule.heading('Parent equity valuation');
  const parentItems = document.parent_adjustments.map((item, index) => adjustment(item, `/parent_adjustments/${index}`));
  const parent = schedule.single('Parent equity value', `${sum(owned)}+${sum(parentItems)}`);
  const price = schedule.single('Parent value per ordinary share', `${parent}*${scale}/${shares}`);
  outputs['parent.equity_value'] = parent; outputs['parent.value_per_share'] = price;
  if (document.distribution) {
    const event = document.distribution, business = equities.get(event.business_id);
    if (!business) throw new Error('Distributed business is absent');
    if (Object.values(event.unchanged_conditions).some(value => value !== true) || Object.keys(event.unchanged_conditions).length !== 5) throw new Error('Distribution requires all five unchanged conditions');
    if (event.transaction_cost.treatment !== 'subtract') throw new Error('Distribution cost must be parent-paid');
    schedule.heading('Distribution to original shareholders');
    const fraction = schedule.single('Fraction of all business equity distributed', input('/distribution/distributed_fraction_of_total_equity'), RATE_FORMAT);
    const retained = schedule.single('Parent ownership retained', `IF(AND(${fraction}>=0,${fraction}<=${business.fraction}),${business.fraction}-${fraction},NA())`, RATE_FORMAT);
    const distributed = schedule.single('Equity value distributed', `IF(ISNUMBER(${retained}),${business.equity}*${fraction},NA())`);
    const signedCost = adjustment(event.transaction_cost, '/distribution/transaction_cost');
    const after = schedule.single('Parent equity after distribution and fees', `${parent}-${distributed}+${signedCost}`);
    const afterPrice = schedule.single('Parent value per share after distribution', `${after}*${scale}/${shares}`);
    const distributedPrice = schedule.single('Distributed asset value per original share', `${distributed}*${scale}/${shares}`);
    const combined = schedule.single('Combined value per original share', `(${after}+${distributed})*${scale}/${shares}`);
    Object.assign(outputs, {'distribution.retained_parent_ownership':retained, 'distribution.equity_value':distributed,
      'distribution.parent_equity_value_after':after, 'distribution.parent_value_per_share_after':afterPrice,
      'distribution.value_per_original_share':distributedPrice, 'distribution.combined_value_per_original_share':combined});
  }
}

/** Construct a JSON-serializable schedule plan with semantic output references.
 * The document must first pass valuation_io's financial/schema validation.
 * numericReferences covers every used numeric input, including calibrated
 * values; all referenced source sheets must already exist. The caller owns
 * Results, provenance, input edits, final recalculation, rendering and export.
 */
export function planValuationSheets(valuationDocument, numericReferences) {
  const document = valuationDocument, input = inputResolver(numericReferences);
  if (document.version !== 1) throw new Error('Expected valuation document version 1');
  const schedules = [], outputs = {}, businesses = new Map();
  const putBusiness = (identifier, value) => {
    if (!/^[A-Za-z0-9_]+$/.test(identifier) || businesses.has(identifier)) throw new Error(`Duplicate or invalid business: ${identifier}`);
    businesses.set(identifier, value);
  };
  if (document.industrial) {
    const schedule = new Schedule('Industrial', 'Industrial cash-flow valuation', document, document.industrial.timing.cash_dates);
    schedules.push(schedule);
    for (const [id, value] of buildIndustrial(schedule, document.industrial, input, outputs)) putBusiness(id, value);
  }
  document.cash_flow_businesses.forEach((business, index) => {
    const path = `/cash_flow_businesses/${index}/parameters`, p = business.parameters;
    const annual = business.kind === 'annual_ebit';
    const dates = annual ? p.periods.map(x => x.period_end) : p.timing.cash_dates;
    const names = {annual_ebit:'Annual EBIT',cash_profit:'Cash profit',required_equity:'Equity capital'};
    if (!names[business.kind]) throw new Error(`Unsupported policy: ${business.kind}`);
    const schedule = new Schedule(`${names[business.kind]} ${index + 1}`, `${business.business_id}: ${names[business.kind]}`, document, dates);
    schedules.push(schedule);
    const build = {annual_ebit:buildAnnual,cash_profit:buildCashProfit,required_equity:buildRequiredEquity}[business.kind];
    const value = build(schedule, business, path, input, outputs);
    putBusiness(business.business_id, {value, basis:business.kind === 'required_equity' ? 'equity' : 'enterprise'});
  });
  if (!businesses.size) throw new Error('At least one cash-flow business is required');
  const equity = new Schedule('Equity', 'Ownership and equity valuation', document);
  schedules.push(equity); buildEquity(equity, document, businesses, input, outputs);
  return {version:1, valuation_date:document.valuation_date, currency:document.currency,
    amount_unit:document.amount_unit,
    schedules:schedules.map(({name,title,dates,rows,nextRow}) => ({name,title,dates:[...dates],rows,nextRow})), outputs};
}

/** Write a JSON-serializable formula plan using artifact-tool. */
export async function writeValuationSheets(workbook, plan) {
  const document = plan, {schedules, outputs} = plan;
  // Refuse overwrites, then create all referenced sheets before writing any
  // cross-sheet formulas. Missing numeric mappings have already failed above.
  for (const schedule of schedules) {
    let existing;
    try { existing = workbook.worksheets.getItem(schedule.name); } catch { existing = null; }
    if (existing) throw new Error(`Calculation sheet already exists: ${schedule.name}`);
  }
  const sheets = schedules.map(schedule => workbook.worksheets.add(schedule.name));
  schedules.forEach((schedule, index) => {
    const sheet = sheets[index], lastColumn = schedule.dates.length ? 4 + schedule.dates.length : 3;
    sheet.showGridLines = false;
    const area = sheet.getRange(`C2:${column(lastColumn)}${schedule.nextRow}`);
    area.format.font = {name:'Arial',size:10,color:'#111827'};
    area.format.rowHeight = 19;
    area.format.verticalAlignment = 'center';
    sheet.getRange(`C2:C${schedule.nextRow}`).format.columnWidth = 54;
    sheet.getRange(`D2:${column(lastColumn)}${schedule.nextRow}`).format.columnWidth = 19;
    sheet.getRange('C2').values = [[schedule.title]];
    sheet.getRange('C2').format.font = {name:'Arial',size:14,bold:true,color:'#111827'};
    sheet.getRange('C3').values = [[`${document.currency}; amounts in ${document.amount_unit}; shares in individual shares`]];
    sheet.getRange('C3').format.font = {name:'Arial',size:10,italic:true,color:'#4B5563'};
    sheet.getRange('C5').values = [['Cash date / valuation date']];
    sheet.getRange('D5').values = [[fixedDate(document.valuation_date)]];
    sheet.getRange(`D5:${column(lastColumn)}5`).setNumberFormat('dd-mmm-yy');
    if (schedule.dates.length) {
      sheet.getRangeByIndexes(4,4,1,schedule.dates.length + 1).values = [[...schedule.dates.map(fixedDate),'Stable year']];
      sheet.freezePanes.freezeRows(5);
    }
    sheet.getRange(`C5:${column(lastColumn)}5`).format = {fill:'#1F3D5B',font:{name:'Arial',size:10,bold:true,color:'#FFFFFF'},rowHeight:24};
    sheet.getRange(`D5:${column(lastColumn)}5`).format.horizontalAlignment = 'center';
    sheet.getRange(`D5:${column(lastColumn)}5`).format.borders = {insideVertical:{style:'thin',color:'#FFFFFF'}};
    for (const row of schedule.rows) {
      sheet.getRange(`C${row.row}`).values = [[row.label]];
      if (row.heading) {
        sheet.getRange(`C${row.row}:${column(lastColumn)}${row.row}`).format = {fill:'#E5EDF5',font:{name:'Arial',size:10,bold:true,color:'#111827'}};
      } else {
        const range = sheet.getRangeByIndexes(row.row - 1,row.startColumn,1,row.formulas[0].length);
        range.formulas = row.formulas;
        range.setNumberFormat(row.format);
        range.format.font = {name:'Arial',size:10,color:'#111827',italic:row.format===RATE_FORMAT};
        if (row.format===RATE_FORMAT) sheet.getRange(`C${row.row}`).format.font = {name:'Arial',size:10,color:'#111827',italic:true};
        row.formulas[0].forEach((formula, cellIndex) => {
          if (formula.replaceAll(`${quote(schedule.name)}!`, '').includes('!')) {
            sheet.getCell(row.row - 1,row.startColumn + cellIndex).format.font = {name:'Arial',size:10,color:'#008000',italic:row.format===RATE_FORMAT};
          }
        });
      }
    }
  });
  return outputs;
}

/** Compatibility entry point: construct the pure plan, then write it. */
export async function buildValuationSheets(workbook, valuationDocument, numericReferences) {
  return writeValuationSheets(workbook, planValuationSheets(valuationDocument, numericReferences));
}
