# 任务生成

统一入口是 `scripts/generate_tasks.py`，包含三个命令：

- `prepare`：读取委托配置和来源包，生成公开材料、私有验证合同和生成清单；
- `references`：依据同一份经济规格生成参考工作簿和绑定文件；
- `package`：将准备好的材料打包为 Harbor 任务。

配置文件位于 `config/commissions.json` 和 `config/tax_loss_commissions.json`。来源包由 `data/source_packets/` 提供，生成器按事实 ID、期间、单位和来源哈希精确读取，不使用模糊匹配或最新值回退。

新增委托应复用已有财务政策和来源接口。任务生成不能把参考工作簿、公式计划或答案写入候选公开材料。
