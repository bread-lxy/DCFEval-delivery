/** Finite primitive-input calibrations. All financial numbers are cell links.
 * Documents must first pass calibration_io / valuation_io validation. This
 * module constructs formulas, never imports a numerical valuation result.
 */
const NUMBER = '#,##0.000000;(#,##0.000000);"-"';
const RATE = '0.0000%;(0.0000%);"-"';
const MARKER = '<numeric-cell-reference>';
const A1 = /^(?:'(?:[^']|'')+'|[A-Za-z_][A-Za-z0-9_]*)!\$[A-Z]{1,3}\$[1-9][0-9]*$/;
const sum = items => items.length ? `SUM(${items.join(',')})` : '0';
const dependencies = item => {
  const ids = new Set();
  const visit = value => {
    if (!value || typeof value !== 'object') return;
    if (Object.hasOwn(value, 'input_id')) ids.add(value.input_id);
    else Object.values(value).forEach(visit);
  };
  visit(item); return [...ids].sort();
};
const stable = value => JSON.stringify(value, (_, item) => item && !Array.isArray(item) && typeof item === 'object'
  ? Object.fromEntries(Object.keys(item).sort().map(key => [key, item[key]])) : item);

/** Return a JSON-serializable formula plan and the complete target cell map.
 * Business ordering is annual_ebit, cash_profit, required_equity, preserving
 * each recipe array's order. The target document is used only for structure.
 */
