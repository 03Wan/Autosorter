from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable


SUPPORTED_FIELDS = {"文件扩展名", "文件名", "文件大小", "来源位置"}
SUPPORTED_OPERATORS = {"是", "包含", "不包含", "大于", "小于"}
SUPPORTED_ACTIONS = {"移动到", "进入待整理"}


@dataclass(frozen=True)
class RuleMatch:
    rule_index: int
    rule_name: str
    action: str
    target: str


def _split_values(value: Any) -> list[str]:
    return [item.strip() for item in re.split(r"[,，、]", str(value or "")) if item.strip()]


def _parse_size(value: Any) -> int:
    match = re.fullmatch(r"\s*(\d+(?:\.\d+)?)\s*(B|KB|MB|GB)?\s*", str(value or ""), re.I)
    if not match:
        raise ValueError("文件大小必须使用例如 100 KB、5 MB 的格式")
    amount = float(match.group(1))
    unit = (match.group(2) or "B").upper()
    multiplier = {"B": 1, "KB": 1024, "MB": 1024**2, "GB": 1024**3}[unit]
    return int(amount * multiplier)


def validate_rule(rule: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    if not isinstance(rule, dict):
        return ["规则必须是对象"]
    if not str(rule.get("name") or "").strip():
        errors.append("规则名称不能为空")
    field = str(rule.get("field") or "")
    operator = str(rule.get("operator") or "")
    action = str(rule.get("action") or "")
    if field not in SUPPORTED_FIELDS:
        errors.append(f"不支持的字段：{field or '空'}")
    if operator not in SUPPORTED_OPERATORS:
        errors.append(f"不支持的操作符：{operator or '空'}")
    if action not in SUPPORTED_ACTIONS:
        errors.append(f"不支持的动作：{action or '空'}")
    if "enabled" in rule and not isinstance(rule.get("enabled"), bool):
        errors.append("启用状态必须是布尔值")
    if not str(rule.get("value") or "").strip():
        errors.append("匹配值不能为空")
    if action == "移动到":
        target = os.path.expanduser(str(rule.get("target") or "").strip())
        if not target:
            errors.append("移动规则必须指定目标文件夹")
        elif not os.path.isabs(target):
            errors.append("移动规则的目标文件夹必须是绝对路径")
    if field == "文件大小":
        try:
            _parse_size(rule.get("value"))
        except ValueError as exc:
            errors.append(str(exc))
    extras = rule.get("extra_conditions") or []
    if not isinstance(extras, list):
        errors.append("附加条件必须是列表")
    else:
        for position, extra in enumerate(extras, 1):
            if not isinstance(extra, dict):
                errors.append(f"第 {position} 个附加条件格式错误")
                continue
            nested = {**extra, "name": "附加条件", "action": "进入待整理"}
            errors.extend(f"附加条件 {position}：{error}" for error in validate_rule(nested))
    exceptions = rule.get("exceptions") or []
    if not isinstance(exceptions, list) or any(not isinstance(value, str) for value in exceptions):
        errors.append("例外关键词必须是字符串列表")
    elif len(exceptions) > 100:
        errors.append("例外关键词不能超过 100 个")
    return errors


def validate_rules(rules: Any, *, max_rules: int = 500) -> list[str]:
    if not isinstance(rules, list):
        return ["规则文件顶层必须是数组"]
    # 空列表是一个有效且明确的用户选择：用户可以删除全部自动规则，
    # 而不是在重启后被默认规则重新填充。
    if not rules:
        return []
    if len(rules) > max_rules:
        return [f"规则数量不能超过 {max_rules} 条"]
    errors: list[str] = []
    for index, rule in enumerate(rules, 1):
        errors.extend(f"第 {index} 条：{error}" for error in validate_rule(rule))
    return errors


def _field_value(file_path: str, field: str) -> str | int:
    if field == "文件扩展名":
        return Path(file_path).suffix.lower()
    if field == "文件名":
        return Path(file_path).name
    if field == "来源位置":
        return str(Path(file_path).parent)
    if field == "文件大小":
        return os.path.getsize(file_path)
    return ""


def _condition_matches(file_path: str, condition: dict[str, Any]) -> bool:
    field = str(condition.get("field") or "")
    operator = str(condition.get("operator") or "")
    expected = condition.get("value")
    actual = _field_value(file_path, field)

    if field == "文件大小":
        threshold = _parse_size(expected)
        if operator == "大于":
            return int(actual) > threshold
        if operator == "小于":
            return int(actual) < threshold
        return int(actual) == threshold

    actual_text = str(actual).casefold()
    expected_values = [value.casefold() for value in _split_values(expected)]
    if field == "文件扩展名":
        expected_values = [value if value.startswith(".") else f".{value}" for value in expected_values]
    if operator == "是":
        if field == "来源位置":
            aliases = {"下载": "downloads", "桌面": "desktop", "文档": "documents"}
            parent_name = Path(file_path).parent.name.casefold()
            return any(parent_name == aliases.get(value, value) for value in expected_values)
        return any(actual_text == value for value in expected_values)
    if operator == "包含":
        return any(value in actual_text for value in expected_values)
    if operator == "不包含":
        return all(value not in actual_text for value in expected_values)
    return False


def rule_matches(file_path: str, rule: dict[str, Any]) -> bool:
    if not rule.get("enabled", True) or validate_rule(rule) or not os.path.isfile(file_path):
        return False
    conditions = [{"field": rule.get("field"), "operator": rule.get("operator"), "value": rule.get("value")}]
    conditions.extend(rule.get("extra_conditions") or [])
    if not all(_condition_matches(file_path, condition) for condition in conditions):
        return False

    file_name = Path(file_path).name.casefold()
    exceptions = [value.casefold() for value in (rule.get("exceptions") or []) if value.strip()]
    if exceptions and any(value in file_name for value in exceptions):
        return False
    return True


def first_match(file_path: str, rules: Iterable[dict[str, Any]]) -> RuleMatch | None:
    for index, rule in enumerate(rules):
        if rule_matches(file_path, rule):
            return RuleMatch(
                rule_index=index,
                rule_name=str(rule.get("name") or f"规则 {index + 1}"),
                action=str(rule.get("action") or "进入待整理"),
                target=str(rule.get("target") or ""),
            )
    return None
