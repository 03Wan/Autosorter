import os
import sys
import json
from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QWidget, QCheckBox, QStackedWidget, QFrame, QLineEdit,
<<<<<<< HEAD
    QComboBox, QFileDialog, QListWidget, QListWidgetItem
)
from PyQt6.QtCore import Qt, pyqtSignal, QPoint
from PyQt6.QtGui import QFont, QGuiApplication, QIcon

from ui import get_current_theme, get_app_icon_path, FONT_TITLE, FONT_SUBTITLE, BUTTON_HEIGHT
=======
    QComboBox, QFileDialog
)
from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QFont, QGuiApplication

from ui import get_current_theme
>>>>>>> 39789e80306a9d141869f3a5d484dc14cd3f112d


RUNTIME_CONFIG_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "config.json")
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


<<<<<<< HEAD
def default_llm_providers() -> list[dict]:
    return [
        {"id": "openai", "name": "OpenAI", "base_url": "https://api.openai.com/v1", "default_model": "gpt-4o-mini"},
        {"id": "deepseek", "name": "DeepSeek", "base_url": "https://api.deepseek.com/v1", "default_model": "deepseek-chat"},
        {"id": "zhipu", "name": "智谱 AI", "base_url": "https://open.bigmodel.cn/api/paas/v4", "default_model": "glm-4-flash"},
        {"id": "qwen", "name": "通义千问", "base_url": "https://dashscope.aliyuncs.com/compatible-mode/v1", "default_model": "qwen-plus"},
    ]


=======
>>>>>>> 39789e80306a9d141869f3a5d484dc14cd3f112d
class QuickOnboardingDialog(QDialog):
    """首启简版引导：玻璃拟态 + API Key + Provider + 监听目录。"""

    def __init__(self, default_watch_dir: str, parent=None):
        super().__init__(parent)
        self.default_watch_dir = default_watch_dir
<<<<<<< HEAD
        self.providers = load_llm_providers() or default_llm_providers()
=======
        self.providers = load_llm_providers()
>>>>>>> 39789e80306a9d141869f3a5d484dc14cd3f112d
        self.result_payload = None
        self._build_ui()
        self._center()

    def _build_ui(self):
<<<<<<< HEAD
        self.setWindowTitle("Autosorter 首次配置")
        self.setWindowFlags(
            Qt.WindowType.Window
            | Qt.WindowType.WindowMinMaxButtonsHint
            | Qt.WindowType.WindowCloseButtonHint
        )
        self.resize(760, 560)
=======
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.Dialog)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setFixedSize(640, 430)
>>>>>>> 39789e80306a9d141869f3a5d484dc14cd3f112d

        theme = get_current_theme()
        self.setStyleSheet(
            f"""
<<<<<<< HEAD
            QDialog {{
                background: transparent;
            }}
            QWidget {{
                background-color: transparent;
=======
            QDialog, QWidget {{
                background-color: rgba(255, 255, 255, 35);
>>>>>>> 39789e80306a9d141869f3a5d484dc14cd3f112d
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
                padding: 10px;
                color: {theme['text_color']};
                font-size: 13px;
            }}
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
<<<<<<< HEAD
            QListWidget {{
                background-color: {theme['list_bg']};
                border: 1px solid {theme['border_color']};
                border-radius: 10px;
                padding: 4px;
            }}
            QListWidget::item {{
                padding: 8px;
            }}
=======
>>>>>>> 39789e80306a9d141869f3a5d484dc14cd3f112d
            """
        )

        root = QVBoxLayout(self)
<<<<<<< HEAD
        root.setContentsMargins(16, 16, 16, 16)
=======
        root.setContentsMargins(18, 18, 18, 18)
>>>>>>> 39789e80306a9d141869f3a5d484dc14cd3f112d

        card = QFrame()
        card.setObjectName("card")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(22, 20, 22, 20)
        layout.setSpacing(12)

        title = QLabel("欢迎使用 Autosorter！")
        title.setStyleSheet(f"font-size: 22px; font-weight: 900; color: {theme['accent']};")
        body = QLabel(
<<<<<<< HEAD
            "轻量、低压的文件管家。\n"
=======
            "专为 P 人设计的文件管家。\n"
>>>>>>> 39789e80306a9d141869f3a5d484dc14cd3f112d
            "请设置你的常用 API Key，并选择你要监听的文件夹（默认下载文件夹）。"
        )
        body.setWordWrap(True)
        body.setStyleSheet("font-size: 13px;")

        self.combo_provider = QComboBox()
        if self.providers:
            for p in self.providers:
                self.combo_provider.addItem(f"{p.get('name', 'Unknown')} ({p.get('id', '')})", p)
