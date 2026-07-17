import main


def test_controller_start_opens_visible_workspace():
    calls = []

    class Timer:
        def start(self):
            calls.append("timer")

    class ControllerStub:
        show_all_signal_timer = Timer()

        def start_monitoring(self, notify=False):
            calls.append(("monitor", notify))

        def schedule_auto_update_check(self):
            calls.append("update")

        def open_workspace(self, tab, show_all_tabs=False):
            calls.append(("workspace", tab, show_all_tabs))

    main.MainController.start(ControllerStub())

    assert calls == [("monitor", False), "timer", "update", ("workspace", "scan", True)]


def test_initial_rules_seed_only_when_the_setting_is_missing():
    known_folders = {
        "Documents": r"D:\用户文档",
        "Pictures": r"E:\照片库",
        "Videos": r"F:\视频库",
    }
    seeded, did_seed = main._initial_rules_for_runtime({}, known_folders)
    assert did_seed
    assert seeded
    targets = {rule["name"]: rule["target"] for rule in seeded}
    assert targets["PDF → PDF 文档"] == r"D:\用户文档\PDF文档"
    assert targets["图片 → 图片/手机照片"] == r"E:\照片库\手机照片"
    assert targets["视频 → 媒体/视频"] == r"F:\视频库"

    empty, did_seed_empty = main._initial_rules_for_runtime({"rules": []}, known_folders)
    assert not did_seed_empty
    assert empty == []

    seeded[0]["name"] = "changed in test"
    fresh, _ = main._initial_rules_for_runtime({}, known_folders)
    assert fresh[0]["name"] != "changed in test"
