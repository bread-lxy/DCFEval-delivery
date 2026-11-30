# Roblox预收资金与亏损结转估值

使用Roblox全部经营范围的原始披露作为历史起点，完成客户条件下的现金流折现估值。请计算经营现金、跨期亏损抵扣、正常纳税前的过渡期价值，以及全部普通股和每股价值。从空白工作簿开始，自行组织计算和支持表。

估值日期：2026-03-31。资料公开截止日期：2026-03-31。

## 原始资料与客户输入

原始文件位于 `/app/sources/`。`required_inputs.csv`列出需要读取的原始事实、期间、单位和定位；事实金额须从随附原件取得。`client_inputs.csv`中的金额、比率和预算为客户给定条件，不代表公司披露、管理层预测或已发生交易。只使用本题允许的资料及条件，保留原披露精度，计算过程不提前舍入。

|资料标识|文件|原始文件名称|公开日期|
|---|---|---|---|
|rblx_fy2025_10k_pdf|sources/issuer_2025_10k.pdf|Roblox Corporation FY2025 Form 10-K|2026-02-11|

原始资料的URL和文件摘要见`source_manifest.csv`。日期与业务范围是固定条件；所有数值输入的位置均须在工作簿中登记。

## 资料、金额与条件范围

required_inputs.csv 指定需要取得的原始事实、期间、单位和原件定位；client_inputs.csv 给出全部客户数值条件。事实输入保留报告的符号与披露精度，同期间同口径同时提供叙述约数和较细表格时采用较细表格。金额统一为本任务币种的百万单位，股数使用股，所有比例使用小数。计算过程中不提前取整。原件提供历史事实；客户预测、资本分配、税务规则、资产估值及交易场景均为本委托条件。未列出的其他经营活动、资产、债权、稀释权利和交易，在本委托的估值范围中没有额外金额。现有资料没有提供的资产或债权市场估值，采用条款明确指定的账面金额或客户条件金额。不据此推断公司现实中的公允价值。每个可编辑原始输入应驱动其所有用途。

## 预测终点与估值范围

所有业务持续经营，预测期末继续按各自稳定期条件经营，无清算或额外资本返还。显性预测期后经营收入、现金利润、税务折旧和资本投入按稳定条件增长。亏损余额按税务条款继续结转；税款节省仅持续至亏损实际耗尽，随后按正常税负永久经营。终值在最后显式年度期末计量，再使用该期累计折现因子折回估值日。现金流覆盖范围内的融资义务、其他股东权益和非经营资产按各业务条款分配；同一经济项目只计入一次。各业务的全部普通股价值先计入该业务专属调整，再乘以母公司持股比例；母公司统一调整只在母公司合计价值中计入。各年度经营金额按所述年度或剩余期间规则处理；折现日数另按实际日期差除以365计算，保留闰年。最终以母公司全部普通股价值除以专项条款规定的期末发行在外普通股数；该股数已经排除库存股。母公司股数在预测和分配中保持不变，单位为股。

## 输入变化的有效范围

交付后的条件变化沿用本委托日期、业务范围、税组成员和经济政策。固定结构条件不作为独立变化参数。检查可以同时改变多个可编辑原始输入，所有变化均须满足以下经济条件。本次检查域要求业务及母公司最终普通股权益价值不为负；预测期经营亏损、负现金流和股东注资可以出现。税率、债务权重和持股份额处于其合法比例范围，分配比例不超过原持股；所需金融资本和净股数为正。收入、比例分摊规模与其他资本条件满足各自公开定义，折现率高于对应长期增长率，时间结构保持不变。变化后的同一个原始字段应更新其全部用途，末年与稳定期共用的同一条件继续共用。该范围限定正常数值结果的检查，不增加清算、违约或有限责任期权估值条件。

## 历史资料与估值日起点

估值日及资料截止日为2026-03-31。使用所附2025年度原件及指定历史字段。客户将facts.roblox.revenue指定为估值日完整年度收入基准；2025年末至估值日的收入基准、指定现金、投资、借款、股数及税损余额没有其他桥接变动。这是客户给定的日期桥接，不能视为公司披露的2026年实际数据。首个预测年度截至2027-03-31，末个显性预测年度截至2032-03-31；各期均从前一3月31日到本期3月31日。各期增长率作用于上一完整年度收入，不进行首期比例缩减。经营现金和所得税均于年末支付。

