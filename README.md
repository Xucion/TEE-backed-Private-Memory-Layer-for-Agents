# TEE-backed Private Memory Layer for Agents

面向对话 Agent 的长期记忆原型。Vault 按用户加密保存记忆，完成向量检索、去重、冲突替换和过期处理。Agent 使用有时限和权限范围的凭证（capability）访问 Vault。对于高敏感记忆，Vault 只返回类别提示。

**安全边界**　TEE 是设计目标。目前使用模拟远程证明和 Gramine Direct，尚未实现 SGX 硬件隔离或 RA-TLS。聊天、记忆抽取和向量化会向 DashScope 发送相关文本。默认 HTTP 和本地 socket 适用于本机开发。详见[安全设计](docs/DESIGN.md)。

## 本机启动

建议使用 Python 3.11。在仓库根目录创建并激活虚拟环境，安装 [requirements.txt](requirements.txt) 中的依赖。启动 Redis，按 [config/.env.example](config/.env.example) 为 Vault 和 Agent 进程设置环境变量，尤其是 `DASHSCOPE_API_KEY`。程序不会自动加载此示例文件。

在三个终端中分别运行以下命令，每个终端都使用同一虚拟环境。

```bash
# 1. Vault，默认监听 127.0.0.1:8765
python src/trusted/vault_server.py

# 2. Agent API，默认连接 redis://127.0.0.1:6379/0
python -m uvicorn untrusted.api_server:app --app-dir src --host 127.0.0.1 --port 8000

# 3. 交互客户端
python src/client/chat_cli.py --user alice
```

客户端会复用 `~/.config/confidential-agent-memory-vault/keys/alice.key`，也可用 `--key-file` 指定已有密钥。改名后保留原密钥路径。默认记忆目录是仓库下的 `vault_data/`，可用 `VAULT_DATA_DIR` 指向已有目录。读取旧记忆需要相同的用户 ID 和密钥。

## 聊天模式与错误处理

默认启用长期记忆。客户端在凭证即将过期时主动刷新。检索成功但没有匹配项时，正常回答，`memory_context_used` 为 `false`。

```bash
# 显式跳过 Vault，仍使用 Redis 短期历史和聊天模型
python src/client/chat_cli.py --user alice --no-vault

# 将单次 HTTP 请求的超时从默认 30 秒调整为 60 秒
python src/client/chat_cli.py --user alice --timeout 60
```

SDK 使用 `ConfidentialAgentClient("alice", no_vault=True)` 显式关闭长期记忆。原先单独传入 `allow_no_vault=True` 的调用会收到迁移提示。超时可用 `timeout_seconds` 设置为有限正数，适用于握手、密钥注入和聊天的每次 HTTP 请求，不是整轮对话的总时限。

直接调用 `POST /chat` 时，请求体包含 `session_id` 和 `message`。默认须提供 `X-Vault-Capability`。无记忆模式必须在 JSON 中显式设置 `"no_vault": true` 并省略该请求头。同时提供两者返回 HTTP 400。无记忆模式请使用独立、随机的会话 ID。

| 情况 | HTTP 响应 | SDK 行为 |
| --- | --- | --- |
| 未提供所需凭证 | 401 `missing_capability` | 报错 |
| 凭证无效或过期 | 401 `invalid_capability` | 重新申请凭证，最多重发一次 |
| 凭证权限不足 | 403 `insufficient_scope` | 报错 |
| Vault 检索失败 | 503 | 报错 |
| 聊天模型调用失败 | 502 | 报错 |

检索失败时，服务不会读取对话历史、调用聊天模型或安排后台写入。客户端超时后不会自动重发，服务端可能已收到消息。启动升级后的服务时请同步更新 Vault、Agent 和 SDK。

## 测试与设计

在虚拟环境中安装 [requirements-dev.txt](requirements-dev.txt) 的依赖后运行 `python -m pytest -q`。测试使用本机临时端口和模拟模型，无需真实 API 密钥或 Redis 服务。

- [安全设计与协议边界](docs/DESIGN.md)
- [记忆结构与生命周期](docs/MEMORY_SCHEMA.md)
- [Gramine Direct 运行说明](deployment/gramine/README.md)
