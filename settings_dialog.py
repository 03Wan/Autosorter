import os
import sys
import json
import copy
from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QWidget, QListWidget, QListWidgetItem, QLineEdit, QFrame,
    QSpinBox, QComboBox, QFileDialog, QAbstractItemView,
    QScrollArea, QSizePolicy, QStyle,
    QCheckBox,
)
from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QGuiApplication, QIcon
from PyQt6.QtCore import QPoint

import config as cfg
from credential_store import CONFIG_MARKER, is_real_secret, load_api_key, store_api_key
from ui import get_current_theme, get_app_icon_path, FONT_TITLE, FONT_SUBTITLE, BUTTON_HEIGHT, themed_warning


def _runtime_base_dir() -> str:
    if getattr(sys, "frozen", False):
        # 仅用于定位打包资源；用户配置由 config.py 放入用户数据目录。
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.abspath(__file__))


RUNTIME_CONFIG_FILE = cfg.get_user_data_file("config.json")
USER_INIT_MARKER_FILE = cfg.get_user_data_file(".autosorter_user_initialized")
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


def _save_runtime_config(data: dict) -> bool:
    try:
        cfg.atomic_write_text(RUNTIME_CONFIG_FILE, json.dumps(data, ensure_ascii=False, indent=2))
        return True
    except Exception as e:
        themed_warning(None, "保存失败", f"保存 config.json 失败: {e}")
        return False


