# 独立税组下的Healthineers股份分配

使用 Siemens FY2025 披露作为历史起点，为客户条件下的全部业务组合估值。范围包括四项工业业务、SFS、明确预算的其余经营活动，以及所列集团资产、融资与其他股东请求权。请给出母公司普通股及每股价值。同时计算所述同日股份分配后母公司价值、分配给原股东的资产价值及原股东合计价值。

估值日期：2025-12-04。资料公开截止日期：2025-12-04。

## 原始资料与客户输入

原始文件位于 `/app/sources/`。`required_inputs.csv`列出需要读取的原始事实、期间、单位和定位；事实金额须从随附原件取得。`client_inputs.csv`中的金额、比率和预算为客户给定条件，不代表公司披露、管理层预测或已发生交易。只使用本题允许的资料及条件，保留原披露精度，计算过程不提前舍入。

|资料标识|文件|原始文件名称|公开日期|
|---|---|---|---|
|siemens_2025_cfs|sources/siemens_2025_cfs.pdf|Siemens Consolidated Financial Statements FY2025|2025-12-03|
|siemens_2025_management|sources/siemens_2025_management.pdf|Siemens Combined Management Report FY2025|2025-12-03|

原始资料的URL和文件摘要见`source_manifest.csv`。日期与业务范围是固定条件；所有数值输入的位置均须在工作簿中登记。

## 资料、金额与条件范围

required_inputs.csv 指定需要取得的原始事实、期间、单位和原件定位；client_inputs.csv 给出全部客户数值条件。事实输入保留报告的符号与披露精度，同期间同口径同时提供叙述约数和较细表格时采用较细表格。金额统一为本任务币种的百万单位，股数使用股，所有比例使用小数。计算过程中不提前取整。原件提供历史事实；客户预测、资本分配、税务规则、资产估值及交易场景均为本委托条件。未列出的其他经营活动、资产、债权、稀释权利和交易，在本委托的估值范围中没有额外金额。现有资料没有提供的资产或债权市场估值，采用条款明确指定的账面金额或客户条件金额。不据此推断公司现实中的公允价值。每个可编辑原始输入应驱动其所有用途。

## 预测终点与估值范围

所有业务持续经营，预测期末继续按各自稳定期条件经营，无清算或额外资本返还。每项终值使用下一完整标准年度现金，并按长期增长率永久增长；长期增长率须低于相应折现率。终值在最后显式年度期末计量，再使用该期累计折现因子折回估值日。现金流覆盖范围内的融资义务、其他股东权益和非经营资产按各业务条款分配；同一经济项目只计入一次。各业务的全部普通股价值先计入该业务专属调整，再乘以母公司持股比例；母公司统一调整只在母公司合计价值中计入。各年度经营金额按所述年度或剩余期间规则处理；折现日数另按实际日期差除以365计算，保留闰年。最终以母公司全部普通股价值除以给定已发行股数减库存股。母公司股数在预测和分配中保持不变，单位为股。

## 输入变化的有效范围

交付后的条件变化沿用本委托日期、业务范围、税组成员和经济政策。固定结构条件不作为独立变化参数。检查可以同时改变多个可编辑原始输入，所有变化均须满足以下经济条件。本次检查域要求业务及母公司最终普通股权益价值不为负；预测期经营亏损、负现金流和股东注资可以出现。税率、债务权重和持股份额处于其合法比例范围，分配比例不超过原持股；所需金融资本和净股数为正。收入、比例分摊规模与其他资本条件满足各自公开定义，折现率高于对应长期增长率，时间结构保持不变。变化后的同一个原始字段应更新其全部用途，末年与稳定期共用的同一条件继续共用。该范围限定正常数值结果的检查，不增加清算、违约或有限责任期权估值条件。

## 同日股份分配

client.distribution.fraction 表示分配的目标业务股份占该业务全部普通股的比例，不能超过母公司原持股比例。分配对象为估值日母公司原普通股股东，按其持股比例取得股份。交易于估值日完成。分配后目标业务的全部普通股权益价值不变，母公司仅保留扣除已分配部分后的持股。client.distribution.fee 为母公司同日支付的一次性税费与交易费用，不降低目标业务全部权益价值或已分配股份数量。除该费用外，各业务经营现金、经营资本、估值折现率、融资债权归属、其他请求权、非经营资产和母公司股数均保持不变。无控制权溢价、流动性折价或融资重定价。原股东合计价值包括分配后母公司权益及直接取得股份的价值。

