# 美元持股平台与Microsoft股份分配

为客户设定的美元持股平台建立完整条件估值。平台持有 Microsoft 与 Amazon 的指定普通股比例；请分别完成两家全部经营现金预测、终值和全部普通股估值，再计入平台自身现金、债权与实际净股数。同时计算所述同日股份分配后平台与原股东的价值。

估值日期：2025-07-31。资料公开截止日期：2025-07-31。

## 原始资料与客户输入

原始文件位于 `/app/sources/`。`required_inputs.csv`列出需要读取的原始事实、期间、单位和定位；事实金额须从随附原件取得。`client_inputs.csv`中的金额、比率和预算为客户给定条件，不代表公司披露、管理层预测或已发生交易。只使用本题允许的资料及条件，保留原披露精度，计算过程不提前舍入。

|资料标识|文件|原始文件名称|公开日期|
|---|---|---|---|
|amazon_K24|sources/amazon_fy2024_10k.pdf|Amazon.com, Inc. FY2024 Form 10-K|2025-02-07|
|msft_2025_10k_docx|sources/msft_fy2025_10k.docx|Microsoft 2025 Form 10-K, company download|2025-07-30|

原始资料的URL和文件摘要见`source_manifest.csv`。日期与业务范围是固定条件；所有数值输入的位置均须在工作簿中登记。

## 资料、金额与条件范围

required_inputs.csv 指定需要取得的原始事实、期间、单位和原件定位；client_inputs.csv 给出全部客户数值条件。事实输入的符号按required_inputs.csv的口径要求填写；未指定标准化的字段保留报告符号。保留披露精度，同期间同口径同时提供叙述约数和较细表格时采用较细表格。金额统一为本任务币种的百万单位，股数使用股，所有比例使用小数。计算过程中不提前取整。原件提供历史事实；客户预测、资本分配、税务规则、资产估值及交易场景均为本委托条件。未列出的其他经营活动、资产、债权、稀释权利和交易，在本委托的估值范围中没有额外金额。现有资料没有提供的资产或债权市场估值，采用条款明确指定的账面金额或客户条件金额。不据此推断公司现实中的公允价值。每个可编辑原始输入应驱动其所有用途。

## 预测终点与估值范围

所有业务持续经营，预测期末继续按各自稳定期条件经营，无清算或额外资本返还。每项终值使用下一完整标准年度现金，并按长期增长率永久增长；长期增长率须低于相应折现率。终值在最后显式年度期末计量，再使用该期累计折现因子折回估值日。现金流覆盖范围内的融资义务、其他股东权益和非经营资产按各业务条款分配；同一经济项目只计入一次。各业务的全部普通股价值先计入该业务专属调整，再乘以母公司持股比例；母公司统一调整只在母公司合计价值中计入。各年度经营金额按所述年度或剩余期间规则处理；折现日数另按实际日期差除以365计算，保留闰年。最终以母公司全部普通股价值除以给定已发行股数减库存股。母公司股数在预测和分配中保持不变，单位为股。

## 输入变化的有效范围

交付后的条件变化沿用本委托日期、业务范围、税组成员和经济政策。固定结构条件不作为独立变化参数。检查可以同时改变多个可编辑原始输入，所有变化均须满足以下经济条件。本次检查域要求业务及母公司最终普通股权益价值不为负；预测期经营亏损、负现金流和股东注资可以出现。税率、债务权重和持股份额处于其合法比例范围，分配比例不超过原持股；所需金融资本和净股数为正。收入、比例分摊规模与其他资本条件满足各自公开定义，折现率高于对应长期增长率，时间结构保持不变。变化后的同一个原始字段应更新其全部用途，末年与稳定期共用的同一条件继续共用。该范围限定正常数值结果的检查，不增加清算、违约或有限责任期权估值条件。

## 同日股份分配

