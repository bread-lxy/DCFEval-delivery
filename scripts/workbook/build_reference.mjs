/** Private reference authoring. No expected output values are accepted. */
import fs from 'node:fs/promises';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
import {createHash} from 'node:crypto';
import {Workbook,SpreadsheetFile} from '@oai/artifact-tool';
import {planCalibrationSheet,writeCalibrationSheet} from './calibration_formulas.mjs';
import {planValuationSheets,writeValuationSheets} from './valuation_formulas.mjs';

const here=path.dirname(fileURLToPath(import.meta.url));
const sha=bytes=>createHash('sha256').update(bytes).digest('hex');
const amountFormat='#,##0.00;(#,##0.00);"-"';
const rateFormat='0.00%;(0.00%);"-"';
const integerFormat='#,##0;(#,##0);"-"';
const decimal=value=>{
  if(typeof value!=='string'||!value.trim()) throw new Error('Numeric inputs require nonempty Decimal strings');
  const number=JSON.parse(value);
  if(typeof number!=='number'||!Number.isFinite(number)) throw new Error(`Nonfinite spreadsheet input: ${value}`);
  if(number===0&&/[1-9]/.test(value.split(/[eE]/)[0])) throw new Error(`Input underflows spreadsheet precision: ${value}`);
  return number;
};
const readCell=(workbook,ref)=>{
  const bang=ref.lastIndexOf('!');
  return workbook.worksheets.getItem(ref.slice(1,bang-1).replaceAll("''", "'")).getRange(ref.slice(bang+1));
};
const sameKeys=(a,b)=>JSON.stringify([...a].sort())===JSON.stringify([...b].sort());
const formatFor=unit=>unit==='fraction'||unit==='decimal fraction'?rateFormat:unit==='shares'?integerFormat:amountFormat;
const estimatedLines=(text,width)=>Math.max(1,Math.ceil([...text].reduce((n,char)=>n+(char.charCodeAt(0)>255?2:1),0)/width));
const makeSheet=(workbook,name,title,lastColumn,lastRow)=>{
  const sheet=workbook.worksheets.add(name);
  sheet.showGridLines=false;
  const area=sheet.getRange(`C2:${lastColumn}${lastRow}`);
  area.format.font={name:'Arial',size:10,color:'#111827'};
  area.format.rowHeight=23;area.format.verticalAlignment='center';
  sheet.getRange('A1:B2').format.columnWidth=3;
  sheet.getRange('C2').values=[[title]];
  sheet.getRange('C2').format.font={name:'Arial',size:14,bold:true,color:'#111827'};
  sheet.getRange(`C4:${lastColumn}4`).format.borders={bottom:{style:'thin',color:'#CBD5E1'}};
  return sheet;
};
const header=(sheet,address,values)=>{
  const range=sheet.getRange(address);range.values=[values];
  range.format={fill:'#1F3D5B',font:{name:'Arial',size:10,bold:true,color:'#FFFFFF'},rowHeight:26,
    horizontalAlignment:'center',verticalAlignment:'center',borders:{insideVertical:{style:'thin',color:'#FFFFFF'}}};
};