export function planCalibrationSheet(calibrationDocument, primitiveReferences, valuationDocument) {
  if (calibrationDocument.version !== 1 || valuationDocument.version !== 1) throw new Error('Expected document version 1');
  const spec = calibrationDocument.specification;
  const references = primitiveReferences instanceof Map ? Object.fromEntries(primitiveReferences) : primitiveReferences;
  const required = dependencies(spec);
  if (stable(required) !== stable(Object.keys(references).sort())) throw new Error('Primitive reference set differs from recipe');
  for (const id of required) if (typeof references[id] !== 'string' || !A1.test(references[id])) throw new Error(`Nonabsolute primitive reference: ${id}`);
  const rows = [], numericReferences = {}, auditRefs = {};
  const input = ref => {
    if (!ref || typeof ref.input_id !== 'string' || !Object.hasOwn(references, ref.input_id)) throw new Error('Invalid primitive InputRef');
    const cell = references[ref.input_id];
    return `IF(ISNUMBER(${cell}),${cell},NA())`;
  };
  const calc = (id, expression, source, format = NUMBER) => {
    if (Object.hasOwn(auditRefs, id)) throw new Error(`Duplicate calibration output: ${id}`);
    const row = rows.length + 8, ref = `'Calibration'!$D$${row}`;
    rows.push({row, label:id, formula:`=${expression}`, format, input_ids:dependencies(source)});
    auditRefs[id] = ref; return ref;
  };
  const bind = (pointer, ref) => {
    if (Object.hasOwn(numericReferences, pointer)) throw new Error(`Duplicate target pointer: ${pointer}`);
    numericReferences[pointer] = ref; return MARKER;
  };
  const direct = (pointer, ref) => { input(ref); return bind(pointer, references[ref.input_id]); };
  const directFields = (source, pointer, fields) => Object.fromEntries(fields.map(key => [key, direct(`${pointer}/${key}`, source[key])]));
  const directSequence = (source, pointer) => source.map((ref, i) => direct(`${pointer}/${i}`, ref));
  const signed = source => {
    if (source.kind !== 'signed_amounts') throw new Error('Expected signed_amounts');
    const ids = source.terms.map(term => term.reference.input_id);
    if (new Set(ids).size !== ids.length) throw new Error('Repeated primitive in signed amount');
    return source.terms.length ? source.terms.map(term => {
      if (!['add','subtract'].includes(term.treatment)) throw new Error('Unknown signed treatment');
      return `${term.treatment === 'subtract' ? '-' : '+'}(${input(term.reference)})`;
    }).join('') : '0';
  };
  // Validate complete allocation membership before creating any workbook.
  const pools = new Map();
  const visitAllocations = value => {
    if (!value || typeof value !== 'object') return;
    if (value.kind === 'proportional_allocation') {
      if (!pools.has(value.allocation_id)) pools.set(value.allocation_id, []);
      pools.get(value.allocation_id).push(value);
    } else Object.values(value).forEach(visitAllocations);
  };
  visitAllocations(spec);
  for (const [id, portions] of pools) {
    const first = portions[0], denominator = first.denominator_members.map(x => x.input_id).sort();
    const seen = [];
    if (!id || !denominator.length || new Set(denominator).size !== denominator.length) throw new Error('Invalid allocation denominator');
    for (const portion of portions) {
      const members = portion.numerator_members.map(x => x.input_id);
      if (!members.length || new Set(members).size !== members.length || members.some(x => !denominator.includes(x))
          || stable(portion.total) !== stable(first.total)
          || stable(portion.denominator_members.map(x => x.input_id).sort()) !== stable(denominator)) throw new Error(`Inconsistent allocation: ${id}`);
      seen.push(...members);
    }
    if (stable(seen.sort()) !== stable(denominator)) throw new Error(`Allocation does not partition members: ${id}`);
  }
  const amount = (id, source) => {
    let expression;
    if (source.kind === 'signed_amounts') expression = signed(source);
    else if (source.kind === 'proportional_allocation') {
      const members = source.denominator_members.map(input), denominator = sum(members);
      expression = `IF(AND(${members.map(x => `${x}>=0`).join(',')},${denominator}>0),(${signed(source.total)})*${sum(source.numerator_members.map(input))}/${denominator},NA())`;
    } else throw new Error(`Unsupported amount recipe: ${source.kind}`);
    return calc(id, expression, source);
  };
  const revenue = (id, source) => {
    let expression;
    if (source.kind === 'direct_revenue') expression = input(source.value);
    else if (source.kind === 'completed_annual_revenue') {
      const now=input(source.current_nine_months), annual=input(source.prior_annual), prior=input(source.prior_nine_months), growth=input(source.fourth_quarter_growth);
      expression = `IF(AND(${now}>=0,${prior}>=0,${annual}>=${prior},${growth}>-1),${now}+(${annual}-${prior})*(1+${growth}),NA())`;
    } else throw new Error(`Unsupported revenue recipe: ${source.kind}`);
    return calc(id, `IF((${expression})>0,${expression},NA())`, source);
  };
  const claim = (source, pointer, prefix) => ({item_id:source.item_id, treatment:source.treatment,
    amount:bind(`${pointer}/amount`, amount(`${prefix}.${source.item_id}`, source.amount))});
  let industrial = null;
  if (spec.industrial) {
    const source = spec.industrial;
    const segments = source.segments.map((segment, i) => {
      const prefix=`industrial.${segment.segment_id}`, pointer=`/industrial/segments/${i}`;
      const profit=amount(`${prefix}.normalized_profit`, segment.normalized_profit);
      const sales=input(segment.base_revenue);
      const margin=calc(`${prefix}.base_margin`, `IF(${sales}>0,${profit}/${sales},NA())`, [segment.normalized_profit,segment.base_revenue], RATE);
      if (!['absolute','base_increment'].includes(segment.margin_schedule.mode)) throw new Error('Unsupported margin schedule');
      const increments=segment.margin_schedule.values.map((ref,j) => bind(`${pointer}/margin_increment/${j}`,
        calc(`${prefix}.margin_increment.${j}`, segment.margin_schedule.mode==='absolute' ? `${input(ref)}-${margin}` : input(ref),
          segment.margin_schedule.mode==='absolute' ? [ref,segment.normalized_profit,segment.base_revenue] : ref, RATE)));
      return {segment_id:segment.segment_id, base_revenue:direct(`${pointer}/base_revenue`,segment.base_revenue),
        normalized_base_profit:bind(`${pointer}/normalized_base_profit`,profit),
        revenue_growth:directSequence(segment.revenue_growth,`${pointer}/revenue_growth`), margin_increment:increments,
        ...directFields(segment,pointer,['eligible_da_ratio','investment_ratio','nwc_ratio'])};
    });
    const groups=source.tax_groups.map((group,i) => {
      const pointer=`/industrial/tax_groups/${i}`, prefix=`tax_group.${group.group_id}`;
      return {group_id:group.group_id,segment_ids:group.segment_ids,
        ...directFields(group,pointer,['cash_tax_rate','discount_rate','terminal_growth']),
        central_base_cost:bind(`${pointer}/central_base_cost`,amount(`${prefix}.central_base_cost`,group.central_base_cost)),
        central_cost_growth:directSequence(group.central_cost_growth,`${pointer}/central_cost_growth`),
        residual_operating_value:bind(`${pointer}/residual_operating_value`,calc(`${prefix}.residual_operating_value`,'0',[]))};
    });
    industrial={timing:source.timing,segments,tax_groups:groups};
  }
  const businesses=[];
  for (const source of spec.annual_ebit) {
    const pointer=`/cash_flow_businesses/${businesses.length}/parameters`, prefix=`business.${source.business_id}`;
    const sales=revenue(`${prefix}.base_revenue`,source.revenue);
    const profit=amount(`${prefix}.normalized_profit`,source.normalized_profit);
    const da=amount(`${prefix}.eligible_da`,source.eligible_da);
    const investment=amount(`${prefix}.economic_investment`,source.economic_investment);
    const nwc=amount(`${prefix}.base_nwc`,source.base_nwc);
    const initial=[profit,da,investment].map((ref,i) => calc(`${prefix}.${['base_margin','base_da_ratio','base_investment_ratio'][i]}`,`${ref}/${sales}`,[source.revenue,[source.normalized_profit,source.eligible_da,source.economic_investment][i]],RATE));
    const nwcRatio=calc(`${prefix}.base_nwc_ratio`,`${nwc}/${sales}`,[source.revenue,source.base_nwc],RATE);
    const finals=[source.final_operating_margin,source.final_da_ratio,source.final_investment_ratio];
    const count=source.cash_dates.length;
    if (count<2 || source.revenue_growth.length!==count) throw new Error('Annual transition requires at least two aligned dates');
    const capital=(path,beta) => ({...directFields(source.capital_cost,path,['risk_free_rate','equity_risk_premium','pretax_cost_of_debt','debt_weight','debt_tax_shield_rate']),levered_beta:bind(`${path}/levered_beta`,beta)});
    const periods=source.cash_dates.map((period_end,i) => {
      const path=`${pointer}/periods/${i}`;
      const transitioned=initial.map((ref,j) => calc(`${prefix}.period.${i}.${['margin','da_ratio','investment_ratio'][j]}`,
        `${ref}+(${input(finals[j])}-${ref})*${i}/${count-1}`,[source.revenue,[source.normalized_profit,source.eligible_da,source.economic_investment][j],finals[j]],RATE));
      const first=input(source.capital_cost.initial_levered_beta), last=input(source.capital_cost.final_levered_beta);
      const beta=calc(`${prefix}.period.${i}.levered_beta`,`${first}+(${last}-${first})*${i}/${count-1}`,[source.capital_cost.initial_levered_beta,source.capital_cost.final_levered_beta]);
      return {period_end,revenue_growth:direct(`${path}/revenue_growth`,source.revenue_growth[i]),
        operating_margin:bind(`${path}/operating_margin`,transitioned[0]),cash_tax_rate:direct(`${path}/cash_tax_rate`,source.cash_tax_rate),
        depreciation_ratio:bind(`${path}/depreciation_ratio`,transitioned[1]),capex_ratio:bind(`${path}/capex_ratio`,transitioned[2]),
        operating_nwc_ratio:bind(`${path}/operating_nwc_ratio`,nwcRatio),capital_cost:capital(`${path}/capital_cost`,beta)};
    });
    const terminalPath=`${pointer}/terminal`;
    businesses.push({kind:'annual_ebit',business_id:source.business_id,parameters:{
      valuation_date:source.valuation_date,information_cutoff:source.information_cutoff,base_period_end:source.base_period_end,
      base_revenue:bind(`${pointer}/base_revenue`,sales),base_operating_nwc:bind(`${pointer}/base_operating_nwc`,nwc),periods,
      terminal:{growth:direct(`${terminalPath}/growth`,source.terminal_growth),operating_margin:direct(`${terminalPath}/operating_margin`,source.final_operating_margin),
        cash_tax_rate:direct(`${terminalPath}/cash_tax_rate`,source.cash_tax_rate),return_on_new_invested_capital:direct(`${terminalPath}/return_on_new_invested_capital`,source.terminal_roic),
        capital_cost:capital(`${terminalPath}/capital_cost`,references[source.capital_cost.final_levered_beta.input_id])}}});
  }
  for (const source of spec.cash_profit) {
    const pointer=`/cash_flow_businesses/${businesses.length}/parameters`, prefix=`business.${source.business_id}`;
    const sales=revenue(`${prefix}.base_revenue`,source.revenue);
    calc(`${prefix}.base_nwc`,`${sales}*${input(source.base_nwc_ratio)}`,[source.revenue,source.base_nwc_ratio]);
    const taxLosses = source.tax_losses == null ? {} : {tax_losses:{
      ...directFields(source.tax_losses,`${pointer}/tax_losses`,['opening_loss','max_offset_fraction']),
      max_transition_years:source.tax_losses.max_transition_years}};
    businesses.push({kind:'cash_profit',business_id:source.business_id,parameters:{timing:source.timing,
      base_revenue:bind(`${pointer}/base_revenue`,sales),...directFields(source,pointer,['base_nwc_ratio','cash_tax_rate','discount_rate']),
      periods:source.periods.map((period,i) => directFields(period,`${pointer}/periods/${i}`,['revenue_growth','cash_margin','tax_depreciation_ratio','investment_ratio','nwc_ratio'])),
      terminal:directFields(source.terminal,`${pointer}/terminal`,['growth','cash_margin','tax_depreciation_ratio','investment_ratio','nwc_ratio']),
      ...taxLosses}});
  }
  for (const source of spec.required_equity) {
    const pointer=`/cash_flow_businesses/${businesses.length}/parameters`, prefix=`business.${source.business_id}`;
    const profit=amount(`${prefix}.normalized_pretax_profit`,source.normalized_pretax_profit), tax=input(source.base_cash_tax_rate);
    const net=calc(`${prefix}.normalized_base_net_income`,`IF(AND(${tax}>=0,${tax}<=1),${profit}-MAX(${profit},0)*${tax},NA())`,[source.normalized_pretax_profit,source.base_cash_tax_rate]);
    const capital=input(source.opening_required_equity);
    calc(`${prefix}.base_return`,`IF(${capital}>0,${net}/${capital},NA())`,[source.normalized_pretax_profit,source.base_cash_tax_rate,source.opening_required_equity],RATE);
    businesses.push({kind:'required_equity',business_id:source.business_id,parameters:{timing:source.timing,
      ...directFields(source,pointer,['opening_required_equity','cost_of_equity','terminal_growth']),
      normalized_base_net_income:bind(`${pointer}/normalized_base_net_income`,net),
      return_increments:directSequence(source.return_increments,`${pointer}/return_increments`),capital_growth:directSequence(source.capital_growth,`${pointer}/capital_growth`)}});
  }
  const ownership=spec.ownership.map((item,i) => ({business_id:item.business_id,
    parent_ownership:direct(`/ownership/${i}/parent_ownership`,item.parent_ownership),
    adjustments:item.adjustments.map((entry,j) => claim(entry,`/ownership/${i}/adjustments/${j}`,`claims.${item.business_id}`))}));
  const parent=spec.parent_adjustments.map((item,i) => claim(item,`/parent_adjustments/${i}`,'claims.parent'));
  const event=spec.distribution;
  const distribution=event===null ? null : {business_id:event.business_id,
    distributed_fraction_of_total_equity:direct('/distribution/distributed_fraction_of_total_equity',event.fraction_of_total_equity),
    transaction_cost:claim(event.transaction_cost,'/distribution/transaction_cost','distribution'),unchanged_conditions:event.unchanged_conditions};
  const structure={version:1,valuation_date:spec.valuation_date,currency:spec.currency,amount_unit:spec.amount_unit,
    share_denominator:bind('/share_denominator',amount('parent.share_denominator',spec.share_denominator)),share_count_basis:spec.share_count_basis,
    industrial,cash_flow_businesses:businesses,ownership,parent_adjustments:parent,distribution};
  const cashProfitPaths = new Set(businesses.flatMap((business,i) => business.kind==='cash_profit'
    ? [`/cash_flow_businesses/${i}/parameters`] : []));
  // Known numeric paths are replaced with a marker; all remaining structure,
  // dates, identifiers and conditions must agree. No target number is used.
  const strip = (value,path='') => {
    if (Object.hasOwn(numericReferences,path)) {
      if (typeof value!=='string') throw new Error(`Target numeric field must be a serialized Decimal: ${path}`);
      return MARKER;
    }
    if (Array.isArray(value)) return value.map((item,i) => strip(item,`${path}/${i}`));
    if (value && typeof value==='object') return Object.fromEntries(Object.entries(value)
      .filter(([key,item]) => !(key==='tax_losses' && item===null && cashProfitPaths.has(path)))
      .map(([key,item]) => [key,strip(item,`${path}/${key}`)]));
    return value;
  };
  const stripped=strip(valuationDocument);
  if (stable(stripped)!==stable(structure)) {
    const differences=(actual,expected,path='') => {
      if(stable(actual)===stable(expected)) return [];
      if(actual && expected && typeof actual==='object' && typeof expected==='object')
        return [...new Set([...Object.keys(actual),...Object.keys(expected)])].flatMap(key=>differences(actual[key],expected[key],`${path}/${key}`));
      return [path];
    };
    throw new Error(`Valuation target structure differs from calibration recipe: ${differences(stripped,structure).join(', ')}`);
  }
  return {version:1,name:'Calibration',currency:spec.currency,amount_unit:spec.amount_unit,rows,numericReferences,auditRefs,
    business_order:businesses.map(({kind,business_id}) => ({kind,business_id}))};
}

