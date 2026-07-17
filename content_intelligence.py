from __future__ import annotations

import hashlib
import io
import json
import logging
import mimetypes
import os
import re
import zipfile
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Callable, Protocol
from xml.etree import ElementTree


MAX_FILE_BYTES = 100 * 1024 * 1024
MAX_DOCUMENT_PAGES = 200
MAX_OCR_PAGES = 30
MAX_SPREADSHEET_CELLS = 100_000
MAX_TEXT_CHARS = 200_000
IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".bmp", ".webp", ".tif", ".tiff"}
TEXT_SUFFIXES = {".txt", ".md", ".csv", ".tsv", ".json", ".xml", ".yaml", ".yml", ".ini", ".toml"}
OPENXML_SUFFIXES = {".docx", ".xlsx", ".pptx"}


@dataclass
class ExtractionResult:
    path: str
    fingerprint: str
    size: int
    modified_ns: int
    mime_type: str
    text: str = field(repr=False, default="")
    language: str = "unknown"
    labels: list[str] = field(default_factory=list)
    summary: str = ""
    category: str = "其他"
    confidence: int = 0
    partial: bool = False
    error: str = ""
    extractor_version: str = "2.0"

    def persistent_record(self) -> dict:
        """Return the privacy-safe subset; raw extracted text is intentionally omitted."""
        data = asdict(self)
        data.pop("text", None)
        return data


class Extractor(Protocol):
    def __call__(self, path: Path) -> tuple[str, bool]: ...


