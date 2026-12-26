import asyncio

import pytest

from stacklens import assistant


def evidence():
    return [{"id": "E1", "path": "a.py", "line": 1, "end": 1, "snippet": "def f(): pass"}]


@pytest.mark.parametrize("data", [None, [], {"claims": None}, {"claims": "not a list"}, {}])
def test_invalid_claim_envelope(data):
    with pytest.raises(TypeError):
        assistant.validate(data, evidence())


def test_mixed_claims_keep_only_valid_references():
    result = assistant.validate(
        {
            "claims": [
                None,
                "text",
                {"text": "bad", "refs": [["E1"]]},
                {"text": "unknown", "refs": ["E2"]},
                {"text": "good", "refs": ["E1", "E1"]},
            ]
        },
        evidence(),
    )
    assert result == [{"text": "good", "citations": evidence()}]


def enable_local(monkeypatch):
    monkeypatch.setenv("STACKLENS_PROVIDER", "ollama")
    monkeypatch.setenv("STACKLENS_MODEL", "test-model")

    async def tags(self, url):
        return assistant.httpx.Response(
            200,
            request=assistant.httpx.Request("GET", url),
            json={"models": [{"name": "test-model:latest", "size": 1234}]},
        )

    monkeypatch.setattr(assistant.httpx.AsyncClient, "get", tags)


def test_invalid_configuration_is_bounded(monkeypatch):
    monkeypatch.setenv("STACKLENS_CONTEXT", "invalid")
    assert assistant.config()["budget"] == 3500
    monkeypatch.setenv("STACKLENS_CONTEXT", "-10")
    assert assistant.config()["budget"] == 500


def test_preflight_disconnect_does_not_send(monkeypatch):
    enable_local(monkeypatch)

    async def unexpected(*args, **kwargs):
        pytest.fail("request should not start after disconnect")

    async def disconnected():
        return True

    monkeypatch.setattr(assistant.httpx.AsyncClient, "post", unexpected)
    assert asyncio.run(assistant.generate("query", {"evidence": evidence()}, True, disconnected)) == []


def test_disconnect_waits_for_request_cleanup(monkeypatch):
    enable_local(monkeypatch)

    async def run():
        started = asyncio.Event()
        cleaned = asyncio.Event()

        async def post(*args, **kwargs):
            started.set()
            try:
                await asyncio.sleep(60)
            finally:
                await asyncio.sleep(0)
                cleaned.set()

        async def disconnected():
            return started.is_set()

        monkeypatch.setattr(assistant.httpx.AsyncClient, "post", post)
        answer = await assistant.generate("query", {"evidence": evidence()}, True, disconnected)
        assert answer == []
        assert cleaned.is_set()

    asyncio.run(run())


def test_provider_format_error_is_generic(monkeypatch):
    from httpx import Request, Response

    enable_local(monkeypatch)

    async def post(self, url, headers, json):
        assert url == assistant.TARGETS["ollama"]
        return Response(
            200,
            request=Request("POST", url),
            json={"message": {"content": '{"claims":null,"private":"not for clients"}'}},
        )

    monkeypatch.setattr(assistant.httpx.AsyncClient, "post", post)
    with pytest.raises(ValueError, match="Provider failed or returned invalid evidence format"):
        asyncio.run(assistant.generate("query", {"evidence": evidence()}, True, None))
