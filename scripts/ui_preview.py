"""Launch an isolated Autosorter workspace populated with harmless sample data."""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

PREVIEW_ROOT = Path(tempfile.mkdtemp(prefix="autosorter-ui-preview-"))
os.environ["AUTOSORTER_DATA_DIR"] = str(PREVIEW_ROOT / "data")

from PyQt6.QtWidgets import QApplication

import config as cfg
import ui as ui_module
from automation import migrate_rule
from database import HabitDatabase
from executor import FileExecutor
from workspace_redesign import ModernWorkspaceWindow


class PreviewController:
    def __init__(self) -> None:
        source = PREVIEW_ROOT / "待整理" / "图片素材"
        source.mkdir(parents=True)
        for name in ("IMG_20260412_145632.jpg", "风景_山湖.png", "产品图_01.jpeg", "会议记录_白板.jpg"):
            (source / name).write_bytes(b"preview")
        target = PREVIEW_ROOT / "整理完成"
        rule = migrate_rule({
            "name": "图片文件 → 按类型归档（审批）",
            "field": "文件扩展名", "operator": "是", "value": ".jpg,.jpeg,.png",
            "action": "移动到", "target": str(target), "enabled": True,
        })
        self.runtime_config = {
            "rules": [rule],
            "content": {"ocr_enabled": False, "cloud_enabled": False},
            "governance": {"roots": [], "large_file_bytes": 1024**3, "stale_days": 180},
        }
        self.watch_dirs = [str(source)]
        self.target_dir = str(target)
        self.db = HabitDatabase(str(PREVIEW_ROOT / "preview.db"))
        self.executor = FileExecutor(self.target_dir, [rule])
        self.executor.db = self.db

    def on_rules_changed(self, rules):
        self.runtime_config["rules"] = rules
        self.executor.set_rules(rules)

    def set_theme_mode(self, mode, notify=True):
        ui_module._current_theme_is_dark = mode == "dark"
        window.refresh_theme()

    def scan_custom_folder(self):
        pass

    def scan_unclassified_files(self):
        pass

    def on_undo_last_action(self):
        pass

    def on_undo_history_records(self, _records):
        pass

    def on_perform_move(self, files, target):
        self.executor.move_files(files, target)

    def on_delete_files(self, _files):
        pass

    def on_ignore_files(self, _files):
        pass

    def show_success_toast(self):
        pass


if __name__ == "__main__":
    app = QApplication(sys.argv)
    controller = PreviewController()
    window = ModernWorkspaceWindow(controller)
    window.open_tab("rules")
    window.rules_panel.preview_paths = [
        str(path) for path in Path(controller.watch_dirs[0]).iterdir() if path.is_file()
    ]
    window.rules_panel._preview()
    window.show()
    raise SystemExit(app.exec())
