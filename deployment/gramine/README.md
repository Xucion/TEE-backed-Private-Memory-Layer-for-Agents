# Gramine Direct

Gramine Direct 只验证兼容性，不提供 SGX 硬件隔离。模板包含示例机器的 Python 3.12 和虚拟环境路径，运行前请按本机环境调整入口、挂载和 `PYTHONPATH`。仓库改名或移动后，请在新目录重新生成 manifest。

```bash
export DASHSCOPE_API_KEY="your_dashscope_api_key"

gramine-manifest \
  -Dproject_dir="$PWD" \
  deployment/gramine/vault.manifest.template \
  deployment/gramine/vault.manifest

gramine-direct deployment/gramine/vault
```

生成的 `vault.manifest` 可能包含展开后的环境变量，因此已加入
`.gitignore`，不应提交或公开。

当前 manifest 将项目挂载到 `/project`，Python 包根目录为
`/project/src`，Vault 入口为 `/project/src/trusted/vault_server.py`。
