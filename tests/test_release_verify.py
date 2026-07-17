import hashlib
import zipfile

import pytest

import release_verify


def test_verify_distribution_checks_checksum_and_notices(tmp_path):
    executable = tmp_path / "Autosorter.exe"
    executable.write_bytes(b"safe release")
    digest = hashlib.sha256(executable.read_bytes()).hexdigest()
    (tmp_path / "Autosorter.exe.sha256").write_text(f"{digest}  Autosorter.exe\n", encoding="ascii")
    for name in release_verify.REQUIRED_DOCUMENTS:
        (tmp_path / name).write_text("notice", encoding="utf-8")
    licenses = tmp_path / "licenses"
    licenses.mkdir()
    (licenses / "THIRD_PARTY_INVENTORY.txt").write_text("PyQt6==6.10.2", encoding="utf-8")
    archive = tmp_path / release_verify.RELEASE_ARCHIVE
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.write(executable, executable.name)
        bundle.write(tmp_path / "Autosorter.exe.sha256", "Autosorter.exe.sha256")
        for name in release_verify.REQUIRED_DOCUMENTS:
            bundle.write(tmp_path / name, name)
        bundle.write(licenses / "THIRD_PARTY_INVENTORY.txt", "licenses/THIRD_PARTY_INVENTORY.txt")
    archive_digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    (tmp_path / f"{archive.name}.sha256").write_text(
        f"{archive_digest}  {archive.name}\n",
        encoding="ascii",
    )

    release_verify.verify_distribution(tmp_path)


def test_verify_distribution_rejects_changed_binary(tmp_path):
    executable = tmp_path / "Autosorter.exe"
    executable.write_bytes(b"changed")
    (tmp_path / "Autosorter.exe.sha256").write_text(f"{'0' * 64}  Autosorter.exe\n", encoding="ascii")
    for name in release_verify.REQUIRED_DOCUMENTS:
        (tmp_path / name).write_text("notice", encoding="utf-8")
    licenses = tmp_path / "licenses"
    licenses.mkdir()
    (licenses / "THIRD_PARTY_INVENTORY.txt").write_text("PyQt6==6.10.2", encoding="utf-8")

    with pytest.raises(ValueError, match="SHA-256"):
        release_verify.verify_distribution(tmp_path)