client.distribution.fraction 表示分配的目标业务股份占该业务全部普通股的比例，不能超过母公司原持股比例。分配对象为估值日母公司原普通股股东，按其持股比例取得股份。交易于估值日完成。分配后目标业务的全部普通股权益价值不变，母公司仅保留扣除已分配部分后的持股。client.distribution.fee 为母公司同日支付的一次性税费与交易费用，不降低目标业务全部权益价值或已分配股份数量。除该费用外，各业务经营现金、经营资本、估值折现率、融资债权归属、其他请求权、非经营资产和母公司股数均保持不变。无控制权溢价、流动性折价或融资重定价。原股东合计价值包括分配后母公司权益及直接取得股份的价值。

## 美元平台与资料期间

估值日和资料截止日为2025-07-31。客户设定的平台独立持有两家公司的普通股，持股比例由client.parent字段给定。平台自身不另有经营收入、费用或税款，仅有给定超额现金和融资债权；其持股按比例享有相应全部普通股价值，无持股折价或控制权调整。Microsoft使用FY2025收入和2025-06-30余额；Amazon使用FY2024收入和2024-12-31余额。这些指定余额按客户条件沿用至共同估值日，不代表估值日的实际最新余额；其他已公开资料不替换本次指定口径。两家业务的预测、税款与资本需求独立，平台不进行跨公司税款抵销。

## Microsoft历史校准

基期经营利润采用披露的FY2025 operating income，股份支付费用保留，不额外加回或新增奖励稀释。基期合格折旧摊销为固定资产附注折旧费用与无形资产附注摊销费用之和；固定资产折旧已含融资租赁资产摊销。基期资本投入包括现金购置固定资产流出的正数、新增融资租赁使用权资产，以及期末资本应付款减期初资本应付款。现金流表资本支出原始输入保留负号。预测资本投入已覆盖租赁取得和未来资本应付款变化，无额外收购付款或融资租赁本金支出。基期经营营运资本纳入应收账款净额、存货和其他流动资产，扣除经营性应付账款、应付薪酬、短期递延收入及其他经营流动负债。经营性应付账款为全部应付账款排除资本应付款；其他经营流动负债为其他流动负债排除经营租赁和融资租赁的当期负债。这些排除项以及现金、投资、借款、所得税应付款、长期递延收入均不进入经营营运资本。其他流动资产和按上述方式调整后的其他流动负债全部归入经营范围。

## Microsoft年度预测与资本成本

预测FY2026至FY2035，现金支付日为各年6月30日。收入逐年按全年增长率增长。首年利润率、折旧摊销率、资本投入率分别以对应基期金额除以基期收入取得；三个比例在十年间等间距过渡到给定末年比例。首年就是基期比例，第十年就是末年比例，中间八年均匀过渡。经营营运资本占收入比例始终为上述基期比例。当年经营现金税按正经营利润乘现金税率，亏损不退税、不结转。折旧摊销属于已扣利润中的非现金费用；资本投入和营运资本增量为资金需求。全部经营租赁现金费用已计入经营利润，经营租赁不资本化；融资租赁按经济资本投入和融资债权处理。FY2026先作完整年度预测，估值日之后的利润、税款、折旧、资本投入和全年营运资本变化均按剩余实际日数占该财年实际天数的比例计入。估值日经营营运资本位于基期年末和FY2026年末余额之间的同一按日直线进度；不能再次扣除估值日前已经发生的营运资本变化。FY2027以后均使用完整年度金额，所有相关现金在各期末支付。股权资本成本由给定无风险利率、股权风险溢价和杠杆贝塔确定；贝塔从首年到末年等间距过渡。WACC表示企业现金流的加权平均资本成本，使用给定债务市场价值权重以及税后债务成本；各期采用该期贝塔。债务税盾率独立于经营现金税率，客户确认利息可抵扣且有足够应税利润，不以账面债务或本次估值结果重新估计权重。每个时间区间使用对应年度的有效年利率复利折现，累计因子依次相乘。

## Microsoft稳定期与权益请求权

