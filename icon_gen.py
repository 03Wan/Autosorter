from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parent
APP_ICON = PROJECT_ROOT / "app.ico"


def verify_app_icon(icon_path: Path) -> int:
    """仅校验项目根目录 app.ico，避免跨机器依赖本地绝对路径。"""
    if not icon_path.exists():
        print(f"[ERROR] 未找到图标文件: {icon_path}")
        print("[HINT] 请将可用图标放到项目根目录并命名为 app.ico")
        return 1

    try:
        header = icon_path.read_bytes()[:4]
    except OSError as exc:
        print(f"[ERROR] 读取图标失败: {exc}")
        return 1

    if header != b"\x00\x00\x01\x00":
        print(f"[ERROR] 文件不是合法 ICO: {icon_path}")
        print("[HINT] 请确认 app.ico 未损坏，且文件头为 00 00 01 00")
        return 1

    print(f"[OK] 使用项目内图标: {icon_path} ({icon_path.stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(verify_app_icon(APP_ICON))
