# Memory Vault 协作说明

- 本仓库只负责长期记忆 Vault、客户端 SDK、Agent、安全信道和部署配置。
- 不要引入微信导出、微信报告或 `WeChatDataAnalysis` 依赖。
- 不要提交 `.env`、用户密钥、`vault_data/` 或生成的 Gramine manifest。
- quote、attestation 和 secure channel 当前均为开发原型，不应描述为真实 SGX 安全保证。
- 修改前优先阅读现有实现，保持最小范围变更，并运行与改动相关的测试。
- 不要自动安装依赖；依赖变化记录在 `requirements.txt` 或文档中。
