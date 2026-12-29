"""离线测试不依赖真实 DashScope 凭据或用户记忆目录。"""

import os


# DashScopeEmbeddings 在导入时检查配置，测试不会调用外部模型。
os.environ["DASHSCOPE_API_KEY"] = "offline-test-only"
