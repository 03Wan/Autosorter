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
import copy
from pathlib import Path
from urllib.parse import urlparse
from typing import Optional
import requests

from PyQt6.QtWidgets import QApplication, QSystemTrayIcon, QMenu, QStyle, QDialog, QWidget, QVBoxLayout, QHBoxLayout, QLabel, QTabWidget, QPushButton, QTabBar, QMessageBox
from PyQt6.QtGui import QAction, QIcon
from PyQt6.QtCore import Qt, QObject, pyqtSignal, QTimer, QLockFile, QPoint, QSize, QEvent, QRect

import config as cfg
from logging_setup import configure_logging
from watcher import start_watcher, stop_watcher
from ui import ToastNotification, SuccessToast, ScanResultDialog, get_current_theme, themed_question
import ui as ui_module
from executor import FileExecutor
from onboarding import OnboardingWizard
from settings_dialog import SettingsDialog
from history_dialog import HistoryDialog
from database import HabitDatabase
from file_scanner import scan_files
from credential_store import (
    CONFIG_MARKER,
    is_real_secret,
    load_api_key,
    load_update_token,
    store_api_key,
    store_update_token,
)
from update_security import (
    extract_sha256,
    is_trusted_https_url,
    validate_update_info,
    verify_sha256,
    verify_windows_authenticode,
)
from app.llm.llm_router import build_default_router
from workspace_redesign import ModernWorkspaceWindow
from rules_page import DEFAULT_RULES
from automation import build_execution_plan, migrate_rules
from content_intelligence import ContentExtractorRegistry, cloud_payload

configure_logging(cfg.get_app_data_dir(), console=not getattr(sys, "frozen", False))

APP_VERSION = "2.0.3"
UPDATE_CHECK_DELAY_MS = 8000


def _default_update_config() -> dict:
    return {
        "provider": "github",
        "owner": "03Wan",
        "repo": "Autosorter",
        "access_token": "",
        "manifest_url": "",
        "asset_name": "Autosorter.exe",
        "check_timeout_seconds": 12,
        "trusted_download_hosts": [
            "github.com",
            "api.github.com",
            "objects.githubusercontent.com",
            "release-assets.githubusercontent.com",
        ],
        "max_package_mb": 200,
        "signer_subject": "",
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
        # 仅用于定位程序自身资源；用户配置始终由 config.py 放入用户数据目录。
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.abspath(__file__))


RUNTIME_CONFIG_FILE = cfg.get_user_data_file("config.json")
USER_INIT_MARKER_FILE = cfg.get_user_data_file(".autosorter_user_initialized")
INSTANCE_LOCK_FILE = os.path.join(cfg.get_app_data_dir(), "Autosorter.instance.lock")
SHOW_ALL_SIGNAL_FILE = os.path.join(cfg.get_app_data_dir(), "Autosorter.show_all.signal")
_user_program_root = os.path.join(
    os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"),
    "Programs",
)
INSTALLED_EXE_FILE = os.path.join(_user_program_root, "Autosorter", "Autosorter.exe")
INSTALL_META_FILE = cfg.get_user_data_file("install_meta.json")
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


def _initial_rules_for_runtime(
    runtime_config: dict | None, known_folders: dict[str, str] | None = None
) -> tuple[list[dict], bool]:
    """Return persisted rules; seed defaults only for a truly missing setting."""
    if not isinstance(runtime_config, dict):
        return [], False
    if "rules" not in runtime_config:
        defaults, _errors = migrate_rules(_default_rules_for_known_folders(known_folders or get_user_known_folders()))
        return defaults, True
    rules = runtime_config.get("rules")
    if not isinstance(rules, list):
        return [], False
    migrated, _errors = migrate_rules(rules)
    return migrated, False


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
        cfg.atomic_write_text(
            INSTALL_META_FILE,
            json.dumps({"installed_exe": path}, ensure_ascii=False, indent=2),
        )
    except Exception as e:
        logging.warning(f"写入安装路径元数据失败: {e}")


def _normalize_install_dir(raw_dir: str) -> str:
    raw_dir = (raw_dir or "").strip()
    if not raw_dir:
        return ""
    path = os.path.abspath(raw_dir)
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


def _is_safe_install_dir(path: str) -> bool:
    """Reject protected app-store locations accidentally persisted by legacy builds."""
    if not path:
        return False
    normalized = os.path.normcase(os.path.abspath(path))
    components = {component.lower() for component in Path(normalized).parts}
    return bool(normalized) and "windowsapps" not in components


