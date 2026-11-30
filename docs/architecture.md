# 架构

## 运行层

`DCFEval/` 是交付给 Harbor 的自包含任务包。每个任务包含候选环境、参考解和独立验证环境，验证环境携带所需的财务模块副本，避免运行时读取仓库外代码。

## 代码层

`dcfbench/` 按职责组织：

- `model.py`、`financial_policies.py`、`tax_losses.py`、`discounting.py` 和 `equity_bridge.py` 实现财务规则；
- `calibration.py`、`valuation.py` 和对应 IO 模块连接经济条件与计算结果；
- `source_catalog.py`、`source_packet_io.py` 和 `edgar_facts.py` 读取带哈希和期间约束的来源包；
- `task_generation.py`、`task_build.py` 和 `task_packaging.py` 生成材料、参考解和 Harbor 任务；
- `native_workbook.py`、`workbook_bindings.py`、`workbook_scoring.py` 和 `evaluation.py` 检查工作簿、输入变化和评分；
- `harbor_tasks.py` 与 `harbor_verifier.py` 负责任务目录和 Harbor 接口。

财务规则不读取工作簿，评分器不重新推导参考模型，Harbor 适配不实现财务政策。

## 数据层

`data/source_packets/` 保存原始文件、事实和来源清单；`data/provenance/` 保存需要跨来源复核的定位信息。生成器只从这些目录和 `config/` 读取输入。