<<<<<<< HEAD
        self.combo_provider.setEditable(False)
        self.combo_provider.setMaxVisibleItems(12)
=======
        else:
            self.combo_provider.addItem("OpenAI (openai)", {
                "id": "openai",
                "name": "OpenAI",
                "base_url": "https://api.openai.com/v1",
                "default_model": "gpt-4o-mini",
            })
>>>>>>> 39789e80306a9d141869f3a5d484dc14cd3f112d

        self.edit_api_key = QLineEdit()
        self.edit_api_key.setPlaceholderText("请输入 API Key（可先填 YOUR_API_KEY）")

<<<<<<< HEAD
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
=======
        dir_row = QHBoxLayout()
        self.edit_watch_dir = QLineEdit(self.default_watch_dir)
        btn_pick = QPushButton("选择文件夹")
        btn_pick.clicked.connect(self._pick_folder)
        dir_row.addWidget(self.edit_watch_dir)
        dir_row.addWidget(btn_pick)
>>>>>>> 39789e80306a9d141869f3a5d484dc14cd3f112d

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
<<<<<<< HEAD
        layout.addWidget(QLabel("监听目录（可多个）"))
        layout.addWidget(self.list_watch_dirs)
        layout.addWidget(self.lbl_dirs_count)
        layout.addLayout(dir_btns)
=======
        layout.addWidget(QLabel("监听目录"))
        layout.addLayout(dir_row)
>>>>>>> 39789e80306a9d141869f3a5d484dc14cd3f112d
        layout.addStretch()
        layout.addLayout(btn_row)

        root.addWidget(card)

    def _pick_folder(self):
<<<<<<< HEAD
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
=======
        folder = QFileDialog.getExistingDirectory(self, "选择要监听的文件夹", self.edit_watch_dir.text() or os.path.expanduser("~"))
        if folder:
            self.edit_watch_dir.setText(folder)

    def _on_confirm(self):
        provider = self.combo_provider.currentData() or {}
        watch_dir = self.edit_watch_dir.text().strip() or self.default_watch_dir
        if not os.path.isdir(watch_dir):
            try:
                os.makedirs(watch_dir, exist_ok=True)
            except Exception:
                pass

        self.result_payload = {
            "onboarding_done": True,
            "watch_dirs": [watch_dir],
>>>>>>> 39789e80306a9d141869f3a5d484dc14cd3f112d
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
<<<<<<< HEAD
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
            border-radius: 18px;
        }}
        #headerBar {{
            background-color: {theme['list_select']};
            border-top-left-radius: 18px;
            border-top-right-radius: 18px;
        }}
        #navBar {{
            border-top: 1px solid {theme['border_color']};
            border-bottom-left-radius: 18px;
            border-bottom-right-radius: 18px;
        }}
=======
        QDialog, QWidget {{
            background-color: {theme['bg_color']};
            color: {theme['text_color']};
            font-family: "Microsoft YaHei", "Segoe UI";
        }}
>>>>>>> 39789e80306a9d141869f3a5d484dc14cd3f112d
        QLabel {{
            background: transparent;
            border: none;
        }}
        QPushButton {{
            background-color: {theme['btn_bg']};
            color: {theme['btn_text']};
            border: none;
            padding: 12px 28px;
            border-radius: 8px;
            font-weight: 900;
<<<<<<< HEAD
            font-size: {FONT_SUBTITLE}px;
            min-height: {BUTTON_HEIGHT}px;
=======
            font-size: 14px;
>>>>>>> 39789e80306a9d141869f3a5d484dc14cd3f112d
        }}
        QPushButton:hover {{ background-color: {theme['list_select']}; }}
        QPushButton#btnBack {{
            background-color: {theme['btn_cancel_bg']};
            color: {theme['btn_cancel_txt']};
            border: 1px solid {theme['border_color']};
            font-weight: normal;
<<<<<<< HEAD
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
            font-size: {FONT_SUBTITLE}px;
=======
        }}
        QPushButton#btnBack:hover {{ border: 1px solid {theme['text_color']}; }}
        QCheckBox {{
            font-size: 14px;
>>>>>>> 39789e80306a9d141869f3a5d484dc14cd3f112d
            spacing: 10px;
            background: transparent;
            border: none;
            color: {theme['text_color']};
            padding: 6px 0px;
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
        QFrame#divider {{
            background-color: {theme['border_color']};
        }}
