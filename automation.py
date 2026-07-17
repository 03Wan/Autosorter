from __future__ import annotations

import copy
import os
import re
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable

from rule_engine import rule_matches


RULE_SCHEMA_VERSION = 2
MAX_ACTIONS = 5


@dataclass(frozen=True)
class ExecutionPlanItem:
    source: str
    target: str
    rule_id: str
    rule_name: str
    reasons: tuple[str, ...]
    source_size: int
    source_modified_ns: int
    conflict: str = ""


@dataclass
class ExecutionPlan:
    rule_id: str
    items: list[ExecutionPlanItem] = field(default_factory=list)
    skipped: list[tuple[str, str]] = field(default_factory=list)

    @property
    def valid(self) -> bool:
        return bool(self.items)


def migrate_rule(rule: dict[str, Any]) -> dict[str, Any]:
    """Losslessly wrap a v1 rule in the v2 condition/action model."""
    if int(rule.get("schema_version", 1) or 1) >= RULE_SCHEMA_VERSION:
        migrated = copy.deepcopy(rule)
        migrated.setdefault("id", str(uuid.uuid4()))
        migrated.setdefault("mode", "approval")
        migrated.setdefault("conflict_strategy", "suffix")
        migrated.setdefault("previewed", False)
        return migrated

    condition = {
        "field": rule.get("field", "文件名"),
        "operator": rule.get("operator", "包含"),
        "value": rule.get("value", ""),
    }
    conditions = [condition, *copy.deepcopy(rule.get("extra_conditions") or [])]
    action_name = str(rule.get("action") or "进入待整理")
    actions = (
        [{"type": "move", "target": str(rule.get("target") or "")}]
        if action_name == "移动到"
        else [{"type": "review"}]
    )
    return {
        "schema_version": RULE_SCHEMA_VERSION,
        "id": str(rule.get("id") or uuid.uuid4()),
        "name": str(rule.get("name") or "未命名规则"),
        "enabled": bool(rule.get("enabled", True)),
        "condition_logic": "all",
        "conditions": conditions,
        "exceptions": copy.deepcopy(rule.get("exceptions") or []),
        "actions": actions,
        "mode": "approval",
        "previewed": False,
        "conflict_strategy": "suffix",
        "stats": copy.deepcopy(rule.get("stats") or {"hits": 0}),
        # Compatibility fields keep the current rule engine operational during migration.
        "field": condition["field"],
        "operator": condition["operator"],
        "value": condition["value"],
        "extra_conditions": conditions[1:],
        "action": action_name,
        "target": str(rule.get("target") or ""),
    }


