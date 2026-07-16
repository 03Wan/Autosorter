import sys
import os
import json
import shutil
import subprocess
import logging
import time
import threading
import tempfile
import re
from urllib.parse import urlparse
from typing import Optional
import requests

from PyQt6.QtWidgets import QApplication, QSystemTrayIcon, QMenu, QStyle, QDialog, QWidget, QVBoxLayout, QHBoxLayout, QLabel, QTabWidget, QPushButton, QTabBar, QMessageBox
from PyQt6.QtGui import QAction, QIcon
from PyQt6.QtCore import Qt, QObject, pyqtSignal, QTimer, QLockFile, QDir, QPoint, QSize, QEvent, QRect

import config as cfg
from watcher import start_watcher, stop_watcher
from ui import ToastNotification, SuccessToast, ScanResultDialog, get_current_theme
import ui as ui_module
from executor import FileExecutor
from onboarding import OnboardingWizard
from settings_dialog import SettingsDialog
from history_dialog import HistoryDialog
from database import HabitDatabase
from app.llm.llm_router import build_default_router
from workspace_redesign import ModernWorkspaceWindow

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - [%(threadName)s] - %(levelname)s - %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S'
)

APP_VERSION = "1.5.0"
UPDATE_CHECK_DELAY_MS = 8000


def _default_update_config() -> dict:
    return {
        "provider": "gitee",
        "owner": "Upp365",
        "repo": "Autosorter",
        "access_token": "",
        "manifest_url": "",
        "asset_name": "Autosorter.exe",
        "check_timeout_seconds": 12,
    }


def _is_system_dark_mode() -> bool:
    app = QApplication.instance()
    if not app:
        return False
    try:
        return app.styleHints().colorScheme() == Qt.ColorScheme.Dark
    except Exception:
        return False


def _resolve_theme_dark_flag(theme_name: str) -> bool:
    name = (theme_name or "light").strip().lower()
    if name == "system":
        return _is_system_dark_mode()
    return name == "dark"


def _runtime_base_dir() -> str:
    if getattr(sys, "frozen", False):
        # 打包后将运行配置放到 exe 同目录，方便携带与迁移。
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.abspath(__file__))


RUNTIME_CONFIG_FILE = os.path.join(_runtime_base_dir(), "config.json")
USER_INIT_MARKER_FILE = os.path.join(_runtime_base_dir(), ".autosorter_user_initialized")
SHOW_ALL_SIGNAL_FILE = os.path.join(QDir.tempPath(), "Autosorter.show_all.signal")
INSTALLED_EXE_FILE = os.path.join(_runtime_base_dir(), "Autosorter", "Autosorter.exe")
INSTALL_META_FILE = os.path.join(_runtime_base_dir(), "install_meta.json")
_single_instance_lock: Optional[QLockFile] = None
SCAN_EXECUTABLE_EXTENSIONS = {
    ".exe", ".msi", ".bat", ".cmd", ".com", ".scr", ".ps1", ".vbs", ".jar"
}


def _version_key(version: str) -> tuple[int, ...]:
    cleaned = (version or "").strip().lstrip("vV")
    if not cleaned:
        return (0,)
    parts = [int(x) for x in re.findall(r"\d+", cleaned)]
    return tuple(parts) if parts else (0,)


def _is_newer_version(current_version: str, latest_version: str) -> bool:
    return _version_key(latest_version) > _version_key(current_version)


def resource_path(relative_path):
    """ Get absolute path to resource, works for dev and for PyInstaller """
    try:
        # PyInstaller creates a temp folder and stores path in _MEIPASS
        base_path = sys._MEIPASS
    except Exception:
        base_path = os.path.dirname(os.path.abspath(__file__))

    return os.path.join(base_path, relative_path)


def _load_installed_executable_path() -> str:
    try:
        if not os.path.exists(INSTALL_META_FILE):
            return ""
        with open(INSTALL_META_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        path = data.get("installed_exe", "") if isinstance(data, dict) else ""
        return path if isinstance(path, str) else ""
    except Exception as e:
        logging.warning(f"读取安装路径元数据失败: {e}")
        return ""


def _save_installed_executable_path(path: str):
    try:
        os.makedirs(os.path.dirname(INSTALL_META_FILE), exist_ok=True)
        with open(INSTALL_META_FILE, "w", encoding="utf-8") as f:
            json.dump({"installed_exe": path}, f, ensure_ascii=False, indent=2)
    except Exception as e:
        logging.warning(f"写入安装路径元数据失败: {e}")


def _normalize_install_dir(raw_dir: str) -> str:
    path = os.path.abspath((raw_dir or "").strip())
    if not path:
        return ""
    if os.path.basename(path).lower() != "autosorter":
        path = os.path.join(path, "Autosorter")
    return path


def _default_install_dir() -> str:
    return _normalize_install_dir(os.path.dirname(os.path.abspath(INSTALLED_EXE_FILE)))


def _load_install_dir_from_runtime(runtime_config: dict | None) -> str:
    if not isinstance(runtime_config, dict):
        return ""
    install_cfg = runtime_config.get("installation", {})
    if not isinstance(install_cfg, dict):
        return ""
    return _normalize_install_dir(str(install_cfg.get("install_dir", "")))


def _resolve_install_target_exe(current_exe: str, runtime_config: dict | None = None) -> str:
    saved = _load_installed_executable_path().strip()
    default_target = os.path.abspath(INSTALLED_EXE_FILE)
    preferred_dir = _load_install_dir_from_runtime(runtime_config) or _default_install_dir()
    preferred_target = os.path.join(preferred_dir, "Autosorter.exe")

    current_exe = os.path.abspath(current_exe)
    if os.path.normcase(os.path.dirname(current_exe)) == os.path.normcase(preferred_dir):
        _save_installed_executable_path(current_exe)
        return current_exe

    if saved:
        return os.path.abspath(saved)

    if os.path.normcase(current_exe) == os.path.normcase(default_target):
        _save_installed_executable_path(default_target)
        return default_target

    _save_installed_executable_path(preferred_target)
    return os.path.abspath(preferred_target)


def ensure_installed_executable(runtime_config: dict | None = None) -> bool:
    """Windows 打包版：安装到独立目录，后续自动覆盖该目录并启动目标程序。"""
    if not getattr(sys, "frozen", False) or sys.platform != "win32":
        return False

    current_exe = os.path.abspath(sys.executable)
    target_exe = _resolve_install_target_exe(current_exe, runtime_config)

    if os.path.normcase(current_exe) == os.path.normcase(target_exe):
        return False

    try:
        global _single_instance_lock
        target_dir = os.path.dirname(target_exe)
        os.makedirs(target_dir, exist_ok=True)

        # 先将本次引导结果写入目标目录，避免重启后因缺少运行配置再次进入引导页。
        if isinstance(runtime_config, dict):
            try:
                install_cfg = runtime_config.get("installation", {})
                if not isinstance(install_cfg, dict):
                    install_cfg = {}
                install_cfg["install_dir"] = target_dir
                runtime_config["installation"] = install_cfg

                target_runtime_file = os.path.join(target_dir, "config.json")
                with open(target_runtime_file, "w", encoding="utf-8") as f:
                    json.dump(runtime_config, f, ensure_ascii=False, indent=2)

                target_marker_file = os.path.join(target_dir, ".autosorter_user_initialized")
                with open(target_marker_file, "w", encoding="utf-8") as f:
                    f.write("initialized")
            except Exception as cfg_err:
                logging.warning(f"写入目标运行配置失败: {cfg_err}")

        try:
            target_meta = os.path.join(target_dir, "install_meta.json")
            with open(target_meta, "w", encoding="utf-8") as f:
                json.dump({"installed_exe": target_exe}, f, ensure_ascii=False, indent=2)
        except Exception as meta_err:
            logging.warning(f"写入目标安装元数据失败: {meta_err}")

        source_dir = os.path.dirname(current_exe)
        source_inner = os.path.join(source_dir, "_internal")
        if os.path.isdir(source_inner):
            shutil.copytree(source_dir, target_dir, dirs_exist_ok=True)
        else:
            shutil.copy2(current_exe, target_exe)
            # onefile 模式下同步迁移运行配置，确保配置和 exe 放在同一目录。
            sidecar_files = ["config.json", ".autosorter_user_initialized", "install_meta.json"]
            for name in sidecar_files:
                src = os.path.join(source_dir, name)
                dst = os.path.join(target_dir, name)
                if os.path.exists(src):
                    try:
                        shutil.copy2(src, dst)
                    except Exception as copy_err:
                        logging.warning(f"复制运行配置失败({name}): {copy_err}")

        _save_installed_executable_path(target_exe)
        if _single_instance_lock is not None:
            _single_instance_lock.unlock()
            _single_instance_lock = None
        subprocess.Popen([target_exe], cwd=target_dir)

        # 安装切换成功后，清理源目录中的运行侧边文件，避免用户看到重复记录。
        source_dir = os.path.dirname(current_exe)
        if os.path.normcase(source_dir) != os.path.normcase(target_dir):
            for name in ("config.json", ".autosorter_user_initialized", "install_meta.json"):
                stale_path = os.path.join(source_dir, name)
                if not os.path.exists(stale_path):
                    continue
                try:
                    os.remove(stale_path)
                except Exception as cleanup_err:
                    logging.warning(f"清理源目录残留文件失败({name}): {cleanup_err}")

        return True
    except Exception as e:
        logging.error(f"自动覆盖安装失败，将继续运行当前 exe: {e}")
        return False


def acquire_single_instance_lock() -> bool:
    """防止重复运行：同一用户会话仅允许一个 Autosorter 实例。"""
    global _single_instance_lock

    lock_path = os.path.join(QDir.tempPath(), "Autosorter.instance.lock")
    lock = QLockFile(lock_path)
    lock.setStaleLockTime(0)
    if not lock.tryLock(100):
        return False

    _single_instance_lock = lock
    return True


def get_user_known_folders():
    """通过 Windows 注册表精准定位桌面/下载/文档，无论用户迁移到哪个盘"""
    home = os.path.expanduser("~")
    dirs = {
        "Downloads": os.path.join(home, "Downloads"),
        "Desktop": os.path.join(home, "Desktop"),
        "Documents": os.path.join(home, "Documents")
    }
    if sys.platform == 'win32':
        import winreg
        try:
            key_path = r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders"
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key_path) as key:
                try:
                    v, _ = winreg.QueryValueEx(key, "Desktop")
                    dirs["Desktop"] = os.path.expandvars(v)
                except Exception: pass
                try:
                    v, _ = winreg.QueryValueEx(key, "Personal")
                    dirs["Documents"] = os.path.expandvars(v)
                except Exception: pass
                try:
                    v, _ = winreg.QueryValueEx(key, "{374DE290-123F-4565-9164-39C4925E467B}")
                    dirs["Downloads"] = os.path.expandvars(v)
                except Exception: pass
        except Exception as e:
            logging.error(f"注册表解析异常，防御性回退: {e}")
    return dirs