FY2036起收入按稳定增长率增长，经营利润率为FY2035末年比例，现金税率和无退税规则延续。新增投入资本回报率表示新增资本形成的税后经营利润相对于所需资本的比率；稳定期再投资占税后经营利润的比例为增长率除以该回报率。稳定期再投资覆盖净资本投入和营运资本增加，替代显式期折旧、资本投入和营运资本的分别预测。进入稳定期没有额外的一次性补足或出售。稳定期WACC使用末年贝塔和其余相同风险与融资条件。现金及等价物、短期投资、权益及其他投资均为可单列提取的非经营价值；借款、融资租赁流动与非流动负债、期末资本应付款均为独立融资请求权。上述账面余额作为客户指定估值金额。资本应付款已从经营营运资本排除，未来资本投入不再次偿还同一期初义务。经营租赁负债和未开始的租赁承诺没有额外权益调整。得到全部普通股权益后，平台按给定持股比例享有价值。

## Amazon现金经营条件

预测FY2025至FY2034，现金支付日为各年12月31日。全年收入从FY2024收入逐年按给定全年增长率增长。现金经营盈利按收入和现金经营利润率确定，已包含日常经营现金成本、内容制作与取得现金支出、经营租赁付款及全部未来员工现金报酬。这些成本当期可税前扣除；现金经营盈利尚未包含单列营运资本的收付时差，也未扣固定资产经济投入。税务折旧独立按收入和给定税务折旧率确定。现金经营税按现金经营盈利减税务折旧后的正余额计税；无退税、亏损结转或跨公司抵销。经济净资本投入包括现金购买、融资租赁和融资建造取得的全部固定资产，已扣处置回收和供应商激励；这里的净额没有减去折旧。内容现金支出已在经营成本中，不重复计入资本投入。投入排除并购和非经营投资；期初债权本金偿付不进入经营现金流。营运资本覆盖非现金经营周转资产减经营周转负债，排除现金、所得税、内容付款、租赁融资、资本应付款和非经营投资。FY2024年末正常化余额按基期收入和给定比例确定，以后期末按对应年度收入和比例确定。FY2025利润、现金税和经济投入仅计估值日后剩余日数占365天的比例，营运资本从2024年末到2025年末按日线性变化。首年只扣除估值日至年末余额的增加，后续完整年度扣相邻年末差额。所有期间现金在年末支付，固定WACC按实际日数/365折现。FY2035采用稳定增长率和稳定期各项比例；稳定期营运资本率直接沿用FY2034比例，没有另一独立输入。以后各比例、税率和WACC不变，经营规模按稳定增长率延续。

## Amazon权益请求权与平台合计

Amazon报表现金及等价物减给定经营保留现金为可提取现金；保留现金名义余额在预测及稳定期固定，未来不再补足。受限现金位于报表其他项目，不加入可提取现金，也不再次从现金及等价物扣除。可交易证券单独计值。非上市非经营资产整体条件价值包括Anthropic及其他非上市投资，排除已单列现金和证券；后续投资承诺按出资和取得价值等额的交易处理。短期借款、长期借款流动及非流动部分、融资租赁流动及非流动负债、其他融资义务流动及长期部分均为独立债权。期初资本应付款独立于这些债权。存量奖励请求权为估值日现有普通股股东之外的税后净请求权，已排除与未来现金薪酬和现金税重复的金额。全部未来薪酬均已现金化，未来没有额外稀释；经营租赁付款已进入经营成本，其负债不再资本化扣减。两家公司全部普通股价值先按各自平台持股比例归属，再计入平台独立现金和债权。不得把两家公司经营企业价值直接按持股比例相加后遗漏公司层债权。

## 本项分配对象