def migrate_rules(rules: Iterable[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[str]]:
    migrated: list[dict[str, Any]] = []
    errors: list[str] = []
    for index, rule in enumerate(rules, 1):
        try:
            item = migrate_rule(rule)
            if len(item.get("actions") or []) > MAX_ACTIONS:
                raise ValueError("动作链不能超过 5 项")
            migrated.append(item)
        except (TypeError, ValueError) as exc:
            disabled = copy.deepcopy(rule) if isinstance(rule, dict) else {"name": f"规则 {index}"}
            disabled["enabled"] = False
            disabled["migration_error"] = str(exc)
            migrated.append(disabled)
            errors.append(f"第 {index} 条规则：{exc}")
    return migrated, errors


def _condition_value(path: str, field: str, facts: dict[str, Any] | None) -> str | int | float:
    facts = facts or {}
    stat_result = os.stat(path)
    mapping: dict[str, Any] = {
        "文件名": Path(path).name,
        "文件扩展名": Path(path).suffix.lower(),
        "来源位置": str(Path(path).parent),
        "文件大小": stat_result.st_size,
        "修改时间": stat_result.st_mtime,
        "内容关键词": facts.get("summary", ""),
        "分类": facts.get("category", ""),
        "标签": ",".join(facts.get("labels") or []),
        "重复状态": "重复" if facts.get("duplicate") else "唯一",
    }
    return mapping.get(field, "")


def _matches_condition(path: str, condition: dict[str, Any], facts: dict[str, Any] | None) -> bool:
    actual = _condition_value(path, str(condition.get("field") or ""), facts)
    expected = condition.get("value", "")
    operator = str(condition.get("operator") or "是")
    if isinstance(actual, (int, float)):
        try:
            expected_number = float(expected)
        except (TypeError, ValueError):
            return False
        return {
            "大于": actual > expected_number,
            "小于": actual < expected_number,
            "是": actual == expected_number,
        }.get(operator, False)
    actual_text = str(actual).casefold()
    expected_values = [item.strip().casefold() for item in re.split(r"[,，、]", str(expected)) if item.strip()]
    if operator == "是":
        return actual_text in expected_values
    if operator == "包含":
        return any(value in actual_text for value in expected_values)
    if operator == "不包含":
        return all(value not in actual_text for value in expected_values)
    return False


def rule_v2_matches(path: str, rule: dict[str, Any], facts: dict[str, Any] | None = None) -> bool:
    if not rule.get("enabled", True) or not os.path.isfile(path):
        return False
    if int(rule.get("schema_version", 1) or 1) < RULE_SCHEMA_VERSION:
        return rule_matches(path, rule)
    conditions = rule.get("conditions") or []
    if not conditions:
        return False
    values = [_matches_condition(path, condition, facts) for condition in conditions]
    matched = any(values) if rule.get("condition_logic") == "any" else all(values)
    if not matched:
        return False
    name = Path(path).name.casefold()
    return not any(str(value).casefold() in name for value in rule.get("exceptions") or [])


def _safe_target(target: Path, strategy: str) -> tuple[Path | None, str]:
    if not target.exists():
        return target, ""
    if strategy == "skip":
        return None, "目标已存在，已跳过"
    stem, suffix = target.stem, target.suffix
    for number in range(1, 10_000):
        candidate = target.with_name(f"{stem} ({number}){suffix}")
        if not candidate.exists():
            return candidate, f"目标重名，改为 {candidate.name}"
    return None, "无法生成安全目标名称"


def build_execution_plan(
    rule: dict[str, Any],
    paths: Iterable[str],
    facts_by_path: dict[str, dict[str, Any]] | None = None,
) -> ExecutionPlan:
    rule = migrate_rule(rule)
    plan = ExecutionPlan(rule_id=str(rule["id"]))
    actions = list(rule.get("actions") or [])[:MAX_ACTIONS]
    if not actions:
        return plan
    for path in paths:
        facts = (facts_by_path or {}).get(path)
        try:
            if not rule_v2_matches(path, rule, facts):
                plan.skipped.append((path, "不匹配规则"))
                continue
            current = Path(path)
            reasons = tuple(
                f"{condition.get('field')} {condition.get('operator')} {condition.get('value')}"
                for condition in rule.get("conditions") or []
            )
            target = current
            conflict = ""
            for action in actions:
                action_type = action.get("type")
                if action_type == "review":
                    continue
                if action_type == "rename":
                    template = str(action.get("template") or "{stem}")
                    name = template.format(stem=target.stem, suffix=target.suffix.lstrip("."))
                    if not Path(name).suffix:
                        name += target.suffix
                    target = target.with_name(name)
                elif action_type == "subfolder":
                    source = str(action.get("source") or "category")
                    folder = str((facts or {}).get(source) or "其他")
                    target = target.parent / folder / target.name
                elif action_type == "move":
                    root = Path(os.path.expanduser(str(action.get("target") or "")))
                    if not root.is_absolute():
                        raise ValueError("目标目录必须为绝对路径")
                    target = root / target.name
            if os.path.normcase(os.path.abspath(target)) == os.path.normcase(os.path.abspath(current)):
                safe, conflict = target, ""
            else:
                safe, conflict = _safe_target(target, str(rule.get("conflict_strategy") or "suffix"))
            if safe is None:
                plan.skipped.append((path, conflict))
                continue
            stat_result = current.stat()
            plan.items.append(ExecutionPlanItem(
                source=str(current), target=str(safe), rule_id=str(rule["id"]),
                rule_name=str(rule.get("name") or "未命名规则"), reasons=reasons,
                source_size=stat_result.st_size, source_modified_ns=stat_result.st_mtime_ns,
                conflict=conflict,
            ))
        except (OSError, ValueError, KeyError) as exc:
            plan.skipped.append((path, str(exc)))
    return plan


def validate_plan_item(item: ExecutionPlanItem) -> bool:
    try:
        stat_result = os.stat(item.source)
        return stat_result.st_size == item.source_size and stat_result.st_mtime_ns == item.source_modified_ns
    except OSError:
        return False
