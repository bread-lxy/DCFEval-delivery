# Python验证依赖与Harbor构建配方

[harbor_runtime_recipe.json](harbor_runtime_recipe.json)列出18个明确的公开文件、目标路径和SHA256，可映射成`HarborEnvironment.runtime_files`中的`TaskFile`。使用其中固定的官方Ubuntu镜像摘要，`runtime_build_script`设为`install_all.sh`。任务原件、财务参考、评分代码和标准工作簿均不属于此配方。

`install_all.sh`先运行固定Ubuntu快照的基础依赖安装，再将`pydantic/`目录复制到`/opt/dcfeval-pydantic`，安装本地wheel。所有下载发生在构建阶段；Python包安装使用`--no-index --no-deps --require-hashes`，安装后运行`pip check`。虚拟环境启用系统site-packages，使Ubuntu提供的UNO和openpyxl可以与固定Python包共同使用。

可信测试明确调用`/opt/dcfeval-venv/bin/python`。组合Harbor Dockerfile不依赖额外的PATH修改。LibreOffice位置为`/usr/bin/libreoffice`。私有评分代码须由调用方加入独立验证镜像的`/tests`，不能加入公开runtime或从候选目录导入。

固定包包括Pydantic 2.12.5、jsonschema 4.23.0及其解析得到的依赖，共10个wheel；完整版本、官方PyPI地址、上传时间和SHA见[source_manifest.json](runtime_pydantic/source_manifest.json)，安装约束见[requirements.lock](runtime_pydantic/requirements.lock)。jsonschema版本采用本项目已有开发环境的4.23.0，满足项目声明的版本范围。安装时不再解析浮动依赖。

固定运行时文件可在具备 Docker 的环境中按本目录配方重新构建。

运行时配方使用固定 wheel 和哈希；完整安装结果由 Harbor 构建日志提供。

基础安装、Python 依赖和 LibreOffice 组合由 Harbor 任务环境在运行时构建。仓库保留构建所需文件和哈希清单，不依赖本机镜像或缓存。