def load_runtime_config() -> dict:
    if not os.path.exists(RUNTIME_CONFIG_FILE):
        return {}
    try:
        with open(RUNTIME_CONFIG_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
            return data if isinstance(data, dict) else {}
    except Exception as e:
        logging.error(f"读取 config.json 失败: {e}")
        return {}


def save_runtime_config(data: dict):
    try:
        with open(RUNTIME_CONFIG_FILE, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
    except Exception as e:
        logging.error(f"保存 config.json 失败: {e}")


def has_user_initialized() -> bool:
    return os.path.exists(USER_INIT_MARKER_FILE)


def mark_user_initialized():
    try:
        with open(USER_INIT_MARKER_FILE, "w", encoding="utf-8") as f:
            f.write("initialized")
    except Exception as e:
        logging.error(f"写入初始化标记失败: {e}")


def ensure_runtime_onboarding(kf: dict) -> tuple[dict, bool]:
    """首次启动检查：首次运行或 runtime 未完成时弹出引导。"""
    runtime = load_runtime_config()
    need_onboarding = (not has_user_initialized()) or cfg.is_first_run() or not runtime.get("onboarding_done") or not runtime.get("initialized_by_user")
    if not need_onboarding:
        return runtime, False

    wizard = OnboardingWizard(kf, default_install_dir=_default_install_dir())
    if wizard.exec() == OnboardingWizard.DialogCode.Accepted and wizard.result_payload:
        payload = dict(wizard.result_payload)
        payload["initialized_by_user"] = True

        existing_update = runtime.get("update", {}) if isinstance(runtime.get("update", {}), dict) else {}
        payload_update = payload.get("update", {}) if isinstance(payload.get("update", {}), dict) else {}
        merged_update = _default_update_config()
        merged_update.update(existing_update)
        merged_update.update(payload_update)
        payload["update"] = merged_update

        save_runtime_config(payload)
        mark_user_initialized()
        return payload, True

    default_watch = kf.get("Downloads", os.path.join(os.path.expanduser("~"), "Downloads"))

    fallback = {
        "onboarding_done": False,
        "initialized_by_user": False,
        "watch_dirs": [default_watch],
        "llm": {
            "provider": "openai",
            "api_key": "YOUR_API_KEY",
            "base_url": "https://api.openai.com/v1",
            "model": "gpt-4o-mini",
        },
        "installation": {
            "install_dir": _default_install_dir(),
        },
        "update": _default_update_config(),
    }
    save_runtime_config(fallback)
    return fallback, True


def apply_runtime_startup_preferences(controller, runtime_config: dict):
    """消费引导页启动偏好，仅在首次完成引导后执行一次。"""
    if not isinstance(runtime_config, dict):
        return

    startup_cfg = runtime_config.get("startup", {})
    if not isinstance(startup_cfg, dict):
        return

    try:
        if startup_cfg.get("enabled"):
            controller.enable_startup_silently()

        if startup_cfg.get("create_shortcut"):
            controller.create_desktop_shortcut()
            startup_cfg["create_shortcut"] = False
            runtime_config["startup"] = startup_cfg
            save_runtime_config(runtime_config)
    except Exception as e:
        logging.error(f"应用引导启动偏好失败: {e}")


class FileReadySignaler(QObject):
    file_ready = pyqtSignal(str)


class DetachableTabBar(QTabBar):
    detach_requested = pyqtSignal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._press_index = -1
        self._press_pos = QPoint()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._press_index = self.tabAt(event.pos())
            self._press_pos = event.pos()
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._press_index >= 0 and (event.buttons() & Qt.MouseButton.LeftButton):
            moved = (event.pos() - self._press_pos).manhattanLength()
            if moved >= QApplication.startDragDistance():
                outside = not self.rect().adjusted(-20, -20, 20, 20).contains(event.pos())
                if outside:
                    idx = self._press_index
                    self._press_index = -1
                    self.detach_requested.emit(idx)
                    return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        self._press_index = -1
        super().mouseReleaseEvent(event)


class DetachedTabWindow(QDialog):
    def __init__(self, owner, tab_key: str, tab_label: str, page: QWidget):
        super().__init__(None)
        self.owner = owner
        self.tab_key = tab_key
        self.page = page
        self._dragging = False
        self._drag_offset = QPoint()
        self.setWindowTitle(f"Autosorter - {tab_label}")
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, True)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, False)
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.Window)
        self.resize(980, 700)
        if owner.windowIcon() and not owner.windowIcon().isNull():
            self.setWindowIcon(owner.windowIcon())

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        self.root_card = QWidget()
        self.root_card.setObjectName("detachedRootCard")
        root_layout = QVBoxLayout(self.root_card)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        self.header_bar = QWidget()
        self.header_bar.setObjectName("detachedHeaderBar")
        self.header_bar.setFixedHeight(52)
        hl = QHBoxLayout(self.header_bar)
        hl.setContentsMargins(14, 0, 10, 0)
        self.title_label = QLabel(f"  Autosorter - {tab_label}")
        self.title_label.setStyleSheet("font-size: 16px; font-weight: 900;")
        hl.addWidget(self.title_label)
        hl.addStretch(1)

        self.btn_min = QPushButton("−")
        self.btn_min.setObjectName("detachedWindowBtn")
        self.btn_min.setToolTip("最小化")
        self.btn_max = QPushButton("□")
        self.btn_max.setObjectName("detachedWindowBtn")
        self.btn_max.setToolTip("最大化/还原")
        self.btn_close = QPushButton("×")
        self.btn_close.setObjectName("detachedWindowBtnClose")
        self.btn_close.setToolTip("关闭")
        self.btn_min.clicked.connect(self.showMinimized)
        self.btn_max.clicked.connect(self._toggle_max_restore)
        self.btn_close.clicked.connect(self.close)
        hl.addWidget(self.btn_min)
        hl.addWidget(self.btn_max)
        hl.addWidget(self.btn_close)

        self.page.setParent(self.root_card)
        root_layout.addWidget(self.header_bar)
        root_layout.addWidget(self.page, 1)
        outer.addWidget(self.root_card, 1)
        self.page.show()

    def refresh_theme(self):
        theme = get_current_theme()
        self.setStyleSheet(
            f"""
            QDialog {{ background: {theme.get('panel_bg', theme['bg_color'])}; }}
            QWidget {{
                color: {theme['text_color']};
                font-family: "Microsoft YaHei", "Segoe UI";
                background: transparent;
            }}
            QWidget#detachedRootCard {{
                background: {theme.get('panel_bg', theme['bg_color'])};
                border: 1px solid {theme['border_color']};
                border-radius: 0px;
            }}
            QWidget#detachedHeaderBar {{
                background: {theme['list_select']};
                border-top-left-radius: 16px;
                border-top-right-radius: 16px;
            }}
            QPushButton#detachedWindowBtn, QPushButton#detachedWindowBtnClose {{
                background-color: {theme['btn_bg']};
                color: {theme['btn_text']};
                border: 1px solid {theme['border_color']};
                border-radius: 8px;
                min-width: 38px;
                max-width: 38px;
                min-height: 30px;
                max-height: 30px;
                font-size: 15px;
                font-weight: 900;
            }}
            QPushButton#detachedWindowBtn:hover {{
                background-color: {theme['list_select']};
                color: {theme['text_color']};
                border: 1px solid {theme['border_color']};
            }}
            QPushButton#detachedWindowBtnClose:hover {{
                background-color: #E64553;
                color: #FFFFFF;
                border: 1px solid #E64553;
            }}
            """
        )
        if self.tab_key == "scan" and self.owner.scan_panel and hasattr(self.owner.scan_panel, "init_style"):
            self.owner.scan_panel.init_style()
        if self.tab_key == "settings" and self.owner.settings_panel and hasattr(self.owner.settings_panel, "refresh_theme"):
            self.owner.settings_panel.refresh_theme()
        if self.tab_key == "history" and self.owner.history_panel and hasattr(self.owner.history_panel, "refresh_theme"):
            self.owner.history_panel.refresh_theme()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            pos = event.position().toPoint()
            if self.header_bar.geometry().contains(pos):
                self._dragging = True
                self._drag_offset = pos
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._dragging and event.buttons() & Qt.MouseButton.LeftButton:
            global_pos = event.globalPosition().toPoint()
            self.move(global_pos - self._drag_offset)
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        self._dragging = False
        super().mouseReleaseEvent(event)

    def _toggle_max_restore(self):
        if self.isMaximized():
            self.showNormal()
        else:
            self.showMaximized()

    def _restore_geometry_after_animated_minimize(self):
        try:
            if self.isMinimized() or self.isMaximized() or self.isFullScreen():
                return
            geo = getattr(self, "_pre_minimize_geometry", None)
            if isinstance(geo, QRect) and geo.width() > 120 and geo.height() > 120:
                self.setGeometry(geo)
        except Exception:
            logging.exception("恢复分离窗口几何失败")
        finally:
            self._restore_geometry_pending = False

    def changeEvent(self, event):
        try:
            if event.type() == QEvent.Type.WindowStateChange:
                pending = bool(getattr(self, "_restore_geometry_pending", False))
                if pending and not self.isMinimized():
                    QTimer.singleShot(0, self._restore_geometry_after_animated_minimize)
            super().changeEvent(event)
        except Exception:
            logging.exception("处理分离窗口状态变化失败")

    def closeEvent(self, event):
        if self.page is not None:
            self.owner.reattach_tab(self.tab_key, self.page)
            self.page = None
        super().closeEvent(event)


