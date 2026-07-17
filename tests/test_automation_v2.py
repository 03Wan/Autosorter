from __future__ import annotations

from automation import build_execution_plan, migrate_rule, validate_plan_item


def test_v1_rule_migrates_to_approval_first_v2(tmp_path):
    target = tmp_path / "target"
    rule = migrate_rule({
        "name": "PDF", "field": "文件扩展名", "operator": "是", "value": ".pdf",
        "action": "移动到", "target": str(target), "enabled": True,
    })

    assert rule["schema_version"] == 2
    assert rule["mode"] == "approval"
    assert not rule["previewed"]
    assert rule["actions"] == [{"type": "move", "target": str(target)}]


def test_execution_plan_never_overwrites_and_invalidates_after_change(tmp_path):
    source = tmp_path / "report.pdf"
    source.write_bytes(b"v1")
    target = tmp_path / "archive"
    target.mkdir()
    (target / "report.pdf").write_bytes(b"existing")
    rule = migrate_rule({
        "name": "PDF", "field": "文件扩展名", "operator": "是", "value": ".pdf",
        "action": "移动到", "target": str(target), "enabled": True,
    })

    plan = build_execution_plan(rule, [str(source)])

    assert plan.items[0].target.endswith("report (1).pdf")
    assert validate_plan_item(plan.items[0])
    source.write_bytes(b"changed")
    assert not validate_plan_item(plan.items[0])