class ContentExtractorRegistry:
    """Local-first extraction registry with bounded resource use."""

    def __init__(self, *, ocr_enabled: bool = True) -> None:
        self.ocr_enabled = ocr_enabled
        self._extractors: dict[str, Extractor] = {}
        for suffix in TEXT_SUFFIXES:
            self._extractors[suffix] = self._extract_text_file
        for suffix in OPENXML_SUFFIXES:
            self._extractors[suffix] = self._extract_openxml
        self._extractors[".pdf"] = self._extract_pdf
        for suffix in IMAGE_SUFFIXES:
            self._extractors[suffix] = self._extract_image

    def register(self, suffix: str, extractor: Extractor) -> None:
        key = suffix.lower()
        self._extractors[key if key.startswith(".") else f".{key}"] = extractor

    def extract(self, file_path: str) -> ExtractionResult:
        path = Path(file_path)
        try:
            stat = path.stat()
            if not path.is_file():
                raise ValueError("不是可分析文件")
            fingerprint = self._fingerprint(path, stat.st_size, stat.st_mtime_ns)
            mime_type = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
            if stat.st_size > MAX_FILE_BYTES:
                return ExtractionResult(
                    str(path), fingerprint, stat.st_size, stat.st_mtime_ns, mime_type,
                    partial=True, error="文件超过 100 MB，仅保留元数据",
                )
            extractor = self._extractors.get(path.suffix.lower())
            text, partial = extractor(path) if extractor else ("", False)
            text = self._clean_text(text)[:MAX_TEXT_CHARS]
            if len(text) >= MAX_TEXT_CHARS:
                partial = True
            language = self._language(text)
            category, labels, confidence = self._classify(path, text)
            summary = self._summary(text)
            return ExtractionResult(
                str(path), fingerprint, stat.st_size, stat.st_mtime_ns, mime_type,
                text=text, language=language, labels=labels, summary=summary,
                category=category, confidence=confidence, partial=partial,
            )
        except (OSError, ValueError, zipfile.BadZipFile) as exc:
            logging.warning("内容分析失败 %s: %s", file_path, exc)
            return ExtractionResult(file_path, "", 0, 0, "application/octet-stream", error=str(exc))

    @staticmethod
    def _fingerprint(path: Path, size: int, modified_ns: int) -> str:
        digest = hashlib.sha256()
        digest.update(f"{size}:{modified_ns}:".encode())
        with path.open("rb") as stream:
            digest.update(stream.read(64 * 1024))
            if size > 64 * 1024:
                stream.seek(max(0, size - 64 * 1024))
                digest.update(stream.read(64 * 1024))
        return digest.hexdigest()

    @staticmethod
    def _extract_text_file(path: Path) -> tuple[str, bool]:
        raw = path.read_bytes()
        for encoding in ("utf-8-sig", "utf-16", "gb18030"):
            try:
                return raw.decode(encoding), False
            except UnicodeDecodeError:
                continue
        return raw.decode("utf-8", errors="replace"), True

    @staticmethod
    def _xml_text(payload: bytes) -> list[str]:
        root = ElementTree.fromstring(payload)
        return [node.text for node in root.iter() if node.text and node.text.strip()]

    def _extract_openxml(self, path: Path) -> tuple[str, bool]:
        suffix = path.suffix.lower()
        prefixes = {
            ".docx": ("word/document.xml", "word/header", "word/footer"),
            ".pptx": ("ppt/slides/slide", "ppt/notesSlides/notesSlide"),
            ".xlsx": ("xl/sharedStrings.xml", "xl/worksheets/sheet"),
        }[suffix]
        chunks: list[str] = []
        cell_count = 0
        partial = False
        with zipfile.ZipFile(path) as archive:
            names = [name for name in archive.namelist() if name.endswith(".xml") and name.startswith(prefixes)]
            for name in sorted(names):
                values = self._xml_text(archive.read(name))
                if suffix == ".xlsx":
                    remaining = MAX_SPREADSHEET_CELLS - cell_count
                    if remaining <= 0:
                        partial = True
                        break
                    values = values[:remaining]
                    cell_count += len(values)
                chunks.extend(values)
                if sum(map(len, chunks)) >= MAX_TEXT_CHARS:
                    partial = True
                    break
        return "\n".join(chunks), partial

    def _extract_pdf(self, path: Path) -> tuple[str, bool]:
        try:
            from pypdf import PdfReader
        except ImportError:
            return "", True
        reader = PdfReader(str(path))
        if reader.is_encrypted:
            return "", True
        partial = len(reader.pages) > MAX_DOCUMENT_PAGES
        chunks = [(page.extract_text() or "") for page in reader.pages[:MAX_DOCUMENT_PAGES]]
        text = "\n".join(chunks)
        # OCR is intentionally lazy: searchable PDFs should never pay the OCR cost.
        if self.ocr_enabled and len(self._clean_text(text)) < 80:
            ocr_text, ocr_partial = self._ocr_pdf(path)
            return ocr_text or text, partial or ocr_partial
        return text, partial

    def _ocr_pdf(self, path: Path) -> tuple[str, bool]:
        try:
            import fitz
            import numpy as np
            from PIL import Image
            from rapidocr import RapidOCR

            engine = RapidOCR()
            chunks: list[str] = []
            with fitz.open(path) as document:
                partial = len(document) > MAX_OCR_PAGES
                for page in document[:MAX_OCR_PAGES]:
                    pixmap = page.get_pixmap(dpi=160, alpha=False)
                    image = np.asarray(Image.open(io.BytesIO(pixmap.tobytes("png"))).convert("RGB"))
                    chunks.extend(self._rapidocr_text(engine(image)))
            return "\n".join(chunks), partial
        except (ImportError, OSError, RuntimeError, ValueError) as exc:
            logging.info("PDF OCR unavailable for %s: %s", path, exc)
            return "", True

    def _extract_image(self, path: Path) -> tuple[str, bool]:
        if not self.ocr_enabled:
            return "", False
        try:
            from rapidocr import RapidOCR

            return "\n".join(self._rapidocr_text(RapidOCR()(str(path)))), False
        except (ImportError, OSError, RuntimeError, ValueError) as exc:
            logging.info("OCR unavailable for %s: %s", path, exc)
            return "", True

    @staticmethod
    def _rapidocr_text(result: object) -> list[str]:
        payload = getattr(result, "txts", None)
        if payload is None and isinstance(result, tuple):
            payload = result[0]
        if not isinstance(payload, (list, tuple)):
            return []
        strings: list[str] = []
        for item in payload:
            if isinstance(item, str):
                strings.append(item)
            elif isinstance(item, (list, tuple)) and len(item) > 1:
                strings.append(str(item[1]))
        return strings

    @staticmethod
    def _clean_text(text: str) -> str:
        return re.sub(r"\s+", " ", text or "").strip()

    @staticmethod
    def _language(text: str) -> str:
        if not text:
            return "unknown"
        chinese = len(re.findall(r"[\u4e00-\u9fff]", text[:5000]))
        latin = len(re.findall(r"[A-Za-z]", text[:5000]))
        if chinese > latin * 0.2:
            return "zh-CN"
        return "en" if latin else "unknown"

    @staticmethod
    def _classify(path: Path, text: str) -> tuple[str, list[str], int]:
        haystack = f"{path.name} {text[:20_000]}".casefold()
        rules = (
            ("财务", ("发票", "报销", "合同金额", "invoice", "budget", "财务")),
            ("项目", ("项目计划", "需求规格", "里程碑", "project", "roadmap", "需求")),
            ("会议", ("会议纪要", "参会", "议程", "meeting", "minutes")),
            ("图片", (".jpg", ".jpeg", ".png", "照片", "image")),
            ("学习", ("论文", "课程", "考试", "paper", "research", "study")),
        )
        for category, keywords in rules:
            matched = [keyword for keyword in keywords if keyword in haystack]
            if matched:
                return category, matched[:5], min(96, 65 + len(matched) * 7)
        return "其他", [path.suffix.lower().lstrip(".")] if path.suffix else [], 45

    @staticmethod
    def _summary(text: str) -> str:
        if not text:
            return "未提取到可读正文"
        sentences = re.split(r"(?<=[。！？.!?])\s+", text)
        return " ".join(sentences[:2])[:320]


def cloud_payload(result: ExtractionResult, *, max_chars: int = 12_000) -> dict:
    """Build the explicit minimal payload shown to users before cloud enhancement."""
    return {
        "name": Path(result.path).name,
        "mime_type": result.mime_type,
        "size": result.size,
        "text_excerpt": result.text[:max_chars],
    }
