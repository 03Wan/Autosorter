import sys
import os
import json
import logging
from typing import Optional

from PyQt6.QtWidgets import QApplication, QSystemTrayIcon, QMenu, QStyle
from PyQt6.QtGui import QAction, QIcon
<<<<<<< HEAD
from PyQt6.QtCore import Qt, QObject, pyqtSignal, QTimer, QLockFile, QDir
=======
from PyQt6.QtCore import Qt, QObject, pyqtSignal, QTimer
>>>>>>> 39789e80306a9d141869f3a5d484dc14cd3f112d

import config as cfg
from watcher import start_watcher, stop_watcher
from ui import (ToastNotification, SuccessToast, ScanResultDialog,
                apply_theme, get_current_theme, toggle_theme,
                _current_theme_is_dark, DARK_THEME, LIGHT_THEME)
import ui as ui_module
from executor import FileExecutor
<<<<<<< HEAD
from onboarding import OnboardingWizard
=======
from onboarding import QuickOnboardingDialog
>>>>>>> 39789e80306a9d141869f3a5d484dc14cd3f112d
from settings_dialog import SettingsDialog
from history_dialog import HistoryDialog
from database import HabitDatabase
from app.llm.llm_router import build_default_router

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - [%(threadName)s] - %(levelname)s - %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S'
)

RUNTIME_CONFIG_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "config.json")
<<<<<<< HEAD
_single_instance_lock: Optional[QLockFile] = None
=======
>>>>>>> 39789e80306a9d141869f3a5d484dc14cd3f112d


def resource_path(relative_path):
    """ Get absolute path to resource, works for dev and for PyInstaller """
    try:
        # PyInstaller creates a temp folder and stores path in _MEIPASS
        base_path = sys._MEIPASS
    except Exception:
        base_path = os.path.abspath(".")

    return os.path.join(base_path, relative_path)


<<<<<<< HEAD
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


=======
>>>>>>> 39789e80306a9d141869f3a5d484dc14cd3f112d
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


def ensure_runtime_onboarding(kf: dict) -> dict:
    """首次启动检查：若 config.json 不存在，弹出引导并生成。"""
    if os.path.exists(RUNTIME_CONFIG_FILE):
        return load_runtime_config()

<<<<<<< HEAD
    wizard = OnboardingWizard(kf)
    if wizard.exec() == OnboardingWizard.DialogCode.Accepted and wizard.result_payload:
        save_runtime_config(wizard.result_payload)
        return wizard.result_payload

    default_watch = kf.get("Downloads", os.path.join(os.path.expanduser("~"), "Downloads"))
=======
    default_watch = kf.get("Downloads", os.path.join(os.path.expanduser("~"), "Downloads"))
    dlg = QuickOnboardingDialog(default_watch_dir=default_watch)
    if dlg.exec() == QuickOnboardingDialog.DialogCode.Accepted and dlg.result_payload:
        save_runtime_config(dlg.result_payload)
        return dlg.result_payload
>>>>>>> 39789e80306a9d141869f3a5d484dc14cd3f112d

    fallback = {
        "onboarding_done": True,
        "watch_dirs": [default_watch],
        "llm": {
            "provider": "openai",
            "api_key": "YOUR_API_KEY",
            "base_url": "https://api.openai.com/v1",
            "model": "gpt-4o-mini",
        },
    }
    save_runtime_config(fallback)
    return fallback


<<<<<<< HEAD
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


=======
>>>>>>> 39789e80306a9d141869f3a5d484dc14cd3f112d
class FileReadySignaler(QObject):
    file_ready = pyqtSignal(str)


class MainController(QObject):
    def __init__(self, app_config, runtime_config: dict, watch_dirs: list[str], target_dir: str):
        super().__init__()
        self.app_config = app_config
        self.runtime_config = runtime_config if isinstance(runtime_config, dict) else {}
        self.watch_dirs = watch_dirs
        self.target_dir = target_dir
        self.ready_files = []
        self.active_toast: Optional[ToastNotification] = None
        self.success_toast: Optional[SuccessToast] = None
        self.scan_dialog: Optional[ScanResultDialog] = None
        self.observer = None
<<<<<<< HEAD
        self._settings_windows: list[SettingsDialog] = []
        self._history_windows: list[HistoryDialog] = []
        self.db = HabitDatabase()
