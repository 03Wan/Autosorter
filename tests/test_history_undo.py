from __future__ import annotations

import subprocess

import executor as executor_module


class FakeDatabase:
    def __init__(self, *args, **kwargs):
        self.operations = []
        self.marked_undone = []

    def record_habit(self, *args):
        return True

    def record_operation(self, *args):
        self.operations.append(args)
        return True

    def mark_operation_undone(self, *args):
        self.marked_undone.extend(args)
        return True

    def get_best_recommendation(self, *args):
        return None

    def get_recommendation_stats(self, *args):
        return None, 0, 0

    def get_common_target_folders(self, *args, **kwargs):
        return []


def test_move_collision_and_undo_preserve_content(tmp_path, monkeypatch):
    monkeypatch.setattr(executor_module, "HabitDatabase", FakeDatabase)
    source_dir = tmp_path / "source"
    target_dir = tmp_path / "target"
    source_dir.mkdir()
    target_dir.mkdir()
    source = source_dir / "sample.txt"
    source.write_text("new", encoding="utf-8")
    (target_dir / "sample.txt").write_text("existing", encoding="utf-8")

    worker = executor_module.FileExecutor(str(target_dir))
    assert worker.move_files([str(source)], str(target_dir))
    moved = target_dir / "sample(1).txt"
    assert moved.read_text(encoding="utf-8") == "new"

    ok, message = worker.undo_last_action()
    assert ok, message
    assert source.read_text(encoding="utf-8") == "new"
    assert not moved.exists()
    assert worker.db.marked_undone


def test_failed_undo_remains_retryable(tmp_path, monkeypatch):
    monkeypatch.setattr(executor_module, "HabitDatabase", FakeDatabase)
    source = tmp_path / "source.txt"
    target = tmp_path / "target"
    source.write_text("data", encoding="utf-8")
    worker = executor_module.FileExecutor(str(target))
    assert worker.move_files([str(source)], str(target))
    moved = target / "source.txt"
    moved.unlink()

    ok, _ = worker.undo_last_action()
    assert not ok
    assert len(worker.history) == 1


def test_partial_undo_keeps_failed_items_retryable(tmp_path, monkeypatch):
    monkeypatch.setattr(executor_module, "HabitDatabase", FakeDatabase)
    first = tmp_path / "first.txt"
    second = tmp_path / "second.txt"
    first.write_text("one", encoding="utf-8")
    second.write_text("two", encoding="utf-8")
    target = tmp_path / "target"
    worker = executor_module.FileExecutor(str(target))
    assert worker.move_files([str(first), str(second)], str(target))
    (target / "second.txt").unlink()

    ok, message = worker.undo_last_action()

    assert ok
    assert "仍可重试" in message
    assert len(worker.history) == 1
    assert len(worker.history[0].items) == 1


def test_move_does_not_stage_files_in_git(tmp_path, monkeypatch):
    monkeypatch.setattr(executor_module, "HabitDatabase", FakeDatabase)
    repo = tmp_path / "repo"
    repo.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
    source = tmp_path / "source.txt"
    source.write_text("data", encoding="utf-8")

    worker = executor_module.FileExecutor(str(repo))
    assert worker.move_files([str(source)], str(repo))

    staged = subprocess.run(
        ["git", "diff", "--cached", "--name-only"],
        cwd=repo,
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()
    assert staged == ""


def test_move_rolls_back_when_history_write_fails(tmp_path, monkeypatch):
    class FailingDatabase(FakeDatabase):
        def record_operation(self, *args):
            return False

    monkeypatch.setattr(executor_module, "HabitDatabase", FailingDatabase)
    source = tmp_path / "source.txt"
    source.write_text("data", encoding="utf-8")
    target = tmp_path / "target"
    worker = executor_module.FileExecutor(str(target))

    assert not worker.move_files([str(source)], str(target))
    assert source.read_text(encoding="utf-8") == "data"
    assert not (target / "source.txt").exists()


def test_move_result_reports_partial_success(tmp_path, monkeypatch):
    monkeypatch.setattr(executor_module, "HabitDatabase", FakeDatabase)
    source = tmp_path / "present.txt"
    source.write_text("data", encoding="utf-8")
    missing = tmp_path / "missing.txt"
    target = tmp_path / "target"
    worker = executor_module.FileExecutor(str(target))

    assert worker.move_files([str(source), str(missing)], str(target))
    assert worker.last_move_result.requested == 2
    assert worker.last_move_result.succeeded == [str(source)]
    assert worker.last_move_result.failed == [str(missing)]


def test_recommendation_stats_are_cached_per_extension(tmp_path, monkeypatch):
    class CountingDatabase(FakeDatabase):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self.stats_calls = 0

        def get_recommendation_stats(self, *args):
            self.stats_calls += 1
            return None, 0, 0

    monkeypatch.setattr(executor_module, "HabitDatabase", CountingDatabase)
    worker = executor_module.FileExecutor(str(tmp_path / "target"))

    worker.get_recommendation_details(str(tmp_path / "one.pdf"))
    worker.get_recommendation_details(str(tmp_path / "two.pdf"))
    worker.get_recommendation_details(str(tmp_path / "three.txt"))

    assert worker.db.stats_calls == 2