def _resolve_install_target_exe(current_exe: str, runtime_config: dict | None = None) -> str:
    saved = _load_installed_executable_path().strip()
    default_target = os.path.abspath(INSTALLED_EXE_FILE)
    configured_dir = _load_install_dir_from_runtime(runtime_config)
    preferred_dir = configured_dir if _is_safe_install_dir(configured_dir) else _default_install_dir()
    preferred_target = os.path.join(preferred_dir, "Autosorter.exe")

    current_exe = os.path.abspath(current_exe)
    if os.path.normcase(os.path.dirname(current_exe)) == os.path.normcase(preferred_dir):
        _save_installed_executable_path(current_exe)
        return current_exe

    # 安装元数据是可恢复的缓存，不是授权来源。旧版本曾允许它把下一次
    # 启动导向任意历史路径（包括受保护的 WindowsApps 目录），从而让首次
    # 启动陷入“复制失败—后台继续运行”的循环。只接受与当前用户选择的
    # 安装目录完全一致的 Autosorter.exe；其余情况安全地回退到首选目录。
    if saved:
        normalized_saved = os.path.abspath(saved)
        if (
            os.path.basename(normalized_saved).lower() == "autosorter.exe"
            and os.path.normcase(os.path.dirname(normalized_saved)) == os.path.normcase(preferred_dir)
        ):
            return normalized_saved
        logging.warning("忽略不匹配当前安装目录的历史安装路径元数据")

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

        # 运行配置只写入用户数据目录；安装目录仅保存程序文件，避免泄露凭据。
        if isinstance(runtime_config, dict):
            try:
                install_cfg = runtime_config.get("installation", {})
                if not isinstance(install_cfg, dict):
                    install_cfg = {}
                install_cfg["install_dir"] = target_dir
                runtime_config["installation"] = install_cfg
                if not save_runtime_config(runtime_config):
                    raise OSError("保存安装目录设置失败")
            except Exception as cfg_err:
                logging.warning(f"写入目标运行配置失败: {cfg_err}")

        source_dir = os.path.dirname(current_exe)
        source_inner = os.path.join(source_dir, "_internal")
        if os.path.isdir(source_inner):
            shutil.copytree(source_dir, target_dir, dirs_exist_ok=True)
        else:
            shutil.copy2(current_exe, target_exe)

        _save_installed_executable_path(target_exe)
        if _single_instance_lock is not None:
            _single_instance_lock.unlock()
            _single_instance_lock = None
        subprocess.Popen([target_exe], cwd=target_dir)

        return True
    except Exception as e:
        logging.error(f"自动覆盖安装失败，将继续运行当前 exe: {e}")
        return False


def acquire_single_instance_lock() -> bool:
    """防止重复运行：同一用户会话仅允许一个 Autosorter 实例。"""
    global _single_instance_lock

    lock = QLockFile(INSTANCE_LOCK_FILE)
    lock.setStaleLockTime(30_000)
    if not lock.tryLock(100):
        # A hard crash cannot call unlock(). QLockFile verifies the recorded PID
        # before removing a stale file, so a live instance remains protected.
        if not lock.removeStaleLockFile() or not lock.tryLock(100):
            return False

    _single_instance_lock = lock
    return True


