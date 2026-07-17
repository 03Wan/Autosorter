from __future__ import annotations

import threading

import watcher


def test_file_ready_wait_can_be_cancelled(tmp_path):
    file_path = tmp_path / "downloading.pdf"
    file_path.write_bytes(b"partial")
    cancelled = threading.Event()
    cancelled.set()

    assert not watcher.wait_for_file_ready(
        str(file_path),
        poll_seconds=0,
        timeout_seconds=30,
        cancel_event=cancelled,
    )


def test_file_event_filters_temporary_and_excluded_paths(tmp_path):
    assert not watcher.is_valid_file_event(str(tmp_path / "file.crdownload"), {".pdf"})
    assert not watcher.is_valid_file_event(str(tmp_path / "node_modules" / "file.pdf"), {".pdf"})
    assert not watcher.is_valid_file_event(str(tmp_path / "draft-file.pdf"), {".pdf"}, {"draft"})
    assert watcher.is_valid_file_event(r"C:\Users\Example\Downloads\report.pdf", {".pdf"})
