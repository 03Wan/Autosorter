from __future__ import annotations

import watcher


class _Observer:
    def __init__(self):
        self.schedules = []

    def schedule(self, handler, *, path, recursive):
        self.schedules.append((path, recursive))

    def start(self):
        return None


def test_watcher_monitors_only_loose_root_files(monkeypatch, tmp_path):
    observer = _Observer()
    monkeypatch.setattr(watcher, "Observer", lambda: observer)

    result = watcher.start_watcher([str(tmp_path)], lambda _path: None, {".pdf"})
    try:
        assert observer.schedules == [(str(tmp_path), False)]
    finally:
        result._autosorter_handler.stop()
