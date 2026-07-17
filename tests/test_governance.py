from __future__ import annotations

import os
import time

from governance import GovernanceScanner


def test_governance_finds_exact_duplicates_large_and_stale_files(tmp_path):
    first = tmp_path / "one.bin"
    second = tmp_path / "two.bin"
    first.write_bytes(b"same-content")
    second.write_bytes(b"same-content")
    old = time.time() - 20 * 86400
    os.utime(first, (old, old))

    result = GovernanceScanner([str(tmp_path)], large_file_bytes=4, stale_days=10).scan()

    kinds = [finding.kind for finding in result.findings]
    assert "duplicate" in kinds
    assert "large" in kinds
    assert "stale" in kinds
    duplicate = next(finding for finding in result.findings if finding.kind == "duplicate")
    assert set(duplicate.paths) == {str(first), str(second)}
    assert duplicate.reclaimable_bytes == len(b"same-content")


def test_governance_does_not_follow_symlink(tmp_path):
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "secret.bin").write_bytes(b"secret")
    root = tmp_path / "root"
    root.mkdir()
    link = root / "linked"
    try:
        link.symlink_to(outside, target_is_directory=True)
    except OSError:
        return

    result = GovernanceScanner([str(root)], large_file_bytes=1).scan()

    assert result.scanned_files == 0
