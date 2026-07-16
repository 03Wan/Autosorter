import os
from collections import defaultdict
from typing import Optional

from PyQt6.QtCore import Qt, QPoint, QSize, QFileInfo
from PyQt6.QtGui import QIcon
from PyQt6.QtWidgets import (
    QApplication,
    QAbstractItemView,
    QComboBox,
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
from ui import get_app_icon_path, themed_information


ROLE_PATH = int(Qt.ItemDataRole.UserRole)
ROLE_TARGET = ROLE_PATH + 1
ROLE_TARGET_NAME = ROLE_PATH + 2


class ModernWorkspaceWindow(QDialog):
    """Autosorter 的主工作台：文件队列、整理预览、历史和设置。"""

    def __init__(self, controller):
        super().__init__()
        self.controller = controller
        self.settings_panel: Optional[SettingsDialog] = None
        self.history_panel: Optional[HistoryDialog] = None
        self.scan_panel = None
        self.current_files: list[str] = []
        self.source_label = "监听目录"
        self._dragging = False
        self._drag_offset = QPoint()
        self._file_icon_provider = QFileIconProvider()
        self._nav_buttons: dict[str, QPushButton] = {}
        self._pages: dict[str, QWidget] = {}
        self._build_ui()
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
        self.resize(1440, 960)
        self.setMinimumSize(1120, 720)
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
        bar.setFixedHeight(68)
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
        self.theme_menu = QMenu(self)
        self.theme_menu.addAction("浅色", lambda: self.controller.set_theme_mode("light"))
        self.theme_menu.addAction("深色", lambda: self.controller.set_theme_mode("dark"))
        self.theme_menu.addAction("跟随系统", lambda: self.controller.set_theme_mode("system"))
        self.theme_button.setMenu(self.theme_menu)
        self.theme_button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        layout.addWidget(self.theme_button)

        for name, icon, callback in (
            ("minButton", QStyle.StandardPixmap.SP_TitleBarMinButton, self.showMinimized),
            ("maxButton", QStyle.StandardPixmap.SP_TitleBarMaxButton, self._toggle_max_restore),
            ("closeButton", QStyle.StandardPixmap.SP_TitleBarCloseButton, self.close),
        ):
            button = QToolButton()
            button.setObjectName(name)
            button.setIcon(self._icon(icon))
            button.setIconSize(QSize(16, 16))
            button.clicked.connect(callback)
            layout.addWidget(button)
        return bar

    def _build_sidebar(self) -> QWidget:
        sidebar = QWidget()
        sidebar.setObjectName("sidebar")
        sidebar.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        sidebar.setFixedWidth(232)
        layout = QVBoxLayout(sidebar)
        layout.setContentsMargins(12, 28, 12, 24)
        layout.setSpacing(8)

        entries = (
            ("scan", "待整理", QStyle.StandardPixmap.SP_FileDialogListView),
            ("history", "历史", QStyle.StandardPixmap.SP_FileDialogDetailedView),
            ("rules", "规则", QStyle.StandardPixmap.SP_DirHomeIcon),
            ("settings", "设置", QStyle.StandardPixmap.SP_FileDialogInfoView),
        )
        for key, label, icon_name in entries:
            button = QPushButton(label)
            button.setObjectName("navButton")
            button.setCheckable(True)
            button.setIcon(self._icon(icon_name))
            button.setIconSize(QSize(22, 22))
            button.clicked.connect(lambda _checked=False, page=key: self.open_tab(page))
            self._nav_buttons[key] = button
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

        undo_hint = QLabel("所有操作均可撤销")
        undo_hint.setObjectName("sidebarHint")
        layout.addWidget(undo_hint)
        return sidebar

    def _build_pending_page(self) -> QWidget:
        page = QWidget()
        page.setObjectName("pendingPage")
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
        self.file_table.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        header = self.file_table.horizontalHeader()
        header.setFixedHeight(56)
        header.setSectionsClickable(True)
        header.sectionClicked.connect(self._header_clicked)
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Fixed)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Fixed)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.Fixed)
        header.setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(4, QHeaderView.ResizeMode.Fixed)
        self.file_table.setColumnWidth(0, 270)
        self.file_table.setColumnWidth(1, 170)
        self.file_table.setColumnWidth(2, 86)
        self.file_table.setColumnWidth(4, 44)
        self.file_table.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.file_table.itemSelectionChanged.connect(self._update_inspector)
        self.file_table.itemChanged.connect(self._update_batch_summary)
        self.file_table.cellClicked.connect(self._handle_table_click)
        layout.addWidget(self.file_table)

        self.empty_state = QWidget()
        empty_layout = QVBoxLayout(self.empty_state)
        empty_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        empty_icon = QLabel()
        empty_icon.setPixmap(self._icon(QStyle.StandardPixmap.SP_DirIcon).pixmap(54, 54))
        empty_icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        empty_title = QLabel("这里已经很整洁")
        empty_title.setObjectName("emptyTitle")
        empty_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        empty_hint = QLabel("监听到的新文件会出现在这里，也可以立即扫描一个文件夹。")
        empty_hint.setObjectName("emptyHint")
        empty_hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        empty_scan = QPushButton("立即扫描")
        empty_scan.setObjectName("primaryButton")
        empty_scan.clicked.connect(lambda: self.controller.scan_unclassified_files())
        empty_layout.addWidget(empty_icon)
        empty_layout.addSpacing(10)
        empty_layout.addWidget(empty_title)
        empty_layout.addWidget(empty_hint)
        empty_layout.addSpacing(14)
        empty_layout.addWidget(empty_scan, 0, Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.empty_state)
        self.empty_state.hide()
        return panel

    def _build_inspector(self) -> QWidget:
        panel = QFrame()
        panel.setObjectName("inspectorPanel")
        panel.setFixedWidth(370)
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(22, 20, 22, 20)
        layout.setSpacing(12)

        header = QHBoxLayout()
        title = QLabel("整理预览")
        title.setObjectName("inspectorTitle")
        header.addWidget(title)
        header.addStretch(1)
        layout.addLayout(header)
        divider = QFrame()
        divider.setObjectName("divider")
        divider.setFrameShape(QFrame.Shape.HLine)
        layout.addWidget(divider)

        self.preview_name = QLabel("请选择一个文件")
        self.preview_name.setObjectName("previewFileName")
        self.preview_name.setWordWrap(True)
        layout.addWidget(self.preview_name)
        layout.addSpacing(8)

        layout.addWidget(self._field_label("当前路径"))
        self.preview_path = QLabel("—")
        self.preview_path.setObjectName("fieldValue")
        self.preview_path.setWordWrap(True)
        layout.addWidget(self.preview_path)

        layout.addSpacing(8)
        layout.addWidget(self._field_label("推荐目标位置"))
        self.preview_target = QLabel("—")
        self.preview_target.setObjectName("targetValue")
        self.preview_target.setWordWrap(True)
        layout.addWidget(self.preview_target)

        layout.addSpacing(8)
        layout.addWidget(self._field_label("推荐原因"))
        self.preview_reason = QLabel("等待选择文件")
        self.preview_reason.setObjectName("fieldValue")
        layout.addWidget(self.preview_reason)

        layout.addWidget(self._field_label("置信度"))
        confidence_row = QHBoxLayout()
        self.preview_confidence_text = QLabel("—")
        self.preview_confidence_text.setObjectName("confidenceText")
        self.preview_confidence = QProgressBar()
        self.preview_confidence.setRange(0, 100)
        self.preview_confidence.setValue(0)
        self.preview_confidence.setTextVisible(False)
        confidence_row.addWidget(self.preview_confidence_text)
        confidence_row.addWidget(self.preview_confidence, 1)
        layout.addLayout(confidence_row)

        layout.addWidget(self._field_label("选择目标位置"))
        self.target_combo = QComboBox()
        self.target_combo.setObjectName("targetCombo")
        self.target_combo.currentIndexChanged.connect(self._target_combo_changed)
        layout.addWidget(self.target_combo)
        browse = QPushButton("浏览其他文件夹…")
        browse.setObjectName("linkButton")
        browse.clicked.connect(self._browse_target)
        layout.addWidget(browse, 0, Qt.AlignmentFlag.AlignLeft)
        layout.addStretch(1)

        actions = QHBoxLayout()
        self.defer_button = QPushButton("暂不处理")
        self.defer_button.setObjectName("secondaryButton")
        self.defer_button.clicked.connect(self._defer_current)
        self.confirm_button = QPushButton("确认整理")
        self.confirm_button.setObjectName("primaryButton")
        self.confirm_button.clicked.connect(self._confirm_current)
        actions.addWidget(self.defer_button)
        actions.addWidget(self.confirm_button)
        layout.addLayout(actions)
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
        reversible = QLabel("所有操作均可撤销")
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
        self.file_table.blockSignals(True)
        self.file_table.setRowCount(0)
        for path in self.current_files:
            if not path:
                continue
            row = self.file_table.rowCount()
            self.file_table.insertRow(row)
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
            source_item.setToolTip(os.path.dirname(path))
            self.file_table.setItem(row, 1, source_item)
            self.file_table.setItem(row, 2, QTableWidgetItem(self._format_size(path)))

            target_item = QTableWidgetItem(self._icon(QStyle.StandardPixmap.SP_DirIcon), target_name)
            target_item.setData(ROLE_TARGET, target)
            self.file_table.setItem(row, 3, target_item)
            self.file_table.setCellWidget(row, 3, self._target_chip(target_name, weak))

            menu_item = QTableWidgetItem("•••")
            menu_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self.file_table.setItem(row, 4, menu_item)

        self.file_table.blockSignals(False)
        has_files = self.file_table.rowCount() > 0
        self.file_table.horizontalHeaderItem(0).setText(f"全选（{self.file_table.rowCount()} 个）")
        self.file_table.setVisible(has_files)
        self.empty_state.setVisible(not has_files)
        self.batch_button.setEnabled(has_files)
        self.defer_button.setEnabled(has_files)
        self.confirm_button.setEnabled(has_files)
        if has_files:
            self.file_table.selectRow(0)
        else:
            self._clear_inspector()
        self._update_batch_summary()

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
        item = self.file_table.item(row, 0)
        path = item.data(ROLE_PATH)
        target = item.data(ROLE_TARGET)
        target_name = item.data(ROLE_TARGET_NAME)
        _, top_hit, total_hit = self.controller.executor.db.get_recommendation_stats(path)
        confidence = int(round((top_hit / total_hit) * 100)) if total_hit else 72
        reason = f"根据 {total_hit} 次历史操作" if total_hit else "根据文件类型与本地规则"

        self.preview_name.setText(os.path.basename(path))
        self.preview_path.setText(path)
        self.preview_target.setText(target)
        self.preview_reason.setText(reason)
        self.preview_confidence_text.setText(f"{confidence}%")
        self.preview_confidence.setValue(confidence)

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

    def _clear_inspector(self):
        self.preview_name.setText("请选择一个文件")
        self.preview_path.setText("—")
        self.preview_target.setText("—")
        self.preview_reason.setText("等待选择文件")
        self.preview_confidence_text.setText("—")
        self.preview_confidence.setValue(0)
        self.target_combo.clear()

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
        for target, paths in buckets.items():
            existing = [path for path in paths if os.path.exists(path)]
            if existing and self.controller.executor.move_files(existing, target, action_type="move"):
                moved_paths.extend(path for path in existing if not os.path.exists(path))
        if moved_paths:
            self.controller.show_success_toast()
            self.controller.tray_icon.showMessage("整理完成", f"已整理 {len(moved_paths)} 个文件")
            self._remove_paths(moved_paths)

    def _handle_table_click(self, row: int, column: int):
        if column != 4:
            return
        menu = QMenu(self)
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

    def open_all_tabs(self, current: str = "scan"):
        self.open_tab(current)

    def open_tab(self, name: str):
        key = name if name in {"scan", "history", "settings", "rules"} else "scan"
        if key == "history":
            page = self._ensure_history_page()
        elif key == "settings":
            page = self._ensure_settings_page()
        elif key == "rules":
            page = self._ensure_settings_page()
            key = "settings"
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
        colors = {
            "window": "#111827" if dark else "#F7FAFF",
            "surface": "#172033" if dark else "#FFFFFF",
            "surface_alt": "#1D2940" if dark else "#F2F7FD",
            "sidebar": "#18243A" if dark else "#F4F8FD",
            "titlebar": "#1B2A44" if dark else "#EAF4FF",
            "text": "#EEF5FF" if dark else "#142033",
            "muted": "#A9B8CE" if dark else "#5F6F84",
            "border": "#33445F" if dark else "#D8E2EF",
            "blue": "#2F8CFF" if dark else "#0969E8",
            "blue_soft": "#253D61" if dark else "#E7F1FF",
            "green": "#63D69B" if dark else "#15945C",
            "green_soft": "#183C33" if dark else "#E7F7EF",
            "danger": "#FF7E86" if dark else "#D83B45",
        }
        self.setStyleSheet(self._stylesheet(colors))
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
        QDialog, QWidget#body, QWidget#pendingPage, QStackedWidget#workspaceStack {{ background: {c['window']}; color: {c['text']}; }}
        QWidget {{ font-family: "Microsoft YaHei UI", "Microsoft YaHei", "Segoe UI"; font-size: 14px; color: {c['text']}; }}
        QWidget#titleBar {{ background: {c['titlebar']}; border-bottom: 1px solid {c['border']}; }}
        QLabel#brandTitle {{ font-size: 19px; font-weight: 700; }}
        QToolButton#titleToolButton, QToolButton#minButton, QToolButton#maxButton, QToolButton#closeButton {{
            background: transparent; border: none; border-radius: 8px; width: 38px; height: 34px;
        }}
        QToolButton#titleToolButton:hover, QToolButton#minButton:hover, QToolButton#maxButton:hover {{ background: {c['blue_soft']}; }}
        QToolButton#closeButton:hover {{ background: {c['danger']}; }}
        QWidget#sidebar {{ background: {c['sidebar']}; border-right: 1px solid {c['border']}; }}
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
        QLabel#inspectorTitle {{ font-size: 18px; font-weight: 700; }}
        QFrame#divider {{ background: {c['border']}; border: none; max-height: 1px; }}
        QLabel#previewFileName {{ font-size: 16px; font-weight: 700; }}
        QLabel#fieldLabel {{ color: {c['muted']}; font-size: 13px; margin-top: 4px; }}
        QLabel#fieldValue {{ color: {c['text']}; line-height: 1.4; }}
        QLabel#targetValue {{ color: {c['blue']}; font-weight: 650; }}
        QLabel#confidenceText {{ color: {c['blue']}; font-weight: 700; min-width: 40px; }}
        QProgressBar {{ min-height: 6px; max-height: 6px; border: none; border-radius: 3px; background: {c['border']}; }}
        QProgressBar::chunk {{ background: {c['blue']}; border-radius: 3px; }}
        QComboBox#targetCombo {{ min-height: 40px; padding: 0 12px; border: 1px solid {c['border']}; border-radius: 7px; background: {c['surface']}; }}
        QComboBox#targetCombo::drop-down {{ border: none; width: 28px; }}
        QComboBox QAbstractItemView {{ background: {c['surface']}; color: {c['text']}; border: 1px solid {c['border']}; selection-background-color: {c['blue_soft']}; }}
        QPushButton#primaryButton, QPushButton#batchPrimaryButton {{ background: {c['blue']}; color: white; border: none; border-radius: 8px; min-height: 42px; padding: 0 20px; font-weight: 700; }}
        QPushButton#primaryButton:hover, QPushButton#batchPrimaryButton:hover {{ background: #075ECF; }}
        QPushButton#primaryButton:disabled, QPushButton#batchPrimaryButton:disabled {{ background: {c['border']}; color: {c['muted']}; }}
        QPushButton#secondaryButton {{ background: {c['surface']}; color: {c['text']}; border: 1px solid {c['border']}; border-radius: 8px; min-height: 40px; padding: 0 16px; }}
        QPushButton#secondaryButton:hover {{ background: {c['blue_soft']}; border-color: {c['blue']}; }}
        QPushButton#linkButton {{ background: transparent; color: {c['blue']}; border: none; padding: 4px 0; }}
        QPushButton#linkButton:hover {{ text-decoration: underline; }}
        QFrame#batchBar {{ background: {c['surface']}; border: 1px solid {c['border']}; border-bottom: none; border-top-left-radius: 10px; border-top-right-radius: 10px; }}
        QLabel#batchSummary {{ font-size: 15px; font-weight: 600; }}
        QLabel#batchHint {{ color: {c['muted']}; font-size: 13px; margin-left: 12px; }}
        QPushButton#batchPrimaryButton {{ min-width: 350px; min-height: 54px; font-size: 16px; }}
        """

    def _center(self):
        screen = QApplication.primaryScreen()
        if not screen:
            return
        geo = screen.availableGeometry()
        self.move(geo.center() - self.rect().center())

    def _toggle_max_restore(self):
        if self.isMaximized():
            self.showNormal()
        else:
            self.showMaximized()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and event.position().y() <= 68:
            self._dragging = True
            self._drag_offset = event.position().toPoint()
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._dragging and event.buttons() & Qt.MouseButton.LeftButton and not self.isMaximized():
            self.move(event.globalPosition().toPoint() - self._drag_offset)
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        self._dragging = False
        super().mouseReleaseEvent(event)
