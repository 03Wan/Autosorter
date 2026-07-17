import logging
import os
import shutil
import subprocess
import base64
import datetime
import uuid
from glob import glob
from dataclasses import dataclass
from send2trash import send2trash

from database import HabitDatabase
from rule_engine import first_match, validate_rules
from watcher import mark_path_as_processed
from automation import ExecutionPlan, validate_plan_item

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)

# 当历史命中不足时用于本地兜底（按扩展名推荐到通用业务目录）
FALLBACK_CATEGORIES = {
    # 文档
    ".doc": "文档",
    ".docx": "文档",
    ".wps": "文档",
    ".txt": "文档",
    ".md": "文档",
    ".rtf": "文档",
    ".pdf": "文档",

    # 表格/数据
    ".xls": "表格",
    ".xlsx": "表格",
    ".csv": "表格",
    ".et": "表格",
    ".dta": "表格",
    ".sav": "表格",

    # 演示
    ".ppt": "演示",
    ".pptx": "演示",
    ".dps": "演示",

    # 图片
    ".jpg": "图像与相片",
    ".jpeg": "图像与相片",
    ".png": "图像与相片",
    ".gif": "图像与相片",
    ".webp": "图像与相片",
    ".svg": "图像与相片",
    ".bmp": "图像与相片",

    # 代码
    ".py": "技术代码",
    ".js": "技术代码",
    ".ts": "技术代码",
    ".java": "技术代码",
    ".cpp": "技术代码",
    ".c": "技术代码",
    ".go": "技术代码",
    ".rs": "技术代码",
    ".json": "技术代码",
    ".yaml": "技术代码",
    ".yml": "技术代码",

    # 压缩包
    ".zip": "压缩包",
    ".rar": "压缩包",
    ".7z": "压缩包",
    ".tar": "压缩包",
    ".gz": "压缩包",

    # 音视频
    ".mp3": "音视频",
    ".wav": "音视频",
    ".flac": "音视频",
    ".mp4": "音视频",
    ".mov": "音视频",
    ".mkv": "音视频",
    ".avi": "音视频",
}


@dataclass
class ActionRecord:
    action_type: str
    items: list[tuple[str, str, int]]


@dataclass
class MoveResult:
    requested: int = 0
    succeeded: list[str] | None = None
    failed: list[str] | None = None
    skipped: list[str] | None = None

    def __post_init__(self) -> None:
        self.succeeded = self.succeeded or []
        self.failed = self.failed or []
        self.skipped = self.skipped or []


