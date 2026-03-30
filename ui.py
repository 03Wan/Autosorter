import logging
import os
import sys
from send2trash import send2trash
from PyQt6.QtCore import Qt, QPropertyAnimation, QRect, QEasingCurve, pyqtSignal, QTimer, QPoint, QSize, QParallelAnimationGroup
from PyQt6.QtGui import QGuiApplication, QFont, QIcon, QColor
from PyQt6.QtSvgWidgets import QSvgWidget
from PyQt6.QtWidgets import (
    QApplication,
    QWidget,
    QDialog,
    QVBoxLayout,
    QHBoxLayout,
    QPushButton,
    QLabel,
    QLineEdit,
    QComboBox,
    QFileDialog,
    QListWidget,
    QListWidgetItem,
    QFrame,
    QMessageBox,
    QGraphicsBlurEffect,
)

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")


# ==================== 主题定义（保留外部兼容） ====================
DARK_THEME = {
    "bg_color": "rgba(20, 24, 34, 235)",
    "panel_bg": "rgba(28, 34, 48, 238)",
    "text_color": "#EAF2FF",
    "muted_text": "#B9C7E6",
    "border_color": "rgba(255, 255, 255, 55)",
    "glass_edge": "rgba(255, 255, 255, 80)",
    "accent": "#7AD7FF",
    "accent_2": "#5EE9C7",
    "danger": "#FF7B87",
    "btn_bg": "rgba(255, 255, 255, 45)",
    "btn_hover": "rgba(255, 255, 255, 65)",
    "btn_text": "#F3F8FF",
    "btn_cancel_bg": "rgba(255, 255, 255, 28)",
    "btn_cancel_txt": "#C8D4EE",
    "list_bg": "rgba(15, 21, 32, 140)",
    "list_hover": "rgba(255, 255, 255, 40)",
    "list_select": "rgba(122, 215, 255, 95)",
    "success_bg": "rgba(60, 140, 93, 180)",
    "success_border": "rgba(190, 255, 210, 170)",
    "success_text": "#E8FFE9",
}

LIGHT_THEME = {
    "bg_color": "rgba(232, 240, 252, 235)",
    "panel_bg": "rgba(255, 255, 255, 240)",
    "text_color": "#1D2A3A",
    "muted_text": "#50617A",
    "border_color": "rgba(255, 255, 255, 180)",
    "glass_edge": "rgba(255, 255, 255, 230)",
    "accent": "#0B84F3",
    "accent_2": "#1EAE9E",
    "danger": "#E04242",
    "btn_bg": "rgba(255, 255, 255, 195)",
    "btn_hover": "rgba(255, 255, 255, 235)",
    "btn_text": "#1D2A3A",
    "btn_cancel_bg": "rgba(240, 243, 248, 255)",
    "btn_cancel_txt": "#5F6D83",
    "list_bg": "rgba(255, 255, 255, 180)",
    "list_hover": "rgba(11, 132, 243, 30)",
    "list_select": "rgba(11, 132, 243, 60)",
    "success_bg": "rgba(201, 246, 221, 205)",
    "success_border": "rgba(54, 145, 91, 130)",
    "success_text": "#2D7A47",
}

_current_theme_is_dark = False

# 统一字体与尺寸，提升不同弹窗间的一致性
FONT_TITLE = 24
FONT_SUBTITLE = 15
BUTTON_HEIGHT = 44


