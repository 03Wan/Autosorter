import os
from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QFrame, QTableWidget, QTableWidgetItem, QHeaderView,
    QLineEdit, QComboBox, QMessageBox,
    QAbstractItemView, QWidget
)
from PyQt6.QtCore import Qt, pyqtSignal, QPoint
from PyQt6.QtGui import QGuiApplication, QIcon, QPixmap

from ui import (
    get_current_theme,
    get_app_icon_path,
    get_asset_path,
    FONT_TITLE,
    FONT_SUBTITLE,
    BUTTON_HEIGHT,
    themed_information,
    themed_question,
)

def _history_stylesheet(theme: dict) -> str:
    return f"""
        QDialog {{
            background: {theme['bg_color']};
        }}
        QWidget {{
            background: transparent;
            color: {theme['text_color']};
            font-family: "Microsoft YaHei", "Segoe UI";
        }}
        #rootCard {{
            background-color: {theme['panel_bg'] if 'panel_bg' in theme else theme['bg_color']};
            border: 1px solid {theme['border_color']};
            border-radius: 10px;
        }}
        QLabel#title {{
            font-size: {FONT_TITLE}px; font-weight: 900;
            color: {theme['text_color']};
            background: transparent; border: none;
        }}
        QLabel#historySubtitle {{ color: {theme['muted_text']}; font-size: 14px; }}
        QTableWidget {{
            background-color: {theme['list_bg']};
            gridline-color: {theme['border_color']};
            border: 1px solid {theme['border_color']};
            border-radius: 8px;
            font-size: {FONT_SUBTITLE + 1}px;
            color: {theme['text_color']};
            outline: none;
        }}
        QTableWidget::item {{
            padding: 10px;
            border-bottom: 1px solid {theme['border_color']};
        }}
        QTableWidget::item:selected {{
            background-color: {theme['list_select']};
            color: {theme['text_color']};
        }}
        QHeaderView::section {{
            background-color: {theme['list_hover']};
            color: {theme['text_color']};
            padding: 10px;
            border: none;
            border-right: 1px solid {theme['border_color']};
            font-weight: bold;
            font-size: {FONT_SUBTITLE}px;
        }}
        QLineEdit, QComboBox {{
            background-color: {theme['list_bg']};
            border: 1px solid {theme['border_color']};
            border-radius: 6px;
            padding: 7px 10px;
            color: {theme['text_color']};
            font-size: {FONT_SUBTITLE}px;
        }}
        QLineEdit:focus, QComboBox:focus {{
            border: 1px solid #89B4FA;
        }}
        QComboBox::drop-down {{
            border: none;
            width: 26px;
            background: transparent;
        }}
        QComboBox QAbstractItemView {{
            background-color: {theme['list_bg']};
            color: {theme['text_color']};
            border: 1px solid {theme['border_color']};
            border-radius: 8px;
            selection-background-color: {theme['list_select']};
            selection-color: {theme['text_color']};
            outline: none;
            padding: 6px;
            show-decoration-selected: 1;
        }}
        QComboBox QAbstractItemView::item {{ min-height: 30px; padding: 7px 10px; border-radius: 5px; }}
        QComboBox QAbstractItemView::item:hover {{ background-color: {theme['list_hover']}; }}
        QPushButton {{
            background-color: {theme['btn_bg']};
            color: {theme['btn_text']};
            border: none; padding: 10px 20px;
            border-radius: 7px;
            font-weight: 900; font-size: {FONT_SUBTITLE}px;
            min-height: {BUTTON_HEIGHT}px;
        }}
        QPushButton:hover {{ background-color: {theme['list_select']}; }}
        QPushButton:disabled {{
            background-color: {theme['border_color']};
            color: {theme['muted_text']};
            border: 1px solid {theme['border_color']};
        }}
        QPushButton#historyPrimary {{ background: {theme['accent']}; color: #FFFFFF; border: none; }}
        QPushButton#historyPrimary:hover {{ background: {theme['accent_2']}; }}
        QPushButton#historySecondary {{ background: {theme['btn_cancel_bg']}; color: {theme['btn_cancel_txt']}; border: 1px solid {theme['border_color']}; }}
        QPushButton#btnClose {{
            background-color: {theme['btn_cancel_bg']};
            color: {theme['btn_cancel_txt']};
            border: 1px solid {theme['border_color']};
        }}
        QPushButton#btnRefreshCompact {{
            min-height: 34px;
            max-height: 34px;
            min-width: 78px;
            max-width: 78px;
            border-radius: 9px;
            padding: 0 10px;
            font-size: 13px;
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
            background-color: {theme['list_select']};
        }}
        QPushButton#windowBtnClose:hover {{
            background-color: #E64553;
            color: #FFFFFF;
            border: 1px solid #E64553;
        }}
        QWidget#historyEmpty {{ background: {theme['list_bg']}; border: 1px solid {theme['border_color']}; border-radius: 10px; }}
        QLabel#historyEmptyTitle {{ font-size: 20px; font-weight: 800; color: {theme['text_color']}; }}
        QLabel#historyEmptyHint {{ color: {theme['muted_text']}; font-size: 14px; }}
    """

