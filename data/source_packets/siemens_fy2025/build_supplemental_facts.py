"""Rebuild supplementary FY2025 Siemens evidence from the retained original PDFs.

Run with Python and PyMuPDF. This reads source PDFs and the old index, never writes
the old index, and verifies each selected cell/quotation against PDF text objects.
The manually selected table columns are checked against both year headers and
their physical x coordinates, so a matching number elsewhere is insufficient.
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

import fitz

BASE = Path(__file__).resolve().parent
OLD_SHA = "1ef6b438bbbc4ff6a88c39f875bd8b44a8d704161caef864e89549d86fdc736b"
SHA = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
manifest = {s["source_id"]: s for s in json.loads((BASE / "source_manifest.json").read_text(encoding="utf-8"))}
old = json.loads((BASE / "facts.json").read_text(encoding="utf-8"))
old_facts = {f["fact_id"]: f for f in old["facts"]}
assert SHA(BASE / "facts.json") == OLD_SHA, "The original fact index changed; review before rebuilding."
docs = {}
for sid in ("siemens_2025_cfs", "siemens_2025_management"):
    src = manifest[sid]
    path = BASE / src["local_file"]
    assert SHA(path) == src["sha256"]
    docs[sid] = fitz.open(path)


def lines(sid, page):
    """Keep native, zero-based block/line indices from PyMuPDF, including blanks."""
    out = []
    for bi, block in enumerate(docs[sid][page - 1].get_text("dict")["blocks"]):
        for li, line in enumerate(block.get("lines", [])):
            out.append({"block_index_0based": bi, "line_index_0based": li,
                        "bbox_pdf_points": [round(x, 4) for x in line["bbox"]],
                        "text": "".join(span["text"] for span in line["spans"]).strip()})
    return out


def selected(sid, page, *, exact=None, contains=None, block=None):
    found = [l for l in lines(sid, page)
             if (exact is None or l["text"] == exact)
             and (contains is None or contains in l["text"])
             and (block is None or l["block_index_0based"] == block)]
    assert found, (sid, page, exact, contains, block)
    return found


def source(sid, page, section, row, column, locators):
    src = manifest[sid]
    return {"source_id": sid, "title": src["title"], "url": src["url"],
            "local_file": src["local_file"], "pdf_sha256": src["sha256"],
            "pdf_page_1based": page, "printed_page": str(page - 2),
            "section": section, "row_label": row, "column_label": column,
            "text_locators": locators,
            "quote": "\n".join(l["text"] for l in locators if l["text"])}


def period(year, instant=False):
    p = {"kind": "instant" if instant else "duration", "fiscal_year": year, "end": f"{year}-09-30"}
    if not instant:
        p["start"] = f"{year-1}-10-01"
    return p


facts = []
disclosures = []
scope_descriptions = {
    "digital_industries": "Digital Industries 持续经营分部；集团内部交易尚未消除。",
    "smart_infrastructure": "Smart Infrastructure 持续经营分部；集团内部交易尚未消除。",
    "mobility": "Mobility 持续经营分部；集团内部交易尚未消除。",
    "healthineers": "Siemens Healthineers 完整合并分部；尚未按 Siemens 母公司持股比例分配。",
    "industrial_business": "报告 Industrial Business 合计，包含四个工业分部及 Healthineers 的全部合并业务。",
    "sfs": "Siemens Financial Services 分部披露范围；分配权益按业务风险确定。",
    "reconciliation": "分部合计到合并财务报表的中央及消除调节项目。",
    "consolidated_continuing": "报告 Siemens (continuing operations) 行；Assets 为与合并总资产衔接的金额。",
    "capital_management": "报告集团资本管理及评级指标调节范围。",
}


def add(scope, metric, year, value, raw, src, *, instant=False, unit="EUR million", note="", links=None):
    fid = f"{scope}.{metric}.FY{year}"
    original_links = []
    if fid in old_facts:
        ov = old_facts[fid]
        assert ov["value"] == value and ov["reported_unit"] == unit, (fid, ov["value"], value)
        original_links.append({"fact_id": fid, "relation": "same_reported_value_rechecked"})
    original_links += links or []
    facts.append({"fact_id": fid, "metric": metric, "scope": scope,
                  "business_scope_description": scope_descriptions[scope],
                  "period": period(year, instant), "value": value,
                  "reported_value": raw, "reported_unit": unit,
                  "normalized_value": value, "normalized_unit": unit,
                  "value_millions_eur": value if unit == "EUR million" else None,
                  "reporting_rounding_increment": 1 if unit == "EUR million" else 0.1,
                  "provenance": "reported", "source": src,
                  "available_information_set": "annual_2025_12_03",
                  "original_fact_links": original_links, "interpretation_note": note})
    return facts[-1]


CFS = "siemens_2025_cfs"
MGT = "siemens_2025_management"
# Note 29: expected cells transcribed from the rendered PDF, in report order.
# Columns: external revenue, intersegment revenue, total revenue, Profit, Assets,
# FCF, cash additions to intangibles/PPE, amortization/depreciation/impairments.
rows = [
    ("digital_industries", "Digital Industries", 15, [17468,18154,320,383,17788,18536,2643,3498,22885,10476,3482,3158,274,265,604,496]),
    ("smart_infrastructure", "Smart Infrastructure", 16, [22653,21005,336,363,22989,21368,4506,3707,6709,6650,4070,3588,341,351,409,396]),
    ("mobility", "Mobility", 17, [12442,11406,2,15,12444,11420,1099,1013,2165,2018,1027,1159,222,190,270,256]),
    ("healthineers", "Siemens Healthineers", 18, [23360,22314,14,48,23375,22362,3519,3172,32465,33457,3315,2994,818,692,1296,1223]),
    ("industrial_business", "Industrial Business", 19, [75923,72879,672,808,76596,73687,11766,11390,64224,52601,11894,10899,1655,1497,2579,2371]),
    ("sfs", "Siemens Financial Services", 20, [348,390,22,23,370,414,622,637,33110,32841,747,785,13,29,140,158]),
    ("reconciliation", "Reconciliation to Consolidated Financial Statements", 21, [2642,2660,-694,-832,1948,1829,-1558,-800,68868,62369,-1638,-1958,776,561,670,628]),
    ("consolidated_continuing", "Siemens (continuing operations)", 22, [78914,75930,None,None,78914,75930,10830,11227,166202,147812,11004,9726,2445,2088,3389,3158]),
]
metrics = ["external_revenue", "intersegment_revenue", "total_revenue", "segment_profit",
           "segment_assets_net_capital_employed", "segment_free_cash_flow", "cash_capex_positive",
           "depreciation_amortization_impairment"]
headings = ["External revenue", "Intersegment revenue", "Total revenue", "Profit", "Assets",
            "Free cash flow", "Additions to intangible assets and property, plant & equipment",
            "Amortization, depreciation & impairments"]
for scope, label, bi, values in rows:
    native = selected(CFS, 42, block=bi)
    # Numeric cells begin to the right of the row-label column; skip Orders.
    cells = sorted([l for l in native if l["text"] and l["bbox_pdf_points"][0] > 190],
                   key=lambda l: l["bbox_pdf_points"][0])[2:]
    assert len(cells) == 16, (label, len(cells))
    labels = [l for l in native if l["text"] and l["bbox_pdf_points"][0] < 190]
    unit_loc = selected(CFS, 42, exact="(in millions of €)")
    for i, val in enumerate(values):
        if val is None:
            assert cells[i]["text"] == "−"
            continue  # An eliminated intersegment dash is not a reported numeric zero.
        raw = f"({abs(val):,})" if val < 0 else f"{val:,}"
        assert cells[i]["text"] == raw, (label, i, cells[i], raw)
        mi, yi = divmod(i, 2)
        year = [2025, 2024][yi]
        header = [l for l in selected(CFS, 42, exact=str(year), block=14)
                  if abs(l["bbox_pdf_points"][2] - cells[i]["bbox_pdf_points"][2]) < .1]
        assert len(header) == 1, (label, i, "year column")
        metric = metrics[mi]
        note = "持续经营分部口径。报告按百万欧元取整，分项求和可能与合计相差 1。"
        if mi == 3:
            if scope == "sfs":
                metric = "segment_profit_including_interest"
                note += "SFS Profit 包含融资利息收入和费用，未扣除所得税。"
            elif scope == "consolidated_continuing":
                metric = "income_before_income_taxes"
                note += "集团该列为持续经营税前利润。"
            else:
                note += "工业 Profit 排除利息、部分养老金成本、所得税及收购无形资产摊销；中央调节项含多类项目。"
        if mi == 4:
            if scope == "sfs": metric = "segment_total_assets"
            elif scope == "consolidated_continuing": metric = "total_assets"
            elif scope == "reconciliation": metric = "segment_assets_reconciliation"
            note += "工业分部为净投入资本，SFS 为总资产；该列不能不经调整直接相减。"
        if mi == 5:
            if scope == "consolidated_continuing": metric = "management_defined_free_cash_flow"
            note += "分部 FCF 的所得税与融资利息范围见口径披露，不能自动作为税后估值现金流。"
        if mi == 6: note += "本表列正数新增额；集团现金流量表对应付款行使用负号。"
        if mi == 7: note += "包含净减值及减值转回，不能自动视作持续折旧。"
        src = source(CFS, 42, "Note 29 Segment information", label,
                     f"{headings[mi]} / {'Sep 30' if mi == 4 else 'Fiscal year'} {year}",
                     labels + [cells[i]] + header + unit_loc)
        # Preserve the whole selected row as contextual original text without duplicating it per cell.
        src["row_context_id"] = scope
        add(scope, metric, year, val, raw, src, instant=mi == 4, note=note)


def pair_table(sid, page, row, scope, metric, values, *, section, instant=False, unit="EUR million", note="", y_min=0):
    labels = [l for l in selected(sid, page, exact=row) if l["bbox_pdf_points"][1] >= y_min]
    assert len(labels) == 1, (row, labels)
    bi = labels[0]["block_index_0based"]
    numeric = sorted([l for l in selected(sid, page, block=bi)
                      if l["bbox_pdf_points"][0] > labels[0]["bbox_pdf_points"][2] and l["text"]
                      and abs(l["bbox_pdf_points"][1]-labels[0]["bbox_pdf_points"][1]) < 1],
                     key=lambda l: l["bbox_pdf_points"][0])
    assert len(numeric) == 2, (row, numeric)
    added=[]
    for yi,(val,cell) in enumerate(zip(values,numeric)):
        year=[2025,2024][yi]
        raw = f"{val:.1f}%" if unit=="percent" else (f"({abs(val):,})" if val<0 else f"{val:,}")
        assert cell["text"] == raw, (row, raw, cell)
        heads=[l for l in selected(sid,page,exact=str(year))
               if l["bbox_pdf_points"][1]<cell["bbox_pdf_points"][1]
               and abs(l["bbox_pdf_points"][2]-cell["bbox_pdf_points"][2])<.1]
        assert heads,(row,year,"header")
        head=max(heads,key=lambda l:l["bbox_pdf_points"][1])
        unit_lines=[l for l in selected(sid,page,exact="(in millions of €)")
                    if l["bbox_pdf_points"][1]<cell["bbox_pdf_points"][1]]
        ul=max(unit_lines,key=lambda l:l["bbox_pdf_points"][1])
        src=source(sid,page,section,row,f"{'Sep 30' if instant else 'Fiscal year'} {year}",labels+[cell,head,ul])
        added.append(add(scope,metric,year,val,raw,src,instant=instant,unit=unit,note=note))
    return added


pair_table(CFS,29,"Allocated equity","sfs","allocated_equity",[3179,3110],section="Note 20 / SFS capital table",instant=True,
           note="根据相关业务风险分配的权益，与账面权益不同；报告未将其称为法定监管资本。")
debt=pair_table(CFS,29,"SFS debt","sfs","debt",[28898,28699],section="Note 20 / SFS capital table",instant=True,
                note="此处为债务余额正数；工业净债务调节表将相同余额以扣减负数展示。")
for f in debt:
    fid=f"capital_management.allocated_sfs_debt_deduction.FY{f['period']['fiscal_year']}"
    assert old_facts[fid]["value"] == -f["value"]
    f["original_fact_links"].append({"fact_id":fid,"relation":"opposite_sign_same_debt_amount"})
for row,metric,vals in [
    ("Less: Fair value of foreign currency and interest hedges relating to short- and long-term debt1","fair_value_hedges_deduction",[-474,-806]),
    ("Plus: Credit guarantees","credit_guarantees_addition",[305,313])]:
    pair_table(CFS,29,row,"capital_management",metric,vals,section="Note 20 / Industrial net debt bridge",instant=True,
               note="资本管理与评级口径中的调节项，未指定 DCF 的资产、债务业务分配。")

for row,metric,vals in [
    ("Innovation","innovation_profit",[-685,-134]),
    ("Governance","governance_profit",[-212,-308]),
    ("Amortization of intangible assets acquired in business combinations","acquired_intangibles_amortization_profit",[-819,-747]),
    ("Financing, eliminations and other items","financing_eliminations_other_profit",[158,389])]:
    pair_table(CFS,44,row,"reconciliation",metric,vals,section="Note 29 / Profit reconciliation",y_min=600,
               note="FY2024 比较数字按 FY2025 调整后的分类呈列；该行不等于税后现金流。")

# Four monetary figures in one narrative paragraph, plus FCF as corroboration.
cash_lines=selected(MGT,14,block=16)
for metric,values,tokens in [
    ("management_net_cash_operations_plus_investing",[-696,-22],["(696)","(22)"]),
    ("remaining_investing_cash_flows",[-1443,-806],["(1,443)","(806)"])]:
    for year,val,tok in zip([2025,2024],values,tokens):
        assert any(tok in l["text"] for l in cash_lines)
        add("sfs",metric,year,val,tok,source(MGT,14,"§3.6 Siemens Financial Services",metric,f"Fiscal year {year}",cash_lines),
            note="这里的 Net cash from operations 定义为经营活动与投资活动现金流之和。其他投资现金流包括融资应收款变化；不是标准现金流量表 CFO 行。")
for f in facts:
    if f["scope"]=="sfs" and f["metric"]=="segment_free_cash_flow":
        f["corroborating_sources"]=[source(MGT,14,"§3.6 Siemens Financial Services","Free cash flow",str(f["period"]["fiscal_year"]),cash_lines)]
for row,metric,vals,unit in [
    ("therein: equity business","ebt_equity_business",[241,243],"EUR million"),
    ("therein: severance","ebt_severance",[-14,-3],"EUR million"),
    ("ROE (after taxes)","reported_roe_after_taxes",[17.0,17.6],"percent")]:
    pair_table(MGT,14,row,"sfs",metric,vals,section="§3.6 Siemens Financial Services",unit=unit,
               note="税后 ROE 使用平均分配权益；仅凭年末权益与已舍入 ROE 不能精确反推税后利润。" if unit=="percent" else "已披露 EBT 的其中项目。")


def narrative(sid,page,block,scope,metric,year,value,token,section,note):
    ls=selected(sid,page,block=block)
    assert any(token in l["text"] for l in ls)
    return add(scope,metric,year,value,token,source(sid,page,section,metric,f"Fiscal year {year}",ls),note=note)


for metric,vals,tokens in [
    ("india_equity_disposal_cash_consideration",[244,162],["244","162"]),
    ("india_equity_disposal_gain_before_tax",[201,131],["201","131"])]:
    for yr,v,tok in zip([2025,2024],vals,tokens):
        narrative(CFS,15,31,"sfs",metric,yr,v,tok,"Note 4 Interests in other entities / equity-method investments",
                  "FY2025 出售 10% 权益，FY2024 出售 7% 权益；处置收益列入权益法投资收益及 SFS Profit。")
for metric,val in [("china_wiring_disposal_consideration",368),("china_wiring_disposal_gain_before_tax",349)]:
    f=narrative(CFS,15,18,"smart_infrastructure",metric,2025,val,str(val),"Note 3 / Divestments and changes in ownership interests",
                "对价主要现金收取；收益列入 Other operating income。管理层报告 §3.3 明确该项处置收益影响 SI Profit。")
    support=[l for l in lines(MGT,11) if "Profit and profitability in fiscal 2025 benefited" in l["text"]]
    assert len(support)==1
    f["corroborating_sources"]=[source(MGT,11,"§3.3 Smart Infrastructure","Profit discussion","Fiscal year 2025",support)]


def disclosure(did,sid,page,section,contains,meaning,scope):
    hit=selected(sid,page,contains=contains)
    assert len(hit)==1,(did,hit)
    ls=selected(sid,page,block=hit[0]["block_index_0based"])
    disclosures.append({"disclosure_id":did,"scope":scope,"periods":[2025,2024],"meaning_zh":meaning,
                        "source":source(sid,page,section,did,"",ls),
                        "available_information_set":"annual_2025_12_03"})


for args in [
    ("sfs_allocated_equity_definition",CFS,29,"Note 20","Equity allocated to SFS differs","SFS 分配权益主要按业务风险确定，与账面权益不同。","sfs"),
    ("segment_reporting_scope",CFS,43,"Note 29 / Measurement","Accounting policies for Segment information","分部披露限于持续经营；内部租赁处理与集团报表存在明示差异，Healthineers 承租情形例外。","segments"),
    ("industrial_profit_definition",CFS,43,"Note 29 / Profit","profitability measure of the segments except for SFS","工业 Profit 排除利息、部分养老金成本、所得税及收购无形资产摊销。","industrial_segments"),
    ("profit_pension_treatment",CFS,43,"Note 29 / Profit","Decisions on essential pension items","分部利润主要计入养老金服务成本，其他经常养老金成本集中调节。","industrial_segments"),
    ("profit_amortization_and_tax_exclusions",CFS,43,"Note 29 / Profit","Amortization expenses of intangible assets acquired","购买价分摊摊销和所得税不进入分部 Profit，部分中央事项亦排除。","industrial_segments"),
    ("sfs_interest_in_profit",CFS,44,"Note 29 / Profit of SFS","In contrast to performance measurement principles","SFS 利润含利息收入及费用。","sfs"),
    ("segment_asset_definitions",CFS,44,"Note 29 / Asset measurement","Management determined Assets (Net capital employed)","工业 Assets 为净投入资本，SFS 为总资产；Mobility 还可能含项目内部融资。","segments"),
    ("segment_free_cash_flow_definition",CFS,44,"Note 29 / Free cash flow definition","Free cash flow of the segments constitutes","分部 FCF 为经营现金流减现金资本开支；工业通常排除融资利息，SFS 包含相关利息；两者均排除所得税，Mobility 存在项目内部融资例外。","segments"),
    ("capex_cash_statement_correspondence",CFS,44,"Note 29 / Additions","Equals the respective line item","资本开支列对应集团现金流量表行。","segments"),
    ("da_impairment_definition",CFS,44,"Note 29 / Amortization","Amortization, depreciation and impairments include","折旧摊销及减值列包含净减值与减值转回。","segments"),
    ("central_profit_components",CFS,43,"Note 29 / Reconciliation","Financing, eliminations and other items – of Profit","Financing/eliminations/other 包含地产、服务、养老金、处置残留、合并抵销和中央融资等项目。","reconciliation"),
    ("central_categories_restated",MGT,14,"§3.7 Reconciliation","Beginning with fiscal 2025, line items","FY2025 调整了中央项目分类，FY2024 比较数字已作可比调整。","reconciliation"),
    ("sfs_roe_denominator",MGT,6,"§2.2 Profitability and capital efficiency","In line with common practice in the financial services business","SFS 税后 ROE 等于税后利润除以平均分配权益。","sfs"),
    ("sfs_financing_receivables_attribution",MGT,20,"§6.2 Liquidity","Cash outflows from change in receivables from financing activities of SFS","融资应收款现金流主要与 SFS 债务业务有关；集团相应 −1496 行已有原事实记录。","sfs"),
]:
    disclosure(*args)

row_contexts={scope:{"row_label":label,"source_id":CFS,"pdf_page_1based":42,
                    "text_locators":selected(CFS,42,block=bi)} for scope,label,bi,_ in rows}

# Re-check every stored locator through the PDF object, and preserve old bytes.
def verify_source(src):
    byindex={(l["block_index_0based"],l["line_index_0based"]):l for l in lines(src["source_id"],src["pdf_page_1based"])}
    assert src["pdf_sha256"]==manifest[src["source_id"]]["sha256"]
    for l in src["text_locators"]:
        assert byindex[(l["block_index_0based"],l["line_index_0based"])]==l


for f in facts:
    if f["scope"] == "consolidated_continuing":
        aliases = {"external_revenue": ("consolidated_continuing.revenue",1),
                   "total_revenue": ("consolidated_continuing.revenue",1),
                   "total_assets": ("consolidated_balance_sheet.total_assets",1),
                   "cash_capex_positive": ("consolidated_continuing.cash_capex",-1)}
        if f["metric"] in aliases:
            original_prefix,sign=aliases[f["metric"]]
            original_id=f"{original_prefix}.FY{f['period']['fiscal_year']}"
            assert old_facts[original_id]["value"]*sign==f["value"]
            f["original_fact_links"].append({"fact_id":original_id,"relation":"same_amount_different_table_label" if sign==1 else "opposite_sign_cash_payment_amount"})
    verify_source(f["source"])
    for s in f.get("corroborating_sources",[]): verify_source(s)
for d in disclosures: verify_source(d["source"])
assert len({f["fact_id"] for f in facts})==len(facts)
assert SHA(BASE/"facts.json")==OLD_SHA

payload={"schema_version":"siemens_supplemental_facts_v1", "entity":"Siemens AG",
         "created_utc":datetime.now(timezone.utc).isoformat(),
         "purpose":"原始资料补充事实核查；未生成预测条件、标准估值或评分答案。",
         "unit_convention":{"all_monetary_normalized_values":"EUR million",
                            "original_facts_json_normalized_values":"EUR",
                            "warning":"旧 facts.json 的 normalized_value 金额为欧元，本文件金额为百万欧元；读取时必须检查 normalized_unit。",
                            "ratio":"reported_roe_after_taxes 使用百分数 17.0，比例值为 0.17。"},
         "original_facts_sha256":OLD_SHA,
         "source_manifest_sha256":SHA(BASE/"source_manifest.json"),
         "source_documents":[{k:manifest[sid][k] for k in ["source_id","title","url","local_file","sha256","publication_evidence","redistribution"]} for sid in docs],
         "locator_convention":"PDF 页从 1 起；印刷页=PDF页−2；block/line 为 PyMuPDF get_text('dict') 的原生索引（从0起，包含空白行）；bbox 单位为 PDF points，原点位于左上。",
         "facts":facts,"disclosures":disclosures,"segment_row_contexts":row_contexts,
         "rounding_observations":[
             {"relation":"SFS 2024 FCF + remaining investing cash flows","reported_total":-22,"computed_from_rounded_components":785-806,"difference":-1,"unit":"EUR million","treatment":"保留原披露；不调整任何事实以强制相等。"},
             {"relation":"Industrial Business 2025 Profit vs four segment profits","reported_total":11766,"computed_from_rounded_components":2643+4506+1099+3519,"difference":-1,"unit":"EUR million","treatment":"保留原披露舍入差额。"}],
         "review_scope":"AI 原页文字与图像核查；自动校验针对已选取的披露，不代表独立专业财务审计。"}
(BASE/"supplemental_facts.json").write_text(json.dumps(payload,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
verification={"created_utc":datetime.now(timezone.utc).isoformat(),"status":"passed",
              "script_sha256":SHA(__file__),"pymupdf_version":fitz.VersionBind,
              "supplemental_facts_sha256":SHA(BASE/"supplemental_facts.json"),
              "original_facts_sha256_before":OLD_SHA,"original_facts_sha256_after":SHA(BASE/"facts.json"),
              "original_facts_unchanged":True,"fact_count":len(facts),"disclosure_count":len(disclosures),
              "same_fact_rechecks_count":sum(any(x["relation"]=="same_reported_value_rechecked" for x in f["original_fact_links"]) for f in facts),
              "new_fact_ids_count":sum(f["fact_id"] not in old_facts for f in facts),
              "any_original_fact_link_count":sum(bool(f["original_fact_links"]) for f in facts),
              "checks":["Original PDF SHA-256 matches retained manifest","Selected numeric table cell matches expected transcription","Year header physically aligns with numeric column","Every stored PDF text locator reproduces exactly","Original fact duplicate values agree in report units","All monetary normalized values use EUR million","Original facts.json byte hash unchanged","No duplicate supplemental fact IDs"],
              "source_documents":[{"source_id":sid,"sha256":manifest[sid]["sha256"]} for sid in docs],
              "limitations":["Automatic reproduction checks the selected evidence, not completeness of every statement in the report.","AI visual review is recorded separately and cannot be repeated by this numeric script."]}
(BASE/"supplemental_verification.json").write_text(json.dumps(verification,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
print(json.dumps({k:verification[k] for k in ["status","fact_count","disclosure_count","same_fact_rechecks_count","new_fact_ids_count","original_facts_unchanged"]},ensure_ascii=False))
