from __future__ import annotations

import sqlite3

from database import HabitDatabase


def test_database_migrates_operation_status_and_marks_undone(tmp_path):
    db_path = tmp_path / "history.db"
    with sqlite3.connect(db_path) as conn:
        conn.execute(
            """
            CREATE TABLE operations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
                old_path TEXT,
                new_path TEXT,
                op_type TEXT
            )
            """
        )
        conn.execute("INSERT INTO operations(old_path, new_path, op_type) VALUES ('a', 'b', 'move')")

    db = HabitDatabase(str(db_path))
    assert db_path.with_suffix(".db.pre-v2.bak").exists()
    history = db.get_history()
    assert history[0]["status"] == "completed"
    assert db.mark_operation_undone(history[0]["id"])
    updated = db.get_history()[0]
    assert updated["status"] == "undone"
    assert updated["undone_at"]


def test_record_operation_reports_success(tmp_path):
    db = HabitDatabase(str(tmp_path / "history.db"))
    assert db.record_operation("before", "after", "move")


def test_failed_operation_preserves_bounded_error(tmp_path):
    db = HabitDatabase(str(tmp_path / "history.db"))
    assert db.record_operation("before", "after", "move", "failed", "x" * 800)
    row = db.get_history()[0]
    assert row["status"] == "failed"
    assert len(row["error"]) == 500


def test_database_creates_consistent_backup(tmp_path):
    db_path = tmp_path / "history.db"
    db = HabitDatabase(str(db_path))
    assert db.record_operation("before", "after", "move")
    backup_path = tmp_path / "manual-backup.db"

    assert db.backup(str(backup_path)) == str(backup_path)
    with sqlite3.connect(backup_path) as conn:
        assert conn.execute("SELECT COUNT(*) FROM operations").fetchone()[0] == 1
