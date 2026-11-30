# Python与LibreOffice公共构建文件

`runtime/`仅包含公开软件构建材料。它不含财务条件、参考模型、候选答案、隐藏测试或凭据。Harbor包装器把选定材料复制到候选和验证两个构建上下文；两个容器各自安装并运行软件。

基础镜像固定为Ubuntu 24.04的`linux/amd64` manifest：

```text
docker.io/library/ubuntu@sha256:9a04f13b3f80ef056361e30868593b1cfd2279fe19e4081cb93a90bf56819d6a
```

APT源固定为`https://snapshot.ubuntu.com/ubuntu/20261126T000000Z`，使用`noble`、`noble-updates`和`noble-security`，由Ubuntu存档密钥验证签名。依赖在构建时安装，包括Python3、UNO接口、openpyxl、LibreOffice Calc和PDF文本提取工具。使用`python3`命令；构建文件没有保证存在`python`别名。

Ubuntu精简镜像没有HTTPS CA证书包。`vendor/`归档的官方`ca-certificates_20240203_all.deb`以固定SHA256检查，`dpkg-deb`读取其证书供APT初次HTTPS连接使用；随后APT正常安装证书包及其依赖。来源和取得时间见[原件清单](runtime/vendor/source_manifest.json)。构建保留软件自身许可证，不改变其许可。

调用包装器时明确选择以下文件，保持这里列出的目标路径：

```text
install.sh
ubuntu.sources
vendor/ca-certificates_20240203_all.deb
vendor/source_manifest.json
```

将`runtime_build_script`设为`install.sh`。不需要把本目录的独立构建`Dockerfile`再次放入`runtime_files`，包装器会生成对应Dockerfile。它也不要求发布自建镜像；本地镜像ID不能自动当作registry仓库摘要用于其他机器的`FROM`。

安装结束后，镜像内`/opt/dcfeval-runtime/build-record/`记录软件包版本、Python／LibreOffice版本、模块导入结果以及关键可执行文件摘要。使用 Harbor 运行任务时，构建日志和任务验证结果提供运行证据。

候选工作簿需要由财务验证器独立检查文件类型、宏和外部链接，并在LibreOffice中禁用相应行为。公共构建文件只提供工具，不实现这些检查或任何评分规则。
