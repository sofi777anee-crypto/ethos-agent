from types import SimpleNamespace

from agent.turn_api_call import _should_stream


def _agent(*, base_url: str, disable: bool = False):
    return SimpleNamespace(
        _disable_streaming=disable,
        base_url=base_url,
        provider="custom",
        _has_stream_consumers=lambda: True,
        client=object(),
    )


def test_manus_proxy_uses_non_streaming_fallback():
    assert _should_stream(_agent(base_url="https://api.manus.im/api/llm-proxy/v1")) is False


def test_other_openai_compatible_endpoints_keep_streaming():
    assert _should_stream(_agent(base_url="https://api.example.test/v1")) is True


def test_explicit_model_streaming_disable_still_wins():
    assert _should_stream(_agent(base_url="https://api.example.test/v1", disable=True)) is False
