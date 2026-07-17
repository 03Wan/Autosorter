from __future__ import annotations

import copy
import json
from pathlib import Path

from PyQt6.QtCore import Qt, pyqtSignal, QFileInfo
from PyQt6.QtGui import QColor, QBrush
from PyQt6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFileIconProvider,
    QFrame,
    QHeaderView,
    QHBoxLayout,
    QGridLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QStyle,
    QTableWidget,
    QTableWidgetItem,
    QToolButton,
    QMenu,
    QMessageBox,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from rule_engine import rule_matches, validate_rule, validate_rules

ROLE_RULE_INDEX = int(Qt.ItemDataRole.UserRole)
ROLE_GROUP = ROLE_RULE_INDEX + 1


DEFAULT_RULES = [
    {
        "name": "PDF → PDF 文档",
        "group": "文件类型",
        "field": "文件扩展名",
        "operator": "是",
        "value": ".pdf",
        "action": "移动到",
        "target": str(Path.home() / "Documents" / "PDF文档"),
        "enabled": True,
        "stats": {"hits": 0, "last_run": None},
        "status": "正常",
    },
    {
        "name": "Word → 文档/工作",
        "group": "文件类型",
        "field": "文件扩展名",
        "operator": "包含",
        "value": ".doc, .docx",
        "action": "移动到",
        "target": str(Path.home() / "Documents" / "工作"),
        "enabled": True,
        "stats": {"hits": 0, "last_run": None},
        "status": "正常",
    },
    {
        "name": "Excel → 财务/报表",
        "group": "文件类型",
        "field": "文件扩展名",
        "operator": "包含",
        "value": ".xls, .xlsx, .csv",
        "action": "移动到",
        "target": str(Path.home() / "Documents" / "财务" / "报表"),
        "enabled": True,
        "stats": {"hits": 0, "last_run": None},
        "status": "正常",
    },
    {
        "name": "图片 → 图片/手机照片",
        "group": "文件类型",
        "field": "文件扩展名",
        "operator": "包含",
        "value": ".jpg, .png, .heic",
        "action": "移动到",
        "target": str(Path.home() / "Pictures" / "手机照片"),
        "enabled": True,
        "stats": {"hits": 0, "last_run": None},
        "status": "正常",
    },
    {
        "name": "下载的大文件先确认",
        "group": "自定义",
        "field": "文件大小",
        "operator": "大于",
        "value": "100 MB",
        "action": "进入待整理",
        "target": "待整理工作台",
        "enabled": True,
        "stats": {"hits": 0, "last_run": None},
        "status": "正常",
    },
    {
        "name": "临时压缩包延后处理",
        "group": "自定义",
        "field": "文件扩展名",
        "operator": "包含",
        "value": ".zip, .rar, .7z",
        "action": "进入待整理",
        "target": "待整理工作台",
        "enabled": False,
        "stats": {"hits": 0, "last_run": None},
        "status": "已停用",
    },
    {
        "name": "压缩包 → 压缩包",
        "group": "文件类型",
        "field": "文件扩展名",
        "operator": "包含",
        "value": ".zip, .rar, .7z",
        "action": "移动到",
        "target": str(Path.home() / "Documents" / "压缩包"),
        "enabled": True,
        "stats": {"hits": 0, "last_run": None},
        "status": "正常",
    },
    {
        "name": "视频 → 媒体/视频",
        "group": "文件类型",
        "field": "文件扩展名",
        "operator": "包含",
        "value": ".mp4, .mov, .mkv",
        "action": "移动到",
        "target": str(Path.home() / "Videos"),
        "enabled": False,
        "stats": {"hits": 0, "last_run": None},
        "status": "已停用",
    },
    {
        "name": "下载文件夹 → 下载归档",
        "group": "来源位置",
        "field": "来源位置",
        "operator": "是",
        "value": "下载",
        "action": "移动到",
        "target": str(Path.home() / "Documents" / "下载归档"),
        "enabled": True,
        "stats": {"hits": 0, "last_run": None},
        "status": "正常",
    },
    {
        "name": "桌面临时文件 → 待整理",
        "group": "来源位置",
        "field": "来源位置",
        "operator": "是",
        "value": "桌面",
        "action": "进入待整理",
        "target": "待整理工作台",
        "enabled": True,
        "stats": {"hits": 0, "last_run": None},
        "status": "正常",
    },
    {
        "name": "微信接收文件 → 微信文件",
        "group": "来源位置",
        "field": "来源位置",
        "operator": "包含",
        "value": "WeChat Files",
        "action": "移动到",
        "target": str(Path.home() / "Documents" / "微信文件"),
        "enabled": True,
        "stats": {"hits": 0, "last_run": None},
        "status": "正常",
    },
]