=======
>>>>>>> 39789e80306a9d141869f3a5d484dc14cd3f112d

        self.executor = FileExecutor(target_dir)
        self.llm_router = self._build_llm_router()
        self.dnd_mode = False

        buf_ms = cfg.get_buffer_ms(app_config)
        self.buffer_timer = QTimer(self)
        self.buffer_timer.setSingleShot(True)
        self.buffer_timer.setInterval(buf_ms)
        self.buffer_timer.timeout.connect(self.show_toast)

        self.signaler = FileReadySignaler()
        self.signaler.file_ready.connect(self.on_file_arrived_in_main_thread)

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
        ui_module._current_theme_is_dark = (saved_theme == "dark")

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
            QMenu::item:selected {{ background-color: {theme['btn_bg'] if 'gradient' not in theme['btn_bg'] else '#89B4FA'}; color: #11111B; font-weight: bold; }}
            QMenu::separator {{ height: 1px; background-color: {theme['border_color']}; margin: 4px 10px; }}
        """)

    def init_tray(self):
        self.tray_icon = QSystemTrayIcon(self)
        icon_path = resource_path("app.ico")
        if os.path.exists(icon_path):
            self.tray_icon.setIcon(QIcon(icon_path))
        else:
            self.tray_icon.setIcon(QApplication.style().standardIcon(QStyle.StandardPixmap.SP_DriveHDIcon))
        self.tray_icon.setToolTip("Autosorter 智能引擎")

        self.tray_menu = QMenu()

        # 主题切换
<<<<<<< HEAD
        self.theme_action = QAction("🌗 切换浅色/深色模式", self)
=======
        self.theme_action = QAction("🌗 切换日间/暗夜模式", self)
>>>>>>> 39789e80306a9d141869f3a5d484dc14cd3f112d
        self.theme_action.triggered.connect(self.on_toggle_theme)
        self.tray_menu.addAction(self.theme_action)

        # ⚙️ 设置（Phase 2B 新增）
        settings_action = QAction("⚙️ 打开设置", self)
        settings_action.triggered.connect(self.open_settings)
        self.tray_menu.addAction(settings_action)

        # 📋 历史（Phase 3A 新增）
        history_action = QAction("📋 查看归类历史记录", self)
        history_action.triggered.connect(self.open_history)
        self.tray_menu.addAction(history_action)

        self.tray_menu.addSeparator()

        scan_action = QAction("🔍 一键提取散落文件（监控中）", self)
        scan_action.triggered.connect(self.scan_unclassified_files)
        self.tray_menu.addAction(scan_action)

        # 📂 自定义扫描（Phase 3B 新增）
        custom_scan_action = QAction("📂 扫描指定文件夹...", self)
        custom_scan_action.triggered.connect(self.scan_custom_folder)
        self.tray_menu.addAction(custom_scan_action)

        self.tray_menu.addSeparator()

        self.dnd_action = QAction("🔕 沉浸模式（勿扰）", self)
        self.dnd_action.setCheckable(True)
        self.dnd_action.toggled.connect(self.toggle_dnd)
        self.tray_menu.addAction(self.dnd_action)

        self.tray_menu.addSeparator()

        self.startup_action = QAction("🚀 开机静默自启", self)
        self.startup_action.setCheckable(True)
        self.startup_action.setChecked(self.check_startup())
        self.startup_action.toggled.connect(self.toggle_startup)
        self.tray_menu.addAction(self.startup_action)

        shortcut_action = QAction("📌 在桌面生成快捷入口", self)
        shortcut_action.triggered.connect(self.create_desktop_shortcut)
        self.tray_menu.addAction(shortcut_action)

        self.tray_menu.addSeparator()

        quit_action = QAction("🛑 完全退出引擎", self)
        quit_action.triggered.connect(self.quit_app)
        self.tray_menu.addAction(quit_action)

        self.update_tray_theme()
        self.tray_icon.setContextMenu(self.tray_menu)
        self.tray_icon.show()
        self.tray_icon.showMessage("引擎就绪", "Autosorter 已藏居右下角，右键单击可配置！")

    # ────────────── 设置面板（Phase 2B）──────────────

    def open_settings(self):
        dlg = SettingsDialog(self.app_config)
        dlg.sig_settings_changed.connect(self.on_settings_changed)
<<<<<<< HEAD
        dlg.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, True)
        dlg.destroyed.connect(lambda *_args, w=dlg: self._on_settings_window_destroyed(w))
        self._settings_windows.append(dlg)
        dlg.show()
=======
        dlg.exec()
>>>>>>> 39789e80306a9d141869f3a5d484dc14cd3f112d

    def on_settings_changed(self):
        """配置保存后：重启 watchdog + 同步主题"""
        saved_theme = cfg.get_theme(self.app_config)
        ui_module._current_theme_is_dark = (saved_theme == "dark")
        self.update_tray_theme()

        new_dirs = cfg.get_watch_dirs(self.app_config)
        new_buf = cfg.get_buffer_ms(self.app_config)

        # 热重启监控
        if self.observer:
            stop_watcher(self.observer)
        self.watch_dirs = new_dirs
        self.buffer_timer.setInterval(new_buf)
        self.observer = start_watcher(self.watch_dirs, self.signaler.file_ready.emit)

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

    def on_toggle_theme(self):
        toggle_theme()
        new_theme_name = "dark" if ui_module._current_theme_is_dark else "light"
        cfg.set_theme(self.app_config, new_theme_name)
        cfg.save_config(self.app_config)
        self.update_tray_theme()
        self.tray_icon.showMessage("变装完毕", "全局界面样式已切换并保存！")

    def open_history(self):
<<<<<<< HEAD
        dlg = HistoryDialog(self.db)
        dlg.sig_undo_records.connect(self.on_undo_history_records)
        dlg.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, True)
        dlg.destroyed.connect(lambda *_args, w=dlg: self._on_history_window_destroyed(w))
        self._history_windows.append(dlg)
        dlg.show()

    def _on_settings_window_destroyed(self, win):
        try:
            self._settings_windows.remove(win)
        except ValueError:
            pass

    def _on_history_window_destroyed(self, win):
        try:
            self._history_windows.remove(win)
        except ValueError:
            pass

    def on_undo_history_records(self, records: list[dict]):
        ok, msg = self.executor.undo_operations(records)
        title = "撤销完成" if ok else "撤销失败"
        self.tray_icon.showMessage(title, msg)
=======
        db = HabitDatabase()
        dlg = HistoryDialog(db)
        dlg.exec()
>>>>>>> 39789e80306a9d141869f3a5d484dc14cd3f112d

    # ────────────── 扫描 ──────────────

    def scan_unclassified_files(self, target_dir=None):
        """全面扫描逻辑。如果 target_dir 为空则扫描默认监控目录，否则扫描指定目录。"""
        scan_dirs = [target_dir] if target_dir else self.watch_dirs
        source_label = target_dir if target_dir else "所有默认监控目录"
        
        logging.info(f"启动全面文件扫描: {source_label}")
<<<<<<< HEAD
        valid_exts = cfg.get_allowed_extensions(self.app_config)
=======
        valid_exts = {
            '.doc', '.docx', '.xls', '.xlsx', '.ppt', '.pptx',
            '.pdf', '.wps', '.et', '.dps',
            '.jpg', '.jpeg', '.png', '.gif', '.bmp', '.webp', '.svg'
        }
>>>>>>> 39789e80306a9d141869f3a5d484dc14cd3f112d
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
            return

        if self.scan_dialog:
            self.scan_dialog.close()
        self.scan_dialog = ScanResultDialog(found_files, source_label)
        self.scan_dialog.sig_process_all.connect(self.on_process_scanned_batch)
<<<<<<< HEAD
        self.scan_dialog.sig_delete_files.connect(self.on_delete_files)
        self.scan_dialog.sig_process_by_recommendation.connect(self.on_process_scanned_by_recommendation)
=======
>>>>>>> 39789e80306a9d141869f3a5d484dc14cd3f112d
        self.scan_dialog.show()

    def scan_custom_folder(self):
        """Phase 3B: 让用户通过对话框挑选文件夹进行扫描"""
        from PyQt6.QtWidgets import QFileDialog
        folder = QFileDialog.getExistingDirectory(None, "选择要深度扫描并整理的文件夹", os.path.expanduser("~"))
        if folder:
            self.scan_unclassified_files(folder)

    # ────────────── 监听回调 ──────────────

    def toggle_dnd(self, checked: bool):
        self.dnd_mode = checked

    def on_file_arrived_in_main_thread(self, file_path: str):
<<<<<<< HEAD
        _, ext = os.path.splitext(file_path)
        allowed_exts = cfg.get_allowed_extensions(self.app_config)
        if ext and ext.lower() not in allowed_exts:
            return
=======
>>>>>>> 39789e80306a9d141869f3a5d484dc14cd3f112d
        logging.info(f"队列收容: {file_path}")
        self.ready_files.append(file_path)
        self.buffer_timer.start()

    def show_toast(self):
        if not self.ready_files or self.dnd_mode:
            return
        files = self.ready_files.copy()
        self.ready_files.clear()

<<<<<<< HEAD
        # 多文件实时捕获时进入扫描页，支持逐个勾选与按推荐分发
        if len(files) >= 2:
            if self.scan_dialog:
                self.scan_dialog.close()
            self.scan_dialog = ScanResultDialog(files, "实时批量捕获")
            self.scan_dialog.sig_process_all.connect(self.on_process_scanned_batch)
            self.scan_dialog.sig_delete_files.connect(self.on_delete_files)
            self.scan_dialog.sig_process_by_recommendation.connect(self.on_process_scanned_by_recommendation)
            self.scan_dialog.show()
            self.tray_icon.showMessage("检测到批量文件", f"共 {len(files)} 个，已进入批量分发模式")
            return

=======
>>>>>>> 39789e80306a9d141869f3a5d484dc14cd3f112d
        if self.active_toast:
            self.active_toast.close()

        rec_path, rec_name, _ = self.executor.get_recommendation_with_confidence(files[0])
        toast = ToastNotification(files, rec_name, rec_path)
        self.active_toast = toast
        toast.sig_move_to_rec.connect(self.on_perform_move)
        toast.sig_move_to_new.connect(self.on_perform_new_folder)
        toast.sig_delete.connect(self.on_delete_files)
<<<<<<< HEAD
        toast.sig_llm_request.connect(lambda file_path, t=toast: self._request_llm_recommendation_async(file_path, t))
        toast.show()

    def on_process_scanned_by_recommendation(self, files: list[str]):
        if not files:
            return

        bucket: dict[str, list[str]] = {}
        for fp in files:
            if not fp or not os.path.exists(fp):
                continue
            rec_path, _, _ = self.executor.get_recommendation_with_confidence(fp)
            target = rec_path if rec_path else os.path.join(self.target_dir, "其他归档")
            bucket.setdefault(target, []).append(fp)

        moved_total = 0
        for target_dir, fps in bucket.items():
            if self.executor.move_files(fps, target_dir, action_type="move"):
                moved_total += len(fps)

        if moved_total > 0:
            self.show_success_toast()
            self.tray_icon.showMessage("自动分发完成", f"已按推荐分发 {moved_total} 个文件到不同目录")
        else:
            self.tray_icon.showMessage("处理失败", "未成功自动分发，文件可能已不存在或被占用")

=======
        toast.sig_llm_request.connect(self.on_llm_request_from_toast)
        toast.show()

>>>>>>> 39789e80306a9d141869f3a5d484dc14cd3f112d
    def on_llm_request_from_toast(self, file_path: str):
        toast = self.active_toast
        if not toast:
            return
        self._request_llm_recommendation_async(file_path, toast)

    def _request_llm_recommendation_async(self, file_path: str, toast: ToastNotification):
        if not self.llm_router:
            toast.mark_llm_request_failed("LLM 未启用，请在设置中配置 API Key")
            return

<<<<<<< HEAD
        llm_cfg = self.runtime_config.get("llm", {}) if isinstance(self.runtime_config, dict) else {}
        api_key = (llm_cfg.get("api_key", "") if isinstance(llm_cfg, dict) else "").strip()
        if not api_key or api_key == "YOUR_API_KEY":
            toast.mark_llm_request_failed("未配置有效 API Key，请先在设置中填写")
            return

=======
>>>>>>> 39789e80306a9d141869f3a5d484dc14cd3f112d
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
<<<<<<< HEAD
        else:
            self.tray_icon.showMessage("处理失败", "未成功归类，文件可能已不存在或被占用")
=======
>>>>>>> 39789e80306a9d141869f3a5d484dc14cd3f112d

    def on_perform_new_folder(self, files, new_dir):
        if self.executor.move_files(files, new_dir, action_type="new"):
            self.show_success_toast()
            self.open_explorer(new_dir)
<<<<<<< HEAD
        else:
            self.tray_icon.showMessage("处理失败", "未成功移动到目标目录，文件可能已不存在或被占用")
=======
>>>>>>> 39789e80306a9d141869f3a5d484dc14cd3f112d

    def on_process_scanned_batch(self, files, target_path):
        if not files: return
        if self.executor.move_files(files, target_path, action_type="move"):
            self.show_success_toast()
            self.tray_icon.showMessage("功德圆满", f"已将 {len(files)} 个散落文件收编！")
            self.open_explorer(target_path)
<<<<<<< HEAD
        else:
            self.tray_icon.showMessage("处理失败", "批量归类未成功，文件可能已不存在或被占用")
=======
>>>>>>> 39789e80306a9d141869f3a5d484dc14cd3f112d

    def on_delete_files(self, files):
        """承接 UI 删除信号：统一由执行层移入回收站并写入历史。"""
        if not files:
            return

        deleted_count = self.executor.delete_files_to_trash(files)

        if deleted_count > 0:
<<<<<<< HEAD
            self.tray_icon.showMessage("已删除（可撤销）", f"共记录 {deleted_count} 条删除历史")
        else:
            self.tray_icon.showMessage("删除失败", "没有成功删除任何文件，可能文件已不存在或被占用")
=======
            self.tray_icon.showMessage("已移入回收站", f"共记录 {deleted_count} 条删除历史")
>>>>>>> 39789e80306a9d141869f3a5d484dc14cd3f112d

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
                    self.tray_icon.showMessage("自启已开启", "下次开机将自动在后台运行。")
                else:
                    winreg.DeleteValue(key, self.app_name)
                    self.tray_icon.showMessage("自启已关闭", "已从开机启动项中移除。")
        except Exception as e:
            logging.error(f"自启设置失败: {e}")

    def enable_startup_silently(self):
        """向导完成后静默开启自启"""
        if sys.platform != 'win32': return
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, self.startup_key_path, 0, winreg.KEY_SET_VALUE) as key:
                winreg.SetValueEx(key, self.app_name, 0, winreg.REG_SZ, self.real_executable_line)
            self.startup_action.setChecked(True)
        except Exception as e:
            logging.error(f"静默自启设置失败: {e}")

    def create_desktop_shortcut(self):
        if sys.platform != 'win32': return
        import subprocess, shutil, tempfile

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
        self.observer = start_watcher(self.watch_dirs, self.signaler.file_ready.emit)

    def stop(self):
        if self.observer:
            stop_watcher(self.observer)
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
<<<<<<< HEAD
    if not acquire_single_instance_lock():
        logging.info("检测到 Autosorter 已在运行，本次启动将退出")
        if sys.platform == "win32":
            try:
                import ctypes
                ctypes.windll.user32.MessageBoxW(0, "Autosorter 已在运行，请在系统托盘中查看。", "Autosorter", 0x40)
            except Exception:
                pass
        sys.exit(0)

=======
>>>>>>> 39789e80306a9d141869f3a5d484dc14cd3f112d
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)

    # 加载配置
    app_config = cfg.load_config()
    kf = get_user_known_folders()
<<<<<<< HEAD
    first_runtime_boot = not os.path.exists(RUNTIME_CONFIG_FILE)
=======
>>>>>>> 39789e80306a9d141869f3a5d484dc14cd3f112d
    runtime_config = ensure_runtime_onboarding(kf)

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
        target_dir = os.path.join(kf.get("Documents", os.path.expanduser("~")), "Autosorter_Archive")
        cfg.set_target_dir(app_config, target_dir)
        cfg.save_config(app_config)

    os.makedirs(target_dir, exist_ok=True)

    for k, v in kf.items():
        logging.info(f"OS 路径 [{k}]: {v}")

    # ────── 启动主控制器 ──────
    controller = MainController(app_config, runtime_config, watch_dirs, target_dir)

<<<<<<< HEAD
    if first_runtime_boot:
        apply_runtime_startup_preferences(controller, runtime_config)

=======
>>>>>>> 39789e80306a9d141869f3a5d484dc14cd3f112d
    controller.start()

    try:
        sys.exit(app.exec())
    except KeyboardInterrupt:
        controller.quit_app()
