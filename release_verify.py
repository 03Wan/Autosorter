"""Fail-closed verification for a built Autosorter distribution."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import zipfile
from pathlib import Path


ROOT = Path(__file__).resolve().parent
REQUIRED_DOCUMENTS = ("LICENSE", "THIRD_PARTY_LICENSES.md", "DISTRIBUTION_LICENSE.md")
RELEASE_ARCHIVE = "Autosorter-windows-x64.zip"


def verify_checksum(executable: Path) -> None:
    checksum_file = executable.with_name(f"{executable.name}.sha256")
    parts = checksum_file.read_text(encoding="ascii").strip().split()
    if len(parts) != 2 or parts[1] != executable.name:
        raise ValueError("SHA-256 清单格式或文件名不正确")
    actual = hashlib.sha256(executable.read_bytes()).hexdigest()
    if parts[0].lower() != actual:
        raise ValueError("发行文件 SHA-256 与清单不一致")


def signature_details(executable: Path) -> dict[str, str]:
    quoted = str(executable).replace("'", "''")
    script = (
        f"$s=Get-AuthenticodeSignature -LiteralPath '{quoted}'; "
        "[PSCustomObject]@{Status=[string]$s.Status; Subject=[string]$s.SignerCertificate.Subject} "
        "| ConvertTo-Json -Compress"
    )
    completed = subprocess.run(
        ["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    return json.loads(completed.stdout.strip())


def verify_distribution(dist_dir: Path, require_signature: bool = False) -> None:
    executable = dist_dir / "Autosorter.exe"
    if not executable.is_file() or executable.stat().st_size == 0:
        raise FileNotFoundError("发行目录缺少有效的 Autosorter.exe")
    for document in REQUIRED_DOCUMENTS:
        if not (dist_dir / document).is_file():
            raise FileNotFoundError(f"发行目录缺少许可文件：{document}")
    inventory = dist_dir / "licenses" / "THIRD_PARTY_INVENTORY.txt"
    if not inventory.is_file() or "PyQt6==" not in inventory.read_text(encoding="utf-8"):
        raise ValueError("第三方依赖清单缺失或不完整")
    verify_checksum(executable)

    archive = dist_dir / RELEASE_ARCHIVE
    if not archive.is_file():
        raise FileNotFoundError(f"发行目录缺少完整 Windows 归档：{RELEASE_ARCHIVE}")
    verify_checksum(archive)
    with zipfile.ZipFile(archive) as bundle:
        names = set(bundle.namelist())
    required_archive_entries = {
        executable.name,
        f"{executable.name}.sha256",
        *REQUIRED_DOCUMENTS,
        "licenses/THIRD_PARTY_INVENTORY.txt",
    }
    missing = sorted(required_archive_entries - names)
    if missing:
        raise ValueError(f"Windows 发行归档缺少必要文件：{', '.join(missing)}")

    if require_signature:
        expected_subject = os.environ.get("AUTOSORTER_SIGNER_SUBJECT", "").strip()
        if not expected_subject:
            raise RuntimeError("正式发布验证需要设置 AUTOSORTER_SIGNER_SUBJECT")
        details = signature_details(executable)
        if details.get("Status") != "Valid" or details.get("Subject") != expected_subject:
            raise ValueError("Authenticode 签名无效或签名主体不匹配")


def main() -> int:
    parser = argparse.ArgumentParser(description="验证 Autosorter 发行包的完整性与签名")
    parser.add_argument("--dist", type=Path, default=ROOT / "dist", help="发行目录")
    parser.add_argument("--require-signature", action="store_true", help="要求有效且主体精确匹配的签名")
    args = parser.parse_args()
    try:
        verify_distribution(args.dist.resolve(), args.require_signature)
        print("[OK] 发行包验证通过")
        return 0
    except Exception as exc:
        print(f"[ERROR] {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
