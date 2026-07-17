from __future__ import annotations

from file_scanner import scan_files


def test_recursive_scan_finds_nested_files_and_filters(tmp_path):
    nested = tmp_path / "nested" / "deep"
    nested.mkdir(parents=True)
    wanted = nested / "report.pdf"
    wanted.write_bytes(b"pdf")
    (nested / "ignore.tmp").write_bytes(b"tmp")
    excluded = tmp_path / "cache" / "hidden.pdf"
    excluded.parent.mkdir()
    excluded.write_bytes(b"pdf")

    result = scan_files([str(tmp_path)], {".pdf"}, {"cache"})

    assert result == [str(wanted)]


def test_recursive_scan_deduplicates_roots(tmp_path):
    file_path = tmp_path / "one.txt"
    file_path.write_text("1", encoding="utf-8")
    assert scan_files([str(tmp_path), str(tmp_path)], {"txt"}) == [str(file_path)]


def test_recursive_scan_exclusions_are_case_insensitive_and_apply_to_paths(tmp_path):
    excluded = tmp_path / "Node_Modules" / "nested" / "hidden.pdf"
    excluded.parent.mkdir(parents=True)
    excluded.write_bytes(b"pdf")
    visible = tmp_path / "visible.pdf"
    visible.write_bytes(b"pdf")

    assert scan_files([str(tmp_path)], {".pdf"}, {"node_modules"}) == [str(visible)]


def test_top_level_scan_ignores_files_already_inside_folders(tmp_path):
    loose = tmp_path / "loose.pdf"
    loose.write_bytes(b"loose")
    organized = tmp_path / "project" / "organized.pdf"
    organized.parent.mkdir()
    organized.write_bytes(b"organized")

    result = scan_files([str(tmp_path)], {".pdf"}, recursive=False)

    assert result == [str(loose)]