## 欧元业务范围与起始余额

估值日和信息截止日为2025-12-04。FY2025资料覆盖持续经营业务；已出售并列为终止经营的Innomotics不进入本委托经营预测。四项工业业务使用FY2025外部收入和分部Profit。集团内部收入不另行追加。其余经营活动使用独立客户预算，覆盖中央经营单位及内部交易消除后的现金范围，排除四工业分部、SFS、Innovation和Governance。这笔预算不声称来自集团收入减分部收入，也没有预先给定经营价值。FY2025期末现金、债务、资本和其他权利义务按本条件沿用至估值日；实际公告持股比例按指定日期采用。全部金额为百万欧元，无汇率换算。

## 工业利润口径与期间

SI正常化基期Profit剔除中国配线业务税前处置收益，其余三业务采用原披露Profit；其他利润项目保留。收益金额见CFS PDF第15页，进入SI Profit的归属由Management PDF第11页确认。正常化利润除以相应外部收入得到基期利润率。预测利润扣除普通折旧和使用权资产折旧，未扣融资利息、所得税或购买价分摊摊销。全部现金经营成本已进入给定利润率。FY2026首段从估值日开始到2026-09-30，期间系数为实际日数/365；以后FY2027至FY2031各期系数为1，现金日均为9月30日。起始年度化经营规模是FY2025全年收入和正常化利润。各期末年度化收入按上期规模及当期增长率乘期间系数的增长额滚动。利润、合格折旧、资本投入及中央费用均按当期期末年度化规模计算，再乘期间系数。估值日营运资本按起始年度化收入乘比例确定；期末按更新规模和比例确定，期间资金需求为余额差，不再乘期间系数。

## 工业资本投入、现金税与中央费用

合格折旧摊销是已经从预测利润扣除的普通折旧和摊销，包括使用权资产折旧，不含购买价分摊摊销或额外减值。经济资本投入涵盖维持和增长性固定资产、无形资产及新取得租赁使用权资产，包含非现金租赁新增，无额外并购付款。租赁按融资处理，预测经营利润包含使用权折旧而不含租赁利息，既有租赁负债包含在集团债务中。除已列融资债权、经营营运资本和明确估值调整外，没有另需计价的估值日起始资本货款净债权。未来经济投入没有额外资本货款付款时差或供应商融资变化；新增租赁继续按上述融资政策处理，不假定全部当期现金付款。经营营运资本排除现金、融资债务、SFS融资应收款和税款余额。中央年度现金成本为披露Innovation与Governance两项负利润金额的相反数之和，按给定增长率和同一期间规则滚动。中央成本无额外折旧、投资或营运资本。每个税组把其成员预测利润加总并扣归属中央现金费用，正税基按本组税率计现金税；非正税基无退税、无亏损结转、无跨组抵销。购买价分摊摊销不另产生税盾，其余税务调整已包含在给定现金税率中。

## 工业稳定期

最后显式期为FY2031。FY2032是下一完整标准年度，每个税组的全部业务收入和中央费用均按该组稳定增长率增长。业务利润率保持FY2031水平，折旧、资本投入、营运资本比例和现金税规则保持不变。下一年度营运资本需求是FY2032目标余额减FY2031期末余额；以后现金按相同稳定增长率持续增长。核心工业采用client.core.wacc，Healthineers采用client.h.wacc，均为固定有效年WACC，实际日期折现。

## SFS经营资本与股权现金

