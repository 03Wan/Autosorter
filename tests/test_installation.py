from __future__ import annotations

import os

import main


def test_installation_does_not_copy_runtime_secrets_next_to_executable(tmp_path, monkeypatch):
    source_exe = tmp_path / "download" / "Autosorter.exe"
    source_exe.parent.mkdir()
    source_exe.write_bytes(b"binary")
    install_root = tmp_path / "programs"
    runtime = {
        "installation": {"install_dir": str(install_root)},
        "llm": {"api_key": "must-not-be-written-next-to-exe"},
    }
    saved_runtime = []

    monkeypatch.setattr(main.sys, "frozen", True, raising=False)
    monkeypatch.setattr(main.sys, "platform", "win32")
    monkeypatch.setattr(main.sys, "executable", str(source_exe))
    monkeypatch.setattr(main, "_load_installed_executable_path", lambda: "")
    monkeypatch.setattr(main, "_save_installed_executable_path", lambda path: None)
    monkeypatch.setattr(main, "save_runtime_config", lambda value: saved_runtime.append(value.copy()) or True)
    monkeypatch.setattr(main.subprocess, "Popen", lambda *args, **kwargs: object())
    monkeypatch.setattr(main, "_single_instance_lock", None)

    assert main.ensure_installed_executable(runtime)
    target_dir = install_root / "Autosorter"
    assert (target_dir / "Autosorter.exe").read_bytes() == b"binary"
    assert not (target_dir / "config.json").exists()
    assert not (target_dir / "install_meta.json").exists()
    assert saved_runtime


def test_stale_install_metadata_cannot_redirect_to_protected_system_path(tmp_path, monkeypatch):
    install_root = tmp_path / "programs"
    runtime = {"installation": {"install_dir": str(install_root)}}
    saved_paths = []

    monkeypatch.setattr(
        main,
        "_load_installed_executable_path",
        lambda: r"C:\Program Files\WindowsApps\Vendor\Autosorter.exe",
    )
    monkeypatch.setattr(main, "_save_installed_executable_path", saved_paths.append)

    target = main._resolve_install_target_exe(str(tmp_path / "download" / "Autosorter.exe"), runtime)

    assert target == str(install_root / "Autosorter" / "Autosorter.exe")
    assert saved_paths == [target]


def test_empty_install_configuration_uses_user_programs_default(tmp_path, monkeypatch):
    default_target = tmp_path / "Programs" / "Autosorter" / "Autosorter.exe"
    monkeypatch.setattr(main, "INSTALLED_EXE_FILE", str(default_target))
    monkeypatch.setattr(main, "_load_installed_executable_path", lambda: "")
    saved_paths = []
    monkeypatch.setattr(main, "_save_installed_executable_path", saved_paths.append)

    target = main._resolve_install_target_exe(str(tmp_path / "download" / "Autosorter.exe"), {})

    assert target == str(default_target)
    assert saved_paths == [target]


def test_protected_runtime_install_directory_falls_back_to_user_programs(tmp_path, monkeypatch):
    default_target = tmp_path / "Programs" / "Autosorter" / "Autosorter.exe"
    monkeypatch.setattr(main, "INSTALLED_EXE_FILE", str(default_target))
    monkeypatch.setattr(main, "_load_installed_executable_path", lambda: "")
    monkeypatch.setattr(main, "_save_installed_executable_path", lambda path: None)

    target = main._resolve_install_target_exe(
        str(tmp_path / "download" / "Autosorter.exe"),
        {"installation": {"install_dir": r"C:\Program Files\WindowsApps\Vendor"}},
    )

    assert target == str(default_target)


def test_single_instance_lock_recovers_after_crash(monkeypatch, tmp_path):
    class FakeLock:
        attempts = 0
        stale_timeout = None

        def __init__(self, path):
            self.path = path

        def setStaleLockTime(self, value):
            self.stale_timeout = value

        def tryLock(self, timeout):
            self.attempts += 1
            return self.attempts == 2

        def removeStaleLockFile(self):
            return True

    fake = FakeLock("unused")
    captured_paths = []
    monkeypatch.setattr(main, "QLockFile", lambda path: captured_paths.append(path) or fake)
    monkeypatch.setattr(main, "INSTANCE_LOCK_FILE", str(tmp_path / "Autosorter.instance.lock"))
    monkeypatch.setattr(main, "_single_instance_lock", None)

    assert main.acquire_single_instance_lock()
    assert fake.stale_timeout == 30_000
    assert fake.attempts == 2
    assert captured_paths == [str(tmp_path / "Autosorter.instance.lock")]
    assert main._single_instance_lock is fake


def test_single_instance_lock_keeps_live_instance_protected(monkeypatch, tmp_path):
    class FakeLock:
        def setStaleLockTime(self, value):
            pass

        def tryLock(self, timeout):
            return False

        def removeStaleLockFile(self):
            return False

    monkeypatch.setattr(main, "QLockFile", lambda _path: FakeLock())
    monkeypatch.setattr(main, "INSTANCE_LOCK_FILE", str(tmp_path / "Autosorter.instance.lock"))
    monkeypatch.setattr(main, "_single_instance_lock", None)

    assert not main.acquire_single_instance_lock()
