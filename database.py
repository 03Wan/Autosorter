import sqlite3
import os
import logging
import shutil
import datetime
from pathlib import Path
from typing import Optional


def _default_database_path() -> str:
    override = os.environ.get("AUTOSORTER_DATA_DIR")
    if override:
        data_dir = Path(override)
    elif os.name == "nt":
        root = os.environ.get("LOCALAPPDATA") or os.environ.get("APPDATA") or str(Path.home())
        data_dir = Path(root) / "Autosorter"
    else:
        root = os.environ.get("XDG_DATA_HOME") or str(Path.home() / ".local" / "share")
        data_dir = Path(root) / "Autosorter"
    data_dir.mkdir(parents=True, exist_ok=True)
    target = data_dir / "autosorter_habits.db"
    legacy = Path.cwd() / "autosorter_habits.db"
    if not target.exists() and legacy.exists() and legacy.resolve() != target.resolve():
        try:
            shutil.copy2(legacy, target)
        except OSError as exc:
            logging.warning("迁移旧数据库失败，将创建新数据库: %s", exc)
    return str(target)

class HabitDatabase:
    """
    【PRD 3.4 & 4】数据隐私纯本地化 SQLite 智能推荐引擎
    记录并统计用户对不同后缀名文件的归类习惯，动态提供最符合直觉的推荐。
    """
    def __init__(self, db_path: str | None = None):
        self.db_path = db_path or _default_database_path()
        self._init_db()
        self._create_daily_backup()

    def _connect(self):
        conn = sqlite3.connect(self.db_path, timeout=10)
        conn.execute("PRAGMA busy_timeout = 10000")
        return conn

    def _backup_before_migration(self) -> None:
        """Create one recoverable copy before changing an existing legacy schema."""
        db_path = Path(self.db_path)
        if not db_path.exists() or db_path.stat().st_size == 0:
            return
        backup_path = db_path.with_suffix(db_path.suffix + ".pre-v2.bak")
        if backup_path.exists():
            return
        try:
            with sqlite3.connect(f"file:{db_path.as_posix()}?mode=ro", uri=True) as conn:
                version = int(conn.execute("PRAGMA user_version").fetchone()[0])
            if version < 2:
                shutil.copy2(db_path, backup_path)
                logging.info("数据库迁移前备份已创建: %s", backup_path)
        except (OSError, sqlite3.Error, ValueError) as exc:
            logging.warning("无法创建数据库迁移备份: %s", exc)

    def _init_db(self):
        """初始化轻量级数据库表结构"""
        try:
            self._backup_before_migration()
            with self._connect() as conn:
                conn.execute("PRAGMA journal_mode = WAL")
                cursor = conn.cursor()
                # 记录：扩展名、目标文件夹、命中次数（代表偏好权重）
                cursor.execute("""
                    CREATE TABLE IF NOT EXISTS habits (
                        extension TEXT,
                        target_folder TEXT,
                        hit_count INTEGER DEFAULT 1,
                        PRIMARY KEY(extension, target_folder)
                    )
                """)
                # 【Phase 3A】新增记录：操作时间、原始路径、目标路径、操作类型
                cursor.execute("""
                    CREATE TABLE IF NOT EXISTS operations (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
                        old_path TEXT,
                        new_path TEXT,
                        op_type TEXT,
                        status TEXT NOT NULL DEFAULT 'completed',
                        error TEXT,
                        undone_at DATETIME
                    )
                """)
                columns = {row[1] for row in cursor.execute("PRAGMA table_info(operations)")}
                if "status" not in columns:
                    cursor.execute("ALTER TABLE operations ADD COLUMN status TEXT NOT NULL DEFAULT 'completed'")
                if "error" not in columns:
                    cursor.execute("ALTER TABLE operations ADD COLUMN error TEXT")
                if "undone_at" not in columns:
                    cursor.execute("ALTER TABLE operations ADD COLUMN undone_at DATETIME")
                cursor.execute("PRAGMA user_version = 2")
                conn.commit()
        except Exception as e:
            logging.error(f"初始化本地习惯数据库失败: {e}")

    def backup(self, destination: str | None = None) -> str | None:
        """Create a transactionally consistent SQLite backup and return its path."""
        target = Path(destination) if destination else Path(self.db_path).with_suffix(".db.backup")
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            with self._connect() as source, sqlite3.connect(target) as output:
                source.backup(output)
            return str(target)
        except (OSError, sqlite3.Error) as exc:
            logging.error("数据库备份失败: %s", exc)
            return None

    def _create_daily_backup(self, keep: int = 3) -> None:
        db_path = Path(self.db_path)
        if not db_path.exists() or str(db_path) == ":memory:":
            return
        stamp = datetime.date.today().isoformat().replace("-", "")
        target = db_path.with_name(f"{db_path.name}.backup-{stamp}")
        if not target.exists():
            self.backup(str(target))
        backups = sorted(
            db_path.parent.glob(f"{db_path.name}.backup-*"),
            key=lambda path: path.stat().st_mtime,
            reverse=True,
        )
        for stale in backups[max(1, keep):]:
            try:
                stale.unlink()
            except OSError as exc:
                logging.warning("清理旧数据库备份失败: %s", exc)

    def record_habit(self, file_path: str, target_folder: str):
        """
        当用户执行了一次成功的文件归类后，调用此方法记录习惯权重
        """
        _, ext = os.path.splitext(file_path)
        ext = ext.lower()
        if not ext:
            return  # 没有后缀的文件不参与习惯统计
            
        try:
            with self._connect() as conn:
                cursor = conn.cursor()
                # 冲突(复用)则权重+1，否则新建记录
                cursor.execute("""
                    INSERT INTO habits (extension, target_folder, hit_count)
                    VALUES (?, ?, 1)
                    ON CONFLICT(extension, target_folder) 
                    DO UPDATE SET hit_count = hit_count + 1
                """, (ext, target_folder))
                conn.commit()
                logging.info(f"💾 习惯已潜移默化更新：{ext} -> {os.path.basename(target_folder)}")
                return True
        except Exception as e:
            logging.error(f"记录归类习惯时发生异常: {e}")
            return False

    def get_best_recommendation(self, file_path: str) -> Optional[str]:
        """
        基于历史最高频次，为该文件预测最佳目标路径。
        如果没有历史记录，返回 None，由上层提供兜底默认值。
        """
        _, ext = os.path.splitext(file_path)
        ext = ext.lower()
        
        try:
            with self._connect() as conn:
                cursor = conn.cursor()
                cursor.execute("""
                    SELECT target_folder FROM habits 
                    WHERE extension = ? 
                    ORDER BY hit_count DESC LIMIT 1
                """, (ext,))
                result = cursor.fetchone()
                return result[0] if result else None
        except Exception as e:
            logging.error(f"读取推荐习惯时发生异常: {e}")
            return None

    def get_recommendation_stats(self, file_path: str) -> tuple[Optional[str], int, int]:
        """
        返回推荐统计信息：
        1. top_folder: 最高命中目标目录
        2. top_hit: 最高命中次数
        3. total_hit: 该后缀总命中次数
        """
        _, ext = os.path.splitext(file_path)
        ext = ext.lower()
        if not ext:
            return None, 0, 0

        try:
            with self._connect() as conn:
                cursor = conn.cursor()
                cursor.execute(
                    """
                    SELECT target_folder, hit_count FROM habits
                    WHERE extension = ?
                    ORDER BY hit_count DESC
                    LIMIT 1
                    """,
                    (ext,),
                )
                top = cursor.fetchone()
                if not top:
                    return None, 0, 0

                cursor.execute(
                    """
                    SELECT COALESCE(SUM(hit_count), 0) FROM habits
                    WHERE extension = ?
                    """,
                    (ext,),
                )
                total = cursor.fetchone()
                total_hit = int(total[0] if total and total[0] is not None else 0)
                return top[0], int(top[1]), total_hit
        except Exception as e:
            logging.error(f"读取推荐统计失败: {e}")
            return None, 0, 0

    def get_common_target_folders(self, limit=20) -> list[str]:
        """返回用户最常使用的目标文件夹列表，供 LLM 提示词参考。"""
        try:
            with self._connect() as conn:
                cursor = conn.cursor()
                cursor.execute(
                    """
                    SELECT target_folder, SUM(hit_count) AS score
                    FROM habits
                    GROUP BY target_folder
                    ORDER BY score DESC
                    LIMIT ?
                    """,
                    (limit,),
                )
                rows = cursor.fetchall()
                return [r[0] for r in rows if r and r[0]]
        except Exception as e:
            logging.error(f"读取常用目标文件夹失败: {e}")
            return []

    # ---- Phase 3A: 历史记录扩展 ----

    def record_operation(
        self,
        old_path: str,
        new_path: str,
        op_type: str,
        status: str = "completed",
        error: str | None = None,
    ) -> int | bool:
        """记录每一次具体的文件变动轨迹"""
        if status not in {"completed", "failed"}:
            raise ValueError(f"不支持的操作状态: {status}")
        try:
            with self._connect() as conn:
                cursor = conn.cursor()
                cursor.execute("""
                    INSERT INTO operations (old_path, new_path, op_type, status, error)
                    VALUES (?, ?, ?, ?, ?)
                """, (old_path, new_path, op_type, status, (error or "")[:500] or None))
                conn.commit()
                return int(cursor.lastrowid)
        except Exception as e:
            logging.error(f"记录操作历史失败: {e}")
            return False

    def mark_operation_undone(self, operation_id: int) -> bool:
        try:
            with self._connect() as conn:
                cursor = conn.execute(
                    """
                    UPDATE operations
                    SET status = 'undone', undone_at = CURRENT_TIMESTAMP
                    WHERE id = ? AND status = 'completed'
                    """,
                    (int(operation_id),),
                )
                conn.commit()
                return cursor.rowcount == 1
        except Exception as e:
            logging.error(f"标记撤销状态失败: {e}")
            return False

    def get_history(self, limit=100) -> list[dict]:
        """按时间倒序获取最近的操作历史"""
        try:
            with self._connect() as conn:
                conn.row_factory = sqlite3.Row
                cursor = conn.cursor()
                cursor.execute("""
                    SELECT id, datetime(timestamp, 'localtime') as ts, old_path, new_path, op_type,
                           status, error, datetime(undone_at, 'localtime') AS undone_at
                    FROM operations 
                    ORDER BY id DESC LIMIT ?
                """, (limit,))
                rows = cursor.fetchall()
                return [dict(r) for r in rows]
        except Exception as e:
            logging.error(f"读取历史数据失败: {e}")
            return []