SFS基期正常化税前利润为FY2025 Profit减印度权益投资处置税前收益，出处为CFS Note 4 PDF第15页。正利润按给定SFS现金税率扣税，否则没有退税；税后利润除以披露FY2025期末allocated equity，作为条件模型的基期收益率。allocated equity作为估值日起始所需权益，不将其解释为披露法定资本或账面权益，也不采用报告中平均权益口径ROE。各期税后收益率为该基期收益率加对应增量，增量相对基期且不逐年累加。期初资本为前期期末资本；当期利润按期初资本、当期税后收益率和期间系数确定。所需权益增加按期初资本、当期资本增长率和期间系数确定，期末投入，下期使用更新资本。利润扣除所需资本增加后的余额可分配给股东；负余额为该期股东注资，已纳入本股权现金流。融资成本、信用损失及税款均已包含在税后收益率；没有额外闲置资本、其他权益变动、分配或汇出限制。SFS的资产扩张与债务融资由所需资本和收益率条件覆盖，SFS债务不再作为工业债务扣减其价值。稳定期第一年利润按FY2031期末资本乘FY2031收益率，所需权益增加按同一期末资本乘稳定增长率；没有资本清算返还。以后收益率不变，资本和利润按稳定增长率增长。现金使用股权成本折现。

## 其余经营活动现金预算

客户给出FY2025完整年度收入预算与FY2026至FY2031全年增长率。收入按完整年度增长，现金盈利、税务折旧、经济净投入、期末营运资本按各自收入比例确定。现金利润已经扣除全部日常经营现金成本、租赁现金付款和未来员工现金报酬，但未包含单列营运资本时差、税款或经济资本投入。现金税以现金利润减税务折旧后的正数为税基，无退税、结转或与工业及SFS税款抵销。经济净投入包括全部维持及增长需要，已扣处置回收，不减账面或税务折旧；无额外并购或非经营投资。基期营运资本为FY2025客户收入预算乘给定比例。FY2026现金盈利、现金税和经济投入按估值日后剩余日数/365计入，估值日起始营运资本按基期年末至FY2026年末直线插值。首段营运资本扣除仅为估值日至期末差额；之后按完整年度相邻期末差额。其余业务采用独立预算WACC，现金日与工业组一致。稳定期收入增长和各项现金比例采用专门稳定期条件，营运资本比例直接延续FY2031同一输入。其余经营活动全部由母公司享有；相关既有融资债权和外部股东请求权已在下述核心范围统一调整，不再次扣减。

## 集团债权、现金与价值归属

集团融资债权采用资产负债表短期债务及长期债务之和，包含既有租赁负债，按客户条件代表含相关债务对冲后的结算价值。SFS债务全部归属于SFS融资体系；Healthineers债务为客户给定h_debt；剩余集团融资债权覆盖核心工业和其余经营活动。核心税组和其余经营活动均由母公司100%享有且不作为本项股份分配对象，剩余融资债权在母公司合计处统一调整，无需按税组分配。集团现金中sfs_cash全部为SFS经营现金，已包含于SFS资本和收益条件；h_cash为Healthineers超额现金，剩余现金为核心及其余经营范围可提取现金。Healthineers全部经营价值包含其合并子公司，扣除给定h_subsidiary_nci后再适用母公司对H的持股比例。core_nci是核心及其余经营范围的外部股东权益条件价值。两项均排除H普通股中非母公司持有部分，不能用集团NCI账面额再次扣除。养老金准备按披露金额作为核心范围净请求权，养老金盈余资产无另行可提取价值；既有请求权未来支付不再进入预测，正常服务成本已计入利润。信用担保按披露调节加项作为核心范围请求权，未来预测不重复计入同一赔付。Siemens Energy账面投资和流动可交易计息债务工具均按披露金额作为非经营资产价值；工具调节扣项的原始负号须还原为资产金额。其他非经营权益净值由客户给定，排除现金、Energy、上述工具和已预测经营资产。非经营资产未来收益未进入经营现金。母公司股数为FY2025期末已发行股数减库存股，作为估值日净股数，无新增奖励或可转债稀释。

## 独立税组与工业压力预算

Digital Industries各期利润率直接采用client.di.margin中的绝对预算，其首段和第二年允许经营亏损；该序列不再加基期利润率。SI、Mobility及Healthineers利润率仍为各自正常化基期利润率加给定绝对百分点增量，增量不逐年累加。DI单独构成di_core税组，SI与Mobility共同构成other_core税组，Healthineers独立。中央年度成本总额按三项核心业务FY2025原始外部收入比例分配：DI取得其收入份额，SI与Mobility组取得两项收入合计份额。全部中央费用恰好分配一次；两组各自按同一增长序列滚动。DI亏损不能抵销其他税组当期利润。这是客户指定的经营预算和税务边界，无额外重组交易、集团融资转移或隐含税收补偿。