<<<<<<< HEAD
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
=======
>>>>>>> 39789e80306a9d141869f3a5d484dc14cd3f112d
    """


class OnboardingWizard(QDialog):
    """首次启动引导向导 — 三页式弹窗"""

    sig_finished = pyqtSignal(list, str, bool)
    # 信号携带 (watch_dirs: list[str], target_dir: str, enable_startup: bool)

    def __init__(self, default_dirs: dict, parent=None):
        super().__init__(parent)
        self.default_dirs = default_dirs   # {"Desktop": path, "Downloads": path, "Documents": path}
        self.selected_dirs = []
        self.target_dir = os.path.join(default_dirs.get("Documents", ""), "Autosorter_Archive")
<<<<<<< HEAD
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
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.Window
        )
        self.resize(680, 520)
        self.setMinimumSize(620, 460)
=======
        self.init_ui()

    def init_ui(self):
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.Dialog)
        self.setFixedSize(540, 440)
>>>>>>> 39789e80306a9d141869f3a5d484dc14cd3f112d
        self._center()

        theme = get_current_theme()
        self.setStyleSheet(_make_wizard_stylesheet(theme))

        outer = QVBoxLayout(self)
<<<<<<< HEAD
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
        self.lbl_header = QLabel("  欢迎使用 Autosorter")
        self.lbl_header.setStyleSheet(f"font-size: {FONT_TITLE}px; font-weight: 900; color: {theme['text_color']}; background: transparent; border: none;")
        h_layout.addWidget(self.lbl_header)
        h_layout.addStretch()
        self.btn_min = QPushButton("−")
        self.btn_min.setObjectName("windowBtn")
        self.btn_max = QPushButton("□")
        self.btn_max.setObjectName("windowBtn")
        self.btn_close = QPushButton("×")
        self.btn_close.setObjectName("windowBtnClose")
        self.btn_min.setFixedSize(40, 34)
        self.btn_max.setFixedSize(40, 34)
        self.btn_close.setFixedSize(40, 34)
        self.btn_min.clicked.connect(self.showMinimized)
        self.btn_max.clicked.connect(self._toggle_max_restore)
        self.btn_close.clicked.connect(self.close)
        h_layout.addWidget(self.btn_min)
        h_layout.addWidget(self.btn_max)
        h_layout.addWidget(self.btn_close)
        root_layout.addWidget(header)
=======
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        # 顶部标题栏
        header = QWidget()
        header.setFixedHeight(60)
        header.setStyleSheet(f"background-color: {theme['list_select']}; border-radius: 0px;")
        h_layout = QHBoxLayout(header)
        icon_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "app.ico")
        self.lbl_header = QLabel("  🚀  欢迎使用 Autosorter 智能引擎")
        self.lbl_header.setStyleSheet(f"font-size: 17px; font-weight: 900; color: {theme['text_color']}; background: transparent; border: none;")
        h_layout.addWidget(self.lbl_header)
        outer.addWidget(header)
>>>>>>> 39789e80306a9d141869f3a5d484dc14cd3f112d

        # 页面容器
        self.stack = QStackedWidget()
        self.stack.addWidget(self._build_page1())
        self.stack.addWidget(self._build_page2())
        self.stack.addWidget(self._build_page3())
<<<<<<< HEAD
        root_layout.addWidget(self.stack, stretch=1)

        # 底部导航栏
        nav_bar = QWidget()
        nav_bar.setObjectName("navBar")
        nav_bar.setFixedHeight(86)
=======
        outer.addWidget(self.stack, stretch=1)

        # 底部导航栏
        nav_bar = QWidget()
        nav_bar.setFixedHeight(72)
        nav_bar.setStyleSheet(f"background-color: {theme['bg_color']}; border-top: 1px solid {theme['border_color']};")
>>>>>>> 39789e80306a9d141869f3a5d484dc14cd3f112d
        nav_layout = QHBoxLayout(nav_bar)
        nav_layout.setContentsMargins(25, 15, 25, 15)

        # 步骤指示器
        self.lbl_step = QLabel("第 1 步，共 3 步")
        self.lbl_step.setStyleSheet(f"font-size: 12px; color: {theme['btn_cancel_txt']}; border: none; background: transparent;")
        nav_layout.addWidget(self.lbl_step)
        nav_layout.addStretch()

        self.btn_back = QPushButton("上一步")
        self.btn_back.setObjectName("btnBack")
        self.btn_back.setFixedWidth(100)
        self.btn_back.clicked.connect(self.go_back)
        self.btn_back.setVisible(False)
        nav_layout.addWidget(self.btn_back)

<<<<<<< HEAD
        self.btn_next = QPushButton("下一步")
        self.btn_next.setObjectName("btnNav")
=======
        self.btn_next = QPushButton("下一步 →")
>>>>>>> 39789e80306a9d141869f3a5d484dc14cd3f112d
        self.btn_next.setFixedWidth(140)
        self.btn_next.clicked.connect(self.go_next)
        nav_layout.addWidget(self.btn_next)

<<<<<<< HEAD
        root_layout.addWidget(nav_bar)
        outer.addWidget(root_card)
=======
        outer.addWidget(nav_bar)
>>>>>>> 39789e80306a9d141869f3a5d484dc14cd3f112d

    def _section_title(self, text: str) -> QLabel:
        lbl = QLabel(text)
        theme = get_current_theme()
<<<<<<< HEAD
        lbl.setStyleSheet(f"font-size: {FONT_TITLE}px; font-weight: 900; color: {theme['accent']}; background: transparent; border: none; padding-bottom: 4px;")
=======
        lbl.setStyleSheet(f"font-size: 20px; font-weight: 900; color: {theme['accent']}; background: transparent; border: none; padding-bottom: 4px;")
>>>>>>> 39789e80306a9d141869f3a5d484dc14cd3f112d
        return lbl

    def _body_label(self, text: str) -> QLabel:
        lbl = QLabel(text)
        theme = get_current_theme()
        lbl.setWordWrap(True)
<<<<<<< HEAD
        lbl.setStyleSheet(f"font-size: {FONT_SUBTITLE}px; color: {theme['btn_cancel_txt']}; background: transparent; border: none; line-height: 1.6;")
=======
        lbl.setStyleSheet(f"font-size: 13px; color: {theme['btn_cancel_txt']}; background: transparent; border: none; line-height: 1.6;")
>>>>>>> 39789e80306a9d141869f3a5d484dc14cd3f112d
        return lbl

    def _build_page1(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(35, 30, 35, 10)
        layout.setSpacing(14)

<<<<<<< HEAD
        layout.addWidget(self._section_title("您好！我是您的文件归类助手"))
=======
        layout.addWidget(self._section_title("👋 您好！我是您的文件归类助手"))
>>>>>>> 39789e80306a9d141869f3a5d484dc14cd3f112d
        layout.addWidget(self._body_label(
            "Autosorter 会在您的电脑后台静默守候，"
            "一旦检测到桌面、下载等目录出现新文件，就会弹出一张小卡片询问您是否归类。\n\n"
            "• 不抢夺焦点，不强迫操作\n"
            "• 智能记忆您的归类习惯\n"
            "• 支持批量扫描散落的 Office、PDF 与图片文件\n"
            "• 可随时从右下角托盘图标访问所有功能"
        ))
        layout.addStretch()
        return page

    def _build_page2(self) -> QWidget:
<<<<<<< HEAD
        """第 2 步：LLM 配置。"""
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(35, 30, 35, 10)
        layout.setSpacing(12)

        layout.addWidget(self._section_title("配置 LLM（可后续修改）"))
        layout.addWidget(self._body_label("选择提供商并填写 API Key。未填写也可继续，系统将先使用本地推荐。"))

        from PyQt6.QtWidgets import QComboBox, QLineEdit

        self.combo_provider = QComboBox()
        for p in self.providers:
            self.combo_provider.addItem(f"{p.get('name', 'Unknown')} ({p.get('id', '')})", p)
        self.combo_provider.setMaxVisibleItems(12)
        self.combo_provider.setEditable(False)

        self.edit_api_key = QLineEdit()
        self.edit_api_key.setPlaceholderText("请输入 API Key（可先留空，后续在设置里填写）")

        layout.addWidget(QLabel("LLM 提供商"))
        layout.addWidget(self.combo_provider)
        layout.addWidget(QLabel("API Key"))
        layout.addWidget(self.edit_api_key)
=======
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(35, 30, 35, 10)
        layout.setSpacing(10)

        layout.addWidget(self._section_title("📂 选择需要监控的目录"))
        layout.addWidget(self._body_label("选中的目录将被持续监控，新文件出现时自动提醒您归类："))

        self.cb_dirs = {}
        for name, path in self.default_dirs.items():
            display = {"Desktop": "🖥️ 桌面", "Downloads": "⬇️ 下载", "Documents": "📄 文档"}.get(name, name)
            cb = QCheckBox(f"{display}  ({path})")
            cb.setChecked(True)
            layout.addWidget(cb)
            self.cb_dirs[path] = cb
>>>>>>> 39789e80306a9d141869f3a5d484dc14cd3f112d

        layout.addStretch()
        return page

    def _build_page3(self) -> QWidget:
<<<<<<< HEAD
        """第 3 步：监听目录与启动偏好。"""
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(35, 30, 35, 10)
        layout.setSpacing(12)

        layout.addWidget(self._section_title("选择监听目录并完成初始化"))
        layout.addWidget(self._body_label(
            "勾选后将持续监听这些目录中的新文件。\n"
            "可在设置中随时调整。"
        ))

        self.cb_dirs = {}
        for name, path in self.default_dirs.items():
            display = {"Desktop": "桌面", "Downloads": "下载", "Documents": "文档"}.get(name, name)
            cb = QCheckBox(f"{display}  ({path})")
            cb.setChecked(True if name in ("Downloads", "Desktop") else False)
            layout.addWidget(cb)
            self.cb_dirs[path] = cb

        self.cb_startup = QCheckBox("随 Windows 开机自动在后台启动（推荐）")
        self.cb_startup.setChecked(True)
        layout.addWidget(self.cb_startup)

        self.cb_shortcut = QCheckBox("在桌面生成快捷入口图标")
=======
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(35, 30, 35, 10)
        layout.setSpacing(14)

        layout.addWidget(self._section_title("✅ 配置完成，准备就绪！"))
        layout.addWidget(self._body_label(
            "Autosorter 将立即开始守护您配置的目录。\n"
            "您可随时通过右边托盘图标右键菜单来修改设置、执行全盘扫描或退出引擎。"
        ))

        self.cb_startup = QCheckBox("🚀 随 Windows 开机自动在后台启动（推荐）")
        self.cb_startup.setChecked(True)
        layout.addWidget(self.cb_startup)

        self.cb_shortcut = QCheckBox("📌 在桌面生成快捷入口图标")
>>>>>>> 39789e80306a9d141869f3a5d484dc14cd3f112d
        self.cb_shortcut.setChecked(True)
        layout.addWidget(self.cb_shortcut)

        layout.addStretch()
        return page

    def go_next(self):
        idx = self.stack.currentIndex()
        if idx < 2:
            self.stack.setCurrentIndex(idx + 1)
            self.lbl_step.setText(f"第 {idx + 2} 步，共 3 步")
            self.btn_back.setVisible(True)
            if idx + 1 == 2:
<<<<<<< HEAD
                self.btn_next.setText("开始使用")
=======
                self.btn_next.setText("🎉 开始使用")
>>>>>>> 39789e80306a9d141869f3a5d484dc14cd3f112d
        else:
            self._finish()

    def go_back(self):
        idx = self.stack.currentIndex()
        if idx > 0:
            self.stack.setCurrentIndex(idx - 1)
            self.lbl_step.setText(f"第 {idx} 步，共 3 步")
<<<<<<< HEAD
            self.btn_next.setText("下一步")
=======
            self.btn_next.setText("下一步 →")
>>>>>>> 39789e80306a9d141869f3a5d484dc14cd3f112d
            if idx == 1:
                self.btn_back.setVisible(False)

    def _finish(self):
        # 收集勾选的监控目录
        selected = [path for path, cb in self.cb_dirs.items() if cb.isChecked()]
<<<<<<< HEAD
        if not selected:
            # 至少保证一个目录被监控
            fallback = self.default_dirs.get("Downloads") or next(iter(self.default_dirs.values()), os.path.expanduser("~"))
            selected = [fallback]

        provider = self.combo_provider.currentData() if hasattr(self, "combo_provider") else {}
        provider = provider if isinstance(provider, dict) else {}

        enable_startup = self.cb_startup.isChecked()
        need_shortcut = self.cb_shortcut.isChecked()

        self.selected_dirs = selected
        self.result_payload = {
            "onboarding_done": True,
            "watch_dirs": selected,
            "llm": {
                "provider": provider.get("id", "openai"),
                "api_key": self.edit_api_key.text().strip() if hasattr(self, "edit_api_key") else "",
                "base_url": provider.get("base_url", "https://api.openai.com/v1"),
                "model": provider.get("default_model", "gpt-4o-mini"),
            },
            "startup": {
                "enabled": enable_startup,
                "create_shortcut": need_shortcut,
            },
        }

=======
        enable_startup = self.cb_startup.isChecked()
        need_shortcut = self.cb_shortcut.isChecked()
>>>>>>> 39789e80306a9d141869f3a5d484dc14cd3f112d
        self.sig_finished.emit(selected, self.target_dir, enable_startup)
        self._need_shortcut = need_shortcut
        self.accept()

    def _center(self):
        geo = QGuiApplication.primaryScreen().availableGeometry()
        self.move((geo.width() - self.width()) // 2, (geo.height() - self.height()) // 2)
<<<<<<< HEAD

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
=======
>>>>>>> 39789e80306a9d141869f3a5d484dc14cd3f112d