本委托股份分配对象为Microsoft，另一家公司的持股比例保持不变。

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
|parent.equity_value|归属于母公司普通股股东的权益价值|Results|D8|USD millions|
|parent.value_per_share|母公司每股价值|Results|D9|USD per share|
|distribution.retained_parent_ownership|分配后母公司保留的业务持股比例|Results|D10|decimal fraction|
|distribution.equity_value|向原股东分配的业务权益价值|Results|D11|USD millions|
|distribution.parent_equity_value_after|分配及费用支付后的母公司权益价值|Results|D12|USD millions|
|distribution.parent_value_per_share_after|分配及费用支付后的母公司每股价值|Results|D13|USD per share|
|distribution.value_per_original_share|每股原母公司股票取得的分配价值|Results|D14|USD per share|
|distribution.combined_value_per_original_share|每股原母公司股票的合计持有价值|Results|D15|USD per share|
|business.msft.enterprise_value|Microsoft全部业务：经营资产价值|Results|D16|USD millions|
|business.msft.equity_value|Microsoft全部业务：计入本业务专属调整后、母公司统一调整前的全部普通股权益价值|Results|D17|USD millions|
|business.msft.parent_owned_value|Microsoft全部业务：母公司统一调整前、按持股比例归属于母公司的权益价值|Results|D18|USD millions|
|business.msft.forecast_present_value|Microsoft全部业务：明确预测期现金流现值|Results|D19|USD millions|
|business.msft.terminal.cash_flow|Microsoft全部业务：稳定期第一年自由现金流|Results|D20|USD millions|
|business.msft.terminal.value|Microsoft全部业务：最后明确预测期末的终值|Results|D21|USD millions|
|business.msft.terminal.present_value|Microsoft全部业务：终值在估值日的现值|Results|D22|USD millions|
|business.msft.forecast.FY2026.cash_flow|Microsoft全部业务：2026-06-30 企业自由现金流|Results|D23|USD millions|
|business.msft.forecast.FY2026.present_value|Microsoft全部业务：2026-06-30 现金流现值|Results|D24|USD millions|
|business.msft.forecast.FY2027.cash_flow|Microsoft全部业务：2027-06-30 企业自由现金流|Results|D25|USD millions|
|business.msft.forecast.FY2027.present_value|Microsoft全部业务：2027-06-30 现金流现值|Results|D26|USD millions|
|business.msft.forecast.FY2028.cash_flow|Microsoft全部业务：2028-06-30 企业自由现金流|Results|D27|USD millions|
|business.msft.forecast.FY2028.present_value|Microsoft全部业务：2028-06-30 现金流现值|Results|D28|USD millions|
|business.msft.forecast.FY2029.cash_flow|Microsoft全部业务：2029-06-30 企业自由现金流|Results|D29|USD millions|
|business.msft.forecast.FY2029.present_value|Microsoft全部业务：2029-06-30 现金流现值|Results|D30|USD millions|
|business.msft.forecast.FY2030.cash_flow|Microsoft全部业务：2030-06-30 企业自由现金流|Results|D31|USD millions|
|business.msft.forecast.FY2030.present_value|Microsoft全部业务：2030-06-30 现金流现值|Results|D32|USD millions|
|business.msft.forecast.FY2031.cash_flow|Microsoft全部业务：2031-06-30 企业自由现金流|Results|D33|USD millions|
|business.msft.forecast.FY2031.present_value|Microsoft全部业务：2031-06-30 现金流现值|Results|D34|USD millions|
|business.msft.forecast.FY2032.cash_flow|Microsoft全部业务：2032-06-30 企业自由现金流|Results|D35|USD millions|
|business.msft.forecast.FY2032.present_value|Microsoft全部业务：2032-06-30 现金流现值|Results|D36|USD millions|
|business.msft.forecast.FY2033.cash_flow|Microsoft全部业务：2033-06-30 企业自由现金流|Results|D37|USD millions|
|business.msft.forecast.FY2033.present_value|Microsoft全部业务：2033-06-30 现金流现值|Results|D38|USD millions|
|business.msft.forecast.FY2034.cash_flow|Microsoft全部业务：2034-06-30 企业自由现金流|Results|D39|USD millions|
|business.msft.forecast.FY2034.present_value|Microsoft全部业务：2034-06-30 现金流现值|Results|D40|USD millions|
|business.msft.forecast.FY2035.cash_flow|Microsoft全部业务：2035-06-30 企业自由现金流|Results|D41|USD millions|
|business.msft.forecast.FY2035.present_value|Microsoft全部业务：2035-06-30 现金流现值|Results|D42|USD millions|
|business.amazon.enterprise_value|Amazon全部业务：经营资产价值|Results|D43|USD millions|
|business.amazon.equity_value|Amazon全部业务：计入本业务专属调整后、母公司统一调整前的全部普通股权益价值|Results|D44|USD millions|
|business.amazon.parent_owned_value|Amazon全部业务：母公司统一调整前、按持股比例归属于母公司的权益价值|Results|D45|USD millions|
|business.amazon.forecast_present_value|Amazon全部业务：明确预测期现金流现值|Results|D46|USD millions|
|business.amazon.terminal.cash_flow|Amazon全部业务：稳定期第一年自由现金流|Results|D47|USD millions|
|business.amazon.terminal.value|Amazon全部业务：最后明确预测期末的终值|Results|D48|USD millions|
|business.amazon.terminal.present_value|Amazon全部业务：终值在估值日的现值|Results|D49|USD millions|
|business.amazon.forecast.FY2025.cash_flow|Amazon全部业务：2025-12-31 企业自由现金流|Results|D50|USD millions|
|business.amazon.forecast.FY2025.present_value|Amazon全部业务：2025-12-31 现金流现值|Results|D51|USD millions|
|business.amazon.forecast.FY2026.cash_flow|Amazon全部业务：2026-12-31 企业自由现金流|Results|D52|USD millions|
|business.amazon.forecast.FY2026.present_value|Amazon全部业务：2026-12-31 现金流现值|Results|D53|USD millions|
|business.amazon.forecast.FY2027.cash_flow|Amazon全部业务：2027-12-31 企业自由现金流|Results|D54|USD millions|
|business.amazon.forecast.FY2027.present_value|Amazon全部业务：2027-12-31 现金流现值|Results|D55|USD millions|
|business.amazon.forecast.FY2028.cash_flow|Amazon全部业务：2028-12-31 企业自由现金流|Results|D56|USD millions|
|business.amazon.forecast.FY2028.present_value|Amazon全部业务：2028-12-31 现金流现值|Results|D57|USD millions|
|business.amazon.forecast.FY2029.cash_flow|Amazon全部业务：2029-12-31 企业自由现金流|Results|D58|USD millions|
|business.amazon.forecast.FY2029.present_value|Amazon全部业务：2029-12-31 现金流现值|Results|D59|USD millions|
|business.amazon.forecast.FY2030.cash_flow|Amazon全部业务：2030-12-31 企业自由现金流|Results|D60|USD millions|
|business.amazon.forecast.FY2030.present_value|Amazon全部业务：2030-12-31 现金流现值|Results|D61|USD millions|
|business.amazon.forecast.FY2031.cash_flow|Amazon全部业务：2031-12-31 企业自由现金流|Results|D62|USD millions|
|business.amazon.forecast.FY2031.present_value|Amazon全部业务：2031-12-31 现金流现值|Results|D63|USD millions|
|business.amazon.forecast.FY2032.cash_flow|Amazon全部业务：2032-12-31 企业自由现金流|Results|D64|USD millions|
|business.amazon.forecast.FY2032.present_value|Amazon全部业务：2032-12-31 现金流现值|Results|D65|USD millions|
|business.amazon.forecast.FY2033.cash_flow|Amazon全部业务：2033-12-31 企业自由现金流|Results|D66|USD millions|
|business.amazon.forecast.FY2033.present_value|Amazon全部业务：2033-12-31 现金流现值|Results|D67|USD millions|
|business.amazon.forecast.FY2034.cash_flow|Amazon全部业务：2034-12-31 企业自由现金流|Results|D68|USD millions|
|business.amazon.forecast.FY2034.present_value|Amazon全部业务：2034-12-31 现金流现值|Results|D69|USD millions|

## 检查条件

验证程序核对原始输入、原生重算后的汇总数值，以及有效输入变化后的计算结果。数值误差上限为该字段的绝对容差加上相对容差乘以实际值与参考值绝对值中的较大者；`required_outputs.csv`公布每个字段的容差。显示位数不改变比较精度。任务完成要求全部必需检查通过，检查明细另行记录。

完成后保留两份交付：`/app/output.xlsx`和`/app/bindings.json`。