## 本项分配对象

本委托分配对象为Healthineers。Healthineers原持股采用指定公告比例，SFS原持股采用客户条件；只减少本次目标业务的母公司持股。

## 工作簿与输入位置

从空白工作簿开始，创建 `/app/output.xlsx`。自行组织输入、预测、现金流、折现和权益计算；估值计算使用可重算的工作簿公式。除下列汇总结果位置外，内部工作表名称、辅助表与公式安排均可自定。允许满足相同经济条件的等价计算。

每个`required_inputs.csv`和`client_inputs.csv`中的字段对应一个原始数值输入单元格。不同原始输入不能共用单元格；同一原始输入用于多个计算时应保持共同依赖。正常化利润、分配债务、净股数等由原始输入得出的金额应由公式计算。

另存 `/app/bindings.json`，结构为 `{"version":2,"inputs":{"字段标识":{"sheet":"工作表名称","cell":"A1"}}}`。逐项填写全部输入字段，使用实际单元格地址；JSON不包含输出映射。

工作簿应能在随附LibreOffice计算环境中打开并重算，不使用宏、外部工作簿依赖、外部数据连接及循环计算。最终结果必须是有限数值。输入变化检查会在副本中修改已登记的原始数值，并重新计算；具体取值可以不同，但仍遵守本题公开经济条件及有效取值范围。

`bindings.json`大小上限为2 MiB，XLSX文件大小上限为128 MiB，其ZIP内容展开后的总大小上限为512 MiB。普通来源URL超链接可以保留；验证时不会更新外部数据。

## 汇总结果位置

在自行创建的`Results`工作表中按下表填写结果。建议将经济名称放在对应行的C列，数值放在指定D列，单位放在E列。完整同表另存于`required_outputs.csv`。

