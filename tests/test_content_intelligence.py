from __future__ import annotations

import zipfile

from content_intelligence import ContentExtractorRegistry, cloud_payload


def test_text_extraction_keeps_raw_text_out_of_persistent_record(tmp_path):
    path = tmp_path / "项目计划.txt"
    path.write_text("项目计划。里程碑将在本周完成。", encoding="utf-8")

    result = ContentExtractorRegistry(ocr_enabled=False).extract(str(path))

    assert "项目计划" in result.text
    assert result.category == "项目"
    assert "text" not in result.persistent_record()
    assert cloud_payload(result)["text_excerpt"] == result.text


def test_docx_openxml_extraction_without_office_installation(tmp_path):
    path = tmp_path / "meeting.docx"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr(
            "word/document.xml",
            '<w:document xmlns:w="urn:test"><w:body><w:p><w:t>会议纪要</w:t></w:p></w:body></w:document>',
        )

    result = ContentExtractorRegistry(ocr_enabled=False).extract(str(path))

    assert result.text == "会议纪要"
    assert result.category == "会议"
