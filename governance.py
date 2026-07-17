from __future__ import annotations

import hashlib
import os
import stat
import threading
import time
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Iterable


@dataclass(frozen=True)
class GovernanceFinding:
    kind: str
    paths: tuple[str, ...]
    reclaimable_bytes: int
    risk: str
    recommendation: str
    details: dict = field(default_factory=dict)


@dataclass
class GovernanceScanResult:
    roots: list[str]
    scanned_files: int = 0
    scanned_bytes: int = 0
    findings: list[GovernanceFinding] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    cancelled: bool = False


class CancellationToken:
    def __init__(self) -> None:
        self._event = threading.Event()

    def cancel(self) -> None:
        self._event.set()

    @property
    def cancelled(self) -> bool:
        return self._event.is_set()


class GovernanceScanner:
    """Bounded, authorization-aware local storage governance scanner."""

    def __init__(
        self,
        roots: Iterable[str],
        *,
        app_data_dir: str | None = None,
        large_file_bytes: int = 1024**3,
        stale_days: int = 180,
    ) -> None:
        self.roots = self._normalize_roots(roots)
        self.app_data_dir = self._normal(app_data_dir) if app_data_dir else ""
        self.large_file_bytes = max(1, int(large_file_bytes))
        self.stale_before = time.time() - max(1, int(stale_days)) * 86400

    @staticmethod
    def _normal(path: str) -> str:
        return os.path.normcase(os.path.abspath(os.path.expanduser(path)))

    @staticmethod
    def _absolute(path: str) -> str:
        return os.path.abspath(os.path.expanduser(path))

    @classmethod
    def _normalize_roots(cls, roots: Iterable[str]) -> list[str]:
        result: list[str] = []
        for raw in roots:
            if not raw:
                continue
            path = cls._absolute(raw)
            if any(cls._within(path, root) for root in result):
                continue
            result = [root for root in result if not cls._within(root, path)]
            result.append(path)
        return result

    @staticmethod
    def _within(path: str, root: str) -> bool:
        try:
            normalized_path = os.path.normcase(os.path.abspath(path))
            normalized_root = os.path.normcase(os.path.abspath(root))
            return os.path.commonpath((normalized_path, normalized_root)) == normalized_root
        except (OSError, ValueError):
            return False

    @staticmethod
    def _hidden(entry: os.DirEntry) -> bool:
        if entry.name.startswith("."):
            return True
        if os.name != "nt":
            return False
        try:
            return bool(os.stat(entry.path, follow_symlinks=False).st_file_attributes & stat.FILE_ATTRIBUTE_HIDDEN)
        except (AttributeError, OSError):
            return False

    def _excluded(self, path: str) -> bool:
        normalized = self._normal(path)
        if self.app_data_dir:
            try:
                if os.path.commonpath((normalized, self.app_data_dir)) == self.app_data_dir:
                    return True
            except ValueError:
                pass
        return False

    @staticmethod
    def _quick_hash(path: str, size: int) -> str:
        digest = hashlib.blake2b(digest_size=16)
        with open(path, "rb") as stream:
            digest.update(stream.read(64 * 1024))
            if size > 64 * 1024:
                stream.seek(max(0, size - 64 * 1024))
                digest.update(stream.read(64 * 1024))
        return digest.hexdigest()

    @staticmethod
    def _sha256(path: str) -> str:
        digest = hashlib.sha256()
        with open(path, "rb") as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(chunk)
        return digest.hexdigest()

    def scan(
        self,
        token: CancellationToken | None = None,
        progress: Callable[[int, str], None] | None = None,
    ) -> GovernanceScanResult:
        token = token or CancellationToken()
        result = GovernanceScanResult(list(self.roots))
        records: list[tuple[str, int, float]] = []
        empty_dirs: list[str] = []
        stack = list(reversed(self.roots))

        while stack and not token.cancelled:
            directory = stack.pop()
            if self._excluded(directory):
                continue
            try:
                entries = list(os.scandir(directory))
            except OSError as exc:
                result.errors.append(f"{directory}: {exc}")
                continue
            visible = [entry for entry in entries if not self._hidden(entry)]
            if not visible and directory not in self.roots:
                empty_dirs.append(directory)
            for entry in visible:
                if token.cancelled:
                    break
                try:
                    if entry.is_symlink():
                        continue
                    if entry.is_dir(follow_symlinks=False):
                        # Windows reparse points (junctions) must not be followed.
                        attrs = getattr(entry.stat(follow_symlinks=False), "st_file_attributes", 0)
                        if attrs & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0):
                            continue
                        stack.append(entry.path)
                    elif entry.is_file(follow_symlinks=False):
                        info = entry.stat(follow_symlinks=False)
                        records.append((entry.path, info.st_size, info.st_mtime))
                        result.scanned_files += 1
                        result.scanned_bytes += info.st_size
                        if progress and result.scanned_files % 25 == 0:
                            progress(result.scanned_files, entry.path)
                except OSError as exc:
                    result.errors.append(f"{entry.path}: {exc}")

        result.cancelled = token.cancelled
        if result.cancelled:
            return result

        for path, size, modified in records:
            if size >= self.large_file_bytes:
                result.findings.append(GovernanceFinding(
                    "large", (path,), size, "低", "确认用途后归档或移入回收站", {"size": size},
                ))
            if modified < self.stale_before:
                result.findings.append(GovernanceFinding(
                    "stale", (path,), size, "低", "长期未修改，建议审阅后归档", {"modified": modified},
                ))
        result.findings.extend(
            GovernanceFinding("empty", (path,), 0, "低", "确认后移入回收站") for path in empty_dirs
        )

        by_size: dict[int, list[str]] = defaultdict(list)
        for path, size, _modified in records:
            if size > 0:
                by_size[size].append(path)
        for size, candidates in by_size.items():
            if len(candidates) < 2 or token.cancelled:
                continue
            quick_groups: dict[str, list[str]] = defaultdict(list)
            for path in candidates:
                try:
                    quick_groups[self._quick_hash(path, size)].append(path)
                except OSError as exc:
                    result.errors.append(f"{path}: {exc}")
            for quick_group in quick_groups.values():
                if len(quick_group) < 2:
                    continue
                full_groups: dict[str, list[str]] = defaultdict(list)
                for path in quick_group:
                    try:
                        full_groups[self._sha256(path)].append(path)
                    except OSError as exc:
                        result.errors.append(f"{path}: {exc}")
                for digest, paths in full_groups.items():
                    if len(paths) > 1:
                        result.findings.append(GovernanceFinding(
                            "duplicate", tuple(paths), size * (len(paths) - 1), "低",
                            "保留修改时间最新的一份，其余项待审批", {"sha256": digest, "size": size},
                        ))
        result.findings.sort(key=lambda item: item.reclaimable_bytes, reverse=True)
        return result
