import io
import sys
from pathlib import Path
from urllib import error

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import llm  # noqa: E402


@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    for k in ["LLM_PROVIDER", "LLM_API_KEY", "LLM_MODEL", "LLM_BASE_URL", "OLLAMA_MODEL"]:
        monkeypatch.delenv(k, raising=False)


def test_default_is_local_ollama():
    assert llm.provider() == "ollama"
    assert llm.configured()
    assert "local Ollama" in llm.describe()


def test_hosted_needs_key_and_model(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "openai")
    assert not llm.configured()
    monkeypatch.setenv("LLM_API_KEY", "k")
    monkeypatch.setenv("LLM_MODEL", "some-model")
    assert llm.configured()
    assert llm.describe() == "some-model (hosted API)"


def test_hosted_call_sends_bearer_key_and_reads_reply(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "openai")
    monkeypatch.setenv("LLM_API_KEY", "secret")
    monkeypatch.setenv("LLM_MODEL", "m")
    seen = {}

    def fake_post(url, body, headers, timeout):
        seen.update(url=url, auth=headers["Authorization"], model=body["model"])
        return {"choices": [{"message": {"content": "hello"}}]}

    monkeypatch.setattr(llm, "_post", fake_post)
    assert llm.chat([{"role": "user", "content": "hi"}]) == "hello"
    assert seen["url"].endswith("/chat/completions")
    assert seen["auth"] == "Bearer secret" and seen["model"] == "m"


def test_rate_limit_is_retried(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "openai")
    monkeypatch.setenv("LLM_API_KEY", "k")
    monkeypatch.setenv("LLM_MODEL", "m")
    monkeypatch.setattr(llm.time, "sleep", lambda s: None)
    calls = []

    def fake_post(url, body, headers, timeout):
        calls.append(1)
        if len(calls) < 3:
            raise error.HTTPError(url, 429, "slow down", {"retry-after": "1"}, io.BytesIO(b""))
        return {"choices": [{"message": {"content": "ok"}}]}

    monkeypatch.setattr(llm, "_post", fake_post)
    assert llm.chat([{"role": "user", "content": "x"}]) == "ok"
    assert len(calls) == 3


def test_other_http_errors_become_llm_error(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "openai")
    monkeypatch.setenv("LLM_API_KEY", "k")
    monkeypatch.setenv("LLM_MODEL", "m")

    def fake_post(url, body, headers, timeout):
        raise error.HTTPError(url, 401, "no", {}, io.BytesIO(b'{"error":"bad key"}'))

    monkeypatch.setattr(llm, "_post", fake_post)
    with pytest.raises(llm.LLMError) as e:
        llm.chat([{"role": "user", "content": "x"}])
    assert "401" in str(e.value)
    assert isinstance(e.value, OSError)       # callers that catch OSError keep working
