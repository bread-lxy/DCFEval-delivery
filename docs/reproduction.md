# 复现说明

## 环境

需要 Python 3.12、Node.js、Docker、LibreOffice 和 Harbor 0.27.0。Python 依赖锁文件位于 `environment/runtime_pydantic/requirements.lock`，任务运行时文件位于各任务目录和 `environment/`。

## 本地检查

```powershell
python -m pip install -e ".[tasks,evaluation]"
python -m pytest -q
```

## 参考验证

```powershell
python -m harbor.cli.main run -p ./DCFEval -a oracle --n-concurrent 2 --n-attempts 1 --max-retries 0
```

## 重新生成

先执行 `scripts/generate_tasks.py prepare`，再执行 `references` 和 `package`。生成目录应位于仓库之外，避免覆盖已提交任务。生成完成后，使用 Harbor Oracle 验证新目录。

所有命令都从仓库根目录执行，路径使用相对路径。仓库不依赖 D 盘目录、用户目录、未提交文件或本地运行缓存。