/** Write an already constructed formula plan with artifact-tool. */
export async function writeCalibrationSheet(workbook, plan) {
  let existing;
  try { existing=workbook.worksheets.getItem(plan.name); } catch { existing=null; }
  if (existing) throw new Error(`Calibration sheet already exists: ${plan.name}`);
  const sheet=workbook.worksheets.add(plan.name), last=plan.rows.length+7;
  sheet.showGridLines=false;
  const area=sheet.getRange(`C2:F${last}`);
  area.format.font={name:'Arial',size:10,color:'#111827'};
  area.format.rowHeight=20; area.format.verticalAlignment='center';
  sheet.getRange(`C2:C${last}`).format.columnWidth=56;
  sheet.getRange(`D2:D${last}`).format.columnWidth=20;
  sheet.getRange(`E2:E${last}`).format.columnWidth=55;
  sheet.getRange(`F2:F${last}`).format.columnWidth=70;
  sheet.getRange('C2').values=[['Source and policy calibration']];
  sheet.getRange('C2').format.font={name:'Arial',size:14,bold:true,color:'#111827'};
  sheet.getRange('C3').values=[[`${plan.currency}; amounts in ${plan.amount_unit}; shares in individual shares`]];
  sheet.getRange('C7:F7').values=[['Calibration quantity','Value','Primitive dependencies','Valuation target paths']];
  sheet.getRange('C7:F7').format={fill:'#1F3D5B',font:{name:'Arial',size:10,bold:true,color:'#FFFFFF'},rowHeight:25};
  for (const row of plan.rows) {
    sheet.getRange(`C${row.row}`).values=[[row.label]];
    const value=sheet.getRange(`D${row.row}`);
    value.formulas=[[row.formula]]; value.setNumberFormat(row.format);
    value.format.font={name:'Arial',size:10,color:row.formula.replaceAll("'Calibration'!",'').includes('!')?'#008000':'#111827',italic:row.format===RATE};
    const targets=Object.entries(plan.numericReferences).filter(([,ref])=>ref===`'Calibration'!$D$${row.row}`).map(([path])=>path);
    sheet.getRange(`E${row.row}:F${row.row}`).values=[[row.input_ids.join(', '),targets.join(', ')]];
  }
  sheet.freezePanes.freezeRows(7);
  return {numericReferences:plan.numericReferences,auditRefs:plan.auditRefs};
}

export async function buildCalibrationSheet(workbook, calibrationDocument, primitiveReferences, valuationDocument) {
  return writeCalibrationSheet(workbook,planCalibrationSheet(calibrationDocument,primitiveReferences,valuationDocument));
}
