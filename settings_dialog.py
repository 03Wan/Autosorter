import os
import json
from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QWidget, QListWidget, QListWidgetItem, QLineEdit,
    QSpinBox, QComboBox, QFileDialog, QMessageBox
)
from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QGuiApplication

import config as cfg
from ui import get_current_theme


RUNTIME_CONFIG_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "config.json")
PROVIDERS_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "config", "llm_providers.json")


def _load_runtime_config() -> dict:
    if not os.path.exists(RUNTIME_CONFIG_FILE):
        return {}
    try:
        with open(RUNTIME_CONFIG_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
            return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _save_runtime_config(data: dict):
    try:
        with open(RUNTIME_CONFIG_FILE, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
    except Exception as e:
        QMessageBox.warning(None, "保存失败", f"保存 config.json 失败: {e}")


def _load_providers() -> list[dict]:
    try:
        with open(PROVIDERS_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
            providers = data.get("providers", [])
            return providers if isinstance(providers, list) else []
    except Exception:
        return []


def _settings_stylesheet(theme: dict) -> str:
    return f"""
        QDialog, QWidget {{
            background-color: {theme['bg_color']};
            color: {theme['text_color']};
            font-family: "Microsoft YaHei", "Segoe UI";
        }}
        QLabel {{ background: transparent; border: none; font-size: 13px; }}
        QLabel.section {{
            font-size: 14px; font-weight: 900;
            color: {theme['accent']};
            padding-bottom: 4px;
        }}
        QListWidget {{
            background-color: {theme['list_bg']};
            border: 1px solid {theme['border_color']};
            border-radius: 8px;
            padding: 6px;
            font-size: 13px;
            color: {theme['text_color']};
        }}
        QListWidget::item {{ padding: 8px; border-radius: 4px; }}
        QListWidget::item:selected {{ background-color: {theme['list_select']}; }}
        QLineEdit, QSpinBox, QComboBox {{
            background-color: {theme['list_bg']};
            border: 1px solid {theme['border_color']};
            border-radius: 6px;
            padding: 8px;
            color: {theme['text_color']};
            font-size: 13px;
        }}
        QLineEdit:focus, QSpinBox:focus, QComboBox:focus {{
            border: 1px solid #89B4FA;
        }}
        QPushButton {{
            background-color: {theme['btn_bg']};
            color: {theme['btn_text']};
            border: none; padding: 10px 20px;
            border-radius: 7px;
            font-weight: 900; font-size: 13px;
        }}
        QPushButton:hover {{ background-color: {theme['list_select']}; }}
        QPushButton#btnSmall {{
            background-color: {theme['btn_cancel_bg']};
            color: {theme['btn_cancel_txt']};
            border: 1px solid {theme['border_color']};
            padding: 6px 14px;
            font-weight: normal;
            font-size: 12px;
        }}
        QPushButton#btnSmall:hover {{ border: 1px solid {theme['text_color']}; }}
        QPushButton#btnDanger {{
            background-color: #F38BA8;
            color: #FFFFFF;
            padding: 6px 14px;
            font-size: 12px;
        }}
        QPushButton#btnDanger:hover {{ background-color: #E64553; }}
    """


class SettingsDialog(QDialog):
    sig_settings_changed = pyqtSignal()

    def __init__(self, app_config, parent=None):
        super().__init__(parent)
        self.app_config = app_config
        self.runtime_config = _load_runtime_config()
        self.providers = _load_providers()
        self.init_ui()
        self._center()

    def init_ui(self):
        self.setWindowTitle("⚙️ Autosorter 设置")
        self.setFixedSize(580, 540)
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.Dialog)

        theme = get_current_theme()
        self.setStyleSheet(_settings_stylesheet(theme))

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        # 标题栏
        header = QWidget()
        header.setFixedHeight(55)
        header.setStyleSheet(f"background-color: {theme['list_select']};")
        hl = QHBoxLayout(header)
        title = QLabel("  ⚙️  设置")
        title.setStyleSheet(f"font-size: 18px; font-weight: 900; color: {theme['text_color']}; background: transparent; border: none;")
        hl.addWidget(title)
        outer.addWidget(header)

        content = QWidget()
        layout = QVBoxLayout(content)
        layout.setContentsMargins(28, 22, 28, 10)
        layout.setSpacing(16)

        # ---- 监控目录 ----
        lbl1 = QLabel("📂 监控目录")
        lbl1.setStyleSheet(f"font-size: 14px; font-weight: 900; color: {theme['accent']}; background: transparent; border: none;")
        layout.addWidget(lbl1)

        self.list_dirs = QListWidget()
        self.list_dirs.setFixedHeight(110)
        for d in cfg.get_watch_dirs(self.app_config):
            self.list_dirs.addItem(QListWidgetItem(d))
        layout.addWidget(self.list_dirs)

        dir_btns = QHBoxLayout()
        btn_add_dir = QPushButton("➕ 添加目录")
        btn_add_dir.setObjectName("btnSmall")
        btn_add_dir.clicked.connect(self.add_dir)
        btn_rm_dir = QPushButton("🗑 删除选中")
        btn_rm_dir.setObjectName("btnDanger")
        btn_rm_dir.clicked.connect(self.remove_dir)
        dir_btns.addWidget(btn_add_dir)
        dir_btns.addWidget(btn_rm_dir)
        dir_btns.addStretch()
        layout.addLayout(dir_btns)

        # ---- 排除规则 ----
        lbl2 = QLabel("🚫 排除规则（逗号分隔，如：.git, node_modules）")
        lbl2.setStyleSheet(f"font-size: 14px; font-weight: 900; color: {theme['accent']}; background: transparent; border: none;")
        layout.addWidget(lbl2)
        self.edit_exclude = QLineEdit(",".join(cfg.get_exclude_patterns(self.app_config)))
        layout.addWidget(self.edit_exclude)

        # ---- 缓冲时间 ----
        row = QHBoxLayout()
        lbl3 = QLabel("⏱ 文件缓冲时间（毫秒）：")
        lbl3.setStyleSheet(f"background: transparent; border: none; color: {theme['text_color']};")
        self.spin_buf = QSpinBox()
        self.spin_buf.setRange(500, 30000)
        self.spin_buf.setSingleStep(500)
        self.spin_buf.setValue(cfg.get_buffer_ms(self.app_config))
        self.spin_buf.setFixedWidth(100)
        row.addWidget(lbl3)
        row.addWidget(self.spin_buf)
        row.addStretch()
        layout.addLayout(row)

        # ---- 主题 ----
        row2 = QHBoxLayout()
        lbl4 = QLabel("🎨 界面主题：")
        lbl4.setStyleSheet(f"background: transparent; border: none; color: {theme['text_color']};")
        self.combo_theme = QComboBox()
        self.combo_theme.addItems(["light（日间模式）", "dark（暗夜模式）"])
        cur_theme = cfg.get_theme(self.app_config)
        self.combo_theme.setCurrentIndex(0 if cur_theme == "light" else 1)
        self.combo_theme.setFixedWidth(200)
        row2.addWidget(lbl4)
        row2.addWidget(self.combo_theme)
        row2.addStretch()
        layout.addLayout(row2)

        # ---- LLM Provider & API Key ----
        lbl5 = QLabel("🤖 LLM 配置")
        lbl5.setStyleSheet(f"font-size: 14px; font-weight: 900; color: {theme['accent']}; background: transparent; border: none;")
        layout.addWidget(lbl5)

        row3 = QHBoxLayout()
        row3.addWidget(QLabel("提供商："))
        self.combo_provider = QComboBox()
        if self.providers:
            for p in self.providers:
                self.combo_provider.addItem(f"{p.get('name', 'Unknown')} ({p.get('id', '')})", p)
        else:
            self.combo_provider.addItem("OpenAI (openai)", {
                "id": "openai",
                "name": "OpenAI",
                "base_url": "https://api.openai.com/v1",
                "default_model": "gpt-4o-mini",
            })
        row3.addWidget(self.combo_provider)
        row3.addStretch()
        layout.addLayout(row3)

        self.edit_api_key = QLineEdit()
        self.edit_api_key.setPlaceholderText("API Key")
        layout.addWidget(self.edit_api_key)

        llm_cfg = self.runtime_config.get("llm", {}) if isinstance(self.runtime_config.get("llm", {}), dict) else {}
        provider_id = llm_cfg.get("provider", "openai")
        api_key = llm_cfg.get("api_key", "")
        self.edit_api_key.setText(api_key)
        for i in range(self.combo_provider.count()):
            p = self.combo_provider.itemData(i)
            if isinstance(p, dict) and p.get("id") == provider_id:
                self.combo_provider.setCurrentIndex(i)
                break

        layout.addStretch()
        outer.addWidget(content, stretch=1)

        # ---- 底部按钮 ----
        bottom = QWidget()
        bottom.setFixedHeight(65)
        bottom.setStyleSheet(f"border-top: 1px solid {theme['border_color']};")
        bl = QHBoxLayout(bottom)
        bl.setContentsMargins(28, 12, 28, 12)
        bl.addStretch()
        btn_cancel = QPushButton("取消")
        btn_cancel.setObjectName("btnSmall")
        btn_cancel.clicked.connect(self.reject)
        btn_save = QPushButton("✅ 保存设置")
        btn_save.clicked.connect(self.save)
        bl.addWidget(btn_cancel)
        bl.addWidget(btn_save)
        outer.addWidget(bottom)

    def add_dir(self):
        path = QFileDialog.getExistingDirectory(self, "选择要监控的目录", os.path.expanduser("~"))
        if path:
            for i in range(self.list_dirs.count()):
                if self.list_dirs.item(i).text() == path:
                    return  # 已存在，不重复添加
            self.list_dirs.addItem(QListWidgetItem(path))

    def remove_dir(self):
        for item in self.list_dirs.selectedItems():
            self.list_dirs.takeItem(self.list_dirs.row(item))

    def save(self):
        dirs = [self.list_dirs.item(i).text() for i in range(self.list_dirs.count())]
        cfg.set_watch_dirs(self.app_config, dirs)

        patterns = [p.strip() for p in self.edit_exclude.text().split(",") if p.strip()]
        cfg.set_exclude_patterns(self.app_config, patterns)

        cfg.set_buffer_ms(self.app_config, self.spin_buf.value())

        theme_val = "light" if self.combo_theme.currentIndex() == 0 else "dark"
        cfg.set_theme(self.app_config, theme_val)

        # 同步写入 config.json（用于 LLM 初始化）
        runtime = self.runtime_config if isinstance(self.runtime_config, dict) else {}
        runtime["watch_dirs"] = dirs
        provider = self.combo_provider.currentData() or {}
        runtime["llm"] = {
            "provider": provider.get("id", "openai"),
            "api_key": self.edit_api_key.text().strip() or "YOUR_API_KEY",
            "base_url": provider.get("base_url", "https://api.openai.com/v1"),
            "model": provider.get("default_model", "gpt-4o-mini"),
        }
        runtime["onboarding_done"] = True
        _save_runtime_config(runtime)

        cfg.save_config(self.app_config)
        self.sig_settings_changed.emit()
        self.accept()

    def _center(self):
        geo = QGuiApplication.primaryScreen().availableGeometry()
        self.move((geo.width() - self.width()) // 2, (geo.height() - self.height()) // 2)
