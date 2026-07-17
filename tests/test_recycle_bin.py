from __future__ import annotations

import executor as executor_module

from test_history_undo import FakeDatabase


def test_delete_to_trash_deduplicates_and_records(tmp_path, monkeypatch):
    monkeypatch.setattr(executor_module, "HabitDatabase", FakeDatabase)
    deleted = []
    monkeypatch.setattr(executor_module, "send2trash", lambda path: deleted.append(path))
    file_path = tmp_path / "delete-me.txt"
    file_path.write_text("data", encoding="utf-8")
    worker = executor_module.FileExecutor(str(tmp_path / "target"))

    count = worker.delete_files_to_trash([str(file_path), str(file_path)])

    assert count == 1
    assert deleted == [str(file_path)]
    assert worker.history[-1].action_type == "delete"


def test_delete_history_failure_attempts_restore_and_is_not_reported_as_success(tmp_path, monkeypatch):
    class FailingDatabase(FakeDatabase):
        def record_operation(self, *args):
            return False

    monkeypatch.setattr(executor_module, "HabitDatabase", FailingDatabase)
    monkeypatch.setattr(executor_module, "send2trash", lambda path: None)
    file_path = tmp_path / "delete-me.txt"
    file_path.write_text("data", encoding="utf-8")
    worker = executor_module.FileExecutor(str(tmp_path / "target"))
    restore_attempts = []
    monkeypatch.setattr(worker, "_restore_from_recycle_bin", lambda path: restore_attempts.append(path) or True)

    assert worker.delete_files_to_trash([str(file_path)]) == 0
    assert restore_attempts == [str(file_path)]
    assert worker.history == []
