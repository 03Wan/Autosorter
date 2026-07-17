from __future__ import annotations

import ctypes
import logging
import os
import sys
from dataclasses import dataclass
from functools import lru_cache

from PyQt6.QtCore import QPoint, QRect, QSize, Qt
from PyQt6.QtGui import QColor, QFont, QIcon, QPainter, QPalette, QPixmap
from PyQt6.QtWidgets import QApplication, QStyle, QWidget


@dataclass(frozen=True)
class ThemeTokens:
    """Semantic design tokens shared by every Autosorter surface."""

    dark: bool
    window: str
    glass: str
    surface: str
    surface_alt: str
    sidebar: str
    text: str
    muted: str
    border: str
    accent: str
    accent_hover: str
    accent_soft: str
    mint: str
    mint_soft: str
    lavender: str
    lavender_soft: str
    amber: str
    danger: str
    focus: str

    @classmethod
    def for_mode(cls, dark: bool) -> "ThemeTokens":
        if dark:
            return cls(
                True, "#0F1726", "rgba(20,31,49,238)", "#172235", "#1D2B42", "rgba(18,32,52,226)",
                "#F1F6FF", "#AAB8CD", "#33465F", "#4A9CFF", "#69ADFF", "#203C5F", "#62D6A0",
                "#183C33", "#B9A5FF", "#2E294E", "#FFBF5B", "#FF7D86", "#76B7FF",
            )
        return cls(
            False, "#F5F9FF", "rgba(247,250,255,238)", "#FFFFFF", "#F7F9FC", "rgba(238,246,255,220)",
            "#142033", "#65758A", "#D8E2EF", "#1677FF", "#0C63E7", "#EAF3FF", "#17945D",
            "#EAF8F1", "#7957E8", "#F2EEFF", "#A46600", "#D83B45", "#1677FF",
        )


class WindowsBackdropManager:
    """Best-effort native Mica support with deterministic solid fallbacks."""

    DWMWA_SYSTEMBACKDROP_TYPE = 38
    DWMSBT_MAINWINDOW = 2
    SM_REMOTESESSION = 0x1000

    def __init__(self) -> None:
        self.mode = "solid"

    @staticmethod
    def _transparency_enabled() -> bool:
        if sys.platform != "win32":
            return False
        try:
            import winreg

            with winreg.OpenKey(
                winreg.HKEY_CURRENT_USER,
                r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize",
            ) as key:
                return bool(winreg.QueryValueEx(key, "EnableTransparency")[0])
        except OSError:
            return True

    @staticmethod
    def _high_contrast() -> bool:
        app = QApplication.instance()
        if not app:
            return False
        palette = app.palette()
        window = palette.color(QPalette.ColorRole.Window)
        text = palette.color(QPalette.ColorRole.WindowText)
        # Very high system contrast is a useful cross-Qt fallback signal.
        return abs(window.lightness() - text.lightness()) > 245

    def supported(self) -> bool:
        if sys.platform != "win32" or not self._transparency_enabled() or self._high_contrast():
            return False
        try:
            if ctypes.windll.user32.GetSystemMetrics(self.SM_REMOTESESSION):
                return False
            return int(sys.getwindowsversion().build) >= 22621
        except (AttributeError, OSError, ValueError):
            return False

    def apply(self, window: QWidget, dark: bool = False) -> str:
        self.mode = "solid"
        if not self.supported():
            return self.mode
        try:
            hwnd = int(window.winId())
            value = ctypes.c_int(self.DWMSBT_MAINWINDOW)
            result = ctypes.windll.dwmapi.DwmSetWindowAttribute(
                hwnd,
                self.DWMWA_SYSTEMBACKDROP_TYPE,
                ctypes.byref(value),
                ctypes.sizeof(value),
            )
            if result == 0:
                self.mode = "mica-dark" if dark else "mica-light"
        except (AttributeError, OSError, TypeError, ValueError) as exc:
            logging.debug("Windows backdrop unavailable: %s", exc)
        return self.mode


class FluentIconProvider:
    """Render the Windows Fluent icon font into theme-aware QIcons."""

    GLYPHS = {
        "pending": "\ue8b7",
        "governance": "\ue90f",
        "rules": "\ue8ef",
        "history": "\ue81c",
        "settings": "\ue713",
        "theme": "\ue706",
        "scan": "\ue8b7",
        "pause": "\ue769",
        "refresh": "\ue72c",
        "close": "\ue8bb",
        "minimize": "\ue921",
        "maximize": "\ue922",
        "restore": "\ue923",
        "shield": "\uea18",
        "folder": "\ue8b7",
        "delete": "\ue74d",
        "save": "\ue74e",
        "chevron": "\ue70d",
        "search": "\ue721",
    }

    def __init__(self, fallback_style: QStyle | None = None) -> None:
        self._style = fallback_style

    @lru_cache(maxsize=256)
    def icon(self, name: str, color: str = "#42566F", size: int = 24) -> QIcon:
        glyph = self.GLYPHS.get(name)
        if not glyph:
            return QIcon()
        pixmap = QPixmap(QSize(size, size))
        pixmap.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        font = QFont("Segoe Fluent Icons" if os.name == "nt" else "Segoe MDL2 Assets")
        font.setPixelSize(max(12, size - 2))
        painter.setFont(font)
        painter.setPen(QColor(color))
        painter.drawText(QRect(QPoint(0, 0), QSize(size, size)), Qt.AlignmentFlag.AlignCenter, glyph)
        painter.end()
        return QIcon(pixmap)


def global_stylesheet(tokens: ThemeTokens) -> str:
    """Shared control styling; pages only add layout-specific selectors."""
    t = tokens
    return f"""
    QWidget {{
        color: {t.text};
        font-family: "Microsoft YaHei UI", "Microsoft YaHei", "Segoe UI";
        font-size: 14px;
    }}
    QToolTip {{ background: {t.surface}; color: {t.text}; border: 1px solid {t.border}; padding: 6px 8px; }}
    QLineEdit, QComboBox, QSpinBox, QDateEdit {{
        min-height: 40px; padding: 0 12px; background: {t.surface};
        border: 1px solid {t.border}; border-radius: 8px; selection-background-color: {t.accent_soft};
    }}
    QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDateEdit:focus {{ border: 2px solid {t.focus}; }}
    QPushButton {{ min-height: 38px; border-radius: 8px; padding: 0 16px; }}
    QPushButton#primaryButton, QPushButton#batchPrimaryButton {{
        background: {t.accent}; color: white; border: none; font-weight: 700;
    }}
    QPushButton#primaryButton:hover, QPushButton#batchPrimaryButton:hover {{ background: {t.accent_hover}; }}
    QPushButton#secondaryButton {{ background: {t.surface}; color: {t.text}; border: 1px solid {t.border}; }}
    QPushButton#secondaryButton:hover {{ background: {t.accent_soft}; border-color: {t.accent}; }}
    QPushButton:focus, QToolButton:focus, QCheckBox:focus {{ border: 2px solid {t.focus}; }}
    QMenu {{ background: {t.surface}; color: {t.text}; border: 1px solid {t.border}; padding: 6px; }}
    QMenu::item {{ padding: 8px 20px; border-radius: 6px; }}
    QMenu::item:selected {{ background: {t.accent_soft}; }}
    QScrollBar:vertical {{ width: 10px; margin: 2px; background: transparent; }}
    QScrollBar::handle:vertical {{ min-height: 32px; background: {t.border}; border-radius: 5px; }}
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
    """