export async function buildReference(requestPath,outputDirectory){
  requestPath=path.resolve(requestPath);outputDirectory=path.resolve(outputDirectory);
  const requestBytes=await fs.readFile(requestPath),request=JSON.parse(requestBytes.toString('utf8').replace(/^\uFEFF/,''));
  const required=['version','title','calibration_document','valuation_document','raw_inputs','inputs','outputs','sources'];
  if(!sameKeys(Object.keys(request),required)||request.version!==1) throw new Error('Unexpected reference request fields or version');
  if(typeof request.title!=='string'||!request.title.trim()) throw new Error('A reference title is required');
  if(!Array.isArray(request.inputs)||!request.inputs.length||!Array.isArray(request.outputs)||!request.outputs.length) throw new Error('Input and output metadata are required');
  const ids=request.inputs.map(item=>item.input_id),outputIds=request.outputs.map(item=>item.field_id);
  if(new Set(ids).size!==ids.length||new Set(outputIds).size!==outputIds.length||!sameKeys(ids,Object.keys(request.raw_inputs))) throw new Error('Duplicate or mismatched fields');
  const primitiveLayout=request.inputs.map((item,i)=>({input_id:item.input_id,sheet:'Inputs',cell:`D${i+8}`,
    unit:item.unit,origin:item.origin,period:item.period}));
  const primitiveReferences=Object.fromEntries(primitiveLayout.map(item=>[item.input_id,`'Inputs'!$D$${Number(item.cell.slice(1))}`]));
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
  const calibration=planCalibrationSheet(request.calibration_document,primitiveReferences,request.valuation_document);
  const valuation=planValuationSheets(request.valuation_document,calibration.numericReferences);
  if(!sameKeys(Object.keys(valuation.outputs),outputIds))throw new Error('Required outputs differ from formula plan');
  request.outputs.forEach((item,i)=>{
    if(item.sheet!=='Results'||item.cell!==`D${i+8}`||typeof item.label!=='string'||!item.label.trim())throw new Error('Results must use complete sequential D8 onward locations');
    if(decimal(item.absolute_tolerance)<0||decimal(item.relative_tolerance)<0)throw new Error('Negative output tolerance');
  });
  // Reserve a new output directory only after all request/plan checks succeed.
  await fs.mkdir(outputDirectory,{recursive:false});
  const workbook=Workbook.create(),lastResult=request.outputs.length+7,lastInput=request.inputs.length+7;
  const results=makeSheet(workbook,'Results',request.title,'G',lastResult);
  const inputs=makeSheet(workbook,'Inputs','原始事实与客户条件','K',lastInput);
  const sources=makeSheet(workbook,'Sources','原始资料目录','H',request.sources.length+7);
  sources.getRange('C3').values=[['来源文件与公开信息；金额定位见 Inputs 表']];
  for(const [col,width]of Object.entries({C:30,D:50,E:50,F:18,G:100,H:68}))
    sources.getRange(`${col}2:${col}${request.sources.length+7}`).format.columnWidth=width;
  header(sources,'C7:H7',['来源标识','文件名','文件名称','公开日期','原始链接','文件 SHA256']);
  request.sources.forEach((source,i)=>{
    const row=i+8;
    sources.getRange(`C${row}:H${row}`).values=[[source.source_id,source.filename,source.title,
      new Date(`${source.published_date}T00:00:00Z`),source.url,source.sha256]];
    sources.getRange(`F${row}`).setNumberFormat('yyyy-mm-dd');
    sources.getRange(`C${row}:H${row}`).format.wrapText=true;
    sources.getRange(`C${row}:H${row}`).format.rowHeight=Math.max(30,15*Math.max(
      estimatedLines(source.filename,45),estimatedLines(source.title,45),estimatedLines(source.url,90))+7);
  });
  results.tabColor='#1F3D5B';inputs.tabColor='#507291';
  results.getRange('C3').values=[[`估值日期：${request.valuation_document.valuation_date}；金额和股份单位见对应行`]];
  results.getRange(`C5:G5`).values=[['颜色说明：原始输入为蓝色；计算表跨表引用为绿色；汇总结果为黑色',null,null,null,null]];
  results.getRange(`C2:C${lastResult}`).format.columnWidth=66;
  results.getRange(`D2:D${lastResult}`).format.columnWidth=22;
  results.getRange(`E2:E${lastResult}`).format.columnWidth=24;
  results.getRange(`F2:F${lastResult}`).format.columnWidth=3;
  results.getRange(`G2:G${lastResult}`).format.columnWidth=64;
  header(results,'C7:E7',['估值结果','数值','单位']);
  results.getRange('G7').values=[['字段标识']];
  results.getRange('G7').format.font={name:'Arial',size:10,color:'#64748B'};
  inputs.getRange('C3').values=[['每个原始数值仅登记一个位置；正常化与分配金额在 Calibration 表计算']];
  inputs.getRange('C5').values=[['来源资料与客户条件按类别标明；披露单位已换算为本表注明的单位']];
  const widths={C:51,D:22,E:22,F:34,G:14,H:30,I:64,J:70,K:55};
  for(const [col,width]of Object.entries(widths))inputs.getRange(`${col}2:${col}${lastInput}`).format.columnWidth=width;
  header(inputs,'C7:K7',['输入名称','数值','单位','期间或时点','类别','来源标识','原件定位','口径说明','输入标识']);
  request.inputs.forEach((item,i)=>{
    const row=i+8;
    inputs.getRange(`C${row}:K${row}`).values=[[item.label,numbers[item.input_id],item.unit,item.period,
      item.origin==='reported_fact'?'原始披露':'客户条件',item.source_id??'',item.locator??'',item.notes,item.input_id]];
    inputs.getRange(`D${row}`).format.font={name:'Arial',size:10,color:'#0000FF',italic:item.unit==='fraction'};
    inputs.getRange(`D${row}`).setNumberFormat(formatFor(item.unit));
    for(const col of ['C','F','H','I','J','K'])inputs.getRange(`${col}${row}`).format.wrapText=true;
    const lines=Math.max(estimatedLines(item.label,45),estimatedLines(item.period,31),estimatedLines(item.locator??'',58),estimatedLines(item.notes,64),estimatedLines(item.input_id,50));
    inputs.getRange(`C${row}:K${row}`).format.rowHeight=Math.max(23,lines*15+7);
    if(item.unit==='fraction')inputs.getRange(`C${row}`).format.font={name:'Arial',size:10,color:'#111827',italic:true};
  });
  results.freezePanes.freezeRows(7);inputs.freezePanes.freezeRows(7);
  await writeCalibrationSheet(workbook,calibration);
  // Long traceability strings need their own readable lines. This formatting
  // changes no calibration cell addresses or financial formulas.
  const calibrationSheet=workbook.worksheets.getItem('Calibration');
  for(const row of calibration.rows){
    const targets=Object.entries(calibration.numericReferences).filter(([,ref])=>ref===`'Calibration'!$D$${row.row}`).map(([pointer])=>pointer);
    calibrationSheet.getRange(`E${row.row}:F${row.row}`).format.wrapText=true;
    const lines=Math.max(estimatedLines(row.input_ids.join(', '),50),estimatedLines(targets.join(', '),64));
    calibrationSheet.getRange(`C${row.row}:F${row.row}`).format.rowHeight=Math.min(400,Math.max(23,lines*15+7));
  }
  await writeValuationSheets(workbook,valuation);
  request.outputs.forEach((item,i)=>{
    const row=i+8;
    results.getRange(`C${row}`).values=[[item.label]];
    results.getRange(item.cell).formulas=[[`=${valuation.outputs[item.field_id]}`]];
    results.getRange(item.cell).setNumberFormat(formatFor(item.unit));
    results.getRange(`E${row}`).values=[[item.unit]];
    results.getRange(`G${row}`).values=[[item.field_id]];
    results.getRange(`G${row}`).format.font={name:'Arial',size:10,color:'#64748B'};
    results.getRange(`C${row}`).format.wrapText=true;
    results.getRange(`C${row}:G${row}`).format.rowHeight=Math.max(23,estimatedLines(item.label,60)*15+7);
    if(item.field_id.startsWith('parent.')||item.field_id.startsWith('distribution.')){
      results.getRange(`C${row}:E${row}`).format.fill='#E8EEF5';
      results.getRange(`C${row}:E${row}`).format.font={name:'Arial',size:10,bold:true,color:'#111827'};
    }
  });
  workbook.recalculate();
  const observations=Object.fromEntries(request.outputs.map(item=>[item.field_id,results.getRange(item.cell).values[0][0]]));
  for(const [id,value]of Object.entries(observations))if(typeof value!=='number'||!Number.isFinite(value))throw new Error(`Nonfinite authored result: ${id}: ${value}`);
  const snapshots=[],sheets=['Results','Inputs','Sources','Calibration',...valuation.schedules.map(s=>s.name)];
  for(const name of sheets){
    const inspected=await workbook.inspect({kind:'sheet',sheetId:name,include:'id,name',range:name==='Inputs'?'C7:K14':'C2:H23',maxChars:4500});
    snapshots.push({sheet:name,inspection:inspected.ndjson});
    const preview=await workbook.render({sheetName:name,range:name==='Results'?'C2:E22':name==='Inputs'?'C2:G16':name==='Sources'?`C2:H${request.sources.length+7}`:name==='Calibration'?'C2:F22':'C2:I27',scale:1.3,format:'png'});
    await fs.writeFile(path.join(outputDirectory,`preview_${name.replaceAll(' ','_')}.png`),new Uint8Array(await preview.arrayBuffer()));
  }
  const sourcePreview=await workbook.render({sheetName:'Inputs',range:'H7:K16',scale:1.2,format:'png'});
  await fs.writeFile(path.join(outputDirectory,'preview_Input_sources.png'),new Uint8Array(await sourcePreview.arrayBuffer()));
  const firstFact=request.inputs.findIndex(item=>item.origin==='reported_fact');
  if(firstFact>=0){
    const start=firstFact+8,end=Math.min(start+5,lastInput);
    for(const [suffix,columns]of [['values',['C','G']],['locators',['H','K']]]){
      const preview=await workbook.render({sheetName:'Inputs',range:`${columns[0]}${start}:${columns[1]}${end}`,scale:1.2,format:'png'});
      await fs.writeFile(path.join(outputDirectory,`preview_Reported_${suffix}.png`),new Uint8Array(await preview.arrayBuffer()));
    }
  }
  const errors=await workbook.inspect({kind:'match',searchTerm:'#REF!|#DIV/0!|#VALUE!|#NAME\\?|#N/A|#NUM!|#NULL!',options:{useRegex:true,maxResults:30},summary:'reference formula errors'});
  const exported=await SpreadsheetFile.exportXlsx(workbook);await exported.save(path.join(outputDirectory,'reference.xlsx'));
  const bindings={version:2,inputs:Object.fromEntries(primitiveLayout.map(({input_id,sheet,cell})=>[input_id,{sheet,cell}]))};
  const formulaPlan={version:1,primitive_layout:primitiveLayout,calibration,valuation,
    results:request.outputs.map(item=>({...item,formula:`=${valuation.outputs[item.field_id]}`}))};
  const writeJSON=(name,value)=>fs.writeFile(path.join(outputDirectory,name),JSON.stringify(value,null,2)+'\n');
  await writeJSON('bindings.json',bindings);await writeJSON('formula_plan.json',formulaPlan);
  await writeJSON('inspection.json',{sheets:snapshots,error_scan:errors.ndjson,output_observations:observations,
    output_count:request.outputs.length,input_count:request.inputs.length});
  const requestAfter=sha(await fs.readFile(requestPath));
  if(requestAfter!==sha(requestBytes))throw new Error('Request bytes changed during authoring');
  const moduleFiles=['build_reference.mjs','calibration_formulas.mjs','valuation_formulas.mjs'];
  const moduleHashes=Object.fromEntries(await Promise.all(moduleFiles.map(async name=>[name,sha(await fs.readFile(path.join(here,name)))])));
  const emitted=await fs.readdir(outputDirectory);
  const hashes=Object.fromEntries(await Promise.all(emitted.map(async name=>[name,sha(await fs.readFile(path.join(outputDirectory,name)))])));
  await writeJSON('provenance.json',{created_utc:new Date().toISOString(),request_path:requestPath,request_sha256:requestAfter,
    node:process.version,artifact_tool:'2.8.194',dependency_bundle:'26.1123.11515',modules:moduleHashes,files:hashes,
    inputs:request.inputs.length,outputs:request.outputs.length,sheets,raw_input_order:ids,
    raw_input_conversion:'Decimal strings to finite, non-underflowed JavaScript numbers; workbook engine precision',
    private_reference:true,expected_outputs_supplied:false,derived_values_written_as_constants:false,
    native_recalculation_performed_by_builder:false,model_calls:0,visual_previews_generated:true,visual_previews_reviewed_by_builder:false});
  return {output_directory:outputDirectory,inputs:ids.length,outputs:outputIds.length,sheets:sheets.length,request_sha256:requestAfter};
}

if(process.argv[1]&&path.resolve(process.argv[1])===fileURLToPath(import.meta.url)){
  if(process.argv.length!==4)throw new Error('Usage: node build_reference.mjs request.json new_output_directory');
  console.log(JSON.stringify(await buildReference(process.argv[2],process.argv[3])));
}
