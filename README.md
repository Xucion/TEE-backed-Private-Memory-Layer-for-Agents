# Confidential Agent Memory Vault

本目录是独立的隐私长期记忆子项目，包含 Vault 服务、客户端 SDK、示例 Agent、安全信道、测试、文档和 Gramine 配置。

## 目录

```text
src/client/       客户端 SDK 与 CLI
src/common/       模拟安全信道
src/interface/    Vault socket API 与 attestation 验证
src/trusted/      密钥管理、加密存储、检索和 Vault server
src/untrusted/    记忆 Agent、FastAPI relay 和管理入口
tests/            Vault 与客户端测试
scripts/          调试脚本
docs/             设计与记忆生命周期文档
deployment/       Gramine 配置
vault_data/       per-user 加密记忆文件，不应提交
```

## 启动

在本目录执行：

```powershell
python -m pip install -r .\requirements.txt
python .\src\trusted\vault_server.py
```

另一个终端启动 Agent API：

```powershell
python -m uvicorn untrusted.api_server:app `
  --app-dir src `
  --host 127.0.0.1 `
  --port 8000
```

客户端：

```powershell
python .\src\client\chat_cli.py --user alice
```

配置参考 [`config/.env.example`](config/.env.example)，详细安全边界见 [`docs/DESIGN.md`](docs/DESIGN.md)。

## 测试

```powershell
python .\tests\test_memory_lifecycle.py
python .\tests\test_capability_security.py
python .\tests\test_agent_service_capability.py
python .\tests\test_client_provisioning.py
python .\tests\test_high_level_client.py
```
