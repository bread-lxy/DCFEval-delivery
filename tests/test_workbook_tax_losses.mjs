/** SDK-free controls for the independent tax-loss workbook formula planner. */
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import test from 'node:test';
import {planCalibrationSheet} from '../scripts/workbook/calibration_formulas.mjs';
import {planValuationSheets} from '../scripts/workbook/valuation_formulas.mjs';

function fixture(policy = undefined) {
  const references = {}, values = {};
  const primitive = (id, value) => {
    references[id] = `'Inputs'!$D$${Object.keys(references).length + 8}`;
    values[id] = value;
    return {input_id:id};
  };
  const timing = {valuation_date:'2026-03-31',base_period_end:'2026-03-31',
    cash_dates:['2027-03-31','2028-03-31','2029-03-31'],
    period_ids:['FY2027','FY2028','FY2029'],first_period_basis:'actual_fiscal_year'};
  const fields = ['revenue_growth','cash_margin','tax_depreciation_ratio','investment_ratio','nwc_ratio'];
  const periodValues = [['0','-.01','.02','.03','.1'],['.02','.1','.02','.03','.1'],['.03','.2','.02','.03','.1']];
  const source = {business_id:'operating',timing,
    revenue:{kind:'direct_revenue',value:primitive('revenue','1000')},
    base_nwc_ratio:primitive('base_nwc','.1'),
    periods:periodValues.map((row,i) => Object.fromEntries(fields.map((field,j) => [field,primitive(`p${i}.${field}`,row[j])]))),
    cash_tax_rate:primitive('tax_rate','.25'),discount_rate:primitive('discount_rate','.1'),
    terminal:Object.fromEntries(['growth',...fields.slice(1)].map((field,j) =>
      [field,primitive(`terminal.${field}`,['.03','.3','.02','.03','.1'][j])]))};
  const parameters = {timing:structuredClone(timing),base_revenue:'1000',base_nwc_ratio:'.1',
    periods:periodValues.map(row => Object.fromEntries(fields.map((field,j) => [field,row[j]]))),
    cash_tax_rate:'.25',discount_rate:'.1',
    terminal:{growth:'.03',cash_margin:'.3',tax_depreciation_ratio:'.02',investment_ratio:'.03',nwc_ratio:'.1'}};
  if (policy !== undefined) {
    source.tax_losses = policy === null ? null : {
      opening_loss:primitive('opening_loss',policy.opening_loss),
      max_offset_fraction:primitive('offset_fraction',policy.max_offset_fraction),
      max_transition_years:policy.max_transition_years};
    parameters.tax_losses = structuredClone(policy);
  }
  const ownership = primitive('ownership','1'), shares = primitive('shares','100');
  const calibration = {version:1,specification:{valuation_date:timing.valuation_date,currency:'USD',amount_unit:'millions',
    share_denominator:{kind:'signed_amounts',terms:[{reference:shares,treatment:'add'}]},share_count_basis:'ordinary shares',
    industrial:null,annual_ebit:[],cash_profit:[source],required_equity:[],
    ownership:[{business_id:'operating',parent_ownership:ownership,adjustments:[]}],parent_adjustments:[],distribution:null}};
  const valuation = {version:1,valuation_date:timing.valuation_date,currency:'USD',amount_unit:'millions',
    share_denominator:'100',share_count_basis:'ordinary shares',industrial:null,
    cash_flow_businesses:[{kind:'cash_profit',business_id:'operating',parameters}],
    ownership:[{business_id:'operating',parent_ownership:'1',adjustments:[]}],parent_adjustments:[],distribution:null};
  return {calibration,valuation,references,values};
}

const policy = {opening_loss:'240',max_offset_fraction:'.8',max_transition_years:4};
const plan = data => {
  const calibration = planCalibrationSheet(data.calibration,data.references,data.valuation);
  return {calibration,valuation:planValuationSheets(data.valuation,calibration.numericReferences)};
};

test('legacy formula plans retain the pre-tax-loss implementation byte for byte', () => {
  const original = plan(fixture());
  const hash = createHash('sha256').update(JSON.stringify(original)).digest('hex');
  // Captured by running the original planners before adding the new branch.
  assert.equal(hash,'1448582dbff7608982f2feb7c7651faee9282453592f68cbdef813922d8bc90d');
});

test('missing and explicit null policies have identical legacy plans and outputs', () => {
  const original = plan(fixture());
  for (const sourceNull of [false,true]) for (const targetNull of [false,true]) {
    const data = fixture();
    if (sourceNull) data.calibration.specification.cash_profit[0].tax_losses = null;
    if (targetNull) data.valuation.cash_flow_businesses[0].parameters.tax_losses = null;
    assert.deepEqual(plan(data),original);
  }
});

