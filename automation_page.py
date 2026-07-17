from __future__ import annotations

import copy
import os
from pathlib import Path

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QRadioButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from automation import build_execution_plan, migrate_rule, migrate_rules


class AutomationPage(QWidget):
    """Crystal-style safe rule editor with a live execution preview."""

    sig_rules_changed = pyqtSignal(list)

    FIELDS = ["文件扩展名", "文件名", "文件大小", "来源位置", "内容关键词", "分类", "标签", "重复状态"]
    OPERATORS = ["是", "包含", "不包含", "大于", "小于"]

    def __init__(self, rules: list[dict] | None = None, parent=None) -> None:
        super().__init__(parent)
        self.rules, self.migration_errors = migrate_rules(rules or [])
        self.current_index = 0 if self.rules else None
        self.preview_paths: list[str] = []
        self._build_ui()
        self._refresh_rule_selector()

    def _build_ui(self) -> None:
        self.setObjectName("automationPage")
        root = QVBoxLayout(self)
        root.setContentsMargins(24, 22, 24, 18)
        root.setSpacing(16)

        header = QHBoxLayout()
        heading = QVBoxLayout()
        self.page_title = QLabel("自动化规则 / 新建规则")
        self.page_title.setObjectName("pageTitle")
        subtitle = QLabel("定义条件与动作，先预演效果，再安全地整理文件。")
        subtitle.setObjectName("pageSubtitle")
        heading.addWidget(self.page_title)
        heading.addWidget(subtitle)
        header.addLayout(heading)
        header.addStretch(1)
        self.rule_selector = QComboBox()
        self.rule_selector.setMinimumWidth(220)
        self.rule_selector.currentIndexChanged.connect(self._select_rule)
        new_button = QPushButton("新建规则")
        new_button.setObjectName("secondaryButton")
        new_button.clicked.connect(self._new_rule)
        header.addWidget(self.rule_selector)
        header.addWidget(new_button)
        root.addLayout(header)

        columns = QHBoxLayout()
        columns.setSpacing(20)
        editor_scroll = QScrollArea()
        editor_scroll.setObjectName("automationScroll")
        editor_scroll.setWidgetResizable(True)
        editor_scroll.setFrameShape(QFrame.Shape.NoFrame)
        editor = QFrame()
        editor.setObjectName("ruleEditorSurface")
        form = QVBoxLayout(editor)
        form.setContentsMargins(22, 20, 22, 20)
        form.setSpacing(14)

        name_row = QHBoxLayout()
        name_label = QLabel("规则名称")
        name_label.setMinimumWidth(96)
        self.name_edit = QLineEdit()
        self.name_edit.setPlaceholderText("例如：图片文件 → 按类型归档（审批）")
        name_row.addWidget(name_label)
        name_row.addWidget(self.name_edit, 1)
        form.addLayout(name_row)

        form.addWidget(self._section_header("当", "满足以下条件时", "blue"))
        self.conditions_layout = QVBoxLayout()
        self.conditions_layout.setSpacing(10)
        form.addLayout(self.conditions_layout)
        add_condition = QPushButton("＋ 添加条件")
        add_condition.setObjectName("linkButton")
        add_condition.clicked.connect(self._add_condition)
        form.addWidget(add_condition, 0, Qt.AlignmentFlag.AlignLeft)

        form.addWidget(self._section_header("则", "执行以下动作", "mint"))
        action_row = QHBoxLayout()
        self.action_combo = QComboBox()
        self.action_combo.addItems(["移动到文件夹", "进入待整理"])
        self.action_target = QLineEdit()
        self.action_target.setPlaceholderText("选择目标文件夹")
        browse = QPushButton("浏览")
        browse.setObjectName("secondaryButton")
        browse.clicked.connect(self._browse_target)
        action_row.addWidget(self.action_combo, 1)
        action_row.addWidget(self.action_target, 2)
        action_row.addWidget(browse)
        form.addLayout(action_row)

        form.addWidget(self._section_header("", "执行方式", "lavender"))
        mode = QHBoxLayout()
        self.auto_radio = QRadioButton("自动执行（需先成功预演）")
        self.approval_radio = QRadioButton("审批后执行（推荐）")
        self.approval_radio.setChecked(True)
        mode.addWidget(self.auto_radio)
        mode.addWidget(self.approval_radio)
        form.addLayout(mode)

        safety = QFrame()
        safety.setObjectName("safetyBanner")
        safety_layout = QHBoxLayout(safety)
        safety_layout.setContentsMargins(12, 9, 12, 9)
        safety_layout.addWidget(QLabel("✓ 本规则不会覆盖已有文件；同名目标将自动追加序号。"))
        safety_layout.addStretch(1)
        form.addWidget(safety)
        form.addStretch(1)
        editor_scroll.setWidget(editor)
        columns.addWidget(editor_scroll, 2)

        preview = QFrame()
        preview.setObjectName("inspectorPanel")
        preview.setMinimumWidth(350)
        preview_layout = QVBoxLayout(preview)
        preview_layout.setContentsMargins(20, 20, 20, 20)
        preview_header = QHBoxLayout()
        self.preview_title = QLabel("预演结果")
        self.preview_title.setObjectName("inspectorTitle")
        rerun = QPushButton("重新预演")
        rerun.setObjectName("linkButton")
        rerun.clicked.connect(self._preview)
        preview_header.addWidget(self.preview_title)
        preview_header.addStretch(1)
        preview_header.addWidget(rerun)
        preview_layout.addLayout(preview_header)
        self.preview_notice = QLabel("选择测试文件夹后，将在这里显示匹配文件与目标位置。")
        self.preview_notice.setObjectName("mutedLabel")
        self.preview_notice.setWordWrap(True)
        preview_layout.addWidget(self.preview_notice)
        self.preview_list = QListWidget()
        self.preview_list.setObjectName("previewList")
        preview_layout.addWidget(self.preview_list, 1)
        columns.addWidget(preview, 1)
        root.addLayout(columns, 1)

        actions = QHBoxLayout()
        self.delete_button = QPushButton("删除规则")
        self.delete_button.setObjectName("dangerButton")
        self.delete_button.clicked.connect(self._delete_rule)
        test_button = QPushButton("测试文件夹")
        test_button.setObjectName("secondaryButton")
        test_button.clicked.connect(self._choose_preview_folder)
        save_button = QPushButton("保存并预演")
        save_button.setObjectName("primaryButton")
        save_button.setMinimumWidth(260)
        save_button.clicked.connect(self._save_and_preview)
        actions.addWidget(self.delete_button)
        actions.addStretch(1)
        actions.addWidget(test_button)
        actions.addWidget(save_button)
        root.addLayout(actions)

    @staticmethod
    def _section_header(prefix: str, title: str, tone: str) -> QWidget:
        host = QWidget()
        host.setObjectName("flowHeader")
        layout = QHBoxLayout(host)
        layout.setContentsMargins(0, 8, 0, 0)
        if prefix:
            badge = QLabel(prefix)
            badge.setObjectName("flowBadge")
            badge.setProperty("tone", tone)
            layout.addWidget(badge)
        label = QLabel(title)
        label.setObjectName("sectionTitle")
        layout.addWidget(label)
        layout.addStretch(1)
        return host

    def _condition_row(self, condition: dict | None = None) -> QWidget:
        condition = condition or {"field": "文件扩展名", "operator": "是", "value": ".pdf"}
        host = QWidget()
        host.setObjectName("conditionRow")
        layout = QHBoxLayout(host)
        layout.setContentsMargins(0, 0, 0, 0)
        field = QComboBox()
        field.addItems(self.FIELDS)
        field.setCurrentText(str(condition.get("field") or self.FIELDS[0]))
        operator = QComboBox()
        operator.addItems(self.OPERATORS)
        operator.setCurrentText(str(condition.get("operator") or self.OPERATORS[0]))
        value = QLineEdit(str(condition.get("value") or ""))
        value.setPlaceholderText("匹配值")
        remove = QPushButton("删除")
        remove.setObjectName("linkButton")
        remove.clicked.connect(lambda: self._remove_condition(host))
        host.field_combo = field
        host.operator_combo = operator
        host.value_edit = value
        layout.addWidget(field, 1)
        layout.addWidget(operator, 1)
        layout.addWidget(value, 2)
        layout.addWidget(remove)
        return host

    def _add_condition(self, condition: dict | None = None) -> None:
        self.conditions_layout.addWidget(self._condition_row(condition))

    def _remove_condition(self, widget: QWidget) -> None:
        if self.conditions_layout.count() <= 1:
            return
        self.conditions_layout.removeWidget(widget)
        widget.deleteLater()

    def _conditions(self) -> list[dict]:
        result = []
        for index in range(self.conditions_layout.count()):
            widget = self.conditions_layout.itemAt(index).widget()
            if widget:
                result.append({
                    "field": widget.field_combo.currentText(),
                    "operator": widget.operator_combo.currentText(),
                    "value": widget.value_edit.text().strip(),
                })
        return result

    def _refresh_rule_selector(self) -> None:
        self.rule_selector.blockSignals(True)
        self.rule_selector.clear()
        for rule in self.rules:
            self.rule_selector.addItem(str(rule.get("name") or "未命名规则"))
        self.rule_selector.blockSignals(False)
        if self.rules:
            self.current_index = min(self.current_index or 0, len(self.rules) - 1)
            self.rule_selector.setCurrentIndex(self.current_index)
            self._load_rule(self.rules[self.current_index])
        else:
            self._new_rule()

    def _select_rule(self, index: int) -> None:
        if 0 <= index < len(self.rules):
            self.current_index = index
            self._load_rule(self.rules[index])

    def _load_rule(self, rule: dict) -> None:
        rule = migrate_rule(rule)
        self.name_edit.setText(str(rule.get("name") or ""))
        while self.conditions_layout.count():
            item = self.conditions_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        for condition in rule.get("conditions") or [{}]:
            self._add_condition(condition)
        action = next((item for item in rule.get("actions") or [] if item.get("type") == "move"), None)
        self.action_combo.setCurrentText("移动到文件夹" if action else "进入待整理")
        self.action_target.setText(str((action or {}).get("target") or ""))
        self.action_target.setCursorPosition(0)
        automatic = rule.get("mode") == "automatic" and bool(rule.get("previewed"))
        self.auto_radio.setChecked(automatic)
        self.approval_radio.setChecked(not automatic)

    def _collect_rule(self) -> dict:
        base = self.rules[self.current_index] if self.current_index is not None and self.rules else {}
        first, *extras = self._conditions()
        move = self.action_combo.currentText() == "移动到文件夹"
        target = self.action_target.text().strip()
        rule = migrate_rule(base)
        rule.update({
            "name": self.name_edit.text().strip() or "未命名规则",
            "conditions": [first, *extras],
            "condition_logic": "all",
            "actions": [{"type": "move", "target": target}] if move else [{"type": "review"}],
            "mode": "automatic" if self.auto_radio.isChecked() and rule.get("previewed") else "approval",
            "conflict_strategy": "suffix",
            "field": first["field"], "operator": first["operator"], "value": first["value"],
            "extra_conditions": extras,
            "action": "移动到" if move else "进入待整理",
            "target": target if move else "待整理工作台",
        })
        return rule

    def _new_rule(self) -> None:
        self.rules.append(migrate_rule({
            "name": "新建规则", "field": "文件扩展名", "operator": "是", "value": ".pdf",
            "action": "进入待整理", "target": "待整理工作台", "enabled": True,
        }))
        self.current_index = len(self.rules) - 1
        self._refresh_rule_selector()

    def _delete_rule(self) -> None:
        if self.current_index is None or not self.rules:
            return
        self.rules.pop(self.current_index)
        self.current_index = min(self.current_index, len(self.rules) - 1) if self.rules else None
        self.sig_rules_changed.emit(copy.deepcopy(self.rules))
        self._refresh_rule_selector()

    def _browse_target(self) -> None:
        path = QFileDialog.getExistingDirectory(self, "选择目标文件夹", self.action_target.text() or str(Path.home()))
        if path:
            self.action_target.setText(path)

    def _choose_preview_folder(self) -> None:
        path = QFileDialog.getExistingDirectory(self, "选择测试文件夹", str(Path.home()))
        if not path:
            return
        self.preview_paths = []
        for root, dirs, files in os.walk(path):
            dirs[:] = [name for name in dirs if not name.startswith(".")]
            for name in files:
                self.preview_paths.append(os.path.join(root, name))
                if len(self.preview_paths) >= 500:
                    break
            if len(self.preview_paths) >= 500:
                break
        self._preview()

    def _save_and_preview(self) -> None:
        rule = self._collect_rule()
        if self.current_index is None:
            self.rules.append(rule)
            self.current_index = len(self.rules) - 1
        else:
            self.rules[self.current_index] = rule
        self.sig_rules_changed.emit(copy.deepcopy(self.rules))
        self._refresh_rule_selector()
        self._preview()

    def _preview(self) -> None:
        if not self.preview_paths:
            self.preview_notice.setText("请先选择一个测试文件夹；预演不会移动或修改任何文件。")
            return
        rule = self._collect_rule()
        plan = build_execution_plan(rule, self.preview_paths)
        self.preview_list.clear()
        for item in plan.items[:100]:
            row = QListWidgetItem(f"{Path(item.source).name}\n→ {item.target}")
            row.setToolTip(item.source)
            self.preview_list.addItem(row)
        self.preview_notice.setText(f"匹配文件 {len(plan.items)} 个 · 跳过 {len(plan.skipped)} 个 · 不会覆盖已有文件")
        if plan.items and self.current_index is not None:
            self.rules[self.current_index]["previewed"] = True
            self.sig_rules_changed.emit(copy.deepcopy(self.rules))
