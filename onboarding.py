import os
import sys
import json
from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QWidget, QCheckBox, QStackedWidget, QFrame, QLineEdit,
    QComboBox, QFileDialog, QListWidget, QListWidgetItem, QMessageBox,
    QScrollArea,
)
from PyQt6.QtCore import Qt, pyqtSignal, QPoint
from PyQt6.QtGui import QGuiApplication, QIcon, QPixmap

from ui import get_current_theme, get_app_icon_path, get_asset_path, FONT_TITLE, BUTTON_HEIGHT
from credential_store import CONFIG_MARKER, store_api_key


def _runtime_base_dir() -> str:
    if getattr(sys, "frozen", False):
        # 仅用于定位打包资源；用户配置保存在系统用户数据目录。
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.abspath(__file__))


PROVIDERS_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "config", "llm_providers.json")


def load_llm_providers() -> list[dict]:
    try:
        if not os.path.exists(PROVIDERS_FILE):
            return []
        with open(PROVIDERS_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
            providers = data.get("providers", [])
            return providers if isinstance(providers, list) else []
    except Exception:
        return []


def default_llm_providers() -> list[dict]:
    return [
        {"id": "openai", "name": "OpenAI", "base_url": "https://api.openai.com/v1", "default_model": "gpt-4o-mini"},
        {"id": "deepseek", "name": "DeepSeek", "base_url": "https://api.deepseek.com/v1", "default_model": "deepseek-chat"},
        {"id": "zhipu", "name": "智谱 AI", "base_url": "https://open.bigmodel.cn/api/paas/v4", "default_model": "glm-4-flash"},
        {"id": "qwen", "name": "通义千问", "base_url": "https://dashscope.aliyuncs.com/compatible-mode/v1", "default_model": "qwen-plus"},
    ]


class QuickOnboardingDialog(QDialog):
    """首启简版引导：玻璃拟态 + API Key + Provider + 监听目录。"""

    def __init__(self, default_watch_dir: str, parent=None):
        super().__init__(parent)
        self.default_watch_dir = default_watch_dir
        self.providers = load_llm_providers() or default_llm_providers()
        self.result_payload = None
        self._build_ui()
        self._center()

    def _build_ui(self):
        self.setWindowTitle("Autosorter 首次配置")
        self.setWindowFlags(
            Qt.WindowType.Window
            | Qt.WindowType.WindowMinMaxButtonsHint
            | Qt.WindowType.WindowCloseButtonHint
        )
        self.resize(760, 560)

        theme = get_current_theme()
        self.setStyleSheet(
            f"""
            QDialog {{
                background: transparent;
            }}
            QWidget {{
                background-color: transparent;
                color: {theme['text_color']};
                font-family: "Microsoft YaHei", "Segoe UI";
            }}
            #card {{
                background-color: {theme['panel_bg'] if 'panel_bg' in theme else theme['bg_color']};
                border: 1px solid {theme['border_color']};
                border-radius: 18px;
            }}
            QLabel {{ background: transparent; border: none; }}
            QLineEdit, QComboBox {{
                background-color: {theme['list_bg']};
                border: 1px solid {theme['border_color']};
                border-radius: 10px;
                padding: 10px 40px 10px 12px;
                color: {theme['text_color']};
                font-size: 13px;
            }}
            QComboBox::drop-down {{
                subcontrol-origin: padding; subcontrol-position: top right; width: 34px;
                background: {theme['panel_bg'] if 'panel_bg' in theme else theme['bg_color']};
                border: none; border-left: 1px solid {theme['border_color']};
                border-top-right-radius: 9px; border-bottom-right-radius: 9px;
            }}
            QComboBox::drop-down:hover {{ background: {theme['list_select']}; }}
            QComboBox::down-arrow {{ width: 10px; height: 10px; }}
            QComboBox QAbstractItemView {{
                background-color: {theme['list_bg']}; color: {theme['text_color']};
                border: 1px solid {theme['border_color']}; border-radius: 8px;
                outline: none; padding: 6px; show-decoration-selected: 1;
                selection-background-color: {theme['list_select']}; selection-color: {theme['text_color']};
            }}
            QComboBox QAbstractItemView::item {{ min-height: 30px; padding: 7px 10px; border-radius: 5px; }}
            QPushButton {{
                background-color: {theme['btn_bg']};
                border: 1px solid {theme['border_color']};
                border-radius: 10px;
                color: {theme['btn_text']};
                padding: 10px 14px;
                font-weight: 900;
            }}
            QPushButton:hover {{ background-color: {theme['list_select']}; }}
            QPushButton#btnPrimary {{
                background-color: {theme['accent']};
                color: #FFFFFF;
                border: none;
            }}
            QListWidget {{
                background-color: {theme['list_bg']};
                border: 1px solid {theme['border_color']};
                border-radius: 10px;
                padding: 4px;
            }}
            QListWidget::item {{
                padding: 8px;
            }}
            """
        )

        root = QVBoxLayout(self)
        root.setContentsMargins(16, 16, 16, 16)

        card = QFrame()
        card.setObjectName("card")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(22, 20, 22, 20)
        layout.setSpacing(12)

        title = QLabel("欢迎使用 Autosorter！")
        title.setStyleSheet(f"font-size: 22px; font-weight: 900; color: {theme['accent']};")
        body = QLabel(
            "轻量、低压的文件管家。\n"
            "请设置你的常用 API Key，并选择你要监听的文件夹（默认下载文件夹）。"
        )
        body.setWordWrap(True)
        body.setStyleSheet("font-size: 13px;")

        self.combo_provider = QComboBox()
        if self.providers:
            for p in self.providers:
                self.combo_provider.addItem(f"{p.get('name', 'Unknown')} ({p.get('id', '')})", p)
        self.combo_provider.setEditable(False)
        self.combo_provider.setMaxVisibleItems(12)

        self.edit_api_key = QLineEdit()
        self.edit_api_key.setPlaceholderText("请输入 API Key（可先填 YOUR_API_KEY）")

        self.list_watch_dirs = QListWidget()
        self.list_watch_dirs.setMinimumHeight(150)
        self.list_watch_dirs.addItem(QListWidgetItem(self.default_watch_dir))

        self.lbl_dirs_count = QLabel("已添加 1 个监听目录")
        self.lbl_dirs_count.setStyleSheet("font-size: 12px;")

        dir_btns = QHBoxLayout()
        btn_pick = QPushButton("添加文件夹")
        btn_remove = QPushButton("移除选中")
        btn_pick.clicked.connect(self._pick_folder)
        btn_remove.clicked.connect(self._remove_selected_folder)
        dir_btns.addWidget(btn_pick)
        dir_btns.addWidget(btn_remove)
        dir_btns.addStretch()

        btn_row = QHBoxLayout()
        btn_row.addStretch()
        btn_cancel = QPushButton("稍后配置")
        btn_ok = QPushButton("开始使用")
        btn_ok.setObjectName("btnPrimary")
        btn_cancel.clicked.connect(self.reject)
        btn_ok.clicked.connect(self._on_confirm)
        btn_row.addWidget(btn_cancel)
        btn_row.addWidget(btn_ok)

        layout.addWidget(title)
        layout.addWidget(body)
        layout.addSpacing(8)
        layout.addWidget(QLabel("LLM 提供商"))
        layout.addWidget(self.combo_provider)
        layout.addWidget(QLabel("API Key"))
        layout.addWidget(self.edit_api_key)
        layout.addWidget(QLabel("监听目录（可多个）"))
        layout.addWidget(self.list_watch_dirs)
        layout.addWidget(self.lbl_dirs_count)
        layout.addLayout(dir_btns)
        layout.addStretch()
        layout.addLayout(btn_row)

        root.addWidget(card)

    def _pick_folder(self):
        folder = QFileDialog.getExistingDirectory(self, "选择要监听的文件夹", os.path.expanduser("~"))
        if folder:
            exists = False
            for i in range(self.list_watch_dirs.count()):
                if self.list_watch_dirs.item(i).text() == folder:
                    exists = True
                    break
            if not exists:
                self.list_watch_dirs.addItem(QListWidgetItem(folder))
                self._sync_dirs_count()

    def _remove_selected_folder(self):
        for it in self.list_watch_dirs.selectedItems():
            self.list_watch_dirs.takeItem(self.list_watch_dirs.row(it))
        self._sync_dirs_count()

    def _sync_dirs_count(self):
        self.lbl_dirs_count.setText(f"已添加 {self.list_watch_dirs.count()} 个监听目录")

    def _on_confirm(self):
        provider = self.combo_provider.currentData() or {}
        watch_dirs = []
        for i in range(self.list_watch_dirs.count()):
            p = self.list_watch_dirs.item(i).text().strip()
            if not p:
                continue
            if not os.path.isdir(p):
                try:
                    os.makedirs(p, exist_ok=True)
                except Exception:
                    continue
            watch_dirs.append(p)

        if not watch_dirs:
            watch_dirs = [self.default_watch_dir]

        self.result_payload = {
            "onboarding_done": True,
            "watch_dirs": watch_dirs,
            "llm": {
                "provider": provider.get("id", "openai"),
                "api_key": self.edit_api_key.text().strip() or "YOUR_API_KEY",
                "base_url": provider.get("base_url", "https://api.openai.com/v1"),
                "model": provider.get("default_model", "gpt-4o-mini"),
            },
        }
        self.accept()

    def _center(self):
        geo = QGuiApplication.primaryScreen().availableGeometry()
        self.move((geo.width() - self.width()) // 2, (geo.height() - self.height()) // 2)


def _make_wizard_stylesheet(theme: dict) -> str:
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
            background-color: {theme['panel_bg'] if 'panel_bg' in theme else theme['bg_color']};
            border: 1px solid {theme['border_color']};
            border-radius: 12px;
        }}
        #headerBar {{
            background-color: {theme['list_select']};
            border-top-left-radius: 12px;
            border-top-right-radius: 12px;
        }}
        #navBar {{
            border-top: 1px solid {theme['border_color']};
            border-bottom-left-radius: 12px;
            border-bottom-right-radius: 12px;
        }}
        QLabel {{
            background: transparent;
            border: none;
        }}
        QLabel#stepTitle {{
            font-size: 28px;
            font-weight: 700;
            color: {theme['text_color']};
            padding-bottom: 6px;
        }}
        QLabel#stepBody {{
            font-size: 16px;
            color: {theme['btn_cancel_txt']};
            line-height: 1.55;
        }}
        QLabel#cardBody {{
            font-size: 15px;
            color: {theme['text_color']};
            line-height: 1.55;
        }}
        QFrame#guideCard {{
            border: 1px solid rgba(127, 127, 127, 0.24);
            border-radius: 12px;
            background: {theme['list_bg']};
        }}
        QPushButton {{
            background-color: {theme['btn_bg']};
            color: {theme['btn_text']};
            border: none;
            padding: 12px 28px;
            border-radius: 8px;
            font-weight: 900;
            font-size: 16px;
            min-height: {BUTTON_HEIGHT}px;
        }}
        QPushButton:hover {{ background-color: {theme['list_select']}; }}
        QPushButton#btnBack {{
            background-color: {theme['btn_cancel_bg']};
            color: {theme['btn_cancel_txt']};
            border: 1px solid {theme['border_color']};
            font-weight: normal;
            min-height: 40px;
            max-height: 40px;
            padding: 8px 18px;
        }}
        QPushButton#btnBack:hover {{ border: 1px solid {theme['text_color']}; }}
        QPushButton#btnNav {{
            min-height: 40px;
            max-height: 40px;
            padding: 8px 18px;
        }}
        QCheckBox {{
            font-size: 16px;
            spacing: 10px;
            background: transparent;
            border: none;
            color: {theme['text_color']};
            padding: 8px 0px;
            min-height: 40px;
        }}
        QCheckBox::indicator {{
            width: 18px; height: 18px;
            border: 2px solid {theme['border_color']};
            border-radius: 4px;
            background: {theme['list_bg']};
        }}
        QCheckBox::indicator:checked {{
            background: #89B4FA;
            border: 2px solid #89B4FA;
        }}
        QLineEdit, QComboBox {{
            background-color: {theme['list_bg']};
            border: 1px solid {theme['border_color']};
            border-radius: 8px;
            padding: 8px 40px 8px 12px;
            color: {theme['text_color']};
            font-size: 16px;
            min-height: 42px;
        }}
        QComboBox::drop-down {{
            subcontrol-origin: padding; subcontrol-position: top right; width: 34px;
            background: {theme['panel_bg'] if 'panel_bg' in theme else theme['bg_color']};
            border: none; border-left: 1px solid {theme['border_color']};
            border-top-right-radius: 7px; border-bottom-right-radius: 7px;
        }}
        QComboBox::drop-down:hover {{ background: {theme['list_select']}; }}
        QComboBox::down-arrow {{ width: 10px; height: 10px; }}
        QComboBox QAbstractItemView {{
            background-color: {theme['list_bg']}; color: {theme['text_color']};
            border: 1px solid {theme['border_color']}; border-radius: 8px;
            outline: none; padding: 6px; show-decoration-selected: 1;
            selection-background-color: {theme['list_select']}; selection-color: {theme['text_color']};
        }}
        QComboBox QAbstractItemView::item {{ min-height: 30px; padding: 7px 10px; border-radius: 5px; }}
        QFrame#divider {{
            background-color: {theme['border_color']};
        }}
        QPushButton#windowBtn {{
            background-color: {theme['btn_bg']};
            color: {theme['btn_text']};
            border: 1px solid {theme['border_color']};
            border-radius: 8px;
            min-width: 40px;
            max-width: 40px;
            min-height: 34px;
            max-height: 34px;
            padding: 0px;
            font-size: 16px;
            font-weight: 900;
        }}
        QPushButton#windowBtnClose {{
            background-color: {theme['btn_bg']};
            color: {theme['btn_text']};
            border: 1px solid {theme['border_color']};
            border-radius: 8px;
            min-width: 40px;
            max-width: 40px;
            min-height: 34px;
            max-height: 34px;
            padding: 0px;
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
    """


class OnboardingWizard(QDialog):
    """首次启动引导向导 — 四步式弹窗"""

    sig_finished = pyqtSignal(list, str, bool)
    # 信号携带 (watch_dirs: list[str], target_dir: str, enable_startup: bool)

    def __init__(self, default_dirs: dict, default_install_dir: str = "", parent=None):
        super().__init__(parent)
        self.default_dirs = default_dirs   # {"Desktop": path, "Downloads": path, "Documents": path}
        self.default_install_dir = default_install_dir.strip()
        self.selected_dirs = []
        self.target_dir = os.path.join(default_dirs.get("Documents", ""), "Autosorter_Archive")
        self.providers = load_llm_providers() or default_llm_providers()
        self.result_payload = None
        self._dragging = False
        self._drag_offset = QPoint()
        self.init_ui()

    def init_ui(self):
        icon_path = get_app_icon_path()
        if icon_path:
            self.setWindowIcon(QIcon(icon_path))
        self.setWindowTitle("Autosorter 首次引导")
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, False)
        self.setWindowFlags(Qt.WindowType.Window)
        self.resize(900, 680)
        self.setMinimumSize(760, 480)
        self._center()

        theme = get_current_theme()
        self.setStyleSheet(_make_wizard_stylesheet(theme))

        outer = QVBoxLayout(self)
        outer.setContentsMargins(10, 10, 10, 10)
        outer.setSpacing(0)

        root_card = QFrame()
        root_card.setObjectName("rootCard")
        root_layout = QVBoxLayout(root_card)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        # 顶部标题栏
        header = QWidget()
        header.setObjectName("headerBar")
        header.setFixedHeight(60)
        h_layout = QHBoxLayout(header)
        h_layout.setContentsMargins(12, 0, 10, 0)
        self.lbl_header = QLabel("  Autosorter · 首次设置")
        self.lbl_header.setStyleSheet(f"font-size: {FONT_TITLE}px; font-weight: 900; color: {theme['text_color']}; background: transparent; border: none;")
        h_layout.addWidget(self.lbl_header)
        h_layout.addStretch()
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
        self.btn_min.hide()
        self.btn_max.hide()
        self.btn_close.hide()
        h_layout.addWidget(self.btn_min)
        h_layout.addWidget(self.btn_max)
        h_layout.addWidget(self.btn_close)
        root_layout.addWidget(header)

        # 页面容器
        self.stack = QStackedWidget()
        for page in (self._build_page1(), self._build_page2(), self._build_page3(), self._build_page4()):
            scroll = QScrollArea()
            scroll.setFrameShape(QFrame.Shape.NoFrame)
            scroll.setWidgetResizable(True)
            scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
            scroll.setWidget(page)
            self.stack.addWidget(scroll)
        root_layout.addWidget(self.stack, stretch=1)

        # 底部导航栏
        nav_bar = QWidget()
        nav_bar.setObjectName("navBar")
        nav_bar.setFixedHeight(86)
        nav_layout = QHBoxLayout(nav_bar)
        nav_layout.setContentsMargins(25, 15, 25, 15)

        # 步骤指示器
        self.lbl_step = QLabel("第 1 步，共 4 步")
        self.lbl_step.setStyleSheet(f"font-size: 12px; color: {theme['btn_cancel_txt']}; border: none; background: transparent;")
        nav_layout.addWidget(self.lbl_step)
        nav_layout.addStretch()

        self.btn_back = QPushButton("上一步")
        self.btn_back.setObjectName("btnBack")
        self.btn_back.setFixedWidth(100)
        self.btn_back.clicked.connect(self.go_back)
        self.btn_back.setVisible(False)
        nav_layout.addWidget(self.btn_back)

        self.btn_next = QPushButton("下一步")
        self.btn_next.setObjectName("btnNav")
        self.btn_next.setFixedWidth(140)
        self.btn_next.clicked.connect(self.go_next)
        nav_layout.addWidget(self.btn_next)

        root_layout.addWidget(nav_bar)
        outer.addWidget(root_card)
        self._update_nav_state()

    def _section_title(self, text: str) -> QLabel:
        lbl = QLabel(text)
        lbl.setObjectName("stepTitle")
        return lbl

    def _body_label(self, text: str) -> QLabel:
        lbl = QLabel(text)
        lbl.setWordWrap(True)
        lbl.setObjectName("stepBody")
        return lbl

    def _build_page1(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(44, 30, 44, 22)
        layout.setSpacing(14)

        layout.addWidget(self._section_title("欢迎使用 Autosorter"))
        layout.addWidget(self._body_label(
            "用几分钟完成基础设置。之后，新文件会先得到清晰的整理建议，"
            "由你确认后再移动，并保留可撤销的操作记录。"
        ))

        illustration = QLabel()
        illustration.setObjectName("welcomeIllustration")
        asset = get_asset_path("empty_sorting_illustration.png")
        if asset:
            illustration.setPixmap(QPixmap(asset).scaled(
                470, 135, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation
            ))
        illustration.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(illustration)

        quick_card = QFrame()
        quick_card.setObjectName("guideCard")
        quick_layout = QVBoxLayout(quick_card)
        quick_layout.setContentsMargins(16, 14, 16, 14)
        quick_layout.setSpacing(10)
        quick_title = QLabel("核心功能")
        quick_title.setStyleSheet("font-size: 19px; font-weight: 900;")
        quick_layout.addWidget(quick_title)
        for line in (
            "1) 自动建议：按文件类型与名称推荐目标位置",
            "2) 确认后整理：批量处理下载、桌面等常用目录",
            "3) 随时可撤销：每次移动都有记录，可以恢复",
        ):
            row = QLabel(line)
            row.setWordWrap(True)
            row.setObjectName("cardBody")
            quick_layout.addWidget(row)
        layout.addWidget(quick_card)

        scene_card = QFrame()
        scene_card.setObjectName("guideCard")
        scene_layout = QVBoxLayout(scene_card)
        scene_layout.setContentsMargins(16, 12, 16, 12)
        scene_layout.setSpacing(8)
        scene_title = QLabel("适用场景")
        scene_title.setStyleSheet("font-size: 18px; font-weight: 900;")
        scene_layout.addWidget(scene_title)
        for line in (
            "• 下载目录堆积安装包、压缩包，需要自动归类",
            "• 桌面临时文件太多，希望定期批量整理",
            "• 想要保留操作历史，避免误操作后无法恢复",
        ):
            row = QLabel(line)
            row.setWordWrap(True)
            row.setObjectName("cardBody")
            scene_layout.addWidget(row)
        # 首屏聚焦核心价值，适用场景留到后续步骤说明，避免信息拥挤。

        layout.addWidget(self._body_label(
            "接下来还需 3 步：智能分类服务、监听目录、安装路径与启动偏好。\n"
            "完成后立即生效，所有选项后续都可以在设置页修改。"
        ))
        return page

    def _build_page2(self) -> QWidget:
        """第 2 步：LLM 配置。"""
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(44, 34, 44, 20)
        layout.setSpacing(14)

        layout.addWidget(self._section_title("连接智能分类服务"))
        layout.addWidget(self._body_label("这一步是可选的。连接后，Autosorter 能理解文件名称并给出更准确的目标建议；也可以稍后在设置中完成。"))

        from PyQt6.QtWidgets import QComboBox, QLineEdit

        self.combo_provider = QComboBox()
        for p in self.providers:
            self.combo_provider.addItem(f"{p.get('name', 'Unknown')} ({p.get('id', '')})", p)
        self.combo_provider.setMaxVisibleItems(12)
        self.combo_provider.setEditable(False)

        self.edit_api_key = QLineEdit()
        self.edit_api_key.setPlaceholderText("请输入 API Key（可先留空，后续在设置里填写）")
        self.edit_api_key.setEchoMode(QLineEdit.EchoMode.Password)

        tip_provider = QLabel("LLM 提供商")
        tip_provider.setStyleSheet("font-size: 18px; font-weight: 900;")
        layout.addWidget(tip_provider)
        layout.addWidget(self.combo_provider)
        tip_key = QLabel("API Key")
        tip_key.setStyleSheet("font-size: 18px; font-weight: 900;")
        layout.addWidget(tip_key)
        layout.addWidget(self.edit_api_key)

        security_tip = QLabel(
            "安全提示：Key 会保存到系统凭据库。启用智能分类后，Key 与待分类文件名会通过 HTTPS "
            "发送给所选服务商；建议使用仅用于本应用的独立 Key。"
        )
        security_tip.setWordWrap(True)
        security_tip.setStyleSheet("font-size: 14px; opacity: 0.9;")
        layout.addWidget(security_tip)

        layout.addStretch()
        return page

    def _build_page3(self) -> QWidget:
        """第 3 步：监听目录。"""
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(44, 34, 44, 20)
        layout.setSpacing(16)

        layout.addWidget(self._section_title("选择需要关注的文件夹"))
        layout.addWidget(self._body_label(
            "这些位置中的新文件会进入待整理工作台。建议保留“下载”，"
            "桌面和文档可以按你的使用习惯选择。"
        ))

        monitor_card = QFrame()
        monitor_card.setObjectName("guideCard")
        monitor_layout = QVBoxLayout(monitor_card)
        monitor_layout.setContentsMargins(16, 14, 16, 14)
        monitor_layout.setSpacing(12)

        dirs_title = QLabel("监听目录")
        dirs_title.setStyleSheet("font-size: 18px; font-weight: 900;")
        monitor_layout.addWidget(dirs_title)

        self.cb_dirs = {}
        for name, path in self.default_dirs.items():
            display = {"Desktop": "桌面", "Downloads": "下载", "Documents": "文档"}.get(name, name)
            cb = QCheckBox(f"{display}  ({path})")
            cb.setChecked(True if name in ("Downloads", "Desktop") else False)
            cb.setMinimumHeight(42)
            monitor_layout.addWidget(cb)
            self.cb_dirs[path] = cb

        layout.addWidget(monitor_card)

        layout.addStretch()
        return page

    def _build_page4(self) -> QWidget:
        """第 4 步：安装路径与启动偏好。"""
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(44, 34, 44, 20)
        layout.setSpacing(16)

        layout.addWidget(self._section_title("完成基础设置"))
        layout.addWidget(self._body_label(
            "确认安装目录后，程序会在目标路径放置可执行文件及其运行配置。\n"
            "你也可以在这里一次性设置启动偏好。"
        ))

        install_card = QFrame()
        install_card.setObjectName("guideCard")
        install_layout = QVBoxLayout(install_card)
        install_layout.setContentsMargins(16, 14, 16, 14)
        install_layout.setSpacing(10)

        install_title = QLabel("安装目录")
        install_title.setStyleSheet("font-size: 18px; font-weight: 900;")
        install_layout.addWidget(install_title)
        install_layout.addWidget(self._body_label("建议选择一个固定目录，方便备份与迁移。"))

        install_row = QHBoxLayout()
        install_row.setSpacing(10)
        self.edit_install_dir = QLineEdit()
        self.edit_install_dir.setReadOnly(True)
        install_hint = self.default_install_dir or os.path.expanduser("~")
        self.edit_install_dir.setText(install_hint)
        btn_pick_install = QPushButton("选择目录")
        btn_pick_install.setObjectName("btnBack")
        btn_pick_install.clicked.connect(self._pick_install_dir)
        install_row.addWidget(self.edit_install_dir, 1)
        install_row.addWidget(btn_pick_install)
        install_layout.addLayout(install_row)

        self.lbl_install_preview = QLabel("")
        self.lbl_install_preview.setWordWrap(True)
        self.lbl_install_preview.setStyleSheet("font-size: 14px; opacity: 0.9;")
        install_layout.addWidget(self.lbl_install_preview)
        self._refresh_install_preview()

        layout.addWidget(install_card)

        startup_card = QFrame()
        startup_card.setObjectName("guideCard")
        startup_layout = QVBoxLayout(startup_card)
        startup_layout.setContentsMargins(16, 14, 16, 14)
        startup_layout.setSpacing(8)

        startup_title = QLabel("安装后行为")
        startup_title.setStyleSheet("font-size: 18px; font-weight: 900;")
        startup_layout.addWidget(startup_title)

        self.cb_startup = QCheckBox("随 Windows 启动后在后台运行")
        self.cb_startup.setChecked(False)
        startup_layout.addWidget(self.cb_startup)

        self.cb_shortcut = QCheckBox("在桌面创建快捷入口")
        self.cb_shortcut.setChecked(False)
        startup_layout.addWidget(self.cb_shortcut)

        startup_note = QLabel("说明：以上选项仅首次安装时执行，后续可在设置页修改。")
        startup_note.setWordWrap(True)
        startup_note.setStyleSheet("font-size: 14px; opacity: 0.88;")
        startup_layout.addWidget(startup_note)

        layout.addWidget(startup_card)
        layout.addStretch()
        return page

    def _pick_install_dir(self):
        start_dir = self.edit_install_dir.text().strip() or os.path.expanduser("~")
        selected = QFileDialog.getExistingDirectory(self, "选择安装目录", start_dir)
        if selected:
            self.edit_install_dir.setText(selected)
            self._refresh_install_preview()

    def _refresh_install_preview(self):
        if not hasattr(self, "edit_install_dir") or not hasattr(self, "lbl_install_preview"):
            return
        install_dir = self.edit_install_dir.text().strip() or os.path.expanduser("~")
        preview_dir = (
            install_dir
            if os.path.basename(os.path.normpath(install_dir)).lower() == "autosorter"
            else os.path.join(install_dir, "Autosorter")
        )
        self.lbl_install_preview.setText(
            f"安装后将使用目录：{preview_dir}\n"
            "个人配置、规则和历史记录保存在系统用户数据目录。"
        )

    def _update_nav_state(self):
        idx = self.stack.currentIndex()
        total = self.stack.count()
        self.lbl_step.setText(f"第 {idx + 1} 步，共 {total} 步")
        self.btn_back.setVisible(idx > 0)
        self.btn_next.setText("开始使用" if idx == total - 1 else "下一步")

    def go_next(self):
        idx = self.stack.currentIndex()
        total = self.stack.count()
        if idx < total - 1:
            self.stack.setCurrentIndex(idx + 1)
            self._update_nav_state()
        else:
            self._finish()

    def go_back(self):
        idx = self.stack.currentIndex()
        if idx > 0:
            self.stack.setCurrentIndex(idx - 1)
            self._update_nav_state()

    def _finish(self):
        # 收集勾选的监控目录
        selected = [path for path, cb in self.cb_dirs.items() if cb.isChecked()]
        if not selected:
            # 至少保证一个目录被监控
            fallback = self.default_dirs.get("Downloads") or next(iter(self.default_dirs.values()), os.path.expanduser("~"))
            selected = [fallback]

        provider = self.combo_provider.currentData() if hasattr(self, "combo_provider") else {}
        provider = provider if isinstance(provider, dict) else {}
        api_key = self.edit_api_key.text().strip() if hasattr(self, "edit_api_key") else ""
        if not store_api_key(api_key):
            QMessageBox.warning(self, "无法安全保存", "API Key 无法写入系统凭据库，请检查系统凭据服务后重试。")
            return

        enable_startup = self.cb_startup.isChecked()
        need_shortcut = self.cb_shortcut.isChecked()
        install_dir = self.edit_install_dir.text().strip() if hasattr(self, "edit_install_dir") else ""
        if install_dir:
            self.target_dir = install_dir

        self.selected_dirs = selected
        self.result_payload = {
            "onboarding_done": True,
            "watch_dirs": selected,
            "llm": {
                "provider": provider.get("id", "openai"),
                "api_key": CONFIG_MARKER if api_key else "",
                "base_url": provider.get("base_url", "https://api.openai.com/v1"),
                "model": provider.get("default_model", "gpt-4o-mini"),
            },
            "startup": {
                "enabled": enable_startup,
                "create_shortcut": need_shortcut,
            },
            "installation": {
                "install_dir": install_dir,
            },
        }

        self.sig_finished.emit(selected, self.target_dir, enable_startup)
        self._need_shortcut = need_shortcut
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
        if event.button() == Qt.MouseButton.LeftButton:
            pos = event.position().toPoint()
            if pos.y() <= 60:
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