test('calibration links policy inputs and retains the fixed expansion horizon as structure', () => {
  const data = fixture(policy), planned = plan(data), prefix = '/cash_flow_businesses/0/parameters/tax_losses';
  assert.equal(planned.calibration.numericReferences[`${prefix}/opening_loss`],data.references.opening_loss);
  assert.equal(planned.calibration.numericReferences[`${prefix}/max_offset_fraction`],data.references.offset_fraction);
  assert.equal(planned.calibration.numericReferences[`${prefix}/max_transition_years`],undefined);
  const modified = structuredClone(data);
  modified.valuation.cash_flow_businesses[0].parameters.tax_losses.opening_loss = '999999';
  modified.valuation.cash_flow_businesses[0].parameters.tax_losses.max_offset_fraction = '.4';
  assert.deepEqual(plan(modified),planned, 'serialized financial results must not supply workbook constants');
  modified.valuation.cash_flow_businesses[0].parameters.tax_losses.max_transition_years++;
  assert.throws(() => plan(modified),/structure differs/);
  const absent = {...planned.calibration.numericReferences};
  delete absent[`${prefix}/opening_loss`];
  assert.throws(() => planValuationSheets(data.valuation,absent),/Missing or nonabsolute numeric reference/);
});

function column(index) {
  let text = '';
  for (let n=index+1; n; n=Math.floor((n-1)/26)) text = String.fromCharCode(65+(n-1)%26)+text;
  return text;
}

function cells(planned) {
  const formulas = new Map(), rows = new Map();
  for (const row of planned.calibration.rows) formulas.set(`'Calibration'!$D$${row.row}`,row.formula);
  for (const sheet of planned.valuation.schedules) {
    for (const row of sheet.rows.filter(row => !row.heading)) {
      const references = row.formulas[0].map((formula,i) => {
        const ref = `'${sheet.name}'!$${column(row.startColumn+i)}$${row.row}`;
        if (formula) formulas.set(ref,formula);
        return ref;
      });
      rows.set(`${sheet.name}:${row.label}`,{...row,references});
    }
  }
  return {formulas,rows};
}

const referencedCells = formula => formula.match(/'(?:[^']|'')+'!\$[A-Z]+\$[1-9][0-9]*/g) ?? [];
const operatingRow = (planned,label) => cells(planned).rows.get(`Cash profit 1:${label}`);

test('tax diagnostics have the complete public field set and absolute formula references', () => {
  const data = fixture(policy), planned = plan(data), outputs = planned.valuation.outputs;
  const oldIds = Object.keys(plan(fixture()).valuation.outputs);
  const forecastFields = ['taxable_income_before_losses','opening_tax_loss','new_tax_loss','tax_loss_used',
    'closing_tax_loss','taxable_income','cash_tax'];
  const terminalFields = ['normal_cash_tax','normal_fcff','opening_tax_loss','first_year_tax_loss_used',
    'closing_tax_loss','normal_tax_value','tax_benefit_value'];
  const extra = data.valuation.cash_flow_businesses[0].parameters.timing.period_ids.flatMap(period =>
    forecastFields.map(field => `business.operating.forecast.${period}.${field}`))
    .concat(terminalFields.map(field => `business.operating.terminal.${field}`));
  assert.deepEqual(Object.keys(outputs).sort(),[...oldIds,...extra].sort());
  const {formulas} = cells(planned);
  for (const [id,ref] of Object.entries(outputs)) assert.ok(formulas.has(ref),`missing output formula: ${id}`);
  const inputs = new Set(Object.values(data.references));
  for (const sheet of planned.valuation.schedules) {
    for (let index=3; index<4+sheet.dates.length; index++) inputs.add(`'${sheet.name}'!$${column(index)}$5`);
  }
  const visited = new Set(), active = new Set();
  const visit = ref => {
    assert.ok(formulas.has(ref) || inputs.has(ref),`dangling formula reference: ${ref}`);
    assert.ok(!active.has(ref),`circular formula reference: ${ref}`);
    if (visited.has(ref) || !formulas.has(ref)) return;
    active.add(ref);
    referencedCells(formulas.get(ref)).forEach(visit);
    active.delete(ref); visited.add(ref);
  };
  for (const ref of formulas.keys()) visit(ref);
});

test('explicit tax balances use reflected cumulative capacity through the first stable year', () => {
  const planned = plan(fixture(policy)), {formulas} = cells(planned);
  const row = label => operatingRow(planned,label);
  const adjusted = row('Offset capacity less newly generated losses');
  const cumulative = row('Cumulative adjusted offset capacity');
  const highest = row('Running maximum of cumulative capacity and initial loss');
  const closing = row('Closing tax loss principal'), used = row('Tax loss used');
  assert.equal(adjusted.references.length,4);
  for (let index=0; index<4; index++) {
    assert.ok(referencedCells(cumulative.formulas[0][index]).includes(adjusted.references[index]));
    assert.ok(referencedCells(highest.formulas[0][index]).includes(cumulative.references[index]));
    assert.equal(closing.formulas[0][index],`=${highest.references[index]}-${cumulative.references[index]}`);
    assert.ok(referencedCells(used.formulas[0][index]).includes(highest.references[index]));
  }
  const outputs = planned.valuation.outputs;
  assert.equal(formulas.get(outputs['business.operating.terminal.opening_tax_loss']),
    `=${outputs['business.operating.forecast.FY2029.closing_tax_loss']}`);
  assert.equal(outputs['business.operating.terminal.first_year_tax_loss_used'],used.references[3]);
  assert.equal(outputs['business.operating.terminal.closing_tax_loss'],closing.references[3]);
  const cash = row('Free cash flow to the firm'), actualTax = row('Cash operating tax');
  assert.ok(referencedCells(cash.formulas[0][3]).includes(actualTax.references[3]));
  assert.equal(outputs['business.operating.terminal.cash_flow'],cash.references[3]);
});