def animate_minimize(widget: QWidget, duration: int = 280):
    """先执行收起动画，再最小化窗口，避免突兀跳变。"""
    try:
        if widget.isMinimized() or not widget.isVisible():
            widget.showMinimized()
            return
        duration = max(220, duration + 80)
        start = widget.geometry()
        end = QRect(
            start.x() + start.width() // 2,
            start.y() + start.height() // 2,
            max(1, start.width() // 8),
            max(1, start.height() // 10),
        )

        geo_anim = QPropertyAnimation(widget, b"geometry")
        geo_anim.setDuration(duration)
        geo_anim.setStartValue(start)
        geo_anim.setEndValue(end)
        geo_anim.setEasingCurve(QEasingCurve.Type.InCubic)

        opacity_anim = QPropertyAnimation(widget, b"windowOpacity")
        opacity_anim.setDuration(duration)
        opacity_anim.setStartValue(1.0)
        opacity_anim.setEndValue(0.12)
        opacity_anim.setEasingCurve(QEasingCurve.Type.InCubic)

        group = QParallelAnimationGroup(widget)
        group.addAnimation(geo_anim)
        group.addAnimation(opacity_anim)

        def _finish_minimize():
            try:
                widget.showMinimized()
            finally:
                widget.setWindowOpacity(1.0)

        group.finished.connect(_finish_minimize)
        widget._minimize_anim = group
        group.start()
    except Exception as exc:
        logging.exception(f"最小化动画失败，回退系统最小化: {exc}")
        widget.showMinimized()


def toggle_theme():
    global _current_theme_is_dark
    _current_theme_is_dark = not _current_theme_is_dark


def get_current_theme() -> dict:
    return DARK_THEME if _current_theme_is_dark else LIGHT_THEME


def apply_theme(widget: QWidget):
    """对外保持原接口：触发组件重新套用样式。"""
    try:
        if hasattr(widget, "init_style"):
            widget.init_style()
        widget.update()
    except Exception as exc:
        logging.exception(f"应用主题失败: {exc}")


# ==================== 图标加载支持（SVG/PNG） ====================
def _resource_candidates(icon_name: str) -> list[str]:
    """
    图标资源搜索路径：
    1. app/ui/assets/icons/window_controls
    2. app/ui/assets/icons/custom
    3. 根目录 app.ico / 打包目录资源
    """
    try:
        base_dir = sys._MEIPASS
    except Exception:
        base_dir = os.path.dirname(os.path.abspath(__file__))

    return [
        os.path.join(base_dir, "app", "ui", "assets", "icons", "window_controls", icon_name),
        os.path.join(base_dir, "app", "ui", "assets", "icons", "custom", icon_name),
        os.path.join(base_dir, icon_name),
    ]


def get_app_icon_path() -> str:
    for p in _resource_candidates("app.ico"):
        if os.path.exists(p):
            return p
    return ""


def load_local_icon(icon_basename: str) -> QIcon:
    """优先加载 SVG/PNG 本地图标，找不到则返回空图标。"""
    try:
        for ext in (".svg", ".png", ".ico"):
            for p in _resource_candidates(icon_basename + ext):
                if os.path.exists(p):
                    return QIcon(p)
    except Exception as exc:
        logging.exception(f"加载本地图标失败: {icon_basename}, err={exc}")
    return QIcon()


class GlassTitleButton(QPushButton):
    def __init__(self, text_fallback: str, icon_basename: str, tip: str):
        super().__init__(text_fallback)
        self.setFixedSize(34, 34)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip(tip)
        self.setObjectName(f"titleBtn_{icon_basename}")
        icon = load_local_icon(icon_basename)
        if not icon.isNull():
            self.setIcon(icon)
            self.setIconSize(QSize(14, 14))
            self.setText("")
        else:
            self.setStyleSheet("font-size: 14px; font-weight: 900;")


class FramelessGlassWindow(QWidget):
    """
    无边框玻璃窗口基类：
    1. 顶部自定义最小化/最大化/关闭按钮。
    2. 重写鼠标事件实现窗口拖拽移动。
    3. 透明背景 + 玻璃卡片容器。
    """

    def __init__(
        self,
        allow_maximize: bool = True,
        stay_on_top: bool = False,
        tool_window: bool = False,
        show_window_controls: bool = True,
    ):
        super().__init__()
        self.allow_maximize = allow_maximize
        self.stay_on_top = stay_on_top
        self.tool_window = tool_window
        self.show_window_controls = show_window_controls
        self._embedded_mode = False
        self._dragging = False
        self._drag_offset = QPoint()
        self._build_shell()

    def set_embedded_mode(self, embedded: bool):
        self._embedded_mode = embedded

    def _build_shell(self):
        try:
            app_icon = get_app_icon_path()
            if app_icon:
                self.setWindowIcon(QIcon(app_icon))

            flags = Qt.WindowType.FramelessWindowHint
            flags |= Qt.WindowType.Tool if self.tool_window else Qt.WindowType.Window
            if self.stay_on_top:
                flags |= Qt.WindowType.WindowStaysOnTopHint
            self.setWindowFlags(flags)
            self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)

            root = QVBoxLayout(self)
            root.setContentsMargins(12, 12, 12, 12)
            root.setSpacing(0)

            # 玻璃容器
            self.glass_card = QFrame()
            self.glass_card.setObjectName("glassCard")
            card_layout = QVBoxLayout(self.glass_card)
            card_layout.setContentsMargins(12, 10, 12, 12)
            card_layout.setSpacing(10)

            # 顶部标题栏
            self.title_bar = QFrame()
            self.title_bar.setObjectName("titleBar")
            title_layout = QHBoxLayout(self.title_bar)
            title_layout.setContentsMargins(4, 0, 4, 0)
            title_layout.setSpacing(6)

            self.lbl_window_title = QLabel("Autosorter")
            self.lbl_window_title.setObjectName("windowTitle")

            title_layout.addWidget(self.lbl_window_title)
            title_layout.addStretch(1)

            self.btn_min = GlassTitleButton("－", "minimize", "最小化")
            self.btn_max = GlassTitleButton("□", "maximize", "最大化/还原")
            self.btn_close = GlassTitleButton("✕", "close", "关闭")

            self.btn_min.clicked.connect(lambda: animate_minimize(self))
            self.btn_max.clicked.connect(self._toggle_max_restore)
            self.btn_close.clicked.connect(self.close)

            if not self.show_window_controls:
                self.btn_min.hide()
                self.btn_max.hide()
                self.btn_close.hide()

            if not self.allow_maximize:
                self.btn_max.hide()

            title_layout.addWidget(self.btn_min)
            title_layout.addWidget(self.btn_max)
            title_layout.addWidget(self.btn_close)

            # 轻量 blur 装饰层，增强毛玻璃质感
            self.blur_deco = QFrame()
            self.blur_deco.setObjectName("blurDeco")
            self.blur_deco.setFixedHeight(26)
            blur_effect = QGraphicsBlurEffect(self.blur_deco)
            blur_effect.setBlurRadius(16)
            self.blur_deco.setGraphicsEffect(blur_effect)

            self.content = QFrame()
            self.content.setObjectName("content")
            self.content_layout = QVBoxLayout(self.content)
            self.content_layout.setContentsMargins(4, 4, 4, 4)
            self.content_layout.setSpacing(10)

            card_layout.addWidget(self.title_bar)
            card_layout.addWidget(self.blur_deco)
            card_layout.addWidget(self.content)
            root.addWidget(self.glass_card)
        except Exception as exc:
            logging.exception(f"初始化无边框玻璃窗口失败: {exc}")

    def _toggle_max_restore(self):
        try:
            if self.isMaximized():
                self.showNormal()
            else:
                self.showMaximized()
        except Exception as exc:
            logging.exception(f"切换最大化失败: {exc}")

    def mousePressEvent(self, event):
        """按下时记录相对偏移，后续 move 事件基于偏移拖拽窗口。"""
        try:
            if self._embedded_mode:
                super().mousePressEvent(event)
                return
            if event.button() == Qt.MouseButton.LeftButton:
                title_rect = self.title_bar.geometry()
                pos = event.position().toPoint()
                if title_rect.contains(pos):
                    self._dragging = True
                    self._drag_offset = pos
            super().mousePressEvent(event)
        except Exception as exc:
            logging.exception(f"mousePressEvent 异常: {exc}")

    def mouseMoveEvent(self, event):
        try:
            if self._embedded_mode:
                super().mouseMoveEvent(event)
                return
            if self._dragging and event.buttons() & Qt.MouseButton.LeftButton and not self.isMaximized():
                global_pos = event.globalPosition().toPoint()
                self.move(global_pos - self._drag_offset)
            super().mouseMoveEvent(event)
        except Exception as exc:
            logging.exception(f"mouseMoveEvent 异常: {exc}")

    def mouseReleaseEvent(self, event):
        try:
            self._dragging = False
            super().mouseReleaseEvent(event)
        except Exception as exc:
            logging.exception(f"mouseReleaseEvent 异常: {exc}")


def _build_glass_qss(theme: dict) -> str:
    return f"""
        #glassCard {{
            background-color: {theme['panel_bg']};
            border: 1px solid {theme['border_color']};
            border-radius: 18px;
        }}
        #titleBar {{
            background: transparent;
            border: none;
        }}
        #windowTitle {{
            color: {theme['text_color']};
            font-size: 13px;
            font-weight: 700;
            padding-left: 6px;
            background: transparent;
            border: none;
        }}
        #blurDeco {{
            background: {theme['bg_color']};
            border-radius: 10px;
            border: 1px solid {theme['glass_edge']};
        }}
        QLabel {{
            color: {theme['text_color']};
            background: transparent;
            border: none;
            font-family: "Microsoft YaHei", "Segoe UI";
        }}
        QPushButton {{
            background: {theme['btn_bg']};
            border: 1px solid {theme['border_color']};
            border-radius: 10px;
            color: {theme['btn_text']};
            padding: 10px 12px;
            font-size: 15px;
            font-weight: 700;
            font-family: "Microsoft YaHei", "Segoe UI";
        }}
        QPushButton:hover {{
            background: {theme['btn_hover']};
        }}
        QPushButton#titleBtn_minimize,
        QPushButton#titleBtn_maximize,
        QPushButton#titleBtn_close {{
            min-width: 34px;
            max-width: 34px;
            min-height: 34px;
            max-height: 34px;
            border-radius: 17px;
            background: rgba(255, 255, 255, 0.20);
            color: {theme['text_color']};
            padding: 0px;
            font-size: 15px;
            font-weight: 900;
        }}
        QPushButton#titleBtn_close {{
            background: rgba(229, 72, 77, 0.78);
            color: #FFFFFF;
            border: none;
        }}
        QPushButton#titleBtn_minimize:hover,
        QPushButton#titleBtn_maximize:hover {{
            background: rgba(255, 255, 255, 0.34);
        }}
        QPushButton#titleBtn_close:hover {{
            background: rgba(229, 72, 77, 0.95);
        }}
        QListWidget {{
            background: {theme['list_bg']};
            border: 1px solid {theme['border_color']};
            border-radius: 12px;
            color: {theme['text_color']};
            padding: 4px;
            outline: none;
        }}
        QListWidget::item {{
            border-radius: 8px;
            padding: 8px;
            margin: 2px 0;
        }}
        QListWidget::item:hover {{
            background: {theme['list_hover']};
        }}
        QListWidget::item:selected {{
            background: {theme['list_select']};
        }}
        QLineEdit, QComboBox {{
            background: {theme['list_bg']};
            border: 1px solid {theme['border_color']};
            border-radius: 10px;
            color: {theme['text_color']};
            padding: 6px 10px;
            font-size: 13px;
            selection-background-color: {theme['list_select']};
        }}
        QComboBox::drop-down {{
            border: none;
            width: 22px;
            background: transparent;
        }}
    """


class ScanResultDialog(FramelessGlassWindow):
    sig_process_all = pyqtSignal(list, str)
    sig_delete_files = pyqtSignal(list)
    sig_process_by_recommendation = pyqtSignal(list)

    def __init__(self, found_files: list[str], source_info: str = "默认监控目录"):
        super().__init__(allow_maximize=True, stay_on_top=False, tool_window=False, show_window_controls=True)
        self.found_files = list(found_files)
        self.source_info = source_info
        self._is_syncing = False
        self._checked_state: dict[str, bool] = {p: True for p in self.found_files}
        self._build_ui()
        self.init_style()
        self.populate_grouped_list()

    def _build_ui(self):
        try:
            theme = get_current_theme()
            self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
            self.setWindowTitle("Autosorter - 扫描结果")
            self.lbl_window_title.setText("Autosorter - 扫描结果")

            self.glass_card.setStyleSheet(
                f"#glassCard{{background:{theme['panel_bg']}; border:1px solid {theme['border_color']}; border-radius:18px;}}"
            )
            self.content_layout.setContentsMargins(16, 14, 16, 14)
            self.content_layout.setSpacing(10)

            self.resize(760, 620)
            self.setMinimumSize(640, 500)

            self.lbl_title = QLabel(f"发现 {len(self.found_files)} 个可整理文件")
            self.lbl_title.setStyleSheet(f"font-size: {FONT_TITLE}px; font-weight: 900;")
            self.content_layout.addWidget(self.lbl_title)

            top_actions = QHBoxLayout()
            self.lbl_source = QLabel(f"扫描源：{self.source_info}")
            self.lbl_source.setStyleSheet(f"font-size: {FONT_SUBTITLE}px; color: {theme['muted_text']};")
            self.combo_group_filter = QComboBox()
            self.combo_group_filter.addItem("全部大类", "all")
            self.combo_group_filter.currentIndexChanged.connect(self.on_group_filter_changed)
            self._apply_group_filter_popup_theme(theme)
            self.search_input = QLineEdit()
            self.search_input.setPlaceholderText("搜索文件名或路径（实时筛选）")
            self.search_input.setClearButtonEnabled(True)
            self.search_input.textChanged.connect(self.on_search_text_changed)
            self.btn_check_all = QPushButton("全选")
            self.btn_uncheck_all = QPushButton("全不选")
            self.combo_group_filter.setFixedHeight(36)
            self.combo_group_filter.setMinimumWidth(130)
            self.search_input.setFixedHeight(36)
            self.btn_check_all.setFixedHeight(36)
            self.btn_uncheck_all.setFixedHeight(36)
            self.btn_check_all.clicked.connect(lambda: self.set_all_checked(True))
            self.btn_uncheck_all.clicked.connect(lambda: self.set_all_checked(False))
            top_actions.addWidget(self.lbl_source)
            top_actions.addWidget(self.combo_group_filter)
            top_actions.addWidget(self.search_input, 1)
            top_actions.addWidget(self.btn_check_all)
            top_actions.addWidget(self.btn_uncheck_all)
            self.content_layout.addLayout(top_actions)

            self.list_widget = QListWidget()
            self.list_widget.itemChanged.connect(self.on_item_changed)
            self.list_widget.itemClicked.connect(self.on_item_clicked_toggle)
            self.list_widget.itemDoubleClicked.connect(self.on_double_click_rename)
            self.list_widget.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
            self.list_widget.customContextMenuRequested.connect(self.show_context_menu)
            self.content_layout.addWidget(self.list_widget)

            btn_row = QHBoxLayout()
            self.btn_process = QPushButton("处理已勾选文件")
            self.btn_process_by_rec = QPushButton("按扩展名自动归类")
            self.btn_delete_selected = QPushButton("一键删除已选")
            self.btn_cancel = QPushButton("关闭")
            self.btn_process.setFixedHeight(BUTTON_HEIGHT)
            self.btn_process_by_rec.setFixedHeight(BUTTON_HEIGHT)
            self.btn_delete_selected.setFixedHeight(BUTTON_HEIGHT)
            self.btn_cancel.setFixedHeight(BUTTON_HEIGHT)
            self.btn_process.clicked.connect(self.on_process)
            self.btn_process_by_rec.clicked.connect(self.on_process_by_recommendation)
            self.btn_delete_selected.clicked.connect(self.on_delete_selected)
            self.btn_cancel.clicked.connect(self.close)
            btn_row.addWidget(self.btn_process)
            btn_row.addWidget(self.btn_process_by_rec)
            btn_row.addWidget(self.btn_delete_selected)
            btn_row.addWidget(self.btn_cancel)
            self.content_layout.addLayout(btn_row)

            self._center_on_screen()
            self._refresh_group_filter_options()
        except Exception as exc:
            logging.exception(f"初始化扫描窗口失败: {exc}")

    def set_embedded_mode(self, embedded: bool):
        super().set_embedded_mode(embedded)
        if embedded:
            self.setMinimumSize(0, 0)
            self.setMaximumSize(16777215, 16777215)
            self.resize(900, 620)
            if hasattr(self, "title_bar"):
                self.title_bar.setVisible(False)
            if hasattr(self, "blur_deco"):
                self.blur_deco.setVisible(False)
            if hasattr(self, "btn_cancel"):
                self.btn_cancel.setVisible(False)
            if hasattr(self, "content_layout"):
                self.content_layout.setContentsMargins(10, 8, 10, 8)
                self.content_layout.setSpacing(8)
        else:
            self.setMaximumSize(16777215, 16777215)
            self.setMinimumSize(640, 500)
            self.resize(760, 620)
            if hasattr(self, "title_bar"):
                self.title_bar.setVisible(True)
            if hasattr(self, "blur_deco"):
                self.blur_deco.setVisible(True)
            if hasattr(self, "btn_cancel"):
                self.btn_cancel.setVisible(True)
            if hasattr(self, "content_layout"):
                self.content_layout.setContentsMargins(16, 14, 16, 14)
                self.content_layout.setSpacing(10)

    def init_style(self):
        try:
            theme = get_current_theme()
            self.setStyleSheet(_build_glass_qss(theme))
            self._apply_group_filter_popup_theme(theme)
            if hasattr(self, "glass_card") and self.glass_card:
                self.glass_card.setStyleSheet(
                    f"""
                    #glassCard {{
                        background: {theme.get('panel_bg', theme['bg_color'])};
                        border: 1px solid {theme['border_color']};
                        border-radius: 22px;
                    }}
                    """
                )
        except Exception as exc:
            logging.exception(f"扫描窗口样式初始化失败: {exc}")

    def _apply_group_filter_popup_theme(self, theme: dict):
        """确保“大类筛选”下拉弹层在浅/深色切换时同步更新。"""
        try:
            if not hasattr(self, "combo_group_filter") or not self.combo_group_filter:
                return
            self.combo_group_filter.view().setStyleSheet(
                f"""
                QAbstractItemView {{
                    background: {theme['list_bg']};
                    color: {theme['text_color']};
                    border: 1px solid {theme['border_color']};
                    selection-background-color: {theme['list_select']};
                    selection-color: {theme['text_color']};
                    outline: none;
                }}
                """
            )
        except Exception as exc:
            logging.exception(f"更新大类筛选弹层样式失败: {exc}")

    def _center_on_screen(self):
        try:
            screen_geo = QGuiApplication.primaryScreen().availableGeometry()
            x = (screen_geo.width() - self.width()) // 2
            y = (screen_geo.height() - self.height()) // 2
            self.move(x, y)
        except Exception as exc:
            logging.exception(f"扫描窗口居中失败: {exc}")

    def populate_grouped_list(self):
        try:
            self.list_widget.clear()
            groups: dict[str, list[str]] = {}
            for path in self._get_filtered_files():
                _, ext = os.path.splitext(path)
                grp = ext[1:].upper() if ext else "无后缀"
                groups.setdefault(grp, []).append(path)

            theme = get_current_theme()
            for grp, files in sorted(groups.items(), key=lambda kv: (kv[0] == "无后缀", kv[0])):
                files_sorted = sorted(files, key=self._file_initial_sort_key)
                header = QListWidgetItem(f"{grp}（{len(files)}）")
                header.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsUserCheckable)
                header.setCheckState(Qt.CheckState.Checked)
                fnt = QFont()
                fnt.setBold(True)
                header.setFont(fnt)
                header.setBackground(QColor(theme["list_select"]))
                self.list_widget.addItem(header)

                for fp in files_sorted:
                    it = QListWidgetItem(f"    {os.path.basename(fp)}")
                    it.setData(Qt.ItemDataRole.UserRole, fp)
                    it.setFlags(
                        Qt.ItemFlag.ItemIsEnabled
                        | Qt.ItemFlag.ItemIsUserCheckable
                        | Qt.ItemFlag.ItemIsSelectable
                    )
                    checked = self._checked_state.get(fp, True)
                    it.setCheckState(Qt.CheckState.Checked if checked else Qt.CheckState.Unchecked)
                    it.setToolTip(fp)
                    self.list_widget.addItem(it)
        except Exception as exc:
            logging.exception(f"填充扫描列表失败: {exc}")

    def _name_initial(self, file_name: str) -> str:
        name = (file_name or "").strip()
        if not name:
            return "#"
        first = name[0]
        if first.isdigit():
            return first
        upper = first.upper()
        if "A" <= upper <= "Z":
            return upper
        if "\u4e00" <= first <= "\u9fff":
            return self._chinese_pinyin_initial(first)
        return "#"

    def _chinese_pinyin_initial(self, ch: str) -> str:
        """使用 GBK 区位近似映射中文拼音首字母，避免新增运行时依赖。"""
        try:
            gbk = ch.encode("gbk")
            if len(gbk) < 2:
                return "#"
            code = gbk[0] * 256 + gbk[1] - 65536
        except Exception:
            return "#"

        boundaries = [
            (-20319, "A"), (-20284, "B"), (-19776, "C"), (-19219, "D"),
            (-18711, "E"), (-18527, "F"), (-18240, "G"), (-17923, "H"),
            (-17418, "J"), (-16475, "K"), (-16213, "L"), (-15641, "M"),
            (-15166, "N"), (-14923, "O"), (-14915, "P"), (-14631, "Q"),
            (-14150, "R"), (-14091, "S"), (-13319, "T"), (-12839, "W"),
            (-12557, "X"), (-11848, "Y"), (-11056, "Z"),
        ]
        result = "#"
        for threshold, initial in boundaries:
            if code >= threshold:
                result = initial
            else:
                break
        return result

    def _file_initial_sort_key(self, file_path: str) -> tuple:
        name = os.path.basename(file_path or "")
        initial = self._name_initial(name)
        return (initial == "#", initial, name.casefold())

    def _group_name_for_path(self, file_path: str) -> str:
        _, ext = os.path.splitext(file_path or "")
        return ext[1:].upper() if ext else "无后缀"

    def _refresh_group_filter_options(self):
        if not hasattr(self, "combo_group_filter"):
            return
        current = self.combo_group_filter.currentData() or "all"
        groups = sorted({self._group_name_for_path(p) for p in self.found_files})
        self.combo_group_filter.blockSignals(True)
        self.combo_group_filter.clear()
        self.combo_group_filter.addItem("全部大类", "all")
        for grp in groups:
            self.combo_group_filter.addItem(grp, grp)
        idx = self.combo_group_filter.findData(current)
        self.combo_group_filter.setCurrentIndex(idx if idx >= 0 else 0)
        self.combo_group_filter.blockSignals(False)

    def _get_filtered_files(self) -> list[str]:
        selected_group = (
            (self.combo_group_filter.currentData() if hasattr(self, "combo_group_filter") else "all")
            or "all"
        )
        keyword = self.search_input.text().strip().lower() if hasattr(self, "search_input") else ""
        filtered = list(self.found_files)
        if selected_group != "all":
            filtered = [p for p in filtered if self._group_name_for_path(p) == selected_group]
        if not keyword:
            return filtered
        return [p for p in filtered if keyword in os.path.basename(p).lower() or keyword in p.lower()]

    def on_search_text_changed(self, _text: str):
        self.populate_grouped_list()

    def on_group_filter_changed(self, _index: int):
        self.populate_grouped_list()

    def on_item_changed(self, item):
        try:
            if self._is_syncing:
                return
            file_path = item.data(Qt.ItemDataRole.UserRole)
            if file_path:
                self._checked_state[file_path] = item.checkState() == Qt.CheckState.Checked
                return

            self._is_syncing = True
            row = self.list_widget.row(item)
            state = item.checkState()
            for idx in range(row + 1, self.list_widget.count()):
                child = self.list_widget.item(idx)
                if not child.data(Qt.ItemDataRole.UserRole):
                    break
                child.setCheckState(state)
        except Exception as exc:
            logging.exception(f"同步勾选状态失败: {exc}")
        finally:
            self._is_syncing = False

    def on_item_clicked_toggle(self, item):
        """支持点击整行就切换勾选，不必只点复选框。"""
        try:
            if self._is_syncing or not item:
                return
            if not (item.flags() & Qt.ItemFlag.ItemIsUserCheckable):
                return
            self._is_syncing = True
            new_state = Qt.CheckState.Unchecked if item.checkState() == Qt.CheckState.Checked else Qt.CheckState.Checked
            item.setCheckState(new_state)

            # 大类（分组头）切换时，联动子项
            if not item.data(Qt.ItemDataRole.UserRole):
                row = self.list_widget.row(item)
                for idx in range(row + 1, self.list_widget.count()):
                    child = self.list_widget.item(idx)
                    if not child.data(Qt.ItemDataRole.UserRole):
                        break
                    child.setCheckState(new_state)
        except Exception as exc:
            logging.exception(f"点击整行切换勾选失败: {exc}")
        finally:
            self._is_syncing = False

    def set_all_checked(self, checked: bool):
        try:
            self._is_syncing = True
            state = Qt.CheckState.Checked if checked else Qt.CheckState.Unchecked
            for i in range(self.list_widget.count()):
                it = self.list_widget.item(i)
                if it and (it.flags() & Qt.ItemFlag.ItemIsUserCheckable):
                    it.setCheckState(state)
                    p = it.data(Qt.ItemDataRole.UserRole)
                    if p:
                        self._checked_state[p] = checked
        finally:
            self._is_syncing = False

    def _get_current_file_item(self, pos=None):
        try:
            item = self.list_widget.itemAt(pos) if pos is not None else self.list_widget.currentItem()
            if item is None:
                return None
            if not item.data(Qt.ItemDataRole.UserRole):
                return None
            return item
        except Exception as exc:
            logging.exception(f"获取当前文件项失败: {exc}")
            return None

    def show_context_menu(self, pos):
        try:
            item = self._get_current_file_item(pos)
            if item is None:
                return

            from PyQt6.QtWidgets import QMenu

            menu = QMenu(self)
            menu.addAction("✏️ 重命名", lambda: self.do_rename(item))
            menu.addAction("🗑️ 移入回收站", lambda: self.do_delete(item))
            menu.exec(self.list_widget.mapToGlobal(pos))
        except Exception as exc:
            logging.exception(f"显示右键菜单失败: {exc}")

    def on_double_click_rename(self, item):
        try:
            if item and item.data(Qt.ItemDataRole.UserRole):
                self.do_rename(item)
        except Exception as exc:
            logging.exception(f"双击重命名触发失败: {exc}")

    def do_rename(self, item):
        try:
            old_path = item.data(Qt.ItemDataRole.UserRole)
            old_name = os.path.basename(old_path)
            base, ext = os.path.splitext(old_name)

            dlg = RenameFileDialog(base_name=base, suffix=ext, parent=self)
            if dlg.exec() != QDialog.DialogCode.Accepted:
                return

            new_base = dlg.value().strip()
            if not new_base or new_base == base:
                return

            new_path = os.path.join(os.path.dirname(old_path), new_base.strip() + ext)
            os.rename(old_path, new_path)
            item.setText(f"    {os.path.basename(new_path)}")
            item.setData(Qt.ItemDataRole.UserRole, new_path)
            item.setToolTip(new_path)
            old_checked = self._checked_state.pop(old_path, True)
            self._checked_state[new_path] = old_checked

            if old_path in self.found_files:
                idx = self.found_files.index(old_path)
                self.found_files[idx] = new_path

            from database import HabitDatabase

            HabitDatabase().record_operation(old_path, new_path, "rename")
        except Exception as exc:
            QMessageBox.warning(self, "重命名失败", str(exc))

    def do_delete(self, item):
        try:
            file_path = item.data(Qt.ItemDataRole.UserRole)
            file_name = os.path.basename(file_path)
            reply = QMessageBox.question(
                self,
                "确认删除",
                f"确认将《{file_name}》移入回收站？",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if reply != QMessageBox.StandardButton.Yes:
                return

            self.sig_delete_files.emit([file_path])
            row = self.list_widget.row(item)
            self.list_widget.takeItem(row)
            if file_path in self.found_files:
                self.found_files.remove(file_path)
            self._checked_state.pop(file_path, None)
            self.lbl_title.setText(f"发现 {len(self.found_files)} 个可整理文件")
            self._refresh_group_filter_options()
            self.populate_grouped_list()
        except Exception as exc:
            QMessageBox.warning(self, "删除失败", str(exc))

    def on_process(self):
        try:
            selected_files = []
            for i in range(self.list_widget.count()):
                item = self.list_widget.item(i)
                if not item:
                    continue
                if item.checkState() == Qt.CheckState.Checked:
                    p = item.data(Qt.ItemDataRole.UserRole)
                    if p:
                        selected_files.append(p)

            if not selected_files:
                self.close()
                return

            selected_dir = QFileDialog.getExistingDirectory(self, "选择目标文件夹", os.path.expanduser("~"))
            if selected_dir:
                self.sig_process_all.emit(selected_files, selected_dir)
                self.close()
        except Exception as exc:
            logging.exception(f"处理扫描文件失败: {exc}")

    def on_process_by_recommendation(self):
        try:
            selected_files = []
            for i in range(self.list_widget.count()):
                item = self.list_widget.item(i)
                if not item:
                    continue
                p = item.data(Qt.ItemDataRole.UserRole)
                if p and item.checkState() == Qt.CheckState.Checked:
                    selected_files.append(p)

            if not selected_files:
                QMessageBox.information(self, "提示", "请先勾选文件")
                return

            self.sig_process_by_recommendation.emit(selected_files)
            self.close()
        except Exception as exc:
            logging.exception(f"按扩展名自动归类失败: {exc}")

    def on_delete_selected(self):
        """一键把当前勾选文件移入回收站。"""
        try:
            selected_items = []
            selected_paths = []
            for i in range(self.list_widget.count()):
                item = self.list_widget.item(i)
                if not item:
                    continue
                path = item.data(Qt.ItemDataRole.UserRole)
                if path and item.checkState() == Qt.CheckState.Checked:
                    selected_items.append(item)
                    selected_paths.append(path)

            if not selected_paths:
                QMessageBox.information(self, "提示", "没有勾选可删除文件")
                return

            reply = QMessageBox.question(
                self,
                "确认删除",
                f"确认将 {len(selected_paths)} 个文件移入回收站吗？",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if reply != QMessageBox.StandardButton.Yes:
                return

            deleted = len(selected_paths)
            self.sig_delete_files.emit(selected_paths)

            if deleted > 0:
                self.found_files = [p for p in self.found_files if p not in selected_paths]
                for p in selected_paths:
                    self._checked_state.pop(p, None)
                self.lbl_title.setText(f"发现 {len(self.found_files)} 个可整理文件")
                self._refresh_group_filter_options()
                self.populate_grouped_list()
                QMessageBox.information(self, "完成", f"已删除 {deleted} 个文件（可撤销）")
            else:
                QMessageBox.warning(self, "删除失败", "没有成功删除任何文件，可能文件被占用或已不存在")
        except Exception as exc:
            logging.exception(f"一键删除已选失败: {exc}")


class ToastNotification(FramelessGlassWindow):
    """
    业务提示卡片（颜值核心）：
    - 无边框 + 透明背景 + 玻璃拟态
    - 顶部三控制按钮 + 可拖拽
    - 四个核心业务按钮
    """

    sig_move_to_rec = pyqtSignal(list, str)
    sig_move_to_new = pyqtSignal(list, str)
    sig_ignore = pyqtSignal()
    sig_delete = pyqtSignal(list)
    sig_llm_request = pyqtSignal(str)

    def __init__(self, file_names: list[str], rec_name: str, rec_path: str):
        super().__init__(allow_maximize=False, stay_on_top=True, tool_window=True, show_window_controls=False)
        self.file_names = list(file_names)
        self.rec_name = rec_name
        self.rec_path = rec_path
        self.llm_suggested = False
        self._build_ui()
        self.init_style()

        self.auto_close_timer = QTimer(self)
        self.auto_close_timer.setSingleShot(True)
        self.auto_close_timer.setInterval(20000)
        self.auto_close_timer.timeout.connect(self._on_timeout)
        self.auto_close_timer.start()

    def _build_ui(self):
        try:
            self.lbl_window_title.setText("Autosorter - 智能建议")
            self.setFixedSize(500, 390)

            if len(self.file_names) > 1:
                title = f"捕获到 {len(self.file_names)} 个新文件"
            else:
                title = f"发现新文件：{os.path.basename(self.file_names[0])}"

            self.lbl_title = QLabel(title)
            self.lbl_title.setWordWrap(True)
            self.lbl_title.setStyleSheet(f"font-size: {FONT_TITLE}px; font-weight: 900;")

            self.lbl_sub = QLabel(f"建议归档至：{self.rec_name}")
            self.lbl_sub.setWordWrap(True)
            self.lbl_sub.setStyleSheet(f"font-size: {FONT_SUBTITLE}px;")

            self.btn_llm = QPushButton("LLM 推荐归类")
            self.btn_manual = QPushButton("手动选文件夹")
            self.btn_delete = QPushButton("一键删除")
            self.btn_ignore = QPushButton("暂不处理（忽略）")
            self.btn_llm.setFixedHeight(BUTTON_HEIGHT)
            self.btn_manual.setFixedHeight(BUTTON_HEIGHT)
            self.btn_delete.setFixedHeight(BUTTON_HEIGHT)
            self.btn_ignore.setFixedHeight(BUTTON_HEIGHT)

            self.btn_llm.clicked.connect(self.on_llm_clicked)
            self.btn_manual.clicked.connect(self.on_manual_clicked)
            self.btn_delete.clicked.connect(self.on_delete_clicked)
            self.btn_ignore.clicked.connect(self.on_ignore_clicked)

            self.content_layout.addWidget(self.lbl_title)
            self.content_layout.addWidget(self.lbl_sub)
            self.content_layout.addSpacing(6)
            self.content_layout.addWidget(self.btn_llm)
            self.content_layout.addWidget(self.btn_manual)
            self.content_layout.addWidget(self.btn_delete)
            self.content_layout.addWidget(self.btn_ignore)
        except Exception as exc:
            logging.exception(f"初始化提示卡片失败: {exc}")

    def _existing_files(self) -> list[str]:
        return [p for p in self.file_names if p and os.path.exists(p)]

    def init_style(self):
        try:
            theme = get_current_theme()
            self.setStyleSheet(_build_glass_qss(theme))
            self.setWindowOpacity(1.0)
            self.lbl_title.setStyleSheet(f"font-size: {FONT_TITLE}px; font-weight: 900; color: {theme['accent']};")
            self.lbl_sub.setStyleSheet(f"font-size: {FONT_SUBTITLE}px; color: {theme['muted_text']};")
            self.glass_card.setStyleSheet(
                f"#glassCard{{background:{theme['panel_bg']}; border:1px solid {theme['border_color']}; border-radius:18px;}}"
            )
            self.blur_deco.hide()
            self.btn_delete.setStyleSheet(
                f"QPushButton{{background:{theme['danger']}; color:#FFFFFF; border:1px solid {theme['danger']}; border-radius:10px; padding:10px 12px; font-weight:800;}}"
                f"QPushButton:hover{{background:{theme['danger']}; opacity:0.9;}}"
            )
        except Exception as exc:
            logging.exception(f"提示卡片样式初始化失败: {exc}")

    def showEvent(self, event):
        super().showEvent(event)
        self.start_animation()

    def start_animation(self):
        try:
            screen_geo = QGuiApplication.primaryScreen().availableGeometry()
            margin = 26
            target_x = screen_geo.width() - self.width() - margin
            target_y = screen_geo.height() - self.height() - margin
            start_y = screen_geo.height()

            self.setGeometry(target_x, start_y, self.width(), self.height())
            self.animation = QPropertyAnimation(self, b"geometry")
            self.animation.setDuration(420)
            self.animation.setStartValue(QRect(target_x, start_y, self.width(), self.height()))
            self.animation.setEndValue(QRect(target_x, target_y, self.width(), self.height()))
            self.animation.setEasingCurve(QEasingCurve.Type.OutCubic)
            self.animation.start()
        except Exception as exc:
            logging.exception(f"弹窗动画失败: {exc}")

    def on_llm_clicked(self):
        try:
            if self.llm_suggested:
                files = self._existing_files()
                if not files:
                    self.lbl_sub.setText("文件已不存在，可能已被移动或删除")
                    self.close_with_animation()
                    return
                self.sig_move_to_rec.emit(files, self.rec_path)
                self.close_with_animation()
                return

            # 第一次点击：触发 LLM 请求，不立即执行移动
            files = self._existing_files()
            seed_file = files[0] if files else ""
            if not seed_file:
                self.lbl_sub.setText("文件已不存在，无法请求推荐")
                self.close_with_animation()
                return
            self.auto_close_timer.stop()
            self.btn_llm.setText("⏳ 正在请求 AI 推荐...")
            self.btn_llm.setEnabled(False)
            self.lbl_sub.setText("正在连接模型服务，请稍候...")
            self.sig_llm_request.emit(seed_file)
        except Exception as exc:
            logging.exception(f"LLM 推荐处理失败: {exc}")

    def on_manual_clicked(self):
        try:
            files = self._existing_files()
            if not files:
                self.lbl_sub.setText("文件已不存在，可能已被移动或删除")
                self.close_with_animation()
                return
            self.auto_close_timer.stop()
            selected_dir = QFileDialog.getExistingDirectory(self, "选择目标文件夹", os.path.expanduser("~"))
            if selected_dir:
                self.sig_move_to_new.emit(files, selected_dir)
                self.close_with_animation()
            else:
                self.auto_close_timer.start()
        except Exception as exc:
            logging.exception(f"手动选择文件夹失败: {exc}")

    def on_delete_clicked(self):
        """发送删除指令，由主流程调用执行层进行回收站删除与历史记录。"""
        try:
            files = self._existing_files()
            if not files:
                self.lbl_sub.setText("文件已不存在，可能已被移动或删除")
                self.close_with_animation()
                return
            self.btn_delete.setEnabled(False)
            self.btn_delete.setText("正在删除...")
            self.sig_delete.emit(files)
            self.close_with_animation()
        except Exception as exc:
            logging.exception(f"一键删除失败: {exc}")

    def update_recommendation(self, rec_name: str, rec_path: str, source: str = ""):
        """供异步 LLM 回填建议：更新卡片展示与执行目标。"""
        try:
            if not rec_name or not rec_path:
                return
            self.rec_name = rec_name
            self.rec_path = rec_path
            self.llm_suggested = True
            suffix = f"（{source}）" if source else ""
            self.lbl_sub.setText(f"建议归档至：{self.rec_name}{suffix}")
            self.btn_llm.setEnabled(True)
            self.btn_llm.setText(f"✅ 确认归类到 [{self.rec_name}]")
        except Exception as exc:
            logging.exception(f"回填推荐失败: {exc}")

    def mark_llm_request_failed(self, message: str = "LLM 请求失败，请稍后重试"):
        try:
            self.btn_llm.setEnabled(True)
            self.btn_llm.setText("LLM 推荐归类")
            self.lbl_sub.setText(message)
            self.auto_close_timer.start()
        except Exception as exc:
            logging.exception(f"设置 LLM 失败提示失败: {exc}")

    def _on_timeout(self):
        self.on_ignore_clicked()

    def on_ignore_clicked(self):
        try:
            self.sig_ignore.emit()
            self.close_with_animation()
        except Exception as exc:
            logging.exception(f"忽略操作失败: {exc}")

    def close_with_animation(self):
        try:
            self.fade_anim = QPropertyAnimation(self, b"windowOpacity")
            self.fade_anim.setDuration(260)
            self.fade_anim.setStartValue(1.0)
            self.fade_anim.setEndValue(0.0)
            self.fade_anim.finished.connect(self.close)
            self.fade_anim.start()
        except Exception as exc:
            logging.exception(f"关闭动画失败: {exc}")
            self.close()


class SuccessToast(FramelessGlassWindow):
    sig_undo = pyqtSignal()

    def __init__(self):
        super().__init__(allow_maximize=False, stay_on_top=True, tool_window=True, show_window_controls=False)
        self._build_ui()
        self.init_style()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.close_with_animation)
        self.timer.start(8000)

    def _build_ui(self):
        try:
            self.lbl_window_title.setText("Autosorter - 成功")
            self.setFixedSize(420, 150)
            self.blur_deco.hide()

            row = QHBoxLayout()
            row.setContentsMargins(8, 8, 8, 8)
            row.setSpacing(14)
            self.lbl = QLabel("已完成归档")
            self.lbl.setWordWrap(True)
            self.btn_undo = QPushButton("⏪ 撤销")
            self.btn_undo.setFixedHeight(40)
            self.btn_undo.setFixedWidth(130)
            self.btn_undo.clicked.connect(self.on_undo_clicked)
            row.addWidget(self.lbl)
            row.addStretch(1)
            row.addWidget(self.btn_undo)
            self.content_layout.addLayout(row)
        except Exception as exc:
            logging.exception(f"初始化成功提示失败: {exc}")

    def init_style(self):
        try:
            theme = get_current_theme()
            self.setStyleSheet(_build_glass_qss(theme))
            self.glass_card.setStyleSheet(
                f"#glassCard{{background:{theme['success_bg']}; border:1px solid {theme['success_border']}; border-radius:16px;}}"
            )
            self.lbl.setStyleSheet("font-size: 22px; font-weight: 900; color: #0F5132; line-height: 1.2;")
            self.btn_undo.setStyleSheet(
                "QPushButton{background: rgba(255,255,255,220); color:#123524; border:1px solid rgba(18,53,36,80); border-radius:10px; padding:8px 14px; font-weight:900;}"
                "QPushButton:hover{background: rgba(255,255,255,245);}"
            )
        except Exception as exc:
            logging.exception(f"成功提示样式初始化失败: {exc}")

    def showEvent(self, event):
        super().showEvent(event)
        try:
            screen_geo = QGuiApplication.primaryScreen().availableGeometry()
            margin = 26
            target_x = screen_geo.width() - self.width() - margin
            target_y = screen_geo.height() - self.height() - margin
            start_y = screen_geo.height()
            self.setGeometry(target_x, start_y, self.width(), self.height())

            self.animation = QPropertyAnimation(self, b"geometry")
            self.animation.setDuration(380)
            self.animation.setStartValue(QRect(target_x, start_y, self.width(), self.height()))
            self.animation.setEndValue(QRect(target_x, target_y, self.width(), self.height()))
            self.animation.setEasingCurve(QEasingCurve.Type.OutCubic)
            self.animation.start()
        except Exception as exc:
            logging.exception(f"成功提示动画失败: {exc}")

    def on_undo_clicked(self):
        try:
            self.sig_undo.emit()
            self.close_with_animation()
        except Exception as exc:
            logging.exception(f"撤销触发失败: {exc}")

    def close_with_animation(self):
        try:
            fade = QPropertyAnimation(self, b"windowOpacity")
            fade.setDuration(260)
            fade.setStartValue(1.0)
            fade.setEndValue(0.0)
            fade.finished.connect(self.close)
            fade.start()
            self._fade = fade
        except Exception as exc:
            logging.exception(f"成功提示关闭动画失败: {exc}")
            self.close()


class RenameFileDialog(QDialog):
    """重命名专用弹窗：明确保留后缀，降低误操作。"""

    def __init__(self, base_name: str, suffix: str, parent=None):
        super().__init__(parent)
        self._suffix = suffix
        self._build_ui(base_name)

    def _build_ui(self, base_name: str):
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.Dialog)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setFixedSize(430, 190)

        theme = get_current_theme()
        self.setStyleSheet(_build_glass_qss(theme))

        root = QVBoxLayout(self)
        root.setContentsMargins(12, 12, 12, 12)

        card = QFrame()
        card.setObjectName("glassCard")
        box = QVBoxLayout(card)
        box.setContentsMargins(16, 14, 16, 14)
        box.setSpacing(10)

        title = QLabel("重命名文件")
        title.setStyleSheet(f"font-size: 18px; font-weight: 900; color: {theme['accent']};")
        hint = QLabel(f"请输入新名称（后缀 {self._suffix} 将自动保留）")
        hint.setStyleSheet(f"color: {theme['muted_text']};")

        from PyQt6.QtWidgets import QLineEdit

        self.edit = QLineEdit(base_name)
        self.edit.selectAll()
        self.edit.setPlaceholderText("请输入新名称")

        btns = QHBoxLayout()
        btns.addStretch()
        btn_cancel = QPushButton("取消")
        btn_ok = QPushButton("确定")
        btn_ok.clicked.connect(self.accept)
        btn_cancel.clicked.connect(self.reject)
        btns.addWidget(btn_cancel)
        btns.addWidget(btn_ok)

        box.addWidget(title)
        box.addWidget(hint)
        box.addWidget(self.edit)
        box.addLayout(btns)
        root.addWidget(card)

    def value(self) -> str:
        return self.edit.text().strip()
