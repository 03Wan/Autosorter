from __future__ import annotations

import os
import threading
from pathlib import Path

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QAbstractItemView,
    QFileDialog,
    QFrame,
    QHeaderView,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
    QMessageBox,
)

import config as cfg
from governance import CancellationToken, GovernanceFinding, GovernanceScanner, GovernanceScanResult
from ui import themed_question


class GovernancePage(QWidget):
    scan_progress = pyqtSignal(int, str)
    scan_finished = pyqtSignal(object)

    KIND_LABELS = {"duplicate": "重复文件组", "large": "大文件", "stale": "旧文件", "empty": "空文件夹"}

    def __init__(self, controller, parent=None) -> None:
        super().__init__(parent)
        self.controller = controller
        self._token: CancellationToken | None = None
        self._findings: list[GovernanceFinding] = []
        self._build_ui()
        self.scan_progress.connect(self._on_progress)
        self.scan_finished.connect(self._on_finished)

    def _build_ui(self) -> None:
        self.setObjectName("governancePage")
        root = QVBoxLayout(self)
        root.setContentsMargins(24, 24, 24, 20)
        root.setSpacing(18)

        header = QHBoxLayout()
        title_box = QVBoxLayout()
        title = QLabel("智能治理")
        title.setObjectName("pageTitle")
        subtitle = QLabel("发现重复、大文件与长期未使用项目，所有变更先审阅再执行。")
        subtitle.setObjectName("pageSubtitle")
        title_box.addWidget(title)
        title_box.addWidget(subtitle)
        header.addLayout(title_box)
        header.addStretch(1)
        self.cancel_button = QPushButton("取消扫描")
        self.cancel_button.setObjectName("secondaryButton")
        self.cancel_button.setEnabled(False)
        self.cancel_button.clicked.connect(self.cancel_scan)
        self.scan_button = QPushButton("扫描授权目录")
        self.scan_button.setObjectName("primaryButton")
        self.scan_button.clicked.connect(self.start_scan)
        header.addWidget(self.cancel_button)
        header.addWidget(self.scan_button)
        root.addLayout(header)

        safety = QFrame()
        safety.setObjectName("safetyBanner")
        safety_layout = QHBoxLayout(safety)
        safety_layout.setContentsMargins(14, 10, 14, 10)
        safety_layout.addWidget(QLabel("✓ 仅扫描已授权目录 · 内容与哈希均在本机处理 · 不提供永久删除"))
        safety_layout.addStretch(1)
        root.addWidget(safety)

        self.progress = QProgressBar()
        self.progress.setRange(0, 0)
        self.progress.hide()
        self.progress_label = QLabel("尚未扫描")
        self.progress_label.setObjectName("mutedLabel")
        root.addWidget(self.progress)
        root.addWidget(self.progress_label)

        content = QHBoxLayout()
        content.setSpacing(20)
        list_panel = QFrame()
        list_panel.setObjectName("contentPanel")
        list_layout = QVBoxLayout(list_panel)
        list_layout.setContentsMargins(0, 0, 0, 0)
        self.table = QTableWidget(0, 5)
        self.table.setObjectName("governanceTable")
        self.table.setHorizontalHeaderLabels(["类型", "项目", "可释放空间", "风险", "建议"])
        header_view = self.table.horizontalHeader()
        header_view.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        header_view.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        header_view.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        header_view.setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        header_view.setSectionResizeMode(4, QHeaderView.ResizeMode.Stretch)
        self.table.verticalHeader().hide()
        self.table.verticalHeader().setDefaultSectionSize(46)
        self.table.setShowGrid(False)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.itemSelectionChanged.connect(self._show_selected)
        list_layout.addWidget(self.table)
        content.addWidget(list_panel, 3)

        inspector = QFrame()
        inspector.setObjectName("inspectorPanel")
        inspector.setMinimumWidth(310)
        inspector.setMaximumWidth(410)
        inspector_layout = QVBoxLayout(inspector)
        inspector_layout.setContentsMargins(20, 20, 20, 20)
        inspector_layout.setSpacing(12)
        self.detail_title = QLabel("选择一个治理项目")
        self.detail_title.setObjectName("inspectorTitle")
        self.detail_summary = QLabel("扫描完成后，可在这里审阅文件、建议保留版本和预计释放空间。")
        self.detail_summary.setWordWrap(True)
        self.detail_summary.setObjectName("mutedLabel")
        self.detail_paths = QLabel("")
        self.detail_paths.setWordWrap(True)
        self.detail_paths.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        inspector_layout.addWidget(self.detail_title)
        inspector_layout.addWidget(self.detail_summary)
        inspector_layout.addWidget(self.detail_paths)
        inspector_layout.addStretch(1)
        self.archive_button = QPushButton("移动到归档目录")
        self.archive_button.setObjectName("secondaryButton")
        self.archive_button.setEnabled(False)
        self.archive_button.clicked.connect(self._archive_selected)
        self.recycle_button = QPushButton("将冗余项移入回收站")
        self.recycle_button.setObjectName("dangerButton")
        self.recycle_button.setEnabled(False)
        self.recycle_button.clicked.connect(self._recycle_selected)
        inspector_layout.addWidget(self.archive_button)
        inspector_layout.addWidget(self.recycle_button)
        content.addWidget(inspector, 1)
        root.addLayout(content, 1)

    @staticmethod
    def _human_size(value: int) -> str:
        amount = float(value)
        for unit in ("B", "KB", "MB", "GB", "TB"):
            if amount < 1024 or unit == "TB":
                return f"{amount:.1f} {unit}" if unit != "B" else f"{int(amount)} B"
            amount /= 1024
        return f"{value} B"

    def _roots(self) -> list[str]:
        governance = self.controller.runtime_config.get("governance", {})
        extra = governance.get("roots", []) if isinstance(governance, dict) else []
        return [*self.controller.watch_dirs, *[path for path in extra if isinstance(path, str)]]

    def start_scan(self) -> None:
        if self._token is not None:
            return
        roots = [root for root in self._roots() if os.path.isdir(root)]
        if not roots:
            self.progress_label.setText("没有可扫描的授权目录，请先在设置中添加。")
            return
        governance = self.controller.runtime_config.get("governance", {})
        self._token = CancellationToken()
        self.scan_button.setEnabled(False)
        self.cancel_button.setEnabled(True)
        self.progress.show()
        self.progress_label.setText("正在建立本地文件清单…")

        def worker() -> None:
            scanner = GovernanceScanner(
                roots,
                app_data_dir=cfg.get_app_data_dir(),
                large_file_bytes=int(governance.get("large_file_bytes", 1024**3)),
                stale_days=int(governance.get("stale_days", 180)),
            )
            result = scanner.scan(self._token, lambda count, path: self.scan_progress.emit(count, path))
            self.scan_finished.emit(result)

        threading.Thread(target=worker, name="governance-scan", daemon=True).start()

    def cancel_scan(self) -> None:
        if self._token:
            self._token.cancel()
            self.progress_label.setText("正在安全停止扫描…")

    def _on_progress(self, count: int, path: str) -> None:
        self.progress_label.setText(f"已扫描 {count:,} 个文件 · {path}")

    def _on_finished(self, result: GovernanceScanResult) -> None:
        self._token = None
        self.scan_button.setEnabled(True)
        self.cancel_button.setEnabled(False)
        self.progress.hide()
        self._findings = list(result.findings)
        if not result.cancelled:
            self.controller.db.replace_governance_findings(self._findings)
        state = "扫描已取消" if result.cancelled else "扫描完成"
        self.progress_label.setText(
            f"{state} · {result.scanned_files:,} 个文件 · 发现 {len(self._findings):,} 项 · {len(result.errors)} 个错误"
        )
        self.table.setRowCount(len(self._findings))
        for row, finding in enumerate(self._findings):
            name = Path(finding.paths[0]).name if finding.paths else "—"
            if len(finding.paths) > 1:
                name += f" 等 {len(finding.paths)} 项"
            values = [
                self.KIND_LABELS.get(finding.kind, finding.kind), name,
                self._human_size(finding.reclaimable_bytes), finding.risk, finding.recommendation,
            ]
            for column, value in enumerate(values):
                item = QTableWidgetItem(str(value))
                if column == 0:
                    item.setData(Qt.ItemDataRole.UserRole, row)
                self.table.setItem(row, column, item)
        if self._findings:
            self.table.selectRow(0)

    def _selected_finding(self) -> GovernanceFinding | None:
        rows = self.table.selectionModel().selectedRows() if self.table.selectionModel() else []
        if not rows:
            return None
        row = rows[0].row()
        return self._findings[row] if 0 <= row < len(self._findings) else None

    def _show_selected(self) -> None:
        finding = self._selected_finding()
        if not finding:
            return
        self.detail_title.setText(self.KIND_LABELS.get(finding.kind, finding.kind))
        self.detail_summary.setText(
            f"预计可释放 {self._human_size(finding.reclaimable_bytes)}。{finding.recommendation}"
        )
        shown = list(finding.paths[:8])
        suffix = f"\n…另有 {len(finding.paths) - len(shown)} 项" if len(shown) < len(finding.paths) else ""
        lines = []
        for path in shown:
            lines.append(f"• {Path(path).name}\n  {Path(path).parent}")
        self.detail_paths.setText("\n".join(lines) + suffix)
        self.archive_button.setEnabled(bool(finding.paths) and finding.kind != "empty")
        self.recycle_button.setEnabled(bool(finding.paths))

    def _paths_to_remove(self, finding: GovernanceFinding) -> list[str]:
        if finding.kind != "duplicate" or len(finding.paths) < 2:
            return list(finding.paths)
        existing = [path for path in finding.paths if os.path.exists(path)]
        keep = max(existing, key=lambda path: os.path.getmtime(path), default="")
        return [path for path in existing if path != keep]

    def _recycle_selected(self) -> None:
        finding = self._selected_finding()
        if not finding:
            return
        paths = self._paths_to_remove(finding)
        if not paths:
            return
        answer = themed_question(
            self, "移入回收站", f"将 {len(paths)} 项移入系统回收站？\n此操作会写入历史记录，可尝试撤销。"
        )
        if answer == QMessageBox.StandardButton.Yes:
            self.controller.on_delete_files(paths)
            self.start_scan()

    def _archive_selected(self) -> None:
        finding = self._selected_finding()
        if not finding:
            return
        target = QFileDialog.getExistingDirectory(self, "选择归档目录", self.controller.target_dir)
        if target:
            self.controller.executor.move_files(list(finding.paths), target, action_type="move")
            self.start_scan()
