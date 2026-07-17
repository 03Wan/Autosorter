from app.llm.llm_router import LLMRouter


class _Client:
    def chat_completion(self, *, messages, model=None):
        return "文档"


def test_llm_prompt_omits_content_by_default():
    router = LLMRouter(_Client())
    try:
        prompt = router._build_messages("report.pdf", ["文档"])[1]["content"]
        assert "本地提取片段" not in prompt
    finally:
        router.close()


def test_llm_prompt_caps_explicit_excerpt_at_12000_characters():
    router = LLMRouter(_Client())
    try:
        prompt = router._build_messages("report.pdf", ["文档"], "x" * 20_000)[1]["content"]
        assert "x" * 12_000 in prompt
        assert "x" * 12_001 not in prompt
    finally:
        router.close()
