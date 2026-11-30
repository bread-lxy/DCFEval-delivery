# Moderna, Inc. FY2025 事实包

本包包含 16 个已复核历史字段，使用统一来源格式。金额通过 catalog 返回百万美元，股数返回实际股数；全部 ID 沿用原事实建议。

随附原件公开日期为 `2026-03-16`，基础申报日期为 `2026-02-20`。原件 SHA-256：`e7247d8fc8eaf02f03cedcd2c98de01bba1a7758802d8de9f4d2c00f9db9c437`。

[来源清单](source_manifest.json)保存公开网址、日期依据和[私人归档](https://github.com/bread-lxy/DCFEval/releases/tag/evidence-moderna-source-20261128)的固定摘要。[事实表](facts.json)保留原值、单位、精度、期间、主体和使用约束。[实际核验](verification.json)记录来源读取与空目录恢复。

本地 `sources/` 指向 D 盘原件并被 Git 忽略。新机器按[统一恢复说明](../../../docs/source_packets.md)使用 `scripts/restore_source_packets.py`；CI 在工作区恢复，Windows 本机将原件和下载缓存放在 D 盘。

## 字段目录

| fact_id | 字段 |
|---|---|
| `mrna.fy2025.revenue` | 营业收入 |
| `mrna.fy2025.operating_loss` | 经营亏损 |
| `mrna.fy2025.depreciation_amortization` | 现金流量表折旧摊销 |
| `mrna.fy2025.stock_compensation` | 股票报酬 |
| `mrna.fy2025.cash_capex` | 固定资产现金购置 |
| `mrna.fy2025.cash_income_taxes` | 实际所得税净支付 |
| `mrna.fy2025.cash_equivalents` | 现金及等价物 |
| `mrna.fy2025.current_investments` | 流动投资 |
| `mrna.fy2025.noncurrent_investments` | 非流动投资 |
| `mrna.fy2025.accounts_receivable` | 应收账款净额 |
| `mrna.fy2025.current_inventory` | 流动存货 |
| `mrna.fy2025.accounts_payable` | 应付账款 |
| `mrna.fy2025.loan_principal` | 已提用定期贷款本金 |
| `mrna.fy2025.loan_carrying_amount` | 定期贷款账面净额 |
| `mrna.fy2025.common_shares` | 年末已发行在外普通股 |
| `mrna.fy2025.federal_nol_indefinite` | 联邦无到期税损本金 |