def _mark_user_initialized():
    try:
        cfg.atomic_write_text(USER_INIT_MARKER_FILE, "initialized")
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
            border-radius: 10px;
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
        QLabel#embeddedPageTitle {{ font-size: 29px; font-weight: 700; color: {theme['text_color']}; }}
        QLabel#embeddedPageSubtitle {{ font-size: 15px; color: {theme['muted_text']}; }}
        QFrame#settingsCard {{
            background: {list_bg};
            border: 1px solid {theme['border_color']};
            border-radius: 12px;
        }}
        QFrame#settingsOverviewCard {{ background: {'#17324D' if is_dark else '#E8F2FF'}; border: 1px solid transparent; border-radius: 10px; min-width: 180px; }}
        QFrame#settingsOverviewCard[tone="mint"] {{ background: {'#17392E' if is_dark else '#E8F8F0'}; }}
        QFrame#settingsOverviewCard[tone="lavender"] {{ background: {'#2C2847' if is_dark else '#F2EDFF'}; }}
        QLabel#overviewValue {{ color: {theme['accent']}; font-size: 18px; font-weight: 800; }}
        QLabel#overviewCaption {{ color: {theme['muted_text']}; font-size: 11px; }}
        QLabel#settingsCardIcon {{ background: {theme['list_select']}; border: 1px solid {theme['border_color']}; border-radius: 9px; }}
        QLabel#cardTitle {{ font-size: 17px; font-weight: 700; color: {theme['text_color']}; }}
        QLabel#cardHint {{ font-size: 12px; color: {theme['muted_text']}; }}
        QLabel#settingsSection {{
            font-size: {FONT_SUBTITLE}px;
            font-weight: 900;
            color: {theme['text_color']};
        }}
        QLabel#settingsBodyLabel {{
            color: {theme['text_color']};
            font-size: 13px;
            font-weight: 600;
        }}
        QLabel#rowHint {{ color: {theme['muted_text']}; font-size: 11px; }}
        QFrame#settingRow {{ background: {card_bg}; border: 1px solid {theme['border_color']}; border-radius: 9px; }}
        QFrame#privacyCard {{ background: {'#25243E' if is_dark else '#F3EEFF'}; border: 1px solid {'#4A4670' if is_dark else '#E3D8FF'}; border-radius: 9px; }}
        QLabel#privacyTitle {{ color: {'#C4B5FD' if is_dark else '#6845D6'}; font-size: 12px; font-weight: 750; }}
        QLabel#privacyHint {{ color: {theme['muted_text']}; font-size: 11px; }}
        QLabel#saveHint {{ color: {theme['muted_text']}; font-size: 12px; }}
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
            padding: 11px 9px;
            margin: 2px 0;
            border-radius: 7px;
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
        QComboBox::drop-down {{
            subcontrol-origin: padding;
            subcontrol-position: top right;
            width: 34px;
            background: {card_bg};
            border: none;
            border-left: 1px solid {theme['border_color']};
            border-top-right-radius: 6px;
            border-bottom-right-radius: 6px;
        }}
        QComboBox::drop-down:hover {{ background: {theme['list_select']}; }}
        QComboBox::down-arrow {{ width: 10px; height: 10px; }}
        QComboBox QAbstractItemView {{
            background-color: {list_bg};
            color: {theme['text_color']};
            border: 1px solid {theme['border_color']};
            border-radius: 8px;
            outline: none;
            padding: 6px;
            selection-background-color: {theme['list_select']};
            selection-color: {selected_text};
            show-decoration-selected: 1;
        }}
        QComboBox QAbstractItemView::item {{ min-height: 30px; padding: 7px 10px; border-radius: 5px; }}
        QComboBox QAbstractItemView::item:hover {{ background-color: {theme['list_hover']}; }}
        QComboBox QAbstractItemView::item:selected {{ background-color: {theme['list_select']}; color: {selected_text}; }}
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
            background-color: transparent;
            color: #D83B45;
            border: 1px solid rgba(216, 59, 69, 0.45);
            padding: 6px 10px;
            font-size: 12px;
            min-height: 36px;
        }}
        QPushButton#btnDanger:hover {{ background-color: rgba(216, 59, 69, 0.10); border-color: #D83B45; }}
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
        QPushButton#btnBottomPrimary {{
            background-color: {theme['accent']};
            color: #FFFFFF;
            border: 1px solid {theme['accent']};
            font-weight: 700;
        }}
        QPushButton#btnBottomPrimary:hover {{ background-color: {theme['accent_2']}; }}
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
        if hasattr(self, "content_heading"):
            self.content_heading.setVisible(embedded)
        if hasattr(self, "outer_layout"):
            margins = (20, 30, 20, 20) if embedded else (10, 10, 10, 10)
            self.outer_layout.setContentsMargins(*margins)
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

    def _overview_card(self, value: str, caption: str, tone: str) -> QFrame:
        card = QFrame()
        card.setObjectName("settingsOverviewCard")
        card.setProperty("tone", tone)
        box = QVBoxLayout(card)
        box.setContentsMargins(16, 11, 16, 11)
        box.setSpacing(1)
        value_label = QLabel(value)
        value_label.setObjectName("overviewValue")
        caption_label = QLabel(caption)
        caption_label.setObjectName("overviewCaption")
        box.addWidget(value_label)
        box.addWidget(caption_label)
        return card

    def _card_heading(self, title: str, hint: str, icon: QStyle.StandardPixmap) -> QWidget:
        header = QWidget()
        row = QHBoxLayout(header)
        row.setContentsMargins(0, 0, 0, 2)
        row.setSpacing(10)
        icon_label = QLabel()
        icon_label.setObjectName("settingsCardIcon")
        icon_label.setPixmap(self.style().standardIcon(icon).pixmap(22, 22))
        icon_label.setFixedSize(38, 38)
        icon_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        text = QVBoxLayout()
        text.setSpacing(2)
        title_label = QLabel(title)
        title_label.setObjectName("cardTitle")
        hint_label = QLabel(hint)
        hint_label.setObjectName("cardHint")
        hint_label.setWordWrap(True)
        text.addWidget(title_label)
        text.addWidget(hint_label)
        row.addWidget(icon_label)
        row.addLayout(text, 1)
        return header

    def _setting_row(self, title: str, hint: str, control: QWidget) -> QFrame:
        frame = QFrame()
        frame.setObjectName("settingRow")
        row = QHBoxLayout(frame)
        row.setContentsMargins(12, 10, 12, 10)
        text = QVBoxLayout()
        text.setSpacing(1)
        title_label = QLabel(title)
        title_label.setObjectName("settingsBodyLabel")
        hint_label = QLabel(hint)
        hint_label.setObjectName("rowHint")
        text.addWidget(title_label)
        text.addWidget(hint_label)
        row.addLayout(text, 1)
        row.addWidget(control)
        return frame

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
        self.outer_layout = outer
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

        self.content_heading = QWidget()
        heading_layout = QVBoxLayout(self.content_heading)
        heading_layout.setContentsMargins(0, 0, 0, 8)
        heading_layout.setSpacing(4)
        heading_title = QLabel("设置")
        heading_title.setObjectName("embeddedPageTitle")
        heading_subtitle = QLabel("管理监控目录、整理偏好与智能分类服务")
        heading_subtitle.setObjectName("embeddedPageSubtitle")
        heading_layout.addWidget(heading_title)
        heading_layout.addWidget(heading_subtitle)
        self.content_heading.hide()
        layout.addWidget(self.content_heading)

        overview = QHBoxLayout()
        overview.setSpacing(10)
        watch_count = len(cfg.get_watch_dirs(self.app_config))
        watch_card = self._overview_card(str(watch_count), "正在监控的文件夹", "blue")
        self.watch_count_value = watch_card.findChild(QLabel, "overviewValue")
        overview.addWidget(watch_card)
        overview.addWidget(self._overview_card("运行中", "后台监听状态", "mint"))
        overview.addWidget(self._overview_card("本机", "设置与密钥保存位置", "lavender"))
        layout.addLayout(overview)

        columns = QHBoxLayout()
        columns.setSpacing(16)
        left_column = QVBoxLayout()
        left_column.setSpacing(16)
        right_column = QVBoxLayout()
        right_column.setSpacing(16)

        monitor_card = QFrame()
        monitor_card.setObjectName("settingsCard")
        monitor_layout = QVBoxLayout(monitor_card)
        monitor_layout.setContentsMargins(18, 18, 18, 18)
        monitor_layout.setSpacing(10)
        self.lbl_watch_dirs = QLabel("监控目录")
        monitor_layout.addWidget(self._card_heading(
            "监控目录", "新文件会从这些位置进入待整理队列", QStyle.StandardPixmap.SP_DirOpenIcon
        ))
        self.list_dirs = QListWidget()
        self.list_dirs.setObjectName("directoryList")
        self.list_dirs.setMinimumHeight(220)
        self.list_dirs.setAlternatingRowColors(False)
        self.list_dirs.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.list_dirs.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.list_dirs.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.list_dirs.verticalScrollBar().setSingleStep(12)
        for d in cfg.get_watch_dirs(self.app_config):
            item = QListWidgetItem(d)
            item.setIcon(self.style().standardIcon(QStyle.StandardPixmap.SP_DirIcon))
            item.setToolTip(d)
            self.list_dirs.addItem(item)
        monitor_layout.addWidget(self.list_dirs)
        dir_btns = QHBoxLayout()
        dir_btns.setSpacing(10)
        btn_add_dir = QPushButton("添加目录")
        btn_add_dir.setObjectName("btnSmall")
        btn_add_dir.setFixedHeight(40)
        btn_add_dir.clicked.connect(self.add_dir)
        btn_rm_dir = QPushButton("移除所选")
        btn_rm_dir.setObjectName("btnDanger")
        btn_rm_dir.setFixedHeight(40)
        btn_rm_dir.clicked.connect(self.remove_dir)
        dir_btns.addWidget(btn_add_dir)
        dir_btns.addWidget(btn_rm_dir)
        dir_btns.addStretch(1)
        monitor_layout.addLayout(dir_btns)
        left_column.addWidget(monitor_card, 1)

        exclusion_card = QFrame()
        exclusion_card.setObjectName("settingsCard")
        exclusion_layout = QVBoxLayout(exclusion_card)
        exclusion_layout.setContentsMargins(18, 16, 18, 16)
        exclusion_layout.setSpacing(8)
        self.lbl_exclude = QLabel("排除内容")
        self.edit_exclude = QLineEdit(",".join(cfg.get_exclude_patterns(self.app_config)))
        self.edit_exclude.setPlaceholderText("例如：.git, node_modules, 临时")
        exclusion_layout.addWidget(self._card_heading(
            "排除内容", "匹配这些名称的文件夹不会被扫描", QStyle.StandardPixmap.SP_MessageBoxWarning
        ))
        exclusion_layout.addWidget(self.edit_exclude)
        extension_label = QLabel("文件类型白名单")
        extension_label.setObjectName("settingsBodyLabel")
        self.edit_extensions = QLineEdit(",".join(sorted(cfg.get_allowed_extensions(self.app_config))))
        self.edit_extensions.setPlaceholderText("例如：.pdf,.docx,.xlsx,.jpg")
        exclusion_layout.addWidget(extension_label)
        exclusion_layout.addWidget(self.edit_extensions)
        left_column.addWidget(exclusion_card)

        behavior_card = QFrame()
        behavior_card.setObjectName("settingsCard")
        behavior_layout = QVBoxLayout(behavior_card)
        behavior_layout.setContentsMargins(18, 18, 18, 18)
        behavior_layout.setSpacing(12)
        behavior_layout.addWidget(self._card_heading(
            "整理行为", "决定新文件何时出现，以及提示保留多久", QStyle.StandardPixmap.SP_BrowserReload
        ))
        self.lbl_buffer_ms = QLabel("文件到达后等待")
        self.lbl_buffer_ms.setObjectName("settingsBodyLabel")
        self.spin_buf = QSpinBox()
        self.spin_buf.setRange(500, 30000)
        self.spin_buf.setSingleStep(500)
        self.spin_buf.setValue(cfg.get_buffer_ms(self.app_config))
        self.spin_buf.setSuffix(" 毫秒")
        behavior_layout.addWidget(self._setting_row(
            "文件到达后等待", "等待文件写入完成，避免整理未完成的下载", self.spin_buf
        ))
        self.lbl_toast_auto_close = QLabel("文件提示停留")
        self.lbl_toast_auto_close.setObjectName("settingsBodyLabel")
        self.spin_toast_auto_close = QSpinBox()
        self.spin_toast_auto_close.setRange(1, 60)
        self.spin_toast_auto_close.setValue(cfg.get_toast_auto_close_seconds(self.app_config))
        self.spin_toast_auto_close.setSuffix(" 秒")
        behavior_layout.addWidget(self._setting_row(
            "文件提示停留", "提示会在这段时间后自动收起", self.spin_toast_auto_close
        ))
        governance_cfg = self.runtime_config.get("governance", {})
        if not isinstance(governance_cfg, dict):
            governance_cfg = {}
        self.spin_large_file = QSpinBox()
        self.spin_large_file.setRange(100, 102400)
        self.spin_large_file.setValue(max(100, int(governance_cfg.get("large_file_bytes", 1024**3)) // (1024**2)))
        self.spin_large_file.setSuffix(" MB")
        behavior_layout.addWidget(self._setting_row(
            "大文件阈值", "智能治理将不小于此值的文件列为待审阅", self.spin_large_file
        ))
        self.spin_stale_days = QSpinBox()
        self.spin_stale_days.setRange(7, 3650)
        self.spin_stale_days.setValue(int(governance_cfg.get("stale_days", 180)))
        self.spin_stale_days.setSuffix(" 天")
        behavior_layout.addWidget(self._setting_row(
            "长期未使用阈值", "按最后修改时间生成旧文件建议", self.spin_stale_days
        ))
        right_column.addWidget(behavior_card)

        intelligence_card = QFrame()
        intelligence_card.setObjectName("settingsCard")
        intelligence_layout = QVBoxLayout(intelligence_card)
        intelligence_layout.setContentsMargins(18, 18, 18, 18)
        intelligence_layout.setSpacing(10)
        self.lbl_llm = QLabel("智能分类服务")
        intelligence_layout.addWidget(self._card_heading(
            "智能分类服务", "可选，用于理解文件名并提高目标建议准确度", QStyle.StandardPixmap.SP_ComputerIcon
        ))
        self.lbl_provider = QLabel("服务提供商")
        self.lbl_provider.setObjectName("settingsBodyLabel")
        intelligence_layout.addWidget(self.lbl_provider)
        self.combo_provider = QComboBox()
        if self.providers:
            for p in self.providers:
                self.combo_provider.addItem(f"{p.get('name', 'Unknown')} ({p.get('id', '')})", p)
        self.combo_provider.setEditable(False)
        self.combo_provider.setMaxVisibleItems(12)
        intelligence_layout.addWidget(self.combo_provider)
        api_label = QLabel("API Key")
        api_label.setObjectName("settingsBodyLabel")
        intelligence_layout.addWidget(api_label)
        self.edit_api_key = QLineEdit()
        self.edit_api_key.setPlaceholderText("仅保存在本机")
        self.edit_api_key.setEchoMode(QLineEdit.EchoMode.Password)
        intelligence_layout.addWidget(self.edit_api_key)
        content_cfg = self.runtime_config.get("content", {})
        if not isinstance(content_cfg, dict):
            content_cfg = {}
        self.check_ocr = QCheckBox("启用本地离线 OCR（中文、英文与数字）")
        self.check_ocr.setChecked(bool(content_cfg.get("ocr_enabled", True)))
        intelligence_layout.addWidget(self.check_ocr)
        self.check_cloud_content = QCheckBox("允许云端增强内容分类")
        self.check_cloud_content.setChecked(bool(content_cfg.get("cloud_enabled", False)))
        intelligence_layout.addWidget(self.check_cloud_content)
        privacy = QFrame()
        privacy.setObjectName("privacyCard")
        privacy_layout = QVBoxLayout(privacy)
        privacy_layout.setContentsMargins(12, 10, 12, 10)
        privacy_title = QLabel("密钥由系统凭据库保护")
        privacy_title.setObjectName("privacyTitle")
        security_hint = QLabel(
            "启用后，API Key 和待分类文件名会通过 HTTPS 发送给所选服务商；"
            "密钥不会写入配置文件或整理历史。"
        )
        security_hint.setObjectName("privacyHint")
        security_hint.setWordWrap(True)
        privacy_layout.addWidget(privacy_title)
        privacy_layout.addWidget(security_hint)
        intelligence_layout.addWidget(privacy)
        right_column.addWidget(intelligence_card)
        right_column.addStretch(1)

        columns.addLayout(left_column, 1)
        columns.addLayout(right_column, 1)
        layout.addLayout(columns, 1)

        llm_cfg = self.runtime_config.get("llm", {}) if isinstance(self.runtime_config.get("llm", {}), dict) else {}
        provider_id = llm_cfg.get("provider", "openai")
        api_key = load_api_key()
        legacy_key = str(llm_cfg.get("api_key", "") or "").strip()
        if not api_key and is_real_secret(legacy_key) and store_api_key(legacy_key):
            api_key = legacy_key
        self.edit_api_key.setText(api_key)
        for i in range(self.combo_provider.count()):
            p = self.combo_provider.itemData(i)
            if isinstance(p, dict) and p.get("id") == provider_id:
                self.combo_provider.setCurrentIndex(i)
                break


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
        self.save_hint = QLabel("设置会保存在本机，保存后立即生效")
        self.save_hint.setObjectName("saveHint")
        bl.addWidget(self.save_hint)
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
            item.setIcon(self.style().standardIcon(QStyle.StandardPixmap.SP_DirIcon))
            item.setToolTip(path)
            self.list_dirs.addItem(item)
            self.list_dirs.setCurrentItem(item)
            self.list_dirs.scrollToItem(item)
            self._refresh_watch_count()

    def remove_dir(self):
        for item in self.list_dirs.selectedItems():
            self.list_dirs.takeItem(self.list_dirs.row(item))
        self._refresh_watch_count()

    def _refresh_watch_count(self):
        if getattr(self, "watch_count_value", None) is not None:
            self.watch_count_value.setText(str(self.list_dirs.count()))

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

        candidate_config = copy.deepcopy(self.app_config)
        previous_runtime = copy.deepcopy(self.runtime_config if isinstance(self.runtime_config, dict) else {})
        previous_api_key = load_api_key()
        cfg.set_watch_dirs(candidate_config, dirs)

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
        cfg.set_exclude_patterns(candidate_config, patterns)

        cfg.set_buffer_ms(candidate_config, self.spin_buf.value())
        cfg.set_toast_auto_close_seconds(candidate_config, self.spin_toast_auto_close.value())
        cfg.set_allowed_extensions(candidate_config, self.edit_extensions.text().split(","))

        # 同步写入 config.json（用于 LLM 初始化）
        runtime = copy.deepcopy(previous_runtime)
        runtime["watch_dirs"] = dirs
        provider = self.combo_provider.currentData() or {}
        api_key = self.edit_api_key.text().strip()
        if not store_api_key(api_key):
            themed_warning(self, "保存失败", "API Key 无法写入系统凭据库，设置未保存。")
            return
        runtime["llm"] = {
            "provider": provider.get("id", "openai"),
            "api_key": CONFIG_MARKER if api_key else "",
            "base_url": provider.get("base_url", "https://api.openai.com/v1"),
            "model": provider.get("default_model", "gpt-4o-mini"),
        }
        runtime["content"] = {
            "ocr_enabled": self.check_ocr.isChecked(),
            "cloud_enabled": self.check_cloud_content.isChecked(),
            "cloud_max_chars": 12000,
            "persist_raw_text": False,
        }
        governance = runtime.get("governance", {}) if isinstance(runtime.get("governance"), dict) else {}
        governance.update({
            "large_file_bytes": self.spin_large_file.value() * 1024 * 1024,
            "stale_days": self.spin_stale_days.value(),
            "roots": governance.get("roots", []),
        })
        runtime["governance"] = governance
        runtime["onboarding_done"] = True
        runtime["initialized_by_user"] = True
        if not _save_runtime_config(runtime):
            store_api_key(previous_api_key)
            return

        if not cfg.save_config(candidate_config):
            _save_runtime_config(previous_runtime)
            store_api_key(previous_api_key)
            themed_warning(self, "保存失败", "基础设置无法写入用户数据目录，请检查磁盘空间和目录权限。")
            return
        self.app_config.clear()
        for section in candidate_config.sections():
            if not self.app_config.has_section(section):
                self.app_config.add_section(section)
            for key, value in candidate_config.items(section):
                self.app_config.set(section, key, value)
        self.runtime_config = runtime
        _mark_user_initialized()
        self.sig_settings_changed.emit()
        if hasattr(self, "save_hint"):
            self.save_hint.setText("已保存 · 新设置已经生效")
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
