# Roblox Corporation FY2025 事实包

本包包含 34 个已复核历史字段，使用统一来源格式。金额通过 catalog 返回百万美元，股数返回实际股数；全部 ID 沿用原事实建议。

随附原件公开日期为 `2026-02-11`，基础申报日期为 `2026-02-11`。原件 SHA-256：`7ab42f7d8e524da90927c14eae1f6436c47b6829c8a237e4d026ed8fa054060f`。

[来源清单](source_manifest.json)保存公开网址、日期依据和[私人归档](https://github.com/bread-lxy/DCFEval/releases/tag/evidence-roblox-source-20261128)的固定摘要。[事实表](facts.json)保留原值、单位、精度、期间、主体和使用约束。[实际核验](verification.json)记录来源读取与空目录恢复。

本地 `sources/` 指向 D 盘原件并被 Git 忽略。新机器按[统一恢复说明](../../../docs/source_packets.md)使用 `scripts/restore_source_packets.py`；CI 在工作区恢复，Windows 本机将原件和下载缓存放在 D 盘。

## 字段目录

| fact_id | 字段 |
|---|---|
| `rblx.fy2025.revenue` | 营业收入 |
| `rblx.fy2025.operating_loss` | 经营亏损 |
| `rblx.fy2025.operating_cash_flow` | 经营活动现金净流入 |
| `rblx.fy2025.depreciation_amortization` | 现金流量表折旧及摊销调整 |
| `rblx.fy2025.stock_compensation` | 股份支付费用现金流调整 |
| `rblx.fy2025.ppe_cash_acquisition` | 固定资产购置现金流 |
| `rblx.fy2025.intangible_cash_purchases` | 无形资产购买现金流 |
| `rblx.fy2025.ppe_non_cash_additions_disclosure` | 应付及其他负债中固定资产增加的非现金披露 |
| `rblx.fy2025.equipment_construction_prepayments` | 设备及在建工程预付款 |
| `rblx.fy2025.deferred_revenue_cash_flow_change` | 递延收入现金流调整 |
| `rblx.fy2025.cash_equivalents` | 现金及现金等价物 |
| `rblx.fy2025.short_term_investments` | 短期投资 |
| `rblx.fy2025.long_term_investments` | 长期投资 |
| `rblx.fy2025.long_term_debt_net` | 长期债务账面净额 |
| `rblx.fy2025.notes_2030_principal` | 2030年票据本金 |
| `rblx.fy2025.short_term_debt` | 流动债务本金 |
| `rblx.fy2025.notes_2030_accrued_interest` | 2030年票据应付利息 |
| `rblx.fy2025.lease_liabilities_current` | 流动经营租赁负债 |
| `rblx.fy2025.lease_liabilities_noncurrent` | 非流动经营租赁负债 |
| `rblx.fy2025.noncontrolling_interest_book` | 非控制权益账面余额 |
| `rblx.fy2025.class_a_shares_outstanding` | A类已发行及流通股数 |
| `rblx.fy2025.class_b_shares_outstanding` | B类已发行及流通股数 |
| `rblx.fy2025.total_shares_outstanding` | 普通股已发行及流通总数 |
| `rblx.fy2025.net_cash_income_tax` | 所得税净现金支付 |
| `rblx.fy2025.current_income_tax_provision` | 当期所得税费用 |
| `rblx.fy2025.income_tax_provision_total` | 当期及递延所得税费用合计 |
| `rblx.fy2025.domestic_pretax_loss` | 美国税前会计亏损 |
| `rblx.fy2025.foreign_pretax_income` | 境外税前会计利润 |
| `rblx.fy2025.nol_federal_indefinite` | 美国联邦不失效税损本金 |
| `rblx.fy2025.nol_federal_expiring` | 美国联邦有限期税损本金 |
| `rblx.fy2025.nol_state` | 美国州税损本金 |
| `rblx.fy2025.nol_foreign` | 境外税损本金 |
| `rblx.fy2025.nol_deferred_tax_asset` | 税损对应递延税资产 |
| `rblx.fy2025.deferred_compensation_plan_mutual_funds` | 员工递延报酬计划信托共同基金 |
