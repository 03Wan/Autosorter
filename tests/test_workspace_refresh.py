from workspace_redesign import ModernWorkspaceWindow, _path_is_within_roots


def test_path_is_within_removed_watch_root(tmp_path):
    watched = tmp_path / "watched"
    nested_file = watched / "nested" / "report.pdf"

    assert _path_is_within_roots(str(nested_file), [str(watched)])


def test_similar_prefix_is_not_treated_as_same_watch_root(tmp_path):
    watched = tmp_path / "downloads"
    other_file = tmp_path / "downloads-old" / "report.pdf"

    assert not _path_is_within_roots(str(other_file), [str(watched)])


def test_refresh_watch_dirs_updates_count_and_prunes_removed_queue(tmp_path):
    retained_root = tmp_path / "retained"
    removed_root = tmp_path / "removed"

    class Label:
        text = "2"

        def setText(self, value):
            self.text = value

    class Workspace:
        current_files = [
            str(retained_root / "keep.pdf"),
            str(removed_root / "discard.pdf"),
        ]
        watch_count_value = Label()
        populated = False
        subtitle_updated = False

        def _populate_files(self):
            self.populated = True

        def _update_subtitle(self):
            self.subtitle_updated = True

    workspace = Workspace()
    ModernWorkspaceWindow.refresh_watch_dirs(
        workspace,
        [str(retained_root), str(removed_root)],
        [str(retained_root)],
    )

    assert workspace.current_files == [str(retained_root / "keep.pdf")]
    assert workspace.watch_count_value.text == "1"
    assert workspace.populated
    assert workspace.subtitle_updated


def test_refresh_watch_dirs_keeps_files_inside_new_child_root(tmp_path):
    parent = tmp_path / "downloads"
    child = parent / "work"

    class Workspace:
        current_files = [str(child / "keep.pdf"), str(parent / "discard.pdf")]
        watch_count_value = None

        def _populate_files(self):
            pass

        def _update_subtitle(self):
            pass

    workspace = Workspace()
    ModernWorkspaceWindow.refresh_watch_dirs(workspace, [str(parent)], [str(child)])

    assert workspace.current_files == [str(child / "keep.pdf")]
