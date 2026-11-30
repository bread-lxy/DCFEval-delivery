/** SDK-free reference planning. Financial formulas are imported unchanged. */
import fs from 'node:fs/promises';
import path from 'node:path';
import {createHash} from 'node:crypto';
import {fileURLToPath} from 'node:url';
import {planCalibrationSheet} from './calibration_formulas.mjs';
import {planValuationSheets} from './valuation_formulas.mjs';

const sha=bytes=>createHash('sha256').update(bytes).digest('hex');
const sameKeys=(a,b)=>JSON.stringify([...a].sort())===JSON.stringify([...b].sort());
const decimal=value=>{
  if(typeof value!=='string'||!value.trim())throw new Error('Numeric inputs require nonempty Decimal strings');
  const number=JSON.parse(value);
  if(typeof number!=='number'||!Number.isFinite(number))throw new Error(`Nonfinite spreadsheet input: ${value}`);
  if(number===0&&/[1-9]/.test(value.split(/[eE]/)[0]))throw new Error(`Input underflows spreadsheet precision: ${value}`);
  return number;
};

/** Mirrors the existing author's external layout contract, not its financial rules.
 * The existing artifact author is retained byte-for-byte for historical provenance.
 * Controls compare this entire formula_plan against its stored output.
 */
export function planReference(request){
  const required=['version','title','calibration_document','valuation_document','raw_inputs','inputs','outputs','sources'];
  if(!sameKeys(Object.keys(request),required)||request.version!==1)throw new Error('Unexpected reference request fields or version');
  if(typeof request.title!=='string'||!request.title.trim())throw new Error('A reference title is required');
  if(!Array.isArray(request.inputs)||!request.inputs.length||!Array.isArray(request.outputs)||!request.outputs.length)throw new Error('Input and output metadata are required');
  const ids=request.inputs.map(x=>x.input_id),outputIds=request.outputs.map(x=>x.field_id);
  if(new Set(ids).size!==ids.length||new Set(outputIds).size!==outputIds.length||!sameKeys(ids,Object.keys(request.raw_inputs)))throw new Error('Duplicate or mismatched fields');
  const primitive_layout=request.inputs.map((item,i)=>({input_id:item.input_id,sheet:'Inputs',cell:`D${i+8}`,unit:item.unit,origin:item.origin,period:item.period}));
  const refs=Object.fromEntries(primitive_layout.map(x=>[x.input_id,`'Inputs'!$D$${Number(x.cell.slice(1))}`]));
  const numbers=Object.fromEntries(Object.entries(request.raw_inputs).map(([id,value])=>[id,decimal(value)]));
  if(!Array.isArray(request.sources)||!request.sources.length)throw new Error('Original source metadata are required');
  const sourceIds=new Set();
  for(const source of request.sources){
    for(const key of ['source_id','filename','title','url','published_date','sha256'])
      if(typeof source[key]!=='string'||!source[key].trim())throw new Error(`Invalid source ${key}`);
    if(sourceIds.has(source.source_id))throw new Error(`Duplicate source ID: ${source.source_id}`);
    sourceIds.add(source.source_id);
  }
  for(const item of request.inputs){
    for(const key of ['input_id','label','unit','period','notes'])if(typeof item[key]!=='string')throw new Error(`Invalid public input ${key}`);
    if(!['reported_fact','client_assumption'].includes(item.origin))throw new Error('Unknown input origin');
    if(item.origin==='reported_fact'&&(!sourceIds.has(item.source_id)||!item.locator||item.value!==null))throw new Error('Reported facts require a listed source, locator and unsupplied public value');
    if(item.origin==='client_assumption'&&(decimal(item.value)!==numbers[item.input_id]||item.source_id!==null||item.locator!==null))throw new Error('Client input differs from published metadata');
    if(!['fraction','shares','USD million','EUR million'].includes(item.unit))throw new Error(`Unsupported input display unit: ${item.unit}`);
  }
  const calibration=planCalibrationSheet(request.calibration_document,refs,request.valuation_document);
  const valuation=planValuationSheets(request.valuation_document,calibration.numericReferences);
  if(!sameKeys(Object.keys(valuation.outputs),outputIds))throw new Error('Required outputs differ from formula plan');
  request.outputs.forEach((item,i)=>{
    if(item.sheet!=='Results'||item.cell!==`D${i+8}`||typeof item.label!=='string'||!item.label.trim())throw new Error('Results must use complete sequential D8 onward locations');
    if(decimal(item.absolute_tolerance)<0||decimal(item.relative_tolerance)<0)throw new Error('Negative output tolerance');
  });
  const formula_plan={version:1,primitive_layout,calibration,valuation,
    results:request.outputs.map(x=>({...x,formula:`=${valuation.outputs[x.field_id]}`}))};
  return {version:1,title:request.title,numbers,inputs:request.inputs,sources:request.sources,formula_plan,
    bindings:{version:2,inputs:Object.fromEntries(primitive_layout.map(({input_id,sheet,cell})=>[input_id,{sheet,cell}]))}};
}

if(process.argv[1]&&path.resolve(process.argv[1])===fileURLToPath(import.meta.url)){
  if(process.argv.length!==4)throw new Error('Usage: node plan_reference.mjs request.json new_plan.json');
  const input=path.resolve(process.argv[2]),output=path.resolve(process.argv[3]);
  const bytes=await fs.readFile(input),plan=planReference(JSON.parse(bytes.toString('utf8').replace(/^\uFEFF/,'')));
  const here=path.dirname(fileURLToPath(import.meta.url));
  plan.provenance={created_utc:new Date().toISOString(),request_sha256:sha(bytes),node:process.version,
    modules:Object.fromEntries(await Promise.all(['plan_reference.mjs','calibration_formulas.mjs','valuation_formulas.mjs'].map(async name=>[name,sha(await fs.readFile(path.join(here,name)))]))),
    financial_rules:'Unmodified planCalibrationSheet and planValuationSheets',artifact_sdk_imported:false,
    expected_outputs_supplied:false,native_recalculation_performed:false};
  if(sha(await fs.readFile(input))!==sha(bytes))throw new Error('Request changed during planning');
  await fs.writeFile(output,JSON.stringify(plan,null,2)+'\n',{flag:'wx'});
  console.log(JSON.stringify({output,inputs:plan.inputs.length,outputs:plan.formula_plan.results.length,schedules:plan.formula_plan.valuation.schedules.length}));
}
