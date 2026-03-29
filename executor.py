import logging
import os
import shutil
import subprocess
from dataclasses import dataclass

from send2trash import send2trash

from database import HabitDatabase
from watcher import mark_path_as_processed

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)

# 当历史命中不足时用于本地兜底
FALLBACK_CATEGORIES = {
    ".sav": "毕业论文与实证数据",
    ".dta": "毕业论文与实证数据",
    ".xlsx": "毕业论文与实证数据",
    ".csv": "毕业论文与实证数据",
    ".json": "丝路智赢项目组",
    ".yaml": "丝路智赢项目组",
    ".py": "技术代码",
    ".pdf": "文献阅读",
}


@dataclass
class ActionRecord:
    action_type: str
    items: list[tuple[str, str]]


class FileExecutor:
    """
    动作执行层：
    1. 安全移动（同名自动加 (1)）。
    2. 一键删除（移入回收站）。
    3. 维护最近 10 次撤销栈。
    4. 提供撤销入口。
    """

    def __init__(self, base_target_dir: str):
        self.base_target_dir = base_target_dir
        self.history: list[ActionRecord] = []
        self.db = HabitDatabase()

    def get_recommendation(self, file_path: str) -> tuple[str, str]:
        """
        本地推荐：优先历史习惯，其次兜底分类。
        返回：推荐路径、推荐文件夹名。
        """
        best_rec = self.db.get_best_recommendation(file_path)
        if best_rec:
            if os.path.isabs(best_rec):
                return best_rec, os.path.basename(best_rec)
            return os.path.join(self.base_target_dir, best_rec), best_rec

        _, ext = os.path.splitext(file_path)
        ext = ext.lower()
        folder_name = FALLBACK_CATEGORIES.get(ext, "其他归档")
        return os.path.join(self.base_target_dir, folder_name), folder_name

    def get_recommendation_with_confidence(self, file_path: str) -> tuple[str, str, bool]:
        """
        返回：推荐路径、推荐名称、是否弱命中。

        弱命中条件：
        1. 无历史记录。
        2. 最高命中次数小于 2。
        3. 最高命中占比小于 0.6。
        """
        rec_path, rec_name = self.get_recommendation(file_path)
        top_folder, top_hit, total_hit = self.db.get_recommendation_stats(file_path)

        if not top_folder:
            return rec_path, rec_name, True

        confidence = (top_hit / total_hit) if total_hit > 0 else 0.0
        is_weak = top_hit < 2 or confidence < 0.6
        return rec_path, rec_name, is_weak

    def get_llm_folder_candidates(self) -> list[str]:
        """为 LLM 提供用户常用文件夹名候选。"""
        candidates: list[str] = []

        try:
            for folder in self.db.get_common_target_folders(limit=20):
                name = os.path.basename(folder) if os.path.isabs(folder) else folder
                if name:
                    candidates.append(name)

            if os.path.isdir(self.base_target_dir):
                for item in os.listdir(self.base_target_dir):
                    full = os.path.join(self.base_target_dir, item)
                    if os.path.isdir(full):
                        candidates.append(item)
        except Exception as exc:
            logging.error(f"构建 LLM 候选文件夹失败: {exc}")

        seen = set()
        result = []
        for it in candidates:
            x = (it or "").strip()
            if not x or x in seen:
                continue
            seen.add(x)
            result.append(x)
        return result

    def _get_safe_target_path(self, target_dir: str, file_name: str) -> str:
        """同名防碰撞：遇到重名自动追加 (1)、(2)..."""
        base_name, ext = os.path.splitext(file_name)
        target_path = os.path.join(target_dir, file_name)
        counter = 1
        while os.path.exists(target_path):
            target_path = os.path.join(target_dir, f"{base_name}({counter}){ext}")
            counter += 1
        return target_path

    def _check_and_add_git(self, file_path: str, target_dir: str):
        """若目标目录是 Git 仓库，尝试自动 git add。"""
        git_dir = os.path.join(target_dir, ".git")
        if not os.path.isdir(git_dir):
            return

        try:
            subprocess.run(
                ["git", "add", file_path],
                cwd=target_dir,
                capture_output=True,
                text=True,
                check=True,
            )
        except Exception as exc:
            logging.error(f"Git add 失败（忽略，不影响主流程）: {exc}")

    def _push_history(self, record: ActionRecord) -> None:
        self.history.append(record)
        if len(self.history) > 10:
            self.history = self.history[-10:]

    def move_files(self, file_paths: list[str], target_dir: str, action_type: str = "move") -> bool:
        """
        执行安全移动。

        action_type:
        1. move: 普通移动。
        2. new: 新建目标文件夹后移动。
        """
        if not os.path.exists(target_dir):
            try:
                os.makedirs(target_dir, exist_ok=True)
            except Exception as exc:
                logging.error(f"创建目标目录失败: {target_dir}, err={exc}")
                return False

        moved_pairs: list[tuple[str, str]] = []

        for src_path in file_paths:
            try:
                if not src_path or not os.path.exists(src_path):
                    continue

                file_name = os.path.basename(src_path)
                safe_target_path = self._get_safe_target_path(target_dir, file_name)

                shutil.move(src_path, safe_target_path)
                moved_pairs.append((src_path, safe_target_path))

                # 软件自身移动后立即登记，避免 watcher 重复触发
                try:
                    mark_path_as_processed(safe_target_path)
                except Exception as pool_exc:
                    logging.error(f"登记已处理池失败（不影响主流程）: {safe_target_path}, err={pool_exc}")

                self.db.record_habit(src_path, target_dir)
                self.db.record_operation(src_path, safe_target_path, action_type)
            except Exception as exc:
                logging.error(f"移动失败: {src_path}, err={exc}")

        if not moved_pairs:
            return False

        self._push_history(ActionRecord(action_type=action_type, items=moved_pairs))
        self._check_and_add_git(moved_pairs[0][1], target_dir)
        return True

    def delete_files_to_trash(self, file_paths: list[str]) -> int:
        """一键删除：移入系统回收站，不做永久删除。"""
        deleted_pairs: list[tuple[str, str]] = []

        for path in file_paths:
            try:
                if not path or not os.path.exists(path):
                    continue
                send2trash(path)
                self.db.record_operation(path, "VOID", "delete")
                deleted_pairs.append((path, "VOID"))
            except Exception as exc:
                logging.error(f"移入回收站失败: {path}, err={exc}")

        if deleted_pairs:
            self._push_history(ActionRecord(action_type="delete", items=deleted_pairs))
        return len(deleted_pairs)

    def undo_last_action(self) -> tuple[bool, str]:
        """
        撤销最近一次操作。

        1. move/new: 尝试移动回原路径。
        2. delete: 提示当前版本不支持通过本软件撤销。
        """
        if not self.history:
            return False, "暂无可撤销操作"

        last_action = self.history.pop()

        if last_action.action_type == "delete":
            return False, "移入回收站的操作暂不支持在本软件内一键撤销"

        reverted = 0
        target_dirs_involved = set()

        for original_src, current_target in reversed(last_action.items):
            try:
                if not os.path.exists(current_target):
                    continue

                original_dir = os.path.dirname(original_src)
                os.makedirs(original_dir, exist_ok=True)
                target_dirs_involved.add(os.path.dirname(current_target))

                original_name = os.path.basename(original_src)
                safe_revert_path = self._get_safe_target_path(original_dir, original_name)

                shutil.move(current_target, safe_revert_path)

                try:
                    mark_path_as_processed(safe_revert_path)
                except Exception as pool_exc:
                    logging.error(f"撤销后登记已处理池失败（不影响主流程）: {safe_revert_path}, err={pool_exc}")

                self.db.record_operation(current_target, safe_revert_path, "undo")
                reverted += 1
            except Exception as exc:
                logging.error(f"撤销单文件失败: {current_target}, err={exc}")

        for folder in target_dirs_involved:
            try:
                if os.path.isdir(folder) and not os.listdir(folder):
                    os.rmdir(folder)
            except OSError:
                pass

        if reverted == 0:
            return False, "未能撤销（目标文件可能已被手动移动或删除）"
        return True, f"已撤销 {reverted} 个文件"

    def undo_last_batch(self):
        """兼容旧接口。"""
        return self.undo_last_action()
