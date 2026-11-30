# Siemens FY2025 补充事实核查

本补充文件从已归档的 FY2025 合并财务报表与管理层报告提取了 158 项数值和 14 项口径披露。范围包括 FY2025 与 FY2024 的工业分部收入、Profit、Assets、FCF、现金资本开支、折旧摊销与减值，SFS 资本和现金流，以及中央利润调节项目。原始 [facts.json](facts.json) 保持不变。

## 文件与单位

|文件|内容|
|---|---|
|[supplemental_facts.json](supplemental_facts.json)|数值、期间、业务范围、原文、页码、PDF 坐标、原生文本行索引及来源哈希|
|[build_supplemental_facts.py](build_supplemental_facts.py)|通过 PyMuPDF 读取原始 PDF、重建补充记录并校验数值与坐标|
|[supplemental_verification.json](supplemental_verification.json)|本次实际运行结果、文件哈希和检查范围|
|[supplemental_visual_review.json](supplemental_visual_review.json)|实际查看的页面图像及 AI 核查记录|

本文件所有金额的 `value`、`normalized_value` 和 `value_millions_eur` 均使用**百万欧元**；`reported_value` 保留表格原数值和括号负号，`reported_unit` 保留原单位。原索引的金额 `normalized_value` 使用**欧元**，两个文件不能直接按该字段拼接。税后 ROE 单独使用 `percent`，17.0 表示 17.0%，对应比例 0.17。

34 项记录与原索引使用相同事实 ID，已逐项复核报告单位下的数值。其余 124 个 ID 中包含不同表格名称及正负号下的已有金额，因此该数量不能描述为 124 个全新经济事实。`original_fact_links` 保存相同记录、别名和符号转换关系。报告中集团内部收入栏的横线没有被改成数值零。

## 关键披露

|项目|FY2025|FY2024|原始定位|
|---|---:|---:|---|
|SFS 分配权益|3,179|3,110|合并财报 PDF 29／印刷 27，Note 20 第二张表|
|SFS 债务|28,898|28,699|同表；余额正数，净债务调节表中以扣减金额出现|
|SFS 报告 FCF|747|785|合并财报 PDF 42／印刷 40；管理层报告 PDF 14／印刷 12|
|SFS 经营与投资现金流之和|−696|−22|管理层报告 PDF 14，§3.6 现金流段落|
|SFS 其他投资现金流|−1,443|−806|同段落，包含融资应收款变化|
|Innovation 的 Profit 调节|−685|−134|合并财报 PDF 44／印刷 42，Note 29|
|Governance 的 Profit 调节|−212|−308|同表|
|收购无形资产摊销的 Profit 调节|−819|−747|同表|
|Financing, eliminations and other 的 Profit 调节|158|389|同表|

SFS 分配权益主要依据业务风险确定，报告明确指出其与账面权益不同。SFS 利润包含利息收入和费用；报告的税后 ROE 使用平均分配权益。分部 FCF 排除所得税，不能直接作为已经完成税务调整的估值现金流。

工业分部 Assets 表示净投入资本；SFS Assets 表示总资产。工业 Profit 排除了购买价分摊摊销，折旧、摊销及减值列则包含净减值与转回。上述数字必须保留各自口径，不能直接统一命名为 EBIT 或持续折旧。

FY2024 的 SFS 785−806=−21，与报告合计 −22 相差 1；FY2025 四个工业分部 Profit 之和为 11,767，报告工业合计为 11,766。本文件保留原披露及其舍入差额。

SFS 印度投资处置所得 244、税前收益 201 位于合并财报 PDF 15 的 **Note 4**。同页上部仍为 Note 3。Smart Infrastructure 中国配线业务处置的精确税前收益 349 见该页 Note 3；管理层报告 PDF 11／印刷 9 明确该处置收益影响 SI Profit。索引将精确金额来源和利润归属来源同时保存。

## 定位与复核方法

PDF 页码从 1 开始；原生 `block_index_0based` 和 `line_index_0based` 从 0 开始，使用 PyMuPDF 的 `get_text("dict")` 索引，包含空白行。`bbox_pdf_points` 是页面文字的矩形坐标，原点位于左上。数值记录同时保存业务行、年份列和单位，分部表另保留整行上下文。

在项目目录运行：

```powershell
python data/source_packets/siemens_fy2025/build_supplemental_facts.py
```

脚本先核对两份 PDF 与原索引的 SHA-256，再读取指定表格单元格。年份标题的横向位置必须与数值列一致；原文行和页面坐标必须可以再次提取。该脚本重写补充文件和运行记录，时间戳会随运行变化。原索引的写入权限未被使用，末尾再次核对其哈希。

数值、单位、年份与关键定义已经通过原始 PDF 文字和九张页面图像进行 AI 核查。这项核查未评价财务预测或生成标准估值，也没有专业财务人员复核记录。公开来源的再分发许可尚未确认，归档 PDF 和页面图像用于本地验证。

## 信息日期

本补充索引沿用 `annual_2025_12_03` 信息集：12 月 1 日为财务报表批准发布日，12 月 3 日为已保存的年度报告公开分发记录日期。原始 PDF 于 2026 年取得，哈希证明当前归档字节。补充附注不能直接放入以 2025 年 11 月 13 日为资料截止日的任务。

