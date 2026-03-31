import os
import sys
import json
from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QWidget, QListWidget, QListWidgetItem, QLineEdit, QFrame,
    QSpinBox, QComboBox, QFileDialog, QAbstractItemView,
    QScrollArea, QSizePolicy
)
from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QGuiApplication, QIcon
from PyQt6.QtCore import QPoint

import config as cfg
from ui import get_current_theme, get_app_icon_path, FONT_TITLE, FONT_SUBTITLE, BUTTON_HEIGHT, themed_warning


def _runtime_base_dir() -> str:
    if getattr(sys, "frozen", False):
        # 与 main.py 保持一致：打包后运行配置写入 exe 同目录。
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.abspath(__file__))


RUNTIME_CONFIG_FILE = os.path.join(_runtime_base_dir(), "config.json")
USER_INIT_MARKER_FILE = os.path.join(_runtime_base_dir(), ".autosorter_user_initialized")
PROVIDERS_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "config", "llm_providers.json")


def _resolve_providers_file() -> str:
    """优先读取运行目录的 providers 配置，找不到再回退源码目录。"""
    candidates = []
    runtime_base = _runtime_base_dir()
    candidates.append(os.path.join(runtime_base, "config", "llm_providers.json"))
    candidates.append(PROVIDERS_FILE)

    # 去重并返回首个存在文件
    seen = set()
    for p in candidates:
        ap = os.path.abspath(p)
        if ap in seen:
            continue
        seen.add(ap)
        if os.path.exists(ap):
            return ap
    return PROVIDERS_FILE


