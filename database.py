import sqlite3
import os
import logging
from typing import Optional

class HabitDatabase:
    """
    【PRD 3.4 & 4】数据隐私纯本地化 SQLite 智能推荐引擎
    记录并统计用户对不同后缀名文件的归类习惯，动态提供最符合直觉的推荐。
    """
    def __init__(self, db_path="autosorter_habits.db"):
        self.db_path = db_path
        self._init_db()

    def _init_db(self):
        """初始化轻量级数据库表结构"""
        try:
            with sqlite3.connect(self.db_path) as conn:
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
                        op_type TEXT
                    )
                """)
                conn.commit()
        except Exception as e:
            logging.error(f"初始化本地习惯数据库失败: {e}")

    def record_habit(self, file_path: str, target_folder: str):
        """
        当用户执行了一次成功的文件归类后，调用此方法记录习惯权重
        """
        _, ext = os.path.splitext(file_path)
        ext = ext.lower()
        if not ext:
            return  # 没有后缀的文件不参与习惯统计
            
        try:
            with sqlite3.connect(self.db_path) as conn:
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
        except Exception as e:
            logging.error(f"记录归类习惯时发生异常: {e}")

    def get_best_recommendation(self, file_path: str) -> Optional[str]:
        """
        基于历史最高频次，为该文件预测最佳目标路径。
        如果没有历史记录，返回 None，由上层提供兜底默认值。
        """
        _, ext = os.path.splitext(file_path)
        ext = ext.lower()
        
        try:
            with sqlite3.connect(self.db_path) as conn:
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
            with sqlite3.connect(self.db_path) as conn:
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
            with sqlite3.connect(self.db_path) as conn:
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

    def record_operation(self, old_path: str, new_path: str, op_type: str):
        """记录每一次具体的文件变动轨迹"""
        try:
            with sqlite3.connect(self.db_path) as conn:
                cursor = conn.cursor()
                cursor.execute("""
                    INSERT INTO operations (old_path, new_path, op_type)
                    VALUES (?, ?, ?)
                """, (old_path, new_path, op_type))
                conn.commit()
        except Exception as e:
            logging.error(f"记录操作历史失败: {e}")

    def get_history(self, limit=100) -> list[dict]:
        """按时间倒序获取最近的操作历史"""
        try:
            with sqlite3.connect(self.db_path) as conn:
                conn.row_factory = sqlite3.Row
                cursor = conn.cursor()
                cursor.execute("""
                    SELECT id, datetime(timestamp, 'localtime') as ts, old_path, new_path, op_type
                    FROM operations 
                    ORDER BY id DESC LIMIT ?
                """, (limit,))
                rows = cursor.fetchall()
                return [dict(r) for r in rows]
        except Exception as e:
            logging.error(f"读取历史数据失败: {e}")
            return []
