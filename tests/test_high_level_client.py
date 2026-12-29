import io
import json
import sys
import tempfile
import urllib.error
from unittest.mock import Mock, patch
from pathlib import Path

from cryptography.fernet import Fernet


PROJECT_ROOT = Path(__file__).resolve().parents[1]
SOURCE_ROOT = PROJECT_ROOT / "src"
if str(SOURCE_ROOT) not in sys.path:
    sys.path.insert(0, str(SOURCE_ROOT))


from client.agent_client import (
    InvalidCapabilityError,
    AgentClientError,
    ConfidentialAgentClient,
)
from client.vault_client import ProvisionedVaultAccess, VaultClientError


class FakeProvisioningClient:
    def __init__(self) -> None:
        """初始化当前对象。"""
        self.calls = 0

    def provision(self, user_id: str, user_key: bytes) -> ProvisionedVaultAccess:
        """注入当前函数的核心逻辑。"""
        self.calls += 1
        return ProvisionedVaultAccess(
            user_id=user_id,
            user_key=user_key,
            capability=f"capability-{self.calls}",
            expires_in=3600,
        )


class FailingProvisioningClient:
    def provision(self, user_id: str, user_key: bytes) -> ProvisionedVaultAccess:
        """注入当前函数的核心逻辑。"""
        raise VaultClientError("vault unavailable")


class UnexpectedProvisioningClient:
    def provision(self, user_id: str, user_key: bytes) -> ProvisionedVaultAccess:
        """显式无 vault 模式尝试 provisioning 时使测试失败。"""
        raise AssertionError("explicit no-vault mode attempted provisioning")


def _assert(condition: bool, message: str) -> None:
    """在测试中断言条件成立。"""
    if not condition:
        raise AssertionError(message)


def test_high_level_client() -> None:
    """验证 high_level_client 的行为符合预期。"""
    with tempfile.TemporaryDirectory() as temp_dir:
        key_file = Path(temp_dir) / "alice.key"
        client = ConfidentialAgentClient(
            user_id="alice",
            api_base_url="http://unused",
            session_id="conversation-1",
            key_file=key_file,
        )
        fake_provisioning = FakeProvisioningClient()
        client._provisioning_client = fake_provisioning

        seen_capabilities: list[str] = []

        def successful_post(path, payload, headers=None):
            """模拟成功的测试响应。"""
            seen_capabilities.append(headers["X-Vault-Capability"])
            return {"reply": f"收到: {payload['message']}"}

        client._post_json = successful_post
        reply = client.chat("你好")

        _assert(reply == "收到: 你好", "unexpected chat reply")
        _assert(fake_provisioning.calls == 1, "client did not provision once")
        _assert(key_file.exists(), "client did not persist user key")
        _assert(key_file.read_bytes().strip() == client.user_key, "wrong persisted key")
        _assert(seen_capabilities == ["capability-1"], "wrong capability")

        second_client = ConfidentialAgentClient(
            user_id="alice",
            api_base_url="http://unused",
            key_file=key_file,
        )
        _assert(second_client.user_key == client.user_key, "saved key was not reused")
        Fernet(second_client.user_key)

        attempts = 0

        def retrying_post(path, payload, headers=None):
            """模拟需要重试的测试响应。"""
            nonlocal attempts
            attempts += 1
            if attempts == 1:
                raise InvalidCapabilityError("capability expired")
            seen_capabilities.append(headers["X-Vault-Capability"])
            return {"reply": "刷新成功"}

        client._post_json = retrying_post
        reply = client.chat("再试一次")
        _assert(reply == "刷新成功", "client did not retry chat")
        _assert(fake_provisioning.calls == 2, "client did not refresh capability")
        _assert(seen_capabilities[-1] == "capability-2", "refreshed capability not used")

        print("high-level client OK")


def test_provision_failure_does_not_send_chat() -> None:
    client = ConfidentialAgentClient("alice", user_key=Fernet.generate_key())
    client._provisioning_client = FailingProvisioningClient()
    client._post_json = Mock()
    try:
        client.chat("你好")
    except AgentClientError:
        client._post_json.assert_not_called()
        assert not client._no_vault_mode
    else:
        raise AssertionError("provisioning failure silently disabled memory")


def test_only_invalid_capability_retries_once() -> None:
    for status, detail, expected in [
        (401, "invalid_capability", 2),
        (401, "missing_capability", 1),
        (403, "insufficient_scope", 1),
        (503, "unavailable", 1),
    ]:
        client = ConfidentialAgentClient("alice", user_key=Fernet.generate_key())
        provisioner = FakeProvisioningClient()
        client._provisioning_client = provisioner

        def fail(*args, **kwargs):
            body = json.dumps({"detail": detail}).encode()
            raise urllib.error.HTTPError("http://unused", status, "", {}, io.BytesIO(body))

        with patch("urllib.request.urlopen", side_effect=fail) as post:
            try:
                client.chat("你好")
            except AgentClientError as exc:
                assert isinstance(exc, InvalidCapabilityError) == (expected == 2)
            else:
                raise AssertionError("failed HTTP request did not raise")
            assert post.call_count == provisioner.calls == expected
            assert not client._no_vault_mode


def test_high_level_client_explicit_no_vault_skips_provisioning() -> None:
    """显式无 vault 模式不应探测 provisioning 端点。"""
    with tempfile.TemporaryDirectory() as temp_dir:
        key_file = Path(temp_dir) / "alice.key"
        client = ConfidentialAgentClient(
            user_id="alice",
            api_base_url="http://unused",
            session_id="conversation-explicit-no-vault",
            key_file=key_file,
            no_vault=True,
        )
        client._provisioning_client = UnexpectedProvisioningClient()
        client._post_json = Mock(return_value={"reply": "普通聊天"})

        reply = client.chat("你好")

        assert client._post_json.call_args.args[1]["no_vault"] is True
        assert client._post_json.call_args.args[2] == {}
        _assert(reply == "普通聊天", "explicit no-vault chat failed")
        _assert(client._access is None, "explicit no-vault mode created vault access")
        _assert(not key_file.exists(), "explicit no-vault mode created a key file")


def test_high_level_client_reports_timeout_separately() -> None:
    """HTTP 读取超时不应被报告为连接失败。"""
    for timeout in (30.0, 2.5):
        options = {} if timeout == 30 else {"timeout_seconds": timeout}
        client = ConfidentialAgentClient("alice", user_key=Fernet.generate_key(), **options)
        client._provisioning_client = FakeProvisioningClient()
        with patch("urllib.request.urlopen", side_effect=urllib.error.URLError(TimeoutError())) as post:
            try:
                client.chat("你好")
            except AgentClientError as exc:
                assert "请求超时" in str(exc) and f"{timeout:g} 秒" in str(exc)
            else:
                raise AssertionError("timeout did not raise AgentClientError")
            assert post.call_count == 1 and post.call_args.kwargs["timeout"] == timeout
            assert client._provisioning_client.calls == 1


if __name__ == "__main__":
    test_high_level_client()
    test_provision_failure_does_not_send_chat()
    test_only_invalid_capability_retries_once()
    test_high_level_client_explicit_no_vault_skips_provisioning()
    test_high_level_client_reports_timeout_separately()
