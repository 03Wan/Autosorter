from __future__ import annotations

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QScrollArea

from onboarding import OnboardingWizard


def test_onboarding_uses_resizable_native_window_and_scrollable_steps(qapp, tmp_path):
    defaults = {
        "Downloads": str(tmp_path / "Downloads"),
        "Desktop": str(tmp_path / "Desktop"),
        "Documents": str(tmp_path / "Documents"),
    }
    wizard = OnboardingWizard(defaults, str(tmp_path / "Programs" / "Autosorter"))

    assert wizard.windowFlags() & Qt.WindowType.Window
    assert not (wizard.windowFlags() & Qt.WindowType.FramelessWindowHint)
    assert wizard.minimumWidth() <= 760
    assert wizard.minimumHeight() <= 480
    assert wizard.stack.count() == 4
    assert all(isinstance(wizard.stack.widget(index), QScrollArea) for index in range(4))
    wizard.close()
