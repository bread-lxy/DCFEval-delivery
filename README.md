## 项目汇报

[打开交互式项目汇报](https://bread-lxy.github.io/DCFEval-delivery/)

# DCFEval

DCFEval 是一套使用 Harbor 运行的现金流折现（DCF）工作簿评测集。每道任务要求代理从空白工作簿开始，阅读随附的原始披露和客户条件，建立可重算的估值模型，并交付 `output.xlsx` 与 `bindings.json`。

## 内容

当前版本包含 12 道任务，目录位于 `DCFEval/g01` 至 `DCFEval/g12`。任务覆盖：

- 多公司经营现金流预测、营运资本和资本投入；
- WACC、实际日期折现和终值；
- 多业务持股平台、权益请求权和母公司调整；
- 金融业务的所需资本与分配；
- 年度亏损、税损抵扣上限、剩余税损和终值节税。

每道任务包含 `instruction.md`、`task.toml`、`environment/`、`solution/` 和 `tests/`。候选环境只提供原始披露、客户条件和输出规范，不提供参考工作簿或公式骨架。

## 运行 Oracle

安装 Harbor 0.27.0，并确保 Docker 可用：

```powershell
python -m harbor.cli.main run -p ./DCFEval -a oracle --n-concurrent 2 --n-attempts 1 --max-retries 0
```

Oracle 结果摘要保存在 `results/oracle_summary.json`。当前固定任务包的记录为 12/12 reward=1.0、1,616 个条件和 593,652 个检查位置通过，错误和重试均为零。

## 重新生成任务

任务生成使用仓库内的 `config/`、`data/source_packets/` 和 `data/provenance/`。不需要原电脑路径、D 盘目录或运行时缓存。

```powershell
python -m pip install -e ".[tasks,evaluation]"
python scripts/generate_tasks.py prepare --output ./generated/prepared
python scripts/generate_tasks.py references --prepared ./generated/prepared --node node --backend openpyxl
python scripts/generate_tasks.py package --prepared ./generated/prepared --output ./generated/DCFEval
```

详细步骤见：

- [架构](docs/architecture.md)
- [任务生成](docs/task_generation.md)
- [评分规则](docs/scoring.md)
- [复现说明](docs/reproduction.md)
- [来源与数据](docs/sources.md)

## 结果

- [任务清单](results/task_manifest.json)
- [Oracle 汇总](results/oracle_summary.json)
- [模型结果](results/model_results.md)
- [失败分析](results/failure_analysis.md)

模型结果描述固定版本、模型和运行资源条件，不代表所有模型或所有运行条件下的总体性能。

