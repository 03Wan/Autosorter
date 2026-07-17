from __future__ import annotations

import pytest

from app.llm.llm_router import LLMConfig, OpenAICompatibleClient


@pytest.mark.parametrize(
    "url",
    [
        "http://api.example.com/v1",
        "https://user:password@api.example.com/v1",
        "not-a-url",
    ],
)
def test_llm_client_rejects_unsafe_base_urls(url):
    with pytest.raises(ValueError):
        OpenAICompatibleClient(LLMConfig(base_url=url, api_key="secret"))


def test_llm_client_accepts_https_base_url():
    client = OpenAICompatibleClient(LLMConfig(base_url="https://api.example.com/v1", api_key="secret"))
    assert client.chat_completions_url == "https://api.example.com/v1/chat/completions"
