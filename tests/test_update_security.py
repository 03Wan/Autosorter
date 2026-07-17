from __future__ import annotations

import hashlib
import os
import subprocess
from types import SimpleNamespace

import main
import update_security
from update_security import extract_sha256, is_trusted_https_url, validate_update_info, verify_sha256


def test_update_url_requires_https_and_exact_or_subdomain_host():
    assert is_trusted_https_url("https://github.com/a.exe", ["github.com"])
    assert not is_trusted_https_url("http://github.com/a.exe", ["github.com"])
    assert not is_trusted_https_url("https://github.com.evil.example/a.exe", ["github.com"])
    assert not is_trusted_https_url("https://user@github.com/a.exe", ["github.com"])


def test_default_update_source_is_github():
    config = main._default_update_config()
    assert config["provider"] == "github"
    assert config["owner"] == "03Wan"
    assert config["repo"] == "Autosorter"
    assert "api.github.com" in config["trusted_download_hosts"]


def test_previous_official_gitee_source_migrates_without_forwarding_token():
    controller = SimpleNamespace(
        runtime_config={
            "update": {
                "provider": "gitee",
                "owner": "Upp365",
                "repo": "Autosorter",
                "access_token": "old-gitee-token",
                "trusted_download_hosts": ["gitee.com"],
            }
        }
    )

    config = main.MainController._get_update_config(controller)

    assert config["provider"] == "github"
    assert config["owner"] == "03Wan"
    assert config["access_token"] == ""
    assert "github.com" in config["trusted_download_hosts"]
    assert "gitee.com" not in config["trusted_download_hosts"]


def test_update_metadata_requires_checksum():
    info = {"version": "1.6.0", "download_url": "https://github.com/app.exe"}
    assert "缺少有效的 SHA-256 校验值" in validate_update_info(info, ["github.com"])


def test_extract_sha256_selects_expected_asset():
    wanted = "a" * 64
    other = "b" * 64
    text = f"{other}  Other.exe\n{wanted} *Autosorter.exe\n"
    assert extract_sha256(text, "Autosorter.exe") == wanted


def test_sha256_verification(tmp_path):
    package = tmp_path / "Autosorter.exe"
    package.write_bytes(b"trusted package")
    digest = hashlib.sha256(b"trusted package").hexdigest()
    assert verify_sha256(str(package), digest)
    assert not verify_sha256(str(package), "0" * 64)


def test_authenticode_publisher_subject_requires_exact_match(monkeypatch):
    monkeypatch.setattr(update_security.os, "name", "nt")
    monkeypatch.setattr(
        update_security.subprocess,
        "run",
        lambda *args, **kwargs: subprocess.CompletedProcess(
            args[0], 0, stdout='{"Status":"Valid","Subject":"CN=Trusted Publisher Evil"}', stderr=""
        ),
    )
    ok, _ = update_security.verify_windows_authenticode("package.exe", "CN=Trusted Publisher")
    assert not ok


def test_update_apply_uses_argument_safe_powershell_and_rollback_script(tmp_path, monkeypatch):
    current = tmp_path / "installed & safe" / "Autosorter.exe"
    current.parent.mkdir()
    current.write_bytes(b"old")
    downloaded = tmp_path / "new % package.exe"
    downloaded.write_bytes(b"new")
    launched = []
    monkeypatch.setattr(main.sys, "frozen", True, raising=False)
    monkeypatch.setattr(main.sys, "platform", "win32")
    monkeypatch.setattr(main.sys, "executable", str(current))
    monkeypatch.setattr(main.subprocess, "Popen", lambda args, **kwargs: launched.append((args, kwargs)) or object())
    fake = SimpleNamespace(tray_icon=SimpleNamespace(showMessage=lambda *args: None), quit_app=lambda: None)

    assert main.MainController._apply_downloaded_update(fake, str(downloaded))
    args, _ = launched[0]
    assert args[-4:] == ["-NewExe", str(downloaded), "-TargetExe", str(current)]
    script_path = args[args.index("-File") + 1]
    script = open(script_path, encoding="utf-8-sig").read()
    try:
        assert "Move-Item -LiteralPath $TargetExe -Destination $backup" in script
        assert str(current) not in script
        assert str(downloaded) not in script
    finally:
        os.remove(script_path)
