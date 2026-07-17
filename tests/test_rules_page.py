from __future__ import annotations

from PyQt6.QtWidgets import QApplication, QMessageBox

from rule_engine import validate_rules
from rules_page import RulesPage


def test_default_rule_does_not_gain_hidden_size_condition():
    app = QApplication.instance() or QApplication([])
    page = RulesPage()
    app.processEvents()
    assert page.second_condition.isHidden()
    page._save_current()
    assert page.rules[0].get("extra_conditions") == []
    page.close()


def test_empty_rule_collection_stays_empty_and_can_create_a_new_rule():
    app = QApplication.instance() or QApplication([])
    page = RulesPage([])
    app.processEvents()

    assert page.rules == []
    assert page.current_index is None
    assert not page.save_button.isEnabled()
    assert validate_rules([]) == []

    page._new_rule()
    assert len(page.rules) == 1
    assert page.current_index == 0
    assert page.save_button.isEnabled()
    page.close()


def test_delete_last_rule_persists_an_empty_collection(monkeypatch):
    app = QApplication.instance() or QApplication([])
    page = RulesPage()
    emitted = []
    page.sig_rules_changed.connect(emitted.append)
    monkeypatch.setattr(QMessageBox, "question", lambda *args, **kwargs: QMessageBox.StandardButton.Yes)

    while page.rules:
        page.current_index = 0
        page._delete_current()

    assert page.rules == []
    assert page.current_index is None
    assert emitted[-1] == []
    page.close()