class UnifiedWorkspaceWindow(QDialog):
    """将扫描/设置/历史统一到单一窗口并通过标签切换。"""

    def __init__(self, controller):
        super().__init__()
        self.controller = controller
        self.settings_panel: Optional[SettingsDialog] = None
        self.history_panel: Optional[HistoryDialog] = None
        self.scan_panel: Optional[ScanResultDialog] = None
        self.scan_placeholder = QLabel("暂无扫描结果。点击“扫描”后将在此页展示。")
        self._dragging = False
        self._drag_offset = QPoint()
        self._tab_pages: dict[str, QWidget] = {}
        self._detached_windows: dict[str, DetachedTabWindow] = {}
        self._build_ui()
        self._center()

    def _workspace_stylesheet(self, theme: dict) -> str:
        is_dark = bool(ui_module._current_theme_is_dark)
        root_bg = "#1D2635" if is_dark else "#F6FAFF"
        pane_bg = "#222D3D" if is_dark else "#FFFFFF"
        header_bg = "#2F3E56" if is_dark else "#CFE5FB"
        tab_idle_bg = "#2A3548" if is_dark else "#F4F8FD"
        tab_selected_bg = "#364761" if is_dark else "#B9DAF8"
        tab_idle_text = "#D7E3FA" if is_dark else "#3D4B62"
        return f"""
            QDialog {{ background: {root_bg}; }}
            QWidget {{
                color: {theme['text_color']};
                font-family: "Microsoft YaHei", "Segoe UI";
                background: transparent;
            }}
            #rootCard {{
                background-color: {root_bg};
                border: 1px solid {theme['border_color']};
                border-radius: 0px;
            }}
            #headerBar {{
                background-color: {header_bg};
                border-top-left-radius: 0px;
                border-top-right-radius: 0px;
            }}
            #tabShell {{
                background: transparent;
                padding: 10px 12px 12px 12px;
            }}
            QTabWidget::pane {{
                border: 1px solid {theme['border_color']};
                border-radius: 12px;
                background: {pane_bg};
                top: 6px;
            }}
            QTabWidget::tab-bar {{
                alignment: left;
                left: 8px;
            }}
            QTabBar {{
                background: transparent;
            }}
            QTabBar::tab {{
                background: {tab_idle_bg};
                color: {tab_idle_text};
                border: 1px solid {theme['border_color']};
                border-top-left-radius: 12px;
                border-top-right-radius: 12px;
                border-bottom: 2px solid transparent;
                padding: 9px 18px;
                margin-right: 6px;
                min-height: 36px;
                min-width: 108px;
                font-size: 14px;
                font-weight: 800;
            }}
            QTabBar::tab:hover {{
                background: {theme['list_hover']};
                color: {theme['text_color']};
            }}
            QTabBar::tab:selected {{
                background: {tab_selected_bg};
                color: {theme['text_color']};
                border-color: {theme['border_color']};
                border-bottom: 2px solid {theme['accent']};
            }}
            QTabBar::tab:!selected {{
                margin-top: 3px;
            }}
            QTabBar QToolButton {{
                background: {theme['btn_bg']};
                color: {theme['btn_text']};
                border: 1px solid {theme['border_color']};
                border-radius: 8px;
                min-width: 24px;
                min-height: 24px;
                margin: 0 2px;
            }}
            QTabBar QToolButton:hover {{
                background: {theme['list_hover']};
                color: {theme['text_color']};
            }}
            QTabBar::close-button {{
                image: none;
                background: rgba(255, 255, 255, 0.18);
                border: 1px solid {theme['border_color']};
                border-radius: 10px;
                width: 24px;
                height: 24px;
                margin-left: 8px;
            }}
            QTabBar::close-button:hover {{
                background: rgba(229, 72, 77, 0.85);
                border: 1px solid rgba(229, 72, 77, 0.95);
            }}
            QPushButton#tabCloseBtn {{
                background: transparent;
                color: {theme['muted_text']};
                border: 1px solid {theme['border_color']};
                border-radius: 10px;
                min-width: 24px;
                max-width: 24px;
                min-height: 24px;
                max-height: 24px;
                padding: 0px;
                font-size: 13px;
                font-weight: 900;
            }}
            QPushButton#tabCloseBtn:hover {{
                background: rgba(229, 72, 77, 0.88);
                color: #FFFFFF;
                border: 1px solid rgba(229, 72, 77, 0.95);
            }}
            QPushButton#windowBtn, QPushButton#windowBtnClose {{
                background-color: {theme['btn_bg']};
                color: {theme['btn_text']};
                border: 1px solid {theme['border_color']};
                border-radius: 8px;
                min-width: 40px;
                max-width: 40px;
                min-height: 34px;
                max-height: 34px;
                font-size: 16px;
                font-weight: 900;
            }}
            QPushButton#windowBtn:hover {{
                background-color: {theme['list_select']};
                color: {theme['text_color']};
                border: 1px solid {theme['border_color']};
            }}
            QPushButton#themeModeBtn {{
                background-color: {theme['btn_bg']};
                color: {theme['btn_text']};
                border: 1px solid {theme['border_color']};
                border-radius: 8px;
                min-height: 34px;
                max-height: 34px;
                min-width: 78px;
                max-width: 78px;
                font-size: 13px;
                font-weight: 800;
            }}
            QPushButton#themeModeBtn:hover {{
                background-color: {theme['list_select']};
                color: {theme['text_color']};
            }}
            QPushButton#windowBtnClose:hover {{
                background-color: #E64553;
                color: #FFFFFF;
                border: 1px solid #E64553;
            }}
            QPushButton#scanToolbarBtn {{
                background: {theme['btn_bg']};
                color: {theme['btn_text']};
                border: 1px solid {theme['border_color']};
                border-radius: 10px;
                min-height: 44px;
                font-size: 14px;
                font-weight: 800;
                padding: 0 14px;
            }}
            QPushButton#scanToolbarBtn:hover {{
                background: {theme['list_select']};
                color: {theme['text_color']};
            }}
            """

    def _build_ui(self):
        theme = get_current_theme()
        self.setWindowTitle("Autosorter 工作台")
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, False)
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.Window)
        self.resize(1080, 760)
        self.setMinimumSize(900, 640)
        icon_path = resource_path("app.ico")
        if os.path.exists(icon_path):
            self.setWindowIcon(QIcon(icon_path))

        self.setStyleSheet(self._workspace_stylesheet(theme))
        self._update_theme_button_tooltip()

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        root = QWidget()
        root.setObjectName("rootCard")
        root_layout = QVBoxLayout(root)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        header = QWidget()
        self.header_bar = header
        header.setObjectName("headerBar")
        header.setFixedHeight(56)
        hl = QHBoxLayout(header)
        hl.setContentsMargins(12, 0, 10, 0)
        title = QLabel("  Autosorter 工作台")
        title.setStyleSheet("font-size: 20px; font-weight: 900;")
        hl.addWidget(title)
        hl.addStretch()

        self.btn_theme = QPushButton("🌓")
        self.btn_theme.setObjectName("themeModeBtn")
        self.btn_theme_menu = QMenu(self)
        self._apply_theme_menu_style(theme)
        action_theme_light = self.btn_theme_menu.addAction("浅色模式")
        action_theme_light.triggered.connect(lambda: self.controller.set_theme_mode("light"))
        action_theme_dark = self.btn_theme_menu.addAction("深色模式")
        action_theme_dark.triggered.connect(lambda: self.controller.set_theme_mode("dark"))
        action_theme_system = self.btn_theme_menu.addAction("跟随系统")
        action_theme_system.triggered.connect(lambda: self.controller.set_theme_mode("system"))
        self.btn_theme.clicked.connect(self._show_theme_menu)
        self._update_theme_button_tooltip()
        hl.addWidget(self.btn_theme)

        self.btn_min = QPushButton("−")
        self.btn_min.setObjectName("windowBtn")
        self.btn_min.setToolTip("最小化")
        self.btn_max = QPushButton("□")
        self.btn_max.setObjectName("windowBtn")
        self.btn_max.setToolTip("最大化/还原")
        self.btn_close = QPushButton("×")
        self.btn_close.setObjectName("windowBtnClose")
        self.btn_close.setToolTip("关闭")
        self.btn_min.clicked.connect(self.showMinimized)
        self.btn_max.clicked.connect(self._toggle_max_restore)
        self.btn_close.clicked.connect(self.close)
        hl.addWidget(self.btn_min)
        hl.addWidget(self.btn_max)
        hl.addWidget(self.btn_close)

        self.tab_widget = QTabWidget()
        self.tab_widget.setDocumentMode(True)
        self.tab_widget.setTabPosition(QTabWidget.TabPosition.North)
        self.tab_widget.setTabsClosable(True)
        self.tab_widget.setMovable(True)
        self.tab_widget.setUsesScrollButtons(True)
        self.tab_widget.setIconSize(QSize(16, 16))
        self.tab_widget.tabBar().setElideMode(Qt.TextElideMode.ElideRight)
        self.tab_widget.tabBar().setExpanding(False)
        self.tab_widget.tabCloseRequested.connect(self._on_tab_close_requested)
        self.tab_widget.currentChanged.connect(lambda _idx: self._sync_tab_close_buttons())
        tab_bar = DetachableTabBar(self.tab_widget)
        tab_bar.setElideMode(Qt.TextElideMode.ElideRight)
        tab_bar.setExpanding(False)
        tab_bar.detach_requested.connect(self.detach_tab_by_index)
        self.tab_widget.setTabBar(tab_bar)
        self.tab_widget.tabBar().setDrawBase(False)
        self.tab_widget.tabBar().setUsesScrollButtons(True)

        root_layout.addWidget(header)
        tab_shell = QWidget()
        tab_shell.setObjectName("tabShell")
        tab_shell_layout = QVBoxLayout(tab_shell)
        tab_shell_layout.setContentsMargins(0, 0, 0, 0)
        tab_shell_layout.setSpacing(0)
        tab_shell_layout.addWidget(self.tab_widget)
        root_layout.addWidget(tab_shell)
        outer.addWidget(root)

    def _apply_theme_menu_style(self, theme: dict):
        if not hasattr(self, "btn_theme_menu"):
            return
        self.btn_theme_menu.setStyleSheet(
            f"""
            QMenu {{
                background: {theme['list_bg']};
                color: {theme['text_color']};
                border: 1px solid {theme['border_color']};
                border-radius: 8px;
                padding: 6px;
            }}
            QMenu::item {{
                padding: 8px 18px;
                border-radius: 6px;
            }}
            QMenu::item:selected {{
                background: {theme['list_select']};
                color: {theme['text_color']};
            }}
            """
        )

    def _make_tab_container(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(10, 10, 10, 10)
        lay.setSpacing(0)
        return w, lay

    def _build_tabs(self):
        # 固定默认顺序：扫描 -> 历史 -> 设置
        self._ensure_tab("scan")
        self._ensure_tab("history")
        self._ensure_tab("settings")
        self._refresh_tab_close_buttons()

    def open_all_tabs(self, current: str = "scan"):
        self._build_tabs()
        self.open_tab(current)

    def _prepare_panel_for_tab(self, panel: QDialog):
        panel.setWindowFlags(Qt.WindowType.Widget)
        panel.setParent(self)
        panel.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, False)
        self._set_panel_embedded(panel, True)
        panel.show()

    def _close_tab_from_button(self, btn):
        bar = self.tab_widget.tabBar()
        for i in range(self.tab_widget.count()):
            if bar.tabButton(i, QTabBar.ButtonPosition.RightSide) is btn:
                self._on_tab_close_requested(i)
                break

    def _refresh_tab_close_buttons(self):
        bar = self.tab_widget.tabBar()
        for i in range(self.tab_widget.count()):
            existing = bar.tabButton(i, QTabBar.ButtonPosition.RightSide)
            if isinstance(existing, QPushButton) and existing.objectName() == "tabCloseBtn":
                continue
            close_btn = QPushButton("×")
            close_btn.setObjectName("tabCloseBtn")
            close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            close_btn.setToolTip("关闭标签")
            close_btn.setFixedSize(24, 24)
            close_btn.clicked.connect(lambda _checked=False, b=close_btn: self._close_tab_from_button(b))
            bar.setTabButton(i, QTabBar.ButtonPosition.RightSide, close_btn)
        self._sync_tab_close_buttons()

    def _sync_tab_close_buttons(self):
        bar = self.tab_widget.tabBar()
        current = self.tab_widget.currentIndex()
        for i in range(self.tab_widget.count()):
            btn = bar.tabButton(i, QTabBar.ButtonPosition.RightSide)
            if btn and isinstance(btn, QPushButton) and btn.objectName() == "tabCloseBtn":
                btn.setVisible(i == current)

    def _find_tab_index(self, key: str) -> int:
        for i in range(self.tab_widget.count()):
            w = self.tab_widget.widget(i)
            if w and w.property("tab_key") == key:
                return i
        return -1

    def _is_tab_detached_visible(self, key: str) -> bool:
        win = self._detached_windows.get(key)
        return bool(win and win.isVisible())

    def _ensure_tab(self, key: str) -> int:
        existed = self._find_tab_index(key)
        if existed >= 0:
            return existed

        page = self._tab_pages.get(key)
        if page is None:
            if key == "scan":
                page, lay = self._make_tab_container()
                lay.setAlignment(Qt.AlignmentFlag.AlignTop)

                bar = QHBoxLayout()
                bar.setContentsMargins(2, 2, 2, 4)
                bar.setSpacing(8)
                btn_scan = QPushButton("🔍 立即扫描默认目录")
                btn_scan.clicked.connect(lambda: self.controller.scan_unclassified_files())
                btn_scan_custom = QPushButton("📂 扫描指定文件夹")
                btn_scan_custom.clicked.connect(self.controller.scan_custom_folder)
                btn_scan.setObjectName("scanToolbarBtn")
                btn_scan_custom.setObjectName("scanToolbarBtn")
                btn_scan.setMinimumWidth(230)
                btn_scan_custom.setMinimumWidth(210)
                btn_scan.setMinimumHeight(40)
                btn_scan_custom.setMinimumHeight(40)
                self.scan_toolbar_buttons = [btn_scan, btn_scan_custom]
                bar.addWidget(btn_scan)
                bar.addWidget(btn_scan_custom)
                bar.addStretch(1)
                lay.addLayout(bar)

                self.scan_layout = lay
                theme_for_placeholder = get_current_theme()
                self.scan_placeholder.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
                self.scan_placeholder.setStyleSheet(f"font-size: 14px; color: {theme_for_placeholder['muted_text']}; padding-top: 8px;")
                self.scan_layout.addWidget(self.scan_placeholder)
                self.scan_layout.addStretch(1)
            elif key == "history":
                self.history_panel = HistoryDialog(self.controller.db, self)
                self.history_panel.sig_undo_records.connect(self.controller.on_undo_history_records)
                self._prepare_panel_for_tab(self.history_panel)
                page = self.history_panel
            elif key == "settings":
                self.settings_panel = SettingsDialog(self.controller.app_config, self)
                self.settings_panel.sig_settings_changed.connect(self.controller.on_settings_changed)
                self._prepare_panel_for_tab(self.settings_panel)
                page = self.settings_panel
            else:
                page, _ = self._make_tab_container()

            page.setProperty("tab_key", key)
            self._tab_pages[key] = page

        label_map = {"scan": "扫描", "history": "历史", "settings": "设置"}

        if key == "scan":
            insert_idx = 0
        elif key == "history":
            scan_idx = self._find_tab_index("scan")
            insert_idx = (scan_idx + 1) if scan_idx >= 0 else 0
        else:
            history_idx = self._find_tab_index("history")
            scan_idx = self._find_tab_index("scan")
            insert_idx = (history_idx + 1) if history_idx >= 0 else ((scan_idx + 1) if scan_idx >= 0 else 0)

        self.tab_widget.insertTab(insert_idx, page, label_map.get(key, key))
        self._refresh_tab_close_buttons()
        return self._find_tab_index(key)

    def _on_tab_close_requested(self, index: int):
        page = self.tab_widget.widget(index)
        if not page:
            return
        self.tab_widget.removeTab(index)
        if self.tab_widget.count() == 0:
            self.close()
            return
        self._refresh_tab_close_buttons()

    def _set_panel_embedded(self, panel, embedded: bool):
        if not panel:
            return
        if hasattr(panel, "set_embedded_mode"):
            panel.set_embedded_mode(embedded)
        for btn_name in ("btn_min", "btn_max", "btn_close", "btn_close_win"):
            btn = getattr(panel, btn_name, None)
            if btn:
                btn.setVisible(not embedded)

    def _apply_embed_state_for_key(self, key: str, embedded: bool):
        if key == "settings":
            self._set_panel_embedded(self.settings_panel, embedded)
        elif key == "history":
            self._set_panel_embedded(self.history_panel, embedded)
        elif key == "scan":
            self._set_panel_embedded(self.scan_panel, embedded)

    def _embed_dialog(self, dialog: QDialog, layout: QVBoxLayout):
        dialog.setWindowFlags(Qt.WindowType.Widget)
        dialog.setParent(self)
        dialog.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, False)
        self._set_panel_embedded(dialog, True)
        layout.addWidget(dialog, 1)
        dialog.show()

    def detach_tab_by_index(self, index: int):
        page = self.tab_widget.widget(index)
        if not page:
            return
        key = page.property("tab_key")
        if not key:
            return
        if key in self._detached_windows and self._detached_windows[key].isVisible():
            self._detached_windows[key].raise_()
            self._detached_windows[key].activateWindow()
            return

        label_map = {"scan": "扫描", "history": "历史", "settings": "设置"}
        self.tab_widget.removeTab(index)
        # 拖出后保持页面本体，不再出现“界面里还有界面”
        self._apply_embed_state_for_key(key, True)
        win = DetachedTabWindow(self, key, label_map.get(key, key), page)
        self._detached_windows[key] = win
        win.refresh_theme()
        win.show()

    def reattach_tab(self, key: str, page: QWidget):
        if self._find_tab_index(key) >= 0:
            self._detached_windows.pop(key, None)
            return
        page.setParent(None)

        if key == "scan":
            insert_idx = 0
        elif key == "history":
            scan_idx = self._find_tab_index("scan")
            insert_idx = (scan_idx + 1) if scan_idx >= 0 else 0
        else:
            history_idx = self._find_tab_index("history")
            scan_idx = self._find_tab_index("scan")
            insert_idx = (history_idx + 1) if history_idx >= 0 else ((scan_idx + 1) if scan_idx >= 0 else 0)

        label_map = {"scan": "扫描", "history": "历史", "settings": "设置"}
        self.tab_widget.insertTab(insert_idx, page, label_map.get(key, key))
        self._refresh_tab_close_buttons()
        self._apply_embed_state_for_key(key, True)
        self._detached_windows.pop(key, None)

    def _show_theme_menu(self):
        if not hasattr(self, "btn_theme_menu"):
            return
        self.btn_theme_menu.exec(self.btn_theme.mapToGlobal(self.btn_theme.rect().bottomLeft()))

    def _update_theme_button_tooltip(self):
        if not hasattr(self, "btn_theme"):
            return
        mode = cfg.get_theme(self.controller.app_config)
        label_map = {
            "light": "浅色模式",
            "dark": "深色模式",
            "system": "跟随系统",
        }
        mode_text = label_map.get(mode, "浅色模式")
        self.btn_theme.setToolTip(f"主题模式：{mode_text}（点击可切换）")

    def refresh_theme(self):
        theme = get_current_theme()
        self.setStyleSheet(self._workspace_stylesheet(theme))
        self._apply_theme_menu_style(theme)
        self._update_theme_button_tooltip()
        if hasattr(self, "scan_placeholder") and self.scan_placeholder:
            self.scan_placeholder.setStyleSheet(f"font-size: 14px; color: {theme['muted_text']};")
        if self.scan_panel and hasattr(self.scan_panel, "init_style"):
            self.scan_panel.init_style()
        if self.settings_panel and hasattr(self.settings_panel, "refresh_theme"):
            self.settings_panel.refresh_theme()
        if self.history_panel and hasattr(self.history_panel, "refresh_theme"):
            self.history_panel.refresh_theme()
        for win in list(self._detached_windows.values()):
            if win and win.isVisible():
                win.refresh_theme()

    def refresh_scan_tab(self, files: list[str], source: str):
        if not self._is_tab_detached_visible("scan"):
            self._ensure_tab("scan")

        if not hasattr(self, "scan_layout"):
            self._ensure_tab("scan")

        if not hasattr(self, "scan_layout"):
            return

        if self.scan_panel:
            self.scan_panel.setParent(None)
            self.scan_panel.deleteLater()
            self.scan_panel = None

        # 保留扫描按钮栏，只清理内容区（索引 1 及之后）
        while self.scan_layout.count() > 1:
            it = self.scan_layout.takeAt(1)
            w = it.widget()
            if w:
                w.setParent(None)

        if not files:
            self.scan_placeholder = QLabel("当前没有可整理文件。")
            theme = get_current_theme()
            self.scan_placeholder.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
            self.scan_placeholder.setStyleSheet(f"font-size: 14px; color: {theme['muted_text']}; padding-top: 8px;")
            self.scan_layout.addWidget(self.scan_placeholder)
            self.scan_layout.addStretch(1)
            self.refresh_theme()
            return

        self.scan_panel = ScanResultDialog(files, source)
        self.scan_panel.lbl_title.setText(f"发现 {len(files)} 个可整理文件")
        self.scan_panel.lbl_source.setText(f"扫描源：{source}")
        self.scan_panel.sig_process_all.connect(self.controller.on_process_scanned_batch)
        self.scan_panel.sig_delete_files.connect(self.controller.on_delete_files)
        self.scan_panel.sig_process_by_recommendation.connect(self.controller.on_process_scanned_by_recommendation)
        self._embed_dialog(self.scan_panel, self.scan_layout)
        self.refresh_theme()

    def open_tab(self, name: str):
        if self._is_tab_detached_visible(name):
            detached = self._detached_windows.get(name)
            if detached:
                detached.show()
                detached.raise_()
                detached.activateWindow()
            return

        idx = self._ensure_tab(name)
        if idx >= 0:
            self.tab_widget.setCurrentIndex(idx)
        if name == "history" and self.history_panel:
            self.history_panel.refresh_data()
        self.show()
        self.raise_()
        self.activateWindow()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            pos = event.position().toPoint()
            if self.header_bar.geometry().contains(pos):
                self._dragging = True
                self._drag_offset = pos
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._dragging and event.buttons() & Qt.MouseButton.LeftButton and not self.isMaximized():
            global_pos = event.globalPosition().toPoint()
            self.move(global_pos - self._drag_offset)
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        self._dragging = False
        super().mouseReleaseEvent(event)

    def _center(self):
        geo = QApplication.primaryScreen().availableGeometry()
        self.move((geo.width() - self.width()) // 2, (geo.height() - self.height()) // 2)

    def _toggle_max_restore(self):
        if self.isMaximized():
            self.showNormal()
        else:
            self.showMaximized()

    def _restore_geometry_after_animated_minimize(self):
        try:
            if self.isMinimized() or self.isMaximized() or self.isFullScreen():
                return
            geo = getattr(self, "_pre_minimize_geometry", None)
            if isinstance(geo, QRect) and geo.width() > 120 and geo.height() > 120:
                self.setGeometry(geo)
        except Exception:
            logging.exception("恢复工作台窗口几何失败")
        finally:
            self._restore_geometry_pending = False

    def changeEvent(self, event):
        try:
            if event.type() == QEvent.Type.WindowStateChange:
                pending = bool(getattr(self, "_restore_geometry_pending", False))
                if pending and not self.isMinimized():
                    QTimer.singleShot(0, self._restore_geometry_after_animated_minimize)
            super().changeEvent(event)
        except Exception:
            logging.exception("处理工作台窗口状态变化失败")


class MainController(QObject):
    def __init__(self, app_config, runtime_config: dict, watch_dirs: list[str], target_dir: str):
        super().__init__()
        self.app_config = app_config
        self.runtime_config = runtime_config if isinstance(runtime_config, dict) else {}
        self.watch_dirs = watch_dirs
        self.target_dir = target_dir
        self.ready_files = []
        self._pending_ready_paths: set[str] = set()
        self.ignored_paths: dict[str, float] = {}
        self.ignored_file_ids: dict[tuple[int, int], float] = {}
        self.ignore_ttl_seconds = 7 * 24 * 3600
        self.active_toast: Optional[ToastNotification] = None
        self.success_toast: Optional[SuccessToast] = None
        self.observer = None
        self.workspace_window: Optional[UnifiedWorkspaceWindow] = None
        self.db = HabitDatabase()

        self.executor = FileExecutor(target_dir)
        self.llm_router = self._build_llm_router()
        self.dnd_mode = False
        self.monitoring_enabled = True
        self._update_check_in_progress = False
        self._update_download_in_progress = False

        buf_ms = cfg.get_buffer_ms(app_config)
        self.buffer_timer = QTimer(self)
        self.buffer_timer.setSingleShot(True)
        self.buffer_timer.setInterval(buf_ms)
        self.buffer_timer.timeout.connect(self.show_toast)

        self.signaler = FileReadySignaler()
        self.signaler.file_ready.connect(self.on_file_arrived_in_main_thread)

        self.show_all_signal_timer = QTimer(self)
        self.show_all_signal_timer.setInterval(800)
        self.show_all_signal_timer.timeout.connect(self._consume_show_all_signal)

        self.startup_key_path = r"Software\Microsoft\Windows\CurrentVersion\Run"
        self.app_name = "Autosorter"

        if getattr(sys, 'frozen', False):
            self.real_executable_line = f'"{os.path.abspath(sys.executable)}"'
            self.work_dir = os.path.dirname(os.path.abspath(sys.executable))
        else:
            self.real_executable_line = f'"{sys.executable}" "{os.path.abspath(sys.argv[0])}"'
            self.work_dir = os.path.dirname(os.path.abspath(sys.argv[0]))

        # 应用已保存的主题
        saved_theme = cfg.get_theme(app_config)
        ui_module._current_theme_is_dark = _resolve_theme_dark_flag(saved_theme)

        app_inst = QApplication.instance()
        if app_inst:
            style_hints = app_inst.styleHints()
            if hasattr(style_hints, "colorSchemeChanged"):
                style_hints.colorSchemeChanged.connect(self._on_system_theme_changed)

        self.init_tray()

    def _build_llm_router(self):
        """构建 LLM 路由器。优先读取 config.json 的 llm 配置。"""
        try:
            llm = self.runtime_config.get("llm", {}) if isinstance(self.runtime_config.get("llm", {}), dict) else {}
            base_url = llm.get("base_url", "https://api.openai.com/v1")
            model = llm.get("model", "gpt-4o-mini")
            api_key = llm.get("api_key", "YOUR_API_KEY")
            return build_default_router(base_url=base_url, model=model, api_key=api_key, timeout=20)
        except Exception as e:
            logging.error(f"初始化 LLM Router 失败，将仅使用本地推荐: {e}")
            return None

    def _on_system_theme_changed(self, *_args):
        if cfg.get_theme(self.app_config).strip().lower() != "system":
            return
        ui_module._current_theme_is_dark = _resolve_theme_dark_flag("system")
        self.update_tray_theme()
        if self.workspace_window:
            self.workspace_window.refresh_theme()

    def _cleanup_ignored_cache(self):
        expire_before = time.time() - self.ignore_ttl_seconds
        self.ignored_paths = {p: ts for p, ts in self.ignored_paths.items() if ts >= expire_before}
        self.ignored_file_ids = {fid: ts for fid, ts in self.ignored_file_ids.items() if ts >= expire_before}

    def _get_file_identity(self, file_path: str) -> Optional[tuple[int, int]]:
        try:
            st = os.stat(file_path)
        except Exception:
            return None
        if not st.st_ino:
            return None
        return int(st.st_dev), int(st.st_ino)

    def _is_ignored_file(self, file_path: str) -> bool:
        self._cleanup_ignored_cache()
        norm = os.path.normcase(os.path.abspath(file_path))
        if norm in self.ignored_paths:
            return True
        fid = self._get_file_identity(file_path)
        return bool(fid and fid in self.ignored_file_ids)

    def on_ignore_files(self, file_paths: list[str]):
        now = time.time()
        for file_path in file_paths:
            if not file_path:
                continue
            norm = os.path.normcase(os.path.abspath(file_path))
            self.ignored_paths[norm] = now
            fid = self._get_file_identity(file_path)
            if fid:
                self.ignored_file_ids[fid] = now
        logging.info(f"已标记暂不处理文件 {len(file_paths)} 个")

    # ────────────── 更新 ──────────────

    def _get_update_config(self) -> dict:
        update_cfg = self.runtime_config.get("update", {}) if isinstance(self.runtime_config, dict) else {}
        if not isinstance(update_cfg, dict):
            update_cfg = {}
        defaults = _default_update_config()
        return {
            "provider": str(update_cfg.get("provider", defaults["provider"]) or defaults["provider"]).strip().lower(),
            "owner": str(update_cfg.get("owner", defaults["owner"]) or defaults["owner"]).strip(),
            "repo": str(update_cfg.get("repo", defaults["repo"]) or defaults["repo"]).strip(),
            "access_token": str(update_cfg.get("access_token", defaults["access_token"]) or defaults["access_token"]).strip(),
            "manifest_url": str(update_cfg.get("manifest_url", defaults["manifest_url"]) or defaults["manifest_url"]).strip(),
            "asset_name": str(update_cfg.get("asset_name", defaults["asset_name"]) or defaults["asset_name"]).strip(),
            "check_timeout_seconds": max(5, min(30, int(update_cfg.get("check_timeout_seconds", defaults["check_timeout_seconds"]) or defaults["check_timeout_seconds"]))),
        }

    def _has_update_source(self, update_cfg: dict) -> bool:
        if (update_cfg.get("manifest_url") or "").strip():
            return True
        return bool((update_cfg.get("owner") or "").strip() and (update_cfg.get("repo") or "").strip())

    def schedule_auto_update_check(self):
        update_cfg = self._get_update_config()
        if not self._has_update_source(update_cfg):
            return
        QTimer.singleShot(UPDATE_CHECK_DELAY_MS, lambda: self.check_for_updates(manual=False))

    def check_for_updates(self, manual: bool = True):
        if self._update_check_in_progress:
            if manual:
                self.tray_icon.showMessage("检查更新", "正在检查更新，请稍候…")
            return

        update_cfg = self._get_update_config()
        if not self._has_update_source(update_cfg):
            if manual:
                self.tray_icon.showMessage("检查更新", "未配置更新源，请先在 config.json 的 update 段配置 manifest_url 或 owner/repo")
            return

        self._update_check_in_progress = True

        def _worker():
            try:
                info = self._fetch_latest_release_info(update_cfg)

                def _on_ui_done():
                    try:
                        if not info:
                            if manual:
                                self.tray_icon.showMessage("检查更新", "未获取到可用更新信息")
                            return

                        latest_version = str(info.get("version", "")).strip()
                        if not latest_version:
                            if manual:
                                self.tray_icon.showMessage("检查更新", "更新源返回数据不完整（缺少版本号）")
                            return

                        if _is_newer_version(APP_VERSION, latest_version):
                            self._prompt_update_available(info, manual=manual)
                        elif manual:
                            self.tray_icon.showMessage("检查更新", f"当前已是最新版本 v{APP_VERSION}")
                    finally:
                        self._update_check_in_progress = False

                QTimer.singleShot(0, _on_ui_done)
            except Exception as e:
                logging.error(f"检查更新失败: {e}")

                def _on_ui_error():
                    self._update_check_in_progress = False
                    if manual:
                        self.tray_icon.showMessage("检查更新", "检查更新失败，请稍后重试")

                QTimer.singleShot(0, _on_ui_error)

        threading.Thread(target=_worker, name="update-check", daemon=True).start()

    def _fetch_latest_release_info(self, update_cfg: dict) -> Optional[dict]:
        timeout = float(update_cfg.get("check_timeout_seconds", 12) or 12)
        manifest_url = (update_cfg.get("manifest_url") or "").strip()

        if manifest_url:
            resp = requests.get(manifest_url, timeout=timeout)
            resp.raise_for_status()
            data = resp.json()
            if not isinstance(data, dict):
                return None
            version = str(data.get("version") or data.get("tag") or data.get("tag_name") or "").strip()
            download_url = str(data.get("download_url") or data.get("url") or "").strip()
            notes = str(data.get("notes") or data.get("body") or data.get("changelog") or "").strip()
            return {
                "version": version,
                "download_url": download_url,
                "notes": notes,
            }

        owner = (update_cfg.get("owner") or "").strip()
        repo = (update_cfg.get("repo") or "").strip()
        if not owner or not repo:
            return None

        token = (update_cfg.get("access_token") or "").strip()
        params = {"access_token": token} if token else None
        api = f"https://gitee.com/api/v5/repos/{owner}/{repo}/releases/latest"
        resp = requests.get(api, params=params, timeout=timeout)
        resp.raise_for_status()
        release = resp.json()
        if not isinstance(release, dict):
            return None

        latest_version = str(release.get("tag_name") or release.get("name") or "").strip()
        notes = str(release.get("body") or "").strip()
        assets = release.get("assets") or release.get("attach_files") or []
        if not isinstance(assets, list):
            assets = []

        expected_name = (update_cfg.get("asset_name") or "Autosorter.exe").strip().lower()
        chosen = None
        for item in assets:
            if not isinstance(item, dict):
                continue
            name = str(item.get("name") or "").strip().lower()
            if name and name == expected_name:
                chosen = item
                break
        if not chosen:
            for item in assets:
                if not isinstance(item, dict):
                    continue
                name = str(item.get("name") or "").strip().lower()
                if name.endswith(".exe"):
                    chosen = item
                    break

        download_url = ""
        if isinstance(chosen, dict):
            for key in ("browser_download_url", "download_url", "url"):
                value = str(chosen.get(key) or "").strip()
                if value:
                    download_url = value
                    break

        return {
            "version": latest_version,
            "download_url": download_url,
            "notes": notes,
        }

    def _prompt_update_available(self, info: dict, manual: bool):
        latest_version = str(info.get("version") or "").strip()
        download_url = str(info.get("download_url") or "").strip()
        notes = str(info.get("notes") or "").strip()

        if not download_url:
            if manual:
                self.tray_icon.showMessage("检查更新", "已发现新版本，但未找到可下载的安装包")
            return

        note_preview = notes[:160].replace("\n", " ") if notes else "暂无更新说明"
        title = "发现新版本"
        body = (
            f"当前版本：v{APP_VERSION}\n"
            f"最新版本：v{latest_version}\n\n"
            f"更新说明：{note_preview}\n\n"
            "是否立即下载并更新？"
        )

        choice = QMessageBox.question(
            None,
            title,
            body,
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.Yes,
        )

        if choice == QMessageBox.StandardButton.Yes:
            self._download_and_install_update(info)
        elif manual:
            self.tray_icon.showMessage("检查更新", "已取消，本次不更新")
        else:
            self.tray_icon.showMessage("发现更新", f"检测到 v{latest_version}，你可在托盘菜单手动更新")

    def _download_and_install_update(self, info: dict):
        if self._update_download_in_progress:
            self.tray_icon.showMessage("自动更新", "更新包正在下载，请稍候…")
            return

        self._update_download_in_progress = True
        self.tray_icon.showMessage("自动更新", "正在下载更新包，请稍候…")

        def _worker():
            update_dir = tempfile.mkdtemp(prefix="autosorter_update_")
            try:
                download_url = str(info.get("download_url") or "").strip()
                parsed = urlparse(download_url)
                file_name = os.path.basename(parsed.path) or "Autosorter_update.exe"
                if not file_name.lower().endswith(".exe"):
                    file_name = "Autosorter_update.exe"
                new_exe = os.path.join(update_dir, file_name)

                with requests.get(download_url, stream=True, timeout=60) as resp:
                    resp.raise_for_status()
                    with open(new_exe, "wb") as f:
                        for chunk in resp.iter_content(chunk_size=1024 * 256):
                            if chunk:
                                f.write(chunk)

                def _on_download_ok():
                    self._update_download_in_progress = False
                    latest_version = str(info.get("version") or "").strip()
                    choice = QMessageBox.question(
                        None,
                        "更新包下载完成",
                        f"v{latest_version} 已下载完成。\n是否现在安装并重启应用？",
                        QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                        QMessageBox.StandardButton.Yes,
                    )
                    if choice == QMessageBox.StandardButton.Yes:
                        if not self._apply_downloaded_update(new_exe):
                            self.tray_icon.showMessage("自动更新", "自动安装失败，请手动替换可执行文件")
                    else:
                        self.tray_icon.showMessage("自动更新", f"已下载更新包：{new_exe}")

                QTimer.singleShot(0, _on_download_ok)
            except Exception as e:
                logging.error(f"下载更新包失败: {e}")
                try:
                    shutil.rmtree(update_dir, ignore_errors=True)
                except Exception:
                    pass

                def _on_download_error():
                    self._update_download_in_progress = False
                    self.tray_icon.showMessage("自动更新", "下载更新包失败，请稍后重试")

                QTimer.singleShot(0, _on_download_error)

        threading.Thread(target=_worker, name="update-download", daemon=True).start()

    def _apply_downloaded_update(self, new_exe: str) -> bool:
        if sys.platform != "win32" or not getattr(sys, "frozen", False):
            self.tray_icon.showMessage("自动更新", "当前运行模式不支持自动替换，请手动安装更新")
            return False

        if not os.path.exists(new_exe):
            self.tray_icon.showMessage("自动更新", "更新包不存在，无法安装")
            return False

        try:
            current_exe = os.path.abspath(sys.executable)
            script_name = f"autosorter_apply_update_{int(time.time())}.bat"
            script_path = os.path.join(tempfile.gettempdir(), script_name)

            script = [
                "@echo off",
                "setlocal",
                f'set "NEW_EXE={new_exe}"',
                f'set "TARGET_EXE={current_exe}"',
                "timeout /t 2 /nobreak >nul",
                "set RETRIES=0",
                ":retry",
                "copy /y \"%NEW_EXE%\" \"%TARGET_EXE%\" >nul",
                "if errorlevel 1 (",
                "  set /a RETRIES+=1",
                "  if %RETRIES% GEQ 12 goto fail",
                "  timeout /t 1 /nobreak >nul",
                "  goto retry",
                ")",
                "start \"\" \"%TARGET_EXE%\"",
                "del /f /q \"%NEW_EXE%\" >nul 2>nul",
                "del /f /q \"%~f0\" >nul 2>nul",
                "exit /b 0",
                ":fail",
                "start \"\" \"%TARGET_EXE%\"",
                "exit /b 1",
            ]

            with open(script_path, "w", encoding="utf-8") as f:
                f.write("\r\n".join(script))

            subprocess.Popen(["cmd", "/c", script_path], creationflags=subprocess.CREATE_NO_WINDOW)
            self.quit_app()
            return True
        except Exception as e:
            logging.error(f"执行自动更新失败: {e}")
            self.tray_icon.showMessage("自动更新", "更新安装失败，请手动安装")
            return False

    # ────────────── 托盘 ──────────────

    def update_tray_theme(self):
        theme = get_current_theme()
        self.tray_menu.setStyleSheet(f"""
            QMenu {{
                background-color: {theme['bg_color']};
                color: {theme['text_color']};
                border: 1px solid {theme['border_color']};
                border-radius: 8px; padding: 6px;
                font-family: "Microsoft YaHei", "Segoe UI"; font-size: 13px;
            }}
            QMenu::item {{ padding: 10px 30px 10px 20px; border-radius: 6px; background-color: transparent; }}
            QMenu::item:selected {{ background-color: {theme['list_select']}; color: {theme['text_color']}; font-weight: bold; }}
            QMenu::separator {{ height: 1px; background-color: {theme['border_color']}; margin: 4px 10px; }}
        """)

    def init_tray(self):
        self.tray_icon = QSystemTrayIcon(self)
        icon_path = resource_path("app.ico")
        if os.path.exists(icon_path):
            self.tray_icon.setIcon(QIcon(icon_path))
        else:
            self.tray_icon.setIcon(QApplication.style().standardIcon(QStyle.StandardPixmap.SP_DriveHDIcon))
        self.tray_icon.setToolTip(f"Autosorter v{APP_VERSION}")

        self.tray_menu = QMenu()

        version_action = QAction(f"当前版本：v{APP_VERSION}", self)
        version_action.setEnabled(False)
        self.tray_menu.addAction(version_action)
        self.tray_menu.addSeparator()

        show_all_action = QAction("🪟 打开工作台", self)
        show_all_action.triggered.connect(self.show_all_interfaces)
        self.tray_menu.addAction(show_all_action)

        self.tray_menu.addSeparator()

        self.dnd_action = QAction("🔕 勿扰模式（暂停弹窗）", self)
        self.dnd_action.setCheckable(True)
        self.dnd_action.toggled.connect(self.toggle_dnd)
        self.tray_menu.addAction(self.dnd_action)

        self.monitor_action = QAction("🛰️ 目录监听：运行中", self)
        self.monitor_action.setCheckable(True)
        self.monitor_action.setChecked(True)
        self.monitor_action.toggled.connect(self.toggle_monitoring)
        self.tray_menu.addAction(self.monitor_action)

        self.tray_menu.addSeparator()

        self.startup_action = QAction("🚀 开机自动后台启动", self)
        self.startup_action.setCheckable(True)
        self.startup_action.setChecked(self.check_startup())
        self.startup_action.toggled.connect(self.toggle_startup)
        self.tray_menu.addAction(self.startup_action)

        shortcut_action = QAction("📌 创建桌面快捷方式", self)
        shortcut_action.triggered.connect(self.create_desktop_shortcut)
        self.tray_menu.addAction(shortcut_action)

        update_action = QAction("🔄 检查更新", self)
        update_action.triggered.connect(lambda: self.check_for_updates(manual=True))
        self.tray_menu.addAction(update_action)

        self.tray_menu.addSeparator()

        quit_action = QAction("🛑 退出 Autosorter", self)
        quit_action.triggered.connect(self.quit_app)
        self.tray_menu.addAction(quit_action)

        self.update_tray_theme()
        self.tray_icon.setContextMenu(self.tray_menu)
        self.tray_icon.activated.connect(self.on_tray_activated)
        self.tray_icon.show()
        self.tray_icon.showMessage("引擎就绪", "Autosorter 已藏居右下角，右键单击可配置！")

    def on_tray_activated(self, reason):
        if reason in (
            QSystemTrayIcon.ActivationReason.Trigger,
            QSystemTrayIcon.ActivationReason.DoubleClick,
        ):
            self.show_all_interfaces()

    def show_all_interfaces(self):
        try:
            self.open_workspace("scan", show_all_tabs=True)
        except Exception as e:
            logging.exception(f"打开工作台失败: {e}")
            try:
                self.tray_icon.showMessage("打开失败", "打开工作台时发生异常，请稍后重试")
            except Exception:
                pass

    def _consume_show_all_signal(self):
        if not os.path.exists(SHOW_ALL_SIGNAL_FILE):
            return
        try:
            os.remove(SHOW_ALL_SIGNAL_FILE)
        except Exception:
            pass
        self.show_all_interfaces()

    # ────────────── 设置面板（Phase 2B）──────────────

    def open_workspace(self, tab: str = "scan", show_all_tabs: bool = False):
        try:
            if not self.workspace_window:
                self.workspace_window = ModernWorkspaceWindow(self)
                self.workspace_window.destroyed.connect(lambda *_args: setattr(self, "workspace_window", None))
            if show_all_tabs:
                self.workspace_window.open_all_tabs(tab)
                return
            self.workspace_window.open_tab(tab)
        except Exception:
            logging.exception("打开工作台窗口失败")
            # 避免持有半初始化窗口，下一次点击可重建
            self.workspace_window = None
            try:
                self.tray_icon.showMessage("打开失败", "打开工作台时发生异常，请稍后重试")
            except Exception:
                pass

    def on_settings_changed(self):
        """配置保存后：重启 watchdog + 同步主题"""
        saved_theme = cfg.get_theme(self.app_config)
        ui_module._current_theme_is_dark = _resolve_theme_dark_flag(saved_theme)
        self.update_tray_theme()
        if self.workspace_window:
            self.workspace_window.refresh_theme()

        new_dirs = cfg.get_watch_dirs(self.app_config)
        new_buf = cfg.get_buffer_ms(self.app_config)

        # 热重启监控
        self.watch_dirs = new_dirs
        self.buffer_timer.setInterval(new_buf)
        if self.monitoring_enabled:
            self.start_monitoring(notify=False)

        # 同步刷新 runtime config 与 LLM Router
        self.runtime_config = load_runtime_config()
        if self.llm_router:
            try:
                self.llm_router.close()
            except Exception:
                pass
        self.llm_router = self._build_llm_router()

        self.tray_icon.showMessage("设置已应用", f"正在监控 {len(new_dirs)} 个目录")
        logging.info(f"配置已热更新，重新监控: {new_dirs}")

    # ────────────── 主题切换 ──────────────

    def set_theme_mode(self, mode: str, notify: bool = True):
        mode_value = (mode or "light").strip().lower()
        if mode_value not in {"light", "dark", "system"}:
            mode_value = "light"
        cfg.set_theme(self.app_config, mode_value)
        cfg.save_config(self.app_config)
        ui_module._current_theme_is_dark = _resolve_theme_dark_flag(mode_value)
        self.update_tray_theme()
        if self.workspace_window:
            self.workspace_window.refresh_theme()
        if notify:
            label_map = {
                "light": "浅色模式",
                "dark": "深色模式",
                "system": "跟随系统",
            }
            self.tray_icon.showMessage("主题已更新", f"当前：{label_map.get(mode_value, '浅色模式')}")

    def on_undo_history_records(self, records: list[dict]):
        ok, msg = self.executor.undo_operations(records)
        title = "撤销完成" if ok else "撤销失败"
        self.tray_icon.showMessage(title, msg)

    # ────────────── 扫描 ──────────────

    def scan_unclassified_files(self, target_dir=None):
        """全面扫描逻辑。如果 target_dir 为空则扫描默认监控目录，否则扫描指定目录。"""
        scan_dirs = [target_dir] if target_dir else self.watch_dirs
        source_label = target_dir if target_dir else "所有默认监控目录"
        
        logging.info(f"启动全面文件扫描: {source_label}")
        # 兼容旧配置：即使用户历史 allowed_extensions 未更新，也支持扫描常见可执行文件。
        valid_exts = cfg.get_allowed_extensions(self.app_config) | SCAN_EXECUTABLE_EXTENSIONS
        exclude = set(cfg.get_exclude_patterns(self.app_config))

        found_files = []
        for w_dir in scan_dirs:
            if not os.path.exists(w_dir): continue
            for item in os.listdir(w_dir):
                if any(pat in item for pat in exclude): continue
                full_path = os.path.join(w_dir, item)
                if os.path.isfile(full_path):
                    _, ext = os.path.splitext(full_path)
                    if ext.lower() in valid_exts and not item.startswith('~$'):
                        found_files.append(full_path)

        if not found_files:
            self.tray_icon.showMessage("捷报", "所有文件都整整齐齐，无需归类！")
            if self.workspace_window:
                self.workspace_window.refresh_scan_tab([], source_label)
            return

        self.open_workspace("scan")
        if self.workspace_window:
            self.workspace_window.refresh_scan_tab(found_files, source_label)
            self.workspace_window.open_tab("scan")

    def scan_custom_folder(self):
        """Phase 3B: 让用户通过对话框挑选文件夹进行扫描"""
        from PyQt6.QtWidgets import QFileDialog
        folder = QFileDialog.getExistingDirectory(None, "选择要深度扫描并整理的文件夹", os.path.expanduser("~"))
        if folder:
            self.scan_unclassified_files(folder)

    # ────────────── 监听回调 ──────────────

    def toggle_dnd(self, checked: bool):
        self.dnd_mode = checked

    def start_monitoring(self, notify: bool = True):
        try:
            if self.observer:
                stop_watcher(self.observer)
                self.observer = None
            # 兼容历史配置：即使用户旧配置未包含可执行后缀，也允许监听这些常见文件类型。
            allowed_exts = cfg.get_allowed_extensions(self.app_config) | SCAN_EXECUTABLE_EXTENSIONS
            exclude_patterns = cfg.get_exclude_patterns(self.app_config)
            self.observer = start_watcher(
                self.watch_dirs,
                self.signaler.file_ready.emit,
                allowed_extensions=allowed_exts,
                exclude_patterns=exclude_patterns,
            )
            self.monitoring_enabled = True
            if hasattr(self, "monitor_action"):
                self.monitor_action.blockSignals(True)
                self.monitor_action.setChecked(True)
                self.monitor_action.setText("🛰️ 目录监听：运行中")
                self.monitor_action.blockSignals(False)
            if notify:
                self.tray_icon.showMessage("监听已开启", f"正在监控 {len(self.watch_dirs)} 个目录")
        except Exception as e:
            logging.error(f"开启监听失败: {e}")

    def stop_monitoring(self, notify: bool = True):
        try:
            if self.observer:
                stop_watcher(self.observer)
                self.observer = None
            self.monitoring_enabled = False
            if hasattr(self, "monitor_action"):
                self.monitor_action.blockSignals(True)
                self.monitor_action.setChecked(False)
                self.monitor_action.setText("🛰️ 目录监听：已暂停")
                self.monitor_action.blockSignals(False)
            if notify:
                self.tray_icon.showMessage("监听已暂停", "已停止后台目录监听")
        except Exception as e:
            logging.error(f"停止监听失败: {e}")

    def toggle_monitoring(self, checked: bool):
        if checked:
            self.start_monitoring(notify=True)
        else:
            self.stop_monitoring(notify=True)

    def on_file_arrived_in_main_thread(self, file_path: str):
        if self._is_ignored_file(file_path):
            logging.info(f"暂不处理命中，跳过提示: {file_path}")
            return
        _, ext = os.path.splitext(file_path)
        allowed_exts = cfg.get_allowed_extensions(self.app_config) | SCAN_EXECUTABLE_EXTENSIONS
        if ext and ext.lower() not in allowed_exts:
            return
        norm = os.path.normcase(os.path.abspath(file_path))
        if norm in self._pending_ready_paths:
            return
        logging.info(f"队列收容: {file_path}")
        self.ready_files.append(file_path)
        self._pending_ready_paths.add(norm)
        self.buffer_timer.start()

    def show_toast(self):
        if not self.ready_files or self.dnd_mode:
            return
        files = self.ready_files.copy()
        self.ready_files.clear()
        self._pending_ready_paths.clear()

        if self.active_toast:
            try:
                self.active_toast.close()
            except Exception:
                pass
            self.active_toast = None

        rec_path, rec_name, _ = self.executor.get_recommendation_with_confidence(files[0])
        toast_auto_close = cfg.get_toast_auto_close_seconds(self.app_config)
        toast = ToastNotification(files, rec_name, rec_path, auto_close_seconds=toast_auto_close)
        self.active_toast = toast
        toast.destroyed.connect(lambda *_: setattr(self, "active_toast", None))
        toast.sig_move_to_rec.connect(self.on_perform_move)
        toast.sig_move_to_new.connect(self.on_perform_new_folder)
        toast.sig_delete.connect(self.on_delete_files)
        toast.sig_batch_dispatch.connect(self.on_batch_dispatch_from_toast)
        toast.sig_ignore.connect(
            lambda captured=list(files): self.on_ignore_files(captured),
            Qt.ConnectionType.QueuedConnection,
        )
        toast.sig_llm_request.connect(lambda file_path, t=toast: self._request_llm_recommendation_async(file_path, t))
        toast.show()

    def on_batch_dispatch_from_toast(self, files: list[str]):
        if not files:
            return
        self.open_workspace("scan")
        if self.workspace_window:
            self.workspace_window.refresh_scan_tab(files, "实时批量捕获")
            self.workspace_window.open_tab("scan")
        self.tray_icon.showMessage("检测到批量文件", f"共 {len(files)} 个，已进入批量分发模式")

    def on_process_scanned_by_recommendation(self, files: list[str]):
        if not files:
            return

        bucket: dict[str, list[str]] = {}
        for fp in files:
            if not fp or not os.path.exists(fp):
                continue
            target, _ = self.executor.get_extension_target_dir(fp, base_dir=os.path.dirname(fp))
            bucket.setdefault(target, []).append(fp)

        moved_total = 0
        for target_dir, fps in bucket.items():
            if self.executor.move_files(fps, target_dir, action_type="move"):
                moved_total += len(fps)

        if moved_total > 0:
            self.show_success_toast()
            self.tray_icon.showMessage("扩展名分类完成", f"已按扩展名和年月归类 {moved_total} 个文件")
        else:
            self.tray_icon.showMessage("处理失败", "未成功按扩展名分类并按年月归类，文件可能已不存在或被占用")

    def _request_llm_recommendation_async(self, file_path: str, toast: ToastNotification):
        if not self.llm_router:
            toast.mark_llm_request_failed("LLM 未启用，请在设置中配置 API Key")
            return

        llm_cfg = self.runtime_config.get("llm", {}) if isinstance(self.runtime_config, dict) else {}
        api_key = (llm_cfg.get("api_key", "") if isinstance(llm_cfg, dict) else "").strip()
        if not api_key or api_key == "YOUR_API_KEY":
            toast.mark_llm_request_failed("未配置有效 API Key，请先在设置中填写")
            return

        folder_candidates = self.executor.get_llm_folder_candidates()
        if not folder_candidates:
            folder_candidates = ["技术代码", "实证数据", "财务票据"]

        file_name = os.path.basename(file_path)

        def _on_llm_done(folder_name: str):
            def _apply():
                try:
                    if toast is not self.active_toast:
                        return
                    if not toast.isVisible():
                        return
                    final_name = (folder_name or "混沌收集箱").strip()
                    final_path = os.path.join(self.target_dir, final_name)
                    toast.update_recommendation(final_name, final_path, source="AI")
                except Exception as e:
                    logging.error(f"LLM 推荐回填失败: {e}")

            QTimer.singleShot(0, _apply)

        try:
            self.llm_router.classify_file_async_with_callback(
                file_name=file_name,
                user_folders=folder_candidates,
                callback=_on_llm_done,
            )
        except Exception as e:
            logging.error(f"提交异步 LLM 请求失败: {e}")
            toast.mark_llm_request_failed("LLM 请求提交失败，请稍后重试")

    def on_perform_move(self, files, target_path):
        if self.executor.move_files(files, target_path, action_type="move"):
            self.show_success_toast()
        else:
            self.tray_icon.showMessage("处理失败", "未成功归类，文件可能已不存在或被占用")

    def on_perform_new_folder(self, files, new_dir):
        if self.executor.move_files(files, new_dir, action_type="new"):
            self.show_success_toast()
            self.open_explorer(new_dir)
        else:
            self.tray_icon.showMessage("处理失败", "未成功移动到目标目录，文件可能已不存在或被占用")

    def on_process_scanned_batch(self, files, target_path):
        if not files: return
        if self.executor.move_files(files, target_path, action_type="move"):
            self.show_success_toast()
            self.tray_icon.showMessage("功德圆满", f"已将 {len(files)} 个散落文件收编！")
            self.open_explorer(target_path)
        else:
            self.tray_icon.showMessage("处理失败", "批量归类未成功，文件可能已不存在或被占用")

    def on_delete_files(self, files):
        """承接 UI 删除信号：统一由执行层移入回收站并写入历史。"""
        if not files:
            return

        deleted_count = self.executor.delete_files_to_trash(files)

        if deleted_count > 0:
            self.tray_icon.showMessage("已删除（可撤销）", f"共记录 {deleted_count} 条删除历史")
        else:
            self.tray_icon.showMessage("删除失败", "没有成功删除任何文件，可能文件已不存在或被占用")

    def open_explorer(self, path):
        try:
            if sys.platform == 'win32': os.startfile(path)
        except Exception as e:
            logging.error(f"打开资源管理器失败: {e}")

    def show_success_toast(self):
        if self.success_toast:
            self.success_toast.close()
        t = SuccessToast()
        self.success_toast = t
        t.sig_undo.connect(self.on_undo_last_action)
        t.show()

    def on_undo_last_action(self):
        ok, msg = self.executor.undo_last_action()
        title = "撤销成功" if ok else "撤销提示"
        self.tray_icon.showMessage(title, msg)

    # ────────────── 自启 / 快捷方式 ──────────────

    def check_startup(self) -> bool:
        if sys.platform != 'win32': return False
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, self.startup_key_path, 0, winreg.KEY_READ) as key:
                val, _ = winreg.QueryValueEx(key, self.app_name)
                return self.real_executable_line.replace('"', '') in val.replace('"', '')
        except Exception:
            return False

    def toggle_startup(self, checked: bool):
        if sys.platform != 'win32': return
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, self.startup_key_path, 0, winreg.KEY_SET_VALUE) as key:
                if checked:
                    winreg.SetValueEx(key, self.app_name, 0, winreg.REG_SZ, self.real_executable_line)
                else:
                    try:
                        winreg.DeleteValue(key, self.app_name)
                    except FileNotFoundError:
                        pass

            verify_ok = self.check_startup()
            expect_ok = bool(checked)
            if verify_ok == expect_ok:
                if checked:
                    self.tray_icon.showMessage("自启已开启", "下次开机将自动在后台运行。")
                else:
                    self.tray_icon.showMessage("自启已关闭", "已从开机启动项中移除。")
                if hasattr(self, "startup_action"):
                    self.startup_action.blockSignals(True)
                    self.startup_action.setChecked(verify_ok)
                    self.startup_action.blockSignals(False)
            else:
                if hasattr(self, "startup_action"):
                    self.startup_action.blockSignals(True)
                    self.startup_action.setChecked(verify_ok)
                    self.startup_action.blockSignals(False)
                self.tray_icon.showMessage("自启校验失败", "注册表写入状态与开关不一致，请用管理员权限重试。")
                logging.warning(f"自启动状态回验失败：expected={expect_ok}, actual={verify_ok}")
        except Exception as e:
            logging.error(f"自启设置失败: {e}")
            if hasattr(self, "startup_action"):
                self.startup_action.blockSignals(True)
                self.startup_action.setChecked(self.check_startup())
                self.startup_action.blockSignals(False)

    def enable_startup_silently(self):
        """向导完成后静默开启自启"""
        if sys.platform != 'win32': return
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, self.startup_key_path, 0, winreg.KEY_SET_VALUE) as key:
                winreg.SetValueEx(key, self.app_name, 0, winreg.REG_SZ, self.real_executable_line)
            if hasattr(self, "startup_action"):
                self.startup_action.blockSignals(True)
                self.startup_action.setChecked(self.check_startup())
                self.startup_action.blockSignals(False)
        except Exception as e:
            logging.error(f"静默自启设置失败: {e}")

    def create_desktop_shortcut(self):
        if sys.platform != 'win32': return

        kf = get_user_known_folders()
        desktop = kf.get("Desktop", os.path.join(os.path.expanduser("~"), "Desktop"))
        shortcut_path = os.path.join(desktop, "Autosorter.lnk")

        if getattr(sys, 'frozen', False):
            target, args = sys.executable, ""
        else:
            target = sys.executable.replace("python.exe", "pythonw.exe")
            if not os.path.exists(target): target = sys.executable
            args = f'"{os.path.abspath(sys.argv[0])}"'

        icon_location_str = ""
        src_icon = resource_path("app.ico")
        if os.path.exists(src_icon):
            try:
                tmp_icon = os.path.join(tempfile.gettempdir(), "autosorter_tray.ico")
                shutil.copy2(src_icon, tmp_icon)
                icon_location_str = f"$Shortcut.IconLocation = '{tmp_icon}'"
            except Exception: pass

        ps_lines = [
            "$WshShell = New-Object -comObject WScript.Shell",
            f"$Shortcut = $WshShell.CreateShortcut('{shortcut_path}')",
            f"$Shortcut.TargetPath = '{target}'",
            f"$Shortcut.Arguments = '{args}'",
            f"$Shortcut.WorkingDirectory = '{self.work_dir}'",
            icon_location_str,
            "$Shortcut.Save()"
        ]
        ps_script = "\n".join(l for l in ps_lines if l)

        try:
            import base64
            encoded = base64.b64encode(ps_script.encode('utf-16-le')).decode('ascii')
            subprocess.run(["powershell", "-NonInteractive", "-EncodedCommand", encoded],
                           check=True, creationflags=subprocess.CREATE_NO_WINDOW)
            self.tray_icon.showMessage("快捷方式已创建", "桌面图标已生成，双击即可启动！")
        except Exception as e:
            logging.error(f"快捷方式生成失败: {e}")

    # ────────────── 生命周期 ──────────────

    def start(self):
        self.start_monitoring(notify=False)
        self.show_all_signal_timer.start()
        self.schedule_auto_update_check()

    def stop(self):
        self.show_all_signal_timer.stop()
        self.stop_monitoring(notify=False)
        if self.llm_router:
            try:
                self.llm_router.close()
            except Exception as e:
                logging.error(f"关闭 LLM Router 失败: {e}")

    def quit_app(self):
        logging.info("退出 Autosorter...")
        self.buffer_timer.stop()
        self.stop()
        self.tray_icon.hide()
        QApplication.quit()