def get_user_known_folders():
    """通过 Windows 注册表精准定位桌面/下载/文档，无论用户迁移到哪个盘"""
    home = os.path.expanduser("~")
    dirs = {
        "Downloads": os.path.join(home, "Downloads"),
        "Desktop": os.path.join(home, "Desktop"),
        "Documents": os.path.join(home, "Documents"),
        "Pictures": os.path.join(home, "Pictures"),
        "Videos": os.path.join(home, "Videos"),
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
                try:
                    v, _ = winreg.QueryValueEx(key, "My Pictures")
                    dirs["Pictures"] = os.path.expandvars(v)
                except Exception: pass
                try:
                    v, _ = winreg.QueryValueEx(key, "My Video")
                    dirs["Videos"] = os.path.expandvars(v)
                except Exception: pass
        except Exception as e:
            logging.error(f"注册表解析异常，防御性回退: {e}")
    return dirs


def _default_rules_for_known_folders(known_folders: dict[str, str]) -> list[dict]:
    """Create portable first-run rules from Windows' real known-folder paths."""
    documents = known_folders.get("Documents") or str(Path.home() / "Documents")
    pictures = known_folders.get("Pictures") or str(Path.home() / "Pictures")
    videos = known_folders.get("Videos") or str(Path.home() / "Videos")
    target_by_rule_name = {
        "PDF → PDF 文档": os.path.join(documents, "PDF文档"),
        "Word → 文档/工作": os.path.join(documents, "工作"),
        "Excel → 财务/报表": os.path.join(documents, "财务", "报表"),
        "图片 → 图片/手机照片": os.path.join(pictures, "手机照片"),
        "压缩包 → 压缩包": os.path.join(documents, "压缩包"),
        "视频 → 媒体/视频": videos,
        "下载文件夹 → 下载归档": os.path.join(documents, "下载归档"),
        "微信接收文件 → 微信文件": os.path.join(documents, "微信文件"),
    }
    rules = copy.deepcopy(DEFAULT_RULES)
    for rule in rules:
        target = target_by_rule_name.get(rule.get("name"))
        if target:
            rule["target"] = target
    return rules


def load_runtime_config() -> dict:
    if not os.path.exists(RUNTIME_CONFIG_FILE):
        return {}
    try:
        with open(RUNTIME_CONFIG_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
            if not isinstance(data, dict):
                return {}
            llm = data.get("llm") if isinstance(data.get("llm"), dict) else {}
            stored_value = str(llm.get("api_key") or "").strip()
            migrated = is_real_secret(stored_value) and store_api_key(stored_value)
            secret = load_api_key()
            llm["api_key"] = secret
            data["llm"] = llm
            update = data.get("update") if isinstance(data.get("update"), dict) else {}
            token_value = str(update.get("access_token") or "").strip()
            migrated_token = is_real_secret(token_value) and store_update_token(token_value)
            update["access_token"] = load_update_token()
            data["update"] = update
            if migrated or migrated_token:
                save_runtime_config(data)
            return data
    except Exception as e:
        logging.error(f"读取 config.json 失败: {e}")
        return {}


def save_runtime_config(data: dict) -> bool:
    try:
        payload = json.loads(json.dumps(data, ensure_ascii=False))
        llm = payload.get("llm") if isinstance(payload.get("llm"), dict) else None
        if llm is not None:
            api_key = str(llm.get("api_key") or "").strip()
            if is_real_secret(api_key):
                if not store_api_key(api_key):
                    logging.error("配置未保存：API Key 无法写入系统凭据库")
                    return False
                llm["api_key"] = CONFIG_MARKER
            elif load_api_key():
                llm["api_key"] = CONFIG_MARKER
        update = payload.get("update") if isinstance(payload.get("update"), dict) else None
        if update is not None:
            access_token = str(update.get("access_token") or "").strip()
            if is_real_secret(access_token):
                if not store_update_token(access_token):
                    logging.error("配置未保存：更新访问令牌无法写入系统凭据库")
                    return False
                update["access_token"] = CONFIG_MARKER
            elif load_update_token():
                update["access_token"] = CONFIG_MARKER
        cfg.atomic_write_text(
            RUNTIME_CONFIG_FILE,
            json.dumps(payload, ensure_ascii=False, indent=2),
        )
        return True
    except Exception as e:
        logging.error(f"保存 config.json 失败: {e}")
        return False


def has_user_initialized() -> bool:
    return os.path.exists(USER_INIT_MARKER_FILE)


def mark_user_initialized():
    try:
        cfg.atomic_write_text(USER_INIT_MARKER_FILE, "initialized")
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
    llm_recommendation_ready = pyqtSignal(object, str)
    llm_preview_ready = pyqtSignal(str, object)
    update_check_finished = pyqtSignal(object, bool, str)
    update_download_finished = pyqtSignal(object, str, str)
    scan_finished = pyqtSignal(list, str, str)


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

        initial_rules, seeded_default_rules = _initial_rules_for_runtime(
            self.runtime_config, get_user_known_folders()
        )
        persisted_rules = self.runtime_config.get("rules") if isinstance(self.runtime_config.get("rules"), list) else None
        if seeded_default_rules or persisted_rules != initial_rules:
            self.runtime_config["rules"] = copy.deepcopy(initial_rules)
            if not save_runtime_config(self.runtime_config):
                logging.warning("规则 v2 配置写入失败；本次运行仍会使用内存中的迁移结果")
        self.executor = FileExecutor(target_dir, initial_rules)
        self.executor.rules_changed_callback = self._persist_rule_stats
        self.llm_router = self._build_llm_router()
        self.dnd_mode = False
        self.monitoring_enabled = True
        self._update_check_in_progress = False
        self._update_download_in_progress = False
        self._scan_in_progress = False

        buf_ms = cfg.get_buffer_ms(app_config)
        self.buffer_timer = QTimer(self)
        self.buffer_timer.setSingleShot(True)
        self.buffer_timer.setInterval(buf_ms)
        self.buffer_timer.timeout.connect(self.show_toast)

        self.signaler = FileReadySignaler()
        self.signaler.file_ready.connect(self.on_file_arrived_in_main_thread)
        self.signaler.llm_recommendation_ready.connect(self._apply_llm_recommendation)
        self.signaler.llm_preview_ready.connect(self._apply_workspace_llm_recommendation)
        self.signaler.update_check_finished.connect(self._on_update_check_finished)
        self.signaler.update_download_finished.connect(self._on_update_download_finished)
        self.signaler.scan_finished.connect(self._on_scan_finished)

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
        trusted_hosts = update_cfg.get("trusted_download_hosts", defaults["trusted_download_hosts"])
        if not isinstance(trusted_hosts, list):
            trusted_hosts = defaults["trusted_download_hosts"]
        provider = str(update_cfg.get("provider", defaults["provider"]) or defaults["provider"]).strip().lower()
        owner = str(update_cfg.get("owner", defaults["owner"]) or defaults["owner"]).strip()
        repo = str(update_cfg.get("repo", defaults["repo"]) or defaults["repo"]).strip()
        access_token = str(update_cfg.get("access_token", defaults["access_token"]) or defaults["access_token"]).strip()

        # Migrate the previous official Gitee defaults in memory. A Gitee token
        # must never be forwarded to GitHub, so it is intentionally discarded.
        if provider == "gitee" and owner.lower() == "upp365" and repo.lower() == "autosorter":
            provider = defaults["provider"]
            owner = defaults["owner"]
            repo = defaults["repo"]
            access_token = ""
            trusted_hosts = defaults["trusted_download_hosts"]
        return {
            "provider": provider,
            "owner": owner,
            "repo": repo,
            "access_token": access_token,
            "manifest_url": str(update_cfg.get("manifest_url", defaults["manifest_url"]) or defaults["manifest_url"]).strip(),
            "asset_name": str(update_cfg.get("asset_name", defaults["asset_name"]) or defaults["asset_name"]).strip(),
            "check_timeout_seconds": max(5, min(30, int(update_cfg.get("check_timeout_seconds", defaults["check_timeout_seconds"]) or defaults["check_timeout_seconds"]))),
            "trusted_download_hosts": [str(host).strip().lower() for host in trusted_hosts if str(host).strip()],
            "max_package_mb": max(1, min(500, int(update_cfg.get("max_package_mb", defaults["max_package_mb"]) or defaults["max_package_mb"]))),
            "signer_subject": str(update_cfg.get("signer_subject", defaults["signer_subject"]) or "").strip(),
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
                self.signaler.update_check_finished.emit(info, manual, "")
            except Exception as e:
                logging.error(f"检查更新失败: {e}")
                self.signaler.update_check_finished.emit(None, manual, str(e))

        threading.Thread(target=_worker, name="update-check", daemon=True).start()

    def _on_update_check_finished(self, info: object, manual: bool, error: str):
        self._update_check_in_progress = False
        if error:
            if manual:
                self.tray_icon.showMessage("检查更新", "检查更新失败，请稍后重试")
            return
        if not isinstance(info, dict):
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

    def _fetch_latest_release_info(self, update_cfg: dict) -> Optional[dict]:
        timeout = float(update_cfg.get("check_timeout_seconds", 12) or 12)
        manifest_url = (update_cfg.get("manifest_url") or "").strip()

        if manifest_url:
            trusted_hosts = update_cfg.get("trusted_download_hosts") or []
            if not is_trusted_https_url(manifest_url, trusted_hosts):
                raise ValueError("更新清单地址必须使用 HTTPS 且属于可信域名")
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
                "sha256": str(data.get("sha256") or "").strip(),
            }

        owner = (update_cfg.get("owner") or "").strip()
        repo = (update_cfg.get("repo") or "").strip()
        if not owner or not repo:
            return None

        token = (update_cfg.get("access_token") or "").strip()
        headers = {
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        }
        if token:
            headers["Authorization"] = f"Bearer {token}"
        api = f"https://api.github.com/repos/{owner}/{repo}/releases/latest"
        resp = requests.get(api, headers=headers, timeout=timeout)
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
        checksum = str(chosen.get("sha256") or "").strip() if isinstance(chosen, dict) else ""
        if isinstance(chosen, dict):
            for key in ("browser_download_url", "download_url", "url"):
                value = str(chosen.get(key) or "").strip()
                if value:
                    download_url = value
                    break

        if not checksum and download_url:
            checksum_names = {f"{expected_name}.sha256", "sha256sums", "sha256sums.txt"}
            checksum_asset = next(
                (
                    item
                    for item in assets
                    if isinstance(item, dict)
                    and str(item.get("name") or "").strip().lower() in checksum_names
                ),
                None,
            )
            checksum_url = ""
            if checksum_asset:
                for key in ("browser_download_url", "download_url", "url"):
                    checksum_url = str(checksum_asset.get(key) or "").strip()
                    if checksum_url:
                        break
            trusted_hosts = update_cfg.get("trusted_download_hosts") or []
            if checksum_url and is_trusted_https_url(checksum_url, trusted_hosts):
                with requests.get(checksum_url, headers=headers, timeout=timeout, stream=True) as checksum_response:
                    checksum_response.raise_for_status()
                    if int(checksum_response.headers.get("Content-Length") or 0) <= 16 * 1024:
                        payload = bytearray()
                        for chunk in checksum_response.iter_content(chunk_size=4096):
                            payload.extend(chunk)
                            if len(payload) > 16 * 1024:
                                payload.clear()
                                break
                        if payload:
                            checksum = extract_sha256(payload.decode("utf-8", errors="replace"), expected_name)

        return {
            "version": latest_version,
            "download_url": download_url,
            "notes": notes,
            "sha256": checksum,
        }

    def _prompt_update_available(self, info: dict, manual: bool):
        latest_version = str(info.get("version") or "").strip()
        download_url = str(info.get("download_url") or "").strip()
        notes = str(info.get("notes") or "").strip()

        if not download_url:
            if manual:
                self.tray_icon.showMessage("检查更新", "已发现新版本，但未找到可下载的安装包")
            return

        update_cfg = self._get_update_config()
        security_errors = validate_update_info(info, update_cfg.get("trusted_download_hosts") or [])
        if not update_cfg.get("signer_subject"):
            security_errors.append("未配置可信发布者证书主题")
        if security_errors:
            self.tray_icon.showMessage("安全更新不可用", security_errors[0])
            logging.error("拒绝不满足安全策略的更新: %s", "; ".join(security_errors))
            return

        note_preview = notes[:160].replace("\n", " ") if notes else "暂无更新说明"
        title = "发现新版本"
        body = (
            f"当前版本：v{APP_VERSION}\n"
            f"最新版本：v{latest_version}\n\n"
            f"更新说明：{note_preview}\n\n"
            "是否立即下载并更新？"
        )

        choice = themed_question(None, title, body)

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
                update_cfg = self._get_update_config()
                download_url = str(info.get("download_url") or "").strip()
                parsed = urlparse(download_url)
                file_name = os.path.basename(parsed.path) or "Autosorter_update.exe"
                if not file_name.lower().endswith(".exe"):
                    file_name = "Autosorter_update.exe"
                new_exe = os.path.join(update_dir, file_name)

                max_bytes = int(update_cfg.get("max_package_mb", 200)) * 1024 * 1024
                downloaded = 0
                with requests.get(download_url, stream=True, timeout=60) as resp:
                    resp.raise_for_status()
                    declared_size = int(resp.headers.get("Content-Length") or 0)
                    if declared_size > max_bytes:
                        raise ValueError("更新包超过允许的大小限制")
                    with open(new_exe, "wb") as f:
                        for chunk in resp.iter_content(chunk_size=1024 * 256):
                            if chunk:
                                downloaded += len(chunk)
                                if downloaded > max_bytes:
                                    raise ValueError("更新包超过允许的大小限制")
                                f.write(chunk)

                if not verify_sha256(new_exe, str(info.get("sha256") or "")):
                    raise ValueError("更新包 SHA-256 校验失败")
                signature_ok, signature_message = verify_windows_authenticode(
                    new_exe,
                    str(update_cfg.get("signer_subject") or ""),
                )
                if not signature_ok:
                    raise ValueError(signature_message)
                self.signaler.update_download_finished.emit(info, new_exe, "")
            except Exception as e:
                logging.error(f"下载更新包失败: {e}")
                try:
                    shutil.rmtree(update_dir, ignore_errors=True)
                except Exception:
                    pass

                self.signaler.update_download_finished.emit(info, "", str(e))

        threading.Thread(target=_worker, name="update-download", daemon=True).start()

    def _on_update_download_finished(self, info: object, new_exe: str, error: str):
        self._update_download_in_progress = False
        if error or not new_exe:
            self.tray_icon.showMessage("自动更新", "更新包下载或安全验证失败")
            return
        latest_version = str(info.get("version") or "").strip() if isinstance(info, dict) else ""
        choice = themed_question(
            None,
            "更新包验证完成",
            f"v{latest_version} 已通过来源、哈希和数字签名验证。\n是否现在安装并重启应用？",
        )
        if choice == QMessageBox.StandardButton.Yes:
            if not self._apply_downloaded_update(new_exe):
                self.tray_icon.showMessage("自动更新", "自动安装失败，更新包未被执行")
        else:
            self.tray_icon.showMessage("自动更新", "已取消安装，更新包不会自动执行")

    def _apply_downloaded_update(self, new_exe: str) -> bool:
        if sys.platform != "win32" or not getattr(sys, "frozen", False):
            self.tray_icon.showMessage("自动更新", "当前运行模式不支持自动替换，请手动安装更新")
            return False

        if not os.path.exists(new_exe):
            self.tray_icon.showMessage("自动更新", "更新包不存在，无法安装")
            return False

        try:
            current_exe = os.path.abspath(sys.executable)
            script_name = f"autosorter_apply_update_{int(time.time())}.ps1"
            script_path = os.path.join(tempfile.gettempdir(), script_name)

            script = [
                "param([Parameter(Mandatory=$true)][string]$NewExe, [Parameter(Mandatory=$true)][string]$TargetExe)",
                "$ErrorActionPreference = 'Stop'",
                "$stage = \"$TargetExe.new\"",
                "$backup = \"$TargetExe.previous\"",
                "Start-Sleep -Seconds 2",
                "try {",
                "  Copy-Item -LiteralPath $NewExe -Destination $stage -Force",
                "  if (Test-Path -LiteralPath $backup) { Remove-Item -LiteralPath $backup -Force }",
                "  Move-Item -LiteralPath $TargetExe -Destination $backup -Force",
                "  try {",
                "    Move-Item -LiteralPath $stage -Destination $TargetExe -Force",
                "  } catch {",
                "    Move-Item -LiteralPath $backup -Destination $TargetExe -Force",
                "    throw",
                "  }",
                "  Start-Process -FilePath $TargetExe -WorkingDirectory (Split-Path -Parent $TargetExe)",
                "  Remove-Item -LiteralPath $NewExe -Force -ErrorAction SilentlyContinue",
                "} catch {",
                "  if (-not (Test-Path -LiteralPath $TargetExe) -and (Test-Path -LiteralPath $backup)) {",
                "    Move-Item -LiteralPath $backup -Destination $TargetExe -Force -ErrorAction SilentlyContinue",
                "  }",
                "  if (Test-Path -LiteralPath $TargetExe) {",
                "    Start-Process -FilePath $TargetExe -WorkingDirectory (Split-Path -Parent $TargetExe)",
                "  }",
                "} finally {",
                "  Remove-Item -LiteralPath $stage -Force -ErrorAction SilentlyContinue",
                "  Remove-Item -LiteralPath $PSCommandPath -Force -ErrorAction SilentlyContinue",
                "}",
            ]

            with open(script_path, "w", encoding="utf-8-sig") as f:
                f.write("\r\n".join(script))

            subprocess.Popen(
                [
                    "powershell",
                    "-NoProfile",
                    "-NonInteractive",
                    "-ExecutionPolicy",
                    "Bypass",
                    "-File",
                    script_path,
                    "-NewExe",
                    new_exe,
                    "-TargetExe",
                    current_exe,
                ],
                creationflags=subprocess.CREATE_NO_WINDOW,
            )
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
        self.tray_icon.setToolTip("Autosorter")

        self.tray_menu = QMenu()

        version_action = QAction(f"当前版本：v{APP_VERSION}", self)
        version_action.setEnabled(False)
        self.tray_menu.addAction(version_action)
        self.tray_menu.addSeparator()

        show_all_action = QAction("打开工作台", self)
        show_all_action.triggered.connect(self.show_all_interfaces)
        self.tray_menu.addAction(show_all_action)

        self.tray_menu.addSeparator()

        self.dnd_action = QAction("勿扰模式（暂停弹窗）", self)
        self.dnd_action.setCheckable(True)
        self.dnd_action.toggled.connect(self.toggle_dnd)
        self.tray_menu.addAction(self.dnd_action)

        self.monitor_action = QAction("目录监听：运行中", self)
        self.monitor_action.setCheckable(True)
        self.monitor_action.setChecked(True)
        self.monitor_action.toggled.connect(self.toggle_monitoring)
        self.tray_menu.addAction(self.monitor_action)

        self.tray_menu.addSeparator()

        self.startup_action = QAction("开机自动后台启动", self)
        self.startup_action.setCheckable(True)
        self.startup_action.setChecked(self.check_startup())
        self.startup_action.toggled.connect(self.toggle_startup)
        self.tray_menu.addAction(self.startup_action)

        shortcut_action = QAction("创建桌面快捷方式", self)
        shortcut_action.triggered.connect(self.create_desktop_shortcut)
        self.tray_menu.addAction(shortcut_action)

        update_action = QAction("检查更新", self)
        update_action.triggered.connect(lambda: self.check_for_updates(manual=True))
        self.tray_menu.addAction(update_action)

        self.tray_menu.addSeparator()

        quit_action = QAction("退出 Autosorter", self)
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

        old_dirs = list(self.watch_dirs)
        new_dirs = cfg.get_watch_dirs(self.app_config)
        new_buf = cfg.get_buffer_ms(self.app_config)

        # 热重启监控
        self.watch_dirs = new_dirs
        self.buffer_timer.setInterval(new_buf)
        if self.workspace_window and hasattr(self.workspace_window, "refresh_watch_dirs"):
            self.workspace_window.refresh_watch_dirs(old_dirs, new_dirs)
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

    def on_rules_changed(self, rules: list[dict]):
        """保存规则并立即应用到本地分类执行链。"""
        if not isinstance(rules, list):
            return
        self.executor.set_rules(rules)
        self.runtime_config["rules"] = rules
        save_runtime_config(self.runtime_config)

    def _persist_rule_stats(self, rules: list[dict]):
        self.runtime_config["rules"] = rules
        save_runtime_config(self.runtime_config)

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

        if self._scan_in_progress:
            self.tray_icon.showMessage("扫描进行中", "请等待当前扫描完成")
            return
        logging.info(f"启动全面文件扫描: {source_label}")
        # 兼容旧配置：即使用户历史 allowed_extensions 未更新，也支持扫描常见可执行文件。
        valid_exts = cfg.get_allowed_extensions(self.app_config)
        exclude = set(cfg.get_exclude_patterns(self.app_config))

        self._scan_in_progress = True
        self.tray_icon.showMessage("正在扫描", "扫描会在后台运行，你可以继续使用 Autosorter")

        def _worker():
            try:
                # 待整理页只列出直接散落在所选目录根层的文件；子目录
                # 已经具有归档结构，应交由“智能治理”按需递归扫描。
                found_files = scan_files(scan_dirs, valid_exts, exclude, recursive=False)
                self.signaler.scan_finished.emit(found_files, str(source_label), "")
            except Exception as exc:
                logging.exception("扫描失败")
                self.signaler.scan_finished.emit([], str(source_label), str(exc))

        threading.Thread(target=_worker, name="file-scan", daemon=True).start()

    def _on_scan_finished(self, found_files: list[str], source_label: str, error: str):
        self._scan_in_progress = False
        if error:
            self.tray_icon.showMessage("扫描失败", "部分目录无法扫描，请查看诊断日志")
            return
        if not found_files:
            self.tray_icon.showMessage("扫描完成", "没有发现需要整理的文件")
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
        folder = QFileDialog.getExistingDirectory(None, "选择要扫描根层文件的文件夹", os.path.expanduser("~"))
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
            allowed_exts = cfg.get_allowed_extensions(self.app_config)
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
                self.monitor_action.setText("目录监听：运行中")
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
                self.monitor_action.setText("目录监听：已暂停")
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
        allowed_exts = cfg.get_allowed_extensions(self.app_config)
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

        matched_rule = self.executor.get_rule_match(files[0])
        if matched_rule:
            configured_rule = self.executor.rules[matched_rule.rule_index]
            actions = configured_rule.get("actions") or []
            can_run_automatically = (
                configured_rule.get("mode") == "automatic"
                and bool(configured_rule.get("previewed"))
                and any(action.get("type") in {"move", "rename", "subfolder"} for action in actions)
            )
            if can_run_automatically:
                plan = build_execution_plan(configured_rule, files)
                result = self.executor.execute_plan(plan, mode="automatic")
                if result.succeeded:
                    self.show_success_toast()
                    succeeded = {os.path.normcase(os.path.abspath(path)) for path in result.succeeded}
                    files = [path for path in files if os.path.normcase(os.path.abspath(path)) not in succeeded]
                    if not files:
                        self.tray_icon.showMessage("自动整理完成", f"规则“{configured_rule.get('name')}”已整理 {len(result.succeeded)} 个文件")
                        return
        if matched_rule and matched_rule.action == "进入待整理":
            self.on_batch_dispatch_from_toast(files)
            return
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
        deferred: list[str] = []
        for fp in files:
            if not fp or not os.path.exists(fp):
                continue
            matched_rule = self.executor.get_rule_match(fp)
            if matched_rule and matched_rule.action == "进入待整理":
                deferred.append(fp)
                continue
            target, _ = self.executor.get_recommendation(fp)
            bucket.setdefault(target, []).append(fp)

        moved_total = 0
        failed_total = 0
        for target_dir, fps in bucket.items():
            if self.executor.move_files(fps, target_dir, action_type="move"):
                moved_total += len(self.executor.last_move_result.succeeded)
            failed_total += len(self.executor.last_move_result.failed)

        if moved_total > 0:
            self.show_success_toast()
            detail = f"已根据规则、历史或文件类型整理 {moved_total} 个文件"
            if failed_total:
                detail += f"，另有 {failed_total} 个失败并保留在原位置"
            self.tray_icon.showMessage("分类完成" if not failed_total else "部分分类完成", detail)
        elif not deferred:
            self.tray_icon.showMessage("处理失败", "未成功整理文件，文件可能已不存在或被占用")
        if deferred:
            self.on_batch_dispatch_from_toast(deferred)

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
        content_cfg = self.runtime_config.get("content", {}) if isinstance(self.runtime_config, dict) else {}
        content_cfg = content_cfg if isinstance(content_cfg, dict) else {}
        cloud_content_enabled = bool(content_cfg.get("cloud_enabled", False))

        def _on_llm_done(folder_name: str):
            self.signaler.llm_recommendation_ready.emit(toast, folder_name)

        def _submit() -> None:
            try:
                excerpt = ""
                if cloud_content_enabled:
                    extractor = ContentExtractorRegistry(
                        ocr_enabled=bool(content_cfg.get("ocr_enabled", True))
                    )
                    result = extractor.extract(file_path)
                    if not result.error:
                        excerpt = cloud_payload(result)["text_excerpt"]
                self.llm_router.classify_file_async_with_callback(
                    file_name=file_name,
                    user_folders=folder_candidates,
                    callback=_on_llm_done,
                    content_excerpt=excerpt,
                )
            except Exception as e:
                logging.error(f"提交异步 LLM 请求失败: {e}")
                self.signaler.llm_recommendation_ready.emit(toast, "混沌收集箱")

        threading.Thread(target=_submit, name="llm-content-preview", daemon=True).start()

    def request_workspace_llm_recommendation(self, file_path: str) -> tuple[bool, str]:
        """从整理预览显式请求 AI；返回是否成功提交以及用户可见状态。"""
        if not self.llm_router:
            return False, "AI 服务未启用，请先在设置中配置 API Key"
        llm_cfg = self.runtime_config.get("llm", {}) if isinstance(self.runtime_config, dict) else {}
        api_key = (llm_cfg.get("api_key", "") if isinstance(llm_cfg, dict) else "").strip()
        if not api_key or api_key == "YOUR_API_KEY":
            return False, "未配置有效 API Key，请先在设置中填写"
        if not file_path or not os.path.isfile(file_path):
            return False, "文件已不存在，无法进行 AI 分析"

        folder_candidates = self.executor.get_llm_folder_candidates() or ["技术代码", "实证数据", "财务票据"]
        content_cfg = self.runtime_config.get("content", {}) if isinstance(self.runtime_config, dict) else {}
        content_cfg = content_cfg if isinstance(content_cfg, dict) else {}
        cloud_content_enabled = bool(content_cfg.get("cloud_enabled", False))

        def _on_done(result: dict) -> None:
            self.signaler.llm_preview_ready.emit(file_path, result)

        def _submit() -> None:
            try:
                excerpt = ""
                if cloud_content_enabled:
                    extractor = ContentExtractorRegistry(ocr_enabled=bool(content_cfg.get("ocr_enabled", True)))
                    extracted = extractor.extract(file_path)
                    if not extracted.error:
                        excerpt = cloud_payload(extracted)["text_excerpt"]
                self.llm_router.classify_file_details_async_with_callback(
                    file_name=os.path.basename(file_path),
                    user_folders=folder_candidates,
                    callback=_on_done,
                    content_excerpt=excerpt,
                )
            except Exception as exc:
                logging.error(f"提交整理预览 AI 请求失败: {exc}")
                _on_done({"ok": False, "reason": "AI 请求失败，请稍后重试", "confidence": 0})

        threading.Thread(target=_submit, name="llm-workspace-preview", daemon=True).start()
        scope = "文件名和正文片段" if cloud_content_enabled else "文件名"
        return True, f"正在请求 AI 根据{scope}分析…"

    def _apply_workspace_llm_recommendation(self, file_path: str, result: object) -> None:
        if self.workspace_window and hasattr(self.workspace_window, "apply_ai_recommendation"):
            self.workspace_window.apply_ai_recommendation(file_path, result)

    def _apply_llm_recommendation(self, toast: ToastNotification, folder_name: str):
        """Apply a worker result on the Qt main thread via a queued signal."""
        try:
            if toast is not self.active_toast or not toast.isVisible():
                return
            final_name = (folder_name or "混沌收集箱").strip()
            final_path = os.path.join(self.target_dir, final_name)
            toast.update_recommendation(final_name, final_path, source="AI")
        except RuntimeError:
            # The toast may have been deleted while the request was in flight.
            return
        except Exception as e:
            logging.error(f"LLM 推荐回填失败: {e}")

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
            result = self.executor.last_move_result
            detail = f"已整理 {len(result.succeeded)} 个文件"
            if result.failed:
                detail += f"，{len(result.failed)} 个失败并保留在原位置"
            self.tray_icon.showMessage("整理完成" if not result.failed else "部分整理完成", detail)
            self.open_explorer(target_path)
        else:
            self.tray_icon.showMessage("处理失败", "批量归类未成功，文件可能已不存在或被占用")

    def on_delete_files(self, files):
        """承接 UI 删除信号：统一由执行层移入回收站并写入历史。"""
        existing_files = [path for path in files if path and os.path.exists(path)]
        if not existing_files:
            return

        preview_names = [os.path.basename(path) for path in existing_files[:3]]
        preview = "\n".join(f"• {name}" for name in preview_names)
        if len(existing_files) > 3:
            preview += f"\n• 以及另外 {len(existing_files) - 3} 个文件"
        choice = themed_question(
            None,
            "确认移入回收站",
            f"即将把 {len(existing_files)} 个文件移入系统回收站：\n\n{preview}\n\n"
            "可在 Autosorter 历史记录中尝试撤销；能否恢复取决于系统回收站状态。",
        )
        if choice != QMessageBox.StandardButton.Yes:
            self.tray_icon.showMessage("已取消", "没有删除任何文件")
            return

        deleted_count = self.executor.delete_files_to_trash(existing_files)

        if deleted_count > 0:
            self.tray_icon.showMessage("已移入回收站", f"共处理 {deleted_count} 个文件，可在历史记录中尝试撤销")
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
        # 桌面应用首次启动必须可见。此前仅初始化托盘与监听器，主工作台
        # 从未打开，用户会误以为程序启动失败。
        self.open_workspace("scan", show_all_tabs=True)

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
    local_dev_mode = "--dev" in sys.argv
    if local_dev_mode:
        sys.argv = [arg for arg in sys.argv if arg != "--dev"]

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

    if not local_dev_mode and ensure_installed_executable(runtime_config):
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
        documents_dir = kf.get("Documents") or str(Path.home() / "Documents")
        target_dir = os.path.join(documents_dir, "Autosorter Archive")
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
    if local_dev_mode:
        QTimer.singleShot(250, controller.show_all_interfaces)

    try:
        sys.exit(app.exec())
    except KeyboardInterrupt:
        controller.quit_app()
