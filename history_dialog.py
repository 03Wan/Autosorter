import os
from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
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
            color: {theme['accent']};
            background: transparent; border: none;
        }}
        QTableWidget {{
            background-color: {theme['list_bg']};
            gridline-color: {theme['border_color']};
            border: 1px solid {theme['border_color']};
            border-radius: 8px;
            font-size: 12px;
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
            color: {theme['btn_cancel_txt']};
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
            font-weight: 900; font-size: 13px;
        }}
        QPushButton:hover {{ background-color: {theme['list_select']}; }}
        QPushButton#btnClose {{
            background-color: {theme['btn_cancel_bg']};
            color: {theme['btn_cancel_txt']};
            border: 1px solid {theme['border_color']};
        }}
    """

class HistoryDialog(QDialog):
    def __init__(self, db, parent=None):
        super().__init__(parent)
        self.db = db
        self.init_ui()
        self.refresh_data()
        self._center()

    def init_ui(self):
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.Dialog)
        self.setFixedSize(850, 520)
        
        theme = get_current_theme()
        self.setStyleSheet(_history_stylesheet(theme))

        outer = QVBoxLayout(self)
        outer.setContentsMargins(25, 25, 25, 25)
        outer.setSpacing(15)

        # Header
        hl = QHBoxLayout()
        title = QLabel("📋 操作历史记录 (最近 100 条)")
        title.setObjectName("title")
        title.setContentsMargins(0, 0, 0, 10)
        hl.addWidget(title)
        hl.addStretch()
        outer.addLayout(hl)

        # Table
        self.table = QTableWidget()
        self.table.setColumnCount(4)
        self.table.setHorizontalHeaderLabels(["⏰ 时间", "📑 原始路径 / 动作", "🎯 目标路径", "🛠 类型"])
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setShowGrid(False)
        self.table.verticalHeader().setVisible(False)
        
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        
        outer.addWidget(self.table)

        # Bottom
        bl = QHBoxLayout()
        bl.addStretch()
        self.btn_close = QPushButton("退出查看")
        self.btn_close.setObjectName("btnClose")
        self.btn_close.setFixedWidth(120)
        self.btn_close.clicked.connect(self.close)
        bl.addWidget(self.btn_close)
        outer.addLayout(bl)

    def refresh_data(self):
        history = self.db.get_history(100)
        self.table.setRowCount(len(history))
        
        theme = get_current_theme()
        for i, row in enumerate(history):
            # 时间
            t_item = QTableWidgetItem(row['ts'])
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
                'rename': '✏️ 重命名',
                'delete': '🗑️ 删除',
                'undo': '⏪ 撤销'
            }
            type_text = op_map.get(row['op_type'], row['op_type'])
            type_item = QTableWidgetItem(type_text)
            type_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self.table.setItem(i, 3, type_item)

    def _center(self):
        geo = QGuiApplication.primaryScreen().availableGeometry()
        self.move((geo.width() - self.width()) // 2, (geo.height() - self.height()) // 2)