test('terminal value uses every actual cash year and a normally taxed tail after that horizon', () => {
  const planned = plan(fixture(policy)), {formulas} = cells(planned), outputs = planned.valuation.outputs;
  const row = label => operatingRow(planned,label);
  const opening = outputs['business.operating.terminal.opening_tax_loss'];
  let previousCapacity = '0';
  for (let year=1; year<=policy.max_transition_years+1; year++) {
    const capacity = row(`Year ${year} cumulative offset capacity`).references[0];
    assert.equal(row(`Year ${year} loss principal used`).formulas[0][0],
      `=MIN(${opening},${capacity})-MIN(${opening},${previousCapacity})`);
    assert.equal(row(`Year ${year} remaining loss principal`).formulas[0][0],`=MAX(${opening}-${capacity},0)`);
    assert.ok(row(`Year ${year} cash present value at forecast end`).formulas[0][0].endsWith(`^${year}`));
    previousCapacity = capacity;
  }
  const last = policy.max_transition_years+1;
  const remaining = row(`Year ${last} remaining loss principal`).references[0];
  const valueFormula = formulas.get(outputs['business.operating.terminal.value']);
  assert.ok(valueFormula.includes(`${remaining}=0`),'unconsumed losses must invalidate the value');
  const tail = row('Normal-tax tail after the expanded years');
  assert.equal(tail.formulas[0][0].match(/\^5/g)?.length,2,'tail grows N years and discounts N years');
  assert.ok(referencedCells(valueFormula).includes(row(`Year ${last} cumulative actual cash present value`).references[0]));
  assert.ok(referencedCells(valueFormula).includes(tail.references[0]));
  const ancestors = new Set();
  const visit = ref => {
    if (ancestors.has(ref)) return;
    ancestors.add(ref);
    if (formulas.has(ref)) referencedCells(formulas.get(ref)).forEach(visit);
  };
  visit(outputs['business.operating.terminal.value']);
  for (let year=1; year<=last; year++) {
    assert.ok(ancestors.has(row(`Year ${year} actual free cash flow`).references[0]));
  }
  assert.ok(!ancestors.has(outputs['business.operating.terminal.normal_tax_value']));
  assert.ok(!ancestors.has(outputs['business.operating.terminal.tax_benefit_value']));
  assert.equal(formulas.get(outputs['business.operating.terminal.tax_benefit_value']),
    `=${outputs['business.operating.terminal.value']}-${outputs['business.operating.terminal.normal_tax_value']}`);
});

test('exhaustion records the first exact zero and keeps an initially empty loss at year zero', () => {
  const planned = plan(fixture({...policy,opening_loss:'0'}));
  const opening = planned.valuation.outputs['business.operating.terminal.opening_tax_loss'];
  let previous = '0';
  for (let year=1; year<=policy.max_transition_years+1; year++) {
    const row = operatingRow(planned,`Earliest exhaustion year through year ${year}`);
    const closing = operatingRow(planned,`Year ${year} remaining loss principal`).references[0];
    assert.equal(row.formulas[0][0],`=IF(${opening}=0,0,IF(${previous}>0,${previous},IF(${closing}=0,${year},0)))`);
    previous = row.references[0];
  }
});

test('new policies reject partial tax years, malformed annual dates, and excessive expansion', () => {
  const changeTiming = change => {
    const data = fixture(policy);
    const timing = data.valuation.cash_flow_businesses[0].parameters.timing;
    change(timing);
    data.calibration.specification.cash_profit[0].timing = structuredClone(timing);
    data.calibration.specification.valuation_date = data.valuation.valuation_date = timing.valuation_date;
    return data;
  };
  assert.throws(() => plan(changeTiming(timing => { timing.valuation_date = '2026-09-30'; })),/complete fiscal years/);
  assert.throws(() => plan(changeTiming(timing => { timing.cash_dates[1] = '2028-04-01'; })),/consecutive complete/);
  const leap = basis => changeTiming(timing => {
    timing.valuation_date = timing.base_period_end = '2023-03-31';
    timing.cash_dates = ['2024-03-31','2025-03-31','2026-03-31'];
    timing.first_period_basis = basis;
  });
  assert.throws(() => plan(leap('actual_365')),/day-count basis/);
  assert.doesNotThrow(() => plan(leap('actual_fiscal_year')));
  for (const years of [0,-1,1.5,'4',1001]) {
    assert.throws(() => plan(fixture({...policy,max_transition_years:years})),/1 to 1000/);
  }
});