## 经营预算与资本投入

client.roblox给出各年度收入增长率、现金经营利润率、税务折旧率、经济净资本投入率和期末非现金经营营运资本率。各项金额使用当年收入乘以相应比例。现金经营利润已经扣除全部日常经营成本、未来服务对应的员工现金报酬、费用化研发支出和租赁现金付款，未扣除所得税、单列经济资本投入和营运资本变化；不再加回历史股份支付、账面折旧或历史经营现金流。税务折旧摊销仅用于计算税务所得。经济净资本投入覆盖维持和增长所需的自有资产购置及资本化研发、软件等无形资产投入，已扣除处置回收；不再扣除折旧。资本化支出未在现金利润中扣除。全部租赁按费用处理，租赁付款已经进入现金利润；租赁使用权初始确认和取得不再作为资本投入。估值日期初营运资本按基准收入乘base_nwc_ratio确定，之后逐年按期末余额减期初余额作为现金占用。负营运资本包含客户预收及递延收入融资效应；其变化已经完整反映于上述差额，不重复加入历史递延收入现金流。每期企业自由现金流为现金经营利润，减实际现金税、经济净资本投入及营运资本增加额。稳定期营运资本比例直接延续最后显性年度的同一输入，其余比例采用单列稳定期条件。

## 亏损结转与现金税

估值日期初可抵扣亏损使用facts.roblox.opening_loss，按披露精度作为本次计算的确定输入。本情景把全部预测经营范围纳入单一税池；抵扣前税务所得等于现金经营利润减税务折旧摊销。负税务所得的绝对额增加下一期可抵扣亏损，当期没有退税，也不向以前年度追溯。正税务所得先使用期初亏损：每年必须使用期初余额与正所得乘max_offset_fraction二者中的较小金额。剩余正所得乘cash_tax_rate即为现金所得税；即使存在亏损余额，抵扣比例限制仍可能产生当期现金税。亏损无到期日；不发生所有权变动限制或其他年度使用上限。税率为零时也按照上述最大允许额使用亏损，不优化抵扣时点。州、外国和其他有到期日的亏损、税收抵免、递延所得税资产及估值备抵均无额外现金价值，不与所选亏损本金相加。这些是完整的情景税务条件；历史所得税费用、现金所得税和实际多地区税制不替代这些条件。

## 税损过渡与持续经营价值

显性期末保留全部尚未使用的亏损，继续按同一抵扣规则逐年使用。第一稳定年度收入为末个显性年度收入乘以1加terminal_growth，随后收入及固定比例对应的经营金额均按该增长率增长。长期增长率非负，稳定期现金利润率大于税务折旧率，抵扣比例大于零，因此亏损可以在有限年度内耗尽。资本投入、营运资本政策及折现率不随暂时节省的所得税改变；节税款已经体现在自由现金流中，不产生额外收入或投资回报。亏损耗尽后永久采用正常现金税。终值包括实际过渡期现金与后续正常纳税现金；第一稳定年含抵扣的现金不能被假定永久持续。从显性期末计算后续现金价值时，第一稳定年度在一个完整标准年后支付，之后每隔一个标准年支付；使用共同discount_rate折现。显性年度及整体终值折回估值日时，使用实际日数除以365。输入变化域要求末期剩余亏损在其后40个标准年内耗尽；这是计算域约束，不是税损到期。

## 融资、股份与资产请求权

经营现金按给定的无融资经营风险要求收益率discount_rate估值，不扣借款利息，不再加入利息抵税收益。估值日既有债权按下面金额一次性结算，结算不改变给定税损池和未来经营条件；未来负现金由原普通股股东提供资金，所需资金已计入负自由现金流，无额外融资费用、股数变化或借款税盾。经营租赁现金付款已计入经营预算，披露的租赁负债不再单独扣除；非经营投资收益和现金利息不进入经营预算。可提取现金及投资：加上facts.roblox.cash；加上facts.roblox.short_investments；加上facts.roblox.long_investments；减去facts.roblox.employee_trust；减去client.roblox.operating_cash；计入全部普通股价值。 票据及合资公司融资债权：加上facts.roblox.notes；加上facts.roblox.interest；加上facts.roblox.jv_debt；扣除全部普通股价值。 合并子公司外部股东权益：加上client.roblox.outside_equity；扣除全部普通股价值。 既有员工权益奖励：加上client.roblox.existing_awards；扣除全部普通股价值。 股数按以下项目计算：加上facts.roblox.class_a；加上facts.roblox.class_b。本业务专属调整均在business层计入；本委托没有额外母公司统一调整。

