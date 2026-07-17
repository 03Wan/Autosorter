from __future__ import annotations

import executor as executor_module
from rule_engine import first_match, rule_matches, validate_rule, validate_rules

from test_history_undo import FakeDatabase


def make_rule(**overrides):
    rule = {
        "name": "PDF 论文",
        "field": "文件扩展名",
        "operator": "是",
        "value": ".pdf",
        "action": "移动到",
        "target": "~/Documents/Papers",
        "enabled": True,
    }
    rule.update(overrides)
    return rule


def test_rule_matches_real_file_and_honors_exception(tmp_path):
    file_path = tmp_path / "paper.pdf"
    file_path.write_bytes(b"content")
    assert rule_matches(str(file_path), make_rule())
    assert not rule_matches(str(file_path), make_rule(exceptions=["paper"]))


def test_size_extra_condition_is_enforced(tmp_path):
    file_path = tmp_path / "paper.pdf"
    file_path.write_bytes(b"12345")
    rule = make_rule(extra_conditions=[{"field": "文件大小", "operator": "大于", "value": "4 B"}])
    assert rule_matches(str(file_path), rule)
    rule["extra_conditions"][0]["value"] = "10 B"
    assert not rule_matches(str(file_path), rule)


def test_validation_rejects_unsafe_or_unknown_schema():
    assert validate_rule(make_rule(field="任意代码"))
    assert validate_rules([]) == []
    assert validate_rules([make_rule(action="执行程序")])


def test_validation_rejects_relative_target_and_invalid_exceptions():
    errors = validate_rule(make_rule(target="relative/folder", exceptions=[123]))
    assert any("绝对路径" in error for error in errors)
    assert any("例外关键词" in error for error in errors)


def test_first_enabled_rule_wins(tmp_path):
    file_path = tmp_path / "paper.pdf"
    file_path.write_bytes(b"pdf")
    match = first_match(str(file_path), [make_rule(name="第一条"), make_rule(name="第二条")])
    assert match is not None
    assert match.rule_name == "第一条"


def test_executor_uses_rule_before_history(tmp_path, monkeypatch):
    monkeypatch.setattr(executor_module, "HabitDatabase", FakeDatabase)
    file_path = tmp_path / "paper.pdf"
    file_path.write_bytes(b"pdf")
    target = tmp_path / "papers"
    worker = executor_module.FileExecutor(str(tmp_path / "fallback"), [make_rule(target=str(target))])

    path, name, weak = worker.get_recommendation_with_confidence(str(file_path))

    assert path == str(target)
    assert name == "papers"
    assert not weak
    details = worker.get_recommendation_details(str(file_path))
    assert details["source"] == "rule"
    assert "决策来源：本地规则" in details["reason"]
    assert "文件扩展名 是 .pdf" in details["reason"]


def test_source_location_alias_matches_downloads_folder(tmp_path):
    downloads = tmp_path / "Downloads"
    downloads.mkdir()
    file_path = downloads / "paper.pdf"
    file_path.write_bytes(b"pdf")
    rule = make_rule(field="来源位置", operator="是", value="下载")
    assert rule_matches(str(file_path), rule)


def test_pending_rule_is_exposed_to_caller(tmp_path, monkeypatch):
    monkeypatch.setattr(executor_module, "HabitDatabase", FakeDatabase)
    file_path = tmp_path / "large.zip"
    file_path.write_bytes(b"12345")
    rule = make_rule(
        name="大文件待确认",
        field="文件大小",
        operator="大于",
        value="4 B",
        action="进入待整理",
        target="待整理工作台",
    )
    worker = executor_module.FileExecutor(str(tmp_path), [rule])
    assert worker.get_rule_match(str(file_path)).action == "进入待整理"


def test_successful_rule_move_updates_real_statistics(tmp_path, monkeypatch):
    monkeypatch.setattr(executor_module, "HabitDatabase", FakeDatabase)
    file_path = tmp_path / "paper.pdf"
    file_path.write_bytes(b"pdf")
    target = tmp_path / "papers"
    worker = executor_module.FileExecutor(str(tmp_path), [make_rule(target=str(target), stats={"hits": 0})])
    updates = []
    worker.rules_changed_callback = lambda rules: updates.append(rules[0]["stats"]["hits"])

    assert worker.move_files([str(file_path)], str(target))
    assert worker.rules[0]["stats"]["hits"] == 1
    assert worker.rules[0]["stats"]["last_run"]
    assert updates == [1]
