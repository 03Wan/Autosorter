from __future__ import annotations

import logging
import os
from collections.abc import Iterable


def scan_files(
    directories: Iterable[str],
    allowed_extensions: set[str],
    exclude_patterns: Iterable[str] = (),
    *,
    recursive: bool = True,
) -> list[str]:
    """Discover supported files, optionally limiting results to each root directory."""
    normalized_extensions = {
        ext.lower() if ext.startswith(".") else f".{ext.lower()}"
        for ext in allowed_extensions
        if ext
    }
    patterns = tuple(str(pattern).casefold() for pattern in exclude_patterns if str(pattern).strip())
    found: list[str] = []
    seen: set[str] = set()

    def _on_error(exc: OSError) -> None:
        logging.warning("扫描目录失败，已跳过: %s", exc)

    for raw_directory in directories:
        if not raw_directory or not os.path.isdir(raw_directory):
            continue
        for root, dir_names, file_names in os.walk(
            raw_directory,
            topdown=True,
            onerror=_on_error,
            followlinks=False,
        ):
            if not recursive:
                # “待整理”只关心直接散落在监听根目录中的文件。清空目录
                # 队列可阻止 os.walk 进入桌面上的项目、缓存及已整理文件夹。
                dir_names.clear()
            dir_names[:] = [
                name
                for name in dir_names
                if not os.path.islink(os.path.join(root, name))
                and not any(pattern in os.path.join(root, name).casefold() for pattern in patterns)
            ]
            for name in file_names:
                candidate = os.path.join(root, name)
                if name.startswith("~$") or any(pattern in candidate.casefold() for pattern in patterns):
                    continue
                extension = os.path.splitext(name)[1].lower()
                if extension not in normalized_extensions:
                    continue
                path = candidate
                key = os.path.normcase(os.path.abspath(path))
                if key in seen or not os.path.isfile(path):
                    continue
                seen.add(key)
                found.append(path)

    return found
