# DCFEval

DCFEval 评估代理从空白工作簿建立现金流折现（DCF）模型的能力。1.2.0 版包含 12 道 [Harbor 任务](DCFEval/)，每道题给出原始财务披露、资料截止日和建模假设。代理从披露中提取历史数据，自行组织工作表和公式，将指定结果写入 `output.xlsx`，并在 `bindings.json` 中登记各项输入所在的单元格。

## 项目汇报

[打开交互式项目汇报](https://bread-lxy.github.io/DCFEval-delivery/)

## 任务

| 任务 | 财务机制 | 样题 |
| --- | --- | --- |
| G01–G03 | Microsoft 与 Amazon 的不同财年、持股平台估值和股份分配 | [G01](DCFEval/g01/instruction.md) |
| G04–G10 | Siemens 的工业与金融业务分开估值、独立税组、资本补充和股份分配 | [G09](DCFEval/g09/instruction.md) |
| G11–G12 | Moderna 与 Roblox 的亏损结转、年度抵扣上限和终值中的有限节税 | [G11](DCFEval/g11/instruction.md)、[G12](DCFEval/g12/instruction.md) |

## 架构与评分

**配置驱动的任务生成。** `config/` 定义估值条件，`data/` 保存原始披露、历史事实和出处。生成器按事实编号、期间和单位取数，核对文件哈希及公开日期，再组合已实现的财务规则。统一入口生成公开题目材料，以及分别供参考工作簿和评分器读取的规格。[生成入口](scripts/generate_tasks.py) · [来源说明](docs/sources.md)

**参考值与工作簿公式。** `dcfbench/` 的财务规则使用十进制数值计算各情景的期望结果。`scripts/workbook/` 根据同一份财务规格编写工作簿公式。Oracle 把参考工作簿送入与代理提交相同的评分流程，检查工作簿重算后能否得到期望结果。[架构说明](docs/architecture.md) · [参考工作簿代码](scripts/workbook/)

**基准与情景重算。** 评分器按 `bindings.json` 找到输入单元格，每个情景都在提交文件的一份独立副本上执行。LibreOffice 重算后，评分器检查指定输出及所有输入值，包括应保持不变的输入。例如，G01 同时改变 Microsoft 的现金余额和平台持股比例，检验两项变化是否正确传导到平台股权价值。所有必需情景通过时，任务获得 `reward=1.0`。[评分规则](docs/scoring.md) · [评分实现](dcfbench/evaluation.py)

**Harbor 任务隔离。** 每道题的 `environment/` 提供代理材料，`solution/` 保存参考解，`tests/` 携带评分器和私有验证合同 `verification.json`。评分在独立的无网络容器中运行，并将每个情景、每项字段的判定写入 `evaluation.json`。[Harbor 打包代码](dcfbench/harbor_tasks.py)

## 运行参考解

在仓库根目录使用 Python 3.12 和支持 Linux x86-64 容器的 Docker。

```powershell
python -m pip install "harbor==0.27.0"
python -m harbor.cli.main run -p DCFEval -a oracle --n-concurrent 2 --n-attempts 1 --max-retries 0
```

## 评测结果

- 参考解在 12 道任务上均获得 `reward=1.0`，通过全部 1,616 个题内情景。[Oracle 汇总](results/oracle_summary.json)
- `gpt-6.2-astra` 单次运行覆盖全部 12 道题，完整通过 6 道，记录了 6 次超时。[模型结果](results/model_results.md) · [失败分析](results/failure_analysis.md)

## 重建任务

安装 Node.js，并沿用上节的 Python 环境。前两条命令从已提交的任务包复制两份原始 PDF，生成结果写入新的 `generated/` 目录。

```powershell
Copy-Item -Recurse DCFEval/g11/environment/public/sources data/source_packets/moderna_fy2025
Copy-Item -Recurse DCFEval/g12/environment/public/sources data/source_packets/roblox_fy2025
python -m pip install -e ".[evaluation]"
python scripts/verify_sources.py
python scripts/generate_tasks.py prepare --output generated/prepared --commissions config/commissions.json --commissions config/tax_loss_commissions.json
python scripts/generate_tasks.py references --prepared generated/prepared --node (node -p process.execPath) --backend openpyxl
python scripts/generate_tasks.py package --prepared generated/prepared --output generated/DCFEval
```

[数据卡](DATASET_CARD.md) · [任务清单](results/task_manifest.json) · [任务生成说明](docs/task_generation.md) · [复现说明](docs/reproduction.md)