## 公司范围与专项条件

现金经营利润覆盖平台、创作者分成、支付成本、信任与安全、基础设施和合并合资公司的全部经营范围。收入为按会计确认时点计量的收入，预收资金与收入确认的差异已经进入给定营运资本比例；bookings不替代收入。 保留经营现金作为必要资产，不单独加回；该余额永久保持，不产生额外收益或逐年投入。所有投资按披露金额结算，无税费；递延员工报酬计划基金专属于该计划并完全对应同额计划义务，两者均不归普通股股东，也不再单独扣减计划义务。 2030年票据按本金加披露的应计利息结算，无提前偿还溢价和费用；不采用净账面金额或债券报价。合资公司的外部借款另外结算，内部往来已经合并抵销。 合并子公司的外部股东权益使用客户指定金额，替代负数账面非控制权益；经营预算包含这些子公司的全部经营现金。既有员工奖励仅对应估值日前服务，按客户金额现金结算且无额外税款抵扣；未来服务的替代现金报酬已计入利润预算。 Class A与Class B在本委托中享有相同每股经济价值，合计发行在外股数用于每股估值；无投票权溢价、库存股重复扣除或其他新增稀释。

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
|business.roblox.enterprise_value|Roblox全部经营范围：经营资产价值|Results|D10|USD millions|
|business.roblox.equity_value|Roblox全部经营范围：计入本业务专属调整后、母公司统一调整前的全部普通股权益价值|Results|D11|USD millions|
|business.roblox.parent_owned_value|Roblox全部经营范围：母公司统一调整前、按持股比例归属于母公司的权益价值|Results|D12|USD millions|
|business.roblox.forecast_present_value|Roblox全部经营范围：明确预测期现金流现值|Results|D13|USD millions|
|business.roblox.terminal.cash_flow|Roblox全部经营范围：稳定期第一年自由现金流|Results|D14|USD millions|
|business.roblox.terminal.value|Roblox全部经营范围：最后明确预测期末的终值|Results|D15|USD millions|
|business.roblox.terminal.present_value|Roblox全部经营范围：终值在估值日的现值|Results|D16|USD millions|
|business.roblox.forecast.Y1.cash_flow|Roblox全部经营范围：2027-03-31 企业自由现金流|Results|D17|USD millions|
|business.roblox.forecast.Y1.present_value|Roblox全部经营范围：2027-03-31 现金流现值|Results|D18|USD millions|
|business.roblox.forecast.Y1.taxable_income_before_losses|Roblox全部经营范围：2027-03-31 亏损抵扣前税务所得|Results|D19|USD millions|
|business.roblox.forecast.Y1.opening_tax_loss|Roblox全部经营范围：2027-03-31 期初可结转亏损|Results|D20|USD millions|
|business.roblox.forecast.Y1.new_tax_loss|Roblox全部经营范围：2027-03-31 当期新增税务亏损|Results|D21|USD millions|
|business.roblox.forecast.Y1.tax_loss_used|Roblox全部经营范围：2027-03-31 当期使用的亏损抵扣|Results|D22|USD millions|
|business.roblox.forecast.Y1.closing_tax_loss|Roblox全部经营范围：2027-03-31 期末可结转亏损|Results|D23|USD millions|
|business.roblox.forecast.Y1.taxable_income|Roblox全部经营范围：2027-03-31 亏损抵扣后应税所得|Results|D24|USD millions|
|business.roblox.forecast.Y1.cash_tax|Roblox全部经营范围：2027-03-31 实际现金所得税|Results|D25|USD millions|
|business.roblox.forecast.Y2.cash_flow|Roblox全部经营范围：2028-03-31 企业自由现金流|Results|D26|USD millions|
|business.roblox.forecast.Y2.present_value|Roblox全部经营范围：2028-03-31 现金流现值|Results|D27|USD millions|
|business.roblox.forecast.Y2.taxable_income_before_losses|Roblox全部经营范围：2028-03-31 亏损抵扣前税务所得|Results|D28|USD millions|
|business.roblox.forecast.Y2.opening_tax_loss|Roblox全部经营范围：2028-03-31 期初可结转亏损|Results|D29|USD millions|
|business.roblox.forecast.Y2.new_tax_loss|Roblox全部经营范围：2028-03-31 当期新增税务亏损|Results|D30|USD millions|
|business.roblox.forecast.Y2.tax_loss_used|Roblox全部经营范围：2028-03-31 当期使用的亏损抵扣|Results|D31|USD millions|
|business.roblox.forecast.Y2.closing_tax_loss|Roblox全部经营范围：2028-03-31 期末可结转亏损|Results|D32|USD millions|
|business.roblox.forecast.Y2.taxable_income|Roblox全部经营范围：2028-03-31 亏损抵扣后应税所得|Results|D33|USD millions|
|business.roblox.forecast.Y2.cash_tax|Roblox全部经营范围：2028-03-31 实际现金所得税|Results|D34|USD millions|
|business.roblox.forecast.Y3.cash_flow|Roblox全部经营范围：2029-03-31 企业自由现金流|Results|D35|USD millions|
|business.roblox.forecast.Y3.present_value|Roblox全部经营范围：2029-03-31 现金流现值|Results|D36|USD millions|
|business.roblox.forecast.Y3.taxable_income_before_losses|Roblox全部经营范围：2029-03-31 亏损抵扣前税务所得|Results|D37|USD millions|
|business.roblox.forecast.Y3.opening_tax_loss|Roblox全部经营范围：2029-03-31 期初可结转亏损|Results|D38|USD millions|
|business.roblox.forecast.Y3.new_tax_loss|Roblox全部经营范围：2029-03-31 当期新增税务亏损|Results|D39|USD millions|
|business.roblox.forecast.Y3.tax_loss_used|Roblox全部经营范围：2029-03-31 当期使用的亏损抵扣|Results|D40|USD millions|
|business.roblox.forecast.Y3.closing_tax_loss|Roblox全部经营范围：2029-03-31 期末可结转亏损|Results|D41|USD millions|
|business.roblox.forecast.Y3.taxable_income|Roblox全部经营范围：2029-03-31 亏损抵扣后应税所得|Results|D42|USD millions|
|business.roblox.forecast.Y3.cash_tax|Roblox全部经营范围：2029-03-31 实际现金所得税|Results|D43|USD millions|
|business.roblox.forecast.Y4.cash_flow|Roblox全部经营范围：2030-03-31 企业自由现金流|Results|D44|USD millions|
|business.roblox.forecast.Y4.present_value|Roblox全部经营范围：2030-03-31 现金流现值|Results|D45|USD millions|
|business.roblox.forecast.Y4.taxable_income_before_losses|Roblox全部经营范围：2030-03-31 亏损抵扣前税务所得|Results|D46|USD millions|
|business.roblox.forecast.Y4.opening_tax_loss|Roblox全部经营范围：2030-03-31 期初可结转亏损|Results|D47|USD millions|
|business.roblox.forecast.Y4.new_tax_loss|Roblox全部经营范围：2030-03-31 当期新增税务亏损|Results|D48|USD millions|
|business.roblox.forecast.Y4.tax_loss_used|Roblox全部经营范围：2030-03-31 当期使用的亏损抵扣|Results|D49|USD millions|
|business.roblox.forecast.Y4.closing_tax_loss|Roblox全部经营范围：2030-03-31 期末可结转亏损|Results|D50|USD millions|
|business.roblox.forecast.Y4.taxable_income|Roblox全部经营范围：2030-03-31 亏损抵扣后应税所得|Results|D51|USD millions|
|business.roblox.forecast.Y4.cash_tax|Roblox全部经营范围：2030-03-31 实际现金所得税|Results|D52|USD millions|
|business.roblox.forecast.Y5.cash_flow|Roblox全部经营范围：2031-03-31 企业自由现金流|Results|D53|USD millions|
|business.roblox.forecast.Y5.present_value|Roblox全部经营范围：2031-03-31 现金流现值|Results|D54|USD millions|
|business.roblox.forecast.Y5.taxable_income_before_losses|Roblox全部经营范围：2031-03-31 亏损抵扣前税务所得|Results|D55|USD millions|
|business.roblox.forecast.Y5.opening_tax_loss|Roblox全部经营范围：2031-03-31 期初可结转亏损|Results|D56|USD millions|
|business.roblox.forecast.Y5.new_tax_loss|Roblox全部经营范围：2031-03-31 当期新增税务亏损|Results|D57|USD millions|
|business.roblox.forecast.Y5.tax_loss_used|Roblox全部经营范围：2031-03-31 当期使用的亏损抵扣|Results|D58|USD millions|
|business.roblox.forecast.Y5.closing_tax_loss|Roblox全部经营范围：2031-03-31 期末可结转亏损|Results|D59|USD millions|
|business.roblox.forecast.Y5.taxable_income|Roblox全部经营范围：2031-03-31 亏损抵扣后应税所得|Results|D60|USD millions|
|business.roblox.forecast.Y5.cash_tax|Roblox全部经营范围：2031-03-31 实际现金所得税|Results|D61|USD millions|
|business.roblox.forecast.Y6.cash_flow|Roblox全部经营范围：2032-03-31 企业自由现金流|Results|D62|USD millions|
|business.roblox.forecast.Y6.present_value|Roblox全部经营范围：2032-03-31 现金流现值|Results|D63|USD millions|
|business.roblox.forecast.Y6.taxable_income_before_losses|Roblox全部经营范围：2032-03-31 亏损抵扣前税务所得|Results|D64|USD millions|
|business.roblox.forecast.Y6.opening_tax_loss|Roblox全部经营范围：2032-03-31 期初可结转亏损|Results|D65|USD millions|
|business.roblox.forecast.Y6.new_tax_loss|Roblox全部经营范围：2032-03-31 当期新增税务亏损|Results|D66|USD millions|
|business.roblox.forecast.Y6.tax_loss_used|Roblox全部经营范围：2032-03-31 当期使用的亏损抵扣|Results|D67|USD millions|
|business.roblox.forecast.Y6.closing_tax_loss|Roblox全部经营范围：2032-03-31 期末可结转亏损|Results|D68|USD millions|
|business.roblox.forecast.Y6.taxable_income|Roblox全部经营范围：2032-03-31 亏损抵扣后应税所得|Results|D69|USD millions|
|business.roblox.forecast.Y6.cash_tax|Roblox全部经营范围：2032-03-31 实际现金所得税|Results|D70|USD millions|
|business.roblox.terminal.normal_cash_tax|Roblox全部经营范围：无亏损抵扣时第一稳定年的正常现金税|Results|D71|USD millions|
|business.roblox.terminal.normal_fcff|Roblox全部经营范围：无亏损抵扣时第一稳定年的正常自由现金流|Results|D72|USD millions|
|business.roblox.terminal.opening_tax_loss|Roblox全部经营范围：显性预测期末尚未使用的亏损|Results|D73|USD millions|
|business.roblox.terminal.first_year_tax_loss_used|Roblox全部经营范围：第一稳定年使用的亏损抵扣|Results|D74|USD millions|
|business.roblox.terminal.closing_tax_loss|Roblox全部经营范围：第一稳定年末尚未使用的亏损|Results|D75|USD millions|
|business.roblox.terminal.normal_tax_value|Roblox全部经营范围：显性预测期末计量的正常纳税持续价值|Results|D76|USD millions|
|business.roblox.terminal.tax_benefit_value|Roblox全部经营范围：显性预测期末计量的后续亏损抵扣税款节省现值|Results|D77|USD millions|

## 检查条件

验证程序核对原始输入、原生重算后的汇总数值，以及有效输入变化后的计算结果。数值误差上限为该字段的绝对容差加上相对容差乘以实际值与参考值绝对值中的较大者；`required_outputs.csv`公布每个字段的容差。显示位数不改变比较精度。任务完成要求全部必需检查通过，检查明细另行记录。

完成后保留两份交付：`/app/output.xlsx`和`/app/bindings.json`。