# ════════════════════════════════════
#  程序入口
# ════════════════════════════════════
if __name__ == "__main__":
    if not acquire_single_instance_lock():
        logging.info("检测到 Autosorter 已在运行，本次启动将退出")
        try:
            with open(SHOW_ALL_SIGNAL_FILE, "w", encoding="utf-8") as f:
                f.write("show_all")
        except Exception as e:
            logging.error(f"写入显示窗口信号失败: {e}")
        sys.exit(0)

    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)

    app_icon = resource_path("app.ico")
    if os.path.exists(app_icon):
        app.setWindowIcon(QIcon(app_icon))
        if sys.platform == "win32":
            try:
                import ctypes
                ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Autosorter.App")
            except Exception:
                pass

    # 加载配置
    app_config = cfg.load_config()
    kf = get_user_known_folders()
    runtime_config, did_onboarding = ensure_runtime_onboarding(kf)

    if ensure_installed_executable(runtime_config):
        sys.exit(0)

    # 运行时配置中的监听目录优先
    runtime_watch_dirs = runtime_config.get("watch_dirs", []) if isinstance(runtime_config, dict) else []
    if isinstance(runtime_watch_dirs, list) and runtime_watch_dirs:
        cfg.set_watch_dirs(app_config, [d for d in runtime_watch_dirs if isinstance(d, str) and d.strip()])
        cfg.mark_onboarding_done(app_config)
        cfg.save_config(app_config)

    # ────── 读取配置构建监控目录 ──────
    watch_dirs = cfg.get_watch_dirs(app_config)
    if not watch_dirs:
        # 防御性兜底
        watch_dirs = [kf["Downloads"], kf["Desktop"], kf["Documents"]]
        cfg.set_watch_dirs(app_config, watch_dirs)
        cfg.save_config(app_config)

    target_dir = cfg.get_target_dir(app_config)
    if not target_dir:
        target_dir = os.path.join(_runtime_base_dir(), "Autosorter_Archive")
        cfg.set_target_dir(app_config, target_dir)
        cfg.save_config(app_config)

    os.makedirs(target_dir, exist_ok=True)

    for k, v in kf.items():
        logging.info(f"OS 路径 [{k}]: {v}")

    # ────── 启动主控制器 ──────
    controller = MainController(app_config, runtime_config, watch_dirs, target_dir)

    if did_onboarding:
        apply_runtime_startup_preferences(controller, runtime_config)

    controller.start()

    try:
        sys.exit(app.exec())
    except KeyboardInterrupt:
        controller.quit_app()