class FileExecutor:
    """
    动作执行层：
    1. 安全移动（同名自动加 (1)）。
    2. 一键删除（移入回收站）。
    3. 维护最近 10 次撤销栈。
    4. 提供撤销入口。
    """

    def __init__(self, base_target_dir: str, rules: list[dict] | None = None):
        self.base_target_dir = base_target_dir
        self.history: list[ActionRecord] = []
        self.db = HabitDatabase()
        self.rules: list[dict] = []
        self.rules_changed_callback = None
        self.last_move_result = MoveResult()
        self._recommendation_stats_cache: dict[str, tuple[str | None, int, int]] = {}
        self.set_rules(rules or [])

    def set_rules(self, rules: list[dict]) -> None:
        if not rules:
            self.rules = []
            return
        errors = validate_rules(rules)
        if errors:
            logging.error("规则配置无效，已拒绝应用: %s", "; ".join(errors[:5]))
            return
        self.rules = [dict(rule) for rule in rules]

    def get_rule_match(self, file_path: str):
        return first_match(file_path, self.rules)

    def _record_rule_hit(self, matched) -> None:
        if not matched or matched.action != "移动到":
            return
        rule = self.rules[matched.rule_index]
        stats = rule.setdefault("stats", {})
        stats["hits"] = int(stats.get("hits") or 0) + 1
        stats["last_run"] = datetime.datetime.now().isoformat(timespec="minutes")
        if callable(self.rules_changed_callback):
            try:
                self.rules_changed_callback(self.rules)
            except Exception as exc:
                logging.error("持久化规则统计失败: %s", exc)

    def _unique_existing_paths(self, paths: list[str]) -> list[str]:
        """对输入路径去重并过滤不存在项，避免批处理中重复处理同一文件。"""
        seen = set()
        result: list[str] = []
        for raw in paths:
            if not raw:
                continue
            norm = os.path.normcase(os.path.abspath(raw))
            if norm in seen:
                continue
            seen.add(norm)
            if os.path.exists(raw):
                result.append(raw)
        return result

    def _recommendation_stats(self, file_path: str) -> tuple[str | None, int, int]:
        extension = os.path.splitext(file_path)[1].lower()
        if extension not in self._recommendation_stats_cache:
            self._recommendation_stats_cache[extension] = self.db.get_recommendation_stats(file_path)
        return self._recommendation_stats_cache[extension]

    def get_recommendation(self, file_path: str) -> tuple[str, str]:
        """
        本地推荐：优先历史习惯，其次兜底分类。
        返回：推荐路径、推荐文件夹名。
        """
        matched_rule = first_match(file_path, self.rules)
        if matched_rule and matched_rule.action == "移动到" and matched_rule.target:
            target = os.path.abspath(os.path.expanduser(matched_rule.target))
            return target, os.path.basename(os.path.normpath(target)) or matched_rule.rule_name

        best_rec, _, _ = self._recommendation_stats(file_path)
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
        matched_rule = first_match(file_path, self.rules)
        if matched_rule and matched_rule.action == "移动到" and matched_rule.target:
            return rec_path, rec_name, False
        top_folder, top_hit, total_hit = self._recommendation_stats(file_path)

        if not top_folder:
            return rec_path, rec_name, True

        confidence = (top_hit / total_hit) if total_hit > 0 else 0.0
        is_weak = top_hit < 2 or confidence < 0.6
        return rec_path, rec_name, is_weak

    def get_recommendation_details(self, file_path: str) -> dict:
        """Return explainable recommendation evidence for the UI."""
        rec_path, rec_name, weak = self.get_recommendation_with_confidence(file_path)
        matched_rule = first_match(file_path, self.rules)
        if matched_rule and matched_rule.action == "移动到" and matched_rule.target:
            rule = self.rules[matched_rule.rule_index]
            conditions = rule.get("conditions") or [
                {"field": rule.get("field"), "operator": rule.get("operator"), "value": rule.get("value")}
            ]
            evidence = "；".join(
                f"{condition.get('field')} {condition.get('operator')} {condition.get('value')}"
                for condition in conditions if condition.get("field")
            )
            return {
                "path": rec_path,
                "name": rec_name,
                "source": "rule",
                "reason": f"决策来源：本地规则\n命中条件：{evidence}\n执行规则：{matched_rule.rule_name}",
                "confidence": None,
                "weak": False,
            }
        _, top_hit, total_hit = self._recommendation_stats(file_path)
        if total_hit > 0:
            return {
                "path": rec_path,
                "name": rec_name,
                "source": "history",
                "reason": f"决策来源：历史习惯\n统计依据：同类扩展名共 {total_hit} 次操作，其中 {top_hit} 次选择该目录",
                "confidence": int(round((top_hit / total_hit) * 100)),
                "weak": weak,
            }
        return {
            "path": rec_path,
            "name": rec_name,
            "source": "extension",
            "reason": f"决策来源：扩展名兜底\n命中条件：文件扩展名为 {os.path.splitext(file_path)[1].lower() or '无后缀'}\n尚未验证文件正文内容",
            "confidence": None,
            "weak": True,
        }

    def get_extension_target_dir(self, file_path: str, base_dir: str | None = None) -> tuple[str, str]:
        """按文件扩展名 + 年月返回归档目录（扫描批量场景专用）。"""
        _, ext = os.path.splitext(file_path or "")
        ext_name = ext[1:].upper() if ext else "无后缀"

        try:
            ts = os.path.getmtime(file_path)
            dt = datetime.datetime.fromtimestamp(ts)
        except Exception:
            dt = datetime.datetime.now()

        month_folder = f"{dt.year}年{dt.month}月"
        folder_name = os.path.join("扩展名分类", ext_name, month_folder)
        root_dir = base_dir or self.base_target_dir
        return os.path.join(root_dir, folder_name), folder_name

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

    def _push_history(self, record: ActionRecord) -> None:
        self.history.append(record)
        if len(self.history) > 10:
            self.history = self.history[-10:]

    def _restore_from_recycle_bin(self, original_path: str) -> bool:
        """从系统回收站按原路径恢复（Windows）。"""
        if os.path.exists(original_path):
            return True
        if os.name != "nt":
            return False

        original_path = os.path.abspath(original_path)
        original_dir = os.path.dirname(original_path)
        original_name = os.path.basename(original_path)

        ps = f"""
$target = '{original_path.replace("'", "''")}'
$targetDir = '{original_dir.replace("'", "''")}'
$targetName = '{original_name.replace("'", "''")}'

function Normalize-PathText([string]$p) {{
    if (-not $p) {{ return '' }}
    return $p.Trim().TrimEnd('\\').ToLowerInvariant()
}}

function Try-RestoreItem($item) {{
    if (-not $item) {{ return $false }}

    $verbs = @()
    try {{
        $verbs = @($item.Verbs() | ForEach-Object {{ $_.Name }})
    }} catch {{}}

    $restoreVerbs = @()
    foreach ($v in $verbs) {{
        if ($v -match '还原|restore') {{
            $restoreVerbs += $v
        }}
    }}
    if ($restoreVerbs.Count -eq 0) {{
        $restoreVerbs = @('还原','Restore','&Restore')
    }}

    foreach ($verb in $restoreVerbs) {{
        try {{ $item.InvokeVerb($verb) }} catch {{}}
        Start-Sleep -Milliseconds 160
        if (Test-Path $target) {{ return $true }}
    }}
    return $false
}}

$shell = New-Object -ComObject Shell.Application
$bin = $shell.Namespace(0xA)
if (-not $bin) {{
    Write-Output 'MISS'
    exit 0
}}

$nameCol = 0
$origCol = 1
for ($i = 0; $i -lt 40; $i++) {{
    $header = $bin.GetDetailsOf($null, $i)
    if ($header -match 'Name|名称') {{ $nameCol = $i }}
    if ($header -match 'Original Location|原始位置') {{ $origCol = $i }}
}}

$targetDirNorm = Normalize-PathText $targetDir
$candidatesStrict = @()

foreach ($it in @($bin.Items())) {{
    $name = $bin.GetDetailsOf($it, $nameCol)
    if ($name -ne $targetName) {{
        continue
    }}

    $orig = $bin.GetDetailsOf($it, $origCol)
    if ((Normalize-PathText $orig) -eq $targetDirNorm) {{
        $candidatesStrict += $it
    }}
}}

$ok = $false
foreach ($it in $candidatesStrict) {{
    if (Try-RestoreItem $it) {{ $ok = $true; break }}
}}

if (-not $ok) {{
    # 兜底：某些系统 Original Location 列读取不稳定，改为同名尝试。
}}

if ($ok -or (Test-Path $target)) {{ Write-Output 'OK' }} else {{ Write-Output 'MISS' }}
"""
        try:
            encoded = base64.b64encode(ps.encode("utf-16-le")).decode("ascii")
            result = subprocess.run(
                ["powershell", "-NoProfile", "-NonInteractive", "-EncodedCommand", encoded],
                capture_output=True,
                text=True,
                check=False,
            )
            restored = os.path.exists(original_path) or ("OK" in (result.stdout or ""))
            if restored:
                return True
            # 兜底：在某些系统上 COM Verb/本地化会导致还原动作失效，改走文件系统元数据恢复。
            fallback_restored = self._restore_from_recycle_bin_filesystem(original_path)
            if fallback_restored:
                logging.info("回收站恢复已走兜底路径: %s", original_path)
                return True
            logging.error(
                "回收站恢复未命中: path=%s, stdout=%s, stderr=%s",
                original_path,
                (result.stdout or "").strip(),
                (result.stderr or "").strip(),
            )
            return False
        except Exception as exc:
            logging.error(f"从回收站恢复失败: {original_path}, err={exc}")
            return self._restore_from_recycle_bin_filesystem(original_path)

    def _normalize_path(self, path: str) -> str:
        return os.path.normcase(os.path.normpath(path or "")).rstrip("\\")

    def _parse_recycle_info_original_path(self, info_path: str) -> str:
        """解析 Windows 回收站 $I 元数据里的原始路径。"""
        try:
            with open(info_path, "rb") as f:
                data = f.read()
            if len(data) < 32:
                return ""

            # Win7+ $I 文件:
            # [8B version][8B size][8B delete_time][4B path_len][UTF-16LE path]\0
            version = int.from_bytes(data[0:8], "little", signed=False)
            path_offset = 28 if version == 2 else 24
            raw = data[path_offset:]
            text = raw.decode("utf-16-le", errors="ignore").split("\x00", 1)[0].strip()
            if not text:
                return ""
            if len(text) >= 2 and text[1] == ":":
                drive = text[0].upper()
                text = drive + text[1:]
            return text
        except Exception:
            return ""

    def _restore_from_recycle_bin_filesystem(self, original_path: str) -> bool:
        """文件系统兜底恢复：扫描 $Recycle.Bin 并按 $I 元数据定位目标。"""
        if os.name != "nt":
            return False

        target_norm = self._normalize_path(os.path.abspath(original_path))

        try:
            if len(target_norm) < 2 or target_norm[1] != ":":
                return False

            drive_root = target_norm[:2] + "\\"
            recycle_root = os.path.join(drive_root, "$Recycle.Bin")
            if not os.path.isdir(recycle_root):
                return False

            info_candidates = glob(os.path.join(recycle_root, "*", "$I*"))
            for info_path in info_candidates:
                old_path = self._parse_recycle_info_original_path(info_path)
                if not old_path:
                    continue
                if self._normalize_path(old_path) != target_norm:
                    continue

                suffix = os.path.basename(info_path)[2:]
                data_path = os.path.join(os.path.dirname(info_path), "$R" + suffix)
                if not os.path.exists(data_path):
                    continue

                os.makedirs(os.path.dirname(original_path), exist_ok=True)
                if os.path.exists(original_path):
                    return True

                shutil.move(data_path, original_path)
                try:
                    os.remove(info_path)
                except Exception:
                    pass
                return os.path.exists(original_path)

            return False
        except Exception as exc:
            logging.error(f"文件系统兜底恢复失败: {original_path}, err={exc}")
            return False

    def move_files(self, file_paths: list[str], target_dir: str, action_type: str = "move") -> bool:
        """
        执行安全移动。

        action_type:
        1. move: 普通移动。
        2. new: 新建目标文件夹后移动。
        """
        unique_input: list[str] = []
        seen_input: set[str] = set()
        for raw in file_paths:
            if not raw:
                continue
            key = os.path.normcase(os.path.abspath(raw))
            if key not in seen_input:
                seen_input.add(key)
                unique_input.append(raw)
        self.last_move_result = MoveResult(requested=len(unique_input))

        if not os.path.exists(target_dir):
            try:
                os.makedirs(target_dir, exist_ok=True)
            except Exception as exc:
                logging.error(f"创建目标目录失败: {target_dir}, err={exc}")
                self.last_move_result.failed.extend(unique_input)
                for source in unique_input:
                    self.db.record_operation(source, target_dir, action_type, "failed", str(exc))
                return False

        moved_pairs: list[tuple[str, str, int]] = []
        target_dir_abs = os.path.abspath(target_dir)

        existing_paths = self._unique_existing_paths(unique_input)
        existing_keys = {os.path.normcase(os.path.abspath(path)) for path in existing_paths}
        self.last_move_result.failed.extend(
            path for path in unique_input if os.path.normcase(os.path.abspath(path)) not in existing_keys
        )

        for src_path in existing_paths:
            try:
                matched_rule = first_match(src_path, self.rules)
                file_name = os.path.basename(src_path)
                safe_target_path = self._get_safe_target_path(target_dir, file_name)

                # 防御：源和目标同路径时跳过，避免 shutil.move 抛错。
                if os.path.normcase(os.path.abspath(src_path)) == os.path.normcase(os.path.abspath(safe_target_path)):
                    logging.info(f"源目标同路径，跳过: {src_path}")
                    self.last_move_result.skipped.append(src_path)
                    continue

                shutil.move(src_path, safe_target_path)

                # 软件自身移动后立即登记，避免 watcher 重复触发
                try:
                    mark_path_as_processed(safe_target_path)
                except Exception as pool_exc:
                    logging.error(f"登记已处理池失败（不影响主流程）: {safe_target_path}, err={pool_exc}")

                operation_id = self.db.record_operation(src_path, safe_target_path, action_type)
                if not operation_id:
                    try:
                        shutil.move(safe_target_path, src_path)
                    except Exception as rollback_exc:
                        logging.critical(
                            "历史写入失败且文件回滚失败: src=%s, target=%s, err=%s",
                            src_path,
                            safe_target_path,
                            rollback_exc,
                        )
                    self.last_move_result.failed.append(src_path)
                    continue
                moved_pairs.append((src_path, safe_target_path, int(operation_id)))
                self.db.record_habit(src_path, target_dir_abs)
                self._recommendation_stats_cache.pop(os.path.splitext(src_path)[1].lower(), None)
                self._record_rule_hit(matched_rule)
                self.last_move_result.succeeded.append(src_path)
            except Exception as exc:
                logging.error(f"移动失败: {src_path}, err={exc}")
                self.last_move_result.failed.append(src_path)
                self.db.record_operation(src_path, target_dir_abs, action_type, "failed", str(exc))

        if not moved_pairs:
            return False

        self._push_history(ActionRecord(action_type=action_type, items=moved_pairs))
        return True

    def delete_files_to_trash(self, file_paths: list[str]) -> int:
        """一键删除：直接移入系统回收站。"""
        deleted_pairs: list[tuple[str, str, int]] = []

        for path in self._unique_existing_paths(file_paths):
            try:
                send2trash(path)
                marker = "RECYCLE_BIN"
                operation_id = self.db.record_operation(path, marker, "delete")
                if not operation_id:
                    restored = self._restore_from_recycle_bin(path)
                    if not restored:
                        logging.critical("删除后历史写入失败且无法自动恢复: %s", path)
                    continue
                deleted_pairs.append((path, marker, int(operation_id)))
            except Exception as exc:
                logging.error(f"删除到回收站失败: {path}, err={exc}")
                self.db.record_operation(path, "RECYCLE_BIN", "delete", "failed", str(exc))

        if deleted_pairs:
            self._push_history(ActionRecord(action_type="delete", items=deleted_pairs))
        return len(deleted_pairs)

    def execute_plan(self, plan: ExecutionPlan, *, mode: str = "approval") -> MoveResult:
        """Execute an already-previewed immutable plan without overwriting targets."""
        result = MoveResult(requested=len(plan.items))
        moved_pairs: list[tuple[str, str, int]] = []
        batch_id = str(uuid.uuid4())
        run_id = self.db.create_automation_run(plan.rule_id, mode, len(plan.items))
        for item in plan.items:
            if not validate_plan_item(item):
                result.skipped.append(item.source)
                self.db.record_automation_item(run_id, item.source, item.target, "skipped", "文件在预演后发生变化")
                continue
            if os.path.normcase(os.path.abspath(item.source)) == os.path.normcase(os.path.abspath(item.target)):
                result.skipped.append(item.source)
                self.db.record_automation_item(run_id, item.source, item.target, "skipped", "无文件变更动作")
                continue
            if os.path.exists(item.target):
                result.failed.append(item.source)
                self.db.record_automation_item(run_id, item.source, item.target, "failed", "目标已存在")
                continue
            try:
                os.makedirs(os.path.dirname(item.target), exist_ok=True)
                shutil.move(item.source, item.target)
                mark_path_as_processed(item.target)
                operation_id = self.db.record_operation(
                    item.source,
                    item.target,
                    "move",
                    batch_id=batch_id,
                    rule_id=item.rule_id,
                    plan_summary="; ".join(item.reasons),
                )
                if not operation_id:
                    shutil.move(item.target, item.source)
                    result.failed.append(item.source)
                    self.db.record_automation_item(run_id, item.source, item.target, "failed", "历史写入失败，已回滚")
                    continue
                moved_pairs.append((item.source, item.target, int(operation_id)))
                result.succeeded.append(item.source)
                self.db.record_automation_item(run_id, item.source, item.target, "completed", operation_id=int(operation_id))
            except Exception as exc:
                logging.error("执行自动化计划失败: %s -> %s: %s", item.source, item.target, exc)
                result.failed.append(item.source)
                self.db.record_automation_item(run_id, item.source, item.target, "failed", str(exc))
        if moved_pairs:
            self._push_history(ActionRecord(action_type="move", items=moved_pairs))
        self.last_move_result = result
        status = "completed" if not result.failed else ("partial" if result.succeeded else "failed")
        self.db.finish_automation_run(run_id, len(result.succeeded), status)
        return result

    def undo_last_action(self) -> tuple[bool, str]:
        """
        撤销最近一次操作。

        1. move/new: 尝试移动回原路径。
        2. delete: 从暂存区恢复到原路径。
        """
        if not self.history:
            return False, "暂无可撤销操作"

        last_action = self.history[-1]

        reverted = 0
        remaining_items: list[tuple[str, str, int]] = []
        target_dirs_involved = set()

        for item in reversed(last_action.items):
            original_src, current_target, operation_id = item
            try:
                if last_action.action_type == "delete":
                    if self._restore_from_recycle_bin(original_src):
                        try:
                            mark_path_as_processed(original_src)
                        except Exception as pool_exc:
                            logging.error(f"撤销删除后登记已处理池失败（不影响主流程）: {original_src}, err={pool_exc}")
                        self.db.record_operation("RECYCLE_BIN", original_src, "undo")
                        self.db.mark_operation_undone(operation_id)
                        reverted += 1
                    else:
                        remaining_items.append(item)
                    continue

                if not os.path.exists(current_target):
                    remaining_items.append(item)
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
                self.db.mark_operation_undone(operation_id)
                reverted += 1
            except Exception as exc:
                logging.error(f"撤销单文件失败: {current_target}, err={exc}")
                remaining_items.append(item)

        for folder in target_dirs_involved:
            try:
                if os.path.isdir(folder) and not os.listdir(folder):
                    os.rmdir(folder)
            except OSError:
                pass

        if reverted == 0:
            return False, "未能撤销（目标文件可能已被手动移动或删除）"
        if remaining_items:
            last_action.items = list(reversed(remaining_items))
            return True, f"已撤销 {reverted} 个文件，{len(remaining_items)} 个仍可重试"
        self.history.pop()
        return True, f"已撤销 {reverted} 个文件"

    def undo_last_batch(self):
        """兼容旧接口。"""
        return self.undo_last_action()

    def undo_operations(self, operations: list[dict]) -> tuple[bool, str]:
        """按历史记录撤销指定操作，支持单条或多条。"""
        if not operations:
            return False, "未选择可撤销记录"

        # 撤销时优先从新到旧，降低路径冲突概率
        ordered = sorted(
            [op for op in operations if isinstance(op, dict)],
            key=lambda x: int(x.get("id", 0)),
            reverse=True,
        )

        reverted = 0
        skipped = 0

        for op in ordered:
            op_type = (op.get("op_type") or "").strip().lower()
            old_path = (op.get("old_path") or "").strip()
            new_path = (op.get("new_path") or "").strip()
            operation_id = int(op.get("id") or 0)

            if op_type == "undo" or (op.get("status") or "completed") != "completed" or op.get("undone_at"):
                skipped += 1
                continue

            if op_type == "delete":
                if not old_path:
                    skipped += 1
                    continue
                try:
                    if self._restore_from_recycle_bin(old_path):
                        try:
                            mark_path_as_processed(old_path)
                        except Exception as pool_exc:
                            logging.error(f"历史撤销删除登记已处理池失败（不影响主流程）: {old_path}, err={pool_exc}")
                        self.db.record_operation("RECYCLE_BIN", old_path, "undo")
                        if operation_id:
                            self.db.mark_operation_undone(operation_id)
                        reverted += 1
                    else:
                        skipped += 1
                except Exception as exc:
                    logging.error(f"历史撤销删除失败: old={old_path}, err={exc}")
                    skipped += 1
                continue

            # 仅当目标文件仍在 new_path 才能回滚
            if not new_path or not os.path.exists(new_path):
                skipped += 1
                continue

            try:
                original_dir = os.path.dirname(old_path)
                if not original_dir:
                    # 兜底：历史数据若缺少目录信息，回落到当前归档根目录。
                    original_dir = self.base_target_dir
                os.makedirs(original_dir, exist_ok=True)

                original_name = os.path.basename(old_path)
                safe_revert_path = self._get_safe_target_path(original_dir, original_name)

                shutil.move(new_path, safe_revert_path)

                try:
                    mark_path_as_processed(safe_revert_path)
                except Exception as pool_exc:
                    logging.error(f"历史撤销登记已处理池失败（不影响主流程）: {safe_revert_path}, err={pool_exc}")

                self.db.record_operation(new_path, safe_revert_path, "undo")
                if operation_id:
                    self.db.mark_operation_undone(operation_id)
                reverted += 1
            except Exception as exc:
                logging.error(f"历史撤销失败: old={old_path}, new={new_path}, err={exc}")
                skipped += 1

        if reverted == 0:
            return False, "未撤销成功（可能是删除记录或文件已不存在）"

        if skipped > 0:
            return True, f"已撤销 {reverted} 条，跳过 {skipped} 条"
        return True, f"已撤销 {reverted} 条"
