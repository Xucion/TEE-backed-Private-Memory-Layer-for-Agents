import threading
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient

from interface.vault_api import VaultApiError
from trusted import vault_server
from untrusted import agent_runtime, api_server


@pytest.fixture
def chat(monkeypatch):
    service = agent_runtime.AgentService("redis://unused", "unused")
    service._redis = Mock()
    service._redis.get.return_value = None
    service._llm = Mock()
    service._llm.invoke.return_value = SimpleNamespace(content="OK")
    service.store_memory_background = Mock()
    monkeypatch.setattr(api_server.app.state, "agent_service", service, raising=False)
    # 不启动应用 lifespan，避免连接真实 Redis 和模型。
    client = TestClient(api_server.app)
    yield client, service
    client.close()


def test_no_vault_requires_explicit_choice(chat):
    client, service = chat
    message = {"session_id": "demo", "message": "hello"}
    assert client.post("/chat", json=message).status_code == 401
    assert client.post("/chat", json=dict(message, no_vault="false")).status_code == 422
    message["no_vault"] = True
    headers = {"X-Vault-Capability": "unexpected"}
    assert client.post("/chat", json=message, headers=headers).status_code == 400
    service._redis.get.assert_not_called()
    response = client.post("/chat", json=message)
    assert response.json() == {"reply": "OK", "memory_context_used": False}
    service._llm.invoke.assert_called_once()
    service.store_memory_background.assert_not_called()


def test_vault_rejections_do_not_reach_history_or_model(chat, monkeypatch):
    client, service = chat
    message = {"session_id": "demo", "message": "hello"}
    token = "c" * 43
    headers = {"X-Vault-Capability": token}
    monkeypatch.setattr(vault_server, "_CAPABILITIES", {
        token: {"user_id": "alice", "expires_at": float("inf"), "scopes": {"store"}}
    })
    with vault_server.ThreadedVaultServer(("127.0.0.1", 0), vault_server.VaultRequestHandler) as server:
        monkeypatch.setenv("VAULT_HOST", "127.0.0.1")
        monkeypatch.setenv("VAULT_PORT", str(server.server_address[1]))
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            denied = client.post("/chat", json=message, headers=headers)
            assert denied.status_code == 403 and denied.json()["detail"] == "insufficient_scope"
            vault_server._CAPABILITIES[token]["expires_at"] = 0
            expired = client.post("/chat", json=message, headers=headers)
            assert expired.status_code == 401 and expired.json()["detail"] == "invalid_capability"
        finally:
            server.shutdown()
            thread.join()
    monkeypatch.setattr(agent_runtime, "retrieve_context_with_capability",
                        Mock(side_effect=VaultApiError("unavailable")))
    assert client.post("/chat", json=message, headers=headers).status_code == 503
    service._redis.get.assert_not_called()
    service._redis.setex.assert_not_called()
    service._llm.invoke.assert_not_called()
    service.store_memory_background.assert_not_called()


def test_empty_retrieval_is_successful(chat, monkeypatch):
    client, service = chat
    monkeypatch.setattr(agent_runtime, "retrieve_context_with_capability", Mock(return_value=""))
    response = client.post("/chat", json={"session_id": "s", "message": "hello"},
                           headers={"X-Vault-Capability": "a" * 43})
    assert response.json() == {"reply": "OK", "memory_context_used": False}
    service.store_memory_background.assert_called_once_with("a" * 43, "hello")