class HistoryDialog(QDialog):
    sig_undo_records = pyqtSignal(list)

    def __init__(self, db, parent=None):
        super().__init__(parent)
        self.db = db
        self._all_history: list[dict] = []
        self._embedded_mode = False
        self._dragging = False
        self._drag_offset = QPoint()
        self.init_ui()
        self.refresh_data()
        self._center()

    def set_embedded_mode(self, embedded: bool):
        self._embedded_mode = embedded
        for btn_name in ("btn_min", "btn_max", "btn_close_win", "btn_close"):
            btn = getattr(self, btn_name, None)
            if btn:
                # 嵌入到工作台标签页时隐藏窗口级控制按钮。
                btn.setVisible(not embedded)
        if hasattr(self, "outer_layout"):
            margins = (20, 30, 20, 20) if embedded else (10, 10, 10, 10)
            self.outer_layout.setContentsMargins(*margins)
        if embedded:
            self.setMinimumSize(0, 0)

    def refresh_theme(self):
        theme = get_current_theme()
        self.setStyleSheet(_history_stylesheet(theme))
        if hasattr(self, "combo_filter"):
            self.combo_filter.view().setStyleSheet(
                f"""
                QAbstractItemView {{
                    background-color: {theme['list_bg']};
                    color: {theme['text_color']};
                    border: 1px solid {theme['border_color']};
                    selection-background-color: {theme['list_select']};
                    selection-color: {theme['text_color']};
                }}
                """
            )

    def init_ui(self):
        self.setWindowTitle("Autosorter - 历史记录")
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, False)
        icon_path = get_app_icon_path()
        if icon_path:
            self.setWindowIcon(QIcon(icon_path))
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.Window
        )
        self.resize(980, 620)
        self.setMinimumSize(820, 520)
        
        theme = get_current_theme()
        self.setStyleSheet(_history_stylesheet(theme))

        outer = QVBoxLayout(self)
        self.outer_layout = outer
        outer.setContentsMargins(10, 10, 10, 10)
        outer.setSpacing(0)

        root_card = QFrame()
        root_card.setObjectName("rootCard")
        body = QVBoxLayout(root_card)
        body.setContentsMargins(22, 22, 22, 18)
        body.setSpacing(15)

        header_bar = QHBoxLayout()
        header_bar.addStretch()
        self.btn_min = QPushButton("−")
        self.btn_min.setObjectName("windowBtn")
        self.btn_min.setToolTip("最小化")
        self.btn_max = QPushButton("□")
        self.btn_max.setObjectName("windowBtn")
        self.btn_max.setToolTip("最大化/还原")
        self.btn_close_win = QPushButton("×")
        self.btn_close_win.setObjectName("windowBtnClose")
        self.btn_close_win.setToolTip("关闭")
        self.btn_min.setFixedSize(40, 34)
        self.btn_max.setFixedSize(40, 34)
        self.btn_close_win.setFixedSize(40, 34)
        self.btn_min.clicked.connect(self.showMinimized)
        self.btn_max.clicked.connect(self._toggle_max_restore)
        self.btn_close_win.clicked.connect(self.close)
        header_bar.addWidget(self.btn_min)
        header_bar.addWidget(self.btn_max)
        header_bar.addWidget(self.btn_close_win)
        body.addLayout(header_bar)

        # Header
        hl = QHBoxLayout()
        title_group = QVBoxLayout()
        title_group.setSpacing(4)
        title = QLabel("历史记录")
        title.setObjectName("title")
        subtitle = QLabel("查看最近 100 条整理操作，并在需要时撤销")
        subtitle.setObjectName("historySubtitle")
        title_group.addWidget(title)
        title_group.addWidget(subtitle)
        hl.addLayout(title_group)
        hl.addStretch()
        self.btn_refresh = QPushButton("刷新")
        self.btn_refresh.setObjectName("btnRefreshCompact")
        self.btn_refresh.setFixedSize(78, 34)
        self.btn_refresh.clicked.connect(self.refresh_data)
        hl.addWidget(self.btn_refresh)
        self.lbl_count = QLabel("显示 0 / 0")
        self.lbl_count.setObjectName("countHint")
        self.lbl_count.setStyleSheet(f"font-size: {FONT_SUBTITLE}px; color: {theme['muted_text']};")
        hl.addWidget(self.lbl_count)
        body.addLayout(hl)

        # Filter
        fl = QHBoxLayout()
        self.combo_filter = QComboBox()
        self.combo_filter.setAccessibleName("历史类型筛选")
        self.combo_filter.addItem("全部类型", "all")
        self.combo_filter.addItem("归类", "move")
        self.combo_filter.addItem("新建归类", "new")
        self.combo_filter.addItem("重命名", "rename")
        self.combo_filter.addItem("删除", "delete")
        self.combo_filter.addItem("撤销", "undo")
        self.combo_filter.currentIndexChanged.connect(self.apply_filters)

        self.edit_filter = QLineEdit()
        self.edit_filter.setAccessibleName("历史关键词筛选")
        self.edit_filter.setPlaceholderText("按文件名或路径筛选")
        self.edit_filter.textChanged.connect(self.apply_filters)

        fl.addWidget(self.combo_filter)
        fl.addWidget(self.edit_filter, stretch=1)
        body.addLayout(fl)

        # Table
        self.table = QTableWidget()
        self.table.setAccessibleName("历史记录列表")
        self.table.setColumnCount(4)
        self.table.setHorizontalHeaderLabels(["时间", "原始路径 / 动作", "目标路径", "类型"])
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.table.setShowGrid(False)
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(42)
        
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        
        body.addWidget(self.table)

        self.empty_state = QWidget()
        self.empty_state.setObjectName("historyEmpty")
        empty_layout = QVBoxLayout(self.empty_state)
        empty_layout.setContentsMargins(24, 28, 24, 28)
        empty_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        illustration = QLabel()
        asset = get_asset_path("empty_sorting_illustration.png")
        if asset:
            illustration.setPixmap(QPixmap(asset).scaled(
                430, 210, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation
            ))
        illustration.setAlignment(Qt.AlignmentFlag.AlignCenter)
        empty_title = QLabel("还没有整理记录")
        empty_title.setObjectName("historyEmptyTitle")
        empty_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        empty_hint = QLabel("完成第一次整理后，操作记录会出现在这里，并可随时撤销。")
        empty_hint.setObjectName("historyEmptyHint")
        empty_hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        empty_layout.addWidget(illustration)
        empty_layout.addSpacing(2)
        empty_layout.addWidget(empty_title)
        empty_layout.addWidget(empty_hint)
        body.addWidget(self.empty_state, 1)

        # Bottom
        bl = QHBoxLayout()
        self.btn_undo_one = QPushButton("撤销选中")
        self.btn_undo_one.setObjectName("historyPrimary")
        self.btn_undo_one.clicked.connect(self.undo_selected)
        self.btn_undo_multi = QPushButton("撤销全部筛选结果")
        self.btn_undo_multi.setObjectName("historySecondary")
        self.btn_undo_multi.clicked.connect(self.undo_filtered)
        bl.addWidget(self.btn_undo_one)
        bl.addWidget(self.btn_undo_multi)
        bl.addStretch()
        self.btn_close = QPushButton("关闭")
        self.btn_close.setObjectName("btnClose")
        self.btn_close.setFixedWidth(120)
        self.btn_close.clicked.connect(self.close)
        bl.addWidget(self.btn_close)
        body.addLayout(bl)
        outer.addWidget(root_card)

    def refresh_data(self):
        self._all_history = self.db.get_history(100)
        self.apply_filters()

    def apply_filters(self):
        history = list(self._all_history)

        op_filter = self.combo_filter.currentData() if hasattr(self, "combo_filter") else "all"
        keyword = (self.edit_filter.text().strip().lower() if hasattr(self, "edit_filter") else "")

        if op_filter and op_filter != "all":
            history = [h for h in history if (h.get("op_type") or "").lower() == op_filter]

        if keyword:
            history = [
                h
                for h in history
                if keyword in os.path.basename(h.get("old_path") or "").lower()
                or keyword in os.path.basename(h.get("new_path") or "").lower()
                or keyword in (h.get("old_path") or "").lower()
                or keyword in (h.get("new_path") or "").lower()
                or keyword in (h.get("ts") or "").lower()
                or keyword in (h.get("op_type") or "").lower()
                or keyword in (h.get("error") or "").lower()
            ]

        self.table.setRowCount(len(history))

        for i, row in enumerate(history):
            # 时间
            t_item = QTableWidgetItem(row.get('ts') or "-")
            t_item.setData(Qt.ItemDataRole.UserRole, row)
            self.table.setItem(i, 0, t_item)
            
            # 原始
            old_path = row.get('old_path') or ""
            old_item = QTableWidgetItem(os.path.basename(old_path) or "-")
            old_item.setToolTip(old_path)
            self.table.setItem(i, 1, old_item)
            
            # 目标
            new_path = row.get('new_path') or ""
            new_item = QTableWidgetItem(os.path.basename(new_path) or "-")
            new_item.setToolTip(new_path)
            self.table.setItem(i, 2, new_item)
            
            # 类型映射
            op_map = {
                'move': '归类',
                'new': '新建归类',
                'rename': '重命名',
                'delete': '删除',
                'undo': '撤销'
            }
            raw_type = (row.get('op_type') or "").lower()
            type_text = op_map.get(raw_type, raw_type or "-")
            if row.get("status") == "undone" or row.get("undone_at"):
                type_text += "（已撤销）"
            elif row.get("status") == "failed":
                type_text += "（失败）"
            type_item = QTableWidgetItem(type_text)
            type_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            if row.get("error"):
                type_item.setToolTip(f"失败原因：{row['error']}")
            self.table.setItem(i, 3, type_item)

        if hasattr(self, "lbl_count"):
            self.lbl_count.setText(f"显示 {len(history)} / {len(self._all_history)}")
        self.table.setVisible(bool(history))
        self.empty_state.setVisible(not history)
        has_undoable = any(
            (row.get("op_type") or "").lower() in ("move", "new", "rename", "delete")
            and (row.get("status") or "completed") == "completed"
            and not row.get("undone_at")
            for row in history
        )
        self.btn_undo_one.setEnabled(has_undoable)
        self.btn_undo_multi.setEnabled(has_undoable)

    def _selected_records(self) -> list[dict]:
        rows = sorted({idx.row() for idx in self.table.selectionModel().selectedRows()})
        records: list[dict] = []
        for r in rows:
            item = self.table.item(r, 0)
            if not item:
                continue
            row = item.data(Qt.ItemDataRole.UserRole)
            if isinstance(row, dict):
                records.append(row)
        return records

    def _filtered_records(self) -> list[dict]:
        records: list[dict] = []
        for r in range(self.table.rowCount()):
            item = self.table.item(r, 0)
            if not item:
                continue
            row = item.data(Qt.ItemDataRole.UserRole)
            if isinstance(row, dict):
                records.append(row)
        return records

    def undo_selected(self):
        records = self._selected_records()
        if not records:
            themed_information(self, "提示", "请先选中至少一条记录")
            return
        undoable = [
            r for r in records
            if (r.get("op_type") or "").lower() in ("move", "new", "rename")
            or (r.get("op_type") or "").lower() == "delete"
            if (r.get("status") or "completed") == "completed" and not r.get("undone_at")
        ]
        if not undoable:
            themed_information(self, "不可撤销", "当前选中记录不支持撤销（例如撤销记录本身）")
            return
        reply = themed_question(self, "确认撤销", f"确认撤销选中的 {len(undoable)} 条记录吗？")
        if reply != QMessageBox.StandardButton.Yes:
            return
        self.sig_undo_records.emit(undoable)

    def undo_filtered(self):
        records = self._filtered_records()
        if not records:
            themed_information(self, "提示", "当前筛选结果为空")
            return
        undoable = [
            r for r in records
            if (r.get("op_type") or "").lower() in ("move", "new", "rename")
            or (r.get("op_type") or "").lower() == "delete"
            if (r.get("status") or "completed") == "completed" and not r.get("undone_at")
        ]
        if not undoable:
            themed_information(self, "不可撤销", "当前筛选结果不包含可撤销记录")
            return
        reply = themed_question(self, "确认撤销", f"确认撤销当前筛选结果中的 {len(undoable)} 条记录吗？")
        if reply != QMessageBox.StandardButton.Yes:
            return
        self.sig_undo_records.emit(undoable)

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
            if pos.y() <= 64:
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
