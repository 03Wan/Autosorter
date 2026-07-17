from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
from urllib.parse import urlparse


SHA256_PATTERN = re.compile(r"^[0-9a-fA-F]{64}$")


def is_trusted_https_url(url: str, trusted_hosts: list[str]) -> bool:
    parsed = urlparse(url or "")
    if parsed.scheme.lower() != "https" or not parsed.hostname or parsed.username or parsed.password:
        return False
    hostname = parsed.hostname.lower().rstrip(".")
    for raw_host in trusted_hosts:
        trusted = str(raw_host or "").lower().strip().lstrip(".").rstrip(".")
        if trusted and (hostname == trusted or hostname.endswith(f".{trusted}")):
            return True
    return False


def validate_update_info(info: dict, trusted_hosts: list[str]) -> list[str]:
    errors: list[str] = []
    if not str(info.get("version") or "").strip():
        errors.append("缺少版本号")
    url = str(info.get("download_url") or "").strip()
    if not is_trusted_https_url(url, trusted_hosts):
        errors.append("下载地址必须使用 HTTPS 且属于可信域名")
    checksum = str(info.get("sha256") or "").strip()
    if not SHA256_PATTERN.fullmatch(checksum):
        errors.append("缺少有效的 SHA-256 校验值")
    return errors


def extract_sha256(text: str, expected_filename: str = "") -> str:
    """Parse a conventional SHA256SUMS/sidecar line without accepting other algorithms."""
    expected = os.path.basename(expected_filename or "").casefold()
    for raw_line in (text or "").splitlines():
        line = raw_line.strip()
        match = re.fullmatch(r"([0-9a-fA-F]{64})(?:\s+[*]?(.+))?", line)
        if not match:
            continue
        filename = os.path.basename((match.group(2) or "").strip()).casefold()
        if expected and filename and filename != expected:
            continue
        return match.group(1).lower()
    return ""


def sha256_file(path: str) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def verify_sha256(path: str, expected: str) -> bool:
    return bool(SHA256_PATTERN.fullmatch(expected or "")) and sha256_file(path).lower() == expected.lower()


def verify_windows_authenticode(path: str, expected_subject: str) -> tuple[bool, str]:
    """Require a valid Windows signature from the configured publisher."""
    if os.name != "nt":
        return False, "仅支持在 Windows 上验证安装包签名"
    subject = (expected_subject or "").strip()
    if not subject:
        return False, "未配置可信发布者证书主题"
    escaped_path = path.replace("'", "''")
    script = (
        f"$s=Get-AuthenticodeSignature -LiteralPath '{escaped_path}';"
        "$o=[PSCustomObject]@{Status=[string]$s.Status;Subject=[string]$s.SignerCertificate.Subject};"
        "$o|ConvertTo-Json -Compress"
    )
    try:
        result = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
            capture_output=True,
            text=True,
            timeout=20,
            check=True,
        )
    except Exception as exc:
        return False, f"签名验证执行失败：{exc}"
    try:
        signature = json.loads(result.stdout.strip())
    except (json.JSONDecodeError, TypeError):
        return False, "无法解析安装包签名信息"
    if str(signature.get("Status") or "") != "Valid":
        return False, "安装包数字签名无效"
    actual_subject = str(signature.get("Subject") or "").strip()
    if actual_subject.casefold() != subject.casefold():
        return False, "安装包签名发布者不受信任"
    return True, "签名有效"
