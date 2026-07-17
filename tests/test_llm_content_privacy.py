from app.llm.llm_router import LLMRouter


class _Client:
    def chat_completion(self, *, messages, model=None):
        return "文档"


class _StructuredClient:
    def __init__(self, response):
        self.response = response

    def chat_completion(self, *, messages, model=None):
        return self.response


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


def test_llm_returns_explainable_structured_result():
    client = _StructuredClient('{"folder":"论文","reason":"正文包含研究方法与参考文献","confidence":88}')
    router = LLMRouter(client)
    try:
        result = router.classify_file_details("study.pdf", ["论文"], content_excerpt="研究方法")
        assert result == {
            "ok": True,
            "folder": "论文",
            "reason": "正文包含研究方法与参考文献",
            "confidence": 88,
            "evidence_scope": "文件名与正文片段",
        }
    finally:
        router.close()


def test_llm_rejects_folder_outside_candidates():
    client = _StructuredClient('{"folder":"臆造目录","reason":"猜测","confidence":99}')
    router = LLMRouter(client)
    try:
        result = router.classify_file_details("study.pdf", ["论文"])
        assert not result["ok"]
        assert result["folder"] == "混沌收集箱"
        assert result["confidence"] == 0
    finally:
        router.close()
