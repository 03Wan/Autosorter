from __future__ import annotations

from PyQt6.QtCore import QRect

from workspace_redesign import ModernWorkspaceWindow


class _Screen:
    def __init__(self, geometry: QRect):
        self._geometry = geometry

    def availableGeometry(self):
        return QRect(self._geometry)


class _WindowHarness:
    def __init__(self):
        self._manual_maximized = False
        self._normal_geometry = None
        self._geometry = QRect(100, 80, 1000, 700)
        self.refreshed = False

    def isMaximized(self):
        return False

    def showNormal(self):
        pass

    def geometry(self):
        return QRect(self._geometry)

    def frameGeometry(self):
        return QRect(self._geometry)

    def setGeometry(self, geometry):
        self._geometry = QRect(geometry)

    def refresh_theme(self):
        self.refreshed = True


def test_manual_maximize_uses_available_desktop_geometry(monkeypatch):
    available = QRect(0, 0, 1920, 1040)
    monkeypatch.setattr(
        "workspace_redesign.QApplication.screenAt",
        lambda _point: _Screen(available),
    )
    window = _WindowHarness()

    ModernWorkspaceWindow._toggle_max_restore(window)

    assert window._manual_maximized
    assert window._geometry == available

    ModernWorkspaceWindow._toggle_max_restore(window)
    assert not window._manual_maximized
    assert window._geometry == QRect(100, 80, 1000, 700)