class RulesPage(QWidget):
    """面向普通用户的可视化规则检查器。"""

    sig_rules_changed = pyqtSignal(list)

    def __init__(self, rules: list[dict] | None = None, parent=None):
        super().__init__(parent)
        # None 表示首次启动，使用默认规则；空列表表示用户主动删除了全部
        # 规则，必须原样保留并呈现空状态。
        source = DEFAULT_RULES if rules is None else rules
        self.rules = copy.deepcopy(source)
        self.current_index: int | None = 0 if self.rules else None
        self._building = False
        self._collapsed_groups: set[str] = set()
        self._file_icons = QFileIconProvider()
        self._build_ui()
        self._refresh_list()

    def _build_ui(self):
        self.setObjectName("rulesPage")
        root = QVBoxLayout(self)
        root.setContentsMargins(20, 26, 20, 20)
        root.setSpacing(16)

        heading = QHBoxLayout()
        heading_text = QVBoxLayout()
        heading_text.setSpacing(4)
        title = QLabel("规则")
        title.setObjectName("pageTitle")
        subtitle = QLabel("创建、检查和管理文件整理规则")
        subtitle.setObjectName("pageSubtitle")
        heading_text.addWidget(title)
        heading_text.addWidget(subtitle)
        heading.addLayout(heading_text)
        heading.addStretch(1)
        self.test_button = QPushButton("测试规则")
        self.test_button.setObjectName("secondaryButton")
        self.test_button.setIcon(self.style().standardIcon(QStyle.StandardPixmap.SP_MediaPlay))
        self.test_button.clicked.connect(self._test_rule)
        self.new_button = QPushButton("新建规则")
        self.new_button.setObjectName("primaryButton")
        self.new_button.setIcon(self.style().standardIcon(QStyle.StandardPixmap.SP_FileIcon))
        self.new_button.clicked.connect(self._new_rule)
        header_test = QPushButton("测试规则")
        header_test.setObjectName("secondaryButton")
        header_test.setIcon(self.style().standardIcon(QStyle.StandardPixmap.SP_MediaPlay))
        header_test.clicked.connect(self._test_rule)
        header_new = QPushButton("新建规则")
        header_new.setObjectName("primaryButton")
        header_new.setIcon(self.style().standardIcon(QStyle.StandardPixmap.SP_FileIcon))
        header_new.clicked.connect(self._new_rule)
        heading.addWidget(header_test)
        heading.addWidget(header_new)
        root.addLayout(heading)

        columns_host = QWidget()
        columns_host.setMinimumHeight(520)
        columns = QHBoxLayout(columns_host)
        columns.setContentsMargins(0, 0, 0, 0)
        columns.setSpacing(14)
        columns.addWidget(self._build_rule_list(), 29)
        columns.addWidget(self._build_editor(), 48)
        columns.addWidget(self._build_inspector(), 27)
        workspace_scroll = QScrollArea()
        workspace_scroll.setObjectName("rulesWorkspaceScroll")
        workspace_scroll.setFrameShape(QFrame.Shape.NoFrame)
        workspace_scroll.setWidgetResizable(True)
        workspace_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        workspace_scroll.setWidget(columns_host)
        root.addWidget(workspace_scroll, 1)

    def _panel(self, object_name: str) -> tuple[QFrame, QVBoxLayout]:
        panel = QFrame()
        panel.setObjectName(object_name)
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(18, 18, 18, 18)
        layout.setSpacing(14)
        return panel, layout

    def _summary_card(self, value: str, caption: str, tone: str) -> QFrame:
        card = QFrame()
        card.setObjectName("ruleSummaryCard")
        card.setProperty("tone", tone)
        box = QVBoxLayout(card)
        box.setContentsMargins(14, 10, 14, 10)
        box.setSpacing(1)
        value_label = QLabel(value)
        value_label.setObjectName("ruleSummaryValue")
        caption_label = QLabel(caption)
        caption_label.setObjectName("ruleSummaryCaption")
        box.addWidget(value_label)
        box.addWidget(caption_label)
        return card

    def _build_rule_list(self) -> QWidget:
        panel, layout = self._panel("rulesListPanel")
        panel.setMinimumWidth(270)
        panel.setMaximumWidth(340)
        top = QHBoxLayout()
        top.setSpacing(8)
        self.search = QLineEdit()
        self.search.setObjectName("searchField")
        self.search.setAccessibleName("搜索规则")
        self.search.setPlaceholderText("搜索规则名称或条件…")
        self.search.textChanged.connect(self._refresh_list)
        self.group_filter = QComboBox()
        self.group_filter.setObjectName("ruleFilter")
        self.group_filter.setAccessibleName("规则分组筛选")
        self.group_filter.addItems(["筛选", "全部", "文件类型", "来源位置", "自定义"])
        self.group_filter.currentTextChanged.connect(self._refresh_list)
        top.addWidget(self.search, 1)
        top.addWidget(self.group_filter)
        layout.addLayout(top)

        self.rule_table = QTableWidget(0, 3)
        self.rule_table.setObjectName("ruleTable")
        self.rule_table.setHorizontalHeaderLabels(["规则", "状态", "命中"])
        self.rule_table.horizontalHeader().hide()
        self.rule_table.verticalHeader().setVisible(False)
        self.rule_table.setShowGrid(False)
        self.rule_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.rule_table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.rule_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.rule_table.verticalHeader().setDefaultSectionSize(44)
        self.rule_table.horizontalHeader().setStretchLastSection(False)
        self.rule_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.rule_table.setColumnWidth(1, 66)
        self.rule_table.setColumnWidth(2, 50)
        self.rule_table.itemSelectionChanged.connect(self._selection_changed)
        self.rule_table.cellClicked.connect(self._rule_table_clicked)
        layout.addWidget(self.rule_table, 1)

        footer = QHBoxLayout()
        footer.setSpacing(8)
        footer.addWidget(self.new_button)
        import_button = QPushButton("导入规则")
        import_button.setObjectName("secondaryButton")
        import_button.setIcon(self.style().standardIcon(QStyle.StandardPixmap.SP_DialogOpenButton))
        import_button.clicked.connect(self._show_import_hint)
        footer.addWidget(import_button)
        more = QToolButton()
        more.setObjectName("rulesMoreButton")
        more.setText("更多")
        more.setToolTip("更多规则操作")
        more_menu = QMenu(more)
        more_menu.addAction("导出全部规则", self._export_rules)
        more_menu.addAction("恢复默认规则", self._restore_defaults)
        more.setMenu(more_menu)
        more.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        footer.addWidget(more)
        layout.addLayout(footer)
        return panel

    def _build_editor(self) -> QWidget:
        panel, layout = self._panel("ruleEditorPanel")
        self.editor_panel = panel
        panel.setMinimumWidth(460)
        layout.setSpacing(12)
        header = QHBoxLayout()
        title = QLabel("规则编辑")
        title.setObjectName("sectionTitle")
        header.addWidget(title)
        header.addStretch(1)
        enabled_label = QLabel("启用")
        enabled_label.setObjectName("panelHint")
        self.enabled = QCheckBox()
        self.enabled.setObjectName("ruleSwitch")
        self.enabled.setAccessibleName("启用当前规则")
        header.addWidget(enabled_label)
        header.addWidget(self.enabled)
        layout.addLayout(header)

        layout.addWidget(self._caption("规则名称"))
        self.name_edit = QLineEdit()
        self.name_edit.setObjectName("ruleName")
        self.name_edit.setAccessibleName("规则名称")
        layout.addWidget(self.name_edit)

        layout.addWidget(self._caption("如果满足以下条件"))
        condition = QFrame()
        condition.setObjectName("ruleGroupBlock")
        condition_layout = QVBoxLayout(condition)
        condition_layout.setContentsMargins(12, 12, 12, 12)
        condition_layout.setSpacing(8)

        first_row = QHBoxLayout()
        first_row.setSpacing(10)
        self.field_combo = QComboBox()
        self.field_combo.setMinimumWidth(112)
        self.field_combo.setAccessibleName("第一条件字段")
        self.field_combo.addItems(["文件扩展名", "文件名", "文件大小", "来源位置"])
        self.operator_combo = QComboBox()
        self.operator_combo.setMinimumWidth(82)
        self.operator_combo.setAccessibleName("第一条件运算符")
        self.operator_combo.addItems(["是", "包含", "大于", "小于"])
        self.value_edit = QLineEdit()
        self.value_edit.setAccessibleName("第一条件值")
        self.value_edit.setPlaceholderText("例如 .pdf")
        remove_first = QToolButton()
        remove_first.setObjectName("removeRulePart")
        remove_first.setIcon(self.style().standardIcon(QStyle.StandardPixmap.SP_TitleBarCloseButton))
        remove_first.clicked.connect(self.value_edit.clear)
        first_row.addWidget(self.field_combo)
        first_row.addWidget(self.operator_combo)
        first_row.addWidget(self.value_edit, 1)
        first_row.addWidget(remove_first)
        condition_layout.addLayout(first_row)

        and_label = QLabel("且")
        and_label.setObjectName("andBadge")
        and_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        and_label.setFixedSize(28, 24)
        condition_layout.addWidget(and_label, 0, Qt.AlignmentFlag.AlignLeft)

        self.second_condition = QWidget()
        second_row = QHBoxLayout(self.second_condition)
        second_row.setContentsMargins(0, 0, 0, 0)
        self.second_field = QComboBox()
        self.second_field.setAccessibleName("第二条件字段")
        self.second_field.addItems(["文件大小", "来源位置"])
        self.second_operator = QComboBox()
        self.second_operator.setAccessibleName("第二条件运算符")
        self.second_operator.addItems(["大于", "小于", "是"])
        self.second_value = QSpinBox()
        self.second_value.setAccessibleName("第二条件数值")
        self.second_value.setRange(1, 999999)
        self.second_value.setValue(100)
        self.second_unit = QComboBox()
        self.second_unit.setAccessibleName("第二条件单位")
        self.second_unit.addItems(["KB", "MB", "GB"])
        remove_second = QToolButton()
        remove_second.setObjectName("removeRulePart")
        remove_second.setIcon(self.style().standardIcon(QStyle.StandardPixmap.SP_TitleBarCloseButton))
        remove_second.clicked.connect(lambda: self.second_condition.setVisible(False))
        second_row.addWidget(self.second_field)
        second_row.addWidget(self.second_operator)
        second_row.addWidget(self.second_value)
        second_row.addWidget(self.second_unit)
        second_row.addWidget(remove_second)
        condition_layout.addWidget(self.second_condition)

        condition_links = QHBoxLayout()
        add_condition = QPushButton("添加条件")
        add_condition.setObjectName("linkButton")
        add_condition.clicked.connect(lambda: self.second_condition.setVisible(True))
        add_group = QPushButton("添加条件组")
        add_group.setObjectName("linkButton")
        add_group.clicked.connect(self._show_condition_hint)
        condition_links.addWidget(add_condition)
        condition_links.addWidget(add_group)
        condition_links.addStretch(1)
        condition_layout.addLayout(condition_links)
        layout.addWidget(condition)

        layout.addWidget(self._caption("则执行以下操作"))
        action = QFrame()
        action.setObjectName("ruleGroupBlock")
        action_layout = QHBoxLayout(action)
        action_layout.setContentsMargins(12, 12, 12, 12)
        action_layout.setSpacing(10)
        self.action_combo = QComboBox()
        self.action_combo.setMinimumWidth(112)
        self.action_combo.setAccessibleName("规则操作")
        self.action_combo.addItems(["移动到", "进入待整理"])
        self.target_edit = QLineEdit()
        self.target_edit.setAccessibleName("目标文件夹")
        self.target_edit.setPlaceholderText("选择目标文件夹")
        browse = QPushButton("浏览")
        browse.setObjectName("secondaryButton")
        browse.setIcon(self.style().standardIcon(QStyle.StandardPixmap.SP_DirOpenIcon))
        browse.clicked.connect(self._browse_target)
        remove_action = QToolButton()
        remove_action.setObjectName("removeRulePart")
        remove_action.setIcon(self.style().standardIcon(QStyle.StandardPixmap.SP_TitleBarCloseButton))
        remove_action.clicked.connect(self.target_edit.clear)
        action_layout.addWidget(self.action_combo)
        action_layout.addWidget(self.target_edit, 1)
        action_layout.addWidget(browse)
        action_layout.addWidget(remove_action)
        layout.addWidget(action)
        add_action = QPushButton("添加操作")
        add_action.setObjectName("linkButton")
        add_action.clicked.connect(lambda: self.save_state.setText("当前版本支持一个主要整理操作"))
        layout.addWidget(add_action, 0, Qt.AlignmentFlag.AlignLeft)

        layout.addWidget(self._caption("例外（可选）"))
        except_block = QFrame()
        except_block.setObjectName("ruleGroupBlock")
        except_layout = QHBoxLayout(except_block)
        except_layout.setContentsMargins(12, 12, 12, 12)
        except_layout.setSpacing(10)
        self.exception_operator = QComboBox()
        self.exception_operator.setMinimumWidth(132)
        self.exception_operator.setAccessibleName("例外条件运算符")
        self.exception_operator.addItems(["不包含关键词"])
        self.exception_edit = QLineEdit()
        self.exception_edit.setAccessibleName("例外关键词")
        self.exception_edit.setPlaceholderText("例如：草稿、临时、~$")
        remove_exception = QToolButton()
        remove_exception.setObjectName("removeRulePart")
        remove_exception.setIcon(self.style().standardIcon(QStyle.StandardPixmap.SP_TitleBarCloseButton))
        remove_exception.clicked.connect(self.exception_edit.clear)
        except_layout.addWidget(self.exception_operator)
        except_layout.addWidget(self.exception_edit, 1)
        except_layout.addWidget(remove_exception)
        layout.addWidget(except_block)
        add_exception = QPushButton("添加例外条件")
        add_exception.setObjectName("linkButton")
        add_exception.clicked.connect(lambda: self.exception_edit.setFocus())
        layout.addWidget(add_exception, 0, Qt.AlignmentFlag.AlignLeft)
        layout.addStretch(1)

        footer = QHBoxLayout()
        footer.addWidget(self.test_button)
        self.delete_button = QPushButton("删除规则")
        self.delete_button.setObjectName("dangerButton")
        self.delete_button.setAccessibleName("删除当前规则")
        self.delete_button.clicked.connect(self._delete_current)
        footer.addWidget(self.delete_button)
        self.save_button = QPushButton("保存更改")
        self.save_button.setObjectName("primaryButton")
        self.save_button.clicked.connect(self._save_current)
        footer.addWidget(self.save_button, 1)
        layout.addLayout(footer)
        self.save_state = QLabel("规则语法正确 · 最后保存：尚未保存")
        self.save_state.setObjectName("successHint")
        layout.addWidget(self.save_state)
        return panel

    def _build_inspector(self) -> QWidget:
        panel, layout = self._panel("ruleInspectorPanel")
        panel.setMinimumWidth(260)
        panel.setMaximumWidth(300)
        layout.setSpacing(10)
        header = QHBoxLayout()
        title = QLabel("规则检查器")
        title.setObjectName("sectionTitle")
        header.addWidget(title)
        header.addStretch(1)
        self.conflict = QLabel("无冲突")
        self.conflict.setObjectName("successHint")
        header.addWidget(self.conflict)
        layout.addLayout(header)

        divider = QFrame()
        divider.setObjectName("divider")
        divider.setFrameShape(QFrame.Shape.HLine)
        layout.addWidget(divider)

        metrics = QHBoxLayout()
        metrics.setSpacing(0)
        self.hit_value = self._metric("0", "命中次数")
        self.last_value = self._metric("—", "最近运行")
        self.status_value = self._metric("正常", "状态")
        metrics.addWidget(self.hit_value, 1)
        metrics.addWidget(self.last_value, 1)
        metrics.addWidget(self.status_value, 1)
        layout.addLayout(metrics)

        divider = QFrame()
        divider.setObjectName("divider")
        divider.setFrameShape(QFrame.Shape.HLine)
        layout.addWidget(divider)
        preview_title = QLabel("真实样本预览")
        preview_title.setObjectName("captionLabel")
        layout.addWidget(preview_title)
        self.preview_box = QVBoxLayout()
        self.preview_box.setSpacing(0)
        layout.addLayout(self.preview_box)
        layout.addStretch(1)

        details_divider = QFrame()
        details_divider.setObjectName("divider")
        details_divider.setFrameShape(QFrame.Shape.HLine)
        layout.addWidget(details_divider)
        details_title = QLabel("详情信息")
        details_title.setObjectName("sectionTitle")
        layout.addWidget(details_title)
        self.detail_text = QLabel()
        self.detail_text.setObjectName("detailText")
        self.detail_text.setWordWrap(True)
        layout.addWidget(self.detail_text)
        more_info = QPushButton("更多信息")
        more_info.setObjectName("linkButton")
        more_info.clicked.connect(lambda: self.save_state.setText("已显示当前规则的完整信息"))
        layout.addWidget(more_info, 0, Qt.AlignmentFlag.AlignLeft)
        return panel

    def _caption(self, text: str) -> QLabel:
        label = QLabel(text)
        label.setObjectName("captionLabel")
        return label

    def _step_header(self, number: str, title: str, description: str) -> QWidget:
        row = QWidget()
        line = QHBoxLayout(row)
        line.setContentsMargins(0, 4, 0, 0)
        line.setSpacing(9)
        badge = QLabel(number)
        badge.setObjectName("stepBadge")
        badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        badge.setFixedSize(24, 24)
        copy_box = QVBoxLayout()
        copy_box.setSpacing(0)
        title_label = QLabel(title)
        title_label.setObjectName("stepTitle")
        description_label = QLabel(description)
        description_label.setObjectName("stepDescription")
        copy_box.addWidget(title_label)
        copy_box.addWidget(description_label)
        line.addWidget(badge)
        line.addLayout(copy_box, 1)
        return row

    def _metric(self, value: str, caption: str) -> QWidget:
        widget = QWidget()
        widget.setObjectName("metricItem")
        box = QVBoxLayout(widget)
        box.setContentsMargins(6, 5, 6, 5)
        box.setSpacing(2)
        value_label = QLabel(value)
        value_label.setObjectName("metricValue")
        caption_label = QLabel(caption)
        caption_label.setObjectName("metricCaption")
        box.addWidget(value_label)
        box.addWidget(caption_label)
        widget.value_label = value_label
        return widget

    def _refresh_list(self):
        if self._building:
            return
        query = self.search.text().strip().lower() if hasattr(self, "search") else ""
        group = self.group_filter.currentText() if hasattr(self, "group_filter") else "全部"
        if group == "筛选":
            group = "全部"
        group_order = ["文件类型", "来源位置", "自定义"]
        visible_by_group: dict[str, list[tuple[int, dict]]] = {name: [] for name in group_order}
        for index, rule in enumerate(self.rules):
            haystack = f"{rule.get('name', '')} {rule.get('value', '')} {rule.get('target', '')}".lower()
            rule_group = rule.get("group", "自定义")
            if query and query not in haystack:
                continue
            if group != "全部" and rule_group != group:
                continue
            visible_by_group.setdefault(rule_group, []).append((index, rule))

        rows: list[tuple[str, object]] = []
        for group_name in group_order:
            items = visible_by_group.get(group_name, [])
            if not items:
                continue
            rows.append(("group", (group_name, len(items))))
            if group_name not in self._collapsed_groups:
                rows.extend(("rule", item) for item in items)

        self._building = True
        self.rule_table.clearSpans()
        self.rule_table.setRowCount(len(rows))
        selected_row = -1
        for row, (row_type, payload) in enumerate(rows):
            if row_type == "group":
                group_name, count = payload
                label = QTableWidgetItem(f"{group_name} ({count})")
                label.setData(ROLE_GROUP, group_name)
                label.setIcon(self.style().standardIcon(
                    QStyle.StandardPixmap.SP_ArrowRight
                    if group_name in self._collapsed_groups
                    else QStyle.StandardPixmap.SP_ArrowDown
                ))
                label.setFlags(Qt.ItemFlag.ItemIsEnabled)
                label.setForeground(QBrush(QColor("#42526A")))
                label.setBackground(QBrush(QColor("#F8FAFD")))
                self.rule_table.setItem(row, 0, label)
                self.rule_table.setSpan(row, 0, 1, 3)
                self.rule_table.setRowHeight(row, 38)
                continue

            source_index, rule = payload
            name = QTableWidgetItem(rule.get("name", "未命名规则"))
            value = (rule.get("value") or "").split(",")[0].strip()
            if value.startswith("."):
                name.setIcon(self._file_icons.icon(QFileInfo(f"sample{value}")))
            else:
                name.setIcon(self.style().standardIcon(QStyle.StandardPixmap.SP_DirIcon))
            name.setData(ROLE_RULE_INDEX, source_index)
            name.setToolTip(rule.get("target", ""))
            self.rule_table.setItem(row, 0, name)
            switch_host = QWidget()
            switch_layout = QHBoxLayout(switch_host)
            switch_layout.setContentsMargins(0, 0, 0, 0)
            switch_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
            switch = QCheckBox()
            switch.setObjectName("ruleSwitch")
            switch.setChecked(bool(rule.get("enabled", True)))
            switch.toggled.connect(lambda checked, idx=source_index: self._toggle_rule(idx, checked))
            switch_layout.addWidget(switch)
            self.rule_table.setCellWidget(row, 1, switch_host)
            hit = QTableWidgetItem(str((rule.get("stats") or {}).get("hits", 0)))
            hit.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self.rule_table.setItem(row, 2, hit)
            self.rule_table.setRowHeight(row, 44)
            if source_index == self.current_index:
                selected_row = row
        self._building = False
        rule_rows = [row for row, (kind, _) in enumerate(rows) if kind == "rule"]
        if rule_rows:
            if selected_row < 0:
                selected_row = rule_rows[0]
            self.rule_table.selectRow(selected_row)
            self._selection_changed()
            return

        self.current_index = None
        self._set_editor_available(False)
        self.rule_table.setRowCount(1)
        empty = QTableWidgetItem("暂无规则。可新建规则、导入规则或恢复默认规则。")
        empty.setFlags(Qt.ItemFlag.ItemIsEnabled)
        empty.setForeground(QBrush(QColor("#667085")))
        self.rule_table.setItem(0, 0, empty)
        self.rule_table.setSpan(0, 0, 1, 3)
        self.rule_table.setRowHeight(0, 54)

    def _set_editor_available(self, available: bool):
        self.editor_panel.setEnabled(available)
        self.test_button.setEnabled(available)
        if available:
            return
        self.save_state.setText("暂无规则。请新建、导入或恢复默认规则。")
        self.conflict.setText("无规则")
        self.hit_value.value_label.setText("0")
        self.last_value.value_label.setText("—")
        self.status_value.value_label.setText("未配置")
        self.detail_text.setText("当前没有自动分类规则。新增规则后会在本机保存并参与分类。")

    def _rule_table_clicked(self, row: int, _column: int):
        item = self.rule_table.item(row, 0)
        group_name = item.data(ROLE_GROUP) if item else None
        if not group_name:
            return
        if group_name in self._collapsed_groups:
            self._collapsed_groups.remove(group_name)
        else:
            self._collapsed_groups.add(group_name)
        self._refresh_list()

    def _selection_changed(self):
        if self._building:
            return
        row = self.rule_table.currentRow()
        item = self.rule_table.item(row, 0) if row >= 0 else None
        if not item:
            return
        source_index = item.data(ROLE_RULE_INDEX)
        if source_index is None:
            return
        self.current_index = int(source_index)
        self._load_current()

    def _toggle_rule(self, index: int, checked: bool):
        if not 0 <= index < len(self.rules):
            return
        self.rules[index]["enabled"] = checked
        self.rules[index]["status"] = "正常" if checked else "已停用"
        if index == self.current_index:
            self.enabled.setChecked(checked)
            self.status_value.value_label.setText(self.rules[index]["status"])
        self.sig_rules_changed.emit(copy.deepcopy(self.rules))

    def _load_current(self):
        if self.current_index is None or not 0 <= self.current_index < len(self.rules):
            self._set_editor_available(False)
            return
        self._set_editor_available(True)
        rule = self.rules[self.current_index]
        self.name_edit.setText(rule.get("name", ""))
        self.enabled.setChecked(bool(rule.get("enabled", True)))
        self.field_combo.setCurrentText(rule.get("field", "文件扩展名"))
        self.operator_combo.setCurrentText(rule.get("operator", "是"))
        self.value_edit.setText(rule.get("value", ""))
        self.action_combo.setCurrentText(rule.get("action", "移动到"))
        self.target_edit.setText(rule.get("target", ""))
        self.target_edit.setCursorPosition(0)
        extras = rule.get("extra_conditions") or []
        extra = extras[0] if extras else {"field": "文件大小", "operator": "大于", "value": "100 KB"}
        self.second_field.setCurrentText(extra.get("field", "文件大小"))
        self.second_operator.setCurrentText(extra.get("operator", "大于"))
        value_parts = str(extra.get("value", "100 KB")).split()
        try:
            self.second_value.setValue(int(value_parts[0]))
        except (ValueError, IndexError):
            self.second_value.setValue(100)
        self.second_unit.setCurrentText(value_parts[1] if len(value_parts) > 1 else "KB")
        self.second_condition.setVisible(bool(extras))
        self.exception_operator.setCurrentText(rule.get("exception_operator", "不包含关键词"))
        self.exception_edit.setText("、".join(rule.get("exceptions", ["草稿", "临时"])))
        stats = rule.get("stats") or {}
        self.hit_value.value_label.setText(str(stats.get("hits", 0)))
        self.last_value.value_label.setText(str(stats.get("last_run") or "尚未运行"))
        self.status_value.value_label.setText(rule.get("status", "正常"))
        self.detail_text.setText("按列表顺序匹配 · 第一条命中的移动规则优先执行\n规则仅在本机保存")
        self._refresh_preview(rule)

    def _refresh_preview(self, rule: dict):
        while self.preview_box.count():
            item = self.preview_box.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        hint = QLabel("选择“测试规则”并指定一个本地文件，查看真实匹配结果。")
        hint.setObjectName("metricCaption")
        hint.setWordWrap(True)
        self.preview_box.addWidget(hint)

    def _save_current(self):
        if self.current_index is None or not 0 <= self.current_index < len(self.rules):
            self.save_state.setText("暂无可保存的规则，请先新建或导入规则。")
            return False
        rule = self.rules[self.current_index]
        exceptions = [
            part.strip()
            for part in self.exception_edit.text().replace("，", "、").replace(",", "、").split("、")
            if part.strip()
        ]
        rule.update(
            name=self.name_edit.text().strip() or "未命名规则",
            enabled=self.enabled.isChecked(),
            field=self.field_combo.currentText(),
            operator=self.operator_combo.currentText(),
            value=self.value_edit.text().strip(),
            action=self.action_combo.currentText(),
            target=self.target_edit.text().strip(),
            status="正常" if self.enabled.isChecked() else "已停用",
            extra_conditions=(
                [{
                    "field": self.second_field.currentText(),
                    "operator": self.second_operator.currentText(),
                    "value": f"{self.second_value.value()} {self.second_unit.currentText()}",
                }]
                if not self.second_condition.isHidden()
                else []
            ),
            exception_operator=self.exception_operator.currentText(),
            exceptions=exceptions,
        )
        errors = validate_rule(rule)
        if errors:
            self.save_state.setText(f"规则未保存：{errors[0]}")
            return False
        self.save_state.setText("规则已验证并保存 · 最后保存：刚刚")
        self.sig_rules_changed.emit(copy.deepcopy(self.rules))
        self._refresh_list()
        return True

    def _new_rule(self):
        new_rule = copy.deepcopy(DEFAULT_RULES[0])
        new_rule.update(name="新建整理规则", group="自定义", stats={"hits": 0, "last_run": None})
        self.rules.append(new_rule)
        self.current_index = len(self.rules) - 1
        self.search.clear()
        self.group_filter.setCurrentText("全部")
        self._refresh_list()
        self.name_edit.setFocus()
        self.name_edit.selectAll()

    def _delete_current(self):
        if self.current_index is None or not 0 <= self.current_index < len(self.rules):
            return
        rule = self.rules[self.current_index]
        answer = QMessageBox.question(
            self,
            "删除规则",
            f"确定删除规则“{rule.get('name', '未命名规则')}”吗？此操作会立即保存。",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        deleted_index = self.current_index
        self.rules.pop(deleted_index)
        self.current_index = min(deleted_index, len(self.rules) - 1) if self.rules else None
        self.sig_rules_changed.emit(copy.deepcopy(self.rules))
        self._refresh_list()
        self.save_state.setText("规则已删除")

    def _browse_target(self):
        selected = QFileDialog.getExistingDirectory(self, "选择规则目标文件夹", self.target_edit.text())
        if selected:
            self.target_edit.setText(selected)

    def _test_rule(self):
        if not self._save_current():
            return
        rule = self.rules[self.current_index]
        errors = validate_rule(rule)
        if errors:
            self.save_state.setText(f"无法测试：{errors[0]}")
            return
        selected, _ = QFileDialog.getOpenFileName(self, "选择用于测试规则的文件")
        if not selected:
            self.save_state.setText("已取消测试，规则未发生变化")
            return
        matched = rule_matches(selected, rule)
        result = "匹配" if matched else "不匹配"
        self.save_state.setText(f"真实测试结果：{Path(selected).name} {result}当前规则")
        self.conflict.setText("测试完成")

    def _show_condition_hint(self):
        self.second_condition.setVisible(True)
        self.save_state.setText("已添加条件组，可继续编辑条件")

    def _show_import_hint(self):
        selected, _ = QFileDialog.getOpenFileName(self, "导入规则", "", "Autosorter 规则 (*.json)")
        if not selected:
            return
        try:
            if Path(selected).stat().st_size > 1024 * 1024:
                raise ValueError("规则文件不能超过 1 MB")
            imported = json.loads(Path(selected).read_text(encoding="utf-8"))
            errors = validate_rules(imported)
            if errors:
                raise ValueError(errors[0])
            self.rules = copy.deepcopy(imported)
            self.current_index = 0 if self.rules else None
            self._collapsed_groups.clear()
            self._refresh_list()
            self.sig_rules_changed.emit(copy.deepcopy(self.rules))
            self.save_state.setText(f"已导入 {len(self.rules)} 条规则")
        except (OSError, ValueError, json.JSONDecodeError) as exc:
            self.save_state.setText(f"导入失败：{exc}")

    def _export_rules(self):
        selected, _ = QFileDialog.getSaveFileName(self, "导出规则", "Autosorter-rules.json", "Autosorter 规则 (*.json)")
        if not selected:
            return
        try:
            Path(selected).write_text(json.dumps(self.rules, ensure_ascii=False, indent=2), encoding="utf-8")
            self.save_state.setText(f"已导出 {len(self.rules)} 条规则")
        except OSError as exc:
            self.save_state.setText(f"导出失败：{exc}")

    def _restore_defaults(self):
        self.rules = copy.deepcopy(DEFAULT_RULES)
        self.current_index = 0
        self._collapsed_groups.clear()
        self.search.clear()
        self.group_filter.setCurrentText("全部")
        self._refresh_list()
        self.sig_rules_changed.emit(copy.deepcopy(self.rules))
        self.save_state.setText("已恢复默认规则")
