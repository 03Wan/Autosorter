import os
import threading
import ctypes
import ctypes.wintypes
from collections import defaultdict
from typing import Optional

from PyQt6.QtCore import Qt, QPoint, QSize, QFileInfo, QTimer, pyqtSignal
from PyQt6.QtGui import QIcon, QPixmap
from PyQt6.QtWidgets import (
    QApplication,
    QAbstractItemView,
    QComboBox,
    QCheckBox,
    QDialog,
    QFileDialog,
    QFileIconProvider,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMenu,
    QProgressBar,
    QPushButton,
    QSizePolicy,
    QStackedWidget,
    QStyle,
    QTableWidget,
    QTableWidgetItem,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

import ui as ui_module
from history_dialog import HistoryDialog
from settings_dialog import SettingsDialog
from automation_page import AutomationPage
from governance_page import GovernancePage
from design_system import FluentIconProvider, ThemeTokens, WindowsBackdropManager, global_stylesheet
from content_intelligence import ContentExtractorRegistry
from ui import get_app_icon_path, get_asset_path, themed_information


ROLE_PATH = int(Qt.ItemDataRole.UserRole)
ROLE_TARGET = ROLE_PATH + 1
ROLE_TARGET_NAME = ROLE_PATH + 2


def _path_is_within_roots(path: str, roots: list[str]) -> bool:
    """Return whether path belongs to one of roots, including the root itself."""
    try:
        normalized_path = os.path.normcase(os.path.abspath(path))
    except (OSError, TypeError, ValueError):
        return False
    for root in roots:
        try:
            normalized_root = os.path.normcase(os.path.abspath(root))
            if os.path.commonpath((normalized_path, normalized_root)) == normalized_root:
                return True
        except (OSError, TypeError, ValueError):
            continue
    return False


class ModernWorkspaceWindow(QDialog):
    """Autosorter 的主工作台：文件队列、整理预览、历史和设置。"""

    content_ready = pyqtSignal(str, object)

    def __init__(self, controller):
        super().__init__()
        self.controller = controller
        self.settings_panel: Optional[SettingsDialog] = None
        self.history_panel: Optional[HistoryDialog] = None
        self.scan_panel = None
        self.rules_panel: Optional[AutomationPage] = None
        self.governance_panel: Optional[GovernancePage] = None
        self.current_files: list[str] = []
        self.source_label = "监听目录"
        self._dragging = False
        self._drag_offset = QPoint()
        self._file_icon_provider = QFileIconProvider()
        self._nav_buttons: dict[str, QPushButton] = {}
        self._nav_labels: dict[str, str] = {}
        self._pages: dict[str, QWidget] = {}
        self._inspector_detail_widgets: list[QWidget] = []
        self._populate_generation = 0
        self._backdrop = WindowsBackdropManager()
        self._icons = FluentIconProvider(self.style())
        self._compact_layout = False
        self._manual_maximized = False
        self._normal_geometry = None
        runtime = self.controller.runtime_config if isinstance(self.controller.runtime_config, dict) else {}
        content_config = runtime.get("content", {})
        content_config = content_config if isinstance(content_config, dict) else {}
        self._content_extractor = ContentExtractorRegistry(
            ocr_enabled=bool(content_config.get("ocr_enabled", True))
        )
        self.content_ready.connect(self._on_content_ready)
        self._build_ui()
        self._populate_files()
        self._update_subtitle()
        self.refresh_theme()
        self._center()

    def _icon(self, standard: QStyle.StandardPixmap) -> QIcon:
        return self.style().standardIcon(standard)

    def _build_ui(self):
        self.setWindowTitle("Autosorter")
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.Window)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, True)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, False)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setAutoFillBackground(True)
        self.resize(1280, 820)
        self.setMinimumSize(960, 640)
        icon_path = get_app_icon_path()
        if icon_path:
            self.setWindowIcon(QIcon(icon_path))

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        root.addWidget(self._build_titlebar())

        body = QWidget()
        body.setObjectName("body")
        body.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        body_layout = QHBoxLayout(body)
        body_layout.setContentsMargins(0, 0, 0, 0)
        body_layout.setSpacing(0)
        body_layout.addWidget(self._build_sidebar())

        self.stack = QStackedWidget()
        self.stack.setObjectName("workspaceStack")
        self.stack.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Ignored)
        self.stack.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.pending_page = self._build_pending_page()
        self._pages["scan"] = self.pending_page
        self.stack.addWidget(self.pending_page)
        body_layout.addWidget(self.stack, 1)
        root.addWidget(body, 1)

    def _build_titlebar(self) -> QWidget:
        bar = QWidget()
        bar.setObjectName("titleBar")
        bar.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        bar.setFixedHeight(72)
        layout = QHBoxLayout(bar)
        layout.setContentsMargins(22, 0, 14, 0)
        layout.setSpacing(8)

        logo = QLabel()
        logo.setObjectName("brandLogo")
        icon_path = get_app_icon_path()
        if icon_path:
            logo.setPixmap(QIcon(icon_path).pixmap(30, 30))
        logo.setFixedSize(34, 34)
        layout.addWidget(logo)

        title = QLabel("Autosorter")
        title.setObjectName("brandTitle")
        layout.addWidget(title)
        layout.addStretch(1)

        self.theme_button = QToolButton()
        self.theme_button.setObjectName("titleToolButton")
        self.theme_button.setIcon(self._icon(QStyle.StandardPixmap.SP_DesktopIcon))
        self.theme_button.setToolTip("切换主题")
        self.theme_button.setAccessibleName("切换主题")
        self.theme_menu = QMenu(self)
        self.theme_menu.addAction("浅色", lambda: self.controller.set_theme_mode("light"))
        self.theme_menu.addAction("深色", lambda: self.controller.set_theme_mode("dark"))
        self.theme_menu.addAction("跟随系统", lambda: self.controller.set_theme_mode("system"))
        self.theme_button.setMenu(self.theme_menu)
        self.theme_button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        layout.addWidget(self.theme_button)

        self.min_button = QToolButton()
        self.min_button.setObjectName("minButton")
        self.min_button.setAccessibleName("最小化")
        self.min_button.clicked.connect(self.showMinimized)
        layout.addWidget(self.min_button)
        self.max_button = QToolButton()
        self.max_button.setObjectName("maxButton")
        self.max_button.setAccessibleName("最大化或还原")
        self.max_button.clicked.connect(self._toggle_max_restore)
        layout.addWidget(self.max_button)
        self.close_button = QToolButton()
        self.close_button.setObjectName("closeButton")
        self.close_button.setAccessibleName("关闭")
        self.close_button.clicked.connect(self.close)
        layout.addWidget(self.close_button)

        return bar

    def _build_sidebar(self) -> QWidget:
        sidebar = QWidget()
        sidebar.setObjectName("sidebar")
        sidebar.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.sidebar = sidebar
        sidebar.setFixedWidth(240)
        layout = QVBoxLayout(sidebar)
        layout.setContentsMargins(12, 28, 12, 24)
        layout.setSpacing(8)

        entries = (
            ("scan", "待整理", "pending"),
            ("governance", "智能治理", "governance"),
            ("rules", "自动化规则", "rules"),
            ("history", "历史记录", "history"),
            ("settings", "设置", "settings"),
        )
        for key, label, icon_name in entries:
            button = QPushButton(label)
            button.setObjectName("navButton")
            button.setCheckable(True)
            button.setIcon(self._icons.icon(icon_name))
            button.setIconSize(QSize(22, 22))
            button.clicked.connect(lambda _checked=False, page=key: self.open_tab(page))
            self._nav_buttons[key] = button
            self._nav_labels[key] = label
            layout.addWidget(button)

        self._nav_buttons["scan"].setChecked(True)

        layout.addStretch(1)
        status_row = QHBoxLayout()
        self.status_dot = QLabel()
        self.status_dot.setObjectName("statusDot")
        self.status_dot.setFixedSize(10, 10)
        self.status_text = QLabel("监听运行中")
        self.status_text.setObjectName("statusText")
        status_row.addWidget(self.status_dot)
        status_row.addWidget(self.status_text)
        status_row.addStretch(1)
        layout.addLayout(status_row)

        undo_hint = QLabel("支持的操作可在历史中撤销")
        undo_hint.setObjectName("sidebarHint")
        layout.addWidget(undo_hint)
        return sidebar

    def _build_pending_page(self) -> QWidget:
        page = QWidget()
        page.setObjectName("pendingPage")
        page.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Ignored)
        page.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        layout = QVBoxLayout(page)
        layout.setContentsMargins(16, 41, 16, 0)
        layout.setSpacing(0)

        heading_row = QHBoxLayout()
        heading_text = QVBoxLayout()
        heading_text.setSpacing(4)
        title = QLabel("待整理文件")
        title.setObjectName("pageTitle")
        heading_text.addWidget(title)
        self.subtitle = QLabel("已监听 0 个文件夹 · 暂无文件等待确认")
        self.subtitle.setObjectName("pageSubtitle")
        heading_text.addWidget(self.subtitle)
        heading_row.addLayout(heading_text)
        heading_row.addStretch(1)

        refresh = QToolButton()
        refresh.setObjectName("headerAction")
        refresh.setIcon(self._icon(QStyle.StandardPixmap.SP_BrowserReload))
        refresh.setToolTip("重新扫描默认目录")
        refresh.setAccessibleName("重新扫描默认目录")
        refresh.clicked.connect(lambda: self.controller.scan_unclassified_files())
        heading_row.addWidget(refresh)

        custom = QPushButton("扫描文件夹")
        custom.setObjectName("secondaryButton")
        custom.setIcon(self._icon(QStyle.StandardPixmap.SP_DirOpenIcon))
        custom.clicked.connect(self.controller.scan_custom_folder)
        heading_row.addWidget(custom)
        layout.addLayout(heading_row)
        layout.addSpacing(41)

        content = QHBoxLayout()
        content.setSpacing(16)
        content.addWidget(self._build_file_list(), 1)
        content.addWidget(self._build_inspector())
        layout.addLayout(content, 1)
        layout.addSpacing(12)
        layout.addWidget(self._build_batch_bar())
        return page

    def _build_file_list(self) -> QWidget:
        panel = QFrame()
        panel.setObjectName("contentPanel")
        panel.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Ignored)
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        self.file_table = QTableWidget(0, 5)
        self.file_table.setObjectName("fileTable")
        self.file_table.setHorizontalHeaderLabels(["全选（0 个）", "来源位置", "大小", "建议目标位置", ""])
        self.file_table.verticalHeader().setVisible(False)
        self.file_table.verticalHeader().setDefaultSectionSize(82)
        self.file_table.setShowGrid(False)
        self.file_table.setAlternatingRowColors(False)
        self.file_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.file_table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.file_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.file_table.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.file_table.setAccessibleName("待整理文件列表")
        header = self.file_table.horizontalHeader()
        header.setFixedHeight(56)
        header.setSectionsClickable(True)
        header.sectionClicked.connect(self._header_clicked)
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Fixed)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Fixed)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.Fixed)
        header.setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(4, QHeaderView.ResizeMode.Fixed)
        self.file_table.setColumnWidth(0, 220)
        self.file_table.setColumnWidth(1, 110)
        self.file_table.setColumnWidth(2, 70)
        self.file_table.setColumnWidth(4, 40)
        self.file_table.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.file_table.itemSelectionChanged.connect(self._update_inspector)
        self.file_table.itemChanged.connect(self._update_batch_summary)
        self.file_table.cellClicked.connect(self._handle_table_click)
        layout.addWidget(self.file_table)

        self.empty_state = QWidget()
        self.empty_state.setObjectName("emptyState")
        empty_layout = QVBoxLayout(self.empty_state)
        empty_layout.setContentsMargins(34, 20, 34, 28)
        empty_layout.setSpacing(4)
        empty_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        empty_illustration = QLabel()
        empty_illustration.setObjectName("emptyIllustration")
        asset = get_asset_path("empty_sorting_illustration.png")
        if asset:
            pixmap = QPixmap(asset)
            empty_illustration.setPixmap(
                pixmap.scaled(420, 200, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
            )
        else:
            empty_illustration.setPixmap(self._icon(QStyle.StandardPixmap.SP_DirIcon).pixmap(72, 72))
        empty_illustration.setAlignment(Qt.AlignmentFlag.AlignCenter)
        empty_title = QLabel("准备好迎接新文件")
        empty_title.setObjectName("emptyTitle")
        empty_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        empty_hint = QLabel("扫描文件夹以查找并整理文件，文件将按规则自动分类归档。")
        empty_hint.setObjectName("emptyHint")
        empty_hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        empty_scan = QPushButton("开始扫描")
        empty_scan.setObjectName("primaryButton")
        empty_scan.setIcon(self._icon(QStyle.StandardPixmap.SP_DirOpenIcon))
        empty_scan.clicked.connect(self.controller.scan_custom_folder)
        rules_link = QPushButton("查看整理规则")
        rules_link.setObjectName("linkButton")
        rules_link.clicked.connect(lambda: self.open_tab("rules"))
        empty_layout.addWidget(empty_illustration)
        empty_layout.addSpacing(2)
        empty_layout.addWidget(empty_title)
        empty_layout.addWidget(empty_hint)
        empty_layout.addSpacing(12)
        empty_actions = QHBoxLayout()
        empty_actions.setSpacing(10)
        empty_actions.addStretch(1)
        empty_actions.addWidget(empty_scan)
        empty_actions.addWidget(rules_link)
        empty_actions.addStretch(1)
        empty_layout.addLayout(empty_actions)
        safe_hint = QLabel("✓  支持的操作会写入历史记录")
        safe_hint.setObjectName("safeHint")
        safe_hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        empty_layout.addSpacing(8)
        empty_layout.addWidget(safe_hint)
        layout.addWidget(self.empty_state)
        self.empty_state.hide()
        return panel

    def _build_inspector(self) -> QWidget:
        panel = QFrame()
        panel.setObjectName("inspectorPanel")
        self.inspector_panel = panel
        panel.setFixedWidth(370)
        panel.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Ignored)
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(22, 20, 22, 20)
        layout.setSpacing(12)

        header = QHBoxLayout()
        self.inspector_title = QLabel("整理预览")
        self.inspector_title.setObjectName("inspectorTitle")
        header.addWidget(self.inspector_title)
        header.addStretch(1)
        layout.addLayout(header)
        divider = QFrame()
        divider.setObjectName("divider")
        divider.setFrameShape(QFrame.Shape.HLine)
        layout.addWidget(divider)

        self.inspector_details = QWidget()
        details = QVBoxLayout(self.inspector_details)
        details.setContentsMargins(0, 0, 0, 0)
        details.setSpacing(12)

        self.preview_name = QLabel("请选择一个文件")
        self.preview_name.setObjectName("previewFileName")
        self.preview_name.setWordWrap(True)
        details.addWidget(self.preview_name)
        details.addSpacing(8)

        details.addWidget(self._field_label("当前路径"))
        self.preview_path = QLabel("—")
        self.preview_path.setObjectName("fieldValue")
        self.preview_path.setWordWrap(True)
        details.addWidget(self.preview_path)

        details.addSpacing(8)
        details.addWidget(self._field_label("推荐目标位置"))
        self.preview_target = QLabel("—")
        self.preview_target.setObjectName("targetValue")
        self.preview_target.setWordWrap(True)
        details.addWidget(self.preview_target)

        details.addSpacing(8)
        details.addWidget(self._field_label("推荐原因"))
        self.preview_reason = QLabel("等待选择文件")
        self.preview_reason.setObjectName("fieldValue")
        self.preview_reason.setWordWrap(True)
        details.addWidget(self.preview_reason)
        self.ai_button = QPushButton("请求 AI 分析")
        self.ai_button.setObjectName("secondaryButton")
        self.ai_button.setToolTip("仅在点击后调用已配置的模型服务；是否发送正文由设置中的云端增强开关决定")
        self.ai_button.clicked.connect(self._request_ai_analysis)
        details.addWidget(self.ai_button)

        details.addWidget(self._field_label("内容理解"))
        self.preview_content = QLabel("选择文件后在本机分析")
        self.preview_content.setObjectName("fieldValue")
        self.preview_content.setWordWrap(True)
        details.addWidget(self.preview_content)

        details.addWidget(self._field_label("置信度"))
        confidence_row = QHBoxLayout()
        self.preview_confidence_text = QLabel("—")
        self.preview_confidence_text.setObjectName("confidenceText")
        self.preview_confidence = QProgressBar()
        self.preview_confidence.setRange(0, 100)
        self.preview_confidence.setValue(0)
        self.preview_confidence.setTextVisible(False)
        confidence_row.addWidget(self.preview_confidence_text)
        confidence_row.addWidget(self.preview_confidence, 1)
        details.addLayout(confidence_row)

        details.addWidget(self._field_label("选择目标位置"))
        self.target_combo = QComboBox()
        self.target_combo.setObjectName("targetCombo")
        self.target_combo.setAccessibleName("选择目标文件夹")
        self.target_combo.currentIndexChanged.connect(self._target_combo_changed)
        details.addWidget(self.target_combo)
        browse = QPushButton("浏览其他文件夹…")
        browse.setObjectName("linkButton")
        browse.clicked.connect(self._browse_target)
        details.addWidget(browse, 0, Qt.AlignmentFlag.AlignLeft)
        details.addStretch(1)

        actions = QHBoxLayout()
        self.defer_button = QPushButton("暂不处理")
        self.defer_button.setObjectName("secondaryButton")
        self.defer_button.clicked.connect(self._defer_current)
        self.confirm_button = QPushButton("确认整理")
        self.confirm_button.setObjectName("primaryButton")
        self.confirm_button.clicked.connect(self._confirm_current)
        actions.addWidget(self.defer_button)
        actions.addWidget(self.confirm_button)
        details.addLayout(actions)
        layout.addWidget(self.inspector_details, 1)

        self.automation_helper = QWidget()
        helper = QVBoxLayout(self.automation_helper)
        helper.setContentsMargins(0, 4, 0, 0)
        helper.setSpacing(12)
        lead = QLabel("文件在后台安静流转，你随时掌控每一步。")
        lead.setObjectName("helperLead")
        lead.setWordWrap(True)
        helper.addWidget(lead)
        stats = QHBoxLayout()
        stats.setSpacing(8)
        configured_rules = self.controller.runtime_config.get("rules", [])
        enabled_rules = sum(1 for rule in configured_rules if rule.get("enabled", True))
        for value, caption, tone in (
            (str(len(self.controller.watch_dirs)), "监控文件夹", "blue"),
            (str(enabled_rules), "已启用规则", "lavender"),
            ("暂无", "最近整理", "mint"),
        ):
            card = QFrame()
            card.setObjectName("statusCard")
            card.setProperty("tone", tone)
            card_layout = QVBoxLayout(card)
            card_layout.setContentsMargins(10, 12, 10, 10)
            value_label = QLabel(value)
            value_label.setObjectName("statusValue")
            if caption == "监控文件夹":
                self.watch_count_value = value_label
            caption_label = QLabel(caption)
            caption_label.setObjectName("statusCaption")
            card_layout.addWidget(value_label)
            card_layout.addWidget(caption_label)
            stats.addWidget(card, 1)
        helper.addLayout(stats)
        helper.addSpacing(4)
        prompt_row = QFrame()
        prompt_row.setObjectName("promptRow")
        prompt_layout = QHBoxLayout(prompt_row)
        prompt_layout.setContentsMargins(12, 10, 12, 10)
        prompt_text = QLabel("新文件到达时提示我")
        prompt_text.setObjectName("promptText")
        self.arrival_prompt = QCheckBox()
        self.arrival_prompt.setChecked(True)
        self.arrival_prompt.setAccessibleName("新文件到达时提示我")
        prompt_layout.addWidget(prompt_text)
        prompt_layout.addStretch(1)
        prompt_layout.addWidget(self.arrival_prompt)
        helper.addWidget(prompt_row)
        undo_card = QFrame()
        undo_card.setObjectName("undoCard")
        undo_layout = QVBoxLayout(undo_card)
        undo_layout.setContentsMargins(14, 12, 14, 12)
        undo_title = QLabel("↶  支持撤销的操作会保留记录")
        undo_title.setObjectName("undoTitle")
        undo_copy = QLabel("历史记录会保留最近 100 次操作，需要时可一键恢复。")
        undo_copy.setObjectName("undoCopy")
        undo_copy.setWordWrap(True)
        undo_layout.addWidget(undo_title)
        undo_layout.addWidget(undo_copy)
        helper.addWidget(undo_card)
        history_link = QPushButton("查看历史记录")
        history_link.setObjectName("linkButton")
        history_link.clicked.connect(lambda: self.open_tab("history"))
        helper.addWidget(history_link, 0, Qt.AlignmentFlag.AlignLeft)
        helper.addStretch(1)
        layout.addWidget(self.automation_helper, 1)
        return panel

    def _field_label(self, text: str) -> QLabel:
        label = QLabel(text)
        label.setObjectName("fieldLabel")
        return label

    def _build_batch_bar(self) -> QWidget:
        bar = QFrame()
        bar.setObjectName("batchBar")
        bar.setFixedHeight(88)
        layout = QHBoxLayout(bar)
        layout.setContentsMargins(20, 0, 18, 0)
        self.batch_summary = QLabel("尚未选择文件")
        self.batch_summary.setObjectName("batchSummary")
        layout.addWidget(self.batch_summary)
        reversible = QLabel("支持的操作会写入历史记录")
        reversible.setObjectName("batchHint")
        layout.addWidget(reversible)
        layout.addStretch(1)
        self.batch_button = QPushButton("整理所选文件")
        self.batch_button.setObjectName("batchPrimaryButton")
        self.batch_button.setIcon(self._icon(QStyle.StandardPixmap.SP_DirIcon))
        self.batch_button.clicked.connect(self._sort_selected)
        layout.addWidget(self.batch_button)
        return bar

    def _format_size(self, path: str) -> str:
        try:
            value = float(os.path.getsize(path))
        except OSError:
            return "—"
        for suffix in ("B", "KB", "MB", "GB"):
            if value < 1024 or suffix == "GB":
                return f"{value:.1f} {suffix}" if suffix != "B" else f"{int(value)} B"
            value /= 1024
        return "—"

    def _populate_files(self):
        self._populate_generation += 1
        generation = self._populate_generation
        paths = [path for path in self.current_files if path]
        self.file_table.clearContents()
        self.file_table.setRowCount(len(paths))
        self.file_table.setVisible(bool(paths))
        self.empty_state.setVisible(not paths)
        self.batch_button.setEnabled(False)
        self.defer_button.setEnabled(False)
        self.confirm_button.setEnabled(False)
        self.batch_summary.setText(f"正在加载 {len(paths)} 个文件…" if paths else "尚未选择文件")

        def _populate_chunk(start: int = 0):
            if generation != self._populate_generation:
                return
            end = min(start + 50, len(paths))
            self.file_table.blockSignals(True)
            self.file_table.setUpdatesEnabled(False)
            try:
                for row in range(start, end):
                    path = paths[row]
                    target, target_name, weak = self.controller.executor.get_recommendation_with_confidence(path)

                    file_item = QTableWidgetItem(self._file_icon_provider.icon(QFileInfo(path)), os.path.basename(path))
                    file_item.setFlags(file_item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
                    file_item.setCheckState(Qt.CheckState.Checked)
                    file_item.setData(ROLE_PATH, path)
                    file_item.setData(ROLE_TARGET, target)
                    file_item.setData(ROLE_TARGET_NAME, target_name)
                    file_item.setToolTip(path)
                    self.file_table.setItem(row, 0, file_item)

                    source_dir = os.path.dirname(path)
                    source_item = QTableWidgetItem(os.path.basename(source_dir) or source_dir or "—")
                    source_item.setToolTip(source_dir)
                    self.file_table.setItem(row, 1, source_item)
                    self.file_table.setItem(row, 2, QTableWidgetItem(self._format_size(path)))

                    target_item = QTableWidgetItem(self._icon(QStyle.StandardPixmap.SP_DirIcon), target_name)
                    target_item.setData(ROLE_TARGET, target)
                    self.file_table.setItem(row, 3, target_item)
                    self.file_table.setCellWidget(row, 3, self._target_chip(target_name, weak))

                    menu_item = QTableWidgetItem("•••")
                    menu_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                    self.file_table.setItem(row, 4, menu_item)
            finally:
                self.file_table.setUpdatesEnabled(True)
                self.file_table.blockSignals(False)
                self.file_table.viewport().update()

            if end < len(paths):
                QTimer.singleShot(0, lambda: _populate_chunk(end))
                return

            has_files = bool(paths)
            self.file_table.horizontalHeaderItem(0).setText(f"全选（{len(paths)} 个）")
            self.batch_button.setEnabled(has_files)
            self.defer_button.setEnabled(has_files)
            self.confirm_button.setEnabled(has_files)
            if has_files:
                self.file_table.selectRow(0)
            else:
                self._clear_inspector()
            self._update_batch_summary()

        _populate_chunk()

    def _header_clicked(self, section: int):
        if section != 0 or self.file_table.rowCount() == 0:
            return
        all_checked = len(self._checked_rows()) == self.file_table.rowCount()
        self.file_table.blockSignals(True)
        for row in range(self.file_table.rowCount()):
            item = self.file_table.item(row, 0)
            if item:
                item.setCheckState(Qt.CheckState.Unchecked if all_checked else Qt.CheckState.Checked)
        self.file_table.blockSignals(False)
        self._update_batch_summary()

    def _target_chip(self, name: str, weak: bool = False) -> QLabel:
        chip = QLabel(name)
        chip.setObjectName("targetChip")
        finance_or_image = any(token in name for token in ("财务", "票据", "图片", "照片"))
        chip.setProperty("tone", "green" if finance_or_image else "blue")
        chip.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)
        chip.setToolTip(name)
        return chip

    def _selected_row(self) -> int:
        rows = self.file_table.selectionModel().selectedRows() if self.file_table.selectionModel() else []
        return rows[0].row() if rows else -1

    def _checked_rows(self) -> list[int]:
        return [
            row for row in range(self.file_table.rowCount())
            if self.file_table.item(row, 0) and self.file_table.item(row, 0).checkState() == Qt.CheckState.Checked
        ]

    def _update_inspector(self):
        row = self._selected_row()
        if row < 0:
            self._clear_inspector()
            return
        self.inspector_title.setText("整理预览")
        self.inspector_details.show()
        self.automation_helper.hide()
        item = self.file_table.item(row, 0)
        path = item.data(ROLE_PATH)
        target = item.data(ROLE_TARGET)
        target_name = item.data(ROLE_TARGET_NAME)
        details = self.controller.executor.get_recommendation_details(path)
        confidence = details.get("confidence")
        reason = details.get("reason") or "暂无推荐依据"
        self.ai_button.setEnabled(True)
        self.ai_button.setText("请求 AI 分析")

        self.preview_name.setText(os.path.basename(path))
        self.preview_path.setText(path)
        self.preview_target.setText(target)
        self.preview_reason.setText(reason)
        if confidence is None:
            label = "规则确定命中" if details.get("source") == "rule" else "尚未评估"
            self.preview_confidence_text.setText(label)
            self.preview_confidence.setValue(0)
        else:
            self.preview_confidence_text.setText(f"{confidence}%")
            self.preview_confidence.setValue(int(confidence))

        candidates = [(target_name, target)]
        for name in self.controller.executor.get_llm_folder_candidates()[:8]:
            candidate_path = os.path.join(self.controller.target_dir, name)
            if os.path.normcase(candidate_path) != os.path.normcase(target):
                candidates.append((name, candidate_path))
        self.target_combo.blockSignals(True)
        self.target_combo.clear()
        for name, candidate_path in candidates:
            self.target_combo.addItem(name, candidate_path)
        self.target_combo.blockSignals(False)
        self._request_content_analysis(path)

    def _request_content_analysis(self, path: str) -> None:
        cached = self.controller.db.get_file_fact(path)
        if cached:
            self._on_content_ready(path, cached)
        else:
            self.preview_content.setText("正在本机分析内容…")

        def worker() -> None:
            result = self._content_extractor.extract(path)
            record = result.persistent_record()
            self.controller.db.upsert_file_fact(record)
            self.content_ready.emit(path, record)

        threading.Thread(target=worker, name="content-analysis", daemon=True).start()

    def _on_content_ready(self, path: str, record: object) -> None:
        row = self._selected_row()
        if row < 0 or not isinstance(record, dict):
            return
        item = self.file_table.item(row, 0)
        if not item or os.path.normcase(str(item.data(ROLE_PATH))) != os.path.normcase(path):
            return
        labels = " · ".join(record.get("labels") or [])
        summary = record.get("summary") or record.get("error") or "未提取到可读正文"
        prefix = f"{record.get('category', '其他')} · {labels}\n" if labels else f"{record.get('category', '其他')}\n"
        self.preview_content.setText(prefix + summary)

    def _clear_inspector(self):
        self.inspector_title.setText("自动化状态")
        self.inspector_details.hide()
        self.automation_helper.show()
        self.preview_name.setText("请选择一个文件")
        self.preview_path.setText("—")
        self.preview_target.setText("—")
        self.preview_reason.setText("等待选择文件")
        self.ai_button.setEnabled(False)
        self.ai_button.setText("请求 AI 分析")
        self.preview_content.setText("选择文件后在本机分析")
        self.preview_confidence_text.setText("—")
        self.preview_confidence.setValue(0)
        self.target_combo.clear()

    def _request_ai_analysis(self) -> None:
        row = self._selected_row()
        if row < 0:
            return
        path = self.file_table.item(row, 0).data(ROLE_PATH)
        self.ai_button.setEnabled(False)
        self.ai_button.setText("AI 分析中…")
        ok, message = self.controller.request_workspace_llm_recommendation(path)
        self.preview_reason.setText(message)
        if not ok:
            self.ai_button.setEnabled(True)
            self.ai_button.setText("请求 AI 分析")

    def apply_ai_recommendation(self, path: str, result: object) -> None:
        """在 Qt 主线程中把 AI 结果应用到当前选中文件。"""
        row = self._selected_row()
        if row < 0:
            return
        item = self.file_table.item(row, 0)
        if not item or os.path.normcase(str(item.data(ROLE_PATH))) != os.path.normcase(path):
            return
        self.ai_button.setEnabled(True)
        self.ai_button.setText("AI 重新分析")
        if not isinstance(result, dict) or not result.get("ok"):
            reason = result.get("reason") if isinstance(result, dict) else "AI 返回格式无效"
            self.preview_reason.setText(str(reason or "AI 未能给出可靠建议"))
            self.preview_confidence_text.setText("分析失败")
            self.preview_confidence.setValue(0)
            return

        folder = str(result.get("folder") or "混沌收集箱").strip()
        target = os.path.join(self.controller.target_dir, folder)
        reason = str(result.get("reason") or "未提供判断依据").strip()
        scope = str(result.get("evidence_scope") or "未说明").strip()
        confidence = max(0, min(100, int(result.get("confidence") or 0)))
        self.preview_reason.setText(f"决策来源：AI\n证据范围：{scope}\n判断依据：{reason}")
        self.preview_confidence_text.setText(f"{confidence}%")
        self.preview_confidence.setValue(confidence)

        index = self.target_combo.findData(target)
        if index < 0:
            self.target_combo.addItem(folder, target)
            index = self.target_combo.count() - 1
        self.target_combo.setCurrentIndex(index)

    def _target_combo_changed(self, index: int):
        row = self._selected_row()
        if row < 0 or index < 0:
            return
        target = self.target_combo.itemData(index)
        if not target:
            return
        name = self.target_combo.currentText()
        file_item = self.file_table.item(row, 0)
        file_item.setData(ROLE_TARGET, target)
        file_item.setData(ROLE_TARGET_NAME, name)
        target_item = self.file_table.item(row, 3)
        target_item.setText(name)
        target_item.setData(ROLE_TARGET, target)
        chip = self.file_table.cellWidget(row, 3)
        if isinstance(chip, QLabel):
            chip.setText(name)
            chip.setToolTip(name)
        self.preview_target.setText(target)
        self._update_batch_summary()

    def _browse_target(self):
        path = QFileDialog.getExistingDirectory(self, "选择目标文件夹", self.controller.target_dir)
        if not path:
            return
        self.target_combo.addItem(os.path.basename(path) or path, path)
        self.target_combo.setCurrentIndex(self.target_combo.count() - 1)

    def _remove_paths(self, paths: list[str]):
        normalized = {os.path.normcase(os.path.abspath(path)) for path in paths}
        self.current_files = [
            path for path in self.current_files
            if os.path.normcase(os.path.abspath(path)) not in normalized
        ]
        self._populate_files()
        self._update_subtitle()

    def _defer_current(self):
        row = self._selected_row()
        if row < 0:
            return
        path = self.file_table.item(row, 0).data(ROLE_PATH)
        self.controller.on_ignore_files([path])
        self._remove_paths([path])

    def _confirm_current(self):
        row = self._selected_row()
        if row < 0:
            return
        item = self.file_table.item(row, 0)
        path = item.data(ROLE_PATH)
        target = item.data(ROLE_TARGET)
        before = os.path.exists(path)
        self.controller.on_perform_move([path], target)
        if before and not os.path.exists(path):
            self._remove_paths([path])

    def _sort_selected(self):
        rows = self._checked_rows()
        if not rows:
            themed_information(self, "没有选择文件", "请至少选择一个要整理的文件。")
            return
        buckets: dict[str, list[str]] = defaultdict(list)
        for row in rows:
            item = self.file_table.item(row, 0)
            buckets[item.data(ROLE_TARGET)].append(item.data(ROLE_PATH))

        moved_paths: list[str] = []
        failed_count = 0
        for target, paths in buckets.items():
            if paths and self.controller.executor.move_files(paths, target, action_type="move"):
                moved_paths.extend(self.controller.executor.last_move_result.succeeded)
            failed_count += len(self.controller.executor.last_move_result.failed)
        if moved_paths:
            self.controller.show_success_toast()
            summary = f"已整理 {len(moved_paths)} 个文件"
            if failed_count:
                summary += f"，{failed_count} 个失败并保留在原位置"
            self.controller.tray_icon.showMessage("整理完成" if not failed_count else "部分整理完成", summary)
            self._remove_paths(moved_paths)
        elif failed_count:
            self.controller.tray_icon.showMessage("整理失败", f"{failed_count} 个文件未能移动，均保留在原位置")

    def _handle_table_click(self, row: int, column: int):
        if column != 4:
            return
        menu = QMenu(self)
        menu.setStyleSheet(self.theme_menu.styleSheet())
        menu.addAction("选择目标文件夹", self._browse_target)
        menu.addAction("暂不处理", self._defer_current)
        menu.addAction("移入回收站", self._delete_current)
        rect = self.file_table.visualItemRect(self.file_table.item(row, column))
        menu.exec(self.file_table.viewport().mapToGlobal(rect.bottomRight()))

    def _delete_current(self):
        row = self._selected_row()
        if row < 0:
            return
        path = self.file_table.item(row, 0).data(ROLE_PATH)
        self.controller.on_delete_files([path])
        if not os.path.exists(path):
            self._remove_paths([path])

    def _update_batch_summary(self):
        rows = self._checked_rows()
        targets = {
            self.file_table.item(row, 0).data(ROLE_TARGET)
            for row in rows if self.file_table.item(row, 0)
        }
        if rows:
            self.batch_summary.setText(f"已选择 {len(rows)} 个文件 · 将整理到 {len(targets)} 个文件夹")
        else:
            self.batch_summary.setText("尚未选择文件")
        self.batch_button.setEnabled(bool(rows))

    def _update_subtitle(self):
        watched = len(self.controller.watch_dirs)
        count = len(self.current_files)
        self.subtitle.setText(f"已监听 {watched} 个文件夹 · {count} 个文件等待确认")

    def refresh_watch_dirs(self, previous_dirs: list[str], current_dirs: list[str]):
        """Synchronize monitor stats and discard queue entries from removed roots."""
        current_keys = {
            os.path.normcase(os.path.abspath(path))
            for path in current_dirs if path
        }
        removed_dirs = [
            path for path in previous_dirs
            if path and os.path.normcase(os.path.abspath(path)) not in current_keys
        ]
        if removed_dirs:
            retained_files = [
                path for path in self.current_files
                if _path_is_within_roots(path, current_dirs) or not _path_is_within_roots(path, removed_dirs)
            ]
            if retained_files != self.current_files:
                self.current_files = retained_files
                self._populate_files()
        if getattr(self, "watch_count_value", None) is not None:
            self.watch_count_value.setText(str(len(current_dirs)))
        self._update_subtitle()

    def refresh_scan_tab(self, files: list[str], source: str):
        seen = set()
        self.current_files = []
        for path in files:
            key = os.path.normcase(os.path.abspath(path))
            if key in seen:
                continue
            seen.add(key)
            self.current_files.append(path)
        self.source_label = source or "监听目录"
        self._populate_files()
        self._update_subtitle()

    def _ensure_history_page(self) -> QWidget:
        if self.history_panel is None:
            self.history_panel = HistoryDialog(self.controller.db, self)
            self.history_panel.sig_undo_records.connect(self.controller.on_undo_history_records)
            self.history_panel.set_embedded_mode(True)
            self.history_panel.setWindowFlags(Qt.WindowType.Widget)
            self.history_panel.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, False)
            self._pages["history"] = self.history_panel
            self.stack.addWidget(self.history_panel)
        self.history_panel.refresh_data()
        return self.history_panel

    def _ensure_settings_page(self) -> QWidget:
        if self.settings_panel is None:
            self.settings_panel = SettingsDialog(self.controller.app_config, self)
            self.settings_panel.sig_settings_changed.connect(self.controller.on_settings_changed)
            self.settings_panel.set_embedded_mode(True)
            self.settings_panel.setWindowFlags(Qt.WindowType.Widget)
            self.settings_panel.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, False)
            self._pages["settings"] = self.settings_panel
            self.stack.addWidget(self.settings_panel)
        return self.settings_panel

    def _ensure_rules_page(self) -> QWidget:
        if self.rules_panel is None:
            saved_rules = self.controller.runtime_config.get("rules")
            if not isinstance(saved_rules, list):
                saved_rules = None
            self.rules_panel = AutomationPage(saved_rules, self)
            self.rules_panel.sig_rules_changed.connect(self.controller.on_rules_changed)
            self._pages["rules"] = self.rules_panel
            self.stack.addWidget(self.rules_panel)
        return self.rules_panel

    def _ensure_governance_page(self) -> QWidget:
        if self.governance_panel is None:
            self.governance_panel = GovernancePage(self.controller, self)
            self._pages["governance"] = self.governance_panel
            self.stack.addWidget(self.governance_panel)
        return self.governance_panel

    def open_all_tabs(self, current: str = "scan"):
        self.open_tab(current)

    def open_tab(self, name: str):
        key = name if name in {"scan", "governance", "history", "settings", "rules"} else "scan"
        if key == "history":
            page = self._ensure_history_page()
        elif key == "settings":
            page = self._ensure_settings_page()
        elif key == "rules":
            page = self._ensure_rules_page()
        elif key == "governance":
            page = self._ensure_governance_page()
        else:
            page = self.pending_page
        self.stack.setCurrentWidget(page)
        for button_key, button in self._nav_buttons.items():
            button.setChecked(button_key == key)
        self.showNormal() if self.isMinimized() else self.show()
        self.raise_()
        self.activateWindow()

    def refresh_theme(self):
        dark = bool(ui_module._current_theme_is_dark)
        tokens = ThemeTokens.for_mode(dark)
        colors = {
            "window": tokens.window,
            "surface": tokens.surface,
            "surface_alt": tokens.surface_alt,
            "sidebar": tokens.sidebar,
            "titlebar": tokens.glass,
            "text": tokens.text,
            "muted": tokens.muted,
            "border": tokens.border,
            "blue": tokens.accent,
            "blue_soft": tokens.accent_soft,
            "green": tokens.mint,
            "green_soft": tokens.mint_soft,
            "danger": tokens.danger,
        }
        self.setStyleSheet(global_stylesheet(tokens) + self._stylesheet(colors))
        icon_color = tokens.text
        for key, button in self._nav_buttons.items():
            button.setIcon(self._icons.icon(key if key != "scan" else "pending", icon_color))
        self.theme_button.setIcon(self._icons.icon("theme", icon_color))
        self.min_button.setIcon(self._icons.icon("minimize", icon_color, 18))
        is_maximized = self.isMaximized() or self._manual_maximized
        self.max_button.setIcon(self._icons.icon("restore" if is_maximized else "maximize", icon_color, 18))
        self.max_button.setToolTip("还原" if is_maximized else "最大化")
        self.close_button.setIcon(self._icons.icon("close", icon_color, 18))
        self._backdrop.apply(self, dark)
        self.theme_menu.setStyleSheet(
            f"QMenu{{background:{colors['surface']};color:{colors['text']};border:1px solid {colors['border']};padding:6px;}}"
            f"QMenu::item{{padding:8px 20px;border-radius:6px;}}QMenu::item:selected{{background:{colors['blue_soft']};}}"
        )
        if self.history_panel:
            self.history_panel.refresh_theme()
        if self.settings_panel:
            self.settings_panel.refresh_theme()

    def _stylesheet(self, c: dict[str, str]) -> str:
        return f"""
        QDialog, QWidget#body, QWidget#pendingPage, QWidget#rulesPage, QWidget#automationPage,
        QWidget#governancePage, QStackedWidget#workspaceStack {{ background: {c['window']}; color: {c['text']}; }}
        QWidget {{ font-family: "Microsoft YaHei UI", "Microsoft YaHei", "Segoe UI"; font-size: 14px; color: {c['text']}; }}
        QMenu {{
            background: {c['surface']}; color: {c['text']}; border: 1px solid {c['border']};
            padding: 6px; border-radius: 8px;
        }}
        QMenu::item {{ padding: 8px 20px; border-radius: 6px; }}
        QMenu::item:selected {{ background: {c['blue_soft']}; color: {c['text']}; }}
        QMenu::item:disabled {{ color: {c['muted']}; }}
        QWidget#titleBar {{ background: {c['titlebar']}; border-bottom: 1px solid rgba(255,255,255,150); }}
        QLabel#brandTitle {{ font-size: 19px; font-weight: 700; }}
        QToolButton#titleToolButton, QToolButton#minButton, QToolButton#maxButton, QToolButton#closeButton {{
            background: transparent; border: none; border-radius: 8px; width: 38px; height: 34px;
        }}
        QToolButton#titleToolButton:hover, QToolButton#minButton:hover, QToolButton#maxButton:hover {{ background: {c['blue_soft']}; }}
        QToolButton#closeButton:hover {{ background: {c['danger']}; }}
        QWidget#sidebar {{ background: {c['sidebar']}; border-right: 1px solid rgba(255,255,255,150); }}
        QPushButton#navButton {{
            text-align: left; padding: 0 18px; min-height: 56px; border: none; border-radius: 10px;
            background: transparent; color: {c['text']}; font-size: 15px; font-weight: 600;
        }}
        QPushButton#navButton:hover {{ background: {c['blue_soft']}; }}
        QPushButton#navButton:checked {{ background: {c['blue_soft']}; color: {c['blue']}; border-left: 3px solid {c['blue']}; }}
        QLabel#statusDot {{ background: {c['green']}; border-radius: 5px; }}
        QLabel#statusText {{ color: {c['muted']}; font-size: 13px; }}
        QLabel#sidebarHint {{ color: {c['muted']}; font-size: 12px; padding-left: 18px; }}
        QLabel#pageTitle {{ font-size: 29px; font-weight: 700; }}
        QLabel#pageSubtitle {{ color: {c['muted']}; font-size: 15px; }}
        QToolButton#headerAction {{ background: transparent; border: none; border-radius: 8px; width: 38px; height: 38px; }}
        QToolButton#headerAction:hover {{ background: {c['blue_soft']}; }}
        QFrame#contentPanel, QFrame#inspectorPanel {{ background: {c['surface']}; border: 1px solid {c['border']}; border-radius: 10px; }}
        QTableWidget#fileTable {{ background: {c['surface']}; border: none; border-radius: 10px; selection-background-color: {c['blue_soft']}; selection-color: {c['text']}; }}
        QTableWidget#fileTable::item {{ border-bottom: 1px solid {c['border']}; padding: 8px; }}
        QTableWidget#fileTable::item:selected {{ color: {c['text']}; }}
        QHeaderView::section {{ background: {c['surface']}; color: {c['muted']}; border: none; border-bottom: 1px solid {c['border']}; padding: 14px 8px; font-weight: 600; }}
        QTableCornerButton::section {{ background: {c['surface']}; border: none; border-bottom: 1px solid {c['border']}; }}
        QLabel#targetChip {{ padding: 7px 10px; border-radius: 7px; font-weight: 650; }}
        QLabel#targetChip[tone="blue"] {{ color: {c['blue']}; background: {c['blue_soft']}; }}
        QLabel#targetChip[tone="green"] {{ color: {c['green']}; background: {c['green_soft']}; }}
        QLabel#targetChip[tone="warning"] {{ color: #A46600; background: #FFF4D6; }}
        QLabel#emptyTitle {{ font-size: 20px; font-weight: 700; }}
        QLabel#emptyHint {{ color: {c['muted']}; }}
        QLabel#safeHint {{ color: {c['green']}; font-size: 12px; font-weight: 650; }}
        QLabel#inspectorTitle {{ font-size: 18px; font-weight: 700; }}
        QLabel#helperLead {{ color: {c['muted']}; font-size: 13px; line-height: 1.5; }}
        QFrame#statusCard {{ border: none; border-radius: 9px; background: {c['blue_soft']}; }}
        QFrame#statusCard[tone="lavender"] {{ background: {'#292647' if c['window'] == '#0F1726' else '#F0ECFF'}; }}
        QFrame#statusCard[tone="mint"] {{ background: {c['green_soft']}; }}
        QLabel#statusValue {{ font-size: 18px; font-weight: 800; color: {c['blue']}; }}
        QLabel#statusCaption {{ font-size: 10px; color: {c['muted']}; }}
        QFrame#promptRow {{ background: {c['surface_alt']}; border: 1px solid {c['border']}; border-radius: 9px; }}
        QLabel#promptText {{ font-size: 13px; font-weight: 650; }}
        QCheckBox::indicator {{ width: 34px; height: 18px; border-radius: 9px; background: {c['border']}; }}
        QCheckBox::indicator:checked {{ background: {c['blue']}; }}
        QFrame#undoCard {{ background: {'#252B43' if c['window'] == '#0F1726' else '#F4F0FF'}; border: 1px solid {'#494B73' if c['window'] == '#0F1726' else '#E5DCFF'}; border-radius: 9px; }}
        QLabel#undoTitle {{ color: {'#C4B5FD' if c['window'] == '#0F1726' else '#6845D6'}; font-weight: 750; }}
        QLabel#undoCopy {{ color: {c['muted']}; font-size: 12px; }}
        QFrame#divider {{ background: {c['border']}; border: none; max-height: 1px; }}
        QLabel#previewFileName {{ font-size: 16px; font-weight: 700; }}
        QLabel#fieldLabel {{ color: {c['muted']}; font-size: 13px; margin-top: 4px; }}
        QLabel#fieldValue {{ color: {c['text']}; line-height: 1.4; }}
        QLabel#targetValue {{ color: {c['blue']}; font-weight: 650; }}
        QLabel#confidenceText {{ color: {c['blue']}; font-weight: 700; min-width: 40px; }}
        QProgressBar {{ min-height: 6px; max-height: 6px; border: none; border-radius: 3px; background: {c['border']}; }}
        QProgressBar::chunk {{ background: {c['blue']}; border-radius: 3px; }}
        QComboBox#targetCombo {{ min-height: 40px; padding: 0 42px 0 12px; border: 1px solid {c['border']}; border-radius: 8px; background: {c['surface']}; }}
        QComboBox::drop-down {{
            subcontrol-origin: padding; subcontrol-position: top right; width: 34px;
            background: {c['surface_alt']}; border: none; border-left: 1px solid {c['border']};
            border-top-right-radius: 7px; border-bottom-right-radius: 7px;
        }}
        QComboBox::drop-down:hover {{ background: {c['blue_soft']}; }}
        QComboBox::down-arrow {{ width: 10px; height: 10px; }}
        QComboBox QAbstractItemView {{
            background-color: {c['surface']}; color: {c['text']}; border: 1px solid {c['border']};
            border-radius: 8px; selection-background-color: {c['blue_soft']}; selection-color: {c['text']};
            outline: none; padding: 6px; show-decoration-selected: 1;
        }}
        QComboBox QAbstractItemView::item {{ min-height: 30px; padding: 6px 10px; border-radius: 5px; }}
        QComboBox QAbstractItemView::item:hover {{ background-color: {c['surface_alt']}; }}
        QComboBox QAbstractItemView::item:selected {{ background-color: {c['blue_soft']}; color: {c['text']}; }}
        QPushButton#primaryButton, QPushButton#batchPrimaryButton {{ background: {c['blue']}; color: white; border: none; border-radius: 8px; min-height: 42px; padding: 0 20px; font-weight: 700; }}
        QPushButton#primaryButton:hover, QPushButton#batchPrimaryButton:hover {{ background: #075ECF; }}
        QPushButton#primaryButton:disabled, QPushButton#batchPrimaryButton:disabled {{ background: {c['border']}; color: {c['muted']}; }}
        QPushButton#secondaryButton {{ background: {c['surface']}; color: {c['text']}; border: 1px solid {c['border']}; border-radius: 8px; min-height: 40px; padding: 0 16px; }}
        QPushButton#secondaryButton:hover {{ background: {c['blue_soft']}; border-color: {c['blue']}; }}
        QPushButton#dangerButton {{ background: transparent; color: {c['danger']}; border: 1px solid {c['danger']}; border-radius: 8px; min-height: 40px; padding: 0 14px; font-weight: 650; }}
        QPushButton#dangerButton:hover {{ background: {c['danger']}; color: white; }}
        QPushButton#dangerButton:disabled {{ color: {c['muted']}; border-color: {c['border']}; background: transparent; }}
        QPushButton#linkButton {{ background: transparent; color: {c['blue']}; border: none; padding: 4px 0; }}
        QPushButton#linkButton:hover {{ text-decoration: underline; }}
        QFrame#batchBar {{ background: {c['surface']}; border: 1px solid {c['border']}; border-bottom: none; border-top-left-radius: 10px; border-top-right-radius: 10px; }}
        QLabel#batchSummary {{ font-size: 15px; font-weight: 600; }}
        QLabel#batchHint {{ color: {c['muted']}; font-size: 13px; margin-left: 12px; }}
        QPushButton#batchPrimaryButton {{ min-width: 350px; min-height: 54px; font-size: 16px; }}
        QFrame#rulesListPanel, QFrame#ruleEditorPanel, QFrame#ruleInspectorPanel {{
            background: {c['surface']}; border: 1px solid {c['border']}; border-radius: 14px;
        }}
        QFrame#ruleEditorSurface, QFrame#contentPanel, QFrame#inspectorPanel {{
            background: {c['surface']}; border: 1px solid {c['border']}; border-radius: 14px;
        }}
        QScrollArea#automationScroll, QScrollArea#automationScroll > QWidget > QWidget {{ background: transparent; border: none; }}
        QWidget#conditionRow {{ background: transparent; }}
        QLabel#flowBadge {{ min-width: 5px; max-width: 5px; min-height: 24px; max-height: 24px; border-radius: 2px; color: transparent; }}
        QLabel#flowBadge[tone="blue"] {{ background: {c['blue']}; }}
        QLabel#flowBadge[tone="mint"] {{ background: {c['green']}; }}
        QLabel#flowBadge[tone="lavender"] {{ background: {'#A78BFA' if c['window'] == '#0F1726' else '#8B6CF0'}; }}
        QFrame#safetyBanner {{ background: {c['green_soft']}; border: 1px solid {'#285544' if c['window'] == '#0F1726' else '#CDEEDD'}; border-radius: 9px; color: {c['green']}; }}
        QLabel#mutedLabel {{ color: {c['muted']}; }}
        QListWidget#previewList, QTableWidget#governanceTable {{
            background: {c['surface']}; color: {c['text']}; border: none; outline: none;
            selection-background-color: {c['blue_soft']}; selection-color: {c['text']};
        }}
        QListWidget#previewList::item {{ padding: 10px 6px; border-bottom: 1px solid {c['border']}; }}
        QTableWidget#governanceTable::item {{ padding: 4px 7px; border-bottom: 1px solid {c['border']}; color: {c['text']}; }}
        QTableWidget#governanceTable::item:selected {{ color: {c['text']}; }}
        QRadioButton {{ spacing: 9px; padding: 10px; }}
        QRadioButton::indicator {{ width: 18px; height: 18px; }}
        QScrollArea#rulesWorkspaceScroll {{ background: transparent; border: none; }}
        QScrollArea#rulesWorkspaceScroll > QWidget > QWidget {{ background: transparent; }}
        QFrame#ruleSummaryCard {{ background: {c['blue_soft']}; border: 1px solid transparent; border-radius: 10px; min-width: 132px; }}
        QFrame#ruleSummaryCard[tone="mint"] {{ background: {c['green_soft']}; }}
        QFrame#ruleSummaryCard[tone="lavender"] {{ background: {'#292647' if c['window'] == '#0F1726' else '#F1ECFF'}; }}
        QFrame#ruleSummaryCard[tone="cyan"] {{ background: {'#173544' if c['window'] == '#0F1726' else '#E9F8FF'}; }}
        QLabel#ruleSummaryValue {{ color: {c['blue']}; font-size: 18px; font-weight: 800; }}
        QLabel#ruleSummaryCaption {{ color: {c['muted']}; font-size: 11px; }}
        QFrame#ruleHero {{ background: {c['surface_alt']}; border: 1px solid {c['border']}; border-radius: 10px; }}
        QLabel#ruleEyebrow {{ color: {c['muted']}; font-size: 11px; }}
        QLabel#groupBadge {{ color: {c['blue']}; font-size: 14px; font-weight: 750; }}
        QLabel#stepBadge {{ background: {c['blue']}; color: white; border-radius: 12px; font-size: 12px; font-weight: 800; }}
        QLabel#stepTitle {{ font-size: 14px; font-weight: 750; }}
        QLabel#stepDescription {{ color: {c['muted']}; font-size: 11px; }}
        QFrame#ruleHealthCard {{ background: {c['green_soft']}; border: 1px solid {'#285544' if c['window'] == '#0F1726' else '#CDEEDD'}; border-radius: 10px; }}
        QLabel#healthTitle {{ color: {c['green']}; font-size: 13px; font-weight: 750; }}
        QLabel#healthCopy {{ color: {c['muted']}; font-size: 11px; }}
        QWidget#metricItem {{ background: transparent; border-right: 1px solid {c['border']}; }}
        QLabel#sectionTitle {{ font-size: 18px; font-weight: 700; }}
        QLabel#captionLabel {{ color: {c['muted']}; font-size: 13px; font-weight: 600; margin-top: 6px; }}
        QLabel#panelHint, QLabel#metricCaption {{ color: {c['muted']}; font-size: 12px; }}
        QLabel#successHint {{ color: {c['green']}; font-size: 13px; font-weight: 650; }}
        QLabel#metricValue {{ color: {c['blue']}; font-size: 17px; font-weight: 700; }}
        QLabel#detailText {{ color: {c['muted']}; line-height: 1.6; }}
        QLineEdit#searchField, QLineEdit#ruleName, QFrame#ruleBlock QLineEdit, QFrame#ruleBlock QComboBox,
        QFrame#ruleGroupBlock QLineEdit, QFrame#ruleGroupBlock QComboBox, QFrame#ruleGroupBlock QSpinBox,
        QFrame#rulesListPanel QComboBox {{
            min-height: 42px; padding: 0 12px; background: {c['surface']}; color: {c['text']};
            border: 1px solid {c['border']}; border-radius: 8px;
        }}
        QFrame#ruleBlock QComboBox, QFrame#ruleGroupBlock QComboBox, QFrame#rulesListPanel QComboBox {{
            padding: 0 42px 0 12px;
        }}
        QLineEdit#searchField:focus, QLineEdit#ruleName:focus, QFrame#ruleBlock QLineEdit:focus,
        QFrame#ruleBlock QComboBox:focus, QFrame#ruleGroupBlock QLineEdit:focus, QFrame#ruleGroupBlock QComboBox:focus,
        QFrame#ruleGroupBlock QSpinBox:focus, QFrame#rulesListPanel QComboBox:focus {{ border-color: {c['blue']}; }}
        QComboBox#ruleFilter {{ min-width: 96px; }}
        QFrame#ruleBlock, QFrame#ruleGroupBlock {{ background: {c['surface_alt']}; border: 1px solid {c['border']}; border-radius: 11px; }}
        QLabel#andBadge {{ color: {c['muted']}; background: {c['surface']}; border: 1px solid {c['border']}; border-radius: 6px; font-weight: 700; }}
        QToolButton#removeRulePart {{ background: transparent; border: none; padding: 4px; }}
        QToolButton#removeRulePart:hover {{ background: {c['blue_soft']}; border-radius: 5px; }}
        QToolButton#rulesMoreButton {{ min-height: 40px; padding: 0 10px; background: transparent; color: {c['muted']}; border: none; }}
        QToolButton#rulesMoreButton:hover {{ background: {c['blue_soft']}; color: {c['blue']}; border-radius: 7px; }}
        QTableWidget#ruleTable {{ background: {c['surface']}; border: 1px solid {c['border']}; border-radius: 8px; selection-background-color: {c['blue_soft']}; selection-color: {c['text']}; }}
        QTableWidget#ruleTable::item {{ border-bottom: 1px solid {c['border']}; padding: 10px 7px; }}
        QTableWidget#ruleTable::item:selected {{ color: {c['text']}; }}
        QFrame#previewRow {{ border-bottom: 1px solid {c['border']}; }}
        QLabel#previewName {{ font-size: 13px; font-weight: 600; }}
        QLabel#matchBadge {{ color: {c['green']}; background: {c['green_soft']}; border-radius: 6px; padding: 4px 7px; font-size: 11px; }}
        QCheckBox#ruleSwitch {{ spacing: 6px; }}
        QCheckBox#ruleSwitch::indicator {{ width: 34px; height: 18px; border-radius: 9px; background: {c['border']}; }}
        QCheckBox#ruleSwitch::indicator:checked {{ background: {c['blue']}; }}
        QFrame#ruleEditorPanel QPushButton#secondaryButton {{ min-width: 112px; }}
        QFrame#ruleEditorPanel QPushButton#dangerButton {{ min-width: 104px; }}
        QFrame#ruleEditorPanel QPushButton#primaryButton {{ min-width: 210px; }}
        """

    def _center(self):
        screen = QApplication.primaryScreen()
        if not screen:
            return
        geo = screen.availableGeometry()
        # 首次打开保留可见桌面边距，避免看起来像不可调整的全屏窗口。
        max_width = max(self.minimumWidth(), int(geo.width() * 0.90))
        max_height = max(self.minimumHeight(), int(geo.height() * 0.90))
        self.resize(min(self.width(), max_width), min(self.height(), max_height))
        self.move(geo.center() - self.rect().center())

    def _toggle_max_restore(self):
        if self._manual_maximized or self.isMaximized():
            self.showNormal()
            if self._normal_geometry is not None:
                self.setGeometry(self._normal_geometry)
            self._manual_maximized = False
        else:
            self._normal_geometry = self.geometry()
            screen = QApplication.screenAt(self.frameGeometry().center()) or QApplication.primaryScreen()
            if screen:
                # Frameless 窗口的 showMaximized 在部分 Windows 环境会覆盖任务栏。
                # 使用 availableGeometry 明确限制在桌面工作区内。
                self.setGeometry(screen.availableGeometry())
                self._manual_maximized = True
        self.refresh_theme()

    def nativeEvent(self, event_type, message):
        """为 Windows 无边框工作台恢复系统级边缘/角落拖拽缩放。"""
        if os.name == "nt" and not self._manual_maximized and not self.isMaximized():
            try:
                msg = ctypes.wintypes.MSG.from_address(int(message))
                if msg.message == 0x0084:  # WM_NCHITTEST
                    x = ctypes.c_short(msg.lParam & 0xFFFF).value
                    y = ctypes.c_short((msg.lParam >> 16) & 0xFFFF).value
                    rect = self.frameGeometry()
                    border = max(6, round(8 * self.devicePixelRatioF()))
                    left = x < rect.left() + border
                    right = x >= rect.right() - border
                    top = y < rect.top() + border
                    bottom = y >= rect.bottom() - border
                    if top and left:
                        return True, 13  # HTTOPLEFT
                    if top and right:
                        return True, 14  # HTTOPRIGHT
                    if bottom and left:
                        return True, 16  # HTBOTTOMLEFT
                    if bottom and right:
                        return True, 17  # HTBOTTOMRIGHT
                    if left:
                        return True, 10  # HTLEFT
                    if right:
                        return True, 11  # HTRIGHT
                    if top:
                        return True, 12  # HTTOP
                    if bottom:
                        return True, 15  # HTBOTTOM
            except (AttributeError, TypeError, ValueError, OSError):
                pass
        return super().nativeEvent(event_type, message)

    def showEvent(self, event):
        super().showEvent(event)
        QTimer.singleShot(0, lambda: self._backdrop.apply(self, bool(ui_module._current_theme_is_dark)))

    def resizeEvent(self, event):
        compact = event.size().width() < 1240
        if compact != self._compact_layout:
            self._compact_layout = compact
            self.sidebar.setFixedWidth(76 if compact else 240)
            for key, button in self._nav_buttons.items():
                button.setText("" if compact else self._nav_labels[key])
                button.setToolTip(self._nav_labels[key])
            if hasattr(self, "inspector_panel"):
                self.inspector_panel.setVisible(not compact)
        super().resizeEvent(event)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and event.position().y() <= 72:
            self._dragging = True
            self._drag_offset = event.position().toPoint()
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._dragging and event.buttons() & Qt.MouseButton.LeftButton and not self.isMaximized() and not self._manual_maximized:
            self.move(event.globalPosition().toPoint() - self._drag_offset)
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        self._dragging = False
        super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and event.position().y() <= 72:
            self._toggle_max_restore()
            event.accept()
            return
        super().mouseDoubleClickEvent(event)