|字段标识|结果含义|工作表|单元格|单位|
|---|---|---|---|---|
|parent.equity_value|归属于母公司普通股股东的权益价值|Results|D8|EUR millions|
|parent.value_per_share|母公司每股价值|Results|D9|EUR per share|
|distribution.retained_parent_ownership|分配后母公司保留的业务持股比例|Results|D10|decimal fraction|
|distribution.equity_value|向原股东分配的业务权益价值|Results|D11|EUR millions|
|distribution.parent_equity_value_after|分配及费用支付后的母公司权益价值|Results|D12|EUR millions|
|distribution.parent_value_per_share_after|分配及费用支付后的母公司每股价值|Results|D13|EUR per share|
|distribution.value_per_original_share|每股原母公司股票取得的分配价值|Results|D14|EUR per share|
|distribution.combined_value_per_original_share|每股原母公司股票的合计持有价值|Results|D15|EUR per share|
|business.di_core.enterprise_value|Digital Industries独立税组：经营资产价值|Results|D16|EUR millions|
|business.di_core.equity_value|Digital Industries独立税组：计入本业务专属调整后、母公司统一调整前的全部普通股权益价值|Results|D17|EUR millions|
|business.di_core.parent_owned_value|Digital Industries独立税组：母公司统一调整前、按持股比例归属于母公司的权益价值|Results|D18|EUR millions|
|business.di_core.forecast_present_value|Digital Industries独立税组：明确预测期现金流现值|Results|D19|EUR millions|
|business.di_core.terminal.cash_flow|Digital Industries独立税组：稳定期第一年自由现金流|Results|D20|EUR millions|
|business.di_core.terminal.value|Digital Industries独立税组：最后明确预测期末的终值|Results|D21|EUR millions|
|business.di_core.terminal.present_value|Digital Industries独立税组：终值在估值日的现值|Results|D22|EUR millions|
|business.di_core.forecast.FY2026.cash_flow|Digital Industries独立税组：2026-09-30 企业自由现金流|Results|D23|EUR millions|
|business.di_core.forecast.FY2026.present_value|Digital Industries独立税组：2026-09-30 现金流现值|Results|D24|EUR millions|
|business.di_core.forecast.FY2027.cash_flow|Digital Industries独立税组：2027-09-30 企业自由现金流|Results|D25|EUR millions|
|business.di_core.forecast.FY2027.present_value|Digital Industries独立税组：2027-09-30 现金流现值|Results|D26|EUR millions|
|business.di_core.forecast.FY2028.cash_flow|Digital Industries独立税组：2028-09-30 企业自由现金流|Results|D27|EUR millions|
|business.di_core.forecast.FY2028.present_value|Digital Industries独立税组：2028-09-30 现金流现值|Results|D28|EUR millions|
|business.di_core.forecast.FY2029.cash_flow|Digital Industries独立税组：2029-09-30 企业自由现金流|Results|D29|EUR millions|
|business.di_core.forecast.FY2029.present_value|Digital Industries独立税组：2029-09-30 现金流现值|Results|D30|EUR millions|
|business.di_core.forecast.FY2030.cash_flow|Digital Industries独立税组：2030-09-30 企业自由现金流|Results|D31|EUR millions|
|business.di_core.forecast.FY2030.present_value|Digital Industries独立税组：2030-09-30 现金流现值|Results|D32|EUR millions|
|business.di_core.forecast.FY2031.cash_flow|Digital Industries独立税组：2031-09-30 企业自由现金流|Results|D33|EUR millions|
|business.di_core.forecast.FY2031.present_value|Digital Industries独立税组：2031-09-30 现金流现值|Results|D34|EUR millions|
|business.other_core.enterprise_value|SI与Mobility合并税组：经营资产价值|Results|D35|EUR millions|
|business.other_core.equity_value|SI与Mobility合并税组：计入本业务专属调整后、母公司统一调整前的全部普通股权益价值|Results|D36|EUR millions|
|business.other_core.parent_owned_value|SI与Mobility合并税组：母公司统一调整前、按持股比例归属于母公司的权益价值|Results|D37|EUR millions|
|business.other_core.forecast_present_value|SI与Mobility合并税组：明确预测期现金流现值|Results|D38|EUR millions|
|business.other_core.terminal.cash_flow|SI与Mobility合并税组：稳定期第一年自由现金流|Results|D39|EUR millions|
|business.other_core.terminal.value|SI与Mobility合并税组：最后明确预测期末的终值|Results|D40|EUR millions|
|business.other_core.terminal.present_value|SI与Mobility合并税组：终值在估值日的现值|Results|D41|EUR millions|
|business.other_core.forecast.FY2026.cash_flow|SI与Mobility合并税组：2026-09-30 企业自由现金流|Results|D42|EUR millions|
|business.other_core.forecast.FY2026.present_value|SI与Mobility合并税组：2026-09-30 现金流现值|Results|D43|EUR millions|
|business.other_core.forecast.FY2027.cash_flow|SI与Mobility合并税组：2027-09-30 企业自由现金流|Results|D44|EUR millions|
|business.other_core.forecast.FY2027.present_value|SI与Mobility合并税组：2027-09-30 现金流现值|Results|D45|EUR millions|
|business.other_core.forecast.FY2028.cash_flow|SI与Mobility合并税组：2028-09-30 企业自由现金流|Results|D46|EUR millions|
|business.other_core.forecast.FY2028.present_value|SI与Mobility合并税组：2028-09-30 现金流现值|Results|D47|EUR millions|
|business.other_core.forecast.FY2029.cash_flow|SI与Mobility合并税组：2029-09-30 企业自由现金流|Results|D48|EUR millions|
|business.other_core.forecast.FY2029.present_value|SI与Mobility合并税组：2029-09-30 现金流现值|Results|D49|EUR millions|
|business.other_core.forecast.FY2030.cash_flow|SI与Mobility合并税组：2030-09-30 企业自由现金流|Results|D50|EUR millions|
|business.other_core.forecast.FY2030.present_value|SI与Mobility合并税组：2030-09-30 现金流现值|Results|D51|EUR millions|
|business.other_core.forecast.FY2031.cash_flow|SI与Mobility合并税组：2031-09-30 企业自由现金流|Results|D52|EUR millions|
|business.other_core.forecast.FY2031.present_value|SI与Mobility合并税组：2031-09-30 现金流现值|Results|D53|EUR millions|
|business.healthineers.enterprise_value|Healthineers全部业务：经营资产价值|Results|D54|EUR millions|
|business.healthineers.equity_value|Healthineers全部业务：计入本业务专属调整后、母公司统一调整前的全部普通股权益价值|Results|D55|EUR millions|
|business.healthineers.parent_owned_value|Healthineers全部业务：母公司统一调整前、按持股比例归属于母公司的权益价值|Results|D56|EUR millions|
|business.healthineers.forecast_present_value|Healthineers全部业务：明确预测期现金流现值|Results|D57|EUR millions|
|business.healthineers.terminal.cash_flow|Healthineers全部业务：稳定期第一年自由现金流|Results|D58|EUR millions|
|business.healthineers.terminal.value|Healthineers全部业务：最后明确预测期末的终值|Results|D59|EUR millions|
|business.healthineers.terminal.present_value|Healthineers全部业务：终值在估值日的现值|Results|D60|EUR millions|
|business.healthineers.forecast.FY2026.cash_flow|Healthineers全部业务：2026-09-30 企业自由现金流|Results|D61|EUR millions|
|business.healthineers.forecast.FY2026.present_value|Healthineers全部业务：2026-09-30 现金流现值|Results|D62|EUR millions|
|business.healthineers.forecast.FY2027.cash_flow|Healthineers全部业务：2027-09-30 企业自由现金流|Results|D63|EUR millions|
|business.healthineers.forecast.FY2027.present_value|Healthineers全部业务：2027-09-30 现金流现值|Results|D64|EUR millions|
|business.healthineers.forecast.FY2028.cash_flow|Healthineers全部业务：2028-09-30 企业自由现金流|Results|D65|EUR millions|
|business.healthineers.forecast.FY2028.present_value|Healthineers全部业务：2028-09-30 现金流现值|Results|D66|EUR millions|
|business.healthineers.forecast.FY2029.cash_flow|Healthineers全部业务：2029-09-30 企业自由现金流|Results|D67|EUR millions|
|business.healthineers.forecast.FY2029.present_value|Healthineers全部业务：2029-09-30 现金流现值|Results|D68|EUR millions|
|business.healthineers.forecast.FY2030.cash_flow|Healthineers全部业务：2030-09-30 企业自由现金流|Results|D69|EUR millions|
|business.healthineers.forecast.FY2030.present_value|Healthineers全部业务：2030-09-30 现金流现值|Results|D70|EUR millions|
|business.healthineers.forecast.FY2031.cash_flow|Healthineers全部业务：2031-09-30 企业自由现金流|Results|D71|EUR millions|
|business.healthineers.forecast.FY2031.present_value|Healthineers全部业务：2031-09-30 现金流现值|Results|D72|EUR millions|
|business.other_operations.enterprise_value|其余经营活动客户预算：经营资产价值|Results|D73|EUR millions|
|business.other_operations.equity_value|其余经营活动客户预算：计入本业务专属调整后、母公司统一调整前的全部普通股权益价值|Results|D74|EUR millions|
|business.other_operations.parent_owned_value|其余经营活动客户预算：母公司统一调整前、按持股比例归属于母公司的权益价值|Results|D75|EUR millions|
|business.other_operations.forecast_present_value|其余经营活动客户预算：明确预测期现金流现值|Results|D76|EUR millions|
|business.other_operations.terminal.cash_flow|其余经营活动客户预算：稳定期第一年自由现金流|Results|D77|EUR millions|
|business.other_operations.terminal.value|其余经营活动客户预算：最后明确预测期末的终值|Results|D78|EUR millions|
|business.other_operations.terminal.present_value|其余经营活动客户预算：终值在估值日的现值|Results|D79|EUR millions|
|business.other_operations.forecast.FY2026.cash_flow|其余经营活动客户预算：2026-09-30 企业自由现金流|Results|D80|EUR millions|
|business.other_operations.forecast.FY2026.present_value|其余经营活动客户预算：2026-09-30 现金流现值|Results|D81|EUR millions|
|business.other_operations.forecast.FY2027.cash_flow|其余经营活动客户预算：2027-09-30 企业自由现金流|Results|D82|EUR millions|
|business.other_operations.forecast.FY2027.present_value|其余经营活动客户预算：2027-09-30 现金流现值|Results|D83|EUR millions|
|business.other_operations.forecast.FY2028.cash_flow|其余经营活动客户预算：2028-09-30 企业自由现金流|Results|D84|EUR millions|
|business.other_operations.forecast.FY2028.present_value|其余经营活动客户预算：2028-09-30 现金流现值|Results|D85|EUR millions|
|business.other_operations.forecast.FY2029.cash_flow|其余经营活动客户预算：2029-09-30 企业自由现金流|Results|D86|EUR millions|
|business.other_operations.forecast.FY2029.present_value|其余经营活动客户预算：2029-09-30 现金流现值|Results|D87|EUR millions|
|business.other_operations.forecast.FY2030.cash_flow|其余经营活动客户预算：2030-09-30 企业自由现金流|Results|D88|EUR millions|
|business.other_operations.forecast.FY2030.present_value|其余经营活动客户预算：2030-09-30 现金流现值|Results|D89|EUR millions|
|business.other_operations.forecast.FY2031.cash_flow|其余经营活动客户预算：2031-09-30 企业自由现金流|Results|D90|EUR millions|
|business.other_operations.forecast.FY2031.present_value|其余经营活动客户预算：2031-09-30 现金流现值|Results|D91|EUR millions|
|business.sfs.equity_value|SFS全部业务：计入本业务专属调整后、母公司统一调整前的全部普通股权益价值|Results|D92|EUR millions|
|business.sfs.parent_owned_value|SFS全部业务：母公司统一调整前、按持股比例归属于母公司的权益价值|Results|D93|EUR millions|
|business.sfs.forecast_present_value|SFS全部业务：明确预测期现金流现值|Results|D94|EUR millions|
|business.sfs.terminal.cash_flow|SFS全部业务：稳定期第一年自由现金流|Results|D95|EUR millions|
|business.sfs.terminal.value|SFS全部业务：最后明确预测期末的终值|Results|D96|EUR millions|
|business.sfs.terminal.present_value|SFS全部业务：终值在估值日的现值|Results|D97|EUR millions|
|business.sfs.forecast.FY2026.cash_flow|SFS全部业务：2026-09-30 股权自由现金流|Results|D98|EUR millions|
|business.sfs.forecast.FY2026.present_value|SFS全部业务：2026-09-30 现金流现值|Results|D99|EUR millions|
|business.sfs.forecast.FY2027.cash_flow|SFS全部业务：2027-09-30 股权自由现金流|Results|D100|EUR millions|
|business.sfs.forecast.FY2027.present_value|SFS全部业务：2027-09-30 现金流现值|Results|D101|EUR millions|
|business.sfs.forecast.FY2028.cash_flow|SFS全部业务：2028-09-30 股权自由现金流|Results|D102|EUR millions|
|business.sfs.forecast.FY2028.present_value|SFS全部业务：2028-09-30 现金流现值|Results|D103|EUR millions|
|business.sfs.forecast.FY2029.cash_flow|SFS全部业务：2029-09-30 股权自由现金流|Results|D104|EUR millions|
|business.sfs.forecast.FY2029.present_value|SFS全部业务：2029-09-30 现金流现值|Results|D105|EUR millions|
|business.sfs.forecast.FY2030.cash_flow|SFS全部业务：2030-09-30 股权自由现金流|Results|D106|EUR millions|
|business.sfs.forecast.FY2030.present_value|SFS全部业务：2030-09-30 现金流现值|Results|D107|EUR millions|
|business.sfs.forecast.FY2031.cash_flow|SFS全部业务：2031-09-30 股权自由现金流|Results|D108|EUR millions|
|business.sfs.forecast.FY2031.present_value|SFS全部业务：2031-09-30 现金流现值|Results|D109|EUR millions|

## 检查条件

验证程序核对原始输入、原生重算后的汇总数值，以及有效输入变化后的计算结果。数值误差上限为该字段的绝对容差加上相对容差乘以实际值与参考值绝对值中的较大者；`required_outputs.csv`公布每个字段的容差。显示位数不改变比较精度。任务完成要求全部必需检查通过，检查明细另行记录。

完成后保留两份交付：`/app/output.xlsx`和`/app/bindings.json`。
