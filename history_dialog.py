import os
from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
<<<<<<< HEAD
    QWidget, QFrame, QTableWidget, QTableWidgetItem, QHeaderView,
    QLineEdit, QComboBox, QMessageBox,
    QAbstractItemView
)
from PyQt6.QtCore import Qt, pyqtSignal, QPoint
from PyQt6.QtGui import QGuiApplication, QIcon

from ui import get_current_theme, apply_theme, get_app_icon_path, FONT_TITLE, FONT_SUBTITLE, BUTTON_HEIGHT

def _history_stylesheet(theme: dict) -> str:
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
            border-radius: 18px;
        }}
        QLabel.title {{
            font-size: {FONT_TITLE}px; font-weight: 900;
=======
    QWidget, QTableWidget, QTableWidgetItem, QHeaderView,
    QAbstractItemView
)
from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QGuiApplication, QColor, QFont

from ui import get_current_theme, apply_theme

def _history_stylesheet(theme: dict) -> str:
    return f"""
        QDialog, QWidget {{
            background-color: {theme['bg_color']};
            color: {theme['text_color']};
            font-family: "Microsoft YaHei", "Segoe UI";
        }}
        QLabel.title {{
            font-size: 18px; font-weight: 900;
>>>>>>> 39789e80306a9d141869f3a5d484dc14cd3f112d
            color: {theme['accent']};
            background: transparent; border: none;
        }}
        QTableWidget {{
            background-color: {theme['list_bg']};
            gridline-color: {theme['border_color']};
            border: 1px solid {theme['border_color']};
            border-radius: 8px;
<<<<<<< HEAD
            font-size: {FONT_SUBTITLE}px;
=======
            font-size: 12px;
>>>>>>> 39789e80306a9d141869f3a5d484dc14cd3f112d
            color: {theme['text_color']};
            outline: none;
        }}
        QTableWidget::item {{
            padding: 8px;
            border-bottom: 1px solid {theme['border_color']};
        }}
        QTableWidget::item:selected {{
            background-color: {theme['list_select']};
            color: {theme['text_color']};
        }}
        QHeaderView::section {{
            background-color: {theme['list_hover']};
<<<<<<< HEAD
            color: {theme['text_color']};
=======
            color: {theme['btn_cancel_txt']};
>>>>>>> 39789e80306a9d141869f3a5d484dc14cd3f112d
            padding: 8px;
            border: none;
            border-right: 1px solid {theme['border_color']};
            font-weight: bold;
        }}
        QPushButton {{
            background-color: {theme['btn_bg']};
            color: {theme['btn_text']};
            border: none; padding: 10px 20px;
            border-radius: 7px;
<<<<<<< HEAD
            font-weight: 900; font-size: {FONT_SUBTITLE}px;
            min-height: {BUTTON_HEIGHT}px;
=======
            font-weight: 900; font-size: 13px;
>>>>>>> 39789e80306a9d141869f3a5d484dc14cd3f112d
        }}
        QPushButton:hover {{ background-color: {theme['list_select']}; }}
        QPushButton#btnClose {{
            background-color: {theme['btn_cancel_bg']};
            color: {theme['btn_cancel_txt']};
            border: 1px solid {theme['border_color']};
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
            background-color: {theme['list_select']};
        }}
        QPushButton#windowBtnClose:hover {{
            background-color: #E64553;
            color: #FFFFFF;
            border: 1px solid #E64553;
        }}
    """

class HistoryDialog(QDialog):
    sig_undo_records = pyqtSignal(list)

    def __init__(self, db, parent=None):
        super().__init__(parent)
        self.db = db
        self._all_history: list[dict] = []
        self._dragging = False
        self._drag_offset = QPoint()
=======
    """

class HistoryDialog(QDialog):
    def __init__(self, db, parent=None):
        super().__init__(parent)
        self.db = db
>>>>>>> 39789e80306a9d141869f3a5d484dc14cd3f112d
        self.init_ui()
        self.refresh_data()
        self._center()

    def init_ui(self):
<<<<<<< HEAD
        self.setWindowTitle("Autosorter - 历史记录")
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        icon_path = get_app_icon_path()
        if icon_path:
            self.setWindowIcon(QIcon(icon_path))
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.Window
        )
        self.resize(980, 620)
        self.setMinimumSize(820, 520)
=======
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.Dialog)
        self.setFixedSize(850, 520)
>>>>>>> 39789e80306a9d141869f3a5d484dc14cd3f112d
        
        theme = get_current_theme()
        self.setStyleSheet(_history_stylesheet(theme))

        outer = QVBoxLayout(self)
<<<<<<< HEAD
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
        self.btn_max = QPushButton("□")
        self.btn_max.setObjectName("windowBtn")
        self.btn_close_win = QPushButton("×")
        self.btn_close_win.setObjectName("windowBtnClose")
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
        title = QLabel("操作历史记录（最近 100 条）")
=======
        outer.setContentsMargins(25, 25, 25, 25)
        outer.setSpacing(15)

        # Header
        hl = QHBoxLayout()
        title = QLabel("📋 操作历史记录 (最近 100 条)")
>>>>>>> 39789e80306a9d141869f3a5d484dc14cd3f112d
        title.setObjectName("title")
        title.setContentsMargins(0, 0, 0, 10)
        hl.addWidget(title)
        hl.addStretch()
<<<<<<< HEAD
        self.btn_refresh = QPushButton("刷新")
        self.btn_refresh.setFixedWidth(96)
        self.btn_refresh.clicked.connect(self.refresh_data)
        hl.addWidget(self.btn_refresh)
        body.addLayout(hl)

        # Filter
        fl = QHBoxLayout()
        self.combo_filter = QComboBox()
        self.combo_filter.addItem("全部类型", "all")
        self.combo_filter.addItem("归类", "move")
        self.combo_filter.addItem("新建归类", "new")
        self.combo_filter.addItem("重命名", "rename")
        self.combo_filter.addItem("删除", "delete")
        self.combo_filter.addItem("撤销", "undo")
        self.combo_filter.currentIndexChanged.connect(self.apply_filters)

        self.edit_filter = QLineEdit()
        self.edit_filter.setPlaceholderText("按文件名或路径筛选")
        self.edit_filter.textChanged.connect(self.apply_filters)

        fl.addWidget(self.combo_filter)
        fl.addWidget(self.edit_filter, stretch=1)
        body.addLayout(fl)
=======
        outer.addLayout(hl)
>>>>>>> 39789e80306a9d141869f3a5d484dc14cd3f112d

        # Table
        self.table = QTableWidget()
        self.table.setColumnCount(4)
<<<<<<< HEAD
        self.table.setHorizontalHeaderLabels(["时间", "原始路径 / 动作", "目标路径", "类型"])
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
=======
        self.table.setHorizontalHeaderLabels(["⏰ 时间", "📑 原始路径 / 动作", "🎯 目标路径", "🛠 类型"])
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
>>>>>>> 39789e80306a9d141869f3a5d484dc14cd3f112d
        self.table.setShowGrid(False)
        self.table.verticalHeader().setVisible(False)
        
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        
<<<<<<< HEAD
        body.addWidget(self.table)

        # Bottom
        bl = QHBoxLayout()
        self.btn_undo_one = QPushButton("撤销选中")
        self.btn_undo_one.clicked.connect(self.undo_selected)
        self.btn_undo_multi = QPushButton("撤销全部筛选结果")
        self.btn_undo_multi.clicked.connect(self.undo_filtered)
        bl.addWidget(self.btn_undo_one)
        bl.addWidget(self.btn_undo_multi)
        bl.addStretch()
        self.btn_close = QPushButton("关闭")
=======
        outer.addWidget(self.table)

        # Bottom
        bl = QHBoxLayout()
        bl.addStretch()
        self.btn_close = QPushButton("退出查看")
>>>>>>> 39789e80306a9d141869f3a5d484dc14cd3f112d
        self.btn_close.setObjectName("btnClose")
        self.btn_close.setFixedWidth(120)
        self.btn_close.clicked.connect(self.close)
        bl.addWidget(self.btn_close)
<<<<<<< HEAD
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
                if keyword in (h.get("old_path") or "").lower()
                or keyword in (h.get("new_path") or "").lower()
                or keyword in (h.get("ts") or "").lower()
            ]

        self.table.setRowCount(len(history))

        for i, row in enumerate(history):
            # 时间
            t_item = QTableWidgetItem(row['ts'])
            t_item.setData(Qt.ItemDataRole.UserRole, row)
=======
        outer.addLayout(bl)

    def refresh_data(self):
        history = self.db.get_history(100)
        self.table.setRowCount(len(history))
        
        theme = get_current_theme()
        for i, row in enumerate(history):
            # 时间
            t_item = QTableWidgetItem(row['ts'])
>>>>>>> 39789e80306a9d141869f3a5d484dc14cd3f112d
            self.table.setItem(i, 0, t_item)
            
            # 原始
            old_item = QTableWidgetItem(os.path.basename(row['old_path']))
            old_item.setToolTip(row['old_path'])
            self.table.setItem(i, 1, old_item)
            
            # 目标
            new_item = QTableWidgetItem(os.path.basename(row['new_path']))
            new_item.setToolTip(row['new_path'])
            self.table.setItem(i, 2, new_item)
            
            # 类型映射
            op_map = {
                'move': '📦 归类',
<<<<<<< HEAD
                'new': '📁 新建归类',
=======
>>>>>>> 39789e80306a9d141869f3a5d484dc14cd3f112d
                'rename': '✏️ 重命名',
                'delete': '🗑️ 删除',
                'undo': '⏪ 撤销'
            }
            type_text = op_map.get(row['op_type'], row['op_type'])
<<<<<<< HEAD
            if (row.get('op_type') or '').lower() == 'delete' and (row.get('new_path') or '').upper() == 'VOID':
                type_text = '🗑️ 删除（不可撤销）'
=======
>>>>>>> 39789e80306a9d141869f3a5d484dc14cd3f112d
            type_item = QTableWidgetItem(type_text)
            type_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self.table.setItem(i, 3, type_item)

<<<<<<< HEAD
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
            QMessageBox.information(None, "提示", "请先选中至少一条记录")
            return
        undoable = [
            r for r in records
            if (r.get("op_type") or "").lower() in ("move", "new", "rename")
            or ((r.get("op_type") or "").lower() == "delete" and (r.get("new_path") or "").upper() != "VOID")
        ]
        if not undoable:
            QMessageBox.information(None, "不可撤销", "当前选中记录不支持撤销（旧删除记录或撤销记录无法恢复）")
            return
        self.sig_undo_records.emit(undoable)

    def undo_filtered(self):
        records = self._filtered_records()
        if not records:
            QMessageBox.information(None, "提示", "当前筛选结果为空")
            return
        undoable = [
            r for r in records
            if (r.get("op_type") or "").lower() in ("move", "new", "rename")
            or ((r.get("op_type") or "").lower() == "delete" and (r.get("new_path") or "").upper() != "VOID")
        ]
        if not undoable:
            QMessageBox.information(None, "不可撤销", "当前筛选结果不包含可撤销记录")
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
        if event.button() == Qt.MouseButton.LeftButton:
            pos = event.position().toPoint()
            if pos.y() <= 64:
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
    def _center(self):
        geo = QGuiApplication.primaryScreen().availableGeometry()
        self.move((geo.width() - self.width()) // 2, (geo.height() - self.height()) // 2)
>>>>>>> 39789e80306a9d141869f3a5d484dc14cd3f112d