def _load_runtime_config() -> dict:
    if not os.path.exists(RUNTIME_CONFIG_FILE):
        return {}
    try:
        with open(RUNTIME_CONFIG_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
            return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _save_runtime_config(data: dict):
    try:
        with open(RUNTIME_CONFIG_FILE, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
    except Exception as e:
        themed_warning(None, "保存失败", f"保存 config.json 失败: {e}")


def _mark_user_initialized():
    try:
        with open(USER_INIT_MARKER_FILE, "w", encoding="utf-8") as f:
            f.write("initialized")
    except Exception:
        pass


def _load_providers() -> list[dict]:
    try:
        providers_file = _resolve_providers_file()
        with open(providers_file, "r", encoding="utf-8") as f:
            data = json.load(f)
            providers = data.get("providers", [])
            return providers if isinstance(providers, list) else []
    except Exception:
        return []


def _default_providers() -> list[dict]:
    return [
        {"id": "openai", "name": "OpenAI", "base_url": "https://api.openai.com/v1", "default_model": "gpt-4o-mini"},
        {"id": "deepseek", "name": "DeepSeek", "base_url": "https://api.deepseek.com/v1", "default_model": "deepseek-chat"},
        {"id": "zhipu", "name": "智谱 AI", "base_url": "https://open.bigmodel.cn/api/paas/v4", "default_model": "glm-4-flash"},
        {"id": "qwen", "name": "通义千问", "base_url": "https://dashscope.aliyuncs.com/compatible-mode/v1", "default_model": "qwen-plus"},
    ]


def _settings_stylesheet(theme: dict) -> str:
    is_dark = theme.get("text_color", "").upper().startswith("#EA")
    card_bg = "#1B2432" if is_dark else "#F7FAFE"
    list_bg = "#0F1824" if is_dark else "#FFFFFF"
    selected_text = "#EAF2FF" if is_dark else "#1D2A3A"

    return f"""
        QDialog {{
            background: transparent;
        }}
        QWidget {{
            background: transparent;
            color: {theme['text_color']};
            font-family: "Microsoft YaHei", "Segoe UI";
        }}
        #rootCard {{
            background-color: {card_bg};
            border: 1px solid {theme['border_color']};
            border-radius: 18px;
        }}
        #headerBar {{
            background-color: {theme['list_select']};
            border-top-left-radius: 18px;
            border-top-right-radius: 18px;
            border-bottom: 1px solid {theme['border_color']};
        }}
        #bottomBar {{
            border-top: 1px solid {theme['border_color']};
        }}
        QLabel {{ background: transparent; border: none; font-size: 13px; }}
        QLabel#settingsTitle {{
            font-size: {FONT_TITLE}px;
            font-weight: 900;
            color: {theme['text_color']};
        }}
        QLabel#settingsSection {{
            font-size: {FONT_SUBTITLE}px;
            font-weight: 900;
            color: {theme['accent']};
        }}
        QLabel#settingsBodyLabel {{
            color: {theme['text_color']};
            font-size: 13px;
        }}
        QLabel.section {{
            font-size: {FONT_SUBTITLE}px; font-weight: 900;
            color: {theme['accent']};
            padding-bottom: 4px;
        }}
        QListWidget {{
            background-color: {list_bg};
            border: 1px solid {theme['border_color']};
            border-radius: 8px;
            padding: 6px;
            font-size: 13px;
            color: {theme['text_color']};
        }}
        QListWidget::item {{
            padding: 8px;
            border-radius: 4px;
            color: {theme['text_color']};
        }}
        QListWidget::item:selected {{
            background-color: {theme['list_select']};
            color: {selected_text};
        }}
        QListWidget::item:hover {{
            background-color: {theme['list_hover']};
            color: {selected_text};
        }}
        QScrollBar:vertical {{
            background: transparent;
            width: 10px;
            margin: 2px;
        }}
        QScrollBar::handle:vertical {{
            background: {theme['border_color']};
            border-radius: 5px;
            min-height: 26px;
        }}
        QScrollBar::handle:vertical:hover {{
            background: {theme['list_select']};
        }}
        QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
            height: 0px;
            background: transparent;
            border: none;
        }}
        QScrollArea {{
            background: transparent;
            border: none;
        }}
        QLineEdit, QSpinBox, QComboBox {{
            background-color: {list_bg};
            border: 1px solid {theme['border_color']};
            border-radius: 6px;
            padding: 8px;
            padding-right: 34px;
            color: {theme['text_color']};
            font-size: {FONT_SUBTITLE}px;
        }}
        QSpinBox::up-button, QSpinBox::down-button {{
            width: 20px;
            border-left: 1px solid {theme['border_color']};
        }}
        QLineEdit:focus, QSpinBox:focus, QComboBox:focus {{
            border: 1px solid #89B4FA;
        }}
        QPushButton {{
            background-color: {theme['btn_bg']};
            color: {theme['btn_text']};
            border: none; padding: 10px 20px;
            border-radius: 7px;
            font-weight: 900; font-size: {FONT_SUBTITLE}px;
            min-height: {BUTTON_HEIGHT}px;
        }}
        QPushButton:hover {{ background-color: {theme['list_select']}; }}
        QPushButton#btnSmall {{
            background-color: {theme['btn_cancel_bg']};
            color: {theme['btn_cancel_txt']};
            border: 1px solid {theme['border_color']};
            padding: 6px 10px;
            font-weight: normal;
            font-size: 12px;
            min-height: 36px;
        }}
        QPushButton#btnSmall:hover {{ border: 1px solid {theme['text_color']}; }}
        QPushButton#btnDanger {{
            background-color: #F38BA8;
            color: #FFFFFF;
            padding: 6px 10px;
            font-size: 12px;
            min-height: 36px;
        }}
        QPushButton#btnDanger:hover {{ background-color: #E64553; }}
        QPushButton#windowBtn {{
            background-color: {theme['btn_bg']};
            color: {theme['btn_text']};
            border: 1px solid {theme['border_color']};
            border-radius: 8px;
            padding: 0px;
            min-width: 40px;
            max-width: 40px;
            min-height: 34px;
            max-height: 34px;
            font-size: 16px;
            font-weight: 900;
        }}
        QPushButton#windowBtnClose {{
            background-color: {theme['btn_bg']};
            color: {theme['btn_text']};
            border: 1px solid {theme['border_color']};
            border-radius: 8px;
            padding: 0px;
            min-width: 40px;
            max-width: 40px;
            min-height: 34px;
            max-height: 34px;
            font-size: 16px;
            font-weight: 900;
        }}
        QPushButton#windowBtn:hover {{
            background-color: {theme['btn_hover'] if 'btn_hover' in theme else theme['list_select']};
        }}
        QPushButton#windowBtnClose:hover {{
            background-color: #E64553;
            color: #FFFFFF;
            border: 1px solid #E64553;
        }}
        QPushButton#btnBottomSecondary, QPushButton#btnBottomPrimary {{
            min-width: 112px;
            max-width: 132px;
            min-height: 36px;
            max-height: 36px;
            border-radius: 10px;
        }}
        QPushButton#btnBottomSecondary {{
            background-color: {theme['btn_cancel_bg']};
            color: {theme['btn_cancel_txt']};
            border: 1px solid {theme['border_color']};
        }}
    """


class SettingsDialog(QDialog):
    sig_settings_changed = pyqtSignal()

    def __init__(self, app_config, parent=None):
        super().__init__(parent)
        self.app_config = app_config
        self.runtime_config = _load_runtime_config()
        self.providers = _load_providers() or _default_providers()
        self._embedded_mode = False
        self._dragging = False
        self._drag_offset = QPoint()
        self.init_ui()
        self._center()

    def set_embedded_mode(self, embedded: bool):
        self._embedded_mode = embedded
        if hasattr(self, "header_bar"):
            self.header_bar.setVisible(not embedded)
        if embedded:
            # 作为工作台内嵌页时允许随父容器收缩，避免底部按钮被裁切。
            self.setMinimumSize(0, 0)
            self.setMaximumSize(16777215, 16777215)
            self.resize(920, 640)
            if hasattr(self, "bottom_bar"):
                self.bottom_bar.setFixedHeight(64)
            if hasattr(self, "btn_cancel"):
                self.btn_cancel.setVisible(False)
            if hasattr(self, "btn_save"):
                self.btn_save.setMinimumSize(126, 38)
        else:
            self.setMaximumSize(16777215, 16777215)
            self.setMinimumSize(680, 620)
            if hasattr(self, "bottom_bar"):
                self.bottom_bar.setFixedHeight(74)
            if hasattr(self, "btn_cancel"):
                self.btn_cancel.setVisible(True)

    def refresh_theme(self):
        self.setStyleSheet(_settings_stylesheet(get_current_theme()))

    def init_ui(self):
        self.setWindowTitle("Autosorter 设置")
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        icon_path = get_app_icon_path()
        if icon_path:
            self.setWindowIcon(QIcon(icon_path))
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.Window
        )
        self.resize(760, 700)
        self.setMinimumSize(680, 620)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

        theme = get_current_theme()
        self.setStyleSheet(_settings_stylesheet(theme))

        outer = QVBoxLayout(self)
        outer.setContentsMargins(10, 10, 10, 10)
        outer.setSpacing(0)

        root_card = QFrame()
        root_card.setObjectName("rootCard")
        root_layout = QVBoxLayout(root_card)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        # 标题栏
        header = QWidget()
        self.header_bar = header
        header.setObjectName("headerBar")
        header.setFixedHeight(55)
        hl = QHBoxLayout(header)
        hl.setContentsMargins(12, 0, 10, 0)
        self.lbl_title = QLabel("  设置")
        self.lbl_title.setObjectName("settingsTitle")
        hl.addWidget(self.lbl_title)
        hl.addStretch()
        self.btn_min = QPushButton("−")
        self.btn_min.setObjectName("windowBtn")
        self.btn_min.setToolTip("最小化")
        self.btn_max = QPushButton("□")
        self.btn_max.setObjectName("windowBtn")
        self.btn_max.setToolTip("最大化/还原")
        self.btn_close = QPushButton("×")
        self.btn_close.setObjectName("windowBtnClose")
        self.btn_close.setToolTip("关闭")
        self.btn_min.setFixedSize(40, 34)
        self.btn_max.setFixedSize(40, 34)
        self.btn_close.setFixedSize(40, 34)
        self.btn_min.clicked.connect(self.showMinimized)
        self.btn_max.clicked.connect(self._toggle_max_restore)
        self.btn_close.clicked.connect(self.close)
        hl.addWidget(self.btn_min)
        hl.addWidget(self.btn_max)
        hl.addWidget(self.btn_close)
        root_layout.addWidget(header)

        content = QWidget()
        layout = QVBoxLayout(content)
        layout.setContentsMargins(28, 22, 28, 10)
        layout.setSpacing(16)

        # ---- 监控目录 ----
        self.lbl_watch_dirs = QLabel("监控目录")
        self.lbl_watch_dirs.setObjectName("settingsSection")
        layout.addWidget(self.lbl_watch_dirs)

        self.list_dirs = QListWidget()
        self.list_dirs.setMinimumHeight(180)
        self.list_dirs.setAlternatingRowColors(False)
        self.list_dirs.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.list_dirs.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOn)
        self.list_dirs.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.list_dirs.verticalScrollBar().setSingleStep(12)
        for d in cfg.get_watch_dirs(self.app_config):
            self.list_dirs.addItem(QListWidgetItem(d))
        layout.addWidget(self.list_dirs)

        dir_btns = QHBoxLayout()
        dir_btns.setContentsMargins(0, 2, 0, 8)
        dir_btns.setSpacing(10)
        btn_add_dir = QPushButton("添加目录")
        btn_add_dir.setObjectName("btnSmall")
        btn_add_dir.setFixedSize(124, 40)
        btn_add_dir.clicked.connect(self.add_dir)
        btn_rm_dir = QPushButton("删除所选")
        btn_rm_dir.setObjectName("btnDanger")
        btn_rm_dir.setFixedSize(124, 40)
        btn_rm_dir.clicked.connect(self.remove_dir)
        dir_btns.addWidget(btn_add_dir)
        dir_btns.addWidget(btn_rm_dir)
        dir_btns.addStretch(1)
        layout.addLayout(dir_btns)

        # ---- 排除规则 ----
        self.lbl_exclude = QLabel("排除规则（逗号分隔，如：.git, node_modules）")
        self.lbl_exclude.setObjectName("settingsSection")
        layout.addWidget(self.lbl_exclude)
        self.edit_exclude = QLineEdit(",".join(cfg.get_exclude_patterns(self.app_config)))
        layout.addWidget(self.edit_exclude)

        # ---- 缓冲时间 ----
        row = QHBoxLayout()
        self.lbl_buffer_ms = QLabel("文件缓冲时间（毫秒）：")
        self.lbl_buffer_ms.setObjectName("settingsBodyLabel")
        self.spin_buf = QSpinBox()
        self.spin_buf.setRange(500, 30000)
        self.spin_buf.setSingleStep(500)
        self.spin_buf.setValue(cfg.get_buffer_ms(self.app_config))
        self.spin_buf.setFixedWidth(126)
        row.addWidget(self.lbl_buffer_ms)
        row.addWidget(self.spin_buf)
        row.addStretch()
        layout.addLayout(row)

        row_auto_close = QHBoxLayout()
        self.lbl_toast_auto_close = QLabel("实时弹窗自动关闭（秒）：")
        self.lbl_toast_auto_close.setObjectName("settingsBodyLabel")
        self.spin_toast_auto_close = QSpinBox()
        self.spin_toast_auto_close.setRange(1, 60)
        self.spin_toast_auto_close.setSingleStep(1)
        self.spin_toast_auto_close.setValue(cfg.get_toast_auto_close_seconds(self.app_config))
        self.spin_toast_auto_close.setFixedWidth(126)
        row_auto_close.addWidget(self.lbl_toast_auto_close)
        row_auto_close.addWidget(self.spin_toast_auto_close)
        row_auto_close.addStretch()
        layout.addLayout(row_auto_close)

        # ---- LLM Provider & API Key ----
        self.lbl_llm = QLabel("LLM 配置")
        self.lbl_llm.setObjectName("settingsSection")
        layout.addWidget(self.lbl_llm)

        row3 = QHBoxLayout()
        self.lbl_provider = QLabel("提供商：")
        self.lbl_provider.setObjectName("settingsBodyLabel")
        row3.addWidget(self.lbl_provider)
        self.combo_provider = QComboBox()
        if self.providers:
            for p in self.providers:
                self.combo_provider.addItem(f"{p.get('name', 'Unknown')} ({p.get('id', '')})", p)
        self.combo_provider.setEditable(False)
        self.combo_provider.setMaxVisibleItems(12)
        row3.addWidget(self.combo_provider)
        row3.addStretch()
        layout.addLayout(row3)

        self.edit_api_key = QLineEdit()
        self.edit_api_key.setPlaceholderText("API Key")
        layout.addWidget(self.edit_api_key)

        llm_cfg = self.runtime_config.get("llm", {}) if isinstance(self.runtime_config.get("llm", {}), dict) else {}
        provider_id = llm_cfg.get("provider", "openai")
        api_key = llm_cfg.get("api_key", "")
        self.edit_api_key.setText(api_key)
        for i in range(self.combo_provider.count()):
            p = self.combo_provider.itemData(i)
            if isinstance(p, dict) and p.get("id") == provider_id:
                self.combo_provider.setCurrentIndex(i)
                break

        layout.addStretch()

        self.content_scroll = QScrollArea()
        self.content_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.content_scroll.setWidgetResizable(True)
        self.content_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.content_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.content_scroll.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.content_scroll.setMinimumHeight(0)
        self.content_scroll.setWidget(content)
        root_layout.addWidget(self.content_scroll, stretch=1)

        # ---- 底部按钮 ----
        self.bottom_bar = QWidget()
        self.bottom_bar.setObjectName("bottomBar")
        self.bottom_bar.setFixedHeight(74)
        bl = QHBoxLayout(self.bottom_bar)
        bl.setContentsMargins(24, 10, 24, 10)
        bl.addStretch()
        self.btn_cancel = QPushButton("取消")
        self.btn_cancel.setObjectName("btnBottomSecondary")
        self.btn_cancel.setMinimumSize(112, 36)
        self.btn_cancel.setMaximumHeight(36)
        self.btn_cancel.clicked.connect(self.reject)
        self.btn_save = QPushButton("保存设置")
        self.btn_save.setObjectName("btnBottomPrimary")
        self.btn_save.setMinimumSize(112, 36)
        self.btn_save.setMaximumHeight(36)
        self.btn_save.clicked.connect(self.save)
        bl.addWidget(self.btn_cancel)
        bl.addWidget(self.btn_save)
        root_layout.addWidget(self.bottom_bar)
        outer.addWidget(root_card)

    def add_dir(self):
        path = QFileDialog.getExistingDirectory(self, "选择要监控的目录", os.path.expanduser("~"))
        if path:
            for i in range(self.list_dirs.count()):
                if self.list_dirs.item(i).text() == path:
                    item = self.list_dirs.item(i)
                    self.list_dirs.setCurrentItem(item)
                    self.list_dirs.scrollToItem(item)
                    return  # 已存在，不重复添加
            item = QListWidgetItem(path)
            self.list_dirs.addItem(item)
            self.list_dirs.setCurrentItem(item)
            self.list_dirs.scrollToItem(item)

    def remove_dir(self):
        for item in self.list_dirs.selectedItems():
            self.list_dirs.takeItem(self.list_dirs.row(item))

    def save(self):
        raw_dirs = [self.list_dirs.item(i).text() for i in range(self.list_dirs.count())]
        dirs: list[str] = []
        seen = set()
        for d in raw_dirs:
            norm = os.path.abspath((d or "").strip())
            if not norm:
                continue
            key = os.path.normcase(norm)
            if key in seen:
                continue
            seen.add(key)
            dirs.append(norm)

        if not dirs:
            themed_warning(self, "保存失败", "请至少保留一个监控目录")
            return

        for d in dirs:
            try:
                os.makedirs(d, exist_ok=True)
            except Exception as e:
                themed_warning(self, "保存失败", f"目录不可用或无法创建:\n{d}\n\n错误: {e}")
                return

        cfg.set_watch_dirs(self.app_config, dirs)

        patterns = []
        seen_pattern = set()
        for p in self.edit_exclude.text().split(","):
            x = p.strip()
            if not x:
                continue
            k = x.lower()
            if k in seen_pattern:
                continue
            seen_pattern.add(k)
            patterns.append(x)
        cfg.set_exclude_patterns(self.app_config, patterns)

        cfg.set_buffer_ms(self.app_config, self.spin_buf.value())
        cfg.set_toast_auto_close_seconds(self.app_config, self.spin_toast_auto_close.value())

        # 同步写入 config.json（用于 LLM 初始化）
        runtime = self.runtime_config if isinstance(self.runtime_config, dict) else {}
        runtime["watch_dirs"] = dirs
        provider = self.combo_provider.currentData() or {}
        runtime["llm"] = {
            "provider": provider.get("id", "openai"),
            "api_key": self.edit_api_key.text().strip() or "YOUR_API_KEY",
            "base_url": provider.get("base_url", "https://api.openai.com/v1"),
            "model": provider.get("default_model", "gpt-4o-mini"),
        }
        runtime["onboarding_done"] = True
        runtime["initialized_by_user"] = True
        _save_runtime_config(runtime)
        self.runtime_config = runtime
        _mark_user_initialized()

        cfg.save_config(self.app_config)
        self.sig_settings_changed.emit()
        if self._embedded_mode:
            # 嵌入式设置页不关闭对话框，避免标签页出现空白。
            return
        self.accept()

    def _center(self):
        geo = QGuiApplication.primaryScreen().availableGeometry()
        self.move((geo.width() - self.width()) // 2, (geo.height() - self.height()) // 2)

    def _toggle_max_restore(self):
        if self.isMaximized():
            self.showNormal()
        else:
            self.showMaximized()

    def mousePressEvent(self, event):
        if self._embedded_mode:
            super().mousePressEvent(event)
            return
        if event.button() == Qt.MouseButton.LeftButton:
            pos = event.position().toPoint()
            if pos.y() <= 55:
                self._dragging = True
                self._drag_offset = pos
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._embedded_mode:
            super().mouseMoveEvent(event)
            return
        if self._dragging and event.buttons() & Qt.MouseButton.LeftButton and not self.isMaximized():
            global_pos = event.globalPosition().toPoint()
            self.move(global_pos - self._drag_offset)
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        self._dragging = False
        super().mouseReleaseEvent(event)
